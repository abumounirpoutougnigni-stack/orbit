# Orbit — Procédure détaillée : test sur deux PC (Jalon 4)

Ce guide explique pas à pas comment séparer le **serveur Orbit** (PC 1) et l’**agent PME** (PC 2) sur deux machines Windows réelles, en conservant le chiffrement HTTPS, l’enrôlement par jeton et les envois signés.

---

## 1. Prérequis réseau

- Les deux PC doivent être connectés au **même réseau local** :
  - soit le même Wi-Fi privé (attention : certains Wi-Fi d’école ou publics activent l’isolation des clients et empêchent deux PC de se parler) ;
  - **solution recommandée si le Wi-Fi bloque** : utiliser le **partage de connexion d’un téléphone** et y connecter les deux PC.
- Sur le PC 2, le dépôt `orbit` doit être cloné sur la branche `jalon4` (ou `main` à jour), avec `.venv` créé et les dépendances installées (`pip install -r requirements.txt`), ainsi que l’audit `4625` et le compte `labo_test` préparés.
- Le PC 2 **n’a pas besoin** de PostgreSQL ni de lancer `uvicorn` : il n’exécute que l’agent.

---

## 2. Préparation sur le PC 1 (Serveur Orbit)

### Étape 1 — Trouver l’adresse IP locale du PC 1

Dans PowerShell sur le PC 1 :

```powershell
ipconfig
```

Repérez la carte Wi-Fi active et notez la ligne **Adresse IPv4** (exemple utilisé dans la suite : `192.168.1.42`).

### Étape 2 — Régénérer le certificat HTTPS avec l’IP du PC 1

Le certificat précédent ne couvrait que `localhost`, `127.0.0.1` et `::1`. Si le PC 2 appelle `https://192.168.1.42:8000`, il refusera le certificat tant que `192.168.1.42` n’y figure pas.

À la racine du dépôt sur le PC 1 :

```powershell
mkcert -cert-file serveur\certs\serveur.pem -key-file serveur\certs\serveur-key.pem localhost 127.0.0.1 ::1 192.168.1.42
```

*(Remplacez `192.168.1.42` par l’IP réelle de votre PC 1.)*

### Étape 3 — Autoriser le port 8000 dans le pare-feu Windows (réseau privé uniquement)

Dans PowerShell **en Administrateur** sur le PC 1 :

```powershell
New-NetFirewallRule -DisplayName "Orbit-Test-8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
```

### Étape 4 — Lancer le serveur sur toutes les interfaces (`0.0.0.0`)

Dans PowerShell (normal) sur le PC 1 :

```powershell
cd C:\Users\pam20\orbit
.venv\Scripts\activate
uvicorn serveur.app.main:app --host 0.0.0.0 --port 8000 --ssl-keyfile serveur\certs\serveur-key.pem --ssl-certfile serveur\certs\serveur.pem
```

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

### Étape 2 — Configurer le `.env` du PC 2

Dans le fichier `.env` à la racine du dépôt sur le PC 2, mettez l’adresse HTTPS du PC 1 :

```env
SERVEUR_URL=https://192.168.1.42:8000
INTERVALLE_SECONDES=5
```

### Étape 3 — Tester la connectivité réseau avant d’enrôler

Dans PowerShell sur le PC 2 :

```powershell
Test-NetConnection 192.168.1.42 -Port 8000
```

Le champ `TcpTestSucceeded` doit afficher `True`. (Si `False`, voir la section Dépannage ci-dessous.)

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
| `TcpTestSucceeded : False` | Pare-feu Windows sur profil Public, ou Wi-Fi isolé | Passer les deux PC sur un partage de connexion téléphone ; vérifier que le réseau est en profil Privé ou recréer la règle pare-feu |
| `SSLCertVerificationError` sur PC 2 | `agent\ca.pem` absent/ancien sur PC 2, ou IP du PC 1 absente du certificat | Refaire `mkcert` avec l’IP du PC 1 et recopier `ca.pem` |
| `Enrôlement refusé (401)` | Jeton expiré (> 15 min) ou déjà utilisé | Générer un nouveau jeton sur le PC 1 |
| Aucune alerte sur PC 1 malgré les envois | Anti-répétition de 10 min, ou moins de 5 événements `4625` dans 60 s | Attendre 10 min ou vider `alertes` et `evenements` avant l’essai |
