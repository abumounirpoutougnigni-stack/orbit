from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .db import Alerte, Evenement
from .detection import detecter_force_brute


def cycle(session, regles, maintenant=None):
    maintenant = maintenant or datetime.now(timezone.utc)
    nouvelles = []
    for regle in regles.values():
        depuis = maintenant - timedelta(seconds=max(2 * regle["fenetre_secondes"], 120))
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
        for detection in detecter_force_brute(evenements, regle):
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