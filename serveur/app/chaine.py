import hashlib
import json

GENESE = "0" * 64


def empreinte_entree(precedente, horodatage, acteur, action, cible, detail):
    contenu = json.dumps(
        {"horodatage": horodatage, "acteur": acteur, "action": action, "cible": cible, "detail": detail},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256((precedente + contenu).encode("utf-8")).hexdigest()


def verifier_chaine(entrees):
    """entrees : liste triée par id. Retourne (True, None) ou (False, id de la première incohérence)."""
    precedente = GENESE
    for e in entrees:
        attendue = empreinte_entree(
            precedente, e["horodatage"], e["acteur"], e["action"], e["cible"], e["detail"]
        )
        if e["precedente"] != precedente or e["empreinte"] != attendue:
            return False, e["id"]
        precedente = e["empreinte"]
    return True, None
