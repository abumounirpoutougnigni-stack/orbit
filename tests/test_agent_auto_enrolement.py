import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import agent.agent as agent_mod


def test_enroler_depuis_fichier_cree_secret_et_supprime_jeton(tmp_path, monkeypatch):
    jeton_fichier = tmp_path / "jeton_installation.txt"
    jeton_fichier.write_text("  jeton-pme-test-1234567890  \n", encoding="utf-8")
    secret_fichier = tmp_path / "secret.json"
    ca_fichier = tmp_path / "ca.pem"
    ca_fichier.write_text("FAKE-CA", encoding="utf-8")

    monkeypatch.setattr(agent_mod, "FICHIER_SECRET", secret_fichier)
    monkeypatch.setattr(agent_mod, "FICHIER_CA", ca_fichier)
    monkeypatch.setattr(agent_mod, "restreindre_acces", lambda p: None)

    appels = []

    def fake_post(url, json=None, verify=None, timeout=10):
        appels.append((url, json, verify))
        return SimpleNamespace(
            status_code=200,
            json=lambda: {"agent_id": "pc-compta-abc123", "secret": "deadbeef" * 8},
        )

    with patch("agent.agent.httpx.post", side_effect=fake_post):
        agent_mod.enroler_depuis_fichier(jeton_fichier)

    assert not jeton_fichier.exists()
    assert secret_fichier.exists()
    contenu = json.loads(secret_fichier.read_text(encoding="utf-8"))
    assert contenu["agent_id"] == "pc-compta-abc123"
    assert appels[0][1]["jeton"] == "jeton-pme-test-1234567890"
    assert appels[0][2] == str(ca_fichier)


def test_tls_verify_sans_ca_pem_sur_https_public(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_mod, "FICHIER_CA", tmp_path / "absent.pem")
    monkeypatch.setattr(agent_mod, "SERVEUR", "https://api.orbit.cm")
    assert agent_mod.tls_verify() is True


def test_enroler_depuis_fichier_absent_echoue(tmp_path):
    with pytest.raises(SystemExit):
        agent_mod.enroler_depuis_fichier(tmp_path / "inexistant.txt")
