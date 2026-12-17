# Orbit — Déploiement automatisé en PME

En production chez une PME, aucune commande manuelle n’est tapée au quotidien : deux scripts PowerShell installent Orbit une seule fois et créent des **Tâches planifiées Windows** qui démarrent automatiquement avec l’ordinateur en arrière-plan (`SYSTEM`).

---

## 1. Installer le serveur Orbit (PC serveur de la PME)

Prérequis installés : Python 3.12+, PostgreSQL (base `orbit_dev`), `mkcert`.

Dans PowerShell **en Administrateur** à la racine du dossier `orbit` :

```powershell
powershell -ExecutionPolicy Bypass -File infra\installer-serveur.ps1
```

Ce script automatise :
1. Création de `.venv` et installation de `requirements.txt`.
2. Génération de `.env` (`CLE_FERNET`, `CLE_AGENTS`, `DATABASE_URL`).
3. Création du certificat HTTPS (`mkcert`) et ouverture du port `8000`.
4. Protection de l’IP du serveur et de la passerelle (`serveur.proteger`).
5. Création du premier compte `technicien` (QR code TOTP à scanner).
6. Enregistrement et démarrage de la tâche planifiée **`Orbit-Serveur`**.

---

## 2. Installer l’agent sur chaque poste Windows de la PME

1. Copiez **uniquement** `agent\ca.pem` depuis le serveur vers le poste client.
2. Créez un jeton d’enrôlement depuis le dashboard (**Agents → Créer un jeton**).
3. Sur le poste PME, dans PowerShell **en Administrateur** :

```powershell
powershell -ExecutionPolicy Bypass -File infra\installer-agent.ps1 -ServeurUrl "https://192.168.1.216:8000" -Jeton "LE_JETON" -DossierSurveille "C:\Comptabilite"
```

Ce script automatise :
1. Activation de l’audit Windows (`auditpol`).
2. Installation légère (`requirements-agent.txt` : `httpx`, `python-dotenv`, `watchdog` uniquement).
3. Configuration `.env` et enrôlement (`secret.json` protégé par `icacls`).
4. Enregistrement et démarrage de la tâche planifiée **`Orbit-Agent`** sous `SYSTEM` (accès au journal `Security` et au pare-feu `netsh` sans fenêtre visible).

---

## 3. Désinstallation propre

```powershell
powershell -ExecutionPolicy Bypass -File infra\desinstaller.ps1
```
