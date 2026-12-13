# Orbit — Analyse de risques de l’outil (v1 — Jalon 4)

Un outil de cybersécurité dispose de privilèges élevés et constitue une cible prioritaire. Cette analyse recense les risques propres à **Orbit** et les mesures de réduction appliquées.

| Actif / Flux | Menace | Impact | Mesure en place (Jalon 4) | Risque résiduel / Suite |
| --- | --- | --- | --- | --- |
| Flux Agent → API | Interception ou modification des journaux | Fuite de noms de comptes/IP ou injection de fausses alertes | HTTPS (`ca.pem`) + HMAC-SHA256 sur corps et en-têtes | Dérive d’horloge > 5 min sur le poste client |
| Flux Agent → API | Rejeu d’un paquet valide | Déclenchement artificiel d’alertes | `X-Horodatage` (±5 min) + table `nonces` unique | Purge des nonces toutes les 5 s |
| Poste client (`agent/secret.json`) | Lecture du secret par un utilisateur non admin | Usurpation d’identité de l’agent | Droits NTFS restreints via `icacls` (Administrateurs + Système) + révocation serveur | Compromission d’un compte administrateur local |
| Serveur (`.env` : `CLE_AGENTS`, `CLE_FERNET`) | Vol du fichier `.env` | Compromission de tous les secrets agents et TOTP | `.env` hors Git, permissions locales | Chiffrement disque serveur recommandé (BitLocker) |
| Dashboard web | Force brute sur la connexion | Accès aux alertes et à la gestion des agents | Argon2 + TOTP obligatoire + verrouillage 15 min après 5 échecs + `limiter` | Rotation des sessions et audit (Jalon 5) |
| Dashboard web | XSS via un nom de compte ou machine piégé | Exécution de script dans le navigateur du gérant | `textContent` / `createTextNode` + CSP `script-src 'self'` | Aucun script intégré |
| Dashboard web | CSRF sur révocation ou création de jeton | Action déclenchée à l’insu de l’administrateur | Cookie `SameSite=Lax` + en-tête `X-CSRF-Token` vérifié en temps constant | Re-validation TOTP sur actions critiques (Jalon 5) |
