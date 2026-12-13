import time

from commun.signature import (
    horodatage_valide,
    secret_agent,
    signer,
    verifier_signature,
)

CLE_TEST = "00" * 32
AGENT = "pme-test-01"


def test_signature_valide():
    secret = secret_agent(CLE_TEST, AGENT, 1)
    corps = b'{"evenements":[]}'
    ts = 1700000000
    sig = signer(secret, "POST", "/evenements", AGENT, ts, "nonce123", corps)
    assert verifier_signature(secret, sig, "POST", "/evenements", AGENT, ts, "nonce123", corps)


def test_corps_modifie_invalide_signature():
    secret = secret_agent(CLE_TEST, AGENT, 1)
    sig = signer(secret, "POST", "/evenements", AGENT, 1700000000, "nonce123", b"corps-a")
    assert not verifier_signature(secret, sig, "POST", "/evenements", AGENT, 1700000000, "nonce123", b"corps-b")


def test_chemin_modifie_invalide_signature():
    secret = secret_agent(CLE_TEST, AGENT, 1)
    corps = b"{}"
    sig = signer(secret, "POST", "/evenements", AGENT, 1700000000, "nonce123", corps)
    assert not verifier_signature(secret, sig, "POST", "/autre", AGENT, 1700000000, "nonce123", corps)


def test_mauvais_secret_invalide_signature():
    secret_bon = secret_agent(CLE_TEST, AGENT, 1)
    secret_faux = secret_agent("ff" * 32, AGENT, 1)
    corps = b"{}"
    sig = signer(secret_faux, "POST", "/evenements", AGENT, 1700000000, "nonce123", corps)
    assert not verifier_signature(secret_bon, sig, "POST", "/evenements", AGENT, 1700000000, "nonce123", corps)


def test_horodatage_fenetre():
    maintenant = int(time.time())
    assert horodatage_valide(maintenant, maintenant=maintenant)
    assert horodatage_valide(maintenant - 299, maintenant=maintenant)
    assert not horodatage_valide(maintenant - 301, maintenant=maintenant)
    assert not horodatage_valide(maintenant + 301, maintenant=maintenant)


def test_rotation_version_change_secret():
    s1 = secret_agent(CLE_TEST, AGENT, 1)
    s2 = secret_agent(CLE_TEST, AGENT, 2)
    assert s1 != s2
    assert len(s1) == 64
