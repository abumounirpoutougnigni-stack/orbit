import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from commun.ordres import DUREE_MAX, DUREE_MIN, MAX_BLOCAGES, signer_ordre, valider_adresse
from commun.signature import secret_agent

from .acces import exiger_role, limiter, utilisateur_courant, verifier_action_sensible, verifier_csrf
from .audit import ajouter_audit
from .db import AdresseProtegee, Agent, Alerte, Ordre
from .protocole import CLE_AGENTS, agent_authentifie, obtenir_session

routeur = APIRouter()
ETATS_ACTIFS = ("en_attente", "remis", "execute")


class DemandeBlocage(BaseModel):
    alerte_id: int
    ip: str = Field(min_length=1, max_length=64)
    duree_minutes: int = Field(ge=DUREE_MIN, le=DUREE_MAX)
    code: str = Field(min_length=6, max_length=6)


class DemandeLevee(BaseModel):
    code: str = Field(min_length=6, max_length=6)


class ResultatOrdre(BaseModel):
    statut: Literal["execute", "echec", "refuse", "termine"]
    detail: str = Field(default="", max_length=200)


class DemandeActionPoste(BaseModel):
    agent_id: str = Field(min_length=1, max_length=64)
    action: Literal["isoler_poste", "lever_isolation", "restaurer_coffre"]
    code: str = Field(min_length=6, max_length=6)


def presenter_ordre(o):
    return {
        "id": o.id,
        "agent_id": o.agent_id,
        "alerte_id": o.alerte_id,
        "action": o.action,
        "ip": o.ip,
        "duree_minutes": o.duree_minutes,
        "demandeur": o.demandeur,
        "statut": o.statut,
        "resultat": o.resultat,
        "cree_le": o.cree_le.isoformat(),
        "execute_le": o.execute_le.isoformat() if o.execute_le else None,
        "bloque_jusqua": o.bloque_jusqua.isoformat() if o.bloque_jusqua else None,
    }


def refuser(session, utilisateur, cible, raison, statut=403, message="Demande refusée"):
    ajouter_audit(
        session,
        utilisateur.nom,
        "ordre_refuse",
        cible,
        {"raison": raison},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    raise HTTPException(status_code=statut, detail=message)


@routeur.post("/api/ordres/blocage")
def demander_blocage(
    demande: DemandeBlocage,
    utilisateur=Depends(exiger_role("gerant", "technicien")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    limiter(f"ordre:{utilisateur.nom}", 10, 600)
    cible = f"alerte:{demande.alerte_id}"
    if not verifier_action_sensible(session, utilisateur, demande.code):
        refuser(session, utilisateur, cible, "code incorrect", 403, "Code incorrect")
    alerte = session.execute(
        select(Alerte).where(Alerte.id == demande.alerte_id, Alerte.organisation_id == utilisateur.organisation_id)
    ).scalar_one_or_none()
    if alerte is None:
        raise HTTPException(status_code=404, detail="Alerte introuvable")
    ip_alerte, _ = valider_adresse(alerte.parametres.get("ip_source", ""), [])
    ip, raison = valider_adresse(demande.ip, [])
    if ip_alerte is None or ip is None or str(ip) != str(ip_alerte):
        refuser(session, utilisateur, cible, "adresse différente de celle de l'alerte", 422, "Adresse non bloquable")
    protegees = [
        p.reseau
        for p in session.execute(
            select(AdresseProtegee).where(AdresseProtegee.organisation_id == utilisateur.organisation_id)
        ).scalars()
    ]
    ip, raison = valider_adresse(demande.ip, protegees)
    if ip is None:
        refuser(session, utilisateur, cible, raison, 422, "Adresse non bloquable")
    actifs = session.execute(
        select(func.count()).select_from(Ordre).where(
            Ordre.agent_id == alerte.agent_id,
            Ordre.action == "bloquer_ip",
            Ordre.statut.in_(ETATS_ACTIFS),
        )
    ).scalar_one()
    if actifs >= MAX_BLOCAGES:
        refuser(session, utilisateur, cible, "plafond de blocages atteint", 409, "Trop de blocages actifs")
    deja = session.execute(
        select(Ordre.id).where(
            Ordre.agent_id == alerte.agent_id,
            Ordre.action == "bloquer_ip",
            Ordre.ip == str(ip),
            Ordre.statut.in_(ETATS_ACTIFS),
        )
    ).first()
    if deja:
        refuser(session, utilisateur, cible, "adresse déjà bloquée", 409, "Adresse déjà bloquée")
    ordre = Ordre(
        id=str(uuid.uuid4()),
        organisation_id=utilisateur.organisation_id,
        agent_id=alerte.agent_id,
        alerte_id=alerte.id,
        action="bloquer_ip",
        ip=str(ip),
        duree_minutes=demande.duree_minutes,
        demandeur=utilisateur.nom,
        remis_avant=datetime.now(timezone.utc) + timedelta(minutes=10),
    )
    session.add(ordre)
    alerte.statut = "en_cours"
    ajouter_audit(
        session,
        utilisateur.nom,
        "ordre_cree",
        ordre.id,
        {"ip": str(ip), "duree_minutes": demande.duree_minutes, "agent": alerte.agent_id},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {"ordre_id": ordre.id, "statut": "en_attente"}


@routeur.post("/api/ordres/{ordre_id}/lever")
def lever_blocage(
    ordre_id: str,
    demande: DemandeLevee,
    utilisateur=Depends(exiger_role("gerant", "technicien")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    limiter(f"ordre:{utilisateur.nom}", 10, 600)
    if not verifier_action_sensible(session, utilisateur, demande.code):
        refuser(session, utilisateur, f"ordre:{ordre_id}", "code incorrect", 403, "Code incorrect")
    cible = session.execute(
        select(Ordre).where(Ordre.id == ordre_id, Ordre.organisation_id == utilisateur.organisation_id)
    ).scalar_one_or_none()
    if cible is None or cible.action != "bloquer_ip" or cible.statut != "execute":
        raise HTTPException(status_code=409, detail="Ce blocage n'est pas actif")
    ordre = Ordre(
        id=str(uuid.uuid4()),
        organisation_id=utilisateur.organisation_id,
        agent_id=cible.agent_id,
        alerte_id=cible.alerte_id,
        action="lever_blocage",
        ip=cible.ip,
        duree_minutes=DUREE_MIN,
        cible_ordre=cible.id,
        demandeur=utilisateur.nom,
        remis_avant=datetime.now(timezone.utc) + timedelta(minutes=10),
    )
    session.add(ordre)
    ajouter_audit(
        session,
        utilisateur.nom,
        "blocage_leve",
        cible.id,
        {"ip": cible.ip},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {"ordre_id": ordre.id, "statut": "en_attente"}


@routeur.get("/api/ordres")
def lister_ordres(
    limite: int = 50,
    alerte_id: int | None = None,
    utilisateur=Depends(utilisateur_courant),
    session: Session = Depends(obtenir_session),
):
    limite = max(1, min(limite, 200))
    requete = (
        select(Ordre)
        .where(Ordre.organisation_id == utilisateur.organisation_id)
        .order_by(Ordre.cree_le.desc())
        .limit(limite)
    )
    if alerte_id is not None:
        requete = requete.where(Ordre.alerte_id == alerte_id)
    return [presenter_ordre(o) for o in session.execute(requete).scalars().all()]


@routeur.get("/api/ordres/{ordre_id}")
def lire_ordre(
    ordre_id: str,
    utilisateur=Depends(utilisateur_courant),
    session: Session = Depends(obtenir_session),
):
    ordre = session.execute(
        select(Ordre).where(Ordre.id == ordre_id, Ordre.organisation_id == utilisateur.organisation_id)
    ).scalar_one_or_none()
    if ordre is None:
        raise HTTPException(status_code=404, detail="Ordre introuvable")
    return presenter_ordre(ordre)


@routeur.get("/api/agent/ordres")
async def ordres_de_l_agent(agent=Depends(agent_authentifie), session: Session = Depends(obtenir_session)):
    maintenant = datetime.now(timezone.utc)
    lignes = session.execute(
        select(Ordre).where(
            Ordre.agent_id == agent.agent_id,
            Ordre.statut == "en_attente",
            Ordre.remis_avant >= maintenant,
        )
    ).scalars().all()
    secret = secret_agent(CLE_AGENTS, agent.agent_id, agent.version_secret)
    resultat = []
    for o in lignes:
        o.statut = "remis"
        ordre = {
            "id": o.id,
            "agent_id": o.agent_id,
            "action": o.action,
            "ip": o.ip,
            "duree_minutes": o.duree_minutes,
            "cible_ordre": o.cible_ordre,
            "remis_avant": int(o.remis_avant.timestamp()),
        }
        ordre["signature"] = signer_ordre(secret, ordre)
        resultat.append(ordre)
        ajouter_audit(session, agent.agent_id, "ordre_remis", o.id, {}, organisation_id=agent.organisation_id)
    session.commit()
    return resultat


@routeur.post("/api/agent/ordres/{ordre_id}/resultat")
async def resultat_de_l_agent(
    ordre_id: str,
    corps: ResultatOrdre,
    agent=Depends(agent_authentifie),
    session: Session = Depends(obtenir_session),
):
    ordre = session.get(Ordre, ordre_id)
    if ordre is None or ordre.agent_id != agent.agent_id:
        raise HTTPException(status_code=404, detail="Ordre introuvable")
    maintenant = datetime.now(timezone.utc)
    ordre.resultat = corps.detail
    if corps.statut == "execute":
        ordre.statut = "execute"
        ordre.execute_le = maintenant
        if ordre.action == "isoler_poste":
            agent.en_quarantaine = True
        elif ordre.action == "lever_isolation":
            agent.en_quarantaine = False
        elif ordre.action == "bloquer_ip":
            ordre.bloque_jusqua = maintenant + timedelta(minutes=ordre.duree_minutes)
        elif ordre.cible_ordre:
            cible = session.get(Ordre, ordre.cible_ordre)
            if cible is not None:
                cible.statut = "termine"
                cible.resultat = f"levé par {ordre.demandeur}"
    else:
        ordre.statut = corps.statut
    nom = {
        "execute": "ordre_execute",
        "echec": "ordre_echec",
        "refuse": "ordre_refuse_agent",
        "termine": "ordre_termine",
    }
    ajouter_audit(
        session,
        agent.agent_id,
        nom[corps.statut],
        ordre.id,
        {"detail": corps.detail},
        organisation_id=agent.organisation_id,
    )
    session.commit()
    return {"statut": ordre.statut}


@routeur.post("/api/ordres/poste")
def commander_poste(
    demande: DemandeActionPoste,
    utilisateur=Depends(exiger_role("gerant", "technicien")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    limiter(f"ordre:{utilisateur.nom}", 15, 600)
    if not verifier_action_sensible(session, utilisateur, demande.code):
        refuser(session, utilisateur, demande.agent_id, "code incorrect", 403, "Code incorrect")
    agent = session.execute(
        select(Agent).where(
            Agent.agent_id == demande.agent_id,
            Agent.organisation_id == utilisateur.organisation_id,
        )
    ).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent introuvable")
    ordre = Ordre(
        id=str(uuid.uuid4()),
        organisation_id=utilisateur.organisation_id,
        agent_id=agent.agent_id,
        alerte_id=None,
        action=demande.action,
        ip="0.0.0.0",
        duree_minutes=DUREE_MIN,
        demandeur=utilisateur.nom,
        remis_avant=datetime.now(timezone.utc) + timedelta(minutes=10),
    )
    session.add(ordre)
    ajouter_audit(
        session,
        utilisateur.nom,
        f"poste_{demande.action}",
        agent.agent_id,
        {},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {"ordre_id": ordre.id, "statut": "en_attente"}


@routeur.post("/api/agent/quarantaine")
def signaler_quarantaine_autonome(
    agent=Depends(agent_authentifie),
    session: Session = Depends(obtenir_session),
):
    agent.en_quarantaine = True
    ajouter_audit(
        session,
        agent.agent_id,
        "quarantaine_autonome",
        agent.agent_id,
        {"raison": "appat_touche"},
        organisation_id=agent.organisation_id,
    )
    session.commit()
    return {"en_quarantaine": True}


def terminer_expires(session):
    maintenant = datetime.now(timezone.utc)
    session.execute(
        update(Ordre)
        .where(Ordre.statut == "en_attente", Ordre.remis_avant < maintenant)
        .values(statut="expire", resultat="non retiré par l'agent à temps")
    )
    session.execute(
        update(Ordre)
        .where(
            Ordre.action == "bloquer_ip",
            Ordre.statut == "execute",
            Ordre.bloque_jusqua < maintenant - timedelta(minutes=2),
        )
        .values(statut="termine", resultat="expiré")
    )
    session.commit()
