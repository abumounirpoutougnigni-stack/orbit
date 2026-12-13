# Orbit — Contrat de données v1.2 (Jalon 4)

Ce document définit le format d’échange entre l’agent Windows (`agent/`), l’API d’ingestion (`serveur/`) et le dashboard (`dashboard/`). Toute modification doit être relue par le chef technique (Rôle 1).

## 1. Enrôlement d’un agent (`POST /enrolement`)

### Requête JSON (sans session, authentifiée par jeton à usage unique)

```json
{
  "jeton": "MlcJ6Drlq7xvVfIn0SF0p_Y27Jq4W9Rs",
  "nom": "PC-COMPTA"
}
```

- `jeton` : 20 à 128 caractères, généré par un technicien (`/api/jetons-enrolement` ou `python -m serveur.creer_jeton`), valable 15 minutes, usage unique.
- `nom` : 1 à 40 caractères (`^[A-Za-z0-9._-]+$`).

### Réponse (`200 OK`)

```json
{
  "agent_id": "pc-compta-a1b2c3",
  "secret": "9f86d081884c7d659a2feaa0c55ad015..."
}
```

## 2. Envoi d’un lot d’événements (`POST /evenements`)

### Enveloppe de sécurité obligatoire (en-têtes HTTP)

| En-tête | Format | Rôle |
| --- | --- | --- |
| `X-Agent-Id` | Chaîne (max 64) | Identifiant de l’agent enrôlé (`agent_id`) |
| `X-Horodatage` | Entier UNIX (secondes) | Heure d’envoi HTTP ; refusé si écart > 300 s |
| `X-Nonce` | Chaîne hexadécimale (32 car.) | Numéro unique par requête ; refusé si déjà vu |
| `X-Signature` | HMAC-SHA256 hexadécimal | Signature de `METHODE\nCHEMIN\nAGENT_ID\nHORODATAGE\nNONCE\nSHA256(corps)` |

### Corps de la requête JSON

```json
{
  "evenements": [
    {
      "id_evenement": "pc-compta-a1b2c3-1737033",
      "agent_id": "pc-compta-a1b2c3",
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

- Chaque événement doit avoir `evenement.agent_id == X-Agent-Id` (`403` sinon).
- Taille maximale du corps : `1 000 000` octets (`413` sinon).

### Réponse (`200 OK`)

```json
{
  "recus": 5,
  "nouveaux": 5
}
```

## 3. Routes protégées du dashboard (cookie `orbit_session` requis)

- `GET /evenements?limite=50` (`401` sans session)
- `GET /alertes?limite=50` (`401` sans session)
- `GET /alertes/{id}` (`401` sans session)
- `GET /api/agents` (`401` sans session)
- `POST /api/jetons-enrolement` (rôle `technicien` + `X-CSRF-Token`)
- `POST /api/agents/{agent_id}/revoquer` (rôle `technicien` + `X-CSRF-Token`)

## 4. État de santé (`GET /sante`)

- Retourne `{"etat": "ok"}`.
