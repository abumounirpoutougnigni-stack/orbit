import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import JSON, DateTime, ForeignKey, String, create_engine, func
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


class Agent(Base):
    __tablename__ = "agents"

    agent_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    nom: Mapped[str] = mapped_column(String(40))
    version_secret: Mapped[int] = mapped_column(default=1)
    actif: Mapped[bool] = mapped_column(default=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    derniere_activite: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Nonce(Base):
    __tablename__ = "nonces"

    agent_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    nonce: Mapped[str] = mapped_column(String(64), primary_key=True)
    vu_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class JetonEnrolement(Base):
    __tablename__ = "jetons_enrolement"

    empreinte: Mapped[str] = mapped_column(String(64), primary_key=True)
    cree_par: Mapped[str] = mapped_column(String(64))
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    utilise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Utilisateur(Base):
    __tablename__ = "utilisateurs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    nom: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    mot_de_passe_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(24), default="gerant")
    totp_secret_chiffre: Mapped[str] = mapped_column(String(256))
    actif: Mapped[bool] = mapped_column(default=True)
    echecs_consecutifs: Mapped[int] = mapped_column(default=0)
    verrouille_jusquau: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CodeSecours(Base):
    __tablename__ = "codes_secours"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    empreinte: Mapped[str] = mapped_column(String(64), index=True)
    utilise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SessionWeb(Base):
    __tablename__ = "sessions_web"

    empreinte: Mapped[str] = mapped_column(String(64), primary_key=True)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())