import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from commun.signature import secret_agent

from .acces import exiger_role, limiter, verifier_csrf
from .audit import ajouter_audit
from .db import Agent, JetonEnrolement, JetonEnrolementMasse, Organisation
from .protocole import CLE_AGENTS, obtenir_session

routeur = APIRouter()


def empreinte(jeton: str) -> str:
    return hashlib.sha256(jeton.encode("utf-8")).hexdigest()


class DemandeEnrolement(BaseModel):
    jeton: str = Field(min_length=20, max_length=128)
    nom: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")


class DemandeJetonMasse(BaseModel):
    max_utilisations: int = Field(default=5, ge=1, le=500)
    heures_validite: int = Field(default=24, ge=1, le=720)


@routeur.post("/enrolement")
def enroler(demande: DemandeEnrolement, request: Request, session: Session = Depends(obtenir_session)):
    hote = request.client.host if request.client else "inconnu"
    limiter(f"enrolement:{hote}", 10, 600)
    maintenant = datetime.now(timezone.utc)
    emp = empreinte(demande.jeton)

    # 1. Essayer un jeton à usage unique
    org_id = session.execute(
        update(JetonEnrolement)
        .where(
            JetonEnrolement.empreinte == emp,
            JetonEnrolement.utilise_le.is_(None),
            JetonEnrolement.expire_le > maintenant,
        )
        .values(utilise_le=maintenant)
        .returning(JetonEnrolement.organisation_id)
    ).scalar_one_or_none()

    # 2. Sinon essayer un jeton d'enrôlement en masse
    if org_id is None:
        org_id = session.execute(
            update(JetonEnrolementMasse)
            .where(
                JetonEnrolementMasse.empreinte == emp,
                JetonEnrolementMasse.actif.is_(True),
                JetonEnrolementMasse.expire_le > maintenant,
                JetonEnrolementMasse.utilisations_actuelles < JetonEnrolementMasse.max_utilisations,
            )
            .values(utilisations_actuelles=JetonEnrolementMasse.utilisations_actuelles + 1)
            .returning(JetonEnrolementMasse.organisation_id)
        ).scalar_one_or_none()

    if org_id is None:
        session.rollback()
        raise HTTPException(status_code=401, detail="Jeton invalide")

    org = session.get(Organisation, org_id)
    if org is not None:
        if not org.actif:
            session.rollback()
            raise HTTPException(status_code=403, detail="Organisation suspendue")
        if org.date_fin_essai is not None:
            fin = org.date_fin_essai if org.date_fin_essai.tzinfo else org.date_fin_essai.replace(tzinfo=timezone.utc)
            if fin < maintenant:
                session.rollback()
                raise HTTPException(status_code=403, detail="Période d'essai expirée")
        nb_actifs = session.execute(
            select(func.count()).select_from(Agent).where(Agent.organisation_id == org_id, Agent.actif.is_(True))
        ).scalar_one()
        if nb_actifs >= org.quota_postes:
            session.rollback()
            raise HTTPException(status_code=403, detail="Quota de postes atteint pour cette organisation")

    agent_id = f"{demande.nom.lower()}-{secrets.token_hex(3)}"
    session.add(Agent(agent_id=agent_id, organisation_id=org_id, nom=demande.nom, version_secret=1))
    ajouter_audit(
        session, agent_id, "agent_enrole", agent_id, {"nom": demande.nom}, organisation_id=org_id
    )
    session.commit()
    return {"agent_id": agent_id, "secret": secret_agent(CLE_AGENTS, agent_id, 1)}


@routeur.post("/api/jetons-enrolement")
def creer_jeton(
    utilisateur=Depends(exiger_role("technicien", "gerant")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    jeton = secrets.token_urlsafe(24)
    session.add(
        JetonEnrolement(
            organisation_id=utilisateur.organisation_id,
            empreinte=empreinte(jeton),
            cree_par=utilisateur.nom,
            expire_le=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
    )
    ajouter_audit(
        session,
        utilisateur.nom,
        "jeton_cree",
        "",
        {"valable_minutes": 15},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {"jeton": jeton, "valable_minutes": 15}


@routeur.post("/api/jetons-enrolement-masse")
def creer_jeton_masse(
    demande: DemandeJetonMasse,
    utilisateur=Depends(exiger_role("technicien", "gerant")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    jeton = secrets.token_urlsafe(24)
    expire_le = datetime.now(timezone.utc) + timedelta(hours=demande.heures_validite)
    session.add(
        JetonEnrolementMasse(
            organisation_id=utilisateur.organisation_id,
            empreinte=empreinte(jeton),
            cree_par=utilisateur.nom,
            max_utilisations=demande.max_utilisations,
            expire_le=expire_le,
        )
    )
    ajouter_audit(
        session,
        utilisateur.nom,
        "jeton_masse_cree",
        "",
        {"max_utilisations": demande.max_utilisations, "heures_validite": demande.heures_validite},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {
        "jeton": jeton,
        "max_utilisations": demande.max_utilisations,
        "expire_le": expire_le.isoformat(),
    }


@routeur.get("/api/agents")
def lister_agents(
    utilisateur=Depends(exiger_role("technicien", "gerant", "lecture")),
    session: Session = Depends(obtenir_session),
):
    agents = (
        session.execute(
            select(Agent)
            .where(Agent.organisation_id == utilisateur.organisation_id)
            .order_by(Agent.cree_le.desc())
        )
        .scalars()
        .all()
    )
    return [
        {
            "agent_id": a.agent_id,
            "nom": a.nom,
            "actif": a.actif,
            "en_quarantaine": a.en_quarantaine,
            "derniere_activite": a.derniere_activite.isoformat() if a.derniere_activite else None,
        }
        for a in agents
    ]


@routeur.post("/api/agents/{agent_id}/revoquer")
def revoquer(
    agent_id: str,
    utilisateur=Depends(exiger_role("technicien", "gerant")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    agent = session.execute(
        select(Agent).where(Agent.agent_id == agent_id, Agent.organisation_id == utilisateur.organisation_id)
    ).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent introuvable")
    agent.actif = False
    ajouter_audit(
        session, utilisateur.nom, "agent_revoque", agent_id, {}, organisation_id=utilisateur.organisation_id
    )
    session.commit()
    return {"agent_id": agent_id, "actif": False}