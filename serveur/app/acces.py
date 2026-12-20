import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet
from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .audit import ajouter_audit
from .db import CodeSecours, FabriqueSession, Organisation, SessionWeb, Utilisateur, definir_contexte_organisation

NOM_COOKIE = "orbit_session"
DUREE_SESSION_SECONDES = 3600
MAX_ECHECS = 5
DUREE_VERROUILLAGE_MINUTES = 15

_HASHER = PasswordHasher()
_FERNET = Fernet(os.environ["CLE_FERNET"].encode("utf-8"))
_ESSAIS: dict[str, deque[float]] = defaultdict(deque)
_DERNIERS_CODES_TOTP: dict[int, str] = {}

routeur = APIRouter()


def obtenir_session():
    with FabriqueSession() as session:
        yield session


def empreinte(valeur: str) -> str:
    return hashlib.sha256(valeur.encode("utf-8")).hexdigest()


def hacher_mot_de_passe(mot_de_passe: str) -> str:
    return _HASHER.hash(mot_de_passe)


def chiffrer_secret(valeur: str) -> str:
    return _FERNET.encrypt(valeur.encode("utf-8")).decode("utf-8")


def dechiffrer_secret(valeur_chiffree: str) -> str:
    return _FERNET.decrypt(valeur_chiffree.encode("utf-8")).decode("utf-8")


def chiffrer_totp(secret_base32: str) -> str:
    return chiffrer_secret(secret_base32)


def dechiffrer_totp(secret_chiffre: str) -> str:
    return dechiffrer_secret(secret_chiffre)


def limiter(cle: str, maximum: int, fenetre_secondes: int) -> None:
    maintenant = time.monotonic()
    file = _ESSAIS[cle]
    while file and maintenant - file[0] > fenetre_secondes:
        file.popleft()
    if len(file) >= maximum:
        raise HTTPException(status_code=429, detail="Trop de tentatives, réessayez plus tard")
    file.append(maintenant)


def verifier_totp_neuf(utilisateur: Utilisateur, code: str) -> bool:
    code_propre = code.strip().replace(" ", "")
    if not (code_propre.isdigit() and len(code_propre) == 6):
        return False
    if _DERNIERS_CODES_TOTP.get(utilisateur.id) == code_propre:
        return False
    secret = dechiffrer_totp(utilisateur.totp_secret_chiffre)
    if pyotp.TOTP(secret).verify(code_propre, valid_window=1):
        _DERNIERS_CODES_TOTP[utilisateur.id] = code_propre
        return True
    return False


def _verifier_totp_ou_secours(session: Session, utilisateur: Utilisateur, code: str, maintenant: datetime) -> bool:
    if verifier_totp_neuf(utilisateur, code):
        return True
    code_propre = code.strip().replace(" ", "")
    resultat = session.execute(
        update(CodeSecours)
        .where(
            CodeSecours.utilisateur_id == utilisateur.id,
            CodeSecours.empreinte == empreinte(code_propre.upper()),
            CodeSecours.utilise_le.is_(None),
        )
        .values(utilise_le=maintenant)
        .returning(CodeSecours.id)
    )
    return resultat.scalar_one_or_none() is not None


def verifier_action_sensible(session: Session, utilisateur: Utilisateur, code: str) -> bool:
    """Exige un code TOTP neuf (pas de code de secours). Les échecs comptent pour le verrouillage."""
    maintenant = datetime.now(timezone.utc)
    if utilisateur.verrouille_jusquau and utilisateur.verrouille_jusquau > maintenant:
        return False
    if verifier_totp_neuf(utilisateur, code):
        utilisateur.echecs_consecutifs = 0
        session.commit()
        return True
    utilisateur.echecs_consecutifs += 1
    if utilisateur.echecs_consecutifs >= MAX_ECHECS:
        utilisateur.verrouille_jusquau = maintenant + timedelta(minutes=DUREE_VERROUILLAGE_MINUTES)
        utilisateur.echecs_consecutifs = 0
    session.commit()
    return False


class DemandeConnexion(BaseModel):
    nom: str = Field(min_length=1, max_length=64)
    mot_de_passe: str = Field(min_length=1, max_length=200)
    code_totp: str = Field(min_length=6, max_length=32)


def _utc(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def verifier_organisation_active(session: Session, utilisateur: Utilisateur, maintenant: datetime | None = None) -> str | None:
    """Retourne une raison de blocage si l'organisation est suspendue ou son essai expiré."""
    if utilisateur.role == "superadmin":
        return None
    org = session.get(Organisation, utilisateur.organisation_id)
    if org is None:
        return None
    if not org.actif:
        return "Organisation suspendue. Contactez l’administrateur Orbit."
    maintenant = maintenant or datetime.now(timezone.utc)
    fin_essai = _utc(org.date_fin_essai)
    if fin_essai is not None and fin_essai < maintenant:
        return "Période d’essai expirée. Contactez l’administrateur Orbit."
    return None


def _session_courante(
    orbit_session: str | None = Cookie(default=None, alias=NOM_COOKIE),
    session: Session = Depends(obtenir_session),
) -> tuple[SessionWeb, Utilisateur]:
    if not orbit_session:
        raise HTTPException(status_code=401, detail="Connexion requise")
    maintenant = datetime.now(timezone.utc)
    sess = session.get(SessionWeb, empreinte(orbit_session))
    if sess is None or _utc(sess.expire_le) <= maintenant:
        raise HTTPException(status_code=401, detail="Session expirée ou invalide")
    utilisateur = session.get(Utilisateur, sess.utilisateur_id)
    if utilisateur is None or not utilisateur.actif:
        raise HTTPException(status_code=401, detail="Compte inactif")
    raison_org = verifier_organisation_active(session, utilisateur, maintenant)
    if raison_org:
        session.execute(delete(SessionWeb).where(SessionWeb.utilisateur_id == utilisateur.id))
        session.commit()
        raise HTTPException(status_code=403, detail=raison_org)
    definir_contexte_organisation(session, utilisateur.organisation_id)
    return sess, utilisateur


def utilisateur_connecte(courant: tuple[SessionWeb, Utilisateur] = Depends(_session_courante)) -> Utilisateur:
    return courant[1]


utilisateur_courant = utilisateur_connecte


def exiger_role(*roles: str):
    def _dependance(utilisateur: Utilisateur = Depends(utilisateur_connecte)) -> Utilisateur:
        if roles and utilisateur.role != "superadmin" and utilisateur.role not in roles:
            raise HTTPException(status_code=403, detail="Accès refusé pour ce rôle")
        return utilisateur

    return _dependance


def verifier_csrf(
    courant: tuple[SessionWeb, Utilisateur] = Depends(_session_courante),
    x_csrf_token: str = Header(default="", alias="X-CSRF-Token"),
) -> None:
    sess = courant[0]
    if not x_csrf_token or not hmac.compare_digest(sess.csrf_token, x_csrf_token):
        raise HTTPException(status_code=403, detail="Jeton CSRF invalide")


@routeur.post("/api/connexion")
def connexion(
    demande: DemandeConnexion,
    request: Request,
    response: Response,
    session: Session = Depends(obtenir_session),
):
    hote = request.client.host if request.client else "inconnu"
    limiter(f"connexion:{hote}", 15, 600)
    maintenant = datetime.now(timezone.utc)

    utilisateur = session.execute(
        select(Utilisateur).where(Utilisateur.nom == demande.nom)
    ).scalar_one_or_none()

    if utilisateur is None or not utilisateur.actif:
        ajouter_audit(session, demande.nom[:64], "connexion_echec", hote, {"raison": "inconnu_ou_inactif"})
        session.commit()
        raise HTTPException(status_code=401, detail="Identifiants invalides")

    raison_org = verifier_organisation_active(session, utilisateur, maintenant)
    if raison_org:
        ajouter_audit(
            session,
            utilisateur.nom,
            "connexion_echec",
            hote,
            {"raison": "organisation_bloquee"},
            organisation_id=utilisateur.organisation_id,
        )
        session.commit()
        raise HTTPException(status_code=403, detail=raison_org)

    if utilisateur.verrouille_jusquau and utilisateur.verrouille_jusquau > maintenant:
        ajouter_audit(
            session, utilisateur.nom, "connexion_echec", hote, {"raison": "verrouille"},
            organisation_id=utilisateur.organisation_id,
        )
        session.commit()
        raise HTTPException(status_code=429, detail="Compte temporairement verrouillé (15 minutes)")

    mdp_ok = False
    try:
        mdp_ok = _HASHER.verify(utilisateur.mot_de_passe_hash, demande.mot_de_passe)
    except VerifyMismatchError:
        mdp_ok = False

    totp_ok = mdp_ok and _verifier_totp_ou_secours(session, utilisateur, demande.code_totp, maintenant)

    if not (mdp_ok and totp_ok):
        utilisateur.echecs_consecutifs += 1
        if utilisateur.echecs_consecutifs >= MAX_ECHECS:
            utilisateur.verrouille_jusquau = maintenant + timedelta(minutes=DUREE_VERROUILLAGE_MINUTES)
            utilisateur.echecs_consecutifs = 0
        ajouter_audit(session, utilisateur.nom, "connexion_echec", hote, {}, organisation_id=utilisateur.organisation_id)
        session.commit()
        raise HTTPException(status_code=401, detail="Identifiants invalides")

    utilisateur.echecs_consecutifs = 0
    utilisateur.verrouille_jusquau = None

    jeton_session = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)
    session.add(
        SessionWeb(
            empreinte=empreinte(jeton_session),
            utilisateur_id=utilisateur.id,
            csrf_token=csrf_token,
            expire_le=maintenant + timedelta(seconds=DUREE_SESSION_SECONDES),
        )
    )
    ajouter_audit(session, utilisateur.nom, "connexion", hote, {}, organisation_id=utilisateur.organisation_id)
    session.commit()

    response.set_cookie(
        key=NOM_COOKIE,
        value=jeton_session,
        max_age=DUREE_SESSION_SECONDES,
        httponly=True,
        secure=True,
        samesite="lax",
    )
    return {
        "nom": utilisateur.nom,
        "role": utilisateur.role,
        "organisation_id": utilisateur.organisation_id,
        "csrf_token": csrf_token,
    }


@routeur.post("/api/deconnexion")
def deconnexion(
    request: Request,
    response: Response,
    courant: tuple[SessionWeb, Utilisateur] = Depends(_session_courante),
    _csrf: None = Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    sess, utilisateur = courant
    hote = request.client.host if request.client else "inconnu"
    session.execute(delete(SessionWeb).where(SessionWeb.empreinte == sess.empreinte))
    ajouter_audit(session, utilisateur.nom, "deconnexion", hote, {}, organisation_id=utilisateur.organisation_id)
    session.commit()
    response.delete_cookie(key=NOM_COOKIE)
    return {"etat": "deconnecte"}


@routeur.get("/api/moi")
def moi(courant: tuple[SessionWeb, Utilisateur] = Depends(_session_courante)):
    sess, utilisateur = courant
    return {
        "nom": utilisateur.nom,
        "role": utilisateur.role,
        "organisation_id": utilisateur.organisation_id,
        "csrf_token": sess.csrf_token,
    }
