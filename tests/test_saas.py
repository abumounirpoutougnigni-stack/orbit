import asyncio
import io
import os
import zipfile
from types import SimpleNamespace

import pyotp
import pytest
from fastapi import HTTPException, Response
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CLE_FERNET", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
os.environ.setdefault("CLE_AGENTS", "00" * 32)

from serveur.app.acces import DemandeConnexion, connexion
from serveur.app.db import Base, JetonEnrolementMasse, Organisation, Utilisateur
from serveur.app.enrolement import DemandeEnrolement, enroler
from serveur.app.saas import DemandeInscription, inscrire_pme, telecharger_installateur
import serveur.app.saas as saas_mod


def _fabrique_test():
    moteur = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(moteur)
    return sessionmaker(bind=moteur)


def _fake_request(host="127.0.0.1", base_url="https://api.orbit.cm/"):
    return SimpleNamespace(client=SimpleNamespace(host=host), base_url=base_url)


def test_inscription_saas_cree_org_totp_et_permet_connexion():
    Fabrique = _fabrique_test()
    with Fabrique() as s:
        res = inscrire_pme(
            DemandeInscription(
                nom_entreprise="Boulangerie du Centre",
                identifiant="jean.kamga",
                mot_de_passe="MotDePasseSolide!237",
                plan="serenite",
                telegram_chat_ids="6062339199",
            ),
            _fake_request(),
            s,
        )
        assert res["quota_postes"] == 20
        assert res["qr_svg_data_uri"].startswith("data:image/svg+xml;base64,")
        assert len(res["codes_secours"]) == 6

        org = s.get(Organisation, res["organisation_id"])
        assert org is not None
        assert org.telegram_chat_ids == "6062339199"
        assert org.date_fin_essai is not None

        # Doublon refusé
        with pytest.raises(HTTPException) as exc:
            inscrire_pme(
                DemandeInscription(
                    nom_entreprise="Autre PME",
                    identifiant="jean.kamga",
                    mot_de_passe="MotDePasseSolide!237",
                ),
                _fake_request(),
                s,
            )
        assert exc.value.status_code == 409

        # Connexion immédiate avec le secret TOTP généré
        code = pyotp.TOTP(res["totp_secret"]).now()
        auth = connexion(
            DemandeConnexion(nom="jean.kamga", mot_de_passe="MotDePasseSolide!237", code_totp=code),
            _fake_request(),
            Response(),
            s,
        )
        assert auth["organisation_id"] == res["organisation_id"]
        assert auth["role"] == "gerant"


def test_telecharger_installateur_injecte_jeton_et_env(tmp_path, monkeypatch):
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    modele_zip = dist_dir / "Orbit-Agent-modele.zip"
    with zipfile.ZipFile(modele_zip, "w") as z:
        z.writestr("installer.bat", "@echo off\n")
        z.writestr("agent/agent.py", "# orbit\n")

    monkeypatch.setattr(saas_mod, "RACINE", tmp_path)
    monkeypatch.setenv("URL_PUBLIQUE_API", "https://api.orbit.cm")

    Fabrique = _fabrique_test()
    with Fabrique() as s:
        res = inscrire_pme(
            DemandeInscription(
                nom_entreprise="Clinique Espoir",
                identifiant="dr.mbarga",
                mot_de_passe="MotDePasseSolide!237",
                plan="essentiel",
            ),
            _fake_request(),
            s,
        )
        user = s.query(Utilisateur).filter_by(nom="dr.mbarga").one()

        resp = telecharger_installateur(_fake_request(), utilisateur=user, session=s)
        assert resp.media_type == "application/zip"
        assert "Orbit-Agent-Clinique-Espoir.zip" in resp.headers["Content-Disposition"]

        async def _lire():
            morceaux = []
            async for chunk in resp.body_iterator:
                morceaux.append(chunk)
            return b"".join(morceaux)

        contenu = asyncio.run(_lire())
        with zipfile.ZipFile(io.BytesIO(contenu), "r") as z:
            assert "jeton_installation.txt" in z.namelist()
            assert ".env" in z.namelist()
        assert s.query(JetonEnrolementMasse).filter_by(organisation_id=res["organisation_id"]).count() == 1


def test_zip_installateur_contient_jeton_enrolable(tmp_path, monkeypatch):
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    with zipfile.ZipFile(dist_dir / "Orbit-Agent-modele.zip", "w") as z:
        z.writestr("installer.bat", "@echo off\n")

    monkeypatch.setattr(saas_mod, "RACINE", tmp_path)

    Fabrique = _fabrique_test()
    with Fabrique() as s:
        res = inscrire_pme(
            DemandeInscription(
                nom_entreprise="Garage Auto",
                identifiant="paul.ndongo",
                mot_de_passe="MotDePasseSolide!237",
            ),
            _fake_request(),
            s,
        )
        tampon = saas_mod._construire_zip_installateur("jeton-test-1234567890123456", "https://api.orbit.cm", 7)
        with zipfile.ZipFile(io.BytesIO(tampon.read()), "r") as z:
            noms = set(z.namelist())
            assert {"installer.bat", "jeton_installation.txt", ".env"}.issubset(noms)
            assert z.read("jeton_installation.txt").decode().strip() == "jeton-test-1234567890123456"
            env_txt = z.read(".env").decode()
            assert "SERVEUR_URL=https://api.orbit.cm" in env_txt
            assert "INTERVALLE_SECONDES=7" in env_txt
