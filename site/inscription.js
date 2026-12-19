const form = document.getElementById("form-inscription");
const erreurEl = document.getElementById("erreur");
const blocForm = document.getElementById("bloc-formulaire");
const blocTotp = document.getElementById("bloc-totp");
const planSelect = document.getElementById("plan");

const params = new URLSearchParams(window.location.search);
const planUrl = params.get("plan");
if (planUrl && ["essentiel", "serenite", "sur_site"].includes(planUrl)) {
  planSelect.value = planUrl;
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  erreurEl.hidden = true;

  const payload = {
    nom_entreprise: document.getElementById("nom_entreprise").value.trim(),
    identifiant: document.getElementById("identifiant").value.trim(),
    mot_de_passe: document.getElementById("mot_de_passe").value,
    plan: planSelect.value,
    telegram_chat_ids: document.getElementById("telegram_chat_ids").value.trim(),
  };

  try {
    const res = await fetch("/api/saas/inscription", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      erreurEl.textContent = data.detail || "Erreur lors de l’inscription.";
      erreurEl.hidden = false;
      return;
    }

    document.getElementById("qr-image").src = data.qr_svg_data_uri;
    document.getElementById("totp-secret").textContent = data.totp_secret;
    const grid = document.getElementById("codes-secours");
    grid.replaceChildren();
    for (const c of data.codes_secours) {
      const div = document.createElement("div");
      div.className = "code-chip";
      div.textContent = c;
      grid.appendChild(div);
    }
    blocForm.hidden = true;
    blocTotp.hidden = false;
  } catch {
    erreurEl.textContent = "Impossible de joindre le serveur.";
    erreurEl.hidden = false;
  }
});
