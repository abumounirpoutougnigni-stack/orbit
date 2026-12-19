import io
import zipfile
from pathlib import Path

from commun.maj import empreinte_sha256, verifier_signature_ed25519

DOSSIERS_AUTORISES = ("agent/", "commun/")
EXTENSIONS_AUTORISEES = (".py", ".ps1")


def appliquer_mise_a_jour(
    archive_bytes: bytes,
    signature_b64: str,
    cle_publique_pem: bytes,
    dossier_cible: Path,
    sha256_attendu: str | None = None,
) -> list[str]:
    """Vérifie la signature Ed25519 puis extrait uniquement les scripts agent/ et commun/."""
    if not verifier_signature_ed25519(cle_publique_pem, archive_bytes, signature_b64):
        raise ValueError("Signature Ed25519 invalide : mise à jour refusée.")
    if sha256_attendu and empreinte_sha256(archive_bytes) != sha256_attendu:
        raise ValueError("Empreinte SHA-256 invalide : mise à jour refusée.")

    racine_resolue = dossier_cible.resolve()
    fichiers_maj: list[str] = []

    with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            nom = info.filename.replace("\\", "/")
            if not nom.startswith(DOSSIERS_AUTORISES) or not nom.endswith(EXTENSIONS_AUTORISEES):
                continue
            dest = (racine_resolue / nom).resolve()
            if not str(dest).startswith(str(racine_resolue)):
                raise ValueError(f"Chemin non sûr détecté dans l'archive : {nom}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(info.filename))
            fichiers_maj.append(nom)

    return fichiers_maj
