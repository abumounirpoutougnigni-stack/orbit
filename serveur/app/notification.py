import os
import time

import httpx
from dotenv import load_dotenv

load_dotenv()

JETON = os.getenv("TELEGRAM_BOT_TOKEN", "")
IDENTIFIANTS = [i.strip() for i in os.getenv("TELEGRAM_CHAT_IDS", "").split(",") if i.strip()]
DELAI_MINIMUM = 300
TEXTE = "Vous avez un message important. Ouvrez votre tableau de bord."
ORDRE_GRAVITES = {"basse": 1, "moyenne": 2, "haute": 3, "critique": 4}

_derniere = 0.0


def formater_message(gravite: str | None = None) -> str:
    if gravite and gravite.lower() in ORDRE_GRAVITES:
        return f"[{gravite.upper()}] {TEXTE}"
    return TEXTE


def gravite_maximale(alertes) -> str | None:
    if not alertes:
        return None
    meilleure = max(alertes, key=lambda a: ORDRE_GRAVITES.get(getattr(a, "gravite", "basse"), 0))
    return getattr(meilleure, "gravite", None)


def notifier(gravite: str | None = None) -> bool:
    global _derniere
    if not JETON or not IDENTIFIANTS:
        return False
    maintenant = time.monotonic()
    if _derniere and maintenant - _derniere < DELAI_MINIMUM:
        return False
    message = formater_message(gravite)
    envoye = False
    for chat_id in IDENTIFIANTS:
        try:
            reponse = httpx.post(
                f"https://api.telegram.org/bot{JETON}/sendMessage",
                json={"chat_id": chat_id, "text": message},
                timeout=10,
            )
            envoye = envoye or reponse.status_code == 200
        except httpx.HTTPError as erreur:
            print("Notification impossible :", type(erreur).__name__)
    if envoye:
        _derniere = maintenant
    return envoye
