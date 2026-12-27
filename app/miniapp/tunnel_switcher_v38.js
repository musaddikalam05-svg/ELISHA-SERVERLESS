/* ✨ELISHA ACADEMY v38.0 — Instant Cloudflare Tunnel Switcher inside Mini App Online Link Modal */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  let _st = null;
  let _busy = false;

  function toast(msg) {
    const root = $("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 3000);
  }

  async function api(path, opts = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    if (tg && tg.initData) {
      headers["X-Telegram-Init-Data"] = tg.initData;
    } else {
      const qs = new URLSearchParams(window.location.search);
      if (qs.get("dev_uid")) headers["X-Dev-User-Id"] = qs.get("dev_uid");
      if (qs.get("owner_key")) headers["X-Owner-Key"] = qs.get("owner_key");
    }
    const res = await fetch(path, {
      method: opts.method || "GET",
      headers,
      credentials: "same-origin",
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) throw new Error(data.error || `Error (${res.status})`);
    return data;
  }

  function enhanceLinkModal() {
    const m = $("modal-root");
    if (!m || m.classList.contains("hidden")) return;
    const mc = m.querySelector(".modal-card");
    if (!mc) return;
    const mTxt = mc.textContent || "";
    if (!mTxt.includes("Mini App Online Link") && !mTxt.includes("elishaacademy.dpdns.org")) return;
    if ($("v38-tunnel-switcher-box")) return;

    const box = document.createElement("div");
    box.id = "v38-tunnel-switcher-box";
    box.className = "v38-tbox";
    box.innerHTML = `<div class="muted xs">⏳ Loading server &amp; Cloudflare tunnel status...</div>`;

    // Insert cleanly right above the modal footer or at bottom of modal-card
    const foot = mc.querySelector(".v29-modal-nav-footer, .modal-footer");
    if (foot) mc.insertBefore(box, foot);
    else mc.appendChild(box);

    function drawBox() {
      if (!$("v38-tunnel-switcher-box") || !_st) return;
      const isQuick = _st.mode === "quick_tunnel";

      box.innerHTML = `
        <div class="row-between" style="flex-wrap:wrap;gap:6px">
          <span class="bold small">☁️ Custom Domain ↔ Cloudflare Quick Tunnel</span>
          <span class="v38-tbadge ${isQuick ? "disconnected" : "connected"}">
            ${isQuick ? "⚡ Quick Tunnel Active (Domain Off)" : "🟢 Domain Connected"}
          </span>
        </div>

        <div class="xs muted">
          Active URL: <b>${esc(_st.active_url)}</b><br/>
          Permanent Domain: <code>${esc(_st.custom_url)}</code>
        </div>

        <input type="text" class="input" id="v38-quick-url-inp" value="${esc(_st.quick_url || "")}" placeholder="https://xxxx.trycloudflare.com (leave empty to auto-start)" style="font-size:12.5px;padding:8px 11px" />

        <div class="v38-tbtn-row">
          ${!isQuick ? `
            <button type="button" class="btn btn-soft btn-sm" id="v38-btn-disconnect" ${_busy ? "disabled" : ""} style="border-color:#f59e0b;color:#b45309">
              ${_busy ? "⏳ Switching..." : "🔌 Disconnect Domain & Use Cloudflare"}
            </button>` : `
            <button type="button" class="btn btn-primary btn-sm" id="v38-btn-reconnect" ${_busy ? "disabled" : ""}>
              ${_busy ? "⏳ Reconnecting..." : "🔗 Reconnect app.elishaacademy.dpdns.org"}
            </button>
            <button type="button" class="btn btn-soft btn-sm" id="v38-btn-update-quick" ${_busy ? "disabled" : ""}>
              ☁️ Set Quick Tunnel URL
            </button>`}
        </div>`;

      $("v38-btn-disconnect")?.addEventListener("click", async () => {
        _busy = true;
        drawBox();
        const qVal = ($("v38-quick-url-inp")?.value || "").trim();
        try {
          _st = await api("/api/owner/v38/tunnel/switch", {
            method: "POST",
            body: { mode: "quick_tunnel", quick_url: qVal, start_quick: !qVal },
          });
          toast("☁️ Switched to Cloudflare Quick Tunnel! Domain disconnected.");
        } catch (err) {
          toast("❌ " + err.message);
        } finally {
          _busy = false;
          drawBox();
        }
      });

      $("v38-btn-reconnect")?.addEventListener("click", async () => {
        _busy = true;
        drawBox();
        try {
          _st = await api("/api/owner/v38/tunnel/switch", {
            method: "POST",
            body: { mode: "custom_domain" },
          });
          toast("🔗 Reconnected https://app.elishaacademy.dpdns.org!");
        } catch (err) {
          toast("❌ " + err.message);
        } finally {
          _busy = false;
          drawBox();
        }
      });

      $("v38-btn-update-quick")?.addEventListener("click", async () => {
        const qVal = ($("v38-quick-url-inp")?.value || "").trim();
        if (!qVal) { toast("Enter a https://...trycloudflare.com URL first"); return; }
        _busy = true;
        drawBox();
        try {
          _st = await api("/api/owner/v38/tunnel/switch", {
            method: "POST",
            body: { mode: "quick_tunnel", quick_url: qVal, start_quick: false },
          });
          toast("☁️ Updated Cloudflare Quick Tunnel URL!");
        } catch (err) {
          toast("❌ " + err.message);
        } finally {
          _busy = false;
          drawBox();
        }
      });
    }

    api("/api/owner/v38/tunnel/status")
      .then((d) => { _st = d; drawBox(); })
      .catch((err) => {
        if ($("v38-tunnel-switcher-box")) {
          $("v38-tunnel-switcher-box").innerHTML = `<div class="xs" style="color:#ef4444">❌ ${esc(err.message)}</div>`;
        }
      });
  }

  let rafQ = false;
  function tick() {
    if (rafQ) return;
    rafQ = true;
    requestAnimationFrame(() => {
      rafQ = false;
      enhanceLinkModal();
    });
  }

  new MutationObserver(tick).observe(document.body, { childList: true, subtree: true });
  tick();
})();
