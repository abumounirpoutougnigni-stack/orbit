const etatEl = document.getElementById("etat");
const corpsOrgs = document.getElementById("corps-orgs");
const corpsActivite = document.getElementById("corps-activite");
const filtreOrg = document.getElementById("filtre-org");

const blocEdition = document.getElementById("bloc-edition");
const formEdition = document.getElementById("form-edition");
const editTitre = document.getElementById("edit-titre");
const editRetour = document.getElementById("edit-retour");

const blocDetails = document.getElementById("bloc-details");
const detailsTitre = document.getElementById("details-titre");
const detailsRetour = document.getElementById("details-retour");
const detailsTotp = document.getElementById("details-totp");
const corpsDetailsUsers = document.getElementById("corps-details-users");
const corpsDetailsAgents = document.getElementById("corps-details-agents");
const corpsDetailsDossiers = document.getElementById("corps-details-dossiers");

let orgEnEdition = null;
let orgEnDetails = null;
let toutesOrgs = [];

function ouvrirEdition(org) {
  orgEnEdition = org;
  editTitre.textContent = "Gérer : " + org.nom;
  document.getElementById("edit-plan").value = org.plan;
  document.getElementById("edit-quota").value = org.quota_postes;
  document.getElementById("edit-actif").value = org.actif ? "true" : "false";
  document.getElementById("edit-essai").value = "";
  document.getElementById("edit-abonnement").checked = !org.date_fin_essai;
  document.getElementById("edit-totp").value = "";
  editRetour.textContent = "";
  blocEdition.hidden = false;
}

document.getElementById("btn-annuler-edit").addEventListener("click", () => {
  blocEdition.hidden = true;
  orgEnEdition = null;
});

document.getElementById("btn-fermer-details").addEventListener("click", () => {
  blocDetails.hidden = true;
  orgEnDetails = null;
});

formEdition.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!orgEnEdition) return;
  const essaiVal = document.getElementById("edit-essai").value.trim();
  const payload = {
    plan: document.getElementById("edit-plan").value,
    quota_postes: Number(document.getElementById("edit-quota").value),
    actif: document.getElementById("edit-actif").value === "true",
    activer_abonnement: document.getElementById("edit-abonnement").checked,
    code: document.getElementById("edit-totp").value.trim(),
  };
  if (essaiVal) payload.prolonger_essai_jours = Number(essaiVal);

  const res = await fetch("/api/admin/organisations/" + encodeURIComponent(orgEnEdition.id), {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": CSRF_TOKEN },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    editRetour.textContent = "Erreur : " + (data.detail || res.status);
    return;
  }
  blocEdition.hidden = true;
  orgEnEdition = null;
  chargerTout();
});

document.getElementById("btn-supprimer-org").addEventListener("click", async () => {
  if (!orgEnEdition) return;
  const code = document.getElementById("edit-totp").value.trim();
  if (code.length !== 6) {
    editRetour.textContent = "Saisissez d'abord votre code TOTP à 6 chiffres pour supprimer.";
    return;
  }
  if (!window.confirm("Supprimer définitivement " + orgEnEdition.nom + " et toutes ses données ?")) return;
  const res = await fetch("/api/admin/organisations/" + encodeURIComponent(orgEnEdition.id) + "/supprimer", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": CSRF_TOKEN },
    body: JSON.stringify({ code }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    editRetour.textContent = "Erreur : " + (data.detail || res.status);
    return;
  }
  blocEdition.hidden = true;
  orgEnEdition = null;
  if (orgEnDetails === data.supprimee) {
    blocDetails.hidden = true;
    orgEnDetails = null;
  }
  chargerTout();
});

async function actionAdminDetails(url, payload) {
  const code = detailsTotp.value.trim();
  if (code.length !== 6) {
    detailsRetour.textContent = "Saisissez un code TOTP à 6 chiffres en haut du panneau.";
    return;
  }
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": CSRF_TOKEN },
    body: JSON.stringify({ ...payload, code }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    detailsRetour.textContent = "Erreur : " + (data.detail || res.status);
    return;
  }
  detailsTotp.value = "";
  detailsRetour.textContent = "Action appliquée.";
  if (orgEnDetails) ouvrirDetails(orgEnDetails);
  chargerTout();
}

async function ouvrirDetails(orgId) {
  orgEnDetails = orgId;
  detailsRetour.textContent = "";
  const res = await fetch("/api/admin/organisations/" + encodeURIComponent(orgId) + "/details");
  if (!res.ok) {
    detailsRetour.textContent = "Impossible de charger les détails.";
    return;
  }
  const d = await res.json();
  detailsTitre.textContent = "Détails : " + d.nom + " (" + d.plan + ")";

  corpsDetailsUsers.replaceChildren();
  for (const u of d.utilisateurs) {
    const tr = document.createElement("tr");
    tr.appendChild(cellule(u.nom, "mono"));
    tr.appendChild(cellule(u.role));
    const etatTxt = !u.actif ? "Suspendu" : u.verrouille ? "Verrouillé" : "Actif";
    tr.appendChild(cellule(etatTxt));

    const tdAct = document.createElement("td");
    const btnToggle = document.createElement("button");
    btnToggle.type = "button";
    btnToggle.className = u.actif ? "danger" : "secondary";
    btnToggle.textContent = u.actif ? "Suspendre" : "Réactiver";
    btnToggle.addEventListener("click", () =>
      actionAdminDetails("/api/admin/utilisateurs/" + u.id + "/etat", { actif: !u.actif })
    );
    tdAct.appendChild(btnToggle);
    if (u.verrouille) {
      const btnDeverr = document.createElement("button");
      btnDeverr.type = "button";
      btnDeverr.className = "secondary";
      btnDeverr.style.marginLeft = "6px";
      btnDeverr.textContent = "Déverrouiller";
      btnDeverr.addEventListener("click", () =>
        actionAdminDetails("/api/admin/utilisateurs/" + u.id + "/etat", { deverrouiller: true })
      );
      tdAct.appendChild(btnDeverr);
    }
    tr.appendChild(tdAct);
    corpsDetailsUsers.appendChild(tr);
  }

  corpsDetailsAgents.replaceChildren();
  if (!d.agents.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 5;
    td.className = "empty";
    td.textContent = "Aucun agent enregistré.";
    tr.appendChild(td);
    corpsDetailsAgents.appendChild(tr);
  } else {
    for (const a of d.agents) {
      const tr = document.createElement("tr");
      tr.appendChild(cellule(a.agent_id, "mono"));
      tr.appendChild(cellule(a.nom));
      tr.appendChild(cellule(formaterDate(a.derniere_activite)));
      tr.appendChild(cellule(a.actif ? "Actif" : "Révoqué"));
      const tdAct = document.createElement("td");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = a.actif ? "danger" : "secondary";
      btn.textContent = a.actif ? "Révoquer" : "Réactiver";
      btn.addEventListener("click", () =>
        actionAdminDetails("/api/admin/agents/" + encodeURIComponent(a.agent_id) + "/etat", { actif: !a.actif })
      );
      tdAct.appendChild(btn);
      tr.appendChild(tdAct);
      corpsDetailsAgents.appendChild(tr);
    }
  }

  corpsDetailsDossiers.replaceChildren();
  const dossiers = d.dossiers_surveilles || [];
  if (!dossiers.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 5;
    td.className = "empty";
    td.textContent = "Aucun dossier ou fichier personnalisé.";
    tr.appendChild(td);
    corpsDetailsDossiers.appendChild(tr);
  } else {
    for (const f of dossiers) {
      const tr = document.createElement("tr");
      tr.appendChild(cellule(f.chemin, "mono"));
      tr.appendChild(cellule(f.libelle || "-"));
      tr.appendChild(cellule(f.agent_id || "Tous"));
      tr.appendChild(cellule(f.utilisateurs_autorises || "Non restreint"));
      tr.appendChild(cellule(f.actif ? "Actif" : "En pause"));
      corpsDetailsDossiers.appendChild(tr);
    }
  }
  blocDetails.hidden = false;
}

function afficherOrgs() {
  const terme = (filtreOrg.value || "").trim().toLowerCase();
  const filtrees = toutesOrgs.filter(
    (o) => !terme || o.nom.toLowerCase().includes(terme) || o.plan.toLowerCase().includes(terme)
  );
  corpsOrgs.replaceChildren();
  if (!filtrees.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 8;
    td.className = "empty";
    td.textContent = "Aucune entreprise inscrite.";
    tr.appendChild(td);
    corpsOrgs.appendChild(tr);
    return;
  }
  for (const o of filtrees) {
    const tr = document.createElement("tr");
    tr.appendChild(cellule(o.nom));
    tr.appendChild(cellule(o.plan));
    tr.appendChild(cellule(o.nb_agents_actifs + " / " + o.quota_postes));
    tr.appendChild(cellule(o.nb_alertes_ouvertes + " / " + o.nb_evenements));
    tr.appendChild(cellule(o.telegram_configure ? "Configuré" : "Non"));
    const essaiTxt = !o.date_fin_essai
      ? "Abonnement actif"
      : o.essai_expire
      ? "Expiré"
      : formaterDate(o.date_fin_essai);
    tr.appendChild(cellule(essaiTxt));

    const tdStatut = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = o.actif && !o.essai_expire ? "badge ok" : "badge err";
    badge.textContent = !o.actif ? "Suspendue" : o.essai_expire ? "Expirée" : "Active";
    tdStatut.appendChild(badge);
    tr.appendChild(tdStatut);

    const tdAct = document.createElement("td");
    const btnDetails = document.createElement("button");
    btnDetails.type = "button";
    btnDetails.className = "secondary";
    btnDetails.textContent = "Détails";
    btnDetails.addEventListener("click", () => ouvrirDetails(o.id));
    tdAct.appendChild(btnDetails);

    const btnGerer = document.createElement("button");
    btnGerer.type = "button";
    btnGerer.style.marginLeft = "6px";
    btnGerer.textContent = "Gérer";
    btnGerer.addEventListener("click", () => ouvrirEdition(o));
    tdAct.appendChild(btnGerer);

    tr.appendChild(tdAct);
    corpsOrgs.appendChild(tr);
  }
}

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

    toutesOrgs = data.organisations;
    afficherOrgs();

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

filtreOrg.addEventListener("input", afficherOrgs);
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
