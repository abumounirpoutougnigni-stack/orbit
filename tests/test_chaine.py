from serveur.app.chaine import GENESE, empreinte_entree, verifier_chaine


def _construire_chaine(actions):
    entrees = []
    prec = GENESE
    for idx, (acteur, action, cible, detail) in enumerate(actions, start=1):
        h = f"2026-12-14T10:00:0{idx}+00:00"
        emp = empreinte_entree(prec, h, acteur, action, cible, detail)
        entrees.append(
            {
                "id": idx,
                "horodatage": h,
                "acteur": acteur,
                "action": action,
                "cible": cible,
                "detail": detail,
                "precedente": prec,
                "empreinte": emp,
            }
        )
        prec = emp
    return entrees


def test_chaine_vide_valide():
    assert verifier_chaine([]) == (True, None)


def test_chaine_valide():
    entrees = _construire_chaine(
        [
            ("mounir", "connexion", "127.0.0.1", {}),
            ("mounir", "ordre_cree", "ord-1", {"ip": "203.0.113.50"}),
            ("agent-1", "ordre_execute", "ord-1", {"detail": "ok"}),
        ]
    )
    assert verifier_chaine(entrees) == (True, None)


def test_modification_acteur_detectee():
    entrees = _construire_chaine(
        [
            ("mounir", "connexion", "127.0.0.1", {}),
            ("mounir", "ordre_cree", "ord-1", {"ip": "203.0.113.50"}),
        ]
    )
    entrees[0]["acteur"] = "intrus"
    assert verifier_chaine(entrees) == (False, 1)


def test_modification_detail_detectee():
    entrees = _construire_chaine(
        [
            ("mounir", "connexion", "127.0.0.1", {}),
            ("mounir", "ordre_cree", "ord-1", {"ip": "203.0.113.50"}),
        ]
    )
    entrees[1]["detail"] = {"ip": "198.51.100.1"}
    assert verifier_chaine(entrees) == (False, 2)


def test_suppression_entree_milieu_detectee():
    entrees = _construire_chaine(
        [
            ("mounir", "connexion", "127.0.0.1", {}),
            ("mounir", "ordre_cree", "ord-1", {}),
            ("agent-1", "ordre_execute", "ord-1", {}),
        ]
    )
    del entrees[1]
    assert verifier_chaine(entrees) == (False, 3)


def test_echange_deux_entrees_detecte():
    entrees = _construire_chaine(
        [
            ("mounir", "connexion", "127.0.0.1", {}),
            ("mounir", "ordre_cree", "ord-1", {}),
        ]
    )
    entrees[0], entrees[1] = entrees[1], entrees[0]
    assert verifier_chaine(entrees) == (False, 2)


def test_empreinte_genese_alteree_detectee():
    entrees = _construire_chaine([("mounir", "connexion", "127.0.0.1", {})])
    entrees[0]["precedente"] = "f" * 64
    assert verifier_chaine(entrees) == (False, 1)
