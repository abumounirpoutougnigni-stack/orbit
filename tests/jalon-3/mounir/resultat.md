# Résultat jalon 3 : Mounir

- Date et commit Git (`git rev-parse --short HEAD`) : 2026-12-04 (base `e0c84a5`)
- Sortie de `infra/verifier-environnement.ps1` : Python 3.15.2, PyYAML OK, pytest OK, `.env` présent, audit `4625` actif
- `python -m pytest tests -q` : **11 passed** (8 tests de détection + 3 tests du catalogue)
- Alerte créée après l'attaque : **oui** (`2026-12-04 13:53:48` UTC, `haute`, `Tentatives de connexion répétées`)
- Délai en secondes pour chacun des 4 essais (`mesurer_delais.py`, cible <= 20 s) :
  - Essai 1 : *(à compléter après exécution de `python tests\mesurer_delais.py`)*
  - Essai 2 : *(à compléter)*
  - Essai 3 : *(à compléter)*
  - Essai 4 : *(à compléter)*
- Notification Telegram reçue : **oui**, texte reçu sur le bot `Orbit` : `"Vous avez un message important. Ouvrez votre tableau de bord."`
- Détail de l'alerte lisible sur PC / téléphone : **oui sur PC** (`http://127.0.0.1:8000/alertes.html`, volet « Détails techniques (5 événements) » vérifié) ; test téléphone *(à compléter)*
- Les 3 formulations lues à une personne non informaticienne et sa réaction : *(à compléter)*
- Faux positifs observés (logiciel légitime, compte machine, employé) : *(à compléter)*
- Problèmes rencontrés et solutions :
  1. `ModuleNotFoundError: No module named 'httpx'` lors du lancement de `agent.py` sans activer `.venv` → activation préalable via `.venv\Scripts\activate`.
  2. Adresse source affichée `::1` lors des tests sur `\\localhost\comptabilite` → comportement normal de Windows (IPv6 loopback pour `localhost`).
- Heures passées sur le jalon (séances, optionnelles) : *(à compléter)*
