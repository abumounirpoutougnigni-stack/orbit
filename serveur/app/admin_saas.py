from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .acces import exiger_role, verifier_action_sensible, verifier_csrf
from .audit import ajouter_audit
from .db import (
    ORGANISATION_DEFAUT,
    Agent,
    Alerte,
    Evenement,
    JournalAudit,
    Organisation,
    Utilisateur,
    definir_contexte_organisation,
)
from .protocole import obtenir_session

routeur = APIRouter()


class ModificationOrganisation(BaseModel):
    plan: Literal["essentiel", "serenite", "sur_site"] | None = None
    quota_postes: int | None = Field(default=None, ge=1, le=500)
    actif: bool | None = None
    prolonger_essai_jours: int | None = Field(default=None, ge=1, le=365)
    code: str = Field(min_length=6, max_length=6)


@routeur.get("/api/admin/apercu")
def apercu_plateforme(
    utilisateur=Depends(exiger_role("superadmin")),
    session: Session = Depends(obtenir_session),
):
    definir_contexte_organisation(session, "")
    orgs = (
        session.execute(
            select(Organisation)
            .where(Organisation.id != ORGANISATION_DEFAUT)
            .order_by(Organisation.cree_le.desc())
        )
        .scalars()
        .all()
    )

    agents = (
        session.execute(select(Agent).where(Agent.organisation_id != ORGANISATION_DEFAUT))
        .scalars()
        .all()
    )
    users = (
        session.execute(select(Utilisateur).where(Utilisateur.organisation_id != ORGANISATION_DEFAUT))
        .scalars()
        .all()
    )
    alertes_ouvertes = (
        session.execute(
            select(Alerte).where(
                Alerte.organisation_id != ORGANISATION_DEFAUT,
                Alerte.statut.in_(("nouvelle", "en_cours", "vue")),
            )
        )
        .scalars()
        .all()
    )
    total_evenements = session.execute(
        select(func.count()).select_from(Evenement).where(Evenement.organisation_id != ORGANISATION_DEFAUT)
    ).scalar_one()

    details_orgs = []
    for org in orgs:
        org_agents = [a for a in agents if a.organisation_id == org.id]
        org_users = [u for u in users if u.organisation_id == org.id]
        org_alertes = [a for a in alertes_ouvertes if a.organisation_id == org.id]
        dernieres = [a.derniere_activite for a in org_agents if a.derniere_activite is not None]
        details_orgs.append(
            {
                "id": org.id,
                "nom": org.nom,
                "plan": org.plan,
                "quota_postes": org.quota_postes,
                "actif": org.actif,
                "date_fin_essai": org.date_fin_essai.isoformat() if org.date_fin_essai else None,
                "cree_le": org.cree_le.isoformat() if org.cree_le else None,
                "telegram_configure": bool(org.telegram_chat_ids.strip()),
                "nb_utilisateurs": len(org_users),
                "nb_agents": len(org_agents),
                "nb_agents_actifs": sum(1 for a in org_agents if a.actif),
                "nb_alertes_ouvertes": len(org_alertes),
                "derniere_activite": max(dernieres).isoformat() if dernieres else None,
            }
        )

    return {
        "totaux": {
            "organisations": len(orgs),
            "organisations_actives": sum(1 for o in orgs if o.actif),
            "agents_actifs": sum(1 for a in agents if a.actif),
            "alertes_ouvertes": len(alertes_ouvertes),
            "evenements": total_evenements,
        },
        "organisations": details_orgs,
    }


@routeur.post("/api/admin/organisations/{org_id}")
def modifier_organisation(
    org_id: str,
    donnees: ModificationOrganisation,
    utilisateur=Depends(exiger_role("superadmin")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    definir_contexte_organisation(session, "")
    if not verifier_action_sensible(session, utilisateur, donnees.code):
        raise HTTPException(status_code=403, detail="Code incorrect")

    org = session.get(Organisation, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation introuvable")

    changements = {}
    if donnees.plan is not None:
        org.plan = donnees.plan
        changements["plan"] = donnees.plan
    if donnees.quota_postes is not None:
        org.quota_postes = donnees.quota_postes
        changements["quota_postes"] = donnees.quota_postes
    if donnees.actif is not None:
        org.actif = donnees.actif
        changements["actif"] = donnees.actif
    if donnees.prolonger_essai_jours is not None:
        base = org.date_fin_essai or datetime.now(timezone.utc)
        org.date_fin_essai = base + timedelta(days=donnees.prolonger_essai_jours)
        changements["prolonger_essai_jours"] = donnees.prolonger_essai_jours

    ajouter_audit(
        session,
        utilisateur.nom,
        "admin_org_modifiee",
        org_id,
        changements,
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {
        "id": org.id,
        "plan": org.plan,
        "quota_postes": org.quota_postes,
        "actif": org.actif,
        "date_fin_essai": org.date_fin_essai.isoformat() if org.date_fin_essai else None,
    }


@routeur.get("/api/admin/activite")
def activite_plateforme(
    limite: int = 30,
    utilisateur=Depends(exiger_role("superadmin")),
    session: Session = Depends(obtenir_session),
):
    definir_contexte_organisation(session, "")
    limite = max(1, min(limite, 100))
    orgs = {o.id: o.nom for o in session.execute(select(Organisation)).scalars().all()}
    lignes = (
        session.execute(select(JournalAudit).order_by(JournalAudit.id.desc()).limit(limite))
        .scalars()
        .all()
    )
    return [
        {
            "id": l.id,
            "organisation_id": l.organisation_id,
            "organisation_nom": orgs.get(l.organisation_id, l.organisation_id),
            "horodatage": l.horodatage,
            "acteur": l.acteur,
            "action": l.action,
            "cible": l.cible,
        }
        for l in lignes
    ]
