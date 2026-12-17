const corps = document.getElementById("corps-protegees");
const etatEl = document.getElementById("etat");
const blocAjout = document.getElementById("bloc-ajout");
const formAjout = document.getElementById("form-ajout");
const ajoutMsg = document.getElementById("ajout-msg");
const blocSuppr = document.getElementById("bloc-suppr");
const supprReseau = document.getElementById("suppr-reseau");
const formSuppr = document.getElementById("form-suppr");
const supprCode = document.getElementById("suppr-code");
const supprMsg = document.getElementById("suppr-msg");
const btnAnnulerSuppr = document.getElementById("btn-annuler-suppr");

let estTechnicien = false;
let idASupprimer = null;

formAjout.addEventListener("submit", async (e) => {
  e.preventDefault();
  ajoutMsg.className = "meta";
  ajoutMsg.textContent = "Enregistrement...";
  const res = await fetch("/api/protegees", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": CSRF_TOKEN,
    },
    body: JSON.stringify({
      reseau: document.getElementById("reseau").value.trim(),
      note: document.getElementById("note").value.trim(),
    }),
  });
  const data = await res.json().catch(() => ({}));
  if (res.ok) {
    ajoutMsg.className = "success-msg";
    ajoutMsg.textContent = "Protégée : " + data.reseau;
    formAjout.reset();
    chargerProtegees();
  } else {
    ajoutMsg.className = "error-msg";
    ajoutMsg.textContent = data.detail || "Erreur.";
  }
});

formSuppr.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!idASupprimer) return;
  const res = await fetch("/api/protegees/" + idASupprimer + "/supprimer", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": CSRF_TOKEN,
    },
    body: JSON.stringify({ code: supprCode.value.trim() }),
  });
  const data = await res.json().catch(() => ({}));
  if (res.ok) {
    blocSuppr.hidden = true;
    idASupprimer = null;
    chargerProtegees();
  } else {
    supprMsg.className = "error-msg";
    supprMsg.textContent = data.detail || "Refusé.";
  }
});

btnAnnulerSuppr.addEventListener("click", () => {
  blocSuppr.hidden = true;
  idASupprimer = null;
});

async function chargerProtegees() {
  try {
    const res = await fetch("/api/protegees");
    if (res.status === 401) {
      window.location.href = "/connexion.html";
      return;
    }
    if (!res.ok) throw new Error("HTTP " + res.status);
    const liste = await res.json();
    corps.replaceChildren();
    if (!liste.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 4;
      td.className = "empty";
      td.textContent = "Aucune adresse protégée.";
      tr.appendChild(td);
      corps.appendChild(tr);
    } else {
      for (const p of liste) {
        const tr = document.createElement("tr");
        tr.appendChild(cellule(p.reseau, "mono"));
        tr.appendChild(cellule(p.note || "-"));
        tr.appendChild(cellule(p.cree_par));
        const tdAct = document.createElement("td");
        if (estTechnicien) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "danger";
          btn.textContent = "Retirer";
          btn.addEventListener("click", () => {
            idASupprimer = p.id;
            supprReseau.textContent = p.reseau;
            supprCode.value = "";
            supprMsg.textContent = "";
            blocSuppr.hidden = false;
            blocSuppr.scrollIntoView({ behavior: "smooth", block: "nearest" });
          });
          tdAct.appendChild(btn);
        } else {
          tdAct.textContent = "-";
        }
        tr.appendChild(tdAct);
        corps.appendChild(tr);
      }
    }
    etatEl.textContent = liste.length + " adresse(s) protégée(s)";
  } catch (err) {
    etatEl.textContent = "Erreur : " + err.message;
  }
}

(async () => {
  const user = await verifierSession();
  if (!user) return;
  estTechnicien = user.role === "technicien";
  if (estTechnicien) blocAjout.hidden = false;
  chargerProtegees();
})();
