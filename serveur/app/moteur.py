from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .db import Agent, Alerte, Evenement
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


def cycle(session, regles, maintenant=None):
    maintenant = maintenant or datetime.now(timezone.utc)
    nouvelles = []
    for regle in regles.values():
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
            alerte = Alerte(**detection)
            session.add(alerte)
            nouvelles.append(alerte)
    session.commit()
    return nouvelles
