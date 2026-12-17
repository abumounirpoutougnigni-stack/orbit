from datetime import datetime, timedelta, timezone

from serveur.app.catalogue import charger_messages, rendre
from serveur.app.detection import detecter_agents_silencieux

REGLE = {"id": "agent-silencieux-01", "fenetre_secondes": 300, "gravite": "moyenne"}
MAINTENANT = datetime(2026, 12, 17, 10, 0, 0, tzinfo=timezone.utc)


def test_agent_actif_recent_ne_declenche_pas():
    agents = [{"agent_id": "pc-1", "nom": "PC-COMPTA", "actif": True, "derniere_activite": MAINTENANT - timedelta(minutes=2)}]
    assert detecter_agents_silencieux(agents, REGLE, MAINTENANT) == []


def test_agent_silencieux_declenche():
    agents = [{"agent_id": "pc-1", "nom": "PC-COMPTA", "actif": True, "derniere_activite": MAINTENANT - timedelta(minutes=6)}]
    detections = detecter_agents_silencieux(agents, REGLE, MAINTENANT)
    assert len(detections) == 1
    assert detections[0]["parametres"]["machine"] == "PC-COMPTA"
    assert detections[0]["parametres"]["minutes"] == 6


def test_agent_revoque_est_ignore():
    agents = [{"agent_id": "pc-1", "nom": "PC-COMPTA", "actif": False, "derniere_activite": MAINTENANT - timedelta(minutes=30)}]
    assert detecter_agents_silencieux(agents, REGLE, MAINTENANT) == []


def test_rendu_message_agent_silencieux():
    messages = charger_messages()
    rendu = rendre("agent-silencieux-01", {"machine": "PC-COMPTA", "minutes": 5}, messages)
    assert "PC-COMPTA ne répond plus depuis 5 minutes." in rendu["message"]
