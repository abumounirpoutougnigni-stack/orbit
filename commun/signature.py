import hashlib
import hmac
import time

FENETRE_SECONDES = 300


def empreinte_corps(corps: bytes) -> str:
    return hashlib.sha256(corps).hexdigest()


def chaine_a_signer(methode, chemin, agent_id, horodatage, nonce, corps):
    return "\n".join(
        [methode.upper(), chemin, agent_id, str(horodatage), nonce, empreinte_corps(corps)]
    )


def signer(secret_hex, methode, chemin, agent_id, horodatage, nonce, corps):
    message = chaine_a_signer(methode, chemin, agent_id, horodatage, nonce, corps).encode("utf-8")
    return hmac.new(bytes.fromhex(secret_hex), message, hashlib.sha256).hexdigest()


def verifier_signature(secret_hex, signature_recue, methode, chemin, agent_id, horodatage, nonce, corps):
    attendue = signer(secret_hex, methode, chemin, agent_id, horodatage, nonce, corps)
    return hmac.compare_digest(attendue, signature_recue)


def horodatage_valide(horodatage, maintenant=None, fenetre=FENETRE_SECONDES):
    maintenant = int(time.time() if maintenant is None else maintenant)
    return abs(maintenant - int(horodatage)) <= fenetre


def secret_agent(cle_agents_hex, agent_id, version):
    return hmac.new(
        bytes.fromhex(cle_agents_hex), f"{agent_id}:{version}".encode("utf-8"), hashlib.sha256
    ).hexdigest()
