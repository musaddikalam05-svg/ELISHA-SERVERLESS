/* ELISHA Academy Pro v8.0 — Owner Studio Reported Questions Queue */
(() => {
  "use strict";
  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");

  async function api(path, opts = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    if (tg && tg.initData) headers["X-Telegram-Init-Data"] = tg.initData;
    const res = await fetch(path, { method: opts.method || "GET", headers, body: opts.body ? JSON.stringify(opts.body) : undefined });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) throw new Error(data.error || `Error (${res.status})`);
    return data;
  }

  function toast(msg) {
    const root = $("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 2600);
  }

  function openModal(html) {
    const m = $("modal-root");
    if (!m) return;
    m.innerHTML = `<div class="modal-card">${html}</div>`;
    m.classList.remove("hidden");
    m.onclick = (e) => { if (e.target === m) closeModal(); };
  }
  function closeModal() {
    const m = $("modal-root");
    if (!m) return;
    m.classList.add("hidden");
    m.innerHTML = "";
  }

  async function openOwnerReportsModal() {
    openModal(`<div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading reported questions...</div></div>`);
    try {
      const data = await api("/api/owner/reports");
      const reps = data.reports || [];
      openModal(`
        <div class="stack">
          <div class="row-between">
            <h3 class="section-title">⚑ Reported Questions (${reps.filter((r) => r.status === "open").length} Open)</h3>
            <button class="btn btn-ghost btn-sm" id="orep-x">✕</button>
          </div>
          ${reps.length ? reps.map((r) => `
            <div class="card stack" style="padding:12px;gap:7px">
              <div class="row-between">
                <span class="badge ${r.status === "open" ? "badge-live" : "badge-free"}">Q#${r.question_id} · ${esc(r.status.toUpperCase())}</span>
                <span class="muted xs">${esc(r.first_name || "User")} (ID ${r.user_id})</span>
              </div>
              <div class="bold small" style="color:var(--danger)">⚑ ${esc(r.reason)}</div>
              ${r.details ? `<div class="muted xs">Note: ${esc(r.details)}</div>` : ""}
              <div class="muted xs">${esc(r.subject)} · ${esc(r.chapter)}</div>
              <div class="small">${esc((r.question_text || "").slice(0, 180))}</div>
              ${r.status === "open" ? `
                <div class="row-wrap">
                  <button class="btn btn-primary btn-sm" data-ra="ai_heal" data-rid="${r.id}">🩹 AI Re-Audit</button>
                  <button class="btn btn-soft btn-sm" data-ra="resolve" data-rid="${r.id}">✓ Resolve</button>
                  <button class="btn btn-danger btn-sm" data-ra="reject_q" data-rid="${r.id}">🚫 Block Q</button>
                </div>` : ""}
            </div>`).join("") : `<div class="muted small" style="text-align:center;padding:18px 0">No reported questions right now! 🎉</div>`}
        </div>`);

      $("orep-x").onclick = closeModal;
      document.querySelectorAll("[data-ra]").forEach((b) => {
        b.onclick = async () => {
          b.disabled = true;
          try {
            const res = await api("/api/owner/reports/action", {
              method: "POST",
              body: { report_id: Number(b.dataset.rid), action: b.dataset.ra },
            });
            toast("✅ " + (res.message || "Updated!"));
            openOwnerReportsModal();
          } catch (e) { toast("❌ " + e.message); b.disabled = false; }
        };
      });
    } catch (e) { toast(e.message); closeModal(); }
  }

  const obs = new MutationObserver(() => {
    const vr = $("view-root");
    if (!vr || !vr.textContent.includes("Owner Command Studio")) return;
    if ($("own-reports-chip")) return;
    const bar = vr.querySelector(".chip-bar");
    if (bar) {
      const btn = document.createElement("button");
      btn.id = "own-reports-chip";
      btn.className = "chip";
      btn.style.borderColor = "var(--danger)";
      btn.style.color = "var(--danger)";
      btn.textContent = "⚑ Reports";
      btn.onclick = openOwnerReportsModal;
      bar.appendChild(btn);
    }
  });
  obs.observe(document.body, { childList: true, subtree: true });
})();
