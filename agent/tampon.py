import json
import sqlite3
import time
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
FICHIER_TAMPON = DOSSIER / "tampon.db"


def _connexion(fichier: Path = FICHIER_TAMPON) -> sqlite3.Connection:
    conn = sqlite3.connect(str(fichier), timeout=10)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS file_attente ("
        "id_evenement TEXT PRIMARY KEY, "
        "payload TEXT NOT NULL, "
        "cree_le INTEGER NOT NULL)"
    )
    return conn


def empiler(evenements: list[dict], fichier: Path = FICHIER_TAMPON) -> int:
    if not evenements:
        return 0
    maintenant = int(time.time())
    lignes = [
        (e["id_evenement"], json.dumps(e, separators=(",", ":"), ensure_ascii=False), maintenant)
        for e in evenements
    ]
    with _connexion(fichier) as conn:
        avant = conn.total_changes
        conn.executemany(
            "INSERT OR IGNORE INTO file_attente (id_evenement, payload, cree_le) VALUES (?, ?, ?)",
            lignes,
        )
        conn.commit()
        return conn.total_changes - avant


def lire_lot(limite: int = 100, fichier: Path = FICHIER_TAMPON) -> list[dict]:
    with _connexion(fichier) as conn:
        lignes = conn.execute(
            "SELECT payload FROM file_attente ORDER BY rowid ASC LIMIT ?",
            (limite,),
        ).fetchall()
    return [json.loads(row[0]) for row in lignes]


def supprimer(ids: list[str], fichier: Path = FICHIER_TAMPON) -> None:
    if not ids:
        return
    with _connexion(fichier) as conn:
        conn.executemany("DELETE FROM file_attente WHERE id_evenement = ?", [(i,) for i in ids])
        conn.commit()


def compter(fichier: Path = FICHIER_TAMPON) -> int:
    with _connexion(fichier) as conn:
        return conn.execute("SELECT COUNT(*) FROM file_attente").fetchone()[0]
