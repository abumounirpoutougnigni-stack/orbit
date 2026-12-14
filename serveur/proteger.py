import ipaddress
import sys

from sqlalchemy.exc import IntegrityError

from .app.audit import ajouter_audit
from .app.db import AdresseProtegee, Base, FabriqueSession, moteur_sql


def main():
    if len(sys.argv) < 2:
        sys.exit('Usage : python -m serveur.proteger ADRESSE_OU_RESEAU "note"')
    reseau = str(ipaddress.ip_network(sys.argv[1], strict=False))
    note = sys.argv[2][:120] if len(sys.argv) > 2 else ""
    Base.metadata.create_all(moteur_sql)
    try:
        with FabriqueSession() as session:
            session.add(AdresseProtegee(reseau=reseau, note=note, cree_par="console"))
            ajouter_audit(session, "console", "protegee_ajoutee", reseau, {"note": note})
            session.commit()
    except IntegrityError:
        sys.exit("Cette adresse est déjà protégée.")
    print("Adresse protégée :", reseau)


if __name__ == "__main__":
    main()
