from types import SimpleNamespace

from serveur.app.notification import formater_message, gravite_maximale


def test_notification_inclut_gravite():
    msg = formater_message("critique")
    assert msg.startswith("[CRITIQUE]")
    assert "tableau de bord" in msg


def test_notification_sans_gravite_reste_muette():
    msg = formater_message(None)
    assert msg == "Vous avez un message important. Ouvrez votre tableau de bord."


def test_gravite_maximale_choisit_plus_grave():
    alertes = [
        SimpleNamespace(gravite="moyenne"),
        SimpleNamespace(gravite="critique"),
        SimpleNamespace(gravite="haute"),
    ]
    assert gravite_maximale(alertes) == "critique"
