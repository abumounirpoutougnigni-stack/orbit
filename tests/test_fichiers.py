import os
from datetime import datetime, timedelta, timezone

from agent.fichiers import entropie_shannon
from serveur.app.catalogue import charger_messages, rendre
from serveur.app.detection import detecter_chiffrement_fichiers

REGLE = {"id": "ransomware-fichiers-01", "seuil": 20, "fenetre_secondes": 30, "gravite": "critique"}
DEBUT = datetime(2026, 12, 17, 10, 0, 0, tzinfo=timezone.utc)


def _ev(idx, sec, forte_entropie=False, extension_changee=False):
    return {
        "id_evenement": f"pc-1-fic-{idx}",
        "agent_id": "pc-1",
        "horodatage": DEBUT + timedelta(seconds=sec),
        "code": "renomme" if extension_changee else "modifie",
        "champs": {
            "machine": "PC-COMPTA",
            "dossier": "comptabilite_test",
            "forte_entropie": forte_entropie,
            "extension_changee": extension_changee,
        },
    }


def test_entropie_texte_vs_aleatoire(tmp_path):
    clair = tmp_path / "facture.txt"
    clair.write_bytes(b"Facture 001\n" * 200)
    chiffre = tmp_path / "facture.locked"
    chiffre.write_bytes(os.urandom(4096))
    assert entropie_shannon(clair) < 4.5
    assert entropie_shannon(chiffre) > 7.2


def test_vingt_fichiers_suspects_declenchent():
    evs = [_ev(i, i * 0.5, forte_entropie=True) for i in range(20)]
    detections = detecter_chiffrement_fichiers(evs, REGLE)
    assert len(detections) == 1
    assert detections[0]["parametres"]["nombre"] == 20
    assert detections[0]["parametres"]["dossier"] == "comptabilite_test"


def test_copie_legitime_ne_declenche_pas():
    evs = [_ev(i, i * 0.5, forte_entropie=False, extension_changee=False) for i in range(25)]
    assert detecter_chiffrement_fichiers(evs, REGLE) == []


def test_sous_seuil_ne_declenche_pas():
    evs = [_ev(i, i, extension_changee=True) for i in range(19)]
    assert detecter_chiffrement_fichiers(evs, REGLE) == []


def test_rendu_message_rancongiciel():
    messages = charger_messages()
    rendu = rendre(
        "ransomware-fichiers-01",
        {"machine": "PC-COMPTA", "nombre": 20, "duree": 10, "dossier": "comptabilite_test"},
        messages,
    )
    assert "PC-COMPTA : 20 fichiers du dossier « comptabilite_test » modifiés ou renommés en 10 secondes." in rendu["message"]
