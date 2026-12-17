from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .db import Agent, Alerte, Evenement, ParametreRegle
from .detection import (
    detecter_agents_silencieux,
    detecter_chiffrement_fichiers,
    detecter_force_brute,
    detecter_succes_apres_echecs,
    detecter_unitaire,
)


def _detections_regle(session, regle, maintenant):
    type_regle = regle.get("type", "rafale")
    if type_regle == "silence":
        agents_sql = session.execute(select(Agent).where(Agent.actif.is_(True))).scalars().all()
        agents = [
            {"agent_id": a.agent_id, "nom": a.nom, "actif": a.actif, "derniere_activite": a.derniere_activite}
            for a in agents_sql
        ]
        return detecter_agents_silencieux(agents, regle, maintenant)

    depuis = maintenant - timedelta(seconds=max(2 * regle["fenetre_secondes"], 120))
    if type_regle == "fichiers":
        requete = select(Evenement).where(Evenement.source == "fichiers", Evenement.recu_le >= depuis)
    elif type_regle == "succes_apres_echecs":
        requete = select(Evenement).where(Evenement.code.in_(["4624", "4625"]), Evenement.recu_le >= depuis)
    else:
        requete = select(Evenement).where(
            Evenement.code == str(regle["code"]), Evenement.recu_le >= depuis
        )
    lignes = session.execute(requete).scalars().all()
    evenements = [
        {
            "id_evenement": e.id_evenement,
            "agent_id": e.agent_id,
            "horodatage": e.horodatage,
            "code": e.code,
            "champs": e.champs,
        }
        for e in lignes
    ]
    if type_regle == "fichiers":
        return detecter_chiffrement_fichiers(evenements, regle)
    if type_regle == "unitaire":
        return detecter_unitaire(evenements, regle)
    if type_regle == "succes_apres_echecs":
        return detecter_succes_apres_echecs(evenements, regle)
    return detecter_force_brute(evenements, regle)


def _regles_effectives(session, regles):
    overrides = {p.regle_id: p for p in session.execute(select(ParametreRegle)).scalars().all()}
    effectives = []
    for regle in regles.values():
        ov = overrides.get(regle["id"])
        if ov is not None:
            if not ov.active:
                continue
            r = dict(regle)
            r["seuil"] = ov.seuil
            r["fenetre_secondes"] = ov.fenetre_secondes
            r["_observation"] = ov.mode_observation
            effectives.append(r)
        else:
            effectives.append(regle)
    return effectives


def cycle(session, regles, maintenant=None):
    maintenant = maintenant or datetime.now(timezone.utc)
    nouvelles = []
    for regle in _regles_effectives(session, regles):
        for detection in _detections_regle(session, regle, maintenant):
            limite = maintenant - timedelta(seconds=regle["anti_repetition_secondes"])
            deja = session.execute(
                select(Alerte.id).where(
                    Alerte.regle_id == detection["regle_id"],
                    Alerte.agent_id == detection["agent_id"],
                    Alerte.cle == detection["cle"],
                    Alerte.creee_le >= limite,
                )
            ).first()
            if deja:
                continue
            if regle.get("_observation"):
                detection["statut"] = "observation"
            alerte = Alerte(**detection)
            session.add(alerte)
            if not regle.get("_observation"):
                nouvelles.append(alerte)
    session.commit()
    return nouvelles
