# Orbit

**Orbit** est une plateforme de supervision cybersécurité (mini-SIEM & EDR léger) conçue pour les PME ne disposant pas d’équipe informatique dédiée, avec un déploiement **budget 0 FCFA** (Python Embeddable signé PSF, Let’s Encrypt / Cloudflare Tunnel, Ed25519).

---

## 1. Fonctionnalités principales

1. **Multi-tenant SaaS & Landing Page (`serveur/`, `site/`, `dashboard/`)** :
   - **Landing Page** (`/site/`), **inscription PME** (`/site/inscription.html`) avec essai 14 jours, QR Code TOTP + 6 codes de secours, et **documentation intégrée** (`/site/docs.html`).
   - **Cloisonnement strict** par `organisation_id` + *Row-Level Security (RLS)* PostgreSQL, chaîne d’audit SHA-256 et notifications Telegram indépendantes par entreprise.
   - **Console Super-Admin** (`/admin.html`) : gestion des PME, quotas, suspension immédiate, prolongation d’essai, activation d’abonnement, détails utilisateurs/agents/dossiers.
2. **Collecte Windows, Dossiers sensibles & Bouclier Actif (`agent/`)** :
   - Événements Windows (`4625`, `4624`, `4720`, `4732`, `1102`) + surveillance dynamique de **dossiers et fichiers sensibles** (`/dossiers.html`, synchronisés sous 30 s).
   - **Bouclier Actif Anti-Rançongiciel (`agent/bouclier.py`)** :
     - **Appâts Canary** (`~00_orbit_confidentiel.tmp`) -> règle CRITIQUE `canary-appat-01`.
     - **Coffre-Fort local `SYSTEM`** (`C:\ProgramData\OrbitVault`) conservant des copies saines (refuse les fichiers à forte entropie >= 7.2) avec restauration en 1 clic.
     - **Quarantaine réseau autonome (< 1 s)** via `netsh` (isole le PC tout en gardant la liaison vers le serveur Orbit).
   - Tampon hors-ligne SQLite (`agent/tampon.db`) et auto-mise à jour signée en **Ed25519** (`agent/maj_client.py`).
3. **Catalogue de 8 règles & notifications (`catalogue/`, `notification.py`)** :
   - Force brute (`T1110`), connexion après échecs (`T1078`), création de compte (`T1136`), ajout groupe admin (`T1098`), journal effacé (`T1070`), chiffrement massif (`T1486`), appât Canary (`T1486`), machine silencieuse (`T1562`).
   - Cyber-Score sur 100, messages neutres Telegram avec niveau de gravité (`[CRITIQUE]`, `[HAUTE]`…).
4. **Sécurité de bout en bout & pare-feu (`commun/`, `serveur/`, `agent/parefeu.py`)** :
   - Zéro port entrant côté PME, requêtes agent signées HMAC-SHA256 + anti-rejeu.
   - Argon2 + TOTP neuf obligatoire pour les actions sensibles (blocage IP, quarantaine, restauration, réglages règles/Telegram), CSRF, CSP stricte.

---

## 2. Lancement rapide (Serveur local)

1. **Activer l’environnement et installer les dépendances** :
   ```powershell
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. **Configurer `.env`** (copier `.env.example` en `.env` et renseigner `DATABASE_URL`, `CLE_FERNET`, `CLE_AGENTS`, `TELEGRAM_BOT_TOKEN`).
3. **Créer un compte Super-Admin dédié** :
   ```powershell
   python -m serveur.promouvoir_superadmin admin
   ```
4. **Préparer l’archive autonome 0 FCFA (`Orbit-Agent-modele.zip`)** :
   ```powershell
   powershell -ExecutionPolicy Bypass -File infra\preparer-kit-agent.ps1 -AvecPythonEmbed -Zip
   ```
5. **Lancer le serveur HTTPS** :
   ```powershell
   uvicorn serveur.app.main:app --host 0.0.0.0 --port 8000 --ssl-keyfile serveur\certs\serveur-key.pem --ssl-certfile serveur\certs\serveur.pem
   ```
6. **Accès web** :
   - Landing Page : `https://localhost:8000/site/`
   - Documentation : `https://localhost:8000/site/docs.html`
   - Connexion : `https://localhost:8000/connexion.html`

---

## 3. Exposer Orbit sur Internet sans VPS (Cloudflare Tunnel)

Pour tester ou démontrer Orbit en HTTPS public (certificat reconnu nativement par Windows, sans ouvrir de port sur votre box ni acheter de VPS) :

1. **Installer `cloudflared`** (une seule fois) :
   ```powershell
   winget install --id Cloudflare.cloudflared -e
   ```
2. **Lancer le tunnel** (dans un terminal dédié qui reste ouvert) :
   ```powershell
   cloudflared tunnel --url https://127.0.0.1:8000 --no-tls-verify
   ```
3. **Mettre l’URL affichée dans `.env`** puis redémarrer `uvicorn` :
   ```ini
   URL_PUBLIQUE_API=https://xxxx-yyyy.trycloudflare.com
   ```
   Les `.zip` téléchargés depuis `/agents.html` pointeront automatiquement vers cette URL publique (sans nécessiter `agent/ca.pem`).

---

## 4. Mises à jour automatiques Ed25519 & Déploiement VPS

- **Signer une mise à jour agent** (clé privée gardée hors ligne dans `dist/maj_privee.pem`) :
  ```powershell
  python -m infra.signer_maj generer-cles
  python -m infra.signer_maj signer dist\Orbit-Agent-modele.zip 0.7.0
  ```
- **Guides détaillés** :
  - Déploiement VPS Ubuntu + Caddy (Let’s Encrypt) : [docs/deploiement-vps.md](docs/deploiement-vps.md)
  - Déploiement sur-site PME : [docs/deploiement-pme.md](docs/deploiement-pme.md)
  - Architecture SaaS 0 FCFA : [docs/plan-saas-0fcfa.md](docs/plan-saas-0fcfa.md)

---

## 5. Tests automatisés

```powershell
python -m pytest tests -q
```
