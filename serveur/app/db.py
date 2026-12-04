import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import JSON, DateTime, String, create_engine, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

load_dotenv()

RACINE = Path(__file__).resolve().parents[2]
moteur_sql = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
FabriqueSession = sessionmaker(bind=moteur_sql)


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


class Alerte(Base):
    __tablename__ = "alertes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    regle_id: Mapped[str] = mapped_column(String(64), index=True)
    agent_id: Mapped[str] = mapped_column(String(64), index=True)
    cle: Mapped[str] = mapped_column(String(160), index=True)
    gravite: Mapped[str] = mapped_column(String(16))
    parametres: Mapped[dict] = mapped_column(JSON, default=dict)
    evenements_lies: Mapped[list] = mapped_column(JSON, default=list)
    statut: Mapped[str] = mapped_column(String(16), default="nouvelle")
    creee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    notifiee: Mapped[bool] = mapped_column(default=False)