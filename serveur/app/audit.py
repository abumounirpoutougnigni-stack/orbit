from datetime import datetime, timezone

from sqlalchemy import select

from .chaine import GENESE, empreinte_entree
from .db import JournalAudit


def ajouter_audit(session, acteur, action, cible="", detail=None):
    """Ajoute une ligne chaînée. Ne valide pas : l'appelant fait le commit avec son action."""
    detail = detail or {}
    derniere = session.execute(
        select(JournalAudit).order_by(JournalAudit.id.desc()).limit(1).with_for_update()
    ).scalar_one_or_none()
    precedente = derniere.empreinte if derniere else GENESE
    horodatage = datetime.now(timezone.utc).isoformat()
    empreinte = empreinte_entree(precedente, horodatage, acteur, action, cible, detail)
    session.add(
        JournalAudit(
            horodatage=horodatage,
            acteur=acteur,
            action=action,
            cible=cible,
            detail=detail,
            precedente=precedente,
            empreinte=empreinte,
        )
    )


def lire_chaine(session):
    lignes = session.execute(select(JournalAudit).order_by(JournalAudit.id)).scalars().all()
    return [
        {
            "id": l.id,
            "horodatage": l.horodatage,
            "acteur": l.acteur,
            "action": l.action,
            "cible": l.cible,
            "detail": l.detail,
            "precedente": l.precedente,
            "empreinte": l.empreinte,
        }
        for l in lignes
    ]
