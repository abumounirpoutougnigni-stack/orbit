# Orbit — Sécurité du Jalon 4

Ce document résume les protections mises en place au Jalon 4 pour lever la dette de sécurité du Jalon 3, ainsi que les limites assumées jusqu’au Jalon 5.

## 1. Les six protections implémentées

| Menace | Protection mise en place | Fichiers concernés |
| --- | --- | --- |
| Écoute sur le réseau | HTTPS obligatoire avec certificat local `mkcert` vérifié par l’agent (`agent/ca.pem`) | `serveur/certs/`, `agent/agent.py` |
| Faux agent / falsification | Signature HMAC-SHA256 sur méthode, chemin, en-têtes et empreinte SHA-256 du corps | `commun/signature.py`, `serveur/app/protocole.py` |
| Rejeu d’un envoi | Fenêtre `X-Horodatage` ±5 min + table `nonces` avec clé primaire `(agent_id, nonce)` | `serveur/app/protocole.py`, `serveur/app/db.py` |
| Enrôlement non autorisé | Jeton à usage unique (15 min), stocké en SHA-256, consommé atomiquement + `icacls` sur `secret.json` | `serveur/app/enrolement.py`, `agent/agent.py` |
| Accès non autorisé au dashboard | Mot de passe Argon2 + TOTP (`pyotp`, secret chiffré par Fernet, QR code local) + codes de secours + verrouillage 15 min après 5 échecs | `serveur/app/acces.py`, `serveur/creer_utilisateur.py` |
| Vol de session / XSS / CSRF | Cookie `HttpOnly`, `Secure`, `SameSite=Lax` (1 h), `X-CSRF-Token`, CSP stricte sans script ni style intégré, `textContent` uniquement | `serveur/app/main.py`, `dashboard/*` |

## 2. Durcissement complémentaire

- Documentation publique FastAPI désactivée (`docs_url=None`, `redoc_url=None`, `openapi_url=None`).
- En-têtes `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` et `Cache-Control: no-store` sur les routes API.
- Limitation du débit sur `/api/connexion` (15 essais / 10 min / IP) et `/enrolement` (10 essais / 10 min / IP).

## 3. Limites assumées (reportées au Jalon 5)

- **Pas encore de blocage IP actif** depuis le dashboard ni d’exécution sur le pare-feu Windows.
- **Pas de re-authentification TOTP** dédiée avant une action sensible (ajoutée au Jalon 5 avec le blocage).
- **Pas de tampon SQLite hors-ligne** en cas de coupure longue (l’agent conserve uniquement `dernier_record_id` dans `etat.json`).
- **Utilisation de `mkcert`** en laboratoire (une PME réelle utilisera une autorité interne ou un certificat dédié).
