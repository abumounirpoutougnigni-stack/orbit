const corps = document.getElementById("corps");
const etatEl = document.getElementById("etat");
const blocDetail = document.getElementById("detail");
const btnRafraichir = document.getElementById("btn-rafraichir");
let utilisateurRole = "lecture";

function paragraphe(libelle, texte) {
  const p = document.createElement("p");
  const fort = document.createElement("strong");
  fort.textContent = libelle + " ";
  p.appendChild(fort);
  p.appendChild(document.createTextNode(texte));
  return p;
}

function construireBlocage(alerte) {
  const ip = alerte.parametres && alerte.parametres.ip_source;
  if (!ip || utilisateurRole === "lecture") return null;

  const panel = document.createElement("div");
  panel.className = "block-panel";

  const titre = document.createElement("strong");
  titre.textContent = "Bloquer l’adresse observée : " + ip;
  panel.appendChild(titre);

  const form = document.createElement("form");
  form.className = "inline-form";

  const fDuree = document.createElement("div");
  fDuree.className = "field";
  const lblDuree = document.createElement("label");
  lblDuree.textContent = "Durée";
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
    msg.textContent = "Envoi de l’ordre...";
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
      msg.textContent = "Ordre créé (" + data.ordre_id + ") — en attente de l’agent.";
      inpCode.value = "";
    } else {
      msg.className = "error-msg";
      msg.textContent = data.detail || "Refusé.";
    }
  });

  panel.appendChild(form);
  panel.appendChild(msg);
  return panel;
}

async function ouvrir(id) {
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

  const titre = document.createElement("h2");
  titre.textContent = a.rendu.titre;
  blocDetail.appendChild(titre);
  blocDetail.appendChild(paragraphe("Que s'est-il passé ?", a.rendu.message));
  blocDetail.appendChild(paragraphe("Pourquoi c'est important :", a.rendu.explication));
  blocDetail.appendChild(paragraphe("Que faire :", a.rendu.conseil));

  const blocage = construireBlocage(a);
  if (blocage) blocDetail.appendChild(blocage);

  const details = document.createElement("details");
  const resume = document.createElement("summary");
  resume.textContent = "Détails techniques (" + a.evenements.length + " événements)";
  details.appendChild(resume);
  for (const e of a.evenements) {
    const pre = document.createElement("pre");
    pre.textContent = formaterDate(e.horodatage) + "  " + JSON.stringify(e.champs);
    details.appendChild(pre);
  }
  blocDetail.appendChild(details);
  blocDetail.hidden = false;
}

async function charger() {
  try {
    const res = await fetch("/alertes?limite=50");
    if (res.status === 401) {
      window.location.href = "/connexion.html";
      return;
    }
    if (!res.ok) throw new Error("HTTP " + res.status);
    const alertes = await res.json();
    corps.replaceChildren();
    if (!alertes.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 4;
      td.className = "empty";
      td.textContent = "Aucune alerte détectée.";
      tr.appendChild(td);
      corps.appendChild(tr);
    } else {
      for (const a of alertes) {
        const tr = document.createElement("tr");
        tr.className = "clickable";
        tr.addEventListener("click", () => ouvrir(a.id));
        tr.appendChild(cellule(formaterDate(a.creee_le)));
        const tdGrav = document.createElement("td");
        const pill = document.createElement("span");
        pill.className = "pill pill-" + a.gravite;
        pill.textContent = a.gravite;
        tdGrav.appendChild(pill);
        tr.appendChild(tdGrav);
        tr.appendChild(cellule(a.rendu.titre));
        tr.appendChild(cellule(a.parametres.machine || a.agent_id, "mono"));
        corps.appendChild(tr);
      }
    }
    etatEl.textContent = alertes.length + " alerte(s) — mis à jour à " + new Date().toLocaleTimeString("fr-FR");
  } catch (err) {
    etatEl.textContent = "Impossible de joindre le serveur : " + err.message;
  }
}

(async () => {
  const user = await verifierSession();
  if (!user) return;
  utilisateurRole = user.role;
  btnRafraichir.addEventListener("click", charger);
  charger();
  setInterval(charger, 5000);
})();
