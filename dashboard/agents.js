const corps = document.getElementById("corps-agents");
const etatEl = document.getElementById("etat");
const btnJeton = document.getElementById("btn-creer-jeton");
const btnZip = document.getElementById("btn-telecharger-zip");
const blocInstallateur = document.getElementById("bloc-installateur");
const blocNotif = document.getElementById("bloc-notifications");
const formNotif = document.getElementById("form-notifications");
const notifInfo = document.getElementById("notif-info");
const notifRetour = document.getElementById("notif-retour");
const blocJeton = document.getElementById("bloc-jeton");
const valeurJeton = document.getElementById("valeur-jeton");
const btnCopier = document.getElementById("btn-copier-jeton");
const blocBouclier = document.getElementById("bloc-bouclier");
const totpBouclier = document.getElementById("totp-bouclier");
const retourBouclier = document.getElementById("retour-bouclier");

let estTechnicien = false;
let peutGerer = false;

async function creerJeton() {
  const res = await fetch("/api/jetons-enrolement", {
    method: "POST",
    headers: { "X-CSRF-Token": CSRF_TOKEN },
  });
  if (!res.ok) {
    etatEl.textContent = "Impossible de créer le jeton.";
    return;
  }
  const data = await res.json();
  valeurJeton.textContent = "python agent\\agent.py --enroler " + data.jeton;
  btnCopier.textContent = "Copier";
  blocJeton.hidden = false;
}

btnCopier.addEventListener("click", async () => {
  if (!valeurJeton.textContent) return;
  await navigator.clipboard.writeText(valeurJeton.textContent).catch(() => {});
  btnCopier.textContent = "Copié !";
});

async function actionBouclier(agentId, action) {
  retourBouclier.textContent = "";
  const code = totpBouclier.value.trim();
  if (code.length !== 6) {
    retourBouclier.textContent = "Saisissez d'abord un code TOTP à 6 chiffres dans le panneau Bouclier Actif.";
    return;
  }
  const res = await fetch("/api/ordres/poste", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": CSRF_TOKEN },
    body: JSON.stringify({ agent_id: agentId, action, code }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    retourBouclier.textContent = "Erreur : " + (data.detail || res.status);
    return;
  }
  totpBouclier.value = "";
  retourBouclier.textContent = "Ordre « " + action + " » envoyé à " + agentId + ".";
  chargerAgents();
}

async function revoquerAgent(agentId) {
  const res = await fetch("/api/agents/" + encodeURIComponent(agentId) + "/revoquer", {
    method: "POST",
    headers: { "X-CSRF-Token": CSRF_TOKEN },
  });
  if (res.ok) chargerAgents();
}

async function chargerAgents() {
  try {
    const res = await fetch("/api/agents");
    if (res.status === 401) {
      window.location.href = "/connexion.html";
      return;
    }
    if (!res.ok) throw new Error("HTTP " + res.status);
    const agents = await res.json();
    corps.replaceChildren();

    if (!agents.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.className = "empty";
      td.textContent = "Aucun agent enrôlé pour l’instant.";
      tr.appendChild(td);
      corps.appendChild(tr);
    } else {
      for (const a of agents) {
        const tr = document.createElement("tr");
        tr.appendChild(cellule(a.agent_id, "mono"));
        tr.appendChild(cellule(a.nom));
        const tdEtat = document.createElement("td");
        const badge = document.createElement("span");
        badge.className = !a.actif ? "badge err" : a.en_quarantaine ? "badge warn" : "badge ok";
        badge.textContent = !a.actif ? "Révoqué" : a.en_quarantaine ? "Isolé (Quarantaine)" : "Actif";
        tdEtat.appendChild(badge);
        tr.appendChild(tdEtat);
        tr.appendChild(cellule(formaterDate(a.derniere_activite)));

        const tdAction = document.createElement("td");
        if (peutGerer && a.actif) {
          const btnQuar = document.createElement("button");
          btnQuar.type = "button";
          btnQuar.className = a.en_quarantaine ? "secondary" : "danger";
          btnQuar.textContent = a.en_quarantaine ? "Lever quarantaine" : "Isoler";
          btnQuar.addEventListener("click", () =>
            actionBouclier(a.agent_id, a.en_quarantaine ? "lever_isolation" : "isoler_poste")
          );
          tdAction.appendChild(btnQuar);

          const btnRest = document.createElement("button");
          btnRest.type = "button";
          btnRest.className = "secondary";
          btnRest.style.marginLeft = "6px";
          btnRest.textContent = "Restaurer coffre";
          btnRest.addEventListener("click", () => actionBouclier(a.agent_id, "restaurer_coffre"));
          tdAction.appendChild(btnRest);
        }
        if (estTechnicien && a.actif) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "danger";
          btn.style.marginLeft = "6px";
          btn.textContent = "Révoquer";
          btn.addEventListener("click", () => revoquerAgent(a.agent_id));
          tdAction.appendChild(btn);
        }
        if (!tdAction.childElementCount) {
          tdAction.textContent = "-";
        }
        tr.appendChild(tdAction);
        corps.appendChild(tr);
      }
    }
    etatEl.textContent = agents.length + " agent(s) — mis à jour à " + new Date().toLocaleTimeString("fr-FR");
  } catch (err) {
    etatEl.textContent = "Erreur : " + err.message;
  }
}

async function chargerNotifications() {
  const res = await fetch("/api/parametres/notifications");
  if (!res.ok) return;
  const p = await res.json();
  document.getElementById("notif-chats").value = p.telegram_chat_ids || "";
  document.getElementById("notif-intervalle").value = p.intervalle_secondes || 5;
  notifInfo.textContent = p.nom + " · Formule " + p.plan + " (quota " + p.quota_postes + " postes)" +
    (p.a_bot_token_perso ? " · Bot Telegram perso configuré" : " · Bot Telegram Orbit");
}

formNotif.addEventListener("submit", async (e) => {
  e.preventDefault();
  notifRetour.textContent = "";
  const tokenVal = document.getElementById("notif-token").value.trim();
  const payload = {
    telegram_chat_ids: document.getElementById("notif-chats").value.trim(),
    intervalle_secondes: Number(document.getElementById("notif-intervalle").value || 5),
    code: document.getElementById("notif-totp").value.trim(),
  };
  if (tokenVal) payload.telegram_bot_token = tokenVal;

  const res = await fetch("/api/parametres/notifications", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": CSRF_TOKEN },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    notifRetour.textContent = "Erreur : " + (data.detail || res.status);
    return;
  }
  document.getElementById("notif-totp").value = "";
  document.getElementById("notif-token").value = "";
  notifRetour.textContent = "Paramètres enregistrés.";
  chargerNotifications();
});

(async () => {
  const user = await verifierSession();
  if (!user) return;
  estTechnicien = user.role === "technicien" || user.role === "superadmin";
  peutGerer = estTechnicien || user.role === "gerant";
  if (peutGerer) {
    btnZip.hidden = false;
    blocInstallateur.hidden = false;
    blocBouclier.hidden = false;
    btnJeton.hidden = false;
    btnJeton.addEventListener("click", creerJeton);
    blocNotif.hidden = false;
    chargerNotifications();
  }
  chargerAgents();
  setInterval(chargerAgents, 5000);
})();
