import os
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import pyotp
from fastapi import HTTPException, Response
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Garantir les clés de test avant l'import des modules serveur
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CLE_FERNET", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
os.environ.setdefault("CLE_AGENTS", "00" * 32)

from serveur.app.acces import (
    _DERNIERS_CODES_TOTP,
    DemandeConnexion,
    chiffrer_totp,
    connexion,
    hacher_mot_de_passe,
)
from serveur.app.administration import (
    NouvelleProtegee,
    ParametresNotifications,
    ajouter_protegee,
    lire_parametres_notifications,
    lister_protegees,
    modifier_parametres_notifications,
)
from serveur.app.audit import ajouter_audit, lire_chaine
from serveur.app.catalogue import charger_regles
from serveur.app.chaine import GENESE, verifier_chaine
from serveur.app.db import (
    Agent,
    Alerte,
    Base,
    Evenement,
    Organisation,
    ParametreRegle,
    Utilisateur,
)
from serveur.app.enrolement import (
    DemandeEnrolement,
    DemandeJetonMasse,
    creer_jeton_masse,
    enroler,
)
from serveur.app.main import detail_alerte, lister_alertes
from serveur.app.moteur import cycle
from serveur.app.notification import _dernieres_par_org, notifier_organisation


def _fabrique_test():
    moteur = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(moteur)
    return sessionmaker(bind=moteur)


def _fake_request(host="127.0.0.1"):
    return SimpleNamespace(client=SimpleNamespace(host=host))


def _creer_org_et_gerant(session, org_id: str, nom_org: str, nom_user: str, quota: int = 5):
    secret_totp = pyotp.random_base32()
    session.add(
        Organisation(
            id=org_id,
            nom=nom_org,
            plan="essentiel",
            quota_postes=quota,
            telegram_chat_ids=f"chat-{org_id}",
            intervalle_secondes=5,
        )
    )
    user = Utilisateur(
        organisation_id=org_id,
        nom=nom_user,
        mot_de_passe_hash=hacher_mot_de_passe("MotDePasseSolide!237"),
        role="gerant",
        totp_secret_chiffre=chiffrer_totp(secret_totp),
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user, secret_totp


def test_isolation_chaines_audit_par_organisation():
    Fabrique = _fabrique_test()
    with Fabrique() as s:
        s.add(Organisation(id="org-a", nom="Alpha"))
        s.add(Organisation(id="org-b", nom="Beta"))
        s.commit()

        ajouter_audit(s, "alice", "connexion", "10.0.0.1", {}, organisation_id="org-a")
        ajouter_audit(s, "bob", "connexion", "10.0.0.2", {}, organisation_id="org-b")
        ajouter_audit(s, "alice", "ordre_cree", "ord-1", {}, organisation_id="org-a")
        s.commit()

        chaine_a = lire_chaine(s, organisation_id="org-a")
        chaine_b = lire_chaine(s, organisation_id="org-b")

        assert len(chaine_a) == 2
        assert len(chaine_b) == 1
        assert chaine_a[0]["precedente"] == GENESE
        assert chaine_b[0]["precedente"] == GENESE
        assert verifier_chaine(chaine_a) == (True, None)
        assert verifier_chaine(chaine_b) == (True, None)


def test_isolation_moteur_et_parametres_regles():
    Fabrique = _fabrique_test()
    regles = charger_regles()
    maintenant = datetime.now(timezone.utc)
    with Fabrique() as s:
        s.add(Organisation(id="org-a", nom="Alpha"))
        s.add(Organisation(id="org-b", nom="Beta"))
        s.add(Agent(agent_id="pc-a1", organisation_id="org-a", nom="PC-A1", derniere_activite=maintenant))
        s.add(Agent(agent_id="pc-b1", organisation_id="org-b", nom="PC-B1", derniere_activite=maintenant))
        # Alpha désactive auth-bruteforce-01, Beta la garde active
        s.add(
            ParametreRegle(
                organisation_id="org-a",
                regle_id="auth-bruteforce-01",
                active=False,
                seuil=5,
                fenetre_secondes=60,
                mode_observation=False,
                modifie_par="alice",
            )
        )
        for i in range(6):
            s.add(
                Evenement(
                    id_evenement=f"evt-a-{i}",
                    organisation_id="org-a",
                    agent_id="pc-a1",
                    horodatage=maintenant,
                    recu_le=maintenant,
                    source="windows",
                    code="4625",
                    champs={"ip_source": "203.0.113.10", "compte": "admin"},
                )
            )
            s.add(
                Evenement(
                    id_evenement=f"evt-b-{i}",
                    organisation_id="org-b",
                    agent_id="pc-b1",
                    horodatage=maintenant,
                    recu_le=maintenant,
                    source="windows",
                    code="4625",
                    champs={"ip_source": "203.0.113.20", "compte": "admin"},
                )
            )
        s.commit()

        nouvelles = cycle(s, regles, maintenant=maintenant)
        orgs_alertes = {a.organisation_id for a in nouvelles}
        assert orgs_alertes == {"org-b"}


def test_isolation_api_alertes_protegees_et_telegram():
    Fabrique = _fabrique_test()
    with Fabrique() as s:
        alice, totp_a = _creer_org_et_gerant(s, "org-a", "Alpha SARL", "alice")
        bob, totp_b = _creer_org_et_gerant(s, "org-b", "Beta SA", "bob")
        alerte_a = Alerte(
            organisation_id="org-a",
            regle_id="auth-bruteforce-01",
            agent_id="pc-a1",
            cle="203.0.113.10",
            gravite="haute",
            parametres={"ip_source": "203.0.113.10"},
        )
        s.add(alerte_a)
        s.commit()
        alerte_a_id = alerte_a.id

        # Connexion d'Alice (org-a)
        res_a = connexion(
            DemandeConnexion(nom="alice", mot_de_passe="MotDePasseSolide!237", code_totp=pyotp.TOTP(totp_a).now()),
            _fake_request(),
            Response(),
            s,
        )
        assert res_a["organisation_id"] == "org-a"

        # Alpha ajoute 192.168.1.1/32 et voit son alerte
        r_prot_a = ajouter_protegee(NouvelleProtegee(reseau="192.168.1.1", note="Passerelle Alpha"), alice, None, s)
        assert r_prot_a["reseau"] == "192.168.1.1/32"
        assert len(lister_alertes(limite=50, _utilisateur=alice, session=s)) == 1

        # Mise à jour des paramètres Telegram d'Alpha (TOTP neuf)
        _DERNIERS_CODES_TOTP.clear()
        r_notif = modifier_parametres_notifications(
            ParametresNotifications(
                telegram_chat_ids="998877, 112233",
                telegram_bot_token="123456:TOKEN_ALPHA",
                intervalle_secondes=10,
                code=pyotp.TOTP(totp_a).now(),
            ),
            alice,
            None,
            s,
        )
        assert r_notif["telegram_chat_ids"] == "998877,112233"
        assert r_notif["a_bot_token_perso"] is True
        assert r_notif["intervalle_secondes"] == 10

        # Connexion de Bob (org-b)
        res_b = connexion(
            DemandeConnexion(nom="bob", mot_de_passe="MotDePasseSolide!237", code_totp=pyotp.TOTP(totp_b).now()),
            _fake_request(),
            Response(),
            s,
        )
        assert res_b["organisation_id"] == "org-b"

        # Bob ne doit voir ni les alertes ni les réseaux protégés d'Alpha
        assert lister_alertes(limite=50, _utilisateur=bob, session=s) == []
        with pytest.raises(HTTPException) as exc:
            detail_alerte(alerte_a_id, _utilisateur=bob, session=s)
        assert exc.value.status_code == 404
        assert lister_protegees(bob, s) == []

        # Bob peut protéger la même IP 192.168.1.1/32 dans sa propre organisation
        r_prot_b = ajouter_protegee(NouvelleProtegee(reseau="192.168.1.1", note="Passerelle Beta"), bob, None, s)
        assert r_prot_b["reseau"] == "192.168.1.1/32"
        assert len(lister_protegees(bob, s)) == 1

        # Lecture des paramètres de notification de Beta (isolés d'Alpha)
        params_b = lire_parametres_notifications(bob, s)
        assert params_b["organisation_id"] == "org-b"
        assert params_b["telegram_chat_ids"] == "chat-org-b"
        assert params_b["a_bot_token_perso"] is False


def test_enrolement_masse_et_quota_postes():
    Fabrique = _fabrique_test()
    with Fabrique() as s:
        alice, _ = _creer_org_et_gerant(s, "org-a", "Alpha SARL", "alice", quota=2)
        r_jeton = creer_jeton_masse(
            DemandeJetonMasse(max_utilisations=5, heures_validite=24), alice, None, s
        )
        jeton = r_jeton["jeton"]

        # 2 postes autorisés par quota_postes=2
        r1 = enroler(DemandeEnrolement(jeton=jeton, nom="PC-COMPTA"), _fake_request(), s)
        assert r1["agent_id"].startswith("pc-compta-")
        r2 = enroler(DemandeEnrolement(jeton=jeton, nom="PC-CAISSE"), _fake_request(), s)
        assert r2["agent_id"].startswith("pc-caisse-")

        # 3e poste refusé par quota
        with pytest.raises(HTTPException) as exc:
            enroler(DemandeEnrolement(jeton=jeton, nom="PC-DIRECTION"), _fake_request(), s)
        assert exc.value.status_code == 403


def test_notifications_telegram_isolees_par_organisation():
    _dernieres_par_org.clear()
    appels = []

    class FakeResp:
        status_code = 200

    def fake_post(url, json=None, timeout=10):
        appels.append((url, json["chat_id"], json["text"]))
        return FakeResp()

    with patch("serveur.app.notification.httpx.post", side_effect=fake_post):
        ok_a = notifier_organisation(
            "org-a", gravite="critique", jeton_perso="TOKEN_A", chat_ids_perso="111,222"
        )
        # org-b ne doit PAS être bloquée par l'anti-répétition d'org-a
        ok_b = notifier_organisation(
            "org-b", gravite="haute", jeton_perso="TOKEN_B", chat_ids_perso="333"
        )
        # Une seconde alerte immédiate sur org-a est bien filtrée par anti-répétition
        ok_a_bis = notifier_organisation(
            "org-a", gravite="critique", jeton_perso="TOKEN_A", chat_ids_perso="111"
        )

    assert ok_a is True
    assert ok_b is True
    assert ok_a_bis is False
    assert len(appels) == 3
    assert (
        "https://api.telegram.org/botTOKEN_A/sendMessage",
        "111",
        "[CRITIQUE] Vous avez un message important. Ouvrez votre tableau de bord.",
    ) in appels
    assert (
        "https://api.telegram.org/botTOKEN_B/sendMessage",
        "333",
        "[HAUTE] Vous avez un message important. Ouvrez votre tableau de bord.",
    ) in appels
