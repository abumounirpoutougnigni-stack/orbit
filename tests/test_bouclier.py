import os
import time
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pyotp
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CLE_FERNET", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
os.environ.setdefault("CLE_AGENTS", "00" * 32)

from agent.bouclier import NOM_APPAT, CoffreFort
from agent.fichiers import GestionnaireSurveillance
from agent.parefeu import activer_quarantaine_reseau, appliquer_ordre, lever_quarantaine_reseau
from commun.ordres import signer_ordre
from serveur.app.acces import _DERNIERS_CODES_TOTP
from serveur.app.catalogue import charger_messages, charger_regles, rendre
from serveur.app.db import Agent, Base, Evenement, Organisation, Utilisateur
from serveur.app.moteur import cycle
from serveur.app.ordres import DemandeActionPoste, ResultatOrdre, commander_poste, signaler_quarantaine_autonome
from serveur.app.saas import DemandeInscription, inscrire_pme


def _fabrique_test():
    moteur = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(moteur)
    return sessionmaker(bind=moteur)


def test_coffre_fort_sauvegarde_refuse_chiffre_et_restaure(tmp_path):
    donnees = tmp_path / "compta"
    donnees.mkdir()
    facture = donnees / "factures.txt"
    facture.write_text("Facture #1 : 250 000 FCFA", encoding="utf-8")

    coffre = CoffreFort(tmp_path / "vault")
    assert coffre.sauvegarder_dossier(donnees) == 1

    # Un rançongiciel chiffre le fichier (entropie 7.9 >= 7.2) -> le coffre refuse d'écraser la copie saine
    facture.write_bytes(b"CHIFFRE_PAR_RANCONGICIEL")
    assert coffre.sauvegarder_fichier(facture, donnees, entropie=7.9) is False

    # Restauration en 1 clic depuis le coffre
    restaures = coffre.restaurer_tout()
    assert str(facture.resolve()) in restaures
    assert facture.read_text(encoding="utf-8") == "Facture #1 : 250 000 FCFA"


def test_appat_canary_declenche_evenement_et_reflexe_quarantaine(tmp_path):
    dossier = tmp_path / "paie"
    dossier.mkdir()
    coffre = CoffreFort(tmp_path / "vault")
    declenches = []

    g = GestionnaireSurveillance("pc-paie", coffre=coffre, on_appat=lambda p: declenches.append(p.name))
    try:
        g.synchroniser([{"chemin": str(dossier), "libelle": "Paie", "utilisateurs_autorises": []}])
        appat = dossier / NOM_APPAT
        assert appat.exists()
        time.sleep(0.3)

        # Le rançongiciel tente de renommer/chiffrer le fichier appât
        appat.rename(dossier / (NOM_APPAT + ".locked"))
        evs = []
        for _ in range(25):
            time.sleep(0.1)
            evs.extend(g.vider())
            if any(e["code"] == "appat" for e in evs):
                break
        assert any(e["code"] == "appat" for e in evs)
        assert NOM_APPAT in declenches
    finally:
        g.arreter()


def test_quarantaine_reseau_et_ordres_poste(tmp_path):
    appels = []

    def fake_netsh(args):
        appels.append(args)
        return True, "ok"

    etat = tmp_path / "quarantaine.json"
    ok, _ = activer_quarantaine_reseau("https://127.0.0.1:8000", executeur=fake_netsh, fichier_etat=etat)
    assert ok is True
    assert etat.exists()
    assert any("Orbit-Quarantaine-Allow-Serveur" in " ".join(a) for a in appels)
    assert any("Orbit-Quarantaine-Block-Out" in " ".join(a) for a in appels)

    ok_l, _ = lever_quarantaine_reseau(executeur=fake_netsh, fichier_etat=etat)
    assert ok_l is True
    assert not etat.exists()

    # Ordre signé isoler_poste
    secret = "aa" * 32
    identite = {"agent_id": "pc-1", "secret": secret}
    ordre = {
        "id": str(uuid.uuid4()),
        "agent_id": "pc-1",
        "action": "isoler_poste",
        "ip": "0.0.0.0",
        "duree_minutes": 5,
        "cible_ordre": None,
        "remis_avant": int(time.time()) + 300,
    }
    ordre["signature"] = signer_ordre(secret, ordre)
    statut, _ = appliquer_ordre(
        ordre, identite, [], fichier=tmp_path / "b.json", executeur=fake_netsh, serveur_url="https://127.0.0.1:8000"
    )
    assert statut == "execute"
    # Nettoyer le fichier quarantaine.json créé par défaut si présent
    from agent.parefeu import FICHIER_QUARANTAINE
    FICHIER_QUARANTAINE.unlink(missing_ok=True)


def test_regle_canary_et_routes_serveur_quarantaine():
    regles = charger_regles()
    messages = charger_messages()
    assert "canary-appat-01" in regles
    rendu = rendre("canary-appat-01", {"machine": "PC-COMPTA", "dossier": "Compta"}, messages)
    assert "Quarantaine réseau activée" in rendu["message"]

    Fabrique = _fabrique_test()
    with Fabrique() as s:
        pme = inscrire_pme(
            DemandeInscription(nom_entreprise="PME Test", identifiant="gerant1", mot_de_passe="MotDePasseSolide!237"),
            SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), base_url="https://api.orbit.cm/"),
            s,
        )
        user = s.query(Utilisateur).filter_by(nom="gerant1").one()
        agent = Agent(agent_id="pc-test-1", organisation_id=pme["organisation_id"], nom="PC-TEST")
        s.add(agent)
        maintenant = datetime.now(timezone.utc)
        s.add(
            Evenement(
                id_evenement="ev-appat-1",
                organisation_id=pme["organisation_id"],
                agent_id="pc-test-1",
                horodatage=maintenant,
                recu_le=maintenant,
                source="fichiers",
                code="appat",
                champs={"machine": "PC-TEST", "dossier": "Compta"},
            )
        )
        s.commit()

        alertes = cycle(s, regles, maintenant=maintenant, organisation_id=pme["organisation_id"])
        assert len(alertes) == 1
        assert alertes[0].regle_id == "canary-appat-01"
        assert alertes[0].gravite == "critique"

        signaler_quarantaine_autonome(agent=agent, session=s)
        assert agent.en_quarantaine is True

        _DERNIERS_CODES_TOTP.clear()
        res_ordre = commander_poste(
            DemandeActionPoste(
                agent_id="pc-test-1",
                action="restaurer_coffre",
                code=pyotp.TOTP(pme["totp_secret"]).now(),
            ),
            utilisateur=user,
            _csrf=None,
            session=s,
        )
        assert res_ordre["statut"] == "en_attente"
