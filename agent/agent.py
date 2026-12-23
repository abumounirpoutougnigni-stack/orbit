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
DOSSIER = Path(__file__).resolve().parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(DOSSIER))

from commun.signature import signer  # noqa: E402
from fichiers import GestionnaireSurveillance  # noqa: E402

try:
    from maj_client import appliquer_mise_a_jour  # noqa: E402
except ImportError as _err_maj:
    appliquer_mise_a_jour = None
    print(f"Auto-mise à jour désactivée ({_err_maj})", file=sys.stderr)
from parefeu import (  # noqa: E402
    activer_quarantaine_reseau,
    adresses_locales_protegees,
    appliquer_ordre,
    purger_expires,
    restreindre_acces,
)
from tampon import compter, empiler, lire_lot, supprimer  # noqa: E402

load_dotenv(RACINE / ".env", override=True)

SERVEUR = os.getenv("SERVEUR_URL", "https://127.0.0.1:8000").rstrip("/")
INTERVALLE = int(os.getenv("INTERVALLE_SECONDES", "5"))
DOSSIER_SURVEILLE = os.getenv("DOSSIER_SURVEILLE", r"C:\labo\comptabilite_test")

FICHIER_ETAT = DOSSIER / "etat.json"
FICHIER_SECRET = DOSSIER / "secret.json"
FICHIER_CA = DOSSIER / "ca.pem"
FICHIER_DOSSIERS = DOSSIER / "dossiers.json"
FICHIER_CLE_MAJ = DOSSIER / "maj_publique.pem"
FICHIER_VERSION_MAJ = DOSSIER / "version_maj.txt"
FICHIER_JETON_INSTALL = RACINE / "jeton_installation.txt"
SCRIPT = DOSSIER / "collecte.ps1"


def tls_verify():
    if FICHIER_CA.exists():
        return str(FICHIER_CA)
    if SERVEUR.startswith("https://"):
        return True
    if os.getenv("ORBIT_ALLOW_HTTP") == "1":
        return False
    sys.exit("Serveur HTTPS requis (ou copiez agent\\ca.pem pour un certificat local).")


def enroler(jeton):
    nom = os.getenv("AGENT_NOM") or os.getenv("COMPUTERNAME", "pc")
    reponse = httpx.post(
        f"{SERVEUR}/enrolement",
        json={"jeton": jeton.strip(), "nom": nom},
        verify=tls_verify(),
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


def enroler_depuis_fichier(chemin: Path | None = None):
    cible = Path(chemin) if chemin else FICHIER_JETON_INSTALL
    if not cible.exists():
        sys.exit(f"Fichier de jeton introuvable : {cible}")
    jeton = cible.read_text(encoding="utf-8").strip()
    if not jeton:
        sys.exit(f"Fichier de jeton vide : {cible}")
    enroler(jeton)
    cible.unlink(missing_ok=True)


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
    cles = (
        "compte", "acteur", "membre", "type_connexion", "ip_source",
        "port", "station", "statut", "sous_statut", "processus", "machine",
    )
    return {
        "id_evenement": f"{agent_id}-{brut['record_id']}",
        "agent_id": agent_id,
        "horodatage": brut["horodatage"],
        "source": "securite_windows",
        "code": brut["code"],
        "champs": {cle: brut.get(cle) for cle in cles},
    }


def _reponse_signee(identite, methode, chemin, corps: bytes = b"", timeout: int = 10):
    horodatage = int(time.time())
    nonce = secrets.token_hex(16)
    signature = signer(identite["secret"], methode, chemin, identite["agent_id"], horodatage, nonce, corps)
    entetes = {
        "Content-Type": "application/json",
        "X-Agent-Id": identite["agent_id"],
        "X-Horodatage": str(horodatage),
        "X-Nonce": nonce,
        "X-Signature": signature,
    }
    reponse = httpx.request(
        methode,
        f"{SERVEUR}{chemin}",
        content=corps if methode != "GET" else None,
        headers=entetes,
        verify=tls_verify(),
        timeout=timeout,
    )
    reponse.raise_for_status()
    return reponse


def requete_signee(identite, methode, chemin, corps: bytes = b""):
    return _reponse_signee(identite, methode, chemin, corps=corps).json()


def envoyer(identite, evenements):
    corps = json.dumps({"evenements": evenements}, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return requete_signee(identite, "POST", "/evenements", corps)


def traiter_ordres(identite, protegees):
    for ordre_id in purger_expires():
        corps = json.dumps({"statut": "termine", "detail": "expiré"}, separators=(",", ":")).encode("utf-8")
        try:
            requete_signee(identite, "POST", f"/api/agent/ordres/{ordre_id}/resultat", corps)
            print(f"Blocage expiré et supprimé : {ordre_id}")
        except httpx.HTTPError:
            pass

    ordres = requete_signee(identite, "GET", "/api/agent/ordres")
    for ordre in ordres:
        statut, detail = appliquer_ordre(ordre, identite, protegees, serveur_url=SERVEUR)
        corps = json.dumps({"statut": statut, "detail": detail}, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        requete_signee(identite, "POST", f"/api/agent/ordres/{ordre['id']}/resultat", corps)
        print(f"Ordre {ordre['id']} ({ordre.get('action')} {ordre.get('ip')}) -> {statut} ({detail})")


def vider_tampon(identite):
    total_envoyes = 0
    total_nouveaux = 0
    while True:
        lot = lire_lot(limite=100)
        if not lot:
            break
        retour = envoyer(identite, lot)
        supprimer([e["id_evenement"] for e in lot])
        total_envoyes += len(lot)
        total_nouveaux += int(retour.get("nouveaux", 0))
    if total_envoyes:
        print(f"{total_envoyes} événement(s) envoyé(s), {total_nouveaux} nouveau(x)")


def _cibles_par_defaut() -> list[dict]:
    cibles = []
    if DOSSIER_SURVEILLE and Path(DOSSIER_SURVEILLE).exists():
        cibles.append({"chemin": DOSSIER_SURVEILLE, "libelle": "Défaut", "utilisateurs_autorises": []})
    if FICHIER_DOSSIERS.exists():
        try:
            sauvegardees = json.loads(FICHIER_DOSSIERS.read_text(encoding="utf-8"))
            deja = {c["chemin"] for c in cibles}
            for d in sauvegardees:
                if d.get("chemin") and d["chemin"] not in deja:
                    cibles.append(d)
                    deja.add(d["chemin"])
        except (OSError, json.JSONDecodeError):
            pass
    return cibles


def synchroniser_dossiers(identite, gestionnaire: GestionnaireSurveillance):
    distants = requete_signee(identite, "GET", "/api/agent/dossiers-surveilles")
    FICHIER_DOSSIERS.write_text(json.dumps(distants, ensure_ascii=False), encoding="utf-8")
    cibles = list(distants)
    deja = {c["chemin"] for c in cibles}
    if DOSSIER_SURVEILLE and Path(DOSSIER_SURVEILLE).exists() and DOSSIER_SURVEILLE not in deja:
        cibles.append({"chemin": DOSSIER_SURVEILLE, "libelle": "Défaut", "utilisateurs_autorises": []})
    actifs = gestionnaire.synchroniser(cibles)
    if actifs:
        print("Surveillance fichiers active sur :", ", ".join(actifs))


def verifier_et_appliquer_maj(identite, redemarrer: bool = True) -> bool:
    if appliquer_mise_a_jour is None or not FICHIER_CLE_MAJ.exists():
        return False
    info = requete_signee(identite, "GET", "/api/agent/mise-a-jour")
    if not info.get("disponible"):
        return False
    version = str(info.get("version", "")).strip()
    if not version:
        return False
    version_locale = (
        FICHIER_VERSION_MAJ.read_text(encoding="utf-8").strip() if FICHIER_VERSION_MAJ.exists() else ""
    )
    if version == version_locale:
        return False

    archive_bytes = _reponse_signee(
        identite, "GET", info.get("url", "/api/agent/mise-a-jour/archive"), timeout=30
    ).content
    fichiers = appliquer_mise_a_jour(
        archive_bytes,
        info["signature"],
        FICHIER_CLE_MAJ.read_bytes(),
        RACINE,
        sha256_attendu=info.get("sha256"),
    )
    FICHIER_VERSION_MAJ.write_text(version, encoding="utf-8")
    print(f"Mise à jour {version} appliquée ({len(fichiers)} fichier(s)).")
    if redemarrer:
        os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve())])
    return True


def boucle():
    tls_verify()
    identite = charger_identite()
    etat = lire_etat()
    protegees = adresses_locales_protegees(SERVEUR)
    quarantaine_a_signaler = {"flag": False}

    def _reflexe_appat(chemin_appat: Path):
        ok, detail = activer_quarantaine_reseau(SERVEUR)
        quarantaine_a_signaler["flag"] = True
        print(f"[BOUCLIER] Appât touché ({chemin_appat.name}) -> {detail}", file=sys.stderr)

    gestionnaire = GestionnaireSurveillance(identite["agent_id"], on_appat=_reflexe_appat)
    actifs = gestionnaire.synchroniser(_cibles_par_defaut())
    if actifs:
        print("Surveillance fichiers active sur :", ", ".join(actifs))
    print(f"Agent {identite['agent_id']} démarré, serveur {SERVEUR}, tous les {INTERVALLE} s")
    tour = 0
    try:
        while True:
            try:
                depuis = 60 if etat["dernier_record_id"] == 0 else 0
                bruts = collecter(etat["dernier_record_id"], depuis)
                if bruts:
                    lot = [convertir(b, identite["agent_id"]) for b in bruts]
                    empiler(lot)
                    etat["dernier_record_id"] = max(b["record_id"] for b in bruts)
                    ecrire_etat(etat)
                evenements_fichiers = gestionnaire.vider()
                if evenements_fichiers:
                    empiler(evenements_fichiers)
            except (RuntimeError, json.JSONDecodeError) as erreur:
                print(f"Erreur collecte : {type(erreur).__name__}", file=sys.stderr)

            try:
                if tour % 6 == 0:
                    synchroniser_dossiers(identite, gestionnaire)
                if quarantaine_a_signaler["flag"]:
                    requete_signee(identite, "POST", "/api/agent/quarantaine", b"{}")
                    quarantaine_a_signaler["flag"] = False
                if tour % 60 == 0:
                    verifier_et_appliquer_maj(identite)
                vider_tampon(identite)
                traiter_ordres(identite, protegees)
            except (httpx.HTTPError, json.JSONDecodeError, ValueError) as erreur:
                en_attente = compter()
                print(
                    f"Serveur injoignable ({type(erreur).__name__}) — {en_attente} événement(s) en tampon",
                    file=sys.stderr,
                )
            tour += 1
            time.sleep(INTERVALLE)
    finally:
        gestionnaire.arreter()


if __name__ == "__main__":
    analyseur = argparse.ArgumentParser(description="Agent Orbit")
    analyseur.add_argument("--enroler", metavar="JETON", help="enrôle cet agent avec un jeton")
    analyseur.add_argument(
        "--enroler-fichier",
        nargs="?",
        const=str(FICHIER_JETON_INSTALL),
        metavar="CHEMIN",
        help="enrôle cet agent depuis un fichier jeton_installation.txt puis le supprime",
    )
    arguments = analyseur.parse_args()
    if arguments.enroler:
        enroler(arguments.enroler)
    elif arguments.enroler_fichier:
        enroler_depuis_fichier(Path(arguments.enroler_fichier))
    else:
        try:
            boucle()
        except KeyboardInterrupt:
            print("Agent arrêté")
