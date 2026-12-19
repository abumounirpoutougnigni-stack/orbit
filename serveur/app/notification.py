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

_dernieres_par_org: dict[str, float] = {}


def formater_message(gravite: str | None = None) -> str:
    if gravite and gravite.lower() in ORDRE_GRAVITES:
        return f"[{gravite.upper()}] {TEXTE}"
    return TEXTE


def gravite_maximale(alertes) -> str | None:
    if not alertes:
        return None
    meilleure = max(alertes, key=lambda a: ORDRE_GRAVITES.get(getattr(a, "gravite", "basse"), 0))
    return getattr(meilleure, "gravite", None)


def _decouper_chat_ids(valeur: str | None) -> list[str]:
    if not valeur:
        return []
    return [i.strip() for i in valeur.split(",") if i.strip()]


def notifier_organisation(
    organisation_id: str,
    gravite: str | None = None,
    jeton_perso: str | None = None,
    chat_ids_perso: str | None = None,
) -> bool:
    jeton = (jeton_perso or JETON).strip()
    cibles = _decouper_chat_ids(chat_ids_perso)
    if not cibles and organisation_id == "org-defaut":
        cibles = IDENTIFIANTS
    if not jeton or not cibles:
        return False

    maintenant = time.monotonic()
    derniere = _dernieres_par_org.get(organisation_id, 0.0)
    if derniere and maintenant - derniere < DELAI_MINIMUM:
        return False

    message = formater_message(gravite)
    envoye = False
    for chat_id in cibles:
        try:
            reponse = httpx.post(
                f"https://api.telegram.org/bot{jeton}/sendMessage",
                json={"chat_id": chat_id, "text": message},
                timeout=10,
            )
            envoye = envoye or reponse.status_code == 200
        except httpx.HTTPError as erreur:
            print("Notification impossible :", type(erreur).__name__)
    if envoye:
        _dernieres_par_org[organisation_id] = maintenant
    return envoye


def notifier(gravite: str | None = None) -> bool:
    return notifier_organisation("org-defaut", gravite=gravite)