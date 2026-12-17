# Orbit — Sécurité du Jalon 5 (Réponse sécurisée)

Ce document décrit les garde-fous qui encadrent la modification du pare-feu Windows par Orbit.

## 1. Principes de défense en profondeur

1. **Décision humaine avec TOTP neuf** : aucun blocage automatique ; chaque demande ou levée exige un code TOTP différent de celui de la connexion (les codes de secours sont refusés).
2. **Adresse liée à l’alerte** : l’API refuse toute adresse qui ne correspond pas exactement à `alerte.parametres["ip_source"]`.
3. **Double validation (`commun/ordres.py`)** : le serveur et l’agent appliquent le même code de validation (`ipaddress`, blocage des IPv6 mappées `::ffff:...`, refus des réseaux CIDR, boucle locale, multicast, lien local et adresses protégées).
4. **Ordres signés et périssables** : chaque ordre est signé en HMAC-SHA256 avec le secret de l’agent et expire après 10 minutes s’il n’est pas retiré (`remis_avant`).
5. **Exécution sûre côté agent (`agent/parefeu.py`)** :
   - Aucun port entrant ouvert sur le poste de la PME (modèle *pull*).
   - Deux actions autorisées uniquement (`bloquer_ip`, `lever_blocage`), UUID strictement vérifié, maximum **5 blocages actifs** simultanés, durée de **5 min à 24 h**.
   - Appel à `netsh advfirewall firewall` par liste d’arguments séparés (jamais de chaîne assemblée).
   - L’IP du serveur Orbit est protégée localement par l’agent lui-même.
   - Purge automatique des règles expirées via `agent/blocages.json`.
6. **Journal d’audit chaîné par SHA-256 (`serveur/app/chaine.py`)** : toute action ou refus est chaîné sur l’empreinte précédente (`GENESE = "0"*64`).

## 2. Limite connue et parade

- La suppression des **toutes dernières lignes** du journal ne brise pas la chaîne. Pour la détecter, la dernière empreinte affichée sur `/audit.html` est relevée chaque semaine (ancrage externe).
