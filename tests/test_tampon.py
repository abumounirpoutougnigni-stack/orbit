from agent.tampon import compter, empiler, lire_lot, supprimer


def _ev(idx):
    return {
        "id_evenement": f"pme-test-01-{idx}",
        "agent_id": "pme-test-01",
        "horodatage": "2026-12-17T09:00:00Z",
        "source": "securite_windows",
        "code": "4625",
        "champs": {"compte": "labo_test"},
    }


def test_empiler_et_deduplication(tmp_path):
    db = tmp_path / "tampon.db"
    assert compter(db) == 0
    ajoutes = empiler([_ev(1), _ev(2), _ev(1)], fichier=db)
    assert ajoutes == 2
    assert compter(db) == 2


def test_ordre_fifo_et_suppression(tmp_path):
    db = tmp_path / "tampon.db"
    empiler([_ev(10), _ev(11), _ev(12)], fichier=db)
    lot = lire_lot(limite=2, fichier=db)
    assert [e["id_evenement"] for e in lot] == ["pme-test-01-10", "pme-test-01-11"]
    supprimer([e["id_evenement"] for e in lot], fichier=db)
    assert compter(db) == 1
    reste = lire_lot(limite=10, fichier=db)
    assert [e["id_evenement"] for e in reste] == ["pme-test-01-12"]
