import os
import time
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

from agent.bouclier import CoffreFort
from agent.fichiers import GestionnaireSurveillance, resoudre_chemins
from serveur.app.acces import _DERNIERS_CODES_TOTP, chiffrer_totp, hacher_mot_de_passe
from serveur.app.admin_saas import apercu_plateforme, details_organisation
from serveur.app.db import ORGANISATION_DEFAUT, Agent, Base, Organisation, Utilisateur
from serveur.app.dossiers import (
    ActionDossierTOTP,
    NouveauDossierSurveille,
    ajouter_dossier,
    changer_etat_dossier,
    dossiers_pour_agent,
    lister_dossiers,
    supprimer_dossier,
)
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


def test_dossiers_surveilles_isolation_et_agent_sync():
    Fabrique = _fabrique_test()
    with Fabrique() as s:
        s.add(Organisation(id=ORGANISATION_DEFAUT, nom="Orbit", plan="serenite", quota_postes=50))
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

        pme_a = inscrire_pme(
            DemandeInscription(
                nom_entreprise="Alpha",
                identifiant="alice",
                mot_de_passe="MotDePasseSolide!237",
            ),
            _fake_request(),
            s,
        )
        pme_b = inscrire_pme(
            DemandeInscription(
                nom_entreprise="Beta",
                identifiant="bob",
                mot_de_passe="MotDePasseSolide!237",
            ),
            _fake_request(),
            s,
        )
        alice = s.query(Utilisateur).filter_by(nom="alice").one()
        bob = s.query(Utilisateur).filter_by(nom="bob").one()

        a1 = Agent(agent_id="pc-a1", organisation_id=pme_a["organisation_id"], nom="PC-A1")
        a2 = Agent(agent_id="pc-a2", organisation_id=pme_a["organisation_id"], nom="PC-A2")
        s.add_all([a1, a2])
        s.commit()

        # Alice ajoute un dossier global + un fichier ciblé uniquement sur pc-a1
        d1 = ajouter_dossier(
            NouveauDossierSurveille(
                chemin=r"C:\Comptabilite",
                libelle="Compta",
                utilisateurs_autorises="alice, compta",
            ),
            alice,
            None,
            s,
        )
        d2 = ajouter_dossier(
            NouveauDossierSurveille(
                chemin=r"D:\Paie\salaires.xlsx",
                libelle="Paie",
                agent_id="pc-a1",
                utilisateurs_autorises="direction",
            ),
            alice,
            None,
            s,
        )
        assert len(lister_dossiers(alice, s)) == 2

        # Bob ne voit rien d'Alpha et peut ajouter le même chemin chez Beta
        assert lister_dossiers(bob, s) == []
        ajouter_dossier(NouveauDossierSurveille(chemin=r"C:\Comptabilite"), bob, None, s)

        # Synchro agent : pc-a1 reçoit 2 cibles, pc-a2 n'en reçoit que 1
        assert len(dossiers_pour_agent(a1, s)) == 2
        assert len(dossiers_pour_agent(a2, s)) == 1

        # Bob ne peut pas supprimer un dossier d'Alpha
        _DERNIERS_CODES_TOTP.clear()
        with pytest.raises(HTTPException) as exc:
            supprimer_dossier(d1["id"], ActionDossierTOTP(code=pyotp.TOTP(pme_b["totp_secret"]).now()), bob, None, s)
        assert exc.value.status_code == 404

        # Alice met en pause d2 -> pc-a1 ne reçoit plus que d1
        _DERNIERS_CODES_TOTP.clear()
        changer_etat_dossier(
            d2["id"], ActionDossierTOTP(actif=False, code=pyotp.TOTP(pme_a["totp_secret"]).now()), alice, None, s
        )
        assert len(dossiers_pour_agent(a1, s)) == 1

        # Super-admin voit le compteur et les détails
        apercu = apercu_plateforme(utilisateur=admin, session=s)
        par_nom = {o["nom"]: o for o in apercu["organisations"]}
        assert par_nom["Alpha"]["nb_dossiers_surveilles"] == 1
        assert par_nom["Beta"]["nb_dossiers_surveilles"] == 1
        assert len(details_organisation(pme_a["organisation_id"], utilisateur=admin, session=s)["dossiers_surveilles"]) == 2


def test_gestionnaire_surveillance_dossier_et_fichier_isole(tmp_path):
    dossier = tmp_path / "compta"
    dossier.mkdir()
    parent_autre = tmp_path / "autre"
    parent_autre.mkdir()
    fichier_cible = parent_autre / "secret.txt"
    fichier_cible.write_text("confidentiel", encoding="utf-8")
    fichier_ignore = parent_autre / "bruit.txt"
    fichier_ignore.write_text("normal", encoding="utf-8")

    g = GestionnaireSurveillance("pc-test", coffre=CoffreFort(tmp_path / "vault"))
    try:
        actifs = g.synchroniser(
            [
                {"chemin": str(dossier), "libelle": "Compta", "utilisateurs_autorises": ["alice"]},
                {"chemin": str(fichier_cible), "libelle": "Secret", "utilisateurs_autorises": ["direction"]},
            ]
        )
        assert len(actifs) == 2
        time.sleep(0.3)

        (dossier / "facture.txt").write_text("facture 1", encoding="utf-8")
        fichier_cible.write_text("modifie", encoding="utf-8")
        fichier_ignore.write_text("modifie sans alerte", encoding="utf-8")

        evs = []
        for _ in range(25):
            time.sleep(0.1)
            evs.extend(g.vider())
            chemins = {e["champs"]["chemin"] for e in evs}
            if "facture.txt" in chemins and "secret.txt" in chemins:
                break
        chemins = {e["champs"]["chemin"] for e in evs}
        assert "facture.txt" in chemins
        assert "secret.txt" in chemins
        assert "bruit.txt" not in chemins
        for e in evs:
            if e["champs"]["chemin"] == "secret.txt":
                assert e["champs"]["utilisateurs_autorises"] == ["direction"]
                assert e["champs"]["dossier"] == "Secret"
    finally:
        g.arreter()


def test_resoudre_chemins_alias_fr_et_profils(tmp_path):
    users = tmp_path / "Users"
    dl = users / "pam20" / "Downloads"
    dl.mkdir(parents=True)
    f = dl / "test.txt"
    f.write_text("ok", encoding="utf-8")

    # Chemin saisi en français avec un autre nom d'utilisateur ("User") -> trouve pam20\Downloads\test.txt
    trouves = resoudre_chemins(r"C:\Users\User\Téléchargements\test.txt", dossier_utilisateurs=users)
    assert trouves == [f]
