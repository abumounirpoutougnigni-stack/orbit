import ipaddress

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .acces import (
    chiffrer_secret,
    exiger_role,
    utilisateur_courant,
    verifier_action_sensible,
    verifier_csrf,
)
from .audit import ajouter_audit, lire_chaine
from .chaine import verifier_chaine
from .db import AdresseProtegee, JournalAudit, Organisation
from .protocole import obtenir_session

routeur = APIRouter()


class NouvelleProtegee(BaseModel):
    reseau: str = Field(min_length=1, max_length=64)
    note: str = Field(default="", max_length=120)


class Suppression(BaseModel):
    code: str = Field(min_length=6, max_length=6)


class ParametresNotifications(BaseModel):
    telegram_chat_ids: str = Field(default="", max_length=500)
    telegram_bot_token: str | None = Field(default=None, max_length=200)
    intervalle_secondes: int = Field(default=5, ge=2, le=300)
    code: str = Field(min_length=6, max_length=6)


@routeur.get("/api/protegees")
def lister_protegees(utilisateur=Depends(utilisateur_courant), session: Session = Depends(obtenir_session)):
    lignes = (
        session.execute(
            select(AdresseProtegee)
            .where(AdresseProtegee.organisation_id == utilisateur.organisation_id)
            .order_by(AdresseProtegee.id)
        )
        .scalars()
        .all()
    )
    return [{"id": p.id, "reseau": p.reseau, "note": p.note, "cree_par": p.cree_par} for p in lignes]


@routeur.post("/api/protegees")
def ajouter_protegee(
    donnees: NouvelleProtegee,
    utilisateur=Depends(exiger_role("technicien", "gerant")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    try:
        reseau = str(ipaddress.ip_network(donnees.reseau.strip(), strict=False))
    except ValueError:
        raise HTTPException(status_code=422, detail="Adresse ou réseau invalide")
    try:
        session.add(
            AdresseProtegee(
                organisation_id=utilisateur.organisation_id,
                reseau=reseau,
                note=donnees.note,
                cree_par=utilisateur.nom,
            )
        )
        ajouter_audit(
            session,
            utilisateur.nom,
            "protegee_ajoutee",
            reseau,
            {"note": donnees.note},
            organisation_id=utilisateur.organisation_id,
        )
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Déjà protégée")
    return {"reseau": reseau}


@routeur.post("/api/protegees/{ident}/supprimer")
def supprimer_protegee(
    ident: int,
    demande: Suppression,
    utilisateur=Depends(exiger_role("technicien", "gerant")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    if not verifier_action_sensible(session, utilisateur, demande.code):
        raise HTTPException(status_code=403, detail="Code incorrect")
    ligne = session.execute(
        select(AdresseProtegee).where(
            AdresseProtegee.id == ident,
            AdresseProtegee.organisation_id == utilisateur.organisation_id,
        )
    ).scalar_one_or_none()
    if ligne is None:
        raise HTTPException(status_code=404, detail="Introuvable")
    ajouter_audit(
        session,
        utilisateur.nom,
        "protegee_supprimee",
        ligne.reseau,
        {},
        organisation_id=utilisateur.organisation_id,
    )
    session.delete(ligne)
    session.commit()
    return {"supprimee": ligne.reseau}


@routeur.get("/api/audit")
def lire_journal(
    limite: int = 100,
    utilisateur=Depends(exiger_role("technicien", "gerant")),
    session: Session = Depends(obtenir_session),
):
    limite = max(1, min(limite, 500))
    lignes = (
        session.execute(
            select(JournalAudit)
            .where(JournalAudit.organisation_id == utilisateur.organisation_id)
            .order_by(JournalAudit.id.desc())
            .limit(limite)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": l.id,
            "horodatage": l.horodatage,
            "acteur": l.acteur,
            "action": l.action,
            "cible": l.cible,
            "detail": l.detail,
            "empreinte": l.empreinte,
        }
        for l in lignes
    ]


@routeur.get("/api/audit/verification")
def verifier_journal(
    utilisateur=Depends(exiger_role("technicien", "gerant")),
    session: Session = Depends(obtenir_session),
):
    entrees = lire_chaine(session, organisation_id=utilisateur.organisation_id)
    ok, incoherence = verifier_chaine(entrees)
    ajouter_audit(
        session,
        utilisateur.nom,
        "verification_chaine",
        "",
        {"ok": ok},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {
        "ok": ok,
        "entrees": len(entrees),
        "premiere_incoherence": incoherence,
        "derniere_empreinte": entrees[-1]["empreinte"] if entrees else None,
    }


@routeur.get("/api/parametres/notifications")
def lire_parametres_notifications(
    utilisateur=Depends(exiger_role("technicien", "gerant")),
    session: Session = Depends(obtenir_session),
):
    org = session.get(Organisation, utilisateur.organisation_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation introuvable")
    return {
        "organisation_id": org.id,
        "nom": org.nom,
        "plan": org.plan,
        "quota_postes": org.quota_postes,
        "telegram_chat_ids": org.telegram_chat_ids,
        "a_bot_token_perso": bool(org.telegram_bot_token_chiffre),
        "intervalle_secondes": org.intervalle_secondes,
    }


@routeur.post("/api/parametres/notifications")
def modifier_parametres_notifications(
    donnees: ParametresNotifications,
    utilisateur=Depends(exiger_role("technicien", "gerant")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    if not verifier_action_sensible(session, utilisateur, donnees.code):
        raise HTTPException(status_code=403, detail="Code incorrect")
    org = session.get(Organisation, utilisateur.organisation_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation introuvable")
    chats = ",".join(c.strip() for c in donnees.telegram_chat_ids.split(",") if c.strip())
    org.telegram_chat_ids = chats
    org.intervalle_secondes = donnees.intervalle_secondes
    if donnees.telegram_bot_token is not None:
        jeton = donnees.telegram_bot_token.strip()
        org.telegram_bot_token_chiffre = chiffrer_secret(jeton) if jeton else None
    ajouter_audit(
        session,
        utilisateur.nom,
        "notifications_modifiees",
        org.id,
        {
            "chat_ids_configures": bool(chats),
            "bot_token_perso": bool(org.telegram_bot_token_chiffre),
            "intervalle_secondes": org.intervalle_secondes,
        },
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {
        "telegram_chat_ids": org.telegram_chat_ids,
        "a_bot_token_perso": bool(org.telegram_bot_token_chiffre),
        "intervalle_secondes": org.intervalle_secondes,
    }
