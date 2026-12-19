# Déploiement Cloud Orbit sur VPS (Budget 0 FCFA · Let's Encrypt + Ed25519)

## 1. Prérequis sur le VPS (Ubuntu 24.04)
- Un VPS (ex. 2 vCPU, 2-4 Go RAM) avec ports `80` et `443` ouverts.
- Un nom de domaine dont l’enregistrement DNS `A` pointe vers l’IP publique du VPS.
- PostgreSQL, Python 3.12+ et **Caddy** installés :
  ```bash
  sudo apt update && sudo apt install -y postgresql python3-venv python3-pip caddy git
  ```

## 2. Installation d’Orbit sur `/opt/orbit`
```bash
sudo useradd -r -m -d /opt/orbit -s /bin/bash orbit
sudo -u orbit git clone https://github.com/abumounirpoutougnigni-stack/orbit.git /opt/orbit
cd /opt/orbit
sudo -u orbit python3 -m venv .venv
sudo -u orbit .venv/bin/pip install -r requirements.txt
```

## 3. Base PostgreSQL & fichier `.env`
```bash
sudo -u postgres createuser orbit
sudo -u postgres psql -c "ALTER USER orbit WITH PASSWORD 'MOT_DE_PASSE_FORT';"
sudo -u postgres createdb -O orbit orbit_prod
```

Créer `/opt/orbit/.env` (protégé `chmod 600 /opt/orbit/.env`) :
```ini
DATABASE_URL=postgresql+psycopg://orbit:MOT_DE_PASSE_FORT@127.0.0.1:5432/orbit_prod
URL_PUBLIQUE_API=https://orbit.votredomaine.cm
CLE_FERNET=<generer_avec_Fernet.generate_key()>
CLE_AGENTS=<generer_avec_secrets.token_hex(32)>
TELEGRAM_BOT_TOKEN=<jeton_bot_orbit>
TELEGRAM_CHAT_IDS=
INTERVALLE_SECONDES=5
```

## 4. Activer HTTPS gratuit (Let's Encrypt via Caddy) et `systemd`
```bash
sudo cp /opt/orbit/infra/orbit.service /etc/systemd/system/orbit.service
sudo systemctl daemon-reload
sudo systemctl enable --now orbit

sudo cp /opt/orbit/infra/Caddyfile /etc/caddy/Caddyfile
# Adapter ORBIT_DOMAINE dans /etc/caddy/Caddyfile ou /etc/default/caddy
sudo systemctl reload caddy
```
Caddy génère et renouvelle automatiquement le certificat Let’s Encrypt sans aucune intervention.

## 5. Créer le compte Super-Admin & préparer le kit agent modèle
```bash
cd /opt/orbit
sudo -u orbit .venv/bin/python -m serveur.promouvoir_superadmin admin
```
Déposez ensuite `dist/Orbit-Agent-modele.zip` (généré sous Windows avec `infra\preparer-kit-agent.ps1 -AvecPythonEmbed -Zip`) dans `/opt/orbit/dist/Orbit-Agent-modele.zip`.

## 6. Publier une mise à jour agent signée (Ed25519)
Sur votre poste de développement (clé privée gardée hors ligne) :
```powershell
python -m infra.signer_maj generer-cles
python -m infra.signer_maj signer dist\Orbit-Agent-modele.zip 0.6.0
```
Copiez `dist/orbit-agent-maj.zip` et `dist/orbit-agent-maj.json` sur `/opt/orbit/dist/`.
Les agents vérifient la signature Ed25519 avec `agent/maj_publique.pem` avant d’appliquer la mise à jour.
