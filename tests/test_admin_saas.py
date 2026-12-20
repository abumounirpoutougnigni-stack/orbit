import os
from datetime import datetime, timedelta, timezone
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

from serveur.app.acces import (
    _DERNIERS_CODES_TOTP,
    DemandeConnexion,
    _session_courante,
    chiffrer_totp,
    connexion,
    empreinte,
    exiger_role,
    hacher_mot_de_passe,
)
from serveur.app.admin_saas import (
    ConfirmationAdmin,
    ModificationAgent,
    ModificationOrganisation,
    ModificationUtilisateur,
    activite_plateforme,
    apercu_plateforme,
    details_organisation,
    modifier_agent_admin,
    modifier_organisation,
    modifier_utilisateur_admin,
    supprimer_organisation,
)
from serveur.app.db import ORGANISATION_DEFAUT, Base, Organisation, SessionWeb, Utilisateur
from serveur.app.enrolement import DemandeEnrolement, DemandeJetonMasse, creer_jeton_masse, enroler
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


def test_suspension_entreprise_bloque_connexion_session_et_enrolement():
    Fabrique = _fabrique_test()
    with Fabrique() as s:
        s.add(Organisation(id=ORGANISATION_DEFAUT, nom="Orbit Principal", plan="serenite", quota_postes=50))
        secret_admin = pyotp.random_base32()
        admin = Utilisateur(
            organisation_id=ORGANISATION_DEFAUT,
            nom="admin",
            mot_de_passe_hash=hacher_mot_de_passe("MotDePasseSolide!237"),
            role="superadmin",
            totp_secret_chiffre=chiffrer_totp(secret_admin),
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
        user_pme = s.query(Utilisateur).filter_by(nom="pharma.plateau").one()

        # Connexion normale avant suspension
        resp = Response()
        connexion(
            DemandeConnexion(
                nom="pharma.plateau",
                mot_de_passe="MotDePasseSolide!237",
                code_totp=pyotp.TOTP(pme["totp_secret"]).now(),
            ),
            _fake_request(),
            resp,
            s,
        )
        # Simuler un jeton de session existant + un jeton d'enrôlement
        jeton_session = "session-pme-active-123"
        s.add(
            SessionWeb(
                empreinte=empreinte(jeton_session),
                utilisateur_id=user_pme.id,
                csrf_token="csrf",
                expire_le=datetime.now(timezone.utc) + timedelta(hours=1),
            )
        )
        s.commit()
        jeton_enrol = creer_jeton_masse(
            DemandeJetonMasse(max_utilisations=3, heures_validite=24), user_pme, None, s
        )["jeton"]

        # L'admin suspend l'entreprise
        _DERNIERS_CODES_TOTP.clear()
        modifier_organisation(
            pme["organisation_id"],
            ModificationOrganisation(actif=False, code=pyotp.TOTP(secret_admin).now()),
            utilisateur=admin,
            _csrf=None,
            session=s,
        )

        # 1. Les sessions actives de la PME sont supprimées
        assert s.query(SessionWeb).filter_by(utilisateur_id=user_pme.id).count() == 0

        # 2. Nouvelle connexion refusée (403)
        _DERNIERS_CODES_TOTP.clear()
        with pytest.raises(HTTPException) as exc_conn:
            connexion(
                DemandeConnexion(
                    nom="pharma.plateau",
                    mot_de_passe="MotDePasseSolide!237",
                    code_totp=pyotp.TOTP(pme["totp_secret"]).now(),
                ),
                _fake_request(),
                Response(),
                s,
            )
        assert exc_conn.value.status_code == 403

        # 3. Enrôlement d'un nouveau poste refusé (403)
        with pytest.raises(HTTPException) as exc_enrol:
            enroler(DemandeEnrolement(jeton=jeton_enrol, nom="PC-PHARMA"), _fake_request(), s)
        assert exc_enrol.value.status_code == 403

        # 4. Même une session réinjectée est bloquée par _session_courante
        s.add(
            SessionWeb(
                empreinte=empreinte("session-forcee"),
                utilisateur_id=user_pme.id,
                csrf_token="csrf",
                expire_le=datetime.now(timezone.utc) + timedelta(hours=1),
            )
        )
        s.commit()
        with pytest.raises(HTTPException) as exc_sess:
            _session_courante(orbit_session="session-forcee", session=s)
        assert exc_sess.value.status_code == 403

        # 5. L'admin réactive en abonnement payé -> reconnexion OK
        _DERNIERS_CODES_TOTP.clear()
        maj = modifier_organisation(
            pme["organisation_id"],
            ModificationOrganisation(
                plan="serenite",
                quota_postes=25,
                activer_abonnement=True,
                code=pyotp.TOTP(secret_admin).now(),
            ),
            utilisateur=admin,
            _csrf=None,
            session=s,
        )
        assert maj["actif"] is True
        assert maj["date_fin_essai"] is None

        _DERNIERS_CODES_TOTP.clear()
        ok = connexion(
            DemandeConnexion(
                nom="pharma.plateau",
                mot_de_passe="MotDePasseSolide!237",
                code_totp=pyotp.TOTP(pme["totp_secret"]).now(),
            ),
            _fake_request(),
            Response(),
            s,
        )
        assert ok["organisation_id"] == pme["organisation_id"]


def test_superadmin_details_utilisateur_agent_et_suppression():
    Fabrique = _fabrique_test()
    with Fabrique() as s:
        s.add(Organisation(id=ORGANISATION_DEFAUT, nom="Orbit Principal", plan="serenite", quota_postes=50))
        secret = pyotp.random_base32()
        admin = Utilisateur(
            organisation_id=ORGANISATION_DEFAUT,
            nom="admin",
            mot_de_passe_hash=hacher_mot_de_passe("MotDePasseSolide!237"),
            role="superadmin",
            totp_secret_chiffre=chiffrer_totp(secret),
        )
        s.add(admin)
        s.commit()
        s.refresh(admin)

        pme = inscrire_pme(
            DemandeInscription(
                nom_entreprise="Garage Test",
                identifiant="garage.test",
                mot_de_passe="MotDePasseSolide!237",
            ),
            _fake_request(),
            s,
        )
        user_pme = s.query(Utilisateur).filter_by(nom="garage.test").one()
        jeton = creer_jeton_masse(
            DemandeJetonMasse(max_utilisations=2, heures_validite=24), user_pme, None, s
        )["jeton"]
        enr = enroler(DemandeEnrolement(jeton=jeton, nom="PC-GARAGE"), _fake_request(), s)

        det = details_organisation(pme["organisation_id"], utilisateur=admin, session=s)
        assert len(det["utilisateurs"]) == 1
        assert len(det["agents"]) == 1

        _DERNIERS_CODES_TOTP.clear()
        modifier_utilisateur_admin(
            user_pme.id,
            ModificationUtilisateur(actif=False, deverrouiller=True, code=pyotp.TOTP(secret).now()),
            utilisateur=admin,
            _csrf=None,
            session=s,
        )
        assert s.get(Utilisateur, user_pme.id).actif is False

        _DERNIERS_CODES_TOTP.clear()
        modifier_agent_admin(
            enr["agent_id"],
            ModificationAgent(actif=False, code=pyotp.TOTP(secret).now()),
            utilisateur=admin,
            _csrf=None,
            session=s,
        )
        assert details_organisation(pme["organisation_id"], utilisateur=admin, session=s)["agents"][0]["actif"] is False

        _DERNIERS_CODES_TOTP.clear()
        supprimer_organisation(
            pme["organisation_id"],
            ConfirmationAdmin(code=pyotp.TOTP(secret).now()),
            utilisateur=admin,
            _csrf=None,
            session=s,
        )
        assert apercu_plateforme(utilisateur=admin, session=s)["totaux"]["organisations"] == 0
        assert len(activite_plateforme(limite=10, utilisateur=admin, session=s)) >= 1
