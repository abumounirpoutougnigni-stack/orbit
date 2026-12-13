# Résultat jalon 4 : Mounir

- Date et commit Git (`git rev-parse --short HEAD`) : 2026-12-13 (à compléter avec le hash final)
- `python -m pytest tests -q` : **21 passed** (2,50 s)
- Serveur HTTPS (`mkcert`) + cadenas sans avertissement : **oui** (`https://localhost:8000`)
- Connexion dashboard (Argon2 + TOTP par QR code + code de secours) : **oui** (testé avec `creer_utilisateur.py`)
- Verrouillage après 5 échecs de connexion (15 min) testé : *(à tester manuellement)*
- Enrôlement agent par jeton à usage unique + refus au 2e essai + `icacls` : **oui** (`mounir-b411cb` enrôlé, envois signés `1 événement(s) envoyé(s), 1 nouveau(x)`)
- 7 tests de refus (`python tests\tester_refus_protocole.py`) : **OK (7/7 passés)**
- Test sur 2 PC (agent sur PC 2, serveur sur PC 1) avec alerte reçue : *(à faire avec un coéquipier en séance 4)*
- Sans session, `GET /alertes` et `GET /evenements` renvoient `401`, `/docs` renvoie `404` : **oui**
- Délai moyen de détection avec sécurité (comparaison avec Jalon 3) : *(à mesurer après connexion)*
- Problèmes rencontrés et solutions :
  1. `WinError 10054` dans `_ProactorBasePipeTransport` sous Windows lors de la fermeture de connexions par Chrome → comportement normal d’asyncio sous Windows, sans impact sur les requêtes.
- Heures passées sur le jalon : *(à compléter)*
