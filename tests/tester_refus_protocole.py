import json
import os
import secrets
import sys
import time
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


def envoyer_brut(corps: bytes, headers: dict):
    return httpx.post(f"{SERVEUR}/evenements", content=corps, headers=headers, verify=CA, timeout=10)


def main():
    if not SECRET_FILE.exists():
        raise SystemExit("Enrôlez d'abord l'agent (agent/secret.json manquant).")
    identite = json.loads(SECRET_FILE.read_text(encoding="utf-8"))
    agent_id = identite["agent_id"]
    secret = identite["secret"]
    corps = json.dumps({"evenements": []}, separators=(",", ":")).encode("utf-8")

    # 1. Sans en-têtes
    r1 = envoyer_brut(corps, {"Content-Type": "application/json"})
    assert r1.status_code == 401, f"Test 1 attendu 401, reçu {r1.status_code}"
    print("OK 1/7 : sans en-têtes -> 401")

    # 2. Agent inconnu
    ts = int(time.time())
    nonce = secrets.token_hex(16)
    r2 = envoyer_brut(corps, {
        "Content-Type": "application/json",
        "X-Agent-Id": "faux-agent-999",
        "X-Horodatage": str(ts),
        "X-Nonce": nonce,
        "X-Signature": "00" * 32,
    })
    assert r2.status_code == 401, f"Test 2 attendu 401, reçu {r2.status_code}"
    print("OK 2/7 : agent inconnu -> 401")

    # 3. Mauvaise signature
    r3 = envoyer_brut(corps, {
        "Content-Type": "application/json",
        "X-Agent-Id": agent_id,
        "X-Horodatage": str(ts),
        "X-Nonce": secrets.token_hex(16),
        "X-Signature": "ff" * 32,
    })
    assert r3.status_code == 401, f"Test 3 attendu 401, reçu {r3.status_code}"
    print("OK 3/7 : mauvaise signature -> 401")

    # 4. Corps modifié après signature
    n4 = secrets.token_hex(16)
    sig4 = signer(secret, "POST", "/evenements", agent_id, ts, n4, corps)
    r4 = envoyer_brut(b'{"evenements": [ ]}', {
        "Content-Type": "application/json",
        "X-Agent-Id": agent_id,
        "X-Horodatage": str(ts),
        "X-Nonce": n4,
        "X-Signature": sig4,
    })
    assert r4.status_code == 401, f"Test 4 attendu 401, reçu {r4.status_code}"
    print("OK 4/7 : corps modifié -> 401")

    # 5. Horodatage expiré (> 5 min)
    ts_vieux = ts - 400
    n5 = secrets.token_hex(16)
    sig5 = signer(secret, "POST", "/evenements", agent_id, ts_vieux, n5, corps)
    r5 = envoyer_brut(corps, {
        "Content-Type": "application/json",
        "X-Agent-Id": agent_id,
        "X-Horodatage": str(ts_vieux),
        "X-Nonce": n5,
        "X-Signature": sig5,
    })
    assert r5.status_code == 401, f"Test 5 attendu 401, reçu {r5.status_code}"
    print("OK 5/7 : horodatage expiré -> 401")

    # 6. Rejeu du même nonce
    n6 = secrets.token_hex(16)
    sig6 = signer(secret, "POST", "/evenements", agent_id, ts, n6, corps)
    headers6 = {
        "Content-Type": "application/json",
        "X-Agent-Id": agent_id,
        "X-Horodatage": str(ts),
        "X-Nonce": n6,
        "X-Signature": sig6,
    }
    r6_ok = envoyer_brut(corps, headers6)
    assert r6_ok.status_code == 200, f"Test 6a attendu 200, reçu {r6_ok.status_code}"
    r6_rejeu = envoyer_brut(corps, headers6)
    assert r6_rejeu.status_code == 401, f"Test 6b attendu 401, reçu {r6_rejeu.status_code}"
    print("OK 6/7 : rejeu du même nonce -> 401")

    # 7. Usurpation d'agent_id dans le corps JSON
    corps_usurpe = json.dumps({
        "evenements": [{
            "id_evenement": f"autre-999999",
            "agent_id": "autre-agent",
            "horodatage": "2026-12-13T12:00:00Z",
            "source": "securite_windows",
            "code": "4625",
            "champs": {},
        }]
    }, separators=(",", ":")).encode("utf-8")
    n7 = secrets.token_hex(16)
    sig7 = signer(secret, "POST", "/evenements", agent_id, ts, n7, corps_usurpe)
    r7 = envoyer_brut(corps_usurpe, {
        "Content-Type": "application/json",
        "X-Agent-Id": agent_id,
        "X-Horodatage": str(ts),
        "X-Nonce": n7,
        "X-Signature": sig7,
    })
    assert r7.status_code == 403, f"Test 7 attendu 403, reçu {r7.status_code}"
    print("OK 7/7 : usurpation d'agent_id -> 403")

    print("\nTous les 7 tests de refus du protocole ont réussi !")


if __name__ == "__main__":
    main()
