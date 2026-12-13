const corps = document.getElementById("corps");
const etatEl = document.getElementById("etat");
const blocDetail = document.getElementById("detail");
const btnRafraichir = document.getElementById("btn-rafraichir");

function paragraphe(libelle, texte) {
  const p = document.createElement("p");
  const fort = document.createElement("strong");
  fort.textContent = libelle + " ";
  p.appendChild(fort);
  p.appendChild(document.createTextNode(texte));
  return p;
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
  btnRafraichir.addEventListener("click", charger);
  charger();
  setInterval(charger, 5000);
})();
