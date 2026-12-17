# Orbit

**Orbit** est un mini-SIEM léger et sécurisé, conçu pour les PME (notamment à Douala) ne disposant pas d’équipe informatique dédiée et confrontées à des contraintes matérielles (PC de 8 Go sans machine virtuelle) et de connectivité (coupures réseau et électriques).

---

## 1. Fonctionnalités complètes (Jalons 1 à 6)

1. **Collecte Windows & résilience (`agent/`)** :
   - Lecture des échecs de connexion (`4625`) via PowerShell (`collecte.ps1`).
   - Surveillance du dossier sensible (`DOSSIER_SURVEILLE`, `watchdog`, SHA-256 et entropie) contre le chiffrement massif (`T1486`).
   - Tampon hors-ligne SQLite (`tampon.db`) pour ne perdre aucun événement lors des coupures réseau.
2. **Détection, catalogue & notifications (`serveur/`, `catalogue/`)** :
   - 3 règles YAML mesurées : force brute (`T1110`), chiffrement massif (`T1486`), agent silencieux (`T1562`).
   - Messages en français clair sans IA générative (`catalogue/messages.yaml`).
   - Notification Telegram avec niveau de gravité uniquement (`[CRITIQUE]`, `[HAUTE]`, etc.), sans fuite de données.
3. **Sécurité de bout en bout (`commun/`, `serveur/`)** :
   - Transport HTTPS (`mkcert` en labo, `agent/ca.pem`).
   - Enrôlement par jeton à usage unique et envois signés en HMAC-SHA256 + anti-rejeu (`nonces` + fenêtre 5 min).
   - Connexion dashboard par mot de passe Argon2 + TOTP (QR code local) + codes de secours + verrouillage après 5 échecs.
   - En-têtes CSP stricts (0 script/style intégré), protection CSRF, `textContent` uniquement.
4. **Réponse sécurisée & audit (`agent/parefeu.py`, `serveur/app/ordres.py`, `chaine.py`)** :
   - Ordres `bloquer_ip` et `lever_blocage` signés, récupérés en *pull* par l’agent, validés deux fois (`commun/ordres.py`), exécutés via `netsh` avec arguments séparés.
   - Code TOTP neuf obligatoire, adresses protégées, plafond de 5 blocages actifs et expiration automatique.
   - Journal d’audit chaîné par SHA-256 avec vérification d’intégrité.

---

## 2. Lancement rapide

1. **Activer l’environnement et installer les dépendances** :
   ```powershell
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. **Créer son utilisateur avec QR code TOTP** :
   ```powershell
   python -m serveur.creer_utilisateur --nom mounir --role technicien
   ```
3. **Protéger le serveur et la passerelle** :
   ```powershell
   python -m serveur.proteger 192.168.1.216 "serveur"
   python -m serveur.proteger 192.168.1.1 "passerelle"
   ```
4. **Lancer le serveur HTTPS** :
   ```powershell
   uvicorn serveur.app.main:app --host 127.0.0.1 --port 8000 --ssl-keyfile serveur\certs\serveur-key.pem --ssl-certfile serveur\certs\serveur.pem
   ```
5. **Enrôler et lancer l’agent (PowerShell Administrateur)** :
   ```powershell
   python agent\agent.py --enroler LE_JETON
   python agent\agent.py
   ```
6. **Ouvrir le dashboard** : `https://localhost:8000/alertes.html`

---

## 3. Tests automatiques et simulations

```powershell
python -m pytest tests -q
python tests\simuler_attaque.py 203.0.113.50
python tests\simuler_rancongiciel.py
python tests\tester_refus_protocole.py
```
