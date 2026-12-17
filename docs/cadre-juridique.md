# Orbit — Cadre juridique et conformité (brouillon — Jalon 5)

Ce document pose les bases réglementaires à valider avec les encadreurs pour un déploiement réel dans une PME camerounaise.

## 1. Principes de minimisation des données

- Orbit collecte uniquement les métadonnées techniques nécessaires à la sécurité (`horodatage`, `agent_id`, `compte` ciblé, `ip_source`, `type_connexion`, `machine`).
- **Aucun contenu de fichier**, aucun mot de passe en clair et aucun trafic réseau complet ne sont envoyés au serveur.
- Les notifications Telegram ne contiennent aucune donnée personnelle ni identifiant de machine.

## 2. Information des employés et transparence

- Avant toute installation sur des postes de travail réels, l’employeur doit informer par écrit les employés :
  - de l’existence du dispositif de supervision de sécurité ;
  - des événements collectés et de la finalité (protection contre les intrusions et rançongiciels) ;
  - de la durée de conservation des journaux (à fixer, par exemple 30 à 90 jours avec purge automatique).

## 3. Traçabilité et responsabilité

- Chaque action de blocage ou de levée est nominative (`demandeur`) et inscrite dans le journal d’audit chaîné (`journal_audit`), garantissant la transparence des interventions.
- En environnement de laboratoire (IUT), seuls des comptes fictifs (`labo_test`) et des adresses de démonstration (`203.0.113.x`) sont utilisés dans les jeux de tests partagés.
