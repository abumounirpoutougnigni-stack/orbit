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
  if (badge) badge.textContent = user.nom;
  const roleBadge = document.getElementById("role-badge");
  if (roleBadge) roleBadge.textContent = user.role;
  if (user.role !== "superadmin") {
    const nav = document.querySelector(".nav");
    if (nav && !nav.querySelector('a[href="/dossiers.html"]')) {
      const lien = document.createElement("a");
      lien.href = "/dossiers.html";
      if (window.location.pathname === "/dossiers.html") lien.className = "active";
      lien.textContent = "Dossiers sensibles";
      const apres = nav.querySelector('a[href="/agents.html"]');
      if (apres && apres.nextSibling) {
        nav.insertBefore(lien, apres.nextSibling);
      } else {
        nav.appendChild(lien);
      }
    }
  }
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
  verifierSanteGlobale();
  setInterval(verifierSanteGlobale, 15000);
  return user;
}

async function verifierSanteGlobale() {
  const pill = document.getElementById("etat-serveur");
  const texte = document.getElementById("etat-serveur-texte");
  if (!pill) return;
  try {
    const res = await fetch("/sante");
    if (!res.ok) throw new Error();
    const data = await res.json();
    const ok = data.etat === "ok";
    pill.className = ok ? "live-pill ok" : "live-pill err";
    if (texte) texte.textContent = ok ? "Serveur en ligne" : "Serveur dégradé";
  } catch {
    pill.className = "live-pill err";
    if (texte) texte.textContent = "Hors ligne";
  }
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
