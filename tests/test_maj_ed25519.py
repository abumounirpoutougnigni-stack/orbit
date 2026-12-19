import io
import zipfile

import pytest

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
