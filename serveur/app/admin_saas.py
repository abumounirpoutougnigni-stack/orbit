from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .acces import exiger_role, verifier_action_sensible, verifier_csrf
from .audit import ajouter_audit
from .db import (
    ORGANISATION_DEFAUT,
    Agent,
    Alerte,
    DossierSurveille,
    Evenement,
    JournalAudit,
    Organisation,
    SessionWeb,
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
    activer_abonnement: bool = False
    code: str = Field(min_length=6, max_length=6)


class ModificationUtilisateur(BaseModel):
    actif: bool | None = None
    deverrouiller: bool = False
    deconnecter: bool = False
    code: str = Field(min_length=6, max_length=6)


class ModificationAgent(BaseModel):
    actif: bool
    code: str = Field(min_length=6, max_length=6)


class ConfirmationAdmin(BaseModel):
    code: str = Field(min_length=6, max_length=6)


def _utc(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


@routeur.get("/api/admin/apercu")
def apercu_plateforme(
    utilisateur=Depends(exiger_role("superadmin")),
    session: Session = Depends(obtenir_session),
):
    definir_contexte_organisation(session, "")
    maintenant = datetime.now(timezone.utc)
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
    comptes_evenements = dict(
        session.execute(
            select(Evenement.organisation_id, func.count())
            .where(Evenement.organisation_id != ORGANISATION_DEFAUT)
            .group_by(Evenement.organisation_id)
        ).all()
    )
    comptes_dossiers = dict(
        session.execute(
            select(DossierSurveille.organisation_id, func.count())
            .where(DossierSurveille.organisation_id != ORGANISATION_DEFAUT, DossierSurveille.actif.is_(True))
            .group_by(DossierSurveille.organisation_id)
        ).all()
    )
    total_evenements = sum(comptes_evenements.values())

    details_orgs = []
    for org in orgs:
        org_agents = [a for a in agents if a.organisation_id == org.id]
        org_users = [u for u in users if u.organisation_id == org.id]
        org_alertes = [a for a in alertes_ouvertes if a.organisation_id == org.id]
        dernieres = [a.derniere_activite for a in org_agents if a.derniere_activite is not None]
        fin = _utc(org.date_fin_essai)
        details_orgs.append(
            {
                "id": org.id,
                "nom": org.nom,
                "plan": org.plan,
                "quota_postes": org.quota_postes,
                "actif": org.actif,
                "date_fin_essai": org.date_fin_essai.isoformat() if org.date_fin_essai else None,
                "essai_expire": bool(fin is not None and fin < maintenant),
                "cree_le": org.cree_le.isoformat() if org.cree_le else None,
                "telegram_configure": bool(org.telegram_chat_ids.strip()),
                "telegram_chat_ids": org.telegram_chat_ids,
                "nb_utilisateurs": len(org_users),
                "nb_agents": len(org_agents),
                "nb_agents_actifs": sum(1 for a in org_agents if a.actif),
                "nb_alertes_ouvertes": len(org_alertes),
                "nb_evenements": comptes_evenements.get(org.id, 0),
                "nb_dossiers_surveilles": comptes_dossiers.get(org.id, 0),
                "derniere_activite": max(dernieres).isoformat() if dernieres else None,
            }
        )

    return {
        "totaux": {
            "organisations": len(orgs),
            "organisations_actives": sum(1 for o in orgs if o.actif),
            "utilisateurs": len(users),
            "agents_actifs": sum(1 for a in agents if a.actif),
            "alertes_ouvertes": len(alertes_ouvertes),
            "evenements": total_evenements,
        },
        "organisations": details_orgs,
    }


@routeur.get("/api/admin/organisations/{org_id}/details")
def details_organisation(
    org_id: str,
    utilisateur=Depends(exiger_role("superadmin")),
    session: Session = Depends(obtenir_session),
):
    definir_contexte_organisation(session, "")
    if org_id == ORGANISATION_DEFAUT:
        raise HTTPException(status_code=404, detail="Organisation introuvable")
    org = session.get(Organisation, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation introuvable")

    maintenant = datetime.now(timezone.utc)
    users = (
        session.execute(
            select(Utilisateur).where(Utilisateur.organisation_id == org_id).order_by(Utilisateur.id)
        )
        .scalars()
        .all()
    )
    agents = (
        session.execute(
            select(Agent).where(Agent.organisation_id == org_id).order_by(Agent.cree_le.desc())
        )
        .scalars()
        .all()
    )
    dossiers = (
        session.execute(
            select(DossierSurveille).where(DossierSurveille.organisation_id == org_id).order_by(DossierSurveille.id.desc())
        )
        .scalars()
        .all()
    )
    return {
        "id": org.id,
        "nom": org.nom,
        "plan": org.plan,
        "quota_postes": org.quota_postes,
        "actif": org.actif,
        "telegram_chat_ids": org.telegram_chat_ids,
        "date_fin_essai": org.date_fin_essai.isoformat() if org.date_fin_essai else None,
        "utilisateurs": [
            {
                "id": u.id,
                "nom": u.nom,
                "role": u.role,
                "actif": u.actif,
                "verrouille": bool(u.verrouille_jusquau and _utc(u.verrouille_jusquau) > maintenant),
                "cree_le": u.cree_le.isoformat() if u.cree_le else None,
            }
            for u in users
        ],
        "agents": [
            {
                "agent_id": a.agent_id,
                "nom": a.nom,
                "actif": a.actif,
                "derniere_activite": a.derniere_activite.isoformat() if a.derniere_activite else None,
            }
            for a in agents
        ],
        "dossiers_surveilles": [
            {
                "id": d.id,
                "chemin": d.chemin,
                "libelle": d.libelle,
                "agent_id": d.agent_id,
                "utilisateurs_autorises": d.utilisateurs_autorises,
                "actif": d.actif,
            }
            for d in dossiers
        ],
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
    if org_id == ORGANISATION_DEFAUT:
        raise HTTPException(status_code=404, detail="Organisation introuvable")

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
        if not donnees.actif:
            user_ids = (
                session.execute(select(Utilisateur.id).where(Utilisateur.organisation_id == org_id))
                .scalars()
                .all()
            )
            if user_ids:
                session.execute(delete(SessionWeb).where(SessionWeb.utilisateur_id.in_(user_ids)))
    if donnees.activer_abonnement:
        org.date_fin_essai = None
        org.actif = True
        changements["abonnement_actif"] = True
    elif donnees.prolonger_essai_jours is not None:
        maintenant = datetime.now(timezone.utc)
        fin = _utc(org.date_fin_essai)
        base = fin if (fin is not None and fin > maintenant) else maintenant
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


@routeur.post("/api/admin/organisations/{org_id}/supprimer")
def supprimer_organisation(
    org_id: str,
    donnees: ConfirmationAdmin,
    utilisateur=Depends(exiger_role("superadmin")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    definir_contexte_organisation(session, "")
    if not verifier_action_sensible(session, utilisateur, donnees.code):
        raise HTTPException(status_code=403, detail="Code incorrect")
    if org_id == ORGANISATION_DEFAUT:
        raise HTTPException(status_code=403, detail="Suppression interdite")
    org = session.get(Organisation, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation introuvable")
    nom = org.nom
    session.delete(org)
    ajouter_audit(
        session,
        utilisateur.nom,
        "admin_org_supprimee",
        org_id,
        {"nom": nom},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {"supprimee": org_id}


@routeur.post("/api/admin/utilisateurs/{user_id}/etat")
def modifier_utilisateur_admin(
    user_id: int,
    donnees: ModificationUtilisateur,
    utilisateur=Depends(exiger_role("superadmin")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    definir_contexte_organisation(session, "")
    if not verifier_action_sensible(session, utilisateur, donnees.code):
        raise HTTPException(status_code=403, detail="Code incorrect")
    cible = session.get(Utilisateur, user_id)
    if cible is None or cible.role == "superadmin":
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")

    if donnees.actif is not None:
        cible.actif = donnees.actif
        if not donnees.actif:
            session.execute(delete(SessionWeb).where(SessionWeb.utilisateur_id == cible.id))
    if donnees.deverrouiller:
        cible.echecs_consecutifs = 0
        cible.verrouille_jusquau = None
    if donnees.deconnecter:
        session.execute(delete(SessionWeb).where(SessionWeb.utilisateur_id == cible.id))

    ajouter_audit(
        session,
        utilisateur.nom,
        "admin_utilisateur_modifie",
        cible.nom,
        {"actif": cible.actif, "deverrouiller": donnees.deverrouiller, "deconnecter": donnees.deconnecter},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {"id": cible.id, "nom": cible.nom, "actif": cible.actif}


@routeur.post("/api/admin/agents/{agent_id}/etat")
def modifier_agent_admin(
    agent_id: str,
    donnees: ModificationAgent,
    utilisateur=Depends(exiger_role("superadmin")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    definir_contexte_organisation(session, "")
    if not verifier_action_sensible(session, utilisateur, donnees.code):
        raise HTTPException(status_code=403, detail="Code incorrect")
    agent = session.get(Agent, agent_id)
    if agent is None or agent.organisation_id == ORGANISATION_DEFAUT:
        raise HTTPException(status_code=404, detail="Agent introuvable")
    agent.actif = donnees.actif
    ajouter_audit(
        session,
        utilisateur.nom,
        "admin_agent_modifie",
        agent_id,
        {"actif": donnees.actif, "organisation_id": agent.organisation_id},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {"agent_id": agent.agent_id, "actif": agent.actif}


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
