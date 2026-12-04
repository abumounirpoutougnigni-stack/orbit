from datetime import datetime

import httpx

alertes = httpx.get("http://127.0.0.1:8000/alertes?limite=50", timeout=10).json()
if not alertes:
    print("Aucune alerte trouvée.")
for a in alertes:
    dernier = datetime.fromisoformat(a["parametres"]["dernier_evenement"])
    creee = datetime.fromisoformat(a["creee_le"])
    delai = round((creee - dernier).total_seconds(), 1)
    print(f"Alerte {a['id']} : {delai} s entre le dernier échec et l'alerte")
