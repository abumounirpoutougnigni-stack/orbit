# Résultat Jalon 2 : Mounir

- Date : 2026-12-04
- Environnement (Windows / Python / PostgreSQL) : Windows 11 Famille / Python 3.15.2 / PostgreSQL 18
- Serveur `/docs` et `/sante` OK : oui (`200 OK`, `{"etat": "ok"}`)
- Agent en continu sans doublons après 3 tours (`count(*) == count(distinct id_evenement)`) : oui (vérifié dans `orbit_dev.evenements` et via `ON CONFLICT DO NOTHING`)
- Dashboard `http://127.0.0.1:8000/` lisible et à jour : oui (25 événements affichés, rafraîchissement auto 5 s)

## Mesure du délai (5 essais minimum, objectif < 15 s)

Essais réalisés le 04/12/2026 avec `simuler-4625.ps1` (heure locale UTC+1 affichée sur le dashboard) :

| Essai | Horodatage événement (UTC) | Reçu le (API, UTC) | Délai mesuré (s) | Remarque |
| --- | --- | --- | --- | --- |
| 1 | 2026-12-04T09:17:29Z | 2026-12-04T09:17:35Z | 6,2 s | `labo_test`, type 3, `::1`, `0xc000006a` |
| 2 | 2026-12-04T09:17:36Z | 2026-12-04T09:17:42Z | 6,4 s | `labo_test`, type 3, `::1`, `0xc000006a` |
| 3 | 2026-12-04T09:17:42Z | 2026-12-04T09:17:48Z | 6,2 s | `labo_test`, type 3, `::1`, `0xc000006a` |
| 4 | 2026-12-04T09:17:48Z | 2026-12-04T09:17:54Z | 6,0 s | `labo_test`, type 3, `::1`, `0xc000006a` |
| 5 | 2026-12-04T09:17:55Z | 2026-12-04T09:18:00Z | 5,8 s | `labo_test`, type 3, `::1`, `0xc000006a` |

- Délai moyen : **6,12 s**
- Délai maximum : **6,4 s** (objectif < 15 s largement atteint)
- Lien ou nom du fichier de la vidéo (2 min) : *(à compléter après enregistrement)*
- Problèmes rencontrés et solutions :
  1. Lecture du journal `Security` refusée sans droits administrateur → lancement de `agent/agent.py` dans un PowerShell en Administrateur.
  2. Erreur `[WinError 10061]` quand le serveur n’était pas encore démarré → lancement de `uvicorn serveur.app.main:app --reload` dans un terminal dédié.
  3. Compteur `nouveaux` retournant `-1` avec `psycopg` 3 sur `ON CONFLICT DO NOTHING` → corrigé dans `serveur/app/main.py` avec `.returning(Evenement.id_evenement)`.
  4. Verrouillage du compte `labo_test` (erreur Windows `1909`) après plusieurs tentatives → déverrouillage via `[ADSI]`.
- Heures passées sur le jalon : 4h
