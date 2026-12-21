import ipaddress
import json
import socket
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from commun.ordres import (
    ACTIONS,
    DUREE_MAX,
    DUREE_MIN,
    ID_VALIDE,
    MAX_BLOCAGES,
    PREFIXE_REGLE,
    valider_adresse,
    verifier_ordre,
)

try:
    from agent.bouclier import CoffreFort
except ImportError:
    from bouclier import CoffreFort

DOSSIER = Path(__file__).resolve().parent
FICHIER_BLOCAGES = DOSSIER / "blocages.json"
FICHIER_QUARANTAINE = DOSSIER / "quarantaine.json"
REGLES_QUARANTAINE = (
    "Orbit-Quarantaine-Allow-Serveur",
    "Orbit-Quarantaine-Block-Out",
    "Orbit-Quarantaine-Block-In",
)


def restreindre_acces(chemin: Path) -> None:
    subprocess.run(
        ["icacls", str(chemin), "/inheritance:r", "/grant:r", "*S-1-5-32-544:F", "/grant:r", "*S-1-5-18:F"],
        capture_output=True,
        check=False,
    )


def adresses_locales_protegees(serveur_url: str) -> list[str]:
    hote = urlparse(serveur_url).hostname or ""
    try:
        adr = ipaddress.ip_address(hote)
        return [str(adr)]
    except ValueError:
        return []


def charger_blocages(fichier: Path = FICHIER_BLOCAGES) -> dict:
    if fichier.exists():
        return json.loads(fichier.read_text(encoding="utf-8"))
    return {}


def sauvegarder_blocages(blocages: dict, fichier: Path = FICHIER_BLOCAGES) -> None:
    fichier.write_text(json.dumps(blocages, indent=2), encoding="utf-8")
    restreindre_acces(fichier)


def nom_regle(ordre_id: str) -> str:
    return f"{PREFIXE_REGLE}{ordre_id}"


def executer_netsh(args: list[str]) -> tuple[bool, str]:
    resultat = subprocess.run(
        ["netsh", "advfirewall", "firewall", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    sortie = (resultat.stdout or resultat.stderr or "").strip()
    return resultat.returncode == 0, sortie[:180]


def valider_ordre_local(ordre: dict, identite: dict, protegees: list[str], blocages: dict, maintenant: int | None = None) -> tuple[bool, str]:
    maintenant = int(time.time() if maintenant is None else maintenant)
    if not verifier_ordre(identite["secret"], ordre, ordre.get("signature", "")):
        return False, "signature invalide"
    if ordre.get("agent_id") != identite["agent_id"]:
        return False, "identifiant agent différent"
    ordre_id = str(ordre.get("id", ""))
    if not ID_VALIDE.match(ordre_id):
        return False, "identifiant ordre invalide"
    try:
        remis_avant = int(ordre.get("remis_avant", 0))
    except (TypeError, ValueError):
        return False, "échéance invalide"
    if remis_avant < maintenant:
        return False, "ordre expiré avant exécution"
    action = ordre.get("action")
    if action not in ACTIONS:
        return False, "action non autorisée"
    if action in ("isoler_poste", "lever_isolation", "restaurer_coffre"):
        return True, action
    try:
        duree = int(ordre.get("duree_minutes", 0))
    except (TypeError, ValueError):
        return False, "durée invalide"
    if not (DUREE_MIN <= duree <= DUREE_MAX):
        return False, "durée hors bornes"
    ip, raison = valider_adresse(ordre.get("ip", ""), protegees)
    if ip is None:
        return False, raison
    if action == "bloquer_ip":
        if len(blocages) >= MAX_BLOCAGES:
            return False, "plafond local de blocages atteint"
        if any(b.get("ip") == str(ip) for b in blocages.values()):
            return False, "adresse déjà bloquée localement"
    elif action == "lever_blocage":
        cible = str(ordre.get("cible_ordre") or "")
        if not ID_VALIDE.match(cible):
            return False, "cible de levée invalide"
    return True, str(ip)


def activer_quarantaine_reseau(
    serveur_url: str,
    executeur=executer_netsh,
    fichier_etat: Path = FICHIER_QUARANTAINE,
) -> tuple[bool, str]:
    """Isole le poste sur le réseau tout en conservant la liaison vers le serveur Orbit."""
    hote = (urlparse(serveur_url).hostname or "").strip()
    ip_serveur = ""
    if hote:
        try:
            ip_serveur = socket.gethostbyname(hote)
        except OSError:
            ip_serveur = ""

    for regle in REGLES_QUARANTAINE:
        executeur(["delete", "rule", f"name={regle}"])

    if ip_serveur:
        ok_allow, det = executeur(
            ["add", "rule", f"name={REGLES_QUARANTAINE[0]}", "dir=out", "action=allow", f"remoteip={ip_serveur}"]
        )
        if not ok_allow:
            return False, det or "échec règle allow serveur"

    ok_out, det_out = executeur(["add", "rule", f"name={REGLES_QUARANTAINE[1]}", "dir=out", "action=block"])
    ok_in, det_in = executeur(["add", "rule", f"name={REGLES_QUARANTAINE[2]}", "dir=in", "action=block"])
    if not (ok_out and ok_in):
        return False, det_out or det_in or "échec activation quarantaine"

    fichier_etat.write_text(
        json.dumps({"active": True, "depuis": datetime.now(timezone.utc).isoformat()}),
        encoding="utf-8",
    )
    return True, "poste isolé en quarantaine réseau"


def lever_quarantaine_reseau(
    executeur=executer_netsh,
    fichier_etat: Path = FICHIER_QUARANTAINE,
) -> tuple[bool, str]:
    for regle in REGLES_QUARANTAINE:
        executeur(["delete", "rule", f"name={regle}"])
    fichier_etat.unlink(missing_ok=True)
    return True, "quarantaine levée"


def appliquer_ordre(
    ordre: dict,
    identite: dict,
    protegees: list[str],
    fichier: Path = FICHIER_BLOCAGES,
    executeur=executer_netsh,
    serveur_url: str = "",
    coffre: CoffreFort | None = None,
) -> tuple[str, str]:
    blocages = charger_blocages(fichier)
    ok, info = valider_ordre_local(ordre, identite, protegees, blocages)
    if not ok:
        return "refuse", info

    action = ordre["action"]
    if action == "isoler_poste":
        succes, detail = activer_quarantaine_reseau(serveur_url, executeur=executeur)
        return ("execute" if succes else "echec"), detail
    if action == "lever_isolation":
        succes, detail = lever_quarantaine_reseau(executeur=executeur)
        return ("execute" if succes else "echec"), detail
    if action == "restaurer_coffre":
        gestion_coffre = coffre or CoffreFort()
        restaures = gestion_coffre.restaurer_tout()
        return "execute", f"{len(restaures)} fichier(s) restauré(s)"

    if action == "bloquer_ip":
        regle = nom_regle(ordre["id"])
        succes, detail = executeur(
            ["add", "rule", f"name={regle}", "dir=in", "action=block", f"remoteip={info}"]
        )
        if not succes:
            return "echec", detail or "échec netsh"
        blocages[ordre["id"]] = {
            "ip": info,
            "regle": regle,
            "expire_le": int(time.time()) + int(ordre["duree_minutes"]) * 60,
        }
        sauvegarder_blocages(blocages, fichier)
        return "execute", f"règle {regle} ajoutée"

    cible = ordre["cible_ordre"]
    regle = nom_regle(cible)
    succes, detail = executeur(["delete", "rule", f"name={regle}"])
    if cible in blocages:
        del blocages[cible]
        sauvegarder_blocages(blocages, fichier)
    if not succes and "aucune" not in detail.lower() and "no rules" not in detail.lower():
        return "echec", detail or "échec suppression netsh"
    return "execute", f"règle {regle} supprimée"


def purger_expires(fichier: Path = FICHIER_BLOCAGES, executeur=executer_netsh) -> list[str]:
    blocages = charger_blocages(fichier)
    if not blocages:
        return []
    maintenant = int(time.time())
    expires = [oid for oid, info in blocages.items() if int(info.get("expire_le", 0)) <= maintenant]
    if not expires:
        return []
    for oid in expires:
        regle = blocages[oid].get("regle") or nom_regle(oid)
        executeur(["delete", "rule", f"name={regle}"])
        del blocages[oid]
    sauvegarder_blocages(blocages, fichier)
    return expires
