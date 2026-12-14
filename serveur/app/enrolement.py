import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from commun.signature import secret_agent

from .acces import exiger_role, limiter, verifier_csrf
from .audit import ajouter_audit
from .db import Agent, JetonEnrolement
from .protocole import CLE_AGENTS, obtenir_session

routeur = APIRouter()


def empreinte(jeton: str) -> str:
    return hashlib.sha256(jeton.encode("utf-8")).hexdigest()


class DemandeEnrolement(BaseModel):
    jeton: str = Field(min_length=20, max_length=128)
    nom: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")


@routeur.post("/enrolement")
def enroler(demande: DemandeEnrolement, request: Request, session: Session = Depends(obtenir_session)):
    limiter(f"enrolement:{request.client.host}", 10, 600)
    maintenant = datetime.now(timezone.utc)
    resultat = session.execute(
        update(JetonEnrolement)
        .where(
            JetonEnrolement.empreinte == empreinte(demande.jeton),
            JetonEnrolement.utilise_le.is_(None),
            JetonEnrolement.expire_le > maintenant,
        )
        .values(utilise_le=maintenant)
        .returning(JetonEnrolement.empreinte)
    )
    if resultat.scalar_one_or_none() is None:
        session.rollback()
        raise HTTPException(status_code=401, detail="Jeton invalide")
    agent_id = f"{demande.nom.lower()}-{secrets.token_hex(3)}"
    session.add(Agent(agent_id=agent_id, nom=demande.nom, version_secret=1))
    ajouter_audit(session, agent_id, "agent_enrole", agent_id, {"nom": demande.nom})
    session.commit()
    return {"agent_id": agent_id, "secret": secret_agent(CLE_AGENTS, agent_id, 1)}


@routeur.post("/api/jetons-enrolement")
def creer_jeton(
    utilisateur=Depends(exiger_role("technicien")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    jeton = secrets.token_urlsafe(24)
    session.add(
        JetonEnrolement(
            empreinte=empreinte(jeton),
            cree_par=utilisateur.nom,
            expire_le=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
    )
    ajouter_audit(session, utilisateur.nom, "jeton_cree", "", {"valable_minutes": 15})
    session.commit()
    return {"jeton": jeton, "valable_minutes": 15}


@routeur.get("/api/agents")
def lister_agents(
    utilisateur=Depends(exiger_role("technicien", "gerant", "lecture")),
    session: Session = Depends(obtenir_session),
):
    agents = session.execute(select(Agent).order_by(Agent.cree_le.desc())).scalars().all()
    return [
        {
            "agent_id": a.agent_id,
            "nom": a.nom,
            "actif": a.actif,
            "derniere_activite": a.derniere_activite.isoformat() if a.derniere_activite else None,
        }
        for a in agents
    ]


@routeur.post("/api/agents/{agent_id}/revoquer")
def revoquer(
    agent_id: str,
    utilisateur=Depends(exiger_role("technicien")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    agent = session.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent introuvable")
    agent.actif = False
    ajouter_audit(session, utilisateur.nom, "agent_revoque", agent_id, {})
    session.commit()
    return {"agent_id": agent_id, "actif": False}
