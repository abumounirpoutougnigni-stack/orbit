from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .db import ORGANISATION_DEFAUT, Agent, Alerte, Evenement, Organisation, ParametreRegle
from .detection import (
    detecter_agents_silencieux,
    detecter_chiffrement_fichiers,
    detecter_force_brute,
    detecter_succes_apres_echecs,
    detecter_unitaire,
)


def _utc(dt):
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _detections_regle(session, regle, maintenant, organisation_id=ORGANISATION_DEFAUT):
    type_regle = regle.get("type", "rafale")
    if type_regle == "silence":
        agents_sql = (
            session.execute(
                select(Agent).where(Agent.organisation_id == organisation_id, Agent.actif.is_(True))
            )
            .scalars()
            .all()
        )
        agents = [
            {
                "agent_id": a.agent_id,
                "nom": a.nom,
                "actif": a.actif,
                "derniere_activite": _utc(a.derniere_activite),
            }
            for a in agents_sql
        ]
        return detecter_agents_silencieux(agents, regle, maintenant)

    depuis = maintenant - timedelta(seconds=max(2 * regle["fenetre_secondes"], 120))
    filtres = [Evenement.organisation_id == organisation_id, Evenement.recu_le >= depuis]
    if type_regle == "fichiers":
        requete = select(Evenement).where(*filtres, Evenement.source == "fichiers")
    elif type_regle == "succes_apres_echecs":
        requete = select(Evenement).where(*filtres, Evenement.code.in_(["4624", "4625"]))
    else:
        requete = select(Evenement).where(*filtres, Evenement.code == str(regle["code"]))
    lignes = session.execute(requete).scalars().all()
    evenements = [
        {
            "id_evenement": e.id_evenement,
            "agent_id": e.agent_id,
            "horodatage": _utc(e.horodatage),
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


def _regles_effectives(session, regles, organisation_id=ORGANISATION_DEFAUT):
    overrides = {
        p.regle_id: p
        for p in session.execute(
            select(ParametreRegle).where(ParametreRegle.organisation_id == organisation_id)
        )
        .scalars()
        .all()
    }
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


def _cycle_organisation(session, regles, organisation_id, maintenant):
    nouvelles = []
    for regle in _regles_effectives(session, regles, organisation_id):
        for detection in _detections_regle(session, regle, maintenant, organisation_id):
            limite = maintenant - timedelta(seconds=regle["anti_repetition_secondes"])
            deja = session.execute(
                select(Alerte.id).where(
                    Alerte.organisation_id == organisation_id,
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
            alerte = Alerte(organisation_id=organisation_id, **detection)
            session.add(alerte)
            if not regle.get("_observation"):
                nouvelles.append(alerte)
    return nouvelles


def cycle(session, regles, maintenant=None, organisation_id=None):
    maintenant = maintenant or datetime.now(timezone.utc)
    if organisation_id is not None:
        nouvelles = _cycle_organisation(session, regles, organisation_id, maintenant)
        session.commit()
        return nouvelles

    orgs = session.execute(select(Organisation).where(Organisation.actif.is_(True))).scalars().all()
    org_ids = [
        o.id
        for o in orgs
        if o.date_fin_essai is None or _utc(o.date_fin_essai) >= maintenant
    ]
    if not org_ids and not orgs:
        org_ids = [ORGANISATION_DEFAUT]
    nouvelles = []
    for oid in org_ids:
        nouvelles.extend(_cycle_organisation(session, regles, oid, maintenant))
    session.commit()
    return nouvelles