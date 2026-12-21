import os
import uuid
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    create_engine,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

load_dotenv()

RACINE = Path(__file__).resolve().parents[2]
ORGANISATION_DEFAUT = "org-defaut"

moteur_sql = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
FabriqueSession = sessionmaker(bind=moteur_sql)

TABLES_CLOISONNEES = (
    "evenements",
    "alertes",
    "agents",
    "jetons_enrolement",
    "jetons_enrolement_masse",
    "utilisateurs",
    "adresses_protegees",
    "ordres",
    "journal_audit",
    "commentaires_alertes",
    "parametres_regles",
    "dossiers_surveilles",
)


class Base(DeclarativeBase):
    pass


class Organisation(Base):
    __tablename__ = "organisations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    nom: Mapped[str] = mapped_column(String(120))
    plan: Mapped[str] = mapped_column(String(24), default="essentiel")
    quota_postes: Mapped[int] = mapped_column(default=3)
    date_fin_essai: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    telegram_chat_ids: Mapped[str] = mapped_column(String(500), default="")
    telegram_bot_token_chiffre: Mapped[str | None] = mapped_column(String(512), nullable=True)
    intervalle_secondes: Mapped[int] = mapped_column(default=5)
    actif: Mapped[bool] = mapped_column(default=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Evenement(Base):
    __tablename__ = "evenements"

    id_evenement: Mapped[str] = mapped_column(String(80), primary_key=True)
    organisation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organisations.id", ondelete="CASCADE"), default=ORGANISATION_DEFAUT, index=True
    )
    agent_id: Mapped[str] = mapped_column(String(64), index=True)
    horodatage: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    recu_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    source: Mapped[str] = mapped_column(String(32))
    code: Mapped[str] = mapped_column(String(32))
    champs: Mapped[dict] = mapped_column(JSON, default=dict)


class Alerte(Base):
    __tablename__ = "alertes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    organisation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organisations.id", ondelete="CASCADE"), default=ORGANISATION_DEFAUT, index=True
    )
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
    organisation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organisations.id", ondelete="CASCADE"), default=ORGANISATION_DEFAUT, index=True
    )
    nom: Mapped[str] = mapped_column(String(40))
    version_secret: Mapped[int] = mapped_column(default=1)
    actif: Mapped[bool] = mapped_column(default=True)
    en_quarantaine: Mapped[bool] = mapped_column(default=False)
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
    organisation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organisations.id", ondelete="CASCADE"), default=ORGANISATION_DEFAUT, index=True
    )
    cree_par: Mapped[str] = mapped_column(String(64))
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    utilise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class JetonEnrolementMasse(Base):
    __tablename__ = "jetons_enrolement_masse"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    organisation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organisations.id", ondelete="CASCADE"), default=ORGANISATION_DEFAUT, index=True
    )
    empreinte: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    cree_par: Mapped[str] = mapped_column(String(64))
    max_utilisations: Mapped[int] = mapped_column(default=5)
    utilisations_actuelles: Mapped[int] = mapped_column(default=0)
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actif: Mapped[bool] = mapped_column(default=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Utilisateur(Base):
    __tablename__ = "utilisateurs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    organisation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organisations.id", ondelete="CASCADE"), default=ORGANISATION_DEFAUT, index=True
    )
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


class AdresseProtegee(Base):
    __tablename__ = "adresses_protegees"
    __table_args__ = (UniqueConstraint("organisation_id", "reseau", name="uq_protegee_org_reseau"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    organisation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organisations.id", ondelete="CASCADE"), default=ORGANISATION_DEFAUT, index=True
    )
    reseau: Mapped[str] = mapped_column(String(64))
    note: Mapped[str] = mapped_column(String(120), default="")
    cree_par: Mapped[str] = mapped_column(String(64))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Ordre(Base):
    __tablename__ = "ordres"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    organisation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organisations.id", ondelete="CASCADE"), default=ORGANISATION_DEFAUT, index=True
    )
    agent_id: Mapped[str] = mapped_column(String(64), index=True)
    alerte_id: Mapped[int | None] = mapped_column(nullable=True)
    action: Mapped[str] = mapped_column(String(16))
    ip: Mapped[str] = mapped_column(String(64))
    duree_minutes: Mapped[int] = mapped_column(default=15)
    cible_ordre: Mapped[str | None] = mapped_column(String(36), nullable=True)
    demandeur: Mapped[str] = mapped_column(String(64))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    remis_avant: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    statut: Mapped[str] = mapped_column(String(16), default="en_attente", index=True)
    resultat: Mapped[str] = mapped_column(String(200), default="")
    execute_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    bloque_jusqua: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class JournalAudit(Base):
    __tablename__ = "journal_audit"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    organisation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organisations.id", ondelete="CASCADE"), default=ORGANISATION_DEFAUT, index=True
    )
    horodatage: Mapped[str] = mapped_column(String(40))
    acteur: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(48))
    cible: Mapped[str] = mapped_column(String(128), default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    precedente: Mapped[str] = mapped_column(String(64))
    empreinte: Mapped[str] = mapped_column(String(64))


class CommentaireAlerte(Base):
    __tablename__ = "commentaires_alertes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    organisation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organisations.id", ondelete="CASCADE"), default=ORGANISATION_DEFAUT, index=True
    )
    alerte_id: Mapped[int] = mapped_column(ForeignKey("alertes.id", ondelete="CASCADE"), index=True)
    auteur: Mapped[str] = mapped_column(String(64))
    texte: Mapped[str] = mapped_column(String(500))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ParametreRegle(Base):
    __tablename__ = "parametres_regles"

    organisation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organisations.id", ondelete="CASCADE"), primary_key=True, default=ORGANISATION_DEFAUT
    )
    regle_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    active: Mapped[bool] = mapped_column(default=True)
    seuil: Mapped[int] = mapped_column()
    fenetre_secondes: Mapped[int] = mapped_column()
    mode_observation: Mapped[bool] = mapped_column(default=False)
    modifie_par: Mapped[str] = mapped_column(String(64))
    modifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DossierSurveille(Base):
    __tablename__ = "dossiers_surveilles"
    __table_args__ = (
        UniqueConstraint("organisation_id", "chemin", "agent_id", name="uq_dossier_org_chemin_agent"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    organisation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organisations.id", ondelete="CASCADE"), default=ORGANISATION_DEFAUT, index=True
    )
    chemin: Mapped[str] = mapped_column(String(260))
    libelle: Mapped[str] = mapped_column(String(100), default="")
    agent_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    utilisateurs_autorises: Mapped[str] = mapped_column(String(300), default="")
    actif: Mapped[bool] = mapped_column(default=True)
    cree_par: Mapped[str] = mapped_column(String(64))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def assurer_organisation_defaut(session) -> Organisation:
    org = session.get(Organisation, ORGANISATION_DEFAUT)
    if org is None:
        org = Organisation(
            id=ORGANISATION_DEFAUT,
            nom="Organisation principale",
            plan="serenite",
            quota_postes=50,
            telegram_chat_ids=os.getenv("TELEGRAM_CHAT_IDS", ""),
            intervalle_secondes=int(os.getenv("INTERVALLE_SECONDES", "5")),
        )
        session.add(org)
        session.commit()
    return org


def initialiser_schema(moteur=moteur_sql) -> None:
    """Crée les tables, migre les bases existantes sans perte et active RLS sur PostgreSQL."""
    Base.metadata.create_all(moteur)
    if moteur.dialect.name != "postgresql":
        with Session(moteur) as s:
            assurer_organisation_defaut(s)
        return

    with moteur.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO organisations (id, nom, plan, quota_postes, telegram_chat_ids, intervalle_secondes, actif) "
                "VALUES (:id, :nom, 'serenite', 50, :chats, :intervalle, TRUE) "
                "ON CONFLICT (id) DO NOTHING"
            ),
            {
                "id": ORGANISATION_DEFAUT,
                "nom": "Organisation principale",
                "chats": os.getenv("TELEGRAM_CHAT_IDS", ""),
                "intervalle": int(os.getenv("INTERVALLE_SECONDES", "5")),
            },
        )
        for table in TABLES_CLOISONNEES:
            conn.execute(
                text(
                    f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS organisation_id VARCHAR(36) "
                    f"NOT NULL DEFAULT '{ORGANISATION_DEFAUT}'"
                )
            )
            conn.execute(
                text(f"CREATE INDEX IF NOT EXISTS ix_{table}_organisation_id ON {table} (organisation_id)")
            )
        conn.execute(
            text("ALTER TABLE agents ADD COLUMN IF NOT EXISTS en_quarantaine BOOLEAN NOT NULL DEFAULT FALSE")
        )
        # Migration contrainte adresses_protegees (globale -> par organisation)
        conn.execute(text("ALTER TABLE adresses_protegees DROP CONSTRAINT IF EXISTS adresses_protegees_reseau_key"))
        conn.execute(
            text(
                "DO $$ BEGIN "
                "IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_protegee_org_reseau') THEN "
                "ALTER TABLE adresses_protegees ADD CONSTRAINT uq_protegee_org_reseau UNIQUE (organisation_id, reseau); "
                "END IF; END $$;"
            )
        )
        # Migration clé primaire parametres_regles (regle_id -> organisation_id, regle_id)
        conn.execute(
            text(
                "DO $$ BEGIN "
                "IF EXISTS (SELECT 1 FROM information_schema.table_constraints "
                "WHERE table_name = 'parametres_regles' AND constraint_name = 'parametres_regles_pkey') THEN "
                "IF (SELECT COUNT(*) FROM information_schema.key_column_usage "
                "WHERE table_name = 'parametres_regles' AND constraint_name = 'parametres_regles_pkey') = 1 THEN "
                "ALTER TABLE parametres_regles DROP CONSTRAINT parametres_regles_pkey; "
                "ALTER TABLE parametres_regles ADD PRIMARY KEY (organisation_id, regle_id); "
                "END IF; END IF; END $$;"
            )
        )


def activer_rls(moteur=moteur_sql) -> None:
    """Active Row-Level Security (RLS) sur PostgreSQL pour toutes les tables cloisonnées."""
    if moteur.dialect.name != "postgresql":
        return
    with moteur.begin() as conn:
        for table in TABLES_CLOISONNEES:
            conn.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
            conn.execute(text(f"DROP POLICY IF EXISTS isolation_org ON {table}"))
            conn.execute(
                text(
                    f"CREATE POLICY isolation_org ON {table} "
                    "USING (current_setting('app.organisation_id', true) IS NULL "
                    "OR current_setting('app.organisation_id', true) = '' "
                    "OR organisation_id = current_setting('app.organisation_id', true)) "
                    "WITH CHECK (current_setting('app.organisation_id', true) IS NULL "
                    "OR current_setting('app.organisation_id', true) = '' "
                    "OR organisation_id = current_setting('app.organisation_id', true))"
                )
            )


def definir_contexte_organisation(session, organisation_id: str) -> None:
    """Fixe `app.organisation_id` sur la transaction PostgreSQL courante (RLS)."""
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        session.execute(
            text("SELECT set_config('app.organisation_id', :org_id, true)"),
            {"org_id": organisation_id},
        )
