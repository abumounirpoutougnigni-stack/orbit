import time
import uuid

from agent.parefeu import (
    adresses_locales_protegees,
    appliquer_ordre,
    purger_expires,
    valider_ordre_local,
)
from commun.ordres import signer_ordre

IDENTITE = {"agent_id": "pc-compta-123456", "secret": "cc" * 32}


def _ordre_signe(**overrides):
    ordre = {
        "id": str(uuid.uuid4()),
        "agent_id": IDENTITE["agent_id"],
        "action": "bloquer_ip",
        "ip": "203.0.113.50",
        "duree_minutes": 15,
        "cible_ordre": None,
        "remis_avant": int(time.time()) + 300,
    }
    ordre.update(overrides)
    ordre["signature"] = signer_ordre(IDENTITE["secret"], ordre)
    return ordre


def test_ordre_valide_et_applique(tmp_path):
    appels = []

    def faux_netsh(args):
        appels.append(args)
        return True, "Ok."

    ordre = _ordre_signe()
    statut, detail = appliquer_ordre(
        ordre, IDENTITE, ["192.168.1.216"], fichier=tmp_path / "blocages.json", executeur=faux_netsh
    )
    assert statut == "execute"
    assert "Orbit-bloc-" in detail
    assert appels[0][:2] == ["add", "rule"]
    assert "remoteip=203.0.113.50" in appels[0]


def test_ordre_signature_modifiee_refuse(tmp_path):
    ordre = _ordre_signe()
    ordre["ip"] = "198.51.100.10"
    ok, raison = valider_ordre_local(ordre, IDENTITE, [], {})
    assert not ok
    assert raison == "signature invalide"


def test_ordre_expire_refuse():
    ordre = _ordre_signe(remis_avant=int(time.time()) - 10)
    ok, raison = valider_ordre_local(ordre, IDENTITE, [], {})
    assert not ok
    assert "expiré" in raison


def test_ordre_ciblant_serveur_refuse():
    protegees = adresses_locales_protegees("https://192.168.1.216:8000")
    ordre = _ordre_signe(ip="192.168.1.216")
    ok, raison = valider_ordre_local(ordre, IDENTITE, protegees, {})
    assert not ok
    assert raison == "adresse protégée"


def test_sixieme_blocage_refuse():
    blocages = {str(uuid.uuid4()): {"ip": f"203.0.113.{i}", "expire_le": int(time.time()) + 600} for i in range(5)}
    ordre = _ordre_signe(ip="203.0.113.99")
    ok, raison = valider_ordre_local(ordre, IDENTITE, [], blocages)
    assert not ok
    assert "plafond" in raison


def test_levee_et_purge_expiration(tmp_path):
    appels = []

    def faux_netsh(args):
        appels.append(args)
        return True, "Ok."

    fichier = tmp_path / "blocages.json"
    ordre = _ordre_signe(duree_minutes=5)
    statut, _ = appliquer_ordre(ordre, IDENTITE, [], fichier=fichier, executeur=faux_netsh)
    assert statut == "execute"

    # Simuler expiration
    import json
    data = json.loads(fichier.read_text(encoding="utf-8"))
    data[ordre["id"]]["expire_le"] = int(time.time()) - 1
    fichier.write_text(json.dumps(data), encoding="utf-8")

    expires = purger_expires(fichier=fichier, executeur=faux_netsh)
    assert expires == [ordre["id"]]
    assert appels[-1][:2] == ["delete", "rule"]
