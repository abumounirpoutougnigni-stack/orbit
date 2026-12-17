# Résultat jalon 5 : Mounir

- Date et commit Git (`git rev-parse --short HEAD`) : 2026-12-17 (à compléter avec le hash final)
- `python -m pytest tests -q` : **46 passed** (détection, catalogue, signature, accès, ordres, chaîne d’audit, pare-feu)
- Adresses protégées configurées : `192.168.1.216/32` (serveur), `192.168.1.1/32` (passerelle)
- Blocage adresse fictive `203.0.113.50` de bout en bout : **oui** (`Ordre 01fcd02b-... -> execute (règle Orbit-bloc-01fcd02b-... ajoutée)`) ; nettoyage vérifié via `infra\nettoyer-blocages.ps1`
- Refus vérifiés (tests unitaires + API) : oui (`test_ordres.py`, `test_parefeu.py`) ; tests manuels en trio *(à compléter)*
- Vérification chaîne d’audit (`/api/audit/verification`) : **oui** (`{"ok": true, "entrees": 4, "premiere_incoherence": null}`)
- Test réel en trio (PC A serveur, PC B agent, PC C attaquant) : *(à compléter en séance 5)*
  - Heure clic confirmation :
  - Heure exécution agent :
  - Heure 1er échec bloqué côté attaquant :
- Problèmes rencontrés et solutions :
  1. `ModuleNotFoundError: No module named 'agent.parefeu'` lors du lancement direct `python agent\agent.py` → ajout de `DOSSIER` à `sys.path` et import `from parefeu import ...`.
  2. Désynchronisation TOTP sur téléphone → régénération du secret et affichage d’un QR code scannable en console.
- Heures passées sur le jalon : *(à compléter)*
