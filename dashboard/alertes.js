const corps = document.getElementById("corps");
const etatEl = document.getElementById("etat");
const blocDetail = document.getElementById("detail");
const btnRafraichir = document.getElementById("btn-rafraichir");
const filtresBar = document.getElementById("filtres");
const rechercheInput = document.getElementById("recherche-alerte");

const kpiOuvertes = document.getElementById("kpi-ouvertes");
const kpiCritiques = document.getElementById("kpi-critiques");
const kpiBlocages = document.getElementById("kpi-blocages");
const kpiAgents = document.getElementById("kpi-agents");

let utilisateurRole = "lecture";
let filtreActif = "toutes";
let rechercheTexte = "";
let toutesAlertes = [];
let alerteSelectionnee = null;

const LIBELLES_STATUT = {
  nouvelle: "Nouvelle",
  vue: "Vue",
  en_cours: "En cours",
  resolue: "Résolue",
  faux_positif: "Faux positif",
};

const LIBELLES_ORDRE = {
  en_attente: "Ordre envoyé — en attente de l’agent…",
  remis: "Ordre reçu par l’agent — application au pare-feu…",
  execute: "Adresse bloquée dans le pare-feu Windows.",
  echec: "Le pare-feu a refusé la règle.",
  refuse: "L’agent a refusé l’ordre (sécurité).",
  expire: "L’agent n’a pas répondu à temps.",
  termine: "Blocage terminé.",
};

function creerCarteExplication(libelle, texte) {
  const box = document.createElement("div");
  box.className = "explain-box";
  const lbl = document.createElement("div");
  lbl.className = "explain-label";
  lbl.textContent = libelle;
  const p = document.createElement("p");
  p.className = "explain-text";
  p.textContent = texte;
  box.appendChild(lbl);
  box.appendChild(p);
  return box;
}

async function suivreOrdre(ordreId, msgEl) {
  const finaux = ["execute", "echec", "refuse", "expire", "termine"];
  for (let essai = 0; essai < 25; essai++) {
    const res = await fetch("/api/ordres/" + encodeURIComponent(ordreId));
    if (res.ok) {
      const ordre = await res.json();
      msgEl.textContent = LIBELLES_ORDRE[ordre.statut] || ordre.statut;
      if (ordre.statut === "execute") msgEl.className = "success-msg";
      else if (ordre.statut === "echec" || ordre.statut === "refuse") msgEl.className = "error-msg";
      if (finaux.includes(ordre.statut)) {
        charger();
        return;
      }
    }
    await new Promise((r) => setTimeout(r, 2000));
  }
}

function construireBlocage(alerte) {
  const ip = alerte.parametres && alerte.parametres.ip_source;
  if (!ip || utilisateurRole === "lecture") return null;

  const panel = document.createElement("div");
  panel.className = "block-panel";

  const titre = document.createElement("h3");
  titre.textContent = "Réponse rapide : bloquer l’adresse " + ip;
  panel.appendChild(titre);

  const info = document.createElement("p");
  info.className = "meta";
  info.textContent = "Saisissez un nouveau code TOTP (différent de celui utilisé à la connexion).";
  panel.appendChild(info);

  const form = document.createElement("form");
  form.className = "inline-form";

  const fDuree = document.createElement("div");
  fDuree.className = "field";
  const lblDuree = document.createElement("label");
  lblDuree.textContent = "Durée du blocage";
  const sel = document.createElement("select");
  for (const [val, txt] of [
    [5, "5 minutes"],
    [15, "15 minutes"],
    [60, "1 heure"],
    [1440, "24 heures"],
  ]) {
    const opt = document.createElement("option");
    opt.value = String(val);
    opt.textContent = txt;
    if (val === 15) opt.selected = true;
    sel.appendChild(opt);
  }
  fDuree.appendChild(lblDuree);
  fDuree.appendChild(sel);

  const fCode = document.createElement("div");
  fCode.className = "field";
  const lblCode = document.createElement("label");
  lblCode.textContent = "Nouveau code TOTP (6 chiffres)";
  const inpCode = document.createElement("input");
  inpCode.type = "text";
  inpCode.maxLength = 6;
  inpCode.required = true;
  inpCode.placeholder = "123456";
  fCode.appendChild(lblCode);
  fCode.appendChild(inpCode);

  const btn = document.createElement("button");
  btn.type = "submit";
  btn.textContent = "Bloquer cette adresse";

  form.appendChild(fDuree);
  form.appendChild(fCode);
  form.appendChild(btn);

  const msg = document.createElement("div");
  msg.className = "meta";

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    msg.className = "meta";
    msg.textContent = "Validation de l’ordre...";
    const res = await fetch("/api/ordres/blocage", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": CSRF_TOKEN,
      },
      body: JSON.stringify({
        alerte_id: alerte.id,
        ip: ip,
        duree_minutes: Number(sel.value),
        code: inpCode.value.trim(),
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok) {
      msg.className = "success-msg";
      msg.textContent = LIBELLES_ORDRE.en_attente;
      inpCode.value = "";
      suivreOrdre(data.ordre_id, msg);
    } else {
      msg.className = "error-msg";
      msg.textContent = data.detail || "Refusé.";
    }
  });

  panel.appendChild(form);
  panel.appendChild(msg);
  return panel;
}

async function changerStatut(alerteId, statut) {
  const res = await fetch("/alertes/" + alerteId + "/statut", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": CSRF_TOKEN,
    },
    body: JSON.stringify({ statut }),
  });
  if (res.ok) {
    await charger();
    await ouvrir(alerteId);
  }
}

async function ouvrir(id) {
  alerteSelectionnee = id;
  afficherTableau();
  const res = await fetch("/alertes/" + id);
  if (res.status === 401) {
    window.location.href = "/connexion.html";
    return;
  }
  if (!res.ok) {
    blocDetail.hidden = false;
    blocDetail.textContent = "Alerte introuvable.";
    return;
  }
  const a = await res.json();
  blocDetail.replaceChildren();

  const header = document.createElement("div");
  header.className = "detail-header";

  const left = document.createElement("div");
  const titre = document.createElement("h2");
  titre.textContent = a.rendu.titre;
  left.appendChild(titre);

  const badges = document.createElement("div");
  badges.className = "detail-badges";
  const pGrav = document.createElement("span");
  pGrav.className = "pill pill-" + a.gravite;
  pGrav.textContent = a.gravite;
  const pStat = document.createElement("span");
  pStat.className = "pill statut-" + a.statut;
  pStat.textContent = LIBELLES_STATUT[a.statut] || a.statut;
  const pMach = document.createElement("span");
  pMach.className = "badge mono";
  pMach.textContent = a.parametres.machine || a.agent_id;
  const pDate = document.createElement("span");
  pDate.className = "meta";
  pDate.textContent = formaterDate(a.creee_le);
  badges.append(pGrav, pStat, pMach, pDate);
  left.appendChild(badges);

  const fermer = document.createElement("button");
  fermer.type = "button";
  fermer.className = "secondary";
  fermer.textContent = "Fermer";
  fermer.addEventListener("click", () => {
    blocDetail.hidden = true;
    alerteSelectionnee = null;
    afficherTableau();
  });

  header.appendChild(left);
  header.appendChild(fermer);
  blocDetail.appendChild(header);

  const grid = document.createElement("div");
  grid.className = "explain-grid";
  grid.appendChild(creerCarteExplication("Que s'est-il passé ?", a.rendu.message));
  grid.appendChild(creerCarteExplication("Pourquoi c'est important", a.rendu.explication));
  grid.appendChild(creerCarteExplication("Que faire", a.rendu.conseil));
  blocDetail.appendChild(grid);

  const blocage = construireBlocage(a);
  if (blocage) blocDetail.appendChild(blocage);

  if (utilisateurRole !== "lecture") {
    const actions = document.createElement("div");
    actions.className = "status-actions";
    const lbl = document.createElement("span");
    lbl.className = "meta";
    lbl.textContent = "Classer cet incident :";
    actions.appendChild(lbl);
    for (const [val, txt] of [
      ["vue", "Marquer vue"],
      ["resolue", "Marquer résolue"],
      ["faux_positif", "Faux positif"],
    ]) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "secondary";
      btn.textContent = txt;
      btn.addEventListener("click", () => changerStatut(a.id, val));
      actions.appendChild(btn);
    }
    blocDetail.appendChild(actions);
  }

  const blocCom = await construireCommentaires(a.id);
  blocDetail.appendChild(blocCom);

  const details = document.createElement("details");
  const resume = document.createElement("summary");
  resume.textContent = "Détails techniques (" + a.evenements.length + " événements liés)";
  details.appendChild(resume);
  for (const e of a.evenements) {
    const pre = document.createElement("pre");
    pre.textContent = formaterDate(e.horodatage) + "  " + JSON.stringify(e.champs);
    details.appendChild(pre);
  }
  blocDetail.appendChild(details);
  blocDetail.hidden = false;
  blocDetail.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function construireCommentaires(alerteId) {
  const wrap = document.createElement("div");
  wrap.className = "status-actions";
  const titre = document.createElement("h3");
  titre.textContent = "Commentaires";
  wrap.appendChild(titre);

  const listeEl = document.createElement("div");
  listeEl.className = "meta";
  const res = await fetch("/api/alertes/" + alerteId + "/commentaires");
  if (res.ok) {
    const coms = await res.json();
    if (!coms.length) {
      listeEl.textContent = "Aucun commentaire pour cet incident.";
    } else {
      for (const c of coms) {
        const p = document.createElement("p");
        p.textContent = "[" + formaterDate(c.cree_le) + "] " + c.auteur + " : " + c.texte;
        listeEl.appendChild(p);
      }
    }
  }
  wrap.appendChild(listeEl);

  if (utilisateurRole !== "lecture") {
    const form = document.createElement("form");
    form.className = "inline-form";
    const f = document.createElement("div");
    f.className = "field";
    const inp = document.createElement("input");
    inp.type = "text";
    inp.maxLength = 500;
    inp.required = true;
    inp.placeholder = "Ajouter un commentaire (ex: employé vérifié)...";
    f.appendChild(inp);
    const btn = document.createElement("button");
    btn.type = "submit";
    btn.className = "secondary";
    btn.textContent = "Commenter";
    form.append(f, btn);
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const r = await fetch("/api/alertes/" + alerteId + "/commentaires", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": CSRF_TOKEN },
        body: JSON.stringify({ texte: inp.value.trim() }),
      });
      if (r.ok) ouvrir(alerteId);
    });
    wrap.appendChild(form);
  }
  return wrap;
}

function filtrerListe(liste) {
  let res = liste;
  if (filtreActif === "critiques") {
    res = res.filter((a) => a.gravite === "critique" || a.gravite === "haute");
  } else if (filtreActif !== "toutes") {
    res = res.filter((a) => a.statut === filtreActif);
  }
  if (rechercheTexte) {
    const q = rechercheTexte.toLowerCase();
    res = res.filter((a) => {
      const mach = (a.parametres.machine || a.agent_id || "").toLowerCase();
      const ip = (a.parametres.ip_source || "").toLowerCase();
      const titre = (a.rendu.titre || "").toLowerCase();
      return mach.includes(q) || ip.includes(q) || titre.includes(q);
    });
  }
  return res;
}

function mettreAJourCompteursFiltres() {
  const comptes = {
    toutes: toutesAlertes.length,
    nouvelle: toutesAlertes.filter((a) => a.statut === "nouvelle").length,
    en_cours: toutesAlertes.filter((a) => a.statut === "en_cours").length,
    critiques: toutesAlertes.filter((a) => a.gravite === "critique" || a.gravite === "haute").length,
    resolue: toutesAlertes.filter((a) => a.statut === "resolue").length,
  };
  const labels = {
    toutes: "Toutes",
    nouvelle: "Nouvelles",
    en_cours: "En cours",
    critiques: "Critiques / Hautes",
    resolue: "Résolues",
  };
  for (const btn of filtresBar.querySelectorAll(".filter-btn")) {
    const cle = btn.dataset.filtre;
    btn.textContent = labels[cle] + " (" + (comptes[cle] ?? 0) + ")";
  }
}

function afficherTableau() {
  mettreAJourCompteursFiltres();
  const filtrees = filtrerListe(toutesAlertes);
  corps.replaceChildren();
  if (!filtrees.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 5;
    td.className = "empty";
    td.textContent = "Aucune alerte ne correspond à ce filtre.";
    tr.appendChild(td);
    corps.appendChild(tr);
  } else {
    for (const a of filtrees) {
      const tr = document.createElement("tr");
      tr.className = a.id === alerteSelectionnee ? "clickable row-selected" : "clickable";
      tr.addEventListener("click", () => ouvrir(a.id));
      tr.appendChild(cellule(formaterDate(a.creee_le)));

      const tdGrav = document.createElement("td");
      const pill = document.createElement("span");
      pill.className = "pill pill-" + a.gravite;
      pill.textContent = a.gravite;
      tdGrav.appendChild(pill);
      tr.appendChild(tdGrav);

      const tdStat = document.createElement("td");
      const pillStat = document.createElement("span");
      pillStat.className = "pill statut-" + a.statut;
      pillStat.textContent = LIBELLES_STATUT[a.statut] || a.statut;
      tdStat.appendChild(pillStat);
      tr.appendChild(tdStat);

      tr.appendChild(cellule(a.rendu.titre));
      tr.appendChild(cellule(a.parametres.machine || a.agent_id, "mono"));
      corps.appendChild(tr);
    }
  }
  etatEl.textContent = filtrees.length + " alerte(s) affichée(s) — dernière mise à jour à " + new Date().toLocaleTimeString("fr-FR");
}

async function charger() {
  try {
    const [resAlertes, resOrdres, resAgents] = await Promise.all([
      fetch("/alertes?limite=100"),
      fetch("/api/ordres?limite=50"),
      fetch("/api/agents"),
    ]);
    if (resAlertes.status === 401) {
      window.location.href = "/connexion.html";
      return;
    }
    if (!resAlertes.ok) throw new Error("HTTP " + resAlertes.status);
    toutesAlertes = await resAlertes.json();

    const ouvertes = toutesAlertes.filter((a) => a.statut === "nouvelle" || a.statut === "en_cours");
    const critiques = ouvertes.filter((a) => a.gravite === "critique" || a.gravite === "haute");
    kpiOuvertes.textContent = String(ouvertes.length);
    kpiCritiques.textContent = String(critiques.length);

    if (resOrdres.ok) {
      const ordres = await resOrdres.json();
      kpiBlocages.textContent = String(ordres.filter((o) => o.action === "bloquer_ip" && o.statut === "execute").length);
    }
    if (resAgents.ok) {
      const agents = await resAgents.json();
      kpiAgents.textContent = String(agents.filter((ag) => ag.actif).length);
    }

    afficherTableau();
  } catch (err) {
    etatEl.textContent = "Impossible de joindre le serveur : " + err.message;
  }
}

filtresBar.addEventListener("click", (e) => {
  const btn = e.target.closest(".filter-btn");
  if (!btn) return;
  for (const b of filtresBar.querySelectorAll(".filter-btn")) b.classList.remove("active");
  btn.classList.add("active");
  filtreActif = btn.dataset.filtre;
  afficherTableau();
});

rechercheInput.addEventListener("input", () => {
  rechercheTexte = rechercheInput.value.trim();
  afficherTableau();
});

(async () => {
  const user = await verifierSession();
  if (!user) return;
  utilisateurRole = user.role;
  btnRafraichir.addEventListener("click", charger);
  charger();
  setInterval(charger, 5000);
})();
