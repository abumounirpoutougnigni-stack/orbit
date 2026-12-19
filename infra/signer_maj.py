import json
import sys
from pathlib import Path

from commun.maj import empreinte_sha256, generer_paire_ed25519, signer_donnees

RACINE = Path(__file__).resolve().parents[1]
CLE_PRIVEE = RACINE / "dist" / "maj_privee.pem"
CLE_PUBLIQUE = RACINE / "agent" / "maj_publique.pem"
MANIFESTE = RACINE / "dist" / "orbit-agent-maj.json"
ARCHIVE_MAJ = RACINE / "dist" / "orbit-agent-maj.zip"


def generer_cles():
    CLE_PRIVEE.parent.mkdir(parents=True, exist_ok=True)
    if CLE_PRIVEE.exists():
        sys.exit(f"Clé privée déjà présente : {CLE_PRIVEE} (supprimez-la manuellement pour régénérer)")
    priv, pub = generer_paire_ed25519()
    CLE_PRIVEE.write_bytes(priv)
    CLE_PUBLIQUE.write_bytes(pub)
    print(f"Clé privée (à garder hors ligne !) : {CLE_PRIVEE}")
    print(f"Clé publique (embarquée dans agent/) : {CLE_PUBLIQUE}")


def signer_archive(chemin_zip: Path, version: str):
    if not CLE_PRIVEE.exists():
        sys.exit(f"Clé privée introuvable : {CLE_PRIVEE}. Lancez d'abord : python -m infra.signer_maj generer-cles")
    if not chemin_zip.exists():
        sys.exit(f"Archive introuvable : {chemin_zip}")

    donnees = chemin_zip.read_bytes()
    signature = signer_donnees(CLE_PRIVEE.read_bytes(), donnees)
    sha = empreinte_sha256(donnees)

    ARCHIVE_MAJ.parent.mkdir(parents=True, exist_ok=True)
    if chemin_zip.resolve() != ARCHIVE_MAJ.resolve():
        ARCHIVE_MAJ.write_bytes(donnees)

    MANIFESTE.write_text(
        json.dumps({"version": version, "sha256": sha, "signature": signature}, indent=2),
        encoding="utf-8",
    )
    print(f"Mise à jour {version} signée -> {MANIFESTE}")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "generer-cles":
        generer_cles()
    elif len(sys.argv) >= 4 and sys.argv[1] == "signer":
        signer_archive(Path(sys.argv[2]), sys.argv[3])
    else:
        sys.exit(
            "Usage :\n"
            "  python -m infra.signer_maj generer-cles\n"
            "  python -m infra.signer_maj signer dist\\Orbit-Agent-modele.zip 0.6.0"
        )
