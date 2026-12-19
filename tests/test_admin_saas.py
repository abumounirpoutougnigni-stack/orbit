import os
from types import SimpleNamespace

import pyotp
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CLE_FERNET", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
os.environ.setdefault("CLE_AGENTS", "00" * 32)

from serveur.app.acces import chiffrer_totp, exiger_role, hacher_mot_de_passe
from serveur.app.admin_saas import (
    ModificationOrganisation,
    activite_plateforme,
    apercu_plateforme,
    modifier_organisation,
)
from serveur.app.db import ORGANISATION_DEFAUT, Base, Organisation, Utilisateur
from serveur.app.saas import DemandeInscription, inscrire_pme


def _fabrique_test():
    moteur = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(moteur)
    return sessionmaker(bind=moteur)


def _fake_request():
    return SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), base_url="https://api.orbit.cm/")


def test_seul_superadmin_accede_a_admin_saas():
    dep = exiger_role("superadmin")
    with pytest.raises(HTTPException) as exc:
        dep(SimpleNamespace(role="technicien"))
    assert exc.value.status_code == 403

    with pytest.raises(HTTPException) as exc2:
        dep(SimpleNamespace(role="gerant"))
    assert exc2.value.status_code == 403

    admin = SimpleNamespace(role="superadmin")
    assert dep(admin) is admin


def test_superadmin_apercu_et_modification_organisation():
    Fabrique = _fabrique_test()
    with Fabrique() as s:
        s.add(Organisation(id=ORGANISATION_DEFAUT, nom="Orbit Principal", plan="serenite", quota_postes=50))
        secret = pyotp.random_base32()
        admin = Utilisateur(
            organisation_id=ORGANISATION_DEFAUT,
            nom="mounir",
            mot_de_passe_hash=hacher_mot_de_passe("MotDePasseSolide!237"),
            role="superadmin",
            totp_secret_chiffre=chiffrer_totp(secret),
        )
        s.add(admin)
        s.commit()
        s.refresh(admin)

        pme = inscrire_pme(
            DemandeInscription(
                nom_entreprise="Pharmacie du Plateau",
                identifiant="pharma.plateau",
                mot_de_passe="MotDePasseSolide!237",
                plan="essentiel",
            ),
            _fake_request(),
            s,
        )

        apercu = apercu_plateforme(utilisateur=admin, session=s)
        assert apercu["totaux"]["organisations"] == 1
        noms = {o["nom"] for o in apercu["organisations"]}
        assert noms == {"Pharmacie du Plateau"}

        maj = modifier_organisation(
            pme["organisation_id"],
            ModificationOrganisation(
                plan="serenite",
                quota_postes=25,
                actif=False,
                prolonger_essai_jours=10,
                code=pyotp.TOTP(secret).now(),
            ),
            utilisateur=admin,
            _csrf=None,
            session=s,
        )
        assert maj["plan"] == "serenite"
        assert maj["quota_postes"] == 25
        assert maj["actif"] is False

        activite = activite_plateforme(limite=10, utilisateur=admin, session=s)
        actions = [a["action"] for a in activite]
        assert "admin_org_modifiee" in actions
        assert "organisation_creee" in actions
