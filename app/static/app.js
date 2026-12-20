"use strict";

const $ = (id) => document.getElementById(id);
let token = localStorage.getItem("token") || null;

function showMessage(text) {
  $("message").textContent = text || "";
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(path, { ...options, headers });
  if (response.status === 401 && token) {
    logout();
    throw new Error("Sessão expirada, entre de novo.");
  }
  if (!response.ok) {
    let detail = "Algo deu errado, tente de novo.";
    try {
      const data = await response.json();
      if (typeof data.detail === "string") detail = data.detail;
      else if (Array.isArray(data.detail) && data.detail[0]?.msg) {
        detail = data.detail[0].msg.replace(/^Value error, /, "");
      }
    } catch { /* mantém a mensagem padrão */ }
    throw new Error(detail);
  }
  return response.status === 204 ? null : response.json();
}

function setLoggedIn(user) {
  $("auth-section").classList.add("hidden");
  $("app-section").classList.remove("hidden");
  $("user-area").classList.remove("hidden");
  $("user-name").textContent = `Olá, ${user.name}`;
}

function logout() {
  token = null;
  localStorage.removeItem("token");
  $("auth-section").classList.remove("hidden");
  $("app-section").classList.add("hidden");
  $("user-area").classList.add("hidden");
  $("stats-card").classList.add("hidden");
}

async function loadLinks() {
  const links = await api("/links");
  const list = $("links-list");
  list.innerHTML = "";
  $("links-empty").classList.toggle("hidden", links.length > 0);

  for (const link of links) {
    const li = document.createElement("li");

    const short = document.createElement("a");
    short.className = "short";
    short.href = link.short_url;
    short.target = "_blank";
    short.rel = "noopener";
    short.textContent = link.short_url;

    const original = document.createElement("div");
    original.className = "original";
    original.textContent = `→ ${link.original_url}`;

    const meta = document.createElement("div");
    meta.className = "meta";
    const expired = link.expires_at && new Date(link.expires_at + "Z") <= new Date();
    const state = expired ? "expirado" : link.is_active ? "ativo" : "desativado";
    meta.innerHTML = "";
    const badge = document.createElement("span");
    badge.className = "badge" + (state === "ativo" ? "" : " off");
    badge.textContent = state;
    meta.append(badge, ` · ${link.total_clicks} clique(s)`);
    if (link.expires_at) {
      meta.append(` · expira em ${new Date(link.expires_at + "Z").toLocaleDateString("pt-BR")}`);
    }

    const actions = document.createElement("div");
    actions.className = "actions";

    const statsBtn = document.createElement("button");
    statsBtn.className = "secondary";
    statsBtn.textContent = "Estatísticas";
    statsBtn.onclick = () => showStats(link).catch((e) => showMessage(e.message));

    const copyBtn = document.createElement("button");
    copyBtn.className = "secondary";
    copyBtn.textContent = "Copiar";
    copyBtn.onclick = () => navigator.clipboard.writeText(link.short_url);

    const toggleBtn = document.createElement("button");
    toggleBtn.className = "secondary";
    toggleBtn.textContent = link.is_active ? "Desativar" : "Ativar";
    toggleBtn.onclick = async () => {
      try {
        await api(`/links/${link.id}`, {
          method: "PATCH",
          body: JSON.stringify({ is_active: !link.is_active }),
        });
        await loadLinks();
      } catch (e) { showMessage(e.message); }
    };

    const deleteBtn = document.createElement("button");
    deleteBtn.className = "danger";
    deleteBtn.textContent = "Excluir";
    deleteBtn.onclick = async () => {
      if (!confirm(`Excluir o link /${link.code}?`)) return;
      try {
        await api(`/links/${link.id}`, { method: "DELETE" });
        $("stats-card").classList.add("hidden");
        await loadLinks();
      } catch (e) { showMessage(e.message); }
    };

    actions.append(statsBtn, copyBtn, toggleBtn, deleteBtn);
    li.append(short, original, meta, actions);
    list.append(li);
  }
}

async function showStats(link) {
  const stats = await api(`/links/${link.id}/stats?days=7`);
  $("stats-card").classList.remove("hidden");
  $("stats-title").textContent = `Estatísticas de /${stats.code}`;
  $("stats-summary").textContent =
    `${stats.total_clicks} clique(s) no total · ${stats.clicks_today} hoje` +
    (stats.last_click_at
      ? ` · último em ${new Date(stats.last_click_at + "Z").toLocaleString("pt-BR")}`
      : " · nenhum clique ainda");

  const chart = $("chart");
  chart.innerHTML = "";
  const max = Math.max(1, ...stats.daily.map((d) => d.clicks));
  for (const day of stats.daily) {
    const wrap = document.createElement("div");
    wrap.className = "bar-wrap";
    const value = document.createElement("div");
    value.className = "bar-value";
    value.textContent = day.clicks;
    const bar = document.createElement("div");
    bar.className = "bar";
    bar.style.height = `${Math.max(3, (day.clicks / max) * 90)}px`;
    const label = document.createElement("div");
    label.className = "bar-label";
    label.textContent = day.date.slice(5).split("-").reverse().join("/");
    wrap.append(value, bar, label);
    chart.append(wrap);
  }
  $("stats-card").scrollIntoView({ behavior: "smooth" });
}

$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  showMessage("");
  try {
    const data = await api("/auth/login", {
      method: "POST",
      body: JSON.stringify({
        email: $("login-email").value,
        password: $("login-password").value,
      }),
    });
    token = data.access_token;
    localStorage.setItem("token", token);
    setLoggedIn(await api("/me"));
    await loadLinks();
  } catch (e) { showMessage(e.message); }
});

$("register-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  showMessage("");
  try {
    await api("/auth/register", {
      method: "POST",
      body: JSON.stringify({
        name: $("register-name").value,
        email: $("register-email").value,
        password: $("register-password").value,
      }),
    });
    $("login-email").value = $("register-email").value;
    $("login-password").value = $("register-password").value;
    $("login-form").requestSubmit();
  } catch (e) { showMessage(e.message); }
});

$("shorten-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  showMessage("");
  const payload = { url: $("url").value };
  if ($("alias").value.trim()) payload.custom_alias = $("alias").value.trim();
  if ($("expires").value) payload.expires_in_days = Number($("expires").value);
  try {
    const link = await api("/links", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    $("short-url").value = link.short_url;
    $("result").classList.remove("hidden");
    event.target.reset();
    await loadLinks();
  } catch (e) { showMessage(e.message); }
});

$("copy").addEventListener("click", () => {
  navigator.clipboard.writeText($("short-url").value);
  $("copy").textContent = "Copiado!";
  setTimeout(() => { $("copy").textContent = "Copiar"; }, 1500);
});

$("logout").addEventListener("click", logout);

if (token) {
  api("/me")
    .then(async (user) => { setLoggedIn(user); await loadLinks(); })
    .catch(() => logout());
}
