const corps = document.getElementById("corps-audit");
const etatEl = document.getElementById("etat");
const badgeChaine = document.getElementById("badge-chaine");
const btnVerifier = document.getElementById("btn-verifier");
const blocEmpreinte = document.getElementById("bloc-empreinte");
const derniereEmpreinte = document.getElementById("derniere-empreinte");
const btnCopierEmpreinte = document.getElementById("btn-copier-empreinte");
const rechercheInput = document.getElementById("recherche-audit");

let toutesEntrees = [];
let filtreTexte = "";

async function verifierChaine() {
  const res = await fetch("/api/audit/verification");
  if (res.status === 401) {
    window.location.href = "/connexion.html";
    return;
  }
  const data = await res.json().catch(() => ({}));
  if (res.ok && data.ok) {
    badgeChaine.className = "badge ok";
    badgeChaine.textContent = "Intégrité OK · " + data.entrees + " entrées";
  } else {
    badgeChaine.className = "badge err";
    badgeChaine.textContent = "ANOMALIE détectée (entrée #" + data.premiere_incoherence + ")";
  }
  if (data.derniere_empreinte) {
    derniereEmpreinte.textContent = data.derniere_empreinte;
    btnCopierEmpreinte.textContent = "Copier l’empreinte";
    blocEmpreinte.hidden = false;
  }
  chargerAudit();
}

btnCopierEmpreinte.addEventListener("click", async () => {
  if (!derniereEmpreinte.textContent) return;
  await navigator.clipboard.writeText(derniereEmpreinte.textContent).catch(() => {});
  btnCopierEmpreinte.textContent = "Copié !";
});

function afficherAudit() {
  const q = filtreTexte.toLowerCase();
  const entrees = q
    ? toutesEntrees.filter((e) =>
        [e.acteur, e.action, e.cible, JSON.stringify(e.detail || {})].join(" ").toLowerCase().includes(q)
      )
    : toutesEntrees;

  corps.replaceChildren();
  if (!entrees.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 7;
    td.className = "empty";
    td.textContent = "Aucune entrée correspondante.";
    tr.appendChild(td);
    corps.appendChild(tr);
  } else {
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
  }
  etatEl.textContent = entrees.length + " entrée(s) d’audit affichée(s)";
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
    toutesEntrees = await res.json();
    afficherAudit();
  } catch (err) {
    etatEl.textContent = "Erreur : " + err.message;
  }
}

rechercheInput.addEventListener("input", () => {
  filtreTexte = rechercheInput.value.trim();
  afficherAudit();
});

(async () => {
  const user = await verifierSession();
  if (!user) return;
  btnVerifier.addEventListener("click", verifierChaine);
  chargerAudit();
})();
