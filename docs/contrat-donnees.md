# Orbit — Contrat de données v1.0 (Jalon 2)

Ce document définit le format d’échange entre l’agent Windows (`agent/`) et l’API d’ingestion (`serveur/`). Toute modification doit être relue par le chef technique (Rôle 1).

## 1. Envoi d’un lot d’événements (`POST /evenements`)

### Corps de la requête JSON

```json
{
  "evenements": [
    {
      "id_evenement": "pme-test-01-1737033",
      "agent_id": "pme-test-01",
      "horodatage": "2026-12-04T08:49:01.180621Z",
      "source": "securite_windows",
      "code": "4625",
      "champs": {
        "compte": "labo_test",
        "type_connexion": "3",
        "ip_source": "127.0.0.1",
        "port": "51234",
        "station": "PC-TEST",
        "statut": "0xC000006D",
        "sous_statut": "0xC000006A",
        "processus": "C:\\Windows\\System32\\svchost.exe"
      }
    }
  ]
}
```

### Contraintes de validation

| Champ | Type | Obligatoire | Contraintes / Remarques |
| --- | --- | --- | --- |
| `evenements` | Liste | Oui | Maximum 500 événements par lot |
| `id_evenement` | Chaîne | Oui | 3 à 80 caractères. Format : `<agent_id>-<record_id>`. Sert de clé primaire pour éviter les doublons |
| `agent_id` | Chaîne | Oui | 1 à 64 caractères. Identifiant de la machine surveillée |
| `horodatage` | Date ISO 8601 (UTC) | Oui | Moment où l’événement s’est produit sur Windows |
| `source` | Chaîne | Oui | Max 32 caractères. Au Jalon 2 : `securite_windows` |
| `code` | Chaîne | Oui | Max 32 caractères. Au Jalon 2 : `"4625"` |
| `champs` | Objet JSON | Oui | Détails techniques utiles (jamais de mot de passe ni de contenu de fichier) |

### Réponse de l’API (`200 OK`)

```json
{
  "recus": 5,
  "nouveaux": 5
}
```

- `recus` : nombre d’événements présents dans le lot envoyé.
- `nouveaux` : nombre d’événements réellement insérés en base (les doublons sur `id_evenement` sont ignorés silencieusement).

## 2. Champs spécifiques à l’événement `4625`

| Clé dans `champs` | Champ XML Windows | Signification |
| --- | --- | --- |
| `compte` | `TargetUserName` | Nom du compte ciblé |
| `type_connexion` | `LogonType` | Type de connexion (`3` pour réseau/partage SMB) |
| `ip_source` | `IpAddress` | Adresse IP source (peut valoir `-`, `127.0.0.1` ou `::1` en test local) |
| `port` | `IpPort` | Port source |
| `station` | `WorkstationName` | Nom du poste émetteur |
| `statut` | `Status` | Code d’erreur principal NTSTATUS |
| `sous_statut` | `SubStatus` | Code précis (`0xC000006A` = mauvais mot de passe, `0xC0000234` = compte verrouillé) |
| `processus` | `ProcessName` | Processus à l’origine de la demande |

## 3. Consultation des événements (`GET /evenements`)

- Paramètre optionnel : `limite` (entier, `50` par défaut, borné entre `1` et `200`).
- Retourne une liste JSON triée par `horodatage` décroissant, incluant `recu_le` (horodatage d’enregistrement côté PostgreSQL).

## 4. État de santé (`GET /sante`)

- Retourne `{"etat": "ok"}`.

## 5. Notes pour le Jalon 3 (sécurité & moteur de règles)

- Les en-têtes d’authentification (`X-Agent-Id`, `X-Horodatage`, `X-Nonce`, `X-Signature`) seront ajoutés en v2.0. `X-Horodatage` devra correspondre à l’heure d’envoi HTTP afin de ne pas bloquer la vidange du tampon après coupure réseau.
- Le moteur de règles devra filtrer les valeurs non bloquables dans `ip_source` (`-`, `127.0.0.1`, `::1`).
