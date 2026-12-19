const form = document.getElementById("form-connexion");
const erreurEl = document.getElementById("erreur-connexion");
const btnSubmit = document.getElementById("btn-submit");

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  erreurEl.textContent = "";
  btnSubmit.disabled = true;
  btnSubmit.textContent = "Vérification...";

  const nom = document.getElementById("nom").value.trim();
  const mot_de_passe = document.getElementById("mot_de_passe").value;
  const code_totp = document.getElementById("code_totp").value.trim();

  try {
    const res = await fetch("/api/connexion", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nom, mot_de_passe, code_totp }),
    });
    if (res.ok) {
      const data = await res.json().catch(() => ({}));
      window.location.href = data.role === "superadmin" ? "/admin.html" : "/alertes.html";
      return;
    }
    const data = await res.json().catch(() => ({}));
    erreurEl.textContent = data.detail || "Connexion refusée.";
  } catch {
    erreurEl.textContent = "Impossible de joindre le serveur.";
  } finally {
    btnSubmit.disabled = false;
    btnSubmit.textContent = "Se connecter";
  }
});
