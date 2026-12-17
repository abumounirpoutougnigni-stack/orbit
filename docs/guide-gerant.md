# Orbit — Guide du gérant (PME)

Ce guide explique en termes simples comment surveiller votre entreprise avec Orbit et réagir en cas d’alerte.

## 1. Recevoir une alerte

- Lorsque Orbit détecte une activité suspecte (ex. plusieurs essais de mot de passe ratés), vous recevez sur Telegram :
  > *« [HAUTE] Vous avez un message important. Ouvrez votre tableau de bord. »* (ou `[CRITIQUE]`, `[MOYENNE]`, `[BASSE]`)
- Ce message indique uniquement la gravité sans aucun détail sensible (ni machine, ni IP, ni compte) pour préserver la confidentialité de votre entreprise.

## 2. Se connecter au tableau de bord

1. Ouvrez l’adresse du serveur Orbit dans votre navigateur (`https://...`).
2. Saisissez votre **nom d’utilisateur**, votre **mot de passe**, et le **code à 6 chiffres** affiché par votre application d’authentification (Google Authenticator, Aegis…).
3. En cas de perte du téléphone, utilisez l’un de vos **codes de secours** à usage unique.

## 3. Lire une alerte et décider

1. Cliquez sur l’alerte dans l’onglet **Alertes**.
2. Lisez les trois rubriques en français clair :
   - **Que s’est-il passé ?**
   - **Pourquoi c’est important**
   - **Que faire**
3. Si Orbit vous conseille de bloquer l’adresse de l’attaquant :
   - Choisissez la durée (par défaut **15 minutes**).
   - Attendez le **prochain code à 6 chiffres** sur votre téléphone (celui de la connexion ne peut pas servir deux fois).
   - Cliquez sur **Bloquer cette adresse**.
4. L’onglet **Blocages** vous permet de suivre l’exécution et, en cas d’erreur (ex. un employé bloqué), de cliquer sur **Lever** avec un nouveau code.
