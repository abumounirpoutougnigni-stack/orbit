# Orbit — Contrat de données v1.1 (Jalon 3)

Ce document définit le format d’échange entre l’agent Windows (`agent/`), l’API d’ingestion (`serveur/`) et le dashboard (`dashboard/`). Toute modification doit être relue par le chef technique (Rôle 1).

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
        "machine": "PC-COMPTA",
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
| `id_evenement` | Chaîne | Oui | 3 à 80 caractères. Format : `<agent_id>-<record_id>`. Clé primaire anti-doublon |
| `agent_id` | Chaîne | Oui | 1 à 64 caractères. Identifiant de la machine surveillée |
| `horodatage` | Date ISO 8601 (UTC) | Oui | Moment où l’événement s’est produit sur Windows |
| `source` | Chaîne | Oui | Max 32 caractères (`securite_windows`) |
| `code` | Chaîne | Oui | Max 32 caractères (`"4625"`) |
| `champs` | Objet JSON | Oui | Détails techniques utiles (inclut `machine` depuis v1.1) |

### Réponse de l’API (`200 OK`)

```json
{
  "recus": 5,
  "nouveaux": 5
}
```

## 2. Champs spécifiques à l’événement `4625`

| Clé dans `champs` | Origine Windows | Signification |
| --- | --- | --- |
| `machine` | `$env:COMPUTERNAME` | Nom réel du poste Windows (ajouté en v1.1) |
| `compte` | `TargetUserName` | Nom du compte ciblé |
| `type_connexion` | `LogonType` | Type de connexion (`3` pour réseau/partage SMB) |
| `ip_source` | `IpAddress` | Adresse IP source (`-`, `127.0.0.1` ou `::1` en test local) |
| `port` | `IpPort` | Port source |
| `station` | `WorkstationName` | Nom du poste émetteur |
| `statut` | `Status` | Code d’erreur principal NTSTATUS |
| `sous_statut` | `SubStatus` | Code précis (`0xC000006A` = mauvais mot de passe, `0xC0000234` = compte verrouillé) |
| `processus` | `ProcessName` | Processus à l’origine de la demande |

## 3. Alertes (`GET /alertes` et `GET /alertes/{id}`)

### Format d’une alerte (`GET /alertes`)

```json
{
  "id": 1,
  "regle_id": "auth-bruteforce-01",
  "agent_id": "pme-test-01",
  "gravite": "haute",
  "statut": "nouvelle",
  "creee_le": "2026-12-04T13:53:48.123456+00:00",
  "parametres": {
    "machine": "PC-COMPTA",
    "nombre": 5,
    "duree": 25,
    "ip_source": "::1",
    "compte": "labo_test",
    "dernier_evenement": "2026-12-04T13:53:42+00:00"
  },
  "rendu": {
    "titre": "Tentatives de connexion répétées",
    "message": "PC-COMPTA : 5 tentatives de connexion échouées en 25 secondes depuis l'adresse ::1, sur le compte « labo_test ».",
    "explication": "Quelqu'un essaie de deviner un mot de passe.",
    "conseil": "Bloquer l'adresse et changer le mot de passe du compte visé."
  }
}
```

- `GET /alertes/{id}` renvoie le même objet complété par `"evenements": [...]` (la liste triée des événements liés).

## 4. État de santé (`GET /sante`)

- Retourne `{"etat": "ok"}`.
