from datetime import datetime, timedelta, timezone

from serveur.app.detection import detecter_force_brute

REGLE = {"id": "auth-bruteforce-01", "code": 4625, "seuil": 5, "fenetre_secondes": 60, "gravite": "haute"}
DEBUT = datetime(2026, 12, 21, 8, 0, 0, tzinfo=timezone.utc)


def evenement(numero, secondes, ip="203.0.113.7", compte="admin", agent="pme-test-01", code="4625"):
    return {
        "id_evenement": f"{agent}-{numero}",
        "agent_id": agent,
        "horodatage": DEBUT + timedelta(seconds=secondes),
        "code": code,
        "champs": {"ip_source": ip, "compte": compte},
    }


def test_cinq_echecs_en_vingt_secondes_declenchent():
    evenements = [evenement(i, i * 5) for i in range(5)]
    detections = detecter_force_brute(evenements, REGLE)
    assert len(detections) == 1
    assert detections[0]["parametres"]["nombre"] == 5
    assert detections[0]["parametres"]["duree"] == 20


def test_quatre_echecs_ne_declenchent_pas():
    evenements = [evenement(i, i * 5) for i in range(4)]
    assert detecter_force_brute(evenements, REGLE) == []


def test_cinq_echecs_etales_sur_deux_minutes_ne_declenchent_pas():
    evenements = [evenement(i, i * 30) for i in range(5)]
    assert detecter_force_brute(evenements, REGLE) == []


def test_deux_adresses_differentes_ne_se_cumulent_pas():
    evenements = [evenement(i, i * 4, ip="203.0.113.7") for i in range(3)]
    evenements += [evenement(10 + i, i * 4, ip="198.51.100.9") for i in range(3)]
    assert detecter_force_brute(evenements, REGLE) == []


def test_deux_machines_differentes_ne_se_cumulent_pas():
    evenements = [evenement(i, i * 4, agent="pc-01") for i in range(3)]
    evenements += [evenement(10 + i, i * 4, agent="pc-02") for i in range(3)]
    assert detecter_force_brute(evenements, REGLE) == []


def test_echecs_sans_adresse_sont_regroupes_par_compte():
    evenements = [evenement(i, i * 4, ip="-", compte="admin") for i in range(5)]
    detections = detecter_force_brute(evenements, REGLE)
    assert len(detections) == 1
    assert detections[0]["cle"] == "compte:admin"
    assert detections[0]["parametres"]["ip_source"] == ""


def test_bruit_dun_logiciel_legitime_ne_declenche_pas():
    evenements = [evenement(1, 0, ip="-", compte="pam20"), evenement(2, 20, ip="-", compte="pam20")]
    assert detecter_force_brute(evenements, REGLE) == []


def test_un_autre_code_est_ignore():
    evenements = [evenement(i, i * 4, code="4624") for i in range(10)]
    assert detecter_force_brute(evenements, REGLE) == []