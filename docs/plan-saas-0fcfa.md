# Orbit — Plan d’implémentation SaaS « 0 FCFA en signature de code »

Ce plan adapte l’architecture **Orbit** actuelle (Jalons 1–6 + Vague 2 + scripts `infra/`) vers une offre **SaaS multi-tenant** distribuable à des PME pilotes sans certificat *Code Signing* payant.

---

## 0. État actuel du dépôt `orbit` (point de départ)

Orbit dispose déjà des briques suivantes :
- **Base & Modèles (`serveur/app/db.py`)** : `Evenement`, `Alerte`, `Agent`, `Nonce`, `JetonEnrolement`, `Utilisateur`, `CodeSecours`, `SessionWeb`, `AdresseProtegee`, `Ordre`, `JournalAudit`, `CommentaireAlerte`, `ParametreRegle`.
- **Sécurité & Protocole** : `commun/signature.py` (HMAC-SHA256 + anti-rejeu), `commun/ordres.py` (validation IP + signature ordres), `serveur/app/acces.py` (Argon2 + TOTP Fernet + CSRF + verrouillage), `serveur/app/chaine.py` + `audit.py` (chaînage SHA-256), en-têtes CSP stricts dans `serveur/app/main.py` (0 script/style intégré).
- **Agent Windows (`agent/`)** : `agent.py`, `collecte.ps1` (`4625`, `4624`, `4720`, `4732`, `1102`), `fichiers.py` (`watchdog` + entropie), `tampon.py` (SQLite), `parefeu.py` (`netsh` + `blocages.json`).
- **Déploiement existant (`infra/`)** : `requirements-agent.txt`, `preparer-kit-agent.ps1`, `installer-agent.ps1`, `installer-serveur.ps1`, `desinstaller.ps1`.
- **Tests** : 65 tests `pytest` au vert.

---

## 1. Architecture cible (100 % Python · Budget 0 FCFA)

| Couche | Rôle | Choix technique |
| --- | --- | --- |
| **Landing Page** | Présentation, tarifs FCFA, inscription essai 14 jours | `site/` (HTML/CSS/JS pur, 0 script intégré) |
| **Backend SaaS** | Ingestion, moteur de règles, ordres, génération `.zip` | FastAPI + SQLAlchemy + PostgreSQL (**avec RLS**) |
| **Agent Windows** | Collecte, tampon SQLite, `netsh`, auto-enrôlement | **Python Embeddable officiel** (signé PSF) + `agent/*.py` |
| **HTTPS Public** | Chiffrement TLS public | **Caddy** (ou Nginx + Certbot) avec **Let’s Encrypt** |
| **Mises à jour agent** | Auto-update vérifié sans certificat payant | Signature **Ed25519** (`cryptography`) |
| **Notifications** | Alertes avec gravité uniquement | Bot Telegram (`serveur/app/notification.py`) |

---

## 2. Phase 1 — Package Agent « 0 FCFA » (Python Embeddable + installeur transparent)

**Principe clé** : ne jamais empaqueter `agent.py` avec PyInstaller/Nuitka. On embarque `python.exe` officiel (*Windows embeddable package 64-bit*), déjà signé par la Python Software Foundation.

### Fichiers à créer / adapter
1. **Script de build du modèle (`infra/preparer-kit-agent.ps1`)** :
   - Télécharger/extraire `python-3.12.x-embed-amd64.zip` dans `dist/orbit-agent-modele/python/`.
   - Décommenter `import site` dans `python312._pth` et ajouter `..\app` et `..\app\libs`.
   - Pré-installer les dépendances de `requirements-agent.txt` (`httpx`, `python-dotenv`, `watchdog`) dans `app/libs/` (`pip install --target ...`) : **la PME n’a besoin ni de Python installé, ni de `pip`**.
   - Copier `agent/*.py`, `agent/collecte.ps1`, `commun/*.py` dans `app/`.
2. **Adaptation de `agent/agent.py`** :
   - Lire `jeton_installation.txt` (si `agent/secret.json` est absent) au premier lancement, appeler `POST /enrolement`, écrire `secret.json` (protégé par `icacls`), puis **supprimer `jeton_installation.txt`**.
   - Surveiller `SERVEUR_URL` : si `agent/ca.pem` existe (mode sur site `mkcert`), utiliser `verify=str(FICHIER_CA)` ; sinon en mode SaaS public (Let’s Encrypt), utiliser le magasin TLS système (`verify=True`).
3. **Installeur client (`installer.bat` + `infra/installer-agent.ps1`)** :
   - `installer.bat` demande l’élévation administrateur et lance `powershell -ExecutionPolicy Bypass -File installer-agent.ps1`.
   - `installer-agent.ps1` :
     - Copie le kit dans `C:\Program Files\Orbit\`.
     - Ajoute l’exclusion Defender : `Add-MpPreference -ExclusionPath "C:\Program Files\Orbit"` (et ignore proprement si un antivirus tiers gère).
     - Active l’audit (`{0CCE9215-69AE-11D9-BED3-505054503030}`) et synchronise l’horloge (`w32tm /resync` pour éviter la dérive > 5 min sur `X-Horodatage`).
     - Enrôle la machine et crée la tâche planifiée **`Orbit-Agent`** sous `NT AUTHORITY\SYSTEM` (`pythonw.exe`).
4. **Gestion SmartScreen** :
   - Afficher dans le guide post-téléchargement sur `agents.html` les 2 captures : *Informations complémentaires → Exécuter quand même*.

---

## 3. Phase 2 — Migration Multi-Tenant (FastAPI + PostgreSQL RLS)

### 3.1 Nouvelles tables (`serveur/app/db.py`)
- **`Organisation`** (`organisations`) :
  - `id` (UUID `String(36)` PK), `nom`, `plan` (`essentiel`, `serenite`, `sur_site`), `quota_postes` (défaut `3`), `date_fin_essai`, `cree_le`.
- **`JetonEnrolementMasse`** (`jetons_enrolement_masse`) :
  - `id`, `organisation_id` (FK), `empreinte` (SHA-256), `max_utilisations`, `utilisations_actuelles`, `expire_le`, `actif`.

### 3.2 Cloisonnement par `organisation_id`
- Ajouter `organisation_id: Mapped[str]` (indexé, FK `organisations.id`) sur :
  - `Utilisateur`, `Agent`, `Evenement`, `Alerte`, `Ordre`, `AdresseProtegee`, `JournalAudit`, `JetonEnrolement`, `ParametreRegle`.
- **PostgreSQL Row-Level Security (RLS)** :
  - Activer `ENABLE ROW LEVEL SECURITY` sur ces tables et créer la politique `organisation_id = current_setting('app.organisation_id', true)`.
  - Dans `obtenir_session()` / `_session_courante()`, exécuter `SET LOCAL app.organisation_id = :org_id` dès qu’un utilisateur ou un agent est authentifié.
- **Adaptation des modules existants** :
  - `serveur/app/audit.py` : `ajouter_audit(session, organisation_id, acteur, ...)` et `lire_chaine(session, organisation_id)` filtrent par `organisation_id` (chaque PME a sa propre chaîne SHA-256 indépendante).
  - `serveur/app/moteur.py` : `cycle(session, regles)` itère **par organisation** (`SELECT id FROM organisations`) afin que les `ParametreRegle`, `Agent` et `Alerte` d’une PME ne se mélangent jamais avec ceux d’une autre.
  - `serveur/app/enrolement.py` : `/enrolement` accepte les jetons unitaires (`jetons_enrolement`) et les jetons de masse (`jetons_enrolement_masse`, en vérifiant `quota_postes` de l’organisation).
  - `serveur/app/acces.py` : vérifier que `utilisateur.nom` (ou email) est unique, et retourner `organisation_id` dans `/api/moi`.

### 3.3 Route de téléchargement dynamique du `.zip`
- `GET /api/agents/telecharger-installateur` (rôle `gerant` ou `technicien`) :
  - Crée un `JetonEnrolementMasse` (valable 24 h, `max_utilisations = quota_postes`).
  - Clone en mémoire (`io.BytesIO` + `zipfile`) le modèle `dist/orbit-agent-modele.zip`.
  - Y injecte `jeton_installation.txt` et `.env` pré-rempli (`SERVEUR_URL=...`).
  - Renvoie `Orbit-Agent-<slug-entreprise>.zip` en `StreamingResponse`.

---

## 4. Phase 3 — Landing Page & Parcours d’inscription (`site/`)

### 4.1 Structure & Routage (`serveur/app/main.py`)
- Séparer clairement :
  - `site/` monté sur `/` (`index.html`, `inscription.html`, `site.css`, `inscription.js`) — 0 script/style intégré pour garder la CSP stricte.
  - `dashboard/` monté sur `/app` (ou conserver les routes existantes `/alertes.html`, `/connexion.html`, etc., et monter `site/` sur `/accueil` ou inverser proprement).
- **Contenu de `site/index.html`** :
  - Héros orienté dirigeant PME + bouton *« Essai gratuit 14 jours »*.
  - Problèmes traités (force brute, rançongiciel, coupure réseau) et solution (alertes en français + blocage IP 1 clic).
  - 3 étapes simples (Compte → Téléchargement `.zip` + `installer.bat` → Alertes Telegram & TOTP).
  - Tarifs en FCFA (*Essentiel*, *Sérénité*, *Sur-Site Souverain*) avec mention Orange Money / MTN MoMo / virement.

### 4.2 Parcours d’inscription (`POST /api/saas/inscription`)
1. L’utilisateur saisit : nom d’entreprise, identifiant/email, mot de passe.
2. Le backend crée l’`Organisation` (essai 14 jours, `quota_postes = 3`), l’`Utilisateur` (`gerant`, Argon2), le secret TOTP chiffré par Fernet et 6 codes de secours.
3. La page affiche le **QR Code TOTP** (généré en local, SVG/canvas sans API externe) + les 6 codes de secours, puis redirige vers `/connexion.html`.
4. Une fois connecté sur `/agents.html` (ou carte d’accueil sur `/alertes.html`), un bloc **« Installer sur mon 1er PC »** propose le bouton de téléchargement du `.zip` et les captures SmartScreen.

---

## 5. Phase 4 — Cloud, Let’s Encrypt & Mises à jour signées Ed25519

1. **Reverse Proxy & HTTPS public** :
   - Déployer sur VPS Linux (ou Windows Server) derrière **Caddy** :
     ```caddyfile
     orbit-pme.cm {
         reverse_proxy 127.0.0.1:8000
     }
     ```
   - Caddy obtient et renouvelle automatiquement le certificat **Let’s Encrypt** (0 FCFA).
2. **Mises à jour automatiques signées (Ed25519)** :
   - Générer hors ligne une paire de clés Ed25519 (`cryptography.hazmat.primitives.asymmetric.ed25519`).
   - Embarquer uniquement la **clé publique** dans `agent/cle_maj.pub`.
   - Exposer `GET /api/agent/version` (manifeste JSON + signature Ed25519 du `.zip` de mise à jour).
   - L’agent vérifie la signature Ed25519 avant d’extraire les nouveaux `.py` et de redémarrer via la tâche planifiée.

---

## 6. Ordre d’exécution recommandé & Critères de validation

| Étape | Chantier | Critère de validation (`pytest` & terrain) |
| --- | --- | --- |
| **1** | Multi-tenant (`db.py`, `audit.py`, `moteur.py`, `acces.py`, RLS) | Nouveaux tests `tests/test_multitenant.py` : 2 organisations fictives totalement isolées (alertes, ordres, chaîne d’audit). |
| **2** | Package `Python Embeddable` + `installer.bat` + `enrolement` par fichier | Test sur un PC Windows vierge (sans Python installé) : clic droit *Exécuter en tant qu’administrateur* → agent enrôlé et actif sous 30 s. |
| **3** | `GET /api/agents/telecharger-installateur` + `site/` (`index.html`, `inscription.html`) | Parcours complet : inscription → scan QR TOTP → connexion → téléchargement `.zip` → installation sur PC test. |
| **4** | Déploiement VPS + Caddy (Let’s Encrypt) + mise à jour Ed25519 | Agent connecté en HTTPS public sur Let’s Encrypt + test d’une mise à jour signée (et refus d’une archive altérée). |
