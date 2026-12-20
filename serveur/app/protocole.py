import os
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from commun.signature import horodatage_valide, secret_agent, verifier_signature

from .db import Agent, FabriqueSession, Nonce, Organisation

CLE_AGENTS = os.environ["CLE_AGENTS"]
TAILLE_MAX = 1_000_000


def obtenir_session():
    with FabriqueSession() as session:
        yield session


def refuser(raison):
    print("Envoi refusé :", raison)
    raise HTTPException(status_code=401, detail="Authentification refusée")


async def agent_authentifie(request: Request, session: Session = Depends(obtenir_session)):
    agent_id = request.headers.get("X-Agent-Id", "")
    horodatage = request.headers.get("X-Horodatage", "")
    nonce = request.headers.get("X-Nonce", "")
    signature = request.headers.get("X-Signature", "")

    if not (agent_id and nonce and signature and horodatage.isdigit()):
        refuser("en-têtes manquants")
    if len(agent_id) > 64 or len(nonce) > 64:
        refuser("en-têtes trop longs")
    if not horodatage_valide(horodatage):
        refuser("horodatage hors limite")

    agent = session.get(Agent, agent_id)
    if agent is None or not agent.actif:
        refuser("agent inconnu ou révoqué")
    org = session.get(Organisation, agent.organisation_id)
    if org is not None:
        if not org.actif:
            refuser("organisation suspendue")
        if org.date_fin_essai is not None:
            fin = org.date_fin_essai if org.date_fin_essai.tzinfo else org.date_fin_essai.replace(tzinfo=timezone.utc)
            if fin < datetime.now(timezone.utc):
                refuser("essai expiré")

    corps = await request.body()
    if len(corps) > TAILLE_MAX:
        raise HTTPException(status_code=413, detail="Envoi trop gros")

    secret = secret_agent(CLE_AGENTS, agent_id, agent.version_secret)
    if not verifier_signature(
        secret, signature, request.method, request.url.path, agent_id, horodatage, nonce, corps
    ):
        refuser("signature incorrecte")

    resultat = session.execute(
        pg_insert(Nonce)
        .values(agent_id=agent_id, nonce=nonce)
        .on_conflict_do_nothing()
        .returning(Nonce.nonce)
    )
    if resultat.scalar_one_or_none() is None:
        refuser("numéro déjà utilisé (rejeu)")

    agent.derniere_activite = datetime.now(timezone.utc)
    session.commit()
    return agent


def purger_nonces(session):
    limite = datetime.now(timezone.utc) - timedelta(minutes=15)
    session.execute(delete(Nonce).where(Nonce.vu_le < limite))
    session.commit()
