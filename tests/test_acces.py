import os

import pyotp
from cryptography.fernet import Fernet

os.environ.setdefault("CLE_FERNET", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://orbit:test@127.0.0.1:5432/orbit_dev")

from argon2 import PasswordHasher  # noqa: E402
from serveur.app.acces import chiffrer_totp, dechiffrer_totp, empreinte, hacher_mot_de_passe  # noqa: E402


def test_argon2_hachage_et_verification():
    h = hacher_mot_de_passe("MonMotDePasseRobuste123!")
    assert h.startswith("$argon2")
    assert PasswordHasher().verify(h, "MonMotDePasseRobuste123!")


def test_chiffrement_totp_fernet():
    secret = pyotp.random_base32()
    chiffre = chiffrer_totp(secret)
    assert chiffre != secret
    assert dechiffrer_totp(chiffre) == secret


def test_verification_totp():
    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret)
    assert totp.verify(totp.now(), valid_window=1)
    assert not totp.verify("000000", valid_window=0) or totp.now() == "000000"


def test_empreinte_sha256():
    e = empreinte("ABCD-1234")
    assert len(e) == 64
    assert e == empreinte("ABCD-1234")
    assert e != empreinte("ABCD-1235")
