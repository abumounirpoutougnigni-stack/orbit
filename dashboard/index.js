const corps = document.getElementById("corps-tableau");
const resumeEl = document.getElementById("resume");
const btn = document.getElementById("btn-rafraichir");
const rechercheInput = document.getElementById("recherche-ev");

let tousEvenements = [];
let filtreTexte = "";

function calculerDelai(horodatage, recuLe) {
  if (!horodatage || !recuLe) return { texte: "-", cls: "badge" };
  const t1 = Date.parse(horodatage);
  const t2 = Date.parse(recuLe);
  if (Number.isNaN(t1) || Number.isNaN(t2)) return { texte: "-", cls: "badge" };
  const sec = Math.max(0, (t2 - t1) / 1000);
  const cls = sec <= 15 ? "badge ok" : "badge warn";
  return { texte: sec.toFixed(1) + " s", cls };
}

function afficherEvenements() {
  const q = filtreTexte.toLowerCase();
  const liste = q
    ? tousEvenements.filter((ev) => {
        const c = ev.champs || {};
        const txt = [c.machine || ev.agent_id, ev.code, c.compte, c.chemin, c.ip_source, c.sous_statut]
          .join(" ")
          .toLowerCase();
        return txt.includes(q);
      })
    : tousEvenements;

  corps.replaceChildren();
  if (!liste.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 7;
    td.className = "empty";
    td.textContent = "Aucun événement correspondant.";
    tr.appendChild(td);
    corps.appendChild(tr);
    resumeEl.textContent = "0 événement affiché";
    return;
  }

  for (const ev of liste) {
    const c = ev.champs || {};
    const tr = document.createElement("tr");
    tr.appendChild(cellule(formaterDate(ev.horodatage), "nowrap"));

    const tdDelai = document.createElement("td");
    const d = calculerDelai(ev.horodatage, ev.recu_le);
    const badgeD = document.createElement("span");
    badgeD.className = d.cls + " mono";
    badgeD.textContent = d.texte;
    tdDelai.appendChild(badgeD);
    tr.appendChild(tdDelai);

    tr.appendChild(cellule(c.machine || ev.agent_id, "mono nowrap"));
    tr.appendChild(cellule(ev.code, "mono nowrap"));

    const cible = c.compte || c.chemin || "-";
    const tdCible = cellule(cible, "truncate");
    tdCible.title = cible;
    tr.appendChild(tdCible);

    const origine = c.ip_source || (c.entropie !== undefined ? "entropie " + c.entropie : "-");
    tr.appendChild(cellule(origine, "mono nowrap"));

    const detail = c.sous_statut || (c.forte_entropie ? "forte entropie" : c.type_connexion ? "type " + c.type_connexion : "-");
    tr.appendChild(cellule(detail, "mono nowrap"));
    corps.appendChild(tr);
  }

  resumeEl.textContent =
    liste.length + " événement(s) affiché(s) — mis à jour à " + new Date().toLocaleTimeString("fr-FR");
}

async function chargerEvenements() {
  try {
    const res = await fetch("/evenements?limite=100");
    if (res.status === 401) {
      window.location.href = "/connexion.html";
      return;
    }
    if (!res.ok) throw new Error("HTTP " + res.status);
    tousEvenements = await res.json();
    afficherEvenements();
  } catch {
    resumeEl.textContent = "Erreur lors du chargement des événements.";
  }
}

rechercheInput.addEventListener("input", () => {
  filtreTexte = rechercheInput.value.trim();
  afficherEvenements();
});

(async () => {
  const user = await verifierSession();
  if (!user) return;
  btn.addEventListener("click", chargerEvenements);
  chargerEvenements();
  setInterval(chargerEvenements, 5000);
})();
