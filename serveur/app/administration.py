import ipaddress

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .acces import exiger_role, utilisateur_courant, verifier_action_sensible, verifier_csrf
from .audit import ajouter_audit, lire_chaine
from .chaine import verifier_chaine
from .db import AdresseProtegee, JournalAudit
from .protocole import obtenir_session

routeur = APIRouter()


class NouvelleProtegee(BaseModel):
    reseau: str = Field(min_length=1, max_length=64)
    note: str = Field(default="", max_length=120)


class Suppression(BaseModel):
    code: str = Field(min_length=6, max_length=6)


@routeur.get("/api/protegees")
def lister_protegees(utilisateur=Depends(utilisateur_courant), session: Session = Depends(obtenir_session)):
    lignes = session.execute(select(AdresseProtegee).order_by(AdresseProtegee.id)).scalars().all()
    return [{"id": p.id, "reseau": p.reseau, "note": p.note, "cree_par": p.cree_par} for p in lignes]


@routeur.post("/api/protegees")
def ajouter_protegee(
    donnees: NouvelleProtegee,
    utilisateur=Depends(exiger_role("technicien")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    try:
        reseau = str(ipaddress.ip_network(donnees.reseau.strip(), strict=False))
    except ValueError:
        raise HTTPException(status_code=422, detail="Adresse ou réseau invalide")
    try:
        session.add(AdresseProtegee(reseau=reseau, note=donnees.note, cree_par=utilisateur.nom))
        ajouter_audit(session, utilisateur.nom, "protegee_ajoutee", reseau, {"note": donnees.note})
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Déjà protégée")
    return {"reseau": reseau}


@routeur.post("/api/protegees/{ident}/supprimer")
def supprimer_protegee(
    ident: int,
    demande: Suppression,
    utilisateur=Depends(exiger_role("technicien")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    if not verifier_action_sensible(session, utilisateur, demande.code):
        raise HTTPException(status_code=403, detail="Code incorrect")
    ligne = session.get(AdresseProtegee, ident)
    if ligne is None:
        raise HTTPException(status_code=404, detail="Introuvable")
    ajouter_audit(session, utilisateur.nom, "protegee_supprimee", ligne.reseau, {})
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
    lignes = session.execute(select(JournalAudit).order_by(JournalAudit.id.desc()).limit(limite)).scalars().all()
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
    entrees = lire_chaine(session)
    ok, incoherence = verifier_chaine(entrees)
    ajouter_audit(session, utilisateur.nom, "verification_chaine", "", {"ok": ok})
    session.commit()
    return {
        "ok": ok,
        "entrees": len(entrees),
        "premiere_incoherence": incoherence,
        "derniere_empreinte": entrees[-1]["empreinte"] if entrees else None,
    }
