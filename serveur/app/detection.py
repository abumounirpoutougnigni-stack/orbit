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


def detecter_unitaire(evenements, regle):
    detections = []
    for e in evenements:
        if str(e["code"]) != str(regle["code"]):
            continue
        champs = e.get("champs") or {}
        compte = str(champs.get("compte") or "-")
        acteur = str(champs.get("acteur") or "inconnu")
        dossier = str(champs.get("dossier") or "-")
        ident = dossier if (compte == "-" and dossier != "-") else compte
        detections.append(
            {
                "regle_id": regle["id"],
                "agent_id": e["agent_id"],
                "cle": f"{regle['code']}:{ident}",
                "gravite": regle["gravite"],
                "parametres": {
                    "machine": champs.get("machine") or e["agent_id"],
                    "compte": compte,
                    "acteur": acteur,
                    "dossier": dossier,
                    "dernier_evenement": e["horodatage"].isoformat(),
                },
                "evenements_lies": [e["id_evenement"]],
            }
        )
    return detections


def detecter_succes_apres_echecs(evenements, regle):
    fenetre = timedelta(seconds=regle["fenetre_secondes"])
    echecs = [e for e in evenements if str(e["code"]) == "4625"]
    succes = [e for e in evenements if str(e["code"]) == "4624"]
    detections = []
    for s in sorted(succes, key=lambda x: x["horodatage"]):
        cs = s.get("champs") or {}
        ip_s = cs.get("ip_source")
        compte_s = cs.get("compte")
        correspondants = []
        for e in echecs:
            if e["agent_id"] != s["agent_id"]:
                continue
            delta = s["horodatage"] - e["horodatage"]
            if delta < timedelta(0) or delta > fenetre:
                continue
            ce = e.get("champs") or {}
            meme_ip = ip_s not in IP_ABSENTES and ce.get("ip_source") == ip_s
            meme_compte = compte_s and ce.get("compte") == compte_s
            if meme_ip or meme_compte:
                correspondants.append(e)
        if len(correspondants) < regle["seuil"]:
            continue
        cle = cle_regroupement(cs)
        detections.append(
            {
                "regle_id": regle["id"],
                "agent_id": s["agent_id"],
                "cle": f"compromis:{cle}",
                "gravite": regle["gravite"],
                "parametres": {
                    "machine": cs.get("machine") or s["agent_id"],
                    "compte": str(compte_s or "inconnu"),
                    "ip_source": "" if ip_s in IP_ABSENTES else str(ip_s),
                    "nombre": len(correspondants),
                    "dernier_evenement": s["horodatage"].isoformat(),
                },
                "evenements_lies": [e["id_evenement"] for e in correspondants] + [s["id_evenement"]],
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


def detecter_unitaire(evenements, regle):
    detections = []
    for e in evenements:
        if str(e["code"]) != str(regle["code"]):
            continue
        champs = e.get("champs") or {}
        compte = str(champs.get("compte") or "-")
        acteur = str(champs.get("acteur") or "inconnu")
        dossier = str(champs.get("dossier") or "-")
        ident = dossier if (compte == "-" and dossier != "-") else compte
        detections.append(
            {
                "regle_id": regle["id"],
                "agent_id": e["agent_id"],
                "cle": f"{regle['code']}:{ident}",
                "gravite": regle["gravite"],
                "parametres": {
                    "machine": champs.get("machine") or e["agent_id"],
                    "compte": compte,
                    "acteur": acteur,
                    "dossier": dossier,
                    "dernier_evenement": e["horodatage"].isoformat(),
                },
                "evenements_lies": [e["id_evenement"]],
            }
        )
    return detections


def detecter_succes_apres_echecs(evenements, regle):
    fenetre = timedelta(seconds=regle["fenetre_secondes"])
    echecs = [e for e in evenements if str(e["code"]) == "4625"]
    succes = [e for e in evenements if str(e["code"]) == "4624"]
    detections = []
    for s in sorted(succes, key=lambda x: x["horodatage"]):
        cs = s.get("champs") or {}
        ip_s = cs.get("ip_source")
        compte_s = cs.get("compte")
        correspondants = []
        for e in echecs:
            if e["agent_id"] != s["agent_id"]:
                continue
            delta = s["horodatage"] - e["horodatage"]
            if delta < timedelta(0) or delta > fenetre:
                continue
            ce = e.get("champs") or {}
            meme_ip = ip_s not in IP_ABSENTES and ce.get("ip_source") == ip_s
            meme_compte = compte_s and ce.get("compte") == compte_s
            if meme_ip or meme_compte:
                correspondants.append(e)
        if len(correspondants) < regle["seuil"]:
            continue
        cle = cle_regroupement(cs)
        detections.append(
            {
                "regle_id": regle["id"],
                "agent_id": s["agent_id"],
                "cle": f"compromis:{cle}",
                "gravite": regle["gravite"],
                "parametres": {
                    "machine": cs.get("machine") or s["agent_id"],
                    "compte": str(compte_s or "inconnu"),
                    "ip_source": "" if ip_s in IP_ABSENTES else str(ip_s),
                    "nombre": len(correspondants),
                    "dernier_evenement": s["horodatage"].isoformat(),
                },
                "evenements_lies": [e["id_evenement"] for e in correspondants] + [s["id_evenement"]],
            }
        )
    return detections