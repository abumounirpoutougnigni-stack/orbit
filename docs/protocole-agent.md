# Orbit — Protocole agent-serveur (Jalon 4)

Ce document décrit les mécanismes cryptographiques et réseau qui protègent les échanges entre l’agent Windows et le serveur Orbit.

## 1. Chiffrement de transport (HTTPS)

- Le serveur écoute exclusivement en **HTTPS** (TLS) à l’aide d’un certificat signé par l’autorité locale du projet (`mkcert` en laboratoire, autorité interne en PME).
- L’agent vérifie systématiquement le certificat du serveur via `verify="agent/ca.pem"` (`httpx`). Tout certificat inconnu ou auto-signé non approuvé provoque le refus de la connexion.

## 2. Enrôlement par jeton à usage unique

1. Un utilisateur authentifié avec le rôle `technicien` (ou l’administrateur via `python -m serveur.creer_utilisateur` / `python -m serveur.creer_jeton`) génère un jeton aléatoire (`secrets.token_urlsafe(24)`), valable **15 minutes**.
2. Seule l’empreinte **SHA-256** du jeton est enregistrée dans la table `jetons_enrolement`.
3. L’agent appelle `POST /enrolement` avec le jeton et son nom.
4. Le serveur consomme le jeton de manière atomique (`UPDATE ... WHERE utilise_le IS NULL AND expire_le > maintenant RETURNING ...`), crée l’agent (`agents`) et calcule son secret.
5. L’agent enregistre `agent_id` et `secret` dans `agent/secret.json`, puis restreint ses droits NTFS via `icacls` aux seuls comptes **Administrateurs** (`*S-1-5-32-544`) et **Système** (`*S-1-5-18`).

## 3. Dérivation du secret de l’agent

Le secret de l’agent n’est **jamais** stocké en base de données côté serveur :

```text
secret = HMAC-SHA256(CLE_AGENTS, f"{agent_id}:{version_secret}")
```

- Révoquer un agent (`actif = False`) bloque immédiatement tous ses envois.
- Renouveler son secret revient à incrémenter `version_secret`.

## 4. Signature, intégrité et anti-rejeu

Le calcul est partagé dans un module unique (`commun/signature.py`) pour garantir l’identité stricte entre l’agent et le serveur :

```text
chaine = METHODE + "\n" + CHEMIN + "\n" + AGENT_ID + "\n" + HORODATAGE + "\n" + NONCE + "\n" + SHA256(corps)
X-Signature = HMAC-SHA256(secret, chaine)
```

À réception sur `POST /evenements`, `serveur/app/protocole.py` vérifie dans l’ordre :
1. Présence et longueur des en-têtes `X-Agent-Id`, `X-Horodatage`, `X-Nonce`, `X-Signature`.
2. Fenêtre temporelle : `abs(maintenant - horodatage) <= 300` secondes (5 minutes).
3. Existence de l’agent et `agent.actif == True`.
4. Taille du corps <= 1 Mo (`413` sinon).
5. Vérification de `X-Signature` en temps constant (`hmac.compare_digest`).
6. Unicité du couple `(agent_id, nonce)` dans la table `nonces` (`ON CONFLICT DO NOTHING RETURNING`) ; les nonces de plus de 15 minutes sont purgés périodiquement.
7. Cohérence entre `X-Agent-Id` et `evenement.agent_id` dans le JSON (`403` sinon).

En cas d’échec d’authentification, l’API renvoie systématiquement `401 Authentification refusée` afin de ne pas guider un attaquant (la cause précise est uniquement journalisée côté serveur).
