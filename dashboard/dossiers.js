const corps = document.getElementById("corps-dossiers");
const etatEl = document.getElementById("etat");
const blocAjout = document.getElementById("bloc-ajout");
const blocTotp = document.getElementById("bloc-totp");
const formDossier = document.getElementById("form-dossier");
const selectAgent = document.getElementById("agent-id");
const retourAjout = document.getElementById("retour-ajout");
const retourAction = document.getElementById("retour-action");
const inputTotp = document.getElementById("totp-action");

let peutGerer = false;

async function chargerAgentsSelect() {
  const res = await fetch("/api/agents");
  if (!res.ok) return;
  const agents = await res.json();
  const courant = selectAgent.value;
  selectAgent.replaceChildren();
  const optTous = document.createElement("option");
  optTous.value = "";
  optTous.textContent = "Tous les postes";
  selectAgent.appendChild(optTous);
  for (const a of agents) {
    const opt = document.createElement("option");
    opt.value = a.agent_id;
    opt.textContent = a.nom + " (" + a.agent_id + ")";
    selectAgent.appendChild(opt);
  }
  selectAgent.value = courant;
}

async function actionDossier(url, payload) {
  retourAction.textContent = "";
  const code = inputTotp.value.trim();
  if (code.length !== 6) {
    retourAction.textContent = "Saisissez un code TOTP à 6 chiffres ci-dessus.";
    return;
  }
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": CSRF_TOKEN },
    body: JSON.stringify({ ...payload, code }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    retourAction.textContent = "Erreur : " + (data.detail || res.status);
    return;
  }
  inputTotp.value = "";
  retourAction.textContent = "Action enregistrée.";
  chargerDossiers();
}

async function chargerDossiers() {
  try {
    const res = await fetch("/api/dossiers-surveilles");
    if (!res.ok) throw new Error("HTTP " + res.status);
    const liste = await res.json();
    corps.replaceChildren();

    if (!liste.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 6;
      td.className = "empty";
      td.textContent = "Aucun dossier ou fichier personnalisé ajouté.";
      tr.appendChild(td);
      corps.appendChild(tr);
    } else {
      for (const d of liste) {
        const tr = document.createElement("tr");
        tr.appendChild(cellule(d.chemin, "mono"));
        tr.appendChild(cellule(d.libelle || "-"));
        tr.appendChild(cellule(d.agent_id || "Tous les postes", d.agent_id ? "mono" : ""));
        tr.appendChild(cellule(d.utilisateurs_autorises_texte || "Non restreint"));

        const tdEtat = document.createElement("td");
        const badge = document.createElement("span");
        badge.className = d.actif ? "badge ok" : "badge err";
        badge.textContent = d.actif ? "Actif" : "En pause";
        tdEtat.appendChild(badge);
        tr.appendChild(tdEtat);

        const tdAct = document.createElement("td");
        if (peutGerer) {
          const btnEtat = document.createElement("button");
          btnEtat.type = "button";
          btnEtat.className = "secondary";
          btnEtat.textContent = d.actif ? "Pause" : "Activer";
          btnEtat.addEventListener("click", () =>
            actionDossier("/api/dossiers-surveilles/" + d.id + "/etat", { actif: !d.actif })
          );
          tdAct.appendChild(btnEtat);

          const btnSup = document.createElement("button");
          btnSup.type = "button";
          btnSup.className = "danger";
          btnSup.style.marginLeft = "6px";
          btnSup.textContent = "Supprimer";
          btnSup.addEventListener("click", () =>
            actionDossier("/api/dossiers-surveilles/" + d.id + "/supprimer", {})
          );
          tdAct.appendChild(btnSup);
        } else {
          tdAct.textContent = "-";
        }
        tr.appendChild(tdAct);
        corps.appendChild(tr);
      }
    }
    etatEl.textContent = liste.length + " cible(s) surveillée(s) — mis à jour à " + new Date().toLocaleTimeString("fr-FR");
  } catch (err) {
    etatEl.textContent = "Erreur : " + err.message;
  }
}

formDossier.addEventListener("submit", async (e) => {
  e.preventDefault();
  retourAjout.textContent = "";
  const payload = {
    chemin: document.getElementById("chemin").value.trim(),
    libelle: document.getElementById("libelle").value.trim(),
    agent_id: selectAgent.value || null,
    utilisateurs_autorises: document.getElementById("utilisateurs").value.trim(),
  };
  const res = await fetch("/api/dossiers-surveilles", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": CSRF_TOKEN },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    retourAjout.textContent = "Erreur : " + (data.detail || res.status);
    return;
  }
  formDossier.reset();
  retourAjout.textContent = "Cible ajoutée (synchronisée avec les agents sous 30 s).";
  chargerDossiers();
});

document.getElementById("btn-rafraichir").addEventListener("click", chargerDossiers);

(async () => {
  const user = await verifierSession();
  if (!user) return;
  peutGerer = user.role === "gerant" || user.role === "technicien" || user.role === "superadmin";
  if (peutGerer) {
    blocAjout.hidden = false;
    blocTotp.hidden = false;
    chargerAgentsSelect();
  }
  chargerDossiers();
})();
