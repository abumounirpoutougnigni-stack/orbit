# Sécurité — Jalon 3 (Orbit)

Ce document recense les mesures de sécurité en place à l’issue du Jalon 3 et la dette de sécurité assumée avant le Jalon 4.

## 1. Mesures appliquées au Jalon 3

- **Secrets hors dépôt** : `DATABASE_URL`, `TELEGRAM_BOT_TOKEN` et `TELEGRAM_CHAT_IDS` sont lus uniquement depuis `.env` (ignoré par Git).
- **Notification Telegram sans fuite** :
  - Le message envoyé est fixe (`"Vous avez un message important. Ouvrez votre tableau de bord."`) : aucune machine, IP, gravité ou compte ne transite par les serveurs Telegram.
  - Liste blanche stricte sur `TELEGRAM_CHAT_IDS`.
  - Anti-spam intégré (`DELAI_MINIMUM = 300` secondes).
  - En cas d’erreur HTTP, seul le type d’exception est affiché (jamais l’URL contenant le jeton).
- **Moteur et catalogue** :
  - Lecture des fichiers YAML via `yaml.safe_load` uniquement (pas d’exécution de code).
  - Seuils et fenêtres bornés dans `serveur/app/catalogue.py` (`seuil` 3–50, `fenetre_secondes` 10–3600, `anti_repetition_secondes` 60–86400).
  - Requêtes SQLAlchemy paramétrées (aucune concaténation SQL).
- **Dashboard (`dashboard/alertes.html` et `dashboard/index.html`)** :
  - Insertion DOM exclusivement via `textContent` et `createTextNode` (jamais `innerHTML`), ce qui bloque l’injection XSS depuis un nom de compte ou de machine.

## 2. Dette de sécurité assumée (à lever au Jalon 4)

- **Pas d’authentification sur le dashboard ni sur l’API** : tout accès local sur le port `8000` permet de lire `/evenements` et `/alertes`. Le serveur doit rester sur `127.0.0.1` (sauf test ponctuel sur Wi-Fi privé). L’authentification avec Argon2 + TOTP arrive au Jalon 4.
- **Pas de signature HMAC ni de HTTPS entre l’agent et l’API** : les envois de l’agent ne sont pas encore signés (prévu au Jalon 4).
