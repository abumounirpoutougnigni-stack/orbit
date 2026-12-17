const corps = document.getElementById("corps-audit");
const etatEl = document.getElementById("etat");
const badgeChaine = document.getElementById("badge-chaine");
const btnVerifier = document.getElementById("btn-verifier");

async function verifierChaine() {
  const res = await fetch("/api/audit/verification");
  if (res.status === 401) {
    window.location.href = "/connexion.html";
    return;
  }
  const data = await res.json().catch(() => ({}));
  if (res.ok && data.ok) {
    badgeChaine.className = "badge ok";
    badgeChaine.textContent = "Chaîne intègre (" + data.entrees + " entrées)";
  } else {
    badgeChaine.className = "badge err";
    badgeChaine.textContent = "Altération détectée (entrée #" + data.premiere_incoherence + ")";
  }
  chargerAudit();
}

async function chargerAudit() {
  try {
    const res = await fetch("/api/audit?limite=100");
    if (res.status === 401) {
      window.location.href = "/connexion.html";
      return;
    }
    if (res.status === 403) {
      etatEl.textContent = "Accès réservé aux rôles gérant et technicien.";
      return;
    }
    if (!res.ok) throw new Error("HTTP " + res.status);
    const entrees = await res.json();
    corps.replaceChildren();
    for (const e of entrees) {
      const tr = document.createElement("tr");
      tr.appendChild(cellule(String(e.id), "mono"));
      tr.appendChild(cellule(formaterDate(e.horodatage)));
      tr.appendChild(cellule(e.acteur));
      tr.appendChild(cellule(e.action, "mono"));
      tr.appendChild(cellule(e.cible || "-", "mono"));
      tr.appendChild(cellule(JSON.stringify(e.detail || {}), "mono"));
      tr.appendChild(cellule(e.empreinte.slice(0, 14) + "…", "mono"));
      corps.appendChild(tr);
    }
    etatEl.textContent = entrees.length + " dernière(s) entrée(s) d’audit";
  } catch (err) {
    etatEl.textContent = "Erreur : " + err.message;
  }
}

(async () => {
  const user = await verifierSession();
  if (!user) return;
  btnVerifier.addEventListener("click", verifierChaine);
  chargerAudit();
})();
