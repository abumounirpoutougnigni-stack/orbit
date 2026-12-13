import argparse
import getpass
import secrets

import pyotp
import qrcode

from .app.acces import chiffrer_totp, empreinte, hacher_mot_de_passe
from .app.db import Base, CodeSecours, FabriqueSession, Utilisateur, moteur_sql

ROLES_VALIDES = ("gerant", "technicien", "lecture")


def generer_code_secours() -> str:
    brut = secrets.token_hex(4).upper()
    return f"{brut[:4]}-{brut[4:]}"


def main():
    analyseur = argparse.ArgumentParser(description="Créer un utilisateur Orbit avec MFA TOTP")
    analyseur.add_argument("--nom", required=True, help="Nom de connexion")
    analyseur.add_argument("--role", default="technicien", choices=ROLES_VALIDES, help="Rôle de l'utilisateur")
    args = analyseur.parse_args()

    mot_de_passe = getpass.getpass(f"Mot de passe pour {args.nom} : ")
    if len(mot_de_passe) < 8:
        raise SystemExit("Le mot de passe doit contenir au moins 8 caractères.")
    confirmation = getpass.getpass("Confirmer le mot de passe : ")
    if mot_de_passe != confirmation:
        raise SystemExit("Les mots de passe ne correspondent pas.")

    Base.metadata.create_all(moteur_sql)
    secret_totp = pyotp.random_base32()
    codes = [generer_code_secours() for _ in range(6)]

    with FabriqueSession() as session:
        utilisateur = Utilisateur(
            nom=args.nom,
            mot_de_passe_hash=hacher_mot_de_passe(mot_de_passe),
            role=args.role,
            totp_secret_chiffre=chiffrer_totp(secret_totp),
        )
        session.add(utilisateur)
        session.flush()
        for code in codes:
            session.add(CodeSecours(utilisateur_id=utilisateur.id, empreinte=empreinte(code)))
        session.commit()

    uri = pyotp.TOTP(secret_totp).provisioning_uri(name=args.nom, issuer_name="Orbit")
    print("\nUtilisateur créé :", args.nom, f"(rôle : {args.role})")
    print("Scanne ce QR code dans ton application d'authentification (Google Authenticator, Aegis...) :")
    qr = qrcode.QRCode(border=2)
    qr.add_data(uri)
    qr.make(fit=True)
    qr.print_ascii(invert=True)
    print("Secret TOTP (secours si scan impossible) :", secret_totp)
    print("Codes de secours à usage unique (à conserver en lieu sûr, affichés une seule fois) :")
    for c in codes:
        print(" -", c)


if __name__ == "__main__":
    main()
