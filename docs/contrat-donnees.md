# Orbit — Contrat de données v1.3 (Jalon 5)

Ce document définit les contrats d’échange entre l’agent Windows (`agent/`), l’API (`serveur/`) et le dashboard (`dashboard/`).

## 1. Enrôlement et événements (`POST /enrolement`, `POST /evenements`)

Inchangés par rapport à la v1.2 (enveloppe `X-Agent-Id`, `X-Horodatage`, `X-Nonce`, `X-Signature`, taille max 1 Mo).

## 2. Ordres de blocage (`POST /api/ordres/blocage`, `POST /api/ordres/{id}/lever`)

### Demande de blocage (dashboard → API)

```json
{
  "alerte_id": 12,
  "ip": "203.0.113.50",
  "duree_minutes": 15,
  "code": "123456"
}
```

- Exige une session valide (`gerant` ou `technicien`), `X-CSRF-Token`, et un **code TOTP neuf** (non utilisé à la connexion).
- `duree_minutes` bornée entre `5` et `1440`.
- `ip` doit être exactement l’adresse de l’alerte, non locale, et hors `adresses_protegees`.

### Distribution signée à l’agent (`GET /api/agent/ordres`)

Authentifiée par `agent_authentifie` (HMAC-SHA256) :

```json
[
  {
    "id": "01fcd02b-0220-4390-9284-0ebda24fe092",
    "agent_id": "mounir-b411cb",
    "action": "bloquer_ip",
    "ip": "203.0.113.50",
    "duree_minutes": 15,
    "cible_ordre": null,
    "remis_avant": 1797258000,
    "signature": "9a8b7c..."
  }
]
```

- `signature` = HMAC-SHA256(secret_agent, `id\nagent_id\naction\nip\nduree_minutes\ncible_ordre\nremis_avant`).

### Remontée de résultat (`POST /api/agent/ordres/{id}/resultat`)

```json
{
  "statut": "execute",
  "detail": "règle Orbit-bloc-01fcd02b-... ajoutée"
}
```

- Valeurs de `statut` autorisées : `execute`, `echec`, `refuse`, `termine`.

## 3. Adresses protégées et audit

- `GET /api/protegees`, `POST /api/protegees`, `POST /api/protegees/{id}/supprimer` (TOTP neuf).
- `GET /api/audit?limite=100` et `GET /api/audit/verification` (retourne `ok`, `entrees`, `premiere_incoherence`, `derniere_empreinte`).
