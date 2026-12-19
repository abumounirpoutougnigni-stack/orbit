const etatEl = document.getElementById("etat");
const corpsOrgs = document.getElementById("corps-orgs");
const corpsActivite = document.getElementById("corps-activite");
const blocEdition = document.getElementById("bloc-edition");
const formEdition = document.getElementById("form-edition");
const editTitre = document.getElementById("edit-titre");
const editRetour = document.getElementById("edit-retour");

let orgEnEdition = null;

function ouvrirEdition(org) {
  orgEnEdition = org;
  editTitre.textContent = "Modifier : " + org.nom;
  document.getElementById("edit-plan").value = org.plan;
  document.getElementById("edit-quota").value = org.quota_postes;
  document.getElementById("edit-actif").value = org.actif ? "true" : "false";
  document.getElementById("edit-essai").value = "";
  document.getElementById("edit-totp").value = "";
  editRetour.textContent = "";
  blocEdition.hidden = false;
}

document.getElementById("btn-annuler-edit").addEventListener("click", () => {
  blocEdition.hidden = true;
  orgEnEdition = null;
});

formEdition.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!orgEnEdition) return;
  const essaiVal = document.getElementById("edit-essai").value.trim();
  const payload = {
    plan: document.getElementById("edit-plan").value,
    quota_postes: Number(document.getElementById("edit-quota").value),
    actif: document.getElementById("edit-actif").value === "true",
    code: document.getElementById("edit-totp").value.trim(),
  };
  if (essaiVal) payload.prolonger_essai_jours = Number(essaiVal);

  const res = await fetch("/api/admin/organisations/" + encodeURIComponent(orgEnEdition.id), {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": CSRF_TOKEN },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    editRetour.textContent = "Erreur : " + (data.detail || res.status);
    return;
  }
  blocEdition.hidden = true;
  orgEnEdition = null;
  chargerTout();
});

async function chargerTout() {
  try {
    const [resApercu, resAct] = await Promise.all([
      fetch("/api/admin/apercu"),
      fetch("/api/admin/activite?limite=30"),
    ]);
    if (resApercu.status === 403) {
      etatEl.textContent = "Accès réservé au superadmin.";
      return;
    }
    if (!resApercu.ok) throw new Error("HTTP " + resApercu.status);
    const data = await resApercu.json();

    document.getElementById("kpi-orgs").textContent =
      data.totaux.organisations_actives + " / " + data.totaux.organisations;
    document.getElementById("kpi-agents").textContent = data.totaux.agents_actifs;
    document.getElementById("kpi-alertes").textContent = data.totaux.alertes_ouvertes;
    document.getElementById("kpi-evenements").textContent = data.totaux.evenements;

    corpsOrgs.replaceChildren();
    for (const o of data.organisations) {
      const tr = document.createElement("tr");
      tr.appendChild(cellule(o.nom));
      tr.appendChild(cellule(o.plan));
      tr.appendChild(cellule(o.nb_agents_actifs + " / " + o.quota_postes));
      tr.appendChild(cellule(String(o.nb_alertes_ouvertes)));
      tr.appendChild(cellule(o.telegram_configure ? "Configuré" : "Non configuré"));
      tr.appendChild(cellule(formaterDate(o.date_fin_essai)));

      const tdStatut = document.createElement("td");
      const badge = document.createElement("span");
      badge.className = o.actif ? "badge ok" : "badge err";
      badge.textContent = o.actif ? "Active" : "Suspendue";
      tdStatut.appendChild(badge);
      tr.appendChild(tdStatut);

      const tdAct = document.createElement("td");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "secondary";
      btn.textContent = "Gérer";
      btn.addEventListener("click", () => ouvrirEdition(o));
      tdAct.appendChild(btn);
      tr.appendChild(tdAct);
      corpsOrgs.appendChild(tr);
    }

    if (resAct.ok) {
      const activite = await resAct.json();
      corpsActivite.replaceChildren();
      for (const a of activite) {
        const tr = document.createElement("tr");
        tr.appendChild(cellule(formaterDate(a.horodatage)));
        tr.appendChild(cellule(a.organisation_nom));
        tr.appendChild(cellule(a.acteur));
        tr.appendChild(cellule(a.action, "mono"));
        tr.appendChild(cellule(a.cible || "-", "mono"));
        corpsActivite.appendChild(tr);
      }
    }

    etatEl.textContent = "Plateforme supervisée — mis à jour à " + new Date().toLocaleTimeString("fr-FR");
  } catch (err) {
    etatEl.textContent = "Erreur : " + err.message;
  }
}

document.getElementById("btn-rafraichir").addEventListener("click", chargerTout);

(async () => {
  const user = await verifierSession();
  if (!user) return;
  if (user.role !== "superadmin") {
    etatEl.textContent = "Accès réservé au superadmin (votre rôle : " + user.role + ").";
    return;
  }
  chargerTout();
  setInterval(chargerTout, 10000);
})();
