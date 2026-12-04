import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()

SERVEUR = os.getenv("SERVEUR_URL", "http://127.0.0.1:8000")
AGENT_ID = os.getenv("AGENT_ID", "pme-test-01")
INTERVALLE = int(os.getenv("INTERVALLE_SECONDES", "5"))

DOSSIER = Path(__file__).resolve().parent
FICHIER_ETAT = DOSSIER / "etat.json"
SCRIPT = DOSSIER / "collecte.ps1"


def lire_etat():
    if FICHIER_ETAT.exists():
        return json.loads(FICHIER_ETAT.read_text(encoding="utf-8"))
    return {"dernier_record_id": 0}


def ecrire_etat(etat):
    FICHIER_ETAT.write_text(json.dumps(etat), encoding="utf-8")


def collecter(dernier_id, depuis_minutes):
    commande = [
        "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", str(SCRIPT),
        "-DernierId", str(dernier_id),
        "-DepuisMinutes", str(depuis_minutes),
    ]
    resultat = subprocess.run(commande, capture_output=True, text=True, encoding="utf-8")
    if resultat.returncode != 0:
        raise RuntimeError(resultat.stderr.strip() or "la collecte a échoué")
    sortie = resultat.stdout.strip()
    if not sortie:
        return []
    donnees = json.loads(sortie)
    return [donnees] if isinstance(donnees, dict) else donnees


def convertir(brut):
    cles = ("machine", "compte", "type_connexion", "ip_source", "port", "station", "statut", "sous_statut", "processus")
    return {
        "id_evenement": f"{AGENT_ID}-{brut['record_id']}",
        "agent_id": AGENT_ID,
        "horodatage": brut["horodatage"],
        "source": "securite_windows",
        "code": brut["code"],
        "champs": {cle: brut.get(cle) for cle in cles},
    }


def envoyer(evenements):
    reponse = httpx.post(f"{SERVEUR}/evenements", json={"evenements": evenements}, timeout=10)
    reponse.raise_for_status()
    return reponse.json()


def boucle():
    etat = lire_etat()
    print(f"Agent {AGENT_ID} démarré, serveur {SERVEUR}, tous les {INTERVALLE} s")
    while True:
        try:
            depuis = 60 if etat["dernier_record_id"] == 0 else 0
            bruts = collecter(etat["dernier_record_id"], depuis)
            if bruts:
                lot = [convertir(b) for b in bruts]
                retour = envoyer(lot)
                etat["dernier_record_id"] = max(b["record_id"] for b in bruts)
                ecrire_etat(etat)
                print(f"{len(lot)} événement(s) envoyé(s), {retour['nouveaux']} nouveau(x)")
        except (httpx.HTTPError, RuntimeError, json.JSONDecodeError) as erreur:
            print(f"Erreur : {erreur}", file=sys.stderr)
        time.sleep(INTERVALLE)


if __name__ == "__main__":
    try:
        boucle()
    except KeyboardInterrupt:
        print("Agent arrêté")