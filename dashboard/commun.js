let CSRF_TOKEN = "";

async function verifierSession() {
  const res = await fetch("/api/moi");
  if (res.status === 401) {
    window.location.href = "/connexion.html";
    return null;
  }
  if (!res.ok) return null;
  const user = await res.json();
  CSRF_TOKEN = user.csrf_token || "";
  const badge = document.getElementById("utilisateur-badge");
  if (badge) badge.textContent = user.nom + " (" + user.role + ")";
  const btn = document.getElementById("btn-deconnexion");
  if (btn) {
    btn.addEventListener("click", async () => {
      await fetch("/api/deconnexion", {
        method: "POST",
        headers: { "X-CSRF-Token": CSRF_TOKEN },
      });
      window.location.href = "/connexion.html";
    });
  }
  return user;
}

function cellule(texte, classe) {
  const td = document.createElement("td");
  if (classe) td.className = classe;
  td.textContent = texte ?? "-";
  return td;
}

function formaterDate(iso) {
  if (!iso) return "-";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString("fr-FR");
}
