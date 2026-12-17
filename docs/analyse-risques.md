# Orbit — Analyse de risques de l’outil (v2 — Jalon 5)

Cette version intègre les risques liés aux **ordres de blocage** et à la modification du **pare-feu Windows**.

| Actif / Flux | Menace | Impact | Mesure en place (Jalons 4 & 5) | Risque résiduel / Suite |
| --- | --- | --- | --- | --- |
| Flux Agent → API | Interception ou modification des journaux | Fuite ou fausses alertes | HTTPS (`ca.pem`) + HMAC-SHA256 sur corps et en-têtes | Dérive d’horloge > 5 min |
| Flux Agent → API | Rejeu d’un paquet valide | Fausses alertes | `X-Horodatage` (±5 min) + table `nonces` unique | Purge des nonces toutes les 5 s |
| Poste client (`agent/secret.json`, `blocages.json`) | Lecture ou altération locale | Usurpation d’agent | Droits NTFS restreints via `icacls` (Administrateurs + Système) + révocation | Compromission compte admin local |
| Dashboard → API (`POST /api/ordres/blocage`) | Vol de session ou CSRF pour bloquer une IP | Coupure réseau d’un poste légitime | `SameSite=Lax` + `X-CSRF-Token` + **code TOTP neuf** obligatoire | Vol simultané du téléphone et de la session |
| Base de données (`ordres`) | Modification malveillante d’un ordre en base | Blocage d’une adresse arbitraire (ex. passerelle) | Ordre signé en HMAC-SHA256 + revalidation locale `valider_adresse` + protection IP serveur | Clé `CLE_AGENTS` sur le serveur |
| Pare-feu Windows (agent) | Injection de commande via `netsh` ou blocage massif | Exécution de code / déni de service interne | Arguments séparés, UUID strict, `ipaddress`, plafond 5 blocages, durée bornée, `nettoyer-blocages.ps1` | Connexions déjà établies avant blocage |
| Journal d’audit (`journal_audit`) | Effacement de traces en base | Perte de preuve d’un abus | Chaînage SHA-256 + `with_for_update()` + vérification `/api/audit/verification` | Suppression des dernières lignes (ancrage externe hebdo) |
