import uuid

from commun.ordres import (
    ID_VALIDE,
    signer_ordre,
    valider_adresse,
    verifier_ordre,
)

SECRET = "aa" * 32


def _ordre_exemple():
    return {
        "id": str(uuid.uuid4()),
        "agent_id": "pc-compta-123456",
        "action": "bloquer_ip",
        "ip": "203.0.113.50",
        "duree_minutes": 15,
        "cible_ordre": None,
        "remis_avant": 1700000000,
    }


def test_adresse_publique_exemple_valide():
    adr, raison = valider_adresse("203.0.113.50", ["192.168.1.1"])
    assert str(adr) == "203.0.113.50"
    assert raison == ""


def test_adresse_privee_non_protegee_valide():
    adr, _ = valider_adresse("192.168.1.99", ["192.168.1.1", "192.168.1.216"])
    assert str(adr) == "192.168.1.99"


def test_adresse_invalide_ou_injection_refusee():
    assert valider_adresse("127.0.0.1; calc")[0] is None
    assert valider_adresse("pas-une-ip")[0] is None
    assert valider_adresse("10.0.0.0/8")[0] is None


def test_boucle_locale_et_speciales_refusees():
    for ip in ("127.0.0.1", "::1", "0.0.0.0", "224.0.0.1", "169.254.1.1"):
        adr, raison = valider_adresse(ip)
        assert adr is None, f"{ip} aurait dû être refusée"
        assert raison == "adresse non bloquable"


def test_adresse_protegee_refusee():
    adr, raison = valider_adresse("192.168.1.1", ["192.168.1.1/32"])
    assert adr is None
    assert raison == "adresse protégée"


def test_reseau_protege_refuse():
    adr, raison = valider_adresse("192.168.1.50", ["192.168.1.0/24"])
    assert adr is None
    assert raison == "adresse protégée"


def test_contournement_ipv6_mappee_refuse():
    adr, raison = valider_adresse("::ffff:192.168.1.1", ["192.168.1.1"])
    assert adr is None
    assert raison == "adresse protégée"


def test_contournement_ipv6_mappee_loopback_refuse():
    adr, _ = valider_adresse("::ffff:127.0.0.1")
    assert adr is None


def test_signature_ordre_valide():
    ordre = _ordre_exemple()
    sig = signer_ordre(SECRET, ordre)
    assert verifier_ordre(SECRET, ordre, sig)


def test_signature_ordre_modifie_echoue():
    ordre = _ordre_exemple()
    sig = signer_ordre(SECRET, ordre)
    ordre["ip"] = "192.168.1.1"
    assert not verifier_ordre(SECRET, ordre, sig)


def test_signature_ordre_mauvais_secret_echoue():
    ordre = _ordre_exemple()
    sig = signer_ordre(SECRET, ordre)
    assert not verifier_ordre("bb" * 32, ordre, sig)


def test_id_valide_uuid_uniquement():
    assert ID_VALIDE.match(str(uuid.uuid4()))
    assert not ID_VALIDE.match("1234; net user")
    assert not ID_VALIDE.match("../autre")
