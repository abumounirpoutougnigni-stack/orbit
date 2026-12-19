from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .acces import exiger_role, utilisateur_courant, verifier_action_sensible, verifier_csrf
from .audit import ajouter_audit
from .catalogue import BORNES, charger_regles
from .db import Alerte, CommentaireAlerte, Ordre, ParametreRegle
from .protocole import obtenir_session

routeur = APIRouter()
PENALITES = {"critique": 15, "haute": 8, "moyenne": 4, "basse": 1}


class NouveauCommentaire(BaseModel):
    texte: str = Field(min_length=1, max_length=500)


class ReglageRegle(BaseModel):
    active: bool
    seuil: int = Field(ge=BORNES["seuil"][0], le=BORNES["seuil"][1])
    fenetre_secondes: int = Field(ge=BORNES["fenetre_secondes"][0], le=BORNES["fenetre_secondes"][1])
    mode_observation: bool = False
    code: str = Field(min_length=6, max_length=6)


def calculer_cyber_score(alertes: list[dict]) -> dict:
    score = 100
    details = []
    for a in alertes:
        if a.get("statut") not in ("nouvelle", "en_cours", "vue"):
            continue
        grav = a.get("gravite", "basse")
        malus = PENALITES.get(grav, 1)
        score = max(0, score - malus)
        details.append({"alerte_id": a.get("id"), "regle_id": a.get("regle_id"), "gravite": grav, "malus": malus})
    return {"score": score, "penalites": details}


@routeur.get("/api/alertes/{alerte_id}/commentaires")
def lister_commentaires(
    alerte_id: int,
    utilisateur=Depends(utilisateur_courant),
    session: Session = Depends(obtenir_session),
):
    lignes = (
        session.execute(
            select(CommentaireAlerte)
            .where(
                CommentaireAlerte.alerte_id == alerte_id,
                CommentaireAlerte.organisation_id == utilisateur.organisation_id,
            )
            .order_by(CommentaireAlerte.cree_le.asc())
        )
        .scalars()
        .all()
    )
    return [
        {"id": c.id, "auteur": c.auteur, "texte": c.texte, "cree_le": c.cree_le.isoformat()}
        for c in lignes
    ]


@routeur.post("/api/alertes/{alerte_id}/commentaires")
def ajouter_commentaire(
    alerte_id: int,
    donnees: NouveauCommentaire,
    utilisateur=Depends(exiger_role("gerant", "technicien")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    alerte = session.execute(
        select(Alerte).where(Alerte.id == alerte_id, Alerte.organisation_id == utilisateur.organisation_id)
    ).scalar_one_or_none()
    if alerte is None:
        raise HTTPException(status_code=404, detail="Alerte introuvable")
    c = CommentaireAlerte(
        organisation_id=utilisateur.organisation_id,
        alerte_id=alerte_id,
        auteur=utilisateur.nom,
        texte=donnees.texte.strip(),
    )
    session.add(c)
    ajouter_audit(
        session,
        utilisateur.nom,
        "alerte_commentee",
        f"alerte:{alerte_id}",
        {},
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {"id": c.id, "auteur": c.auteur, "texte": c.texte, "cree_le": c.cree_le.isoformat()}


@routeur.get("/api/regles")
def lister_regles(
    utilisateur=Depends(utilisateur_courant),
    session: Session = Depends(obtenir_session),
):
    base = charger_regles()
    overrides = {
        p.regle_id: p
        for p in session.execute(
            select(ParametreRegle).where(ParametreRegle.organisation_id == utilisateur.organisation_id)
        )
        .scalars()
        .all()
    }
    resultat = []
    for rid, r in base.items():
        ov = overrides.get(rid)
        resultat.append(
            {
                "id": rid,
                "titre": r["titre"],
                "type": r.get("type", "rafale"),
                "gravite": r["gravite"],
                "mitre": r.get("mitre", "-"),
                "active": ov.active if ov else True,
                "seuil": ov.seuil if ov else r["seuil"],
                "fenetre_secondes": ov.fenetre_secondes if ov else r["fenetre_secondes"],
                "mode_observation": ov.mode_observation if ov else False,
            }
        )
    return resultat


@routeur.post("/api/regles/{regle_id}")
def modifier_regle(
    regle_id: str,
    donnees: ReglageRegle,
    utilisateur=Depends(exiger_role("technicien")),
    _csrf=Depends(verifier_csrf),
    session: Session = Depends(obtenir_session),
):
    base = charger_regles()
    if regle_id not in base:
        raise HTTPException(status_code=404, detail="Règle introuvable")
    if not verifier_action_sensible(session, utilisateur, donnees.code):
        raise HTTPException(status_code=403, detail="Code incorrect")

    maintenant = datetime.now(timezone.utc)
    ov = session.execute(
        select(ParametreRegle).where(
            ParametreRegle.organisation_id == utilisateur.organisation_id,
            ParametreRegle.regle_id == regle_id,
        )
    ).scalar_one_or_none()
    if ov is None:
        ov = ParametreRegle(
            organisation_id=utilisateur.organisation_id,
            regle_id=regle_id,
            active=donnees.active,
            seuil=donnees.seuil,
            fenetre_secondes=donnees.fenetre_secondes,
            mode_observation=donnees.mode_observation,
            modifie_par=utilisateur.nom,
            modifie_le=maintenant,
        )
        session.add(ov)
    else:
        ov.active = donnees.active
        ov.seuil = donnees.seuil
        ov.fenetre_secondes = donnees.fenetre_secondes
        ov.mode_observation = donnees.mode_observation
        ov.modifie_par = utilisateur.nom
        ov.modifie_le = maintenant

    ajouter_audit(
        session,
        utilisateur.nom,
        "regle_modifiee",
        regle_id,
        {
            "active": donnees.active,
            "seuil": donnees.seuil,
            "fenetre_secondes": donnees.fenetre_secondes,
            "mode_observation": donnees.mode_observation,
        },
        organisation_id=utilisateur.organisation_id,
    )
    session.commit()
    return {"id": regle_id, "active": ov.active, "seuil": ov.seuil, "fenetre_secondes": ov.fenetre_secondes}


@routeur.get("/api/bilan")
def bilan_hebdomadaire(
    utilisateur=Depends(utilisateur_courant),
    session: Session = Depends(obtenir_session),
):
    depuis = datetime.now(timezone.utc) - timedelta(days=7)
    alertes_sql = (
        session.execute(
            select(Alerte).where(
                Alerte.organisation_id == utilisateur.organisation_id,
                Alerte.creee_le >= depuis,
            )
        )
        .scalars()
        .all()
    )
    toutes_ouvertes = (
        session.execute(
            select(Alerte).where(
                Alerte.organisation_id == utilisateur.organisation_id,
                Alerte.statut.in_(("nouvelle", "en_cours", "vue")),
            )
        )
        .scalars()
        .all()
    )
    ordres_7j = (
        session.execute(
            select(Ordre).where(
                Ordre.organisation_id == utilisateur.organisation_id,
                Ordre.cree_le >= depuis,
            )
        )
        .scalars()
        .all()
    )

    cyber = calculer_cyber_score(
        [{"id": a.id, "regle_id": a.regle_id, "gravite": a.gravite, "statut": a.statut} for a in toutes_ouvertes]
    )
    return {
        "score": cyber["score"],
        "penalites": cyber["penalites"],
        "alertes_7j": len(alertes_sql),
        "resolues_7j": sum(1 for a in alertes_sql if a.statut == "resolue"),
        "faux_positifs_7j": sum(1 for a in alertes_sql if a.statut == "faux_positif"),
        "blocages_7j": sum(1 for o in ordres_7j if o.action == "bloquer_ip"),
    }
