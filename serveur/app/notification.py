import os
import time

import httpx
from dotenv import load_dotenv

load_dotenv()

JETON = os.getenv("TELEGRAM_BOT_TOKEN", "")
IDENTIFIANTS = [i.strip() for i in os.getenv("TELEGRAM_CHAT_IDS", "").split(",") if i.strip()]
DELAI_MINIMUM = 300
TEXTE = "Vous avez un message important. Ouvrez votre tableau de bord."

_derniere = 0.0


def notifier():
    global _derniere
    if not JETON or not IDENTIFIANTS:
        return False
    maintenant = time.monotonic()
    if _derniere and maintenant - _derniere < DELAI_MINIMUM:
        return False
    envoye = False
    for chat_id in IDENTIFIANTS:
        try:
            reponse = httpx.post(
                f"https://api.telegram.org/bot{JETON}/sendMessage",
                json={"chat_id": chat_id, "text": TEXTE},
                timeout=10,
            )
            envoye = envoye or reponse.status_code == 200
        except httpx.HTTPError as erreur:
            print("Notification impossible :", type(erreur).__name__)
    if envoye:
        _derniere = maintenant
    return envoye