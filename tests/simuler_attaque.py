import json
import os
import secrets
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from commun.signature import signer  # noqa: E402

load_dotenv()
SERVEUR = os.getenv("SERVEUR_URL", "https://127.0.0.1:8000").rstrip("/")
CA = str(RACINE / "agent" / "ca.pem")
SECRET_FILE = RACINE / "agent" / "secret.json"


def main():
    if not SECRET_FILE.exists():
        sys.exit("Enrôlez d'abord l'agent (agent/secret.json manquant).")
    identite = json.loads(SECRET_FILE.read_text(encoding="utf-8"))
    adresse = sys.argv[1] if len(sys.argv) > 1 else "203.0.113.50"
    if not adresse.startswith("203.0.113."):
        sys.exit("Pour une simulation, utilisez uniquement une adresse 203.0.113.x")

    maintenant = datetime.now(timezone.utc).isoformat()
    evenements = [
        {
            "id_evenement": f"{identite['agent_id']}-sim-{secrets.token_hex(4)}",
            "agent_id": identite["agent_id"],
            "horodatage": maintenant,
            "source": "securite_windows",
            "code": "4625",
            "champs": {
                "compte": "labo_test",
                "type_connexion": "3",
                "ip_source": adresse,
                "port": str(40000 + i),
                "machine": "SIMULATION",
            },
        }
        for i in range(5)
    ]
    corps = json.dumps({"evenements": evenements}, separators=(",", ":")).encode("utf-8")
    horodatage, nonce = int(time.time()), secrets.token_hex(16)
    signature = signer(identite["secret"], "POST", "/evenements", identite["agent_id"], horodatage, nonce, corps)
    entetes = {
        "Content-Type": "application/json",
        "X-Agent-Id": identite["agent_id"],
        "X-Horodatage": str(horodatage),
        "X-Nonce": nonce,
        "X-Signature": signature,
    }
    reponse = httpx.post(SERVEUR + "/evenements", content=corps, headers=entetes, verify=CA, timeout=10)
    print("Réponse du serveur :", reponse.status_code, reponse.text)


if __name__ == "__main__":
    main()
