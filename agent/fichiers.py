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

TAILLE_ECHANTILLON = 65536
SEUIL_ENTROPIE = 7.2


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
    ):
        self.agent_id = agent_id
        self.dossier = dossier
        self.file = file_evenements
        self.fichier_cible = fichier_cible.resolve() if fichier_cible else None
        self.libelle = libelle
        self.utilisateurs_autorises = utilisateurs_autorises or []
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
                self._pousser("renomme", dst, src.suffix.lower() != dst.suffix.lower())


class GestionnaireSurveillance:
    """Gère dynamiquement plusieurs dossiers et fichiers sensibles à surveiller."""

    def __init__(self, agent_id: str):
        self.agent_id = agent_id
        self.file: queue.Queue = queue.Queue()
        self.observer: Observer | None = None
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
            p = Path(chemin_str)
            if not p.exists():
                continue
            if p.is_dir():
                obs.schedule(
                    _ObservateurFichiers(self.agent_id, p, self.file, None, libelle, list(autorises)),
                    str(p),
                    recursive=True,
                )
                planifies += 1
                actifs.append(str(p))
            elif p.is_file():
                obs.schedule(
                    _ObservateurFichiers(self.agent_id, p.parent, self.file, p, libelle, list(autorises)),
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
