import hashlib
import hmac
import ipaddress
import re

ACTIONS = ("bloquer_ip", "lever_blocage", "isoler_poste", "lever_isolation", "restaurer_coffre")
DUREE_MIN = 5
DUREE_MAX = 1440
MAX_BLOCAGES = 5
PREFIXE_REGLE = "Orbit-bloc-"
ID_VALIDE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
CHAMPS_SIGNES = ("id", "agent_id", "action", "ip", "duree_minutes", "cible_ordre", "remis_avant")


def chaine_ordre(ordre):
    valeurs = []
    for champ in CHAMPS_SIGNES:
        valeur = ordre.get(champ)
        valeurs.append("" if valeur is None else str(valeur))
    return "\n".join(valeurs)


def signer_ordre(secret_hex, ordre):
    message = chaine_ordre(ordre).encode("utf-8")
    return hmac.new(bytes.fromhex(secret_hex), message, hashlib.sha256).hexdigest()


def verifier_ordre(secret_hex, ordre, signature):
    return hmac.compare_digest(signer_ordre(secret_hex, ordre), str(signature))


def valider_adresse(texte, protegees=()):
    """Retourne (adresse, '') si elle est bloquable, sinon (None, raison)."""
    try:
        adresse = ipaddress.ip_address(str(texte).strip())
    except ValueError:
        return None, "adresse invalide"
    if getattr(adresse, "ipv4_mapped", None):
        adresse = adresse.ipv4_mapped
    if (
        adresse.is_loopback
        or adresse.is_unspecified
        or adresse.is_multicast
        or adresse.is_link_local
        or adresse.is_reserved
    ):
        return None, "adresse non bloquable"
    for reseau in protegees:
        try:
            if adresse in ipaddress.ip_network(str(reseau), strict=False):
                return None, "adresse protégée"
        except ValueError:
            continue
    return adresse, ""
