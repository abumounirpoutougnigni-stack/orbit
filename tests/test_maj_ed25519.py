import io
import zipfile
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import agent.agent as agent_mod
from agent.maj_client import appliquer_mise_a_jour
from commun.maj import (
    empreinte_sha256,
    generer_paire_ed25519,
    signer_donnees,
    verifier_signature_ed25519,
)


def _creer_zip(fichiers: dict[str, bytes]) -> bytes:
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for nom, contenu in fichiers.items():
            z.writestr(nom, contenu)
    return tampon.getvalue()


def test_ed25519_mise_a_jour_valide(tmp_path):
    priv, pub = generer_paire_ed25519()
    archive = _creer_zip(
        {
            "agent/agent.py": b"print('v0.6.0')\n",
            "commun/signature.py": b"# sig\n",
            "README.md": b"ignore moi\n",
        }
    )
    sig = signer_donnees(priv, archive)
    sha = empreinte_sha256(archive)

    assert verifier_signature_ed25519(pub, archive, sig) is True

    extraits = appliquer_mise_a_jour(archive, sig, pub, tmp_path, sha256_attendu=sha)
    assert set(extraits) == {"agent/agent.py", "commun/signature.py"}
    assert (tmp_path / "agent" / "agent.py").read_bytes() == b"print('v0.6.0')\n"
    assert not (tmp_path / "README.md").exists()


def test_ed25519_refuse_archive_alteree(tmp_path):
    priv, pub = generer_paire_ed25519()
    archive = _creer_zip({"agent/agent.py": b"print('propre')\n"})
    sig = signer_donnees(priv, archive)

    # Altérer 1 octet dans l'archive
    alteree = archive[:-1] + bytes([archive[-1] ^ 0xFF])
    assert verifier_signature_ed25519(pub, alteree, sig) is False

    with pytest.raises(ValueError, match="Signature Ed25519 invalide"):
        appliquer_mise_a_jour(alteree, sig, pub, tmp_path)
    assert not (tmp_path / "agent" / "agent.py").exists()


def test_ed25519_refuse_mauvaise_cle(tmp_path):
    priv1, _ = generer_paire_ed25519()
    _, pub2 = generer_paire_ed25519()
    archive = _creer_zip({"agent/agent.py": b"print('test')\n"})
    sig = signer_donnees(priv1, archive)

    with pytest.raises(ValueError, match="Signature Ed25519 invalide"):
        appliquer_mise_a_jour(archive, sig, pub2, tmp_path)


def test_ed25519_ignore_chemins_non_autorises(tmp_path):
    priv, pub = generer_paire_ed25519()
    archive = _creer_zip(
        {
            "agent/agent.py": b"ok\n",
            "../hors_racine.py": b"malveillant\n",
        }
    )
    sig = signer_donnees(priv, archive)

    extraits = appliquer_mise_a_jour(archive, sig, pub, tmp_path)
    assert extraits == ["agent/agent.py"]
    assert not (tmp_path.parent / "hors_racine.py").exists()


def test_agent_verifier_et_appliquer_maj_automatique(tmp_path, monkeypatch):
    priv, pub = generer_paire_ed25519()
    cle_pub = tmp_path / "maj_publique.pem"
    cle_pub.write_bytes(pub)
    ver_fichier = tmp_path / "version_maj.txt"
    (tmp_path / "agent").mkdir()

    archive = _creer_zip({"agent/fichiers.py": b"# v0.7.0\n"})
    sig = signer_donnees(priv, archive)
    sha = empreinte_sha256(archive)

    monkeypatch.setattr(agent_mod, "FICHIER_CLE_MAJ", cle_pub)
    monkeypatch.setattr(agent_mod, "FICHIER_VERSION_MAJ", ver_fichier)
    monkeypatch.setattr(agent_mod, "RACINE", tmp_path)

    manifeste = {
        "disponible": True,
        "version": "0.7.0",
        "sha256": sha,
        "signature": sig,
        "url": "/api/agent/mise-a-jour/archive",
    }

    with patch("agent.agent.requete_signee", return_value=manifeste), patch(
        "agent.agent._reponse_signee", return_value=SimpleNamespace(content=archive)
    ):
        assert agent_mod.verifier_et_appliquer_maj({"agent_id": "pc-1", "secret": "00" * 32}, redemarrer=False) is True
        assert ver_fichier.read_text(encoding="utf-8") == "0.7.0"
        assert (tmp_path / "agent" / "fichiers.py").read_bytes() == b"# v0.7.0\n"
        # Même version déjà appliquée -> ne ré-applique pas
        assert agent_mod.verifier_et_appliquer_maj({"agent_id": "pc-1", "secret": "00" * 32}, redemarrer=False) is False
