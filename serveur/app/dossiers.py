import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .acces import exiger_role, utilisateur_courant, verifier_action_sensible, verifier_csrf
from .audit import ajouter_audit
from .db import Agent, DossierSurveille
from .protocole import agent_authentifie, obtenir_session

routeur = APIRouter()


class NouveauDossierSurveille(BaseModel):
    chemin: str = Field(min_length=2, max_length=260)
    libelle: str = Field(default="", max_length=100)
    agent_id: str | None = Field(default=None, max_length=64)
    utilisateurs_autorises: str = Field(default="", max_length=300)


class ActionDossierTOTP(BaseModel):
    code: str = Field(min_length=6, max_length=6)
    actif: bool | None = None


def _nettoyer_chemin(valeur: str) -> str:
    propre = valeur.strip().strip('"').strip("'")
    if not propre or any(ord(c) < 32 for c in propre) or ".." in re.split(r"[\\/]", propre):
        raise HTTPException(status_code=422, detail="Chemin invalide")
    return propre


def _presenter(d: DossierSurveille) -> dict:
    autorises = [u.strip() for u in (d.utilisateurs_autorises or "").split(",") if u.strip()]
    return {
        "id": d.id,
        "chemin": d.chemin,
        "libelle": d.libelle,
        "agent_id": d.agent_id,
        "utilisateurs_autorises": autorises,
        "utilisateurs_autorises_texte": ", ".join(autorises),
        "actif": d.actif,
        "cree_par": d.cree_par,
        "cree_le": d.cree_le.isoformat() if d.cree_le else None,
    }


@routeur.get("/api/dossiers-surveilles")
def lister_dossiers(
    utilisateur=Depends(utilisateur_courant),
    session: Session = Depends(obtenir_session),
):
    lignes = (
        session.execute(
            select(DossierSurveille)
            .where(DossierSurveille.organisation_id == utilisateur.organisation_id)
            .order_by(DossierSurveille.id.desc())
        )
        .scalars()
        .all()
    )
    return [_presenter(d) for d in lignes]


@routeur.post("/api/dossiers-surveilles")
def ajouter_dossier(
    donnees: NouveauDossierSurveille,
    utilisateur=Depends(exiger_role("gerant", "technicien")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    chemin = _nettoyer_chemin(donnees.chemin)
    agent_id = donnees.agent_id.strip() if donnees.agent_id else None
    if agent_id:
        agent = session.execute(
            select(Agent).where(
                Agent.agent_id == agent_id,
                Agent.organisation_id == utilisateur.organisation_id,
            )
        ).scalar_one_or_none()
        if agent is None:
            raise HTTPException(status_code=404, detail="Agent introuvable dans cette organisation")

    autorises = ", ".join(u.strip() for u in donnees.utilisateurs_autorises.split(",") if u.strip())
    dossier = DossierSurveille(
        organisation_id=utilisateur.organisation_id,
        chemin=chemin,
        libelle=donnees.libelle.strip(),
        agent_id=agent_id,
        utilisateurs_autorises=autorises,
        cree_par=utilisateur.nom,
    )
    try:
        session.add(dossier)
        session.flush()
        ajouter_audit(
            session,
            utilisateur.nom,
            "dossier_surveille_ajoute",
            chemin,
            {"agent_id": agent_id or "tous", "utilisateurs_autorises": autorises},
            organisation_id=utilisateur.organisation_id,
        )
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Ce chemin est déjà surveillé pour cette cible")
    return _presenter(dossier)


@routeur.post("/api/dossiers-surveilles/{dossier_id}/etat")
def changer_etat_dossier(
    dossier_id: int,
    demande: ActionDossierTOTP,
    utilisateur=Depends(exiger_role("gerant", "technicien")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    if not verifier_action_sensible(session, utilisateur, demande.code):
        raise HTTPException(status_code=403, detail="Code incorrect")
    dossier = session.execute(
        select(DossierSurveille).where(
            DossierSurveille.id == dossier_id,
            DossierSurveille.organisation_id == utilisateur.organisation_id,
        )
    ).scalar_one_or_none()
    if dossier is None:
        raise HTTPException(status_code=404, detail="Dossier surveillé introuvable")
    dossier.actif = (not dossier.actif) if demande.actif is None else demande.actif
    ajouter_audit(
        session,
        utilisateur.nom,
        "dossier_surveille_modifie",
        dossier.chemin,
        {"actif": dossier.actif},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return _presenter(dossier)


@routeur.post("/api/dossiers-surveilles/{dossier_id}/supprimer")
def supprimer_dossier(
    dossier_id: int,
    demande: ActionDossierTOTP,
    utilisateur=Depends(exiger_role("gerant", "technicien")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    if not verifier_action_sensible(session, utilisateur, demande.code):
        raise HTTPException(status_code=403, detail="Code incorrect")
    dossier = session.execute(
        select(DossierSurveille).where(
            DossierSurveille.id == dossier_id,
            DossierSurveille.organisation_id == utilisateur.organisation_id,
        )
    ).scalar_one_or_none()
    if dossier is None:
        raise HTTPException(status_code=404, detail="Dossier surveillé introuvable")
    chemin = dossier.chemin
    ajouter_audit(
        session,
        utilisateur.nom,
        "dossier_surveille_supprime",
        chemin,
        {},
        organisation_id=utilisateur.organisation_id,
    )
    session.delete(dossier)
    session.commit()
    return {"supprime": chemin}


@routeur.get("/api/agent/dossiers-surveilles")
def dossiers_pour_agent(agent=Depends(agent_authentifie), session: Session = Depends(obtenir_session)):
    lignes = (
        session.execute(
            select(DossierSurveille).where(
                DossierSurveille.organisation_id == agent.organisation_id,
                DossierSurveille.actif.is_(True),
                or_(DossierSurveille.agent_id.is_(None), DossierSurveille.agent_id == agent.agent_id),
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": d.id,
            "chemin": d.chemin,
            "libelle": d.libelle,
            "utilisateurs_autorises": [u.strip() for u in (d.utilisateurs_autorises or "").split(",") if u.strip()],
        }
        for d in lignes
    ]
