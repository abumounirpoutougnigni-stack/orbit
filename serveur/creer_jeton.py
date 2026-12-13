import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from .app.db import FabriqueSession, JetonEnrolement


def main():
    jeton = secrets.token_urlsafe(24)
    with FabriqueSession() as session:
        session.add(
            JetonEnrolement(
                empreinte=hashlib.sha256(jeton.encode("utf-8")).hexdigest(),
                cree_par="console",
                expire_le=datetime.now(timezone.utc) + timedelta(minutes=15),
            )
        )
        session.commit()
    print("Jeton à usage unique, valable 15 minutes :", jeton)


if __name__ == "__main__":
    main()
