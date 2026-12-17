from pathlib import Path

import yaml

DOSSIER = Path(__file__).resolve().parents[2] / "catalogue"
GRAVITES = ("basse", "moyenne", "haute", "critique")
BORNES = {
    "seuil": (3, 50),
    "fenetre_secondes": (10, 3600),
    "anti_repetition_secondes": (60, 86400),
}
CHAMPS_MESSAGE = ("titre", "message", "explication", "conseil")


def verifier_regle(regle, nom):
    obligatoires = ("id", "titre", "code", "gravite", "seuil", "fenetre_secondes", "anti_repetition_secondes")
    for cle in obligatoires:
        if cle not in regle:
            raise ValueError(f"{nom} : champ manquant « {cle} »")
    for cle, (mini, maxi) in BORNES.items():
        if not mini <= regle[cle] <= maxi:
            raise ValueError(f"{nom} : {cle} doit être entre {mini} et {maxi}")
    if regle["gravite"] not in GRAVITES:
        raise ValueError(f"{nom} : gravité inconnue")


def charger_regles(dossier=DOSSIER):
    regles = {}
    for fichier in sorted((dossier / "regles").glob("*.yaml")):
        regle = yaml.safe_load(fichier.read_text(encoding="utf-8"))
        verifier_regle(regle, fichier.name)
        regles[regle["id"]] = regle
    return regles


def charger_messages(dossier=DOSSIER):
    return yaml.safe_load((dossier / "messages.yaml").read_text(encoding="utf-8"))


class _Parametres(dict):
    def __missing__(self, cle):
        return "?"


def rendre(regle_id, parametres, messages):
    modele = messages.get(regle_id)
    machine = parametres.get("machine", "une machine")
    if modele is None:
        return {
            "titre": "Événement inhabituel",
            "message": f"Événement inhabituel détecté sur {machine}.",
            "explication": "Le système a repéré une activité qu'il ne sait pas encore expliquer.",
            "conseil": "Consultez les détails techniques.",
        }
    p = _Parametres({cle: str(valeur) for cle, valeur in parametres.items()})
    nombre = int(parametres.get("nombre", 1) or 1)
    duree = int(parametres.get("duree", 1) or 1)
    minutes = int(parametres.get("minutes", 1) or 1)
    p["s"] = "" if nombre <= 1 else "s"
    p["s_duree"] = "" if duree <= 1 else "s"
    p["s_minutes"] = "" if minutes <= 1 else "s"
    ip = parametres.get("ip_source")
    p["origine"] = f"l'adresse {ip}" if ip else "l'ordinateur lui-même"
    return {champ: modele[champ].format_map(p) for champ in CHAMPS_MESSAGE}