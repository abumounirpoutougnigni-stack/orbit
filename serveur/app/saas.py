import base64
import io
import ipaddress
import json
import os
import re
import secrets
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.parse import urlparse

import pyotp
import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .acces import (
    chiffrer_totp,
    empreinte,
    exiger_role,
    hacher_mot_de_passe,
    limiter,
)
from .audit import ajouter_audit
from .db import (
    RACINE,
    CodeSecours,
    JetonEnrolementMasse,
    Organisation,
    Utilisateur,
)
from .protocole import agent_authentifie, obtenir_session

routeur = APIRouter()

QUOTAS_PAR_PLAN = {
    "essentiel": 5,
    "serenite": 20,
    "sur_site": 50,
}


class DemandeInscription(BaseModel):
    nom_entreprise: str = Field(min_length=2, max_length=120)
    identifiant: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9._@-]+$")
    mot_de_passe: str = Field(min_length=10, max_length=200)
    plan: Literal["essentiel", "serenite", "sur_site"] = "essentiel"
    telegram_chat_ids: str = Field(default="", max_length=500)


def _generer_qr_svg_data_uri(uri: str) -> str:
    img = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage)
    tampon = io.BytesIO()
    img.save(tampon)
    b64 = base64.b64encode(tampon.getvalue()).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def _slug_nom(nom: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", nom.strip()).strip("-")
    return slug[:32] or "pme"


@routeur.post("/api/saas/inscription")
def inscrire_pme(
    demande: DemandeInscription,
    request: Request,
    session: Session = Depends(obtenir_session),
):
    hote = request.client.host if request.client else "inconnu"
    limiter(f"inscription:{hote}", 10, 3600)

    existant = session.execute(
        select(Utilisateur.id).where(Utilisateur.nom == demande.identifiant)
    ).first()
    if existant is not None:
        raise HTTPException(status_code=409, detail="Cet identifiant est déjà utilisé")

    maintenant = datetime.now(timezone.utc)
    org_id = str(uuid.uuid4())
    quota = QUOTAS_PAR_PLAN[demande.plan]
    chats = ",".join(c.strip() for c in demande.telegram_chat_ids.split(",") if c.strip())

    org = Organisation(
        id=org_id,
        nom=demande.nom_entreprise.strip(),
        plan=demande.plan,
        quota_postes=quota,
        date_fin_essai=maintenant + timedelta(days=14),
        telegram_chat_ids=chats,
        intervalle_secondes=5,
    )
    session.add(org)

    secret_totp = pyotp.random_base32()
    utilisateur = Utilisateur(
        organisation_id=org_id,
        nom=demande.identifiant,
        mot_de_passe_hash=hacher_mot_de_passe(demande.mot_de_passe),
        role="gerant",
        totp_secret_chiffre=chiffrer_totp(secret_totp),
    )
    session.add(utilisateur)
    session.flush()

    codes_secours = [f"{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}" for _ in range(6)]
    for code in codes_secours:
        session.add(CodeSecours(utilisateur_id=utilisateur.id, empreinte=empreinte(code)))

    ajouter_audit(
        session,
        utilisateur.nom,
        "organisation_creee",
        org_id,
        {"plan": demande.plan, "quota_postes": quota},
        organisation_id=org_id,
    )
    session.commit()

    totp_uri = pyotp.TOTP(secret_totp).provisioning_uri(
        name=f"{utilisateur.nom} ({org.nom})",
        issuer_name="Orbit",
    )
    return {
        "organisation_id": org_id,
        "nom_entreprise": org.nom,
        "identifiant": utilisateur.nom,
        "plan": org.plan,
        "quota_postes": org.quota_postes,
        "date_fin_essai": org.date_fin_essai.isoformat(),
        "totp_secret": secret_totp,
        "totp_uri": totp_uri,
        "qr_svg_data_uri": _generer_qr_svg_data_uri(totp_uri),
        "codes_secours": codes_secours,
    }


def _est_url_publique(serveur_url: str) -> bool:
    hote = (urlparse(serveur_url).hostname or "").lower()
    if not hote or hote == "localhost":
        return False
    try:
        ipaddress.ip_address(hote)
        return False
    except ValueError:
        return True


def _construire_zip_installateur(jeton: str, serveur_url: str, intervalle: int) -> io.BytesIO:
    modele_zip = RACINE / "dist" / "Orbit-Agent-modele.zip"
    dossier_kit = RACINE / "dist" / "orbit-agent"
    tampon = io.BytesIO()
    exclure = {".env", "jeton_installation.txt"}
    if _est_url_publique(serveur_url):
        exclure.add("agent/ca.pem")

    if modele_zip.exists():
        with zipfile.ZipFile(modele_zip, "r") as src, zipfile.ZipFile(
            tampon, "w", compression=zipfile.ZIP_DEFLATED
        ) as dst:
            for item in src.infolist():
                if item.filename.replace("\\", "/") in exclure:
                    continue
                dst.writestr(item, src.read(item.filename))
            dst.writestr("jeton_installation.txt", jeton + "\n")
            dst.writestr(
                ".env",
                f"SERVEUR_URL={serveur_url}\nINTERVALLE_SECONDES={intervalle}\nDOSSIER_SURVEILLE=C:\\labo\\comptabilite_test\n",
            )
    elif dossier_kit.exists():
        with zipfile.ZipFile(tampon, "w", compression=zipfile.ZIP_DEFLATED) as dst:
            for chemin in dossier_kit.rglob("*"):
                if chemin.is_file():
                    rel = chemin.relative_to(dossier_kit).as_posix()
                    if rel in exclure:
                        continue
                    dst.write(chemin, rel)
            dst.writestr("jeton_installation.txt", jeton + "\n")
            dst.writestr(
                ".env",
                f"SERVEUR_URL={serveur_url}\nINTERVALLE_SECONDES={intervalle}\nDOSSIER_SURVEILLE=C:\\labo\\comptabilite_test\n",
            )
    else:
        raise HTTPException(
            status_code=503,
            detail="Modèle installateur absent : exécutez infra\\preparer-kit-agent.ps1 -AvecPythonEmbed -Zip",
        )

    tampon.seek(0)
    return tampon


def _resoudre_url_publique(request: Request) -> str:
    entetes = getattr(request, "headers", {}) or {}
    hote_transfere = (entetes.get("x-forwarded-host") or entetes.get("host") or "").split(",")[0].strip()
    proto = (entetes.get("x-forwarded-proto") or "").split(",")[0].strip() or "https"
    if hote_transfere:
        url_requete = f"{proto}://{hote_transfere}".rstrip("/")
        if _est_url_publique(url_requete):
            return url_requete
    return (os.getenv("URL_PUBLIQUE_API") or str(request.base_url)).rstrip("/")


@routeur.get("/api/agents/telecharger-installateur")
def telecharger_installateur(
    request: Request,
    utilisateur=Depends(exiger_role("technicien", "gerant")),
    session: Session = Depends(obtenir_session),
):
    org = session.get(Organisation, utilisateur.organisation_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation introuvable")

    jeton = secrets.token_urlsafe(24)
    expire_le = datetime.now(timezone.utc) + timedelta(hours=24)
    session.add(
        JetonEnrolementMasse(
            organisation_id=org.id,
            empreinte=empreinte(jeton),
            cree_par=utilisateur.nom,
            max_utilisations=org.quota_postes,
            expire_le=expire_le,
        )
    )

    serveur_url = _resoudre_url_publique(request)
    tampon = _construire_zip_installateur(jeton, serveur_url, org.intervalle_secondes)

    ajouter_audit(
        session,
        utilisateur.nom,
        "installateur_telecharge",
        org.id,
        {"max_utilisations": org.quota_postes},
        organisation_id=org.id,
    )
    session.commit()

    nom_fichier = f"Orbit-Agent-{_slug_nom(org.nom)}.zip"
    return StreamingResponse(
        tampon,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{nom_fichier}"'},
    )


@routeur.get("/api/agent/mise-a-jour")
def verifier_mise_a_jour(agent=Depends(agent_authentifie)):
    manifeste = RACINE / "dist" / "orbit-agent-maj.json"
    archive = RACINE / "dist" / "orbit-agent-maj.zip"
    if not (manifeste.exists() and archive.exists()):
        return {"disponible": False}
    donnees = json.loads(manifeste.read_text(encoding="utf-8"))
    return {
        "disponible": True,
        "version": donnees["version"],
        "sha256": donnees["sha256"],
        "signature": donnees["signature"],
        "url": "/api/agent/mise-a-jour/archive",
    }


@routeur.get("/api/agent/mise-a-jour/archive")
def telecharger_archive_maj(agent=Depends(agent_authentifie)):
    archive = RACINE / "dist" / "orbit-agent-maj.zip"
    if not archive.exists():
        raise HTTPException(status_code=404, detail="Aucune mise à jour disponible")
    return FileResponse(archive, media_type="application/zip", filename="orbit-agent-maj.zip")
