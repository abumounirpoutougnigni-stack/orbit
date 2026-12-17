const corps = document.getElementById("corps-regles");
const etatEl = document.getElementById("etat");
const scoreEl = document.getElementById("bilan-score");
const alertesEl = document.getElementById("bilan-alertes");
const resoluesEl = document.getElementById("bilan-resolues");
const blocagesEl = document.getElementById("bilan-blocages");
const blocPenalites = document.getElementById("bloc-penalites");
const listePenalites = document.getElementById("liste-penalites");

const blocEditer = document.getElementById("bloc-editer");
const regleBanniere = document.getElementById("regle-banniere");
const editTitre = document.getElementById("edit-titre");
const formRegle = document.getElementById("form-regle");
const editActive = document.getElementById("edit-active");
const editSeuil = document.getElementById("edit-seuil");
const editFenetre = document.getElementById("edit-fenetre");
const editObs = document.getElementById("edit-obs");
const editCode = document.getElementById("edit-code");
const editMsg = document.getElementById("edit-msg");
const btnAnnuler = document.getElementById("btn-annuler-edit");

let estTechnicien = false;
let regleEnCours = null;

async function chargerBilan() {
  const res = await fetch("/api/bilan");
  if (!res.ok) return;
  const b = await res.json();
  scoreEl.textContent = b.score + "/100";
  scoreEl.className = b.score >= 80 ? "kpi-value ok" : b.score >= 50 ? "kpi-value warn" : "kpi-value crit";
  alertesEl.textContent = String(b.alertes_7j);
  resoluesEl.textContent = String(b.resolues_7j);
  blocagesEl.textContent = String(b.blocages_7j);

  listePenalites.replaceChildren();
  if (b.penalites.length) {
    blocPenalites.hidden = false;
    for (const p of b.penalites) {
      const div = document.createElement("div");
      div.textContent = "Alerte #" + p.alerte_id + " (" + p.regle_id + ", " + p.gravite + ") : -" + p.malus + " pts";
      listePenalites.appendChild(div);
    }
  } else {
    blocPenalites.hidden = true;
  }
}

async function chargerRegles() {
  const res = await fetch("/api/regles");
  if (res.status === 401) {
    window.location.href = "/connexion.html";
    return;
  }
  if (!res.ok) return;
  const regles = await res.json();
  corps.replaceChildren();

  for (const r of regles) {
    const tr = document.createElement("tr");
    tr.appendChild(cellule(r.titre + " (" + r.id + ")"));
    tr.appendChild(cellule(r.mitre, "mono"));

    const tdGrav = document.createElement("td");
    const pGrav = document.createElement("span");
    pGrav.className = "pill pill-" + r.gravite;
    pGrav.textContent = r.gravite;
    tdGrav.appendChild(pGrav);
    tr.appendChild(tdGrav);

    const tdEtat = document.createElement("td");
    const bEtat = document.createElement("span");
    bEtat.className = r.active ? (r.mode_observation ? "badge warn" : "badge ok") : "badge err";
    bEtat.textContent = !r.active ? "Désactivée" : r.mode_observation ? "Observation" : "Active";
    tdEtat.appendChild(bEtat);
    tr.appendChild(tdEtat);

    tr.appendChild(cellule(String(r.seuil), "mono"));
    tr.appendChild(cellule(r.fenetre_secondes + " s", "mono"));

    const tdAct = document.createElement("td");
    if (estTechnicien) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "secondary";
      btn.textContent = "Régler";
      btn.addEventListener("click", () => {
        regleEnCours = r.id;
        editTitre.textContent = r.titre;
        editActive.value = String(r.active);
        editSeuil.value = String(r.seuil);
        editFenetre.value = String(r.fenetre_secondes);
        editObs.value = String(r.mode_observation);
        editCode.value = "";
        editMsg.textContent = "";
        blocEditer.hidden = false;
      });
      tdAct.appendChild(btn);
    } else {
      tdAct.textContent = "-";
    }
    tr.appendChild(tdAct);
    corps.appendChild(tr);
  }
  etatEl.textContent = regles.length + " règle(s) chargée(s)";
}

formRegle.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!regleEnCours) return;
  const res = await fetch("/api/regles/" + encodeURIComponent(regleEnCours), {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": CSRF_TOKEN },
    body: JSON.stringify({
      active: editActive.value === "true",
      seuil: Number(editSeuil.value),
      fenetre_secondes: Number(editFenetre.value),
      mode_observation: editObs.value === "true",
      code: editCode.value.trim(),
    }),
  });
  const data = await res.json().catch(() => ({}));
  if (res.ok) {
    blocEditer.hidden = true;
    regleBanniere.hidden = false;
    regleBanniere.textContent = "Règle « " + editTitre.textContent + " » mise à jour (seuil " + editSeuil.value + ", fenêtre " + editFenetre.value + " s).";
    editCode.value = "";
    regleEnCours = null;
    chargerRegles();
  } else {
    editMsg.className = "error-msg";
    editMsg.textContent = data.detail || "Refusé.";
  }
});

btnAnnuler.addEventListener("click", () => {
  blocEditer.hidden = true;
  regleEnCours = null;
});

(async () => {
  const user = await verifierSession();
  if (!user) return;
  estTechnicien = user.role === "technicien";
  await Promise.all([chargerBilan(), chargerRegles()]);
})();
