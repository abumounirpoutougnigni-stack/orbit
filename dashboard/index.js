const corps = document.getElementById("corps-tableau");
const etatEl = document.getElementById("etat-serveur");
const resumeEl = document.getElementById("resume");
const btn = document.getElementById("btn-rafraichir");

function calculerDelai(horodatage, recuLe) {
  if (!horodatage || !recuLe) return "-";
  const t1 = Date.parse(horodatage);
  const t2 = Date.parse(recuLe);
  if (Number.isNaN(t1) || Number.isNaN(t2)) return "-";
  const sec = Math.max(0, (t2 - t1) / 1000);
  return sec.toFixed(1) + " s";
}

async function verifierSante() {
  try {
    const res = await fetch("/sante");
    if (!res.ok) throw new Error("HTTP " + res.status);
    const data = await res.json();
    etatEl.textContent = data.etat === "ok" ? "Serveur OK" : "Serveur dégradé";
    etatEl.className = data.etat === "ok" ? "badge ok" : "badge err";
  } catch {
    etatEl.textContent = "Serveur hors ligne";
    etatEl.className = "badge err";
  }
}

async function chargerEvenements() {
  try {
    const res = await fetch("/evenements?limite=50");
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
      td.colSpan = 9;
      td.className = "empty";
      td.textContent = "Aucun événement enregistré pour l’instant.";
      tr.appendChild(td);
      corps.appendChild(tr);
      resumeEl.textContent = "0 événement affiché";
      return;
    }

    for (const ev of liste) {
      const c = ev.champs || {};
      const tr = document.createElement("tr");
      tr.appendChild(cellule(formaterDate(ev.horodatage)));
      tr.appendChild(cellule(formaterDate(ev.recu_le)));
      tr.appendChild(cellule(calculerDelai(ev.horodatage, ev.recu_le), "mono"));
      tr.appendChild(cellule(c.machine || ev.agent_id, "mono"));
      tr.appendChild(cellule(ev.code, "mono"));
      tr.appendChild(cellule(c.compte));
      tr.appendChild(cellule(c.type_connexion, "mono"));
      tr.appendChild(cellule(c.ip_source, "mono"));
      tr.appendChild(cellule(c.sous_statut, "mono"));
      corps.appendChild(tr);
    }

    resumeEl.textContent = liste.length + " dernier(s) événement(s) — mis à jour à " + new Date().toLocaleTimeString("fr-FR");
  } catch {
    resumeEl.textContent = "Erreur lors du chargement des événements.";
  }
}

async function toutRafraichir() {
  await Promise.all([verifierSante(), chargerEvenements()]);
}

(async () => {
  const user = await verifierSession();
  if (!user) return;
  btn.addEventListener("click", toutRafraichir);
  toutRafraichir();
  setInterval(toutRafraichir, 5000);
})();
