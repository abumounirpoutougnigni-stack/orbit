import argparse
import json
import os
import secrets
import subprocess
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
INTERVALLE = int(os.getenv("INTERVALLE_SECONDES", "5"))

DOSSIER = Path(__file__).resolve().parent
FICHIER_ETAT = DOSSIER / "etat.json"
FICHIER_SECRET = DOSSIER / "secret.json"
FICHIER_CA = DOSSIER / "ca.pem"
SCRIPT = DOSSIER / "collecte.ps1"


def verifier_ca():
    if not FICHIER_CA.exists():
        sys.exit("Fichier agent\\ca.pem introuvable : copiez le certificat public de l'autorité locale.")


def restreindre_acces(chemin):
    # Administrateurs et Système seulement (identifiants indépendants de la langue de Windows)
    subprocess.run(
        ["icacls", str(chemin), "/inheritance:r", "/grant:r", "*S-1-5-32-544:F", "/grant:r", "*S-1-5-18:F"],
        capture_output=True,
        check=False,
    )


def enroler(jeton):
    verifier_ca()
    nom = os.getenv("AGENT_NOM") or os.getenv("COMPUTERNAME", "pc")
    reponse = httpx.post(
        f"{SERVEUR}/enrolement",
        json={"jeton": jeton, "nom": nom},
        verify=str(FICHIER_CA),
        timeout=10,
    )
    if reponse.status_code != 200:
        sys.exit(f"Enrôlement refusé ({reponse.status_code}) : jeton expiré, déjà utilisé ou incorrect.")
    donnees = reponse.json()
    FICHIER_SECRET.write_text(
        json.dumps({"agent_id": donnees["agent_id"], "secret": donnees["secret"]}),
        encoding="utf-8",
    )
    restreindre_acces(FICHIER_SECRET)
    print("Enrôlement réussi, identifiant :", donnees["agent_id"])


def charger_identite():
    if not FICHIER_SECRET.exists():
        sys.exit("Agent non enrôlé : python agent\\agent.py --enroler LE_JETON")
    return json.loads(FICHIER_SECRET.read_text(encoding="utf-8"))


def lire_etat():
    if FICHIER_ETAT.exists():
        return json.loads(FICHIER_ETAT.read_text(encoding="utf-8"))
    return {"dernier_record_id": 0}


def ecrire_etat(etat):
    FICHIER_ETAT.write_text(json.dumps(etat), encoding="utf-8")


def collecter(dernier_id, depuis_minutes):
    commande = [
        "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
        "-DernierId", str(dernier_id), "-DepuisMinutes", str(depuis_minutes),
    ]
    resultat = subprocess.run(commande, capture_output=True, text=True, encoding="utf-8")
    if resultat.returncode != 0:
        raise RuntimeError(resultat.stderr.strip() or "la collecte a échoué")
    sortie = resultat.stdout.strip()
    if not sortie:
        return []
    donnees = json.loads(sortie)
    return [donnees] if isinstance(donnees, dict) else donnees


def convertir(brut, agent_id):
    cles = ("compte", "type_connexion", "ip_source", "port", "station", "statut", "sous_statut", "processus", "machine")
    return {
        "id_evenement": f"{agent_id}-{brut['record_id']}",
        "agent_id": agent_id,
        "horodatage": brut["horodatage"],
        "source": "securite_windows",
        "code": brut["code"],
        "champs": {cle: brut.get(cle) for cle in cles},
    }


def envoyer(identite, evenements):
    corps = json.dumps({"evenements": evenements}, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    horodatage = int(time.time())
    nonce = secrets.token_hex(16)
    signature = signer(identite["secret"], "POST", "/evenements", identite["agent_id"], horodatage, nonce, corps)
    entetes = {
        "Content-Type": "application/json",
        "X-Agent-Id": identite["agent_id"],
        "X-Horodatage": str(horodatage),
        "X-Nonce": nonce,
        "X-Signature": signature,
    }
    reponse = httpx.post(
        f"{SERVEUR}/evenements",
        content=corps,
        headers=entetes,
        verify=str(FICHIER_CA),
        timeout=10,
    )
    reponse.raise_for_status()
    return reponse.json()


def boucle():
    verifier_ca()
    identite = charger_identite()
    etat = lire_etat()
    print(f"Agent {identite['agent_id']} démarré, serveur {SERVEUR}, tous les {INTERVALLE} s")
    while True:
        try:
            depuis = 60 if etat["dernier_record_id"] == 0 else 0
            bruts = collecter(etat["dernier_record_id"], depuis)
            if bruts:
                lot = [convertir(b, identite["agent_id"]) for b in bruts]
                retour = envoyer(identite, lot)
                etat["dernier_record_id"] = max(b["record_id"] for b in bruts)
                ecrire_etat(etat)
                print(f"{len(lot)} événement(s) envoyé(s), {retour['nouveaux']} nouveau(x)")
        except (httpx.HTTPError, RuntimeError, json.JSONDecodeError) as erreur:
            print(f"Erreur : {type(erreur).__name__}", file=sys.stderr)
        time.sleep(INTERVALLE)


if __name__ == "__main__":
    analyseur = argparse.ArgumentParser(description="Agent Orbit")
    analyseur.add_argument("--enroler", metavar="JETON", help="enrôle cet agent avec un jeton à usage unique")
    arguments = analyseur.parse_args()
    if arguments.enroler:
        enroler(arguments.enroler)
    else:
        try:
            boucle()
        except KeyboardInterrupt:
            print("Agent arrêté")
