import os
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import JSON, DateTime, String, create_engine, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

load_dotenv()

RACINE = Path(__file__).resolve().parents[2]
moteur = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
FabriqueSession = sessionmaker(bind=moteur)


class Base(DeclarativeBase):
    pass


class Evenement(Base):
    __tablename__ = "evenements"

    id_evenement: Mapped[str] = mapped_column(String(80), primary_key=True)
    agent_id: Mapped[str] = mapped_column(String(64), index=True)
    horodatage: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    recu_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    source: Mapped[str] = mapped_column(String(32))
    code: Mapped[str] = mapped_column(String(32))
    champs: Mapped[dict] = mapped_column(JSON, default=dict)


class EvenementEntree(BaseModel):
    id_evenement: str = Field(min_length=3, max_length=80)
    agent_id: str = Field(min_length=1, max_length=64)
    horodatage: datetime
    source: str = Field(max_length=32)
    code: str = Field(max_length=32)
    champs: dict[str, Any] = Field(default_factory=dict)


class Lot(BaseModel):
    evenements: list[EvenementEntree] = Field(max_length=500)


def obtenir_session():
    with FabriqueSession() as session:
        yield session


app = FastAPI(title="Orbit", version="0.2")
Base.metadata.create_all(moteur)


@app.post("/evenements")
def recevoir(lot: Lot, session: Session = Depends(obtenir_session)):
    lignes = [e.model_dump() for e in lot.evenements]
    nouveaux = 0
    if lignes:
        requete = (
            pg_insert(Evenement)
            .values(lignes)
            .on_conflict_do_nothing(index_elements=["id_evenement"])
            .returning(Evenement.id_evenement)
        )
        resultat = session.execute(requete)
        nouveaux = len(resultat.scalars().all())
        session.commit()
    return {"recus": len(lignes), "nouveaux": nouveaux}


@app.get("/evenements")
def lister(limite: int = 50, session: Session = Depends(obtenir_session)):
    limite = max(1, min(limite, 200))
    requete = select(Evenement).order_by(Evenement.horodatage.desc()).limit(limite)
    lignes = session.execute(requete).scalars().all()
    return [
        {
            "id_evenement": e.id_evenement,
            "agent_id": e.agent_id,
            "horodatage": e.horodatage.isoformat(),
            "recu_le": e.recu_le.isoformat() if e.recu_le else None,
            "source": e.source,
            "code": e.code,
            "champs": e.champs,
        }
        for e in lignes
    ]


@app.get("/sante")
def sante():
    return {"etat": "ok"}


app.mount("/", StaticFiles(directory=str(RACINE / "dashboard"), html=True), name="dashboard")