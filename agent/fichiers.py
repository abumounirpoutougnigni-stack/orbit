import hashlib
import math
import os
import queue
import secrets
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

try:
    from agent.bouclier import CoffreFort, est_appat, placer_appat
except ImportError:
    from bouclier import CoffreFort, est_appat, placer_appat

TAILLE_ECHANTILLON = 65536
SEUIL_ENTROPIE = 7.2
ALIAS_DOSSIERS = {
    "téléchargements": "Downloads",
    "telechargements": "Downloads",
    "bureau": "Desktop",
    "mes documents": "Documents",
    "images": "Pictures",
    "musique": "Music",
    "vidéos": "Videos",
    "videos": "Videos",
}


def _traduire_alias(chemin_str: str) -> str:
    parties = chemin_str.replace("/", "\\").split("\\")
    return "\\".join(ALIAS_DOSSIERS.get(p.lower(), p) for p in parties)


def resoudre_chemins(chemin_str: str, dossier_utilisateurs: Path | None = None) -> list[Path]:
    """Résout un chemin même s'il utilise un nom affiché FR (Téléchargements -> Downloads) ou un autre profil."""
    brut = os.path.expandvars(chemin_str.strip())
    p = Path(brut)
    if p.exists():
        return [p]

    traduit = _traduire_alias(brut)
    p_trad = Path(traduit)
    if p_trad.exists():
        return [p_trad]

    # Extraire un sous-chemin relatif après C:\Users\<nom>\ ou %USERPROFILE%\ ou ~\
    norm = traduit.replace("/", "\\")
    sous_chemin = None
    lower = norm.lower()
    if ":users\\" in lower.replace("\\users\\", ":users\\"):
        idx = lower.find("\\users\\")
        if idx != -1:
            reste = norm[idx + 7 :].split("\\", 1)
            if len(reste) == 2:
                sous_chemin = reste[1]
    elif norm.startswith("~\\"):
        sous_chemin = norm[2:]

    racine_users = dossier_utilisateurs or Path(r"C:\Users")
    trouves: list[Path] = []
    if sous_chemin and racine_users.is_dir():
        for profil in racine_users.iterdir():
            if not profil.is_dir() or profil.name.lower() in ("default", "default user", "all users"):
                continue
            candidat = profil / sous_chemin.replace("\\", "/")
            if candidat.exists():
                trouves.append(candidat)
    return trouves


def empreinte_sha256(chemin: Path) -> str:
    h = hashlib.sha256()
    try:
        with chemin.open("rb") as f:
            while bloc := f.read(TAILLE_ECHANTILLON):
                h.update(bloc)
        return h.hexdigest()
    except OSError:
        return ""


def entropie_shannon(chemin: Path) -> float:
    try:
        with chemin.open("rb") as f:
            donnees = f.read(TAILLE_ECHANTILLON)
    except OSError:
        return 0.0
    if not donnees:
        return 0.0
    total = len(donnees)
    comptes = Counter(donnees)
    return round(-sum((c / total) * math.log2(c / total) for c in comptes.values()), 2)


class _ObservateurFichiers(FileSystemEventHandler):
    def __init__(
        self,
        agent_id: str,
        dossier: Path,
        file_evenements: queue.Queue,
        fichier_cible: Path | None = None,
        libelle: str = "",
        utilisateurs_autorises: list[str] | None = None,
        coffre: CoffreFort | None = None,
        on_appat=None,
    ):
        self.agent_id = agent_id
        self.dossier = dossier
        self.file = file_evenements
        self.fichier_cible = fichier_cible.resolve() if fichier_cible else None
        self.libelle = libelle
        self.utilisateurs_autorises = utilisateurs_autorises or []
        self.coffre = coffre
        self.on_appat = on_appat
        self.machine = os.getenv("COMPUTERNAME", agent_id)

    def _correspond_cible(self, chemin: Path) -> bool:
        if self.fichier_cible is None:
            return True
        try:
            return chemin.resolve() == self.fichier_cible
        except OSError:
            return chemin.name == self.fichier_cible.name

    def _pousser(self, action: str, chemin: Path, extension_changee: bool = False):
        if chemin.is_dir() or not self._correspond_cible(chemin):
            return
        appat_touche = est_appat(chemin)
        ent = entropie_shannon(chemin)
        try:
            rel = str(chemin.relative_to(self.dossier))
        except ValueError:
            rel = chemin.name
        champs = {
            "machine": self.machine,
            "dossier": self.libelle or (self.fichier_cible.name if self.fichier_cible else self.dossier.name),
            "chemin": rel,
            "extension_changee": extension_changee,
            "entropie": ent,
            "forte_entropie": ent >= SEUIL_ENTROPIE,
            "empreinte_sha256": empreinte_sha256(chemin),
        }
        if self.utilisateurs_autorises:
            champs["utilisateurs_autorises"] = self.utilisateurs_autorises

        if appat_touche:
            if self.on_appat is not None:
                self.on_appat(chemin)
            self.file.put(
                {
                    "id_evenement": f"{self.agent_id}-appat-{secrets.token_hex(6)}",
                    "agent_id": self.agent_id,
                    "horodatage": datetime.now(timezone.utc).isoformat(),
                    "source": "fichiers",
                    "code": "appat",
                    "champs": champs,
                }
            )
            return

        if self.coffre is not None and not extension_changee:
            self.coffre.sauvegarder_fichier(chemin, self.dossier, entropie=ent)

        self.file.put(
            {
                "id_evenement": f"{self.agent_id}-fic-{secrets.token_hex(6)}",
                "agent_id": self.agent_id,
                "horodatage": datetime.now(timezone.utc).isoformat(),
                "source": "fichiers",
                "code": action,
                "champs": champs,
            }
        )

    def on_created(self, event):
        if not event.is_directory:
            self._pousser("modifie", Path(event.src_path), False)

    def on_modified(self, event):
        if not event.is_directory:
            self._pousser("modifie", Path(event.src_path), False)

    def on_moved(self, event):
        if not event.is_directory:
            src = Path(event.src_path)
            dst = Path(event.dest_path)
            if self._correspond_cible(src) or self._correspond_cible(dst):
                if est_appat(src) or est_appat(dst):
                    self._pousser("appat", src if est_appat(src) else dst, True)
                else:
                    self._pousser("renomme", dst, src.suffix.lower() != dst.suffix.lower())


class GestionnaireSurveillance:
    """Gère dynamiquement dossiers, fichiers sensibles, appâts Canary et coffre-fort."""

    def __init__(self, agent_id: str, coffre: CoffreFort | None = None, on_appat=None):
        self.agent_id = agent_id
        self.file: queue.Queue = queue.Queue()
        self.observer: Observer | None = None
        self.coffre = coffre if coffre is not None else CoffreFort()
        self.on_appat = on_appat
        self._signature_courante: tuple = ()

    def synchroniser(self, cibles: list[dict | str]) -> list[str]:
        normalisees = []
        for item in cibles:
            if isinstance(item, str):
                normalisees.append((item, "", ()))
            else:
                normalisees.append(
                    (
                        item["chemin"],
                        item.get("libelle", ""),
                        tuple(item.get("utilisateurs_autorises", [])),
                    )
                )
        cle = tuple(sorted(normalisees))
        if cle == self._signature_courante and self.observer is not None:
            return []

        self.arreter()
        self._signature_courante = cle
        actifs: list[str] = []
        obs = Observer()
        planifies = 0

        for chemin_str, libelle, autorises in normalisees:
            for p in resoudre_chemins(chemin_str):
                if p.is_dir():
                    placer_appat(p)
                    self.coffre.sauvegarder_dossier(p)
                    obs.schedule(
                        _ObservateurFichiers(
                            self.agent_id, p, self.file, None, libelle, list(autorises), self.coffre, self.on_appat
                        ),
                        str(p),
                        recursive=True,
                    )
                    planifies += 1
                    actifs.append(str(p))
                elif p.is_file():
                    self.coffre.sauvegarder_fichier(p, p.parent, entropie=0.0)
                    obs.schedule(
                        _ObservateurFichiers(
                            self.agent_id, p.parent, self.file, p, libelle, list(autorises), self.coffre, self.on_appat
                        ),
                        str(p.parent),
                        recursive=False,
                    )
                    planifies += 1
                    actifs.append(str(p))

        if planifies > 0:
            obs.start()
            self.observer = obs
        return actifs

    def vider(self, limite: int = 200) -> list[dict]:
        return vider_file_fichiers(self.file, limite=limite)

    def arreter(self) -> None:
        if self.observer is not None:
            self.observer.stop()
            self.observer.join(timeout=2)
            self.observer = None


def demarrer_surveillance(agent_id: str, dossier_str: str):
    dossier = Path(dossier_str)
    if not dossier.exists():
        return None, None
    file_ev: queue.Queue = queue.Queue()
    observer = Observer()
    observer.schedule(_ObservateurFichiers(agent_id, dossier, file_ev), str(dossier), recursive=True)
    observer.start()
    return observer, file_ev


def vider_file_fichiers(file_ev: queue.Queue | None, limite: int = 200) -> list[dict]:
    if file_ev is None:
        return []
    lot = []
    while len(lot) < limite:
        try:
            lot.append(file_ev.get_nowait())
        except queue.Empty:
            break
    return lot
