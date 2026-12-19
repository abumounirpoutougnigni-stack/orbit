import getpass
import sys

import pyotp
from sqlalchemy import select

from serveur.app.acces import chiffrer_totp, hacher_mot_de_passe
from serveur.app.db import (
    ORGANISATION_DEFAUT,
    FabriqueSession,
    Utilisateur,
    assurer_organisation_defaut,
    initialiser_schema,
)


def main():
    if len(sys.argv) < 2:
        sys.exit("Usage : python -m serveur.promouvoir_superadmin <identifiant>")
    nom = sys.argv[1].strip()
    initialiser_schema()
    with FabriqueSession() as session:
        assurer_organisation_defaut(session)
        utilisateur = session.execute(select(Utilisateur).where(Utilisateur.nom == nom)).scalar_one_or_none()
        if utilisateur is not None:
            utilisateur.role = "superadmin"
            session.commit()
            print(f"Utilisateur '{nom}' promu au rôle superadmin.")
            return

        mdp = getpass.getpass(f"Création du superadmin '{nom}' — Mot de passe (10 car. min) : ")
        if len(mdp) < 10:
            sys.exit("Mot de passe trop court (10 caractères minimum).")
        secret_totp = pyotp.random_base32()
        session.add(
            Utilisateur(
                organisation_id=ORGANISATION_DEFAUT,
                nom=nom,
                mot_de_passe_hash=hacher_mot_de_passe(mdp),
                role="superadmin",
                totp_secret_chiffre=chiffrer_totp(secret_totp),
            )
        )
        session.commit()
        uri = pyotp.TOTP(secret_totp).provisioning_uri(name=nom, issuer_name="Orbit-Admin")
        print(f"Superadmin '{nom}' créé.")
        print(f"Clé TOTP (à ajouter dans Google Authenticator) : {secret_totp}")
        print(f"URI TOTP : {uri}")


if __name__ == "__main__":
    main()
