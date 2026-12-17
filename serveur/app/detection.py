from collections import Counter, defaultdict
from datetime import timedelta

IP_ABSENTES = {"", "-", None}


def cle_regroupement(champs):
    """Origine d'un échec : l'adresse si elle existe, sinon le compte visé."""
    ip = champs.get("ip_source")
    if ip in IP_ABSENTES:
        return "compte:" + str(champs.get("compte") or "inconnu")
    return str(ip)


def detecter_force_brute(evenements, regle):
    fenetre = timedelta(seconds=regle["fenetre_secondes"])
    groupes = defaultdict(list)
    for e in evenements:
        if str(e["code"]) != str(regle["code"]):
            continue
        groupes[(e["agent_id"], cle_regroupement(e["champs"]))].append(e)

    detections = []
    for (agent_id, cle), liste in groupes.items():
        liste.sort(key=lambda e: e["horodatage"])
        meilleure = []
        debut = 0
        for fin in range(len(liste)):
            while liste[fin]["horodatage"] - liste[debut]["horodatage"] > fenetre:
                debut += 1
            if fin - debut + 1 > len(meilleure):
                meilleure = liste[debut : fin + 1]
        if len(meilleure) < regle["seuil"]:
            continue

        duree = (meilleure[-1]["horodatage"] - meilleure[0]["horodatage"]).total_seconds()
        comptes = Counter(str(e["champs"].get("compte") or "inconnu") for e in meilleure)
        premier = meilleure[0]["champs"]
        detections.append(
            {
                "regle_id": regle["id"],
                "agent_id": agent_id,
                "cle": cle,
                "gravite": regle["gravite"],
                "parametres": {
                    "machine": premier.get("machine") or agent_id,
                    "nombre": len(meilleure),
                    "duree": max(1, round(duree)),
                    "ip_source": "" if cle.startswith("compte:") else cle,
                    "compte": comptes.most_common(1)[0][0],
                    "dernier_evenement": meilleure[-1]["horodatage"].isoformat(),
                },
                "evenements_lies": [e["id_evenement"] for e in meilleure],
            }
        )
    return detections


def detecter_agents_silencieux(agents, regle, maintenant):
    limite = timedelta(seconds=regle["fenetre_secondes"])
    detections = []
    for a in agents:
        if not a.get("actif", True):
            continue
        derniere = a.get("derniere_activite")
        if derniere is None:
            continue
        ecart = maintenant - derniere
        if ecart < limite:
            continue
        minutes = max(1, round(ecart.total_seconds() / 60))
        detections.append(
            {
                "regle_id": regle["id"],
                "agent_id": a["agent_id"],
                "cle": "silence",
                "gravite": regle["gravite"],
                "parametres": {
                    "machine": a.get("nom") or a["agent_id"],
                    "minutes": minutes,
                    "dernier_evenement": derniere.isoformat(),
                },
                "evenements_lies": [],
            }
        )
    return detections


def detecter_chiffrement_fichiers(evenements, regle):
    fenetre = timedelta(seconds=regle["fenetre_secondes"])
    groupes = defaultdict(list)
    for e in evenements:
        champs = e.get("champs") or {}
        if not (champs.get("extension_changee") or champs.get("forte_entropie")):
            continue
        dossier = str(champs.get("dossier") or "inconnu")
        groupes[(e["agent_id"], dossier)].append(e)

    detections = []
    for (agent_id, dossier), liste in groupes.items():
        liste.sort(key=lambda e: e["horodatage"])
        meilleure = []
        debut = 0
        for fin in range(len(liste)):
            while liste[fin]["horodatage"] - liste[debut]["horodatage"] > fenetre:
                debut += 1
            if fin - debut + 1 > len(meilleure):
                meilleure = liste[debut : fin + 1]
        if len(meilleure) < regle["seuil"]:
            continue
        duree = (meilleure[-1]["horodatage"] - meilleure[0]["horodatage"]).total_seconds()
        premier = meilleure[0]["champs"]
        detections.append(
            {
                "regle_id": regle["id"],
                "agent_id": agent_id,
                "cle": f"dossier:{dossier}",
                "gravite": regle["gravite"],
                "parametres": {
                    "machine": premier.get("machine") or agent_id,
                    "nombre": len(meilleure),
                    "duree": max(1, round(duree)),
                    "dossier": dossier,
                    "dernier_evenement": meilleure[-1]["horodatage"].isoformat(),
                },
                "evenements_lies": [e["id_evenement"] for e in meilleure],
            }
        )
    return detections