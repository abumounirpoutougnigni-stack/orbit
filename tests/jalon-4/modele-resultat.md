# Résultat jalon 4 : <prénom>

- Date et commit Git (`git rev-parse --short HEAD`) :
- `python -m pytest tests -q` : nombre de tests réussis (>= 18) :
- Serveur HTTPS (`mkcert`) + cadenas sans avertissement : oui / non
- Connexion dashboard (Argon2 + TOTP + code de secours à usage unique) : oui / non
- Verrouillage après 5 échecs de connexion (15 min) testé : oui / non
- Enrôlement agent par jeton à usage unique + refus au 2e essai + `icacls` : oui / non
- 7 tests de refus (`python tests\tester_refus_protocole.py`) : OK / KO
- Test sur 2 PC (agent sur PC 2, serveur sur PC 1) avec alerte reçue : oui / non
- Sans session, `GET /alertes` et `GET /evenements` renvoient `401`, `/docs` renvoie `404` : oui / non
- Délai moyen de détection avec sécurité (comparaison avec Jalon 3) :
- Problèmes rencontrés et solutions :
- Heures passées sur le jalon :
