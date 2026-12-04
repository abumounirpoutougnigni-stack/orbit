from serveur.app.catalogue import CHAMPS_MESSAGE, charger_messages, charger_regles, rendre


def test_chaque_regle_a_un_message_complet():
    regles = charger_regles()
    messages = charger_messages()
    for regle_id in regles:
        assert regle_id in messages
        for champ in CHAMPS_MESSAGE:
            assert messages[regle_id].get(champ), f"{regle_id} : {champ} manquant"


def test_singulier_et_pluriel():
    messages = charger_messages()
    base = {"machine": "PC-COMPTA", "ip_source": "203.0.113.7", "compte": "admin"}
    un = rendre("auth-bruteforce-01", {**base, "nombre": 1, "duree": 1}, messages)["message"]
    cinq = rendre("auth-bruteforce-01", {**base, "nombre": 5, "duree": 20}, messages)["message"]
    assert "1 tentative de connexion échouée en 1 seconde" in un
    assert "5 tentatives de connexion échouées en 20 secondes" in cinq


def test_evenement_inconnu_a_un_message_de_repli():
    rendu = rendre("regle-inconnue", {"machine": "PC-01"}, charger_messages())
    assert "PC-01" in rendu["message"]