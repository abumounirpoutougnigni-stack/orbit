import base64
import hashlib

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def generer_paire_ed25519() -> tuple[bytes, bytes]:
    """Génère une paire de clés Ed25519 (privée PEM, publique PEM)."""
    privee = Ed25519PrivateKey.generate()
    privee_pem = privee.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    publique_pem = privee.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return privee_pem, publique_pem


def signer_donnees(cle_privee_pem: bytes, donnees: bytes) -> str:
    """Signe des octets bruts avec Ed25519 et retourne la signature en base64."""
    cle = serialization.load_pem_private_key(cle_privee_pem, password=None)
    if not isinstance(cle, Ed25519PrivateKey):
        raise ValueError("Clé privée Ed25519 attendue")
    return base64.b64encode(cle.sign(donnees)).decode("ascii")


def verifier_signature_ed25519(cle_publique_pem: bytes, donnees: bytes, signature_b64: str) -> bool:
    """Vérifie une signature Ed25519 base64. Retourne False si invalide ou altérée."""
    try:
        cle = serialization.load_pem_public_key(cle_publique_pem)
        if not isinstance(cle, Ed25519PublicKey):
            return False
        signature = base64.b64decode(signature_b64.encode("ascii"), validate=True)
        cle.verify(signature, donnees)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def empreinte_sha256(donnees: bytes) -> str:
    return hashlib.sha256(donnees).hexdigest()
