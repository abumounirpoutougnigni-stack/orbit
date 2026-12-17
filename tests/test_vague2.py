from datetime import datetime, timedelta, timezone

from serveur.app.catalogue import charger_messages, charger_regles, rendre
from serveur.app.detection import detecter_succes_apres_echecs, detecter_unitaire
from serveur.app.vague2 import calculer_cyber_score

DEBUT = datetime(2026, 12, 17, 11, 0, 0, tzinfo=timezone.utc)


def _ev(idx, sec, code, ip="203.0.113.50", compte="admin", acteur="mounir"):
    return {
        "id_evenement": f"pc-1-{idx}",
        "agent_id": "pc-1",
        "horodatage": DEBUT + timedelta(seconds=sec),
        "code": str(code),
        "champs": {"machine": "PC-COMPTA", "ip_source": ip, "compte": compte, "acteur": acteur},
    }


def test_succes_apres_echecs_declenche():
    regle = {"id": "auth-compromis-01", "code": 4624, "seuil": 3, "fenetre_secondes": 300, "gravite": "critique"}
    evs = [_ev(1, 0, 4625), _ev(2, 10, 4625), _ev(3, 20, 4625), _ev(4, 30, 4624)]
    detections = detecter_succes_apres_echecs(evs, regle)
    assert len(detections) == 1
    assert detections[0]["parametres"]["nombre"] == 3


def test_succes_normal_sans_echecs_ne_declenche_pas():
    regle = {"id": "auth-compromis-01", "code": 4624, "seuil": 3, "fenetre_secondes": 300, "gravite": "critique"}
    evs = [_ev(1, 0, 4625), _ev(2, 30, 4624)]
    assert detecter_succes_apres_echecs(evs, regle) == []


def test_regles_unitaires_4720_4732_1102():
    for regle_id, code in [("compte-cree-01", 4720), ("groupe-admin-01", 4732), ("journal-efface-01", 1102)]:
        regle = {"id": regle_id, "code": code, "gravite": "haute"}
        detections = detecter_unitaire([_ev(1, 0, code)], regle)
        assert len(detections) == 1
        assert detections[0]["regle_id"] == regle_id


def test_catalogue_charge_toutes_les_regles_vague2():
    regles = charger_regles()
    messages = charger_messages()
    for rid in ("auth-compromis-01", "compte-cree-01", "groupe-admin-01", "journal-efface-01"):
        assert rid in regles
        r = rendre(rid, {"machine": "PC-COMPTA", "compte": "Administrateurs", "acteur": "intrus", "nombre": 4, "ip_source": "203.0.113.50"}, messages)
        assert "?" not in r["message"]


def test_cyber_score_calcul():
    assert calculer_cyber_score([])["score"] == 100
    alertes = [
        {"id": 1, "regle_id": "r1", "gravite": "critique", "statut": "nouvelle"},
        {"id": 2, "regle_id": "r2", "gravite": "haute", "statut": "en_cours"},
        {"id": 3, "regle_id": "r3", "gravite": "critique", "statut": "resolue"},
    ]
    res = calculer_cyber_score(alertes)
    assert res["score"] == 100 - 15 - 8
    assert len(res["penalites"]) == 2
