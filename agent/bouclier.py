import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

NOM_APPAT = "~00_orbit_confidentiel.tmp"
CONTENU_APPAT = (
    "ORBIT-CANARY-DO-NOT-MODIFY\n"
    "Ce fichier leurre protège ce dossier contre les rançongiciels.\n"
)
TAILLE_MAX_COFFRE = 20 * 1024 * 1024  # 20 Mo max par fichier
SEUIL_ENTROPIE_SAINE = 7.2


def dossier_coffre_defaut() -> Path:
    env_dir = os.getenv("ORBIT_COFFRE_DIR")
    if env_dir:
        return Path(env_dir)
    if os.name == "nt":
        return Path(os.getenv("ProgramData", r"C:\ProgramData")) / "OrbitVault"
    return Path("/var/lib/orbit-vault")


def restreindre_dossier_system(dossier: Path) -> None:
    """Restreint l'accès au coffre à SYSTEM et Administrateurs sous Windows."""
    if os.name != "nt":
        return
    try:
        subprocess.run(
            [
                "icacls",
                str(dossier),
                "/inheritance:r",
                "/grant:r",
                "SYSTEM:(OI)(CI)F",
                "Administrateurs:(OI)(CI)F",
            ],
            capture_output=True,
            check=False,
        )
    except OSError:
        pass


def est_appat(chemin: Path) -> bool:
    return chemin.name == NOM_APPAT


def placer_appat(dossier: Path) -> Path | None:
    """Dépose un fichier appât discret dans un dossier s'il n'existe pas encore."""
    if not dossier.is_dir():
        return None
    appat = dossier / NOM_APPAT
    if not appat.exists():
        appat.write_text(CONTENU_APPAT, encoding="utf-8")
        if os.name == "nt":
            try:
                subprocess.run(["attrib", "+h", "+s", str(appat)], capture_output=True, check=False)
            except OSError:
                pass
    return appat


def _cle_origine(racine: Path, fichier: Path) -> str:
    racine_str = str(racine.resolve())
    ident = hashlib.sha256(racine_str.encode("utf-8")).hexdigest()[:12]
    try:
        rel = fichier.resolve().relative_to(racine.resolve())
    except ValueError:
        rel = Path(fichier.name)
    return f"{ident}/{rel.as_posix()}"


class CoffreFort:
    """Coffre-fort local protégé conservant des copies saines des fichiers surveillés."""

    def __init__(self, dossier_coffre: Path | None = None):
        self.racine = dossier_coffre or dossier_coffre_defaut()
        self.index_path = self.racine / "index.json"
        self.racine.mkdir(parents=True, exist_ok=True)
        restreindre_dossier_system(self.racine)

    def _lire_index(self) -> dict[str, dict]:
        if self.index_path.exists():
            try:
                return json.loads(self.index_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return {}
        return {}

    def _ecrire_index(self, index: dict[str, dict]) -> None:
        self.index_path.write_text(json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8")

    def sauvegarder_fichier(
        self,
        fichier: Path,
        dossier_racine: Path,
        entropie: float = 0.0,
    ) -> bool:
        """Sauvegarde une copie saine du fichier si sain (< 7.2 entropie, <= 20 Mo, non appât)."""
        if not fichier.is_file() or est_appat(fichier):
            return False
        if entropie >= SEUIL_ENTROPIE_SAINE:
            return False
        try:
            taille = fichier.stat().st_size
            if taille > TAILLE_MAX_COFFRE:
                return False
            cle = _cle_origine(dossier_racine, fichier)
            dest = self.racine / "fichiers" / cle
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fichier, dest)
            index = self._lire_index()
            index[cle] = {
                "origine": str(fichier.resolve()),
                "taille": taille,
                "sauvegarde_le": datetime.now(timezone.utc).isoformat(),
            }
            self._ecrire_index(index)
            return True
        except OSError:
            return False

    def sauvegarder_dossier(self, dossier: Path) -> int:
        if not dossier.is_dir():
            return 0
        compte = 0
        for p in dossier.rglob("*"):
            if p.is_file() and not est_appat(p):
                if self.sauvegarder_fichier(p, dossier, entropie=0.0):
                    compte += 1
        return compte

    def restaurer_tout(self) -> list[str]:
        """Restaure tous les fichiers sains depuis le coffre vers leurs emplacements d'origine."""
        index = self._lire_index()
        restaures: list[str] = []
        for cle, meta in index.items():
            src = self.racine / "fichiers" / cle
            origine = Path(meta["origine"])
            if not src.exists():
                continue
            try:
                origine.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, origine)
                restaures.append(str(origine))
            except OSError:
                continue
        return restaures

    def lister(self) -> list[dict]:
        return list(self._lire_index().values())
