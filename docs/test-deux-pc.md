# Orbit — Procédure détaillée : test sur deux PC (Jalon 4)

Ce guide explique pas à pas comment séparer le **serveur Orbit** (PC 1) et l’**agent PME** (PC 2) sur deux machines Windows réelles, en conservant le chiffrement HTTPS, l’enrôlement par jeton et les envois signés.

---

## 1. Prérequis réseau

- Les deux PC doivent être connectés au **même réseau local** :
  - soit le même Wi-Fi privé (attention : certains Wi-Fi d’école ou publics activent l’isolation des clients et empêchent deux PC de se parler) ;
  - **solution recommandée si le Wi-Fi bloque** : utiliser le **partage de connexion d’un téléphone** et y connecter les deux PC.
- Sur le PC 2, le dépôt `orbit` doit être cloné sur la branche `jalon4` (ou `main` à jour), avec `.venv`grace a la commande 'python -m venv venv' activer .bat 'created .venv\Scripts\activate.ps1',éé et les dépendances installées (`python -m pip install -r requirements.txt`), ainsi que l’audit `4625` et le compte `labo_test` préparés.
- Le PC 2 **n’a pas besoin** de PostgreSQL ni de lancer `uvicorn` : il n’exécute que l’agent.

---

## 2. Préparation sur le PC 1 (Serveur Orbit)

### Étape 1 — Trouver l’adresse IP locale du PC 1

Dans PowerShell sur le PC 1 :

```powershell
ipconfig
```

Repérez la carte Wi-Fi active et notez la ligne **Adresse IPv4** (exemple utilisé dans la suite : `192.168.1.216`).

### Étape 2 — Régénérer le certificat HTTPS avec l’IP du PC 1

Le certificat précédent ne couvrait que `localhost`, `127.0.0.1` et `::1`. Si le PC 2 appelle `https://192.168.1.42:8000`, il refusera le certificat tant que `192.168.1.42` n’y figure pas.

À la racine du dépôt sur le PC 1 :

```powershell
mkcert -cert-file serveur\certs\serveur.pem -key-file serveur\certs\serveur-key.pem localhost 127.0.0.1 ::1 192.168.1.216
```

*(Remplacez `192.168.1.216` par l’IP réelle de votre PC 1.)*

### Étape 3 — Autoriser le port 8000 dans le pare-feu Windows

Dans PowerShell **en Administrateur** sur le PC 1 (sans `-Profile Private`, car Windows met souvent le Wi-Fi ou le partage téléphone en profil **Public**) :

```powershell
Remove-NetFirewallRule -DisplayName "Orbit-Test-8000" -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName "Orbit-Test-8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow
```

### Étape 4 — Lancer le serveur sur toutes les interfaces (`0.0.0.0`)

Dans PowerShell (normal) sur le PC 1 (**si `uvicorn` tournait déjà avant de refaire le certificat `mkcert`, redémarrez-le impérativement**) :

```powershell
cd C:\Users\pam20\orbit
.venv\Scripts\activate
uvicorn serveur.app.main:app --host 0.0.0.0 --port 8000 --ssl-keyfile serveur\certs\serveur-key.pem --ssl-certfile serveur\certs\serveur.pem
```

> **Important** : `0.0.0.0` sert uniquement pour `uvicorn --host 0.0.0.0`. Dans votre navigateur sur le PC 1, ouvrez toujours **`https://localhost:8000`** (jamais `https://0.0.0.0:8000`).

### Étape 5 — Créer un jeton d’enrôlement à usage unique

- Soit depuis le dashboard sur le PC 1 : connectez-vous sur `https://localhost:8000/agents.html` (rôle `technicien`) → cliquez sur **Créer un jeton d’enrôlement**.
- Soit en ligne de commande sur le PC 1 :
  ```powershell
  python -m serveur.creer_jeton
  ```

Notez le jeton affiché (valable 15 minutes).

---

## 3. Préparation et lancement sur le PC 2 (Agent PME)

### Étape 1 — Copier le certificat public de l’autorité locale (`ca.pem`)

Copiez **uniquement** le fichier `agent\ca.pem` depuis le PC 1 vers `agent\ca.pem` du PC 2 (clé USB, partage, messagerie).
- `ca.pem` est la partie **publique** de l’autorité : elle ne contient aucun secret.
- Ne copiez **jamais** `rootCA-key.pem`, `serveur-key.pem` ni le `.env` du PC 1.

### Étape 2 — Configurer et vérifier le `.env` du PC 2

À la racine du dépôt sur le PC 2, créez le fichier `.env` avec l’IP réelle du PC 1 (remplacez `192.168.1.42` par la vraie adresse IPv4 du PC 1, sans chevrons `<>`) :

```powershell
@"
SERVEUR_URL=https://192.168.1.42:8000
INTERVALLE_SECONDES=5
"@ | Set-Content -Path .env -Encoding utf8
```

Vérifiez immédiatement que Python lit bien l’adresse (elle ne doit pas afficher `None` ni `127.0.0.1`) :

```powershell
python -c "import os; from dotenv import load_dotenv; load_dotenv(); print('SERVEUR_URL =', os.getenv('SERVEUR_URL'))"
```

### Étape 3 — Tester la connectivité réseau et TLS avant d’enrôler

Dans PowerShell sur le PC 2 :

```powershell
Test-NetConnection 192.168.1.42 -Port 8000
```

Le champ `TcpTestSucceeded` doit afficher `True`. Puis testez le certificat HTTPS :

```powershell
python -c "import os, httpx; from dotenv import load_dotenv; load_dotenv(); print(httpx.get(os.getenv('SERVEUR_URL') + '/sante', verify='agent/ca.pem', timeout=5).json())"
```

Attendu : `{'etat': 'ok'}`. (Sinon, voir la section Dépannage ci-dessous.)

### Étape 4 — Enrôler l’agent du PC 2

Dans PowerShell **en Administrateur** sur le PC 2 :

```powershell
.venv\Scripts\activate
python agent\agent.py --enroler LE_JETON_CREE_SUR_PC1
```

Attendu : `Enrôlement réussi, identifiant : <nom-pc2>-xxxxxx`.

### Étape 5 — Lancer l’agent sur le PC 2

Toujours dans PowerShell **en Administrateur** sur le PC 2 :

```powershell
python agent\agent.py
```

---

## 4. Déclencher l’attaque et vérifier les preuves

1. **Sur le PC 2** (dans un autre PowerShell), lancez la simulation de 5 échecs :
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File tests\kit-labo\simuler-4625.ps1
   ```
2. **Dans le terminal de l’agent (PC 2)** : vous devez voir `5 événement(s) envoyé(s), 5 nouveau(x)` (ou `1 événement(s)...` au fil des tentatives).
3. **Sur le PC 1 (Serveur)** :
   - Le terminal `uvicorn` affiche `POST /evenements HTTP/1.1 200 OK` depuis l’IP du PC 2.
   - Sur `https://localhost:8000/agents.html`, le nouvel agent du PC 2 apparaît avec le statut **Actif** et sa dernière activité à jour.
   - Sur `https://localhost:8000/alertes.html`, l’alerte apparaît avec le **nom du PC 2** et son adresse IP locale dans le message en français.
   - La notification Telegram arrive sans détail sur le téléphone.
4. **Preuves à enregistrer** :
   - Capture de `agents.html` montrant l’agent du PC 2 actif.
   - Capture de `alertes.html` montrant l’alerte générée par l’attaque venant du PC 2.

---

## 5. Nettoyage après le test (sur le PC 1)

1. Arrêtez `uvicorn` (`Ctrl + C`) et relancez-le en local uniquement (`--host 127.0.0.1`).
2. Supprimez l’ouverture temporaire du pare-feu dans PowerShell **en Administrateur** :
   ```powershell
   Remove-NetFirewallRule -DisplayName "Orbit-Test-8000"
   ```

---

## 6. Dépannage rapide

| Symptôme | Cause probable | Solution |
| --- | --- | --- |
| `ERR_ADDRESS_INVALID` dans Chrome | `https://0.0.0.0:8000` tapé dans le navigateur | Ouvrir `https://localhost:8000` sur le PC 1 |
| `WinError 10061` sur PC 2 alors que `Test-NetConnection` est `True` | `.env` absent sur PC 2 (`SERVEUR_URL = None`, donc l’agent vise `127.0.0.1`) | Créer `.env` sur PC 2 et vérifier avec `python -c "... os.getenv('SERVEUR_URL')"` |
| `Errno 11001 getaddrinfo failed` | Texte `<IP_DU_PC1>` laissé tel quel dans `.env`, ou proxy Windows actif | Mettre les vrais chiffres de l’IP dans `.env` ; si un proxy Windows bloque, désactiver le proxy ou tester `trust_env=False` |
| `TcpTestSucceeded : False` | Pare-feu Windows sur profil Public, ou Wi-Fi isolé | Recréer la règle pare-feu sans `-Profile Private`, ou passer les deux PC sur un partage de connexion téléphone |
| `IP address mismatch` / `SSLCertVerificationError` sur PC 2 | `agent\ca.pem` absent/ancien sur PC 2, IP du PC 1 absente du certificat, ou `uvicorn` non redémarré | Refaire `mkcert` avec l’IP du PC 1, recopier `ca.pem` et **redémarrer `uvicorn`** |
| `Enrôlement refusé (401)` | Jeton expiré (> 15 min) ou déjà utilisé | Générer un nouveau jeton sur le PC 1 (`agents.html` ou `python -m serveur.creer_jeton`) |
| Aucune alerte sur PC 1 malgré les envois | Anti-répétition de 10 min, ou moins de 5 événements `4625` dans 60 s | Attendre 10 min ou vider `alertes` et `evenements` avant l’essai |
