import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Literal

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from .acces import NOM_COOKIE, dechiffrer_secret, empreinte, exiger_role, utilisateur_connecte, verifier_csrf
from .acces import routeur as routeur_acces
from .admin_saas import routeur as routeur_admin_saas
from .administration import routeur as routeur_admin
from .audit import ajouter_audit
from .catalogue import charger_messages, charger_regles, rendre
from .db import (
    RACINE,
    Agent,
    Alerte,
    Evenement,
    FabriqueSession,
    Organisation,
    SessionWeb,
    Utilisateur,
    activer_rls,
    initialiser_schema,
    moteur_sql,
)
from .dossiers import routeur as routeur_dossiers
from .enrolement import routeur as routeur_enrolement
from .moteur import cycle
from .notification import gravite_maximale, notifier_organisation
from .ordres import routeur as routeur_ordres
from .ordres import terminer_expires
from .protocole import agent_authentifie, purger_nonces
from .saas import routeur as routeur_saas
from .vague2 import routeur as routeur_vague2

REGLES = charger_regles()
MESSAGES = charger_messages()


class EvenementEntree(BaseModel):
    id_evenement: str = Field(min_length=3, max_length=80)
    agent_id: str = Field(min_length=1, max_length=64)
    horodatage: datetime
    source: str = Field(max_length=32)
    code: str = Field(max_length=32)
    champs: dict[str, Any] = Field(default_factory=dict)


class Lot(BaseModel):
    evenements: list[EvenementEntree] = Field(max_length=500)


class StatutAlerte(BaseModel):
    statut: Literal["nouvelle", "vue", "en_cours", "resolue", "faux_positif"]


def obtenir_session():
    with FabriqueSession() as session:
        yield session


def boucle_moteur():
    while True:
        try:
            with FabriqueSession() as session:
                purger_nonces(session)
                terminer_expires(session)
                nouvelles = cycle(session, REGLES)
                if nouvelles:
                    par_org: dict[str, list[Alerte]] = {}
                    for alerte in nouvelles:
                        par_org.setdefault(alerte.organisation_id, []).append(alerte)
                    modifie = False
                    for org_id, liste in par_org.items():
                        org = session.get(Organisation, org_id)
                        jeton_perso = None
                        if org and org.telegram_bot_token_chiffre:
                            try:
                                jeton_perso = dechiffrer_secret(org.telegram_bot_token_chiffre)
                            except Exception:
                                jeton_perso = None
                        chats_perso = org.telegram_chat_ids if org else ""
                        if notifier_organisation(
                            org_id,
                            gravite=gravite_maximale(liste),
                            jeton_perso=jeton_perso,
                            chat_ids_perso=chats_perso,
                        ):
                            for alerte in liste:
                                alerte.notifiee = True
                            modifie = True
                    if modifie:
                        session.commit()
        except Exception as erreur:
            print("Erreur du moteur :", type(erreur).__name__, erreur)
        time.sleep(5)


@asynccontextmanager
async def cycle_de_vie(application):
    initialiser_schema(moteur_sql)
    activer_rls(moteur_sql)
    fil = threading.Thread(target=boucle_moteur, daemon=True)
    fil.start()
    yield


app = FastAPI(
    title="Orbit serveur",
    version="0.5",
    lifespan=cycle_de_vie,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.include_router(routeur_acces)
app.include_router(routeur_enrolement)
app.include_router(routeur_ordres)
app.include_router(routeur_admin)
app.include_router(routeur_vague2)
app.include_router(routeur_saas)
app.include_router(routeur_admin_saas)
app.include_router(routeur_dossiers)


@app.middleware("http")
async def ajouter_entetes_securite(request: Request, call_next):
    reponse = await call_next(request)
    reponse.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    )
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["X-Frame-Options"] = "DENY"
    reponse.headers["Referrer-Policy"] = "no-referrer"
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


def presenter(alerte):
    return {
        "id": alerte.id,
        "regle_id": alerte.regle_id,
        "agent_id": alerte.agent_id,
        "gravite": alerte.gravite,
        "statut": alerte.statut,
        "creee_le": alerte.creee_le.isoformat(),
        "parametres": alerte.parametres,
        "rendu": rendre(alerte.regle_id, alerte.parametres, MESSAGES),
    }


@app.post("/evenements")
def recevoir(
    lot: Lot,
    agent: Agent = Depends(agent_authentifie),
    session: Session = Depends(obtenir_session),
):
    if any(e.agent_id != agent.agent_id for e in lot.evenements):
        raise HTTPException(status_code=403, detail="Identifiant d'agent incohérent")
    lignes = [{**e.model_dump(), "organisation_id": agent.organisation_id} for e in lot.evenements]
    nouveaux = 0
    if lignes:
        requete = (
            pg_insert(Evenement)
            .values(lignes)
            .on_conflict_do_nothing(index_elements=["id_evenement"])
            .returning(Evenement.id_evenement)
        )
        resultat = session.execute(requete)
        nouveaux = len(resultat.scalars().all())
        session.commit()
    return {"recus": len(lignes), "nouveaux": nouveaux}


@app.get("/evenements")
def lister(
    limite: int = 50,
    _utilisateur: Utilisateur = Depends(utilisateur_connecte),
    session: Session = Depends(obtenir_session),
):
    limite = max(1, min(limite, 200))
    requete = (
        select(Evenement)
        .where(Evenement.organisation_id == _utilisateur.organisation_id)
        .order_by(Evenement.horodatage.desc())
        .limit(limite)
    )
    lignes = session.execute(requete).scalars().all()
    return [
        {
            "id_evenement": e.id_evenement,
            "agent_id": e.agent_id,
            "horodatage": e.horodatage.isoformat(),
            "recu_le": e.recu_le.isoformat() if e.recu_le else None,
            "source": e.source,
            "code": e.code,
            "champs": e.champs,
        }
        for e in lignes
    ]


@app.get("/alertes")
def lister_alertes(
    limite: int = 50,
    _utilisateur: Utilisateur = Depends(utilisateur_connecte),
    session: Session = Depends(obtenir_session),
):
    limite = max(1, min(limite, 200))
    requete = (
        select(Alerte)
        .where(Alerte.organisation_id == _utilisateur.organisation_id)
        .order_by(Alerte.creee_le.desc())
        .limit(limite)
    )
    return [presenter(a) for a in session.execute(requete).scalars().all()]


@app.get("/alertes/{alerte_id}")
def detail_alerte(
    alerte_id: int,
    _utilisateur: Utilisateur = Depends(utilisateur_connecte),
    session: Session = Depends(obtenir_session),
):
    alerte = session.execute(
        select(Alerte).where(Alerte.id == alerte_id, Alerte.organisation_id == _utilisateur.organisation_id)
    ).scalar_one_or_none()
    if alerte is None:
        raise HTTPException(status_code=404, detail="Alerte introuvable")
    resultat = presenter(alerte)
    ids = alerte.evenements_lies or []
    lignes = (
        session.execute(
            select(Evenement).where(
                Evenement.organisation_id == _utilisateur.organisation_id,
                Evenement.id_evenement.in_(ids),
            )
        )
        .scalars()
        .all()
    )
    resultat["evenements"] = [
        {"id_evenement": e.id_evenement, "horodatage": e.horodatage.isoformat(), "champs": e.champs}
        for e in sorted(lignes, key=lambda e: e.horodatage)
    ]
    return resultat


@app.post("/alertes/{alerte_id}/statut")
def changer_statut_alerte(
    alerte_id: int,
    donnees: StatutAlerte,
    utilisateur: Utilisateur = Depends(exiger_role("gerant", "technicien")),
    _csrf: None = Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    alerte = session.execute(
        select(Alerte).where(Alerte.id == alerte_id, Alerte.organisation_id == utilisateur.organisation_id)
    ).scalar_one_or_none()
    if alerte is None:
        raise HTTPException(status_code=404, detail="Alerte introuvable")
    alerte.statut = donnees.statut
    ajouter_audit(
        session,
        utilisateur.nom,
        "alerte_statut",
        f"alerte:{alerte_id}",
        {"statut": donnees.statut},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {"id": alerte.id, "statut": alerte.statut}


@app.get("/sante")
def sante():
    return {"etat": "ok"}


@app.get("/")
def racine(
    orbit_session: str | None = Cookie(default=None, alias=NOM_COOKIE),
    session: Session = Depends(obtenir_session),
):
    if orbit_session:
        from datetime import timezone
        sess = session.get(SessionWeb, empreinte(orbit_session))
        if sess is not None and sess.expire_le.replace(tzinfo=timezone.utc) > datetime.now(timezone.utc):
            return FileResponse(str(RACINE / "dashboard" / "index.html"))
    return RedirectResponse(url="/site/", status_code=307)


@app.get("/site")
def rediriger_site():
    return RedirectResponse(url="/site/", status_code=307)


app.mount("/site", StaticFiles(directory=str(RACINE / "site"), html=True), name="site")
app.mount("/", StaticFiles(directory=str(RACINE / "dashboard"), html=True), name="dashboard")
