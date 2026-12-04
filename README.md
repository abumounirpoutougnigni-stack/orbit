# Orbit

**Orbit** est un mini-SIEM léger et sécurisé, conçu pour les PME (notamment à Douala) ne disposant pas d’équipe informatique dédiée et confrontées à des contraintes matérielles (PC de 8 Go sans machine virtuelle) et de connectivité (coupures réseau et électriques).

---

## 1. Objectif du projet

1. **Collecter** les événements de sécurité Windows (à commencer par les échecs de connexion `4625`) via un agent léger installé sur les postes surveillés.
2. **Analyser** ces événements côté serveur à l’aide d’un moteur de règles YAML léger, reproductible et mesuré.
3. **Alerter** le gérant en français simple (catalogue de messages sans IA générative) via une notification discrète et un tableau de bord protégé par double authentification (TOTP).
4. **Réagir** de façon sécurisée (blocage IP temporaire et borné côté agent, sans port entrant ouvert).

---

## 2. Arborescence du dépôt

```text
orbit/
├── agent/                  # Agent Windows (collecte PowerShell + envoi Python)
│   ├── agent.py
│   └── collecte.ps1
├── serveur/                # API d'ingestion FastAPI + connexion PostgreSQL
│   └── app/main.py
├── dashboard/              # Interface web de contrôle
│   └── index.html
├── docs/                   # Contrat de données et documentation technique
│   └── contrat-donnees.md
├── tests/
│   ├── kit-labo/           # Scripts de labo (export 4625, lecture, simulation)
│   └── jalon-2/            # Modèle et fiches de résultats par membre
├── .env.example            # Modèle de configuration (sans secret)
├── .gitignore
├── .gitattributes
└── requirements.txt
```

---

## 3. Prérequis

- **Windows 10 ou 11** (avec droits administrateur pour lire le journal `Security`)
- **Git for Windows**
- **Python 3.12** (`Add python.exe to PATH` coché)
- **PostgreSQL** (base locale créée pour le projet)
- **Audit Windows activé** sur « Ouverture de session » (`Succès et échec`) :
  ```powershell
  auditpol /set /subcategory:"{0CCE9215-69AE-11D9-BED3-505054503030}" /success:enable /failure:enable
  ```

---

## 4. Installation (à partir de zéro)

### A. Cloner et préparer l’environnement Python

```powershell
git clone <URL_DU_DEPOT>
cd orbit
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

*(Si PowerShell bloque l’activation du `.venv` : `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` une seule fois.)*

### B. Configurer la base PostgreSQL et le fichier `.env`

1. Dans PostgreSQL (`psql` ou pgAdmin), créer l’utilisateur et la base configurés par l’équipe.
2. Copier `.env.example` vers `.env` :
   ```powershell
   Copy-Item .env.example .env
   ```
3. Renseigner `DATABASE_URL` dans `.env` (ne **jamais** commiter `.env`).
4. Vérifier la connexion :
   ```powershell
   python -c "import os; from dotenv import load_dotenv; from sqlalchemy import create_engine, text; load_dotenv(); e = create_engine(os.environ['DATABASE_URL']); print(e.connect().execute(text('select 1')).scalar())"
   ```

### C. Préparer le compte et le partage de test (Jalon 1)

Dans un PowerShell **en Administrateur** :

```powershell
New-LocalUser -Name "labo_test" -Password (Read-Host -AsSecureString "Mot de passe de labo_test") -PasswordNeverExpires
New-Item -ItemType Directory -Path "C:\labo\comptabilite_test" -Force
New-SmbShare -Name "comptabilite" -Path "C:\labo\comptabilite_test" -FullAccess "labo_test"
```

---

## 5. Lancer Orbit (Jalon 2)

1. **Terminal 1 (PowerShell normal) — Démarrer le serveur API :**
   ```powershell
   cd C:\Users\pam20\orbit
   .venv\Scripts\activate
   uvicorn serveur.app.main:app --reload
   ```
   - Documentation API : `http://127.0.0.1:8000/docs`
   - Dashboard : `http://127.0.0.1:8000/`

2. **Terminal 2 (PowerShell en Administrateur) — Démarrer l’agent :**
   ```powershell
   cd C:\Users\pam20\orbit
   .venv\Scripts\activate
   python agent\agent.py
   ```

3. **Terminal 3 (optionnel) — Simuler des échecs de connexion :**
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File tests\kit-labo\simuler-4625.ps1
   ```

---

## 6. Règles de contribution

- Aucun mot de passe, jeton ou `.env` dans Git.
- Travailler sur une branche `feature/<nom>` ou `jalon-X/<sujet>` et passer par une Pull Request relue avant fusion dans `main`.
- Toute modification du format des événements passe par une mise à jour de `docs/contrat-donnees.md`.
