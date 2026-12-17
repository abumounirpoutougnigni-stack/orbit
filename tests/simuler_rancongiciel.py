import os
import shutil
import sys
from pathlib import Path

DOSSIER_CIBLE = Path(os.getenv("DOSSIER_SURVEILLE", r"C:\labo\comptabilite_test"))
SOUS_DOSSIER = DOSSIER_CIBLE / "sim_ransom"


def main():
    if not DOSSIER_CIBLE.exists():
        sys.exit(f"Dossier surveillé introuvable : {DOSSIER_CIBLE}")
    if SOUS_DOSSIER.exists():
        shutil.rmtree(SOUS_DOSSIER)
    SOUS_DOSSIER.mkdir(parents=True, exist_ok=True)

    for i in range(1, 26):
        fichier = SOUS_DOSSIER / f"test_{i:02d}.txt"
        fichier.write_text(f"Donnee test {i}\n", encoding="utf-8")
        cible = SOUS_DOSSIER / f"test_{i:02d}.locked"
        fichier.rename(cible)
        cible.write_bytes(os.urandom(4096))

    print(f"25 fichiers de test chiffrés et renommés dans {SOUS_DOSSIER}")
    print("Vérifiez l'alerte critique sur https://localhost:8000/alertes.html")


if __name__ == "__main__":
    main()
