const corps = document.getElementById("corps-ordres");
const etatEl = document.getElementById("etat");
const btnRafraichir = document.getElementById("btn-rafraichir");
const filtresBar = document.getElementById("filtres-blocages");
const blocLever = document.getElementById("bloc-lever");
const leverIp = document.getElementById("lever-ip");
const formLever = document.getElementById("form-lever");
const leverCode = document.getElementById("lever-code");
const leverMsg = document.getElementById("lever-msg");
const btnAnnulerLever = document.getElementById("btn-annuler-lever");

let utilisateurRole = "lecture";
let ordreCible = null;
let tousOrdres = [];
let filtreActif = "tous";

const LIBELLES = {
  en_attente: "En attente",
  remis: "Remis à l’agent",
  execute: "Actif / Exécuté",
  echec: "Échec",
  refuse: "Refusé",
  expire: "Expiré",
  termine: "Terminé",
};

function badgeStatut(statut) {
  const span = document.createElement("span");
  span.className = "badge";
  if (statut === "execute") span.className = "badge ok";
  else if (statut === "echec" || statut === "refuse") span.className = "badge err";
  else if (statut === "en_attente" || statut === "remis") span.className = "badge warn";
  span.textContent = LIBELLES[statut] || statut;
  return span;
}

function ouvrirLevee(ordre) {
  ordreCible = ordre.id;
  leverIp.textContent = ordre.ip + " (" + ordre.agent_id + ")";
  leverCode.value = "";
  leverMsg.textContent = "";
  leverMsg.className = "meta";
  blocLever.hidden = false;
  blocLever.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

formLever.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!ordreCible) return;
  const res = await fetch("/api/ordres/" + encodeURIComponent(ordreCible) + "/lever", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": CSRF_TOKEN,
    },
    body: JSON.stringify({ code: leverCode.value.trim() }),
  });
  const data = await res.json().catch(() => ({}));
  if (res.ok) {
    leverMsg.className = "success-msg";
    leverMsg.textContent = "Ordre de levée créé (" + data.ordre_id + ").";
    leverCode.value = "";
    chargerOrdres();
  } else {
    leverMsg.className = "error-msg";
    leverMsg.textContent = data.detail || "Refusé.";
  }
});

btnAnnulerLever.addEventListener("click", () => {
  blocLever.hidden = true;
  ordreCible = null;
});

function afficherOrdres() {
  const liste =
    filtreActif === "actifs"
      ? tousOrdres.filter((o) => o.action === "bloquer_ip" && o.statut === "execute")
      : tousOrdres;

  corps.replaceChildren();
  if (!liste.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 9;
    td.className = "empty";
    td.textContent = "Aucun ordre correspondant.";
    tr.appendChild(td);
    corps.appendChild(tr);
  } else {
    for (const o of liste) {
      const tr = document.createElement("tr");
      tr.appendChild(cellule(formaterDate(o.cree_le)));
      tr.appendChild(cellule(o.agent_id, "mono"));
      tr.appendChild(cellule(o.action, "mono"));
      tr.appendChild(cellule(o.ip, "mono"));
      tr.appendChild(cellule(o.action === "bloquer_ip" ? o.duree_minutes + " min" : "-"));
      tr.appendChild(cellule(o.bloque_jusqua ? formaterDate(o.bloque_jusqua) : "-"));
      const tdStat = document.createElement("td");
      tdStat.appendChild(badgeStatut(o.statut));
      tr.appendChild(tdStat);
      tr.appendChild(cellule(o.resultat || "-"));

      const tdAct = document.createElement("td");
      if (utilisateurRole !== "lecture" && o.action === "bloquer_ip" && o.statut === "execute") {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "secondary";
        btn.textContent = "Lever";
        btn.addEventListener("click", () => ouvrirLevee(o));
        tdAct.appendChild(btn);
      } else {
        tdAct.textContent = "-";
      }
      tr.appendChild(tdAct);
      corps.appendChild(tr);
    }
  }
  etatEl.textContent = liste.length + " ordre(s) — mis à jour à " + new Date().toLocaleTimeString("fr-FR");
}

async function chargerOrdres() {
  try {
    const res = await fetch("/api/ordres?limite=50");
    if (res.status === 401) {
      window.location.href = "/connexion.html";
      return;
    }
    if (!res.ok) throw new Error("HTTP " + res.status);
    tousOrdres = await res.json();
    afficherOrdres();
  } catch (err) {
    etatEl.textContent = "Erreur : " + err.message;
  }
}

filtresBar.addEventListener("click", (e) => {
  const btn = e.target.closest(".filter-btn");
  if (!btn) return;
  for (const b of filtresBar.querySelectorAll(".filter-btn")) b.classList.remove("active");
  btn.classList.add("active");
  filtreActif = btn.dataset.filtre;
  afficherOrdres();
});

(async () => {
  const user = await verifierSession();
  if (!user) return;
  utilisateurRole = user.role;
  btnRafraichir.addEventListener("click", chargerOrdres);
  chargerOrdres();
  setInterval(chargerOrdres, 5000);
})();
