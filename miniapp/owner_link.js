/* ELISHA Academy Pro — Strictly Owner-Only Live Online Mini App Link (Copy + Share + Edit) */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  let _isOwner = false;
  let _linkCache = null;

  function haptic(type = "light") {
    try { if (tg && tg.HapticFeedback) tg.HapticFeedback.impactOccurred(type); } catch (_) {}
  }

  function toast(msg) {
    const root = $("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 2500);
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
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) throw new Error(data.error || `Error (${res.status})`);
    return data;
  }

  async function copyTextSafe(text, label = "Link") {
    haptic("medium");
    const val = String(text || "").trim();
    if (!val) {
      toast("❌ No link available to copy.");
      return false;
    }
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(val);
        toast(`✅ ${label} copied!`);
        return true;
      }
    } catch (_) {}

    // Bulletproof fallback for Telegram Android / iOS WebView
    try {
      const ta = document.createElement("textarea");
      ta.value = val;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.top = "-9999px";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      ta.setSelectionRange(0, val.length);
      const ok = document.execCommand("copy");
      ta.remove();
      if (ok) {
        toast(`✅ ${label} copied!`);
        return true;
      }
    } catch (_) {}

    toast("Tap & hold the link box to copy manually.");
    return false;
  }

  function shareOnTelegram(url, promoText) {
    haptic("medium");
    const cleanUrl = String(url || "").trim();
    if (!cleanUrl) {
      toast("❌ No link available to share.");
      return;
    }
    const text = String(promoText || "🚀 Join ELISHA Academy Pro!").trim();
    const shareUrl = `https://t.me/share/url?url=${encodeURIComponent(cleanUrl)}&text=${encodeURIComponent(text)}`;
    if (tg && typeof tg.openTelegramLink === "function") {
      tg.openTelegramLink(shareUrl);
      return;
    }
    if (navigator.share) {
      navigator.share({ title: "ELISHA Academy Pro", text, url: cleanUrl }).catch(() => {});
      return;
    }
    window.open(shareUrl, "_blank", "noopener");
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

  async function fetchOwnerLink(force = false) {
    if (!_isOwner) return null;
    if (_linkCache && !force) return _linkCache;
    try {
      const data = await api("/api/owner/app_link");
      _linkCache = data;
      return data;
    } catch (_) {
      return null;
    }
  }

  async function openOwnerLinkModal() {
    if (!_isOwner) return;
    haptic("light");
    openModal(`<div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading live Mini App link...</div></div>`);
    const info = await fetchOwnerLink(true);
    if (!info) {
      openModal(`<div class="stack"><div class="bold">Could not load link</div><button class="btn btn-ghost btn-sm" id="ol-x">Close</button></div>`);
      $("ol-x").onclick = closeModal;
      return;
    }

    const activeLink = info.telegram_link || info.live_server_url || window.location.origin;
    const serverUrl = info.live_server_url || window.location.origin;

    openModal(`
      <div class="stack">
        <div class="row-between">
          <div class="row-wrap" style="gap:8px">
            <h3 class="section-title">🔗 Mini App Online Link</h3>
            <span class="badge badge-free">🟢 ONLINE</span>
          </div>
          <button class="btn btn-ghost btn-sm" id="ol-x">✕</button>
        </div>
        <div class="muted xs">Strictly Owner-Only · Normal members cannot see this panel.</div>

        <!-- Primary Telegram Mini App Link -->
        <div class="card stack" style="padding:13px;border-color:var(--primary);background:var(--primary-soft)">
          <div class="bold xs" style="color:var(--primary)">TELEGRAM MINI APP LINK (SHARE WITH MEMBERS)</div>
          <input class="input" id="ol-tg-link-box" readonly value="${esc(activeLink)}" style="font-weight:700;font-size:13px" />
          <div class="row-wrap">
            <button class="btn btn-primary btn-sm" style="flex:1" id="ol-copy-tg">📋 Copy Link</button>
            <button class="btn btn-accent btn-sm" style="flex:1" id="ol-share-tg">📤 Share on Telegram</button>
          </div>
        </div>

        <!-- Live Server HTTPS URL -->
        <div class="card stack" style="padding:13px">
          <div class="row-between">
            <div class="bold xs muted">LIVE SERVER HTTPS URL (BOTFATHER)</div>
            <button class="btn btn-soft btn-sm" id="ol-copy-srv" style="padding:4px 9px;font-size:11.5px">📋 Copy URL</button>
          </div>
          <input class="input" readonly value="${esc(serverUrl)}" style="font-size:12.5px" />
          <div class="row-between">
            <div class="muted xs">Direct StartApp: <code>${esc(info.direct_start_link || "")}</code></div>
            <button class="btn btn-ghost btn-sm" id="ol-copy-start" style="padding:3px 8px;font-size:11px">Copy</button>
          </div>
        </div>

        <!-- Customize Short Name / Custom Link / Share Text -->
        <details class="card" style="padding:12px">
          <summary class="bold small" style="cursor:pointer">⚙️ Edit Link Short Name &amp; Share Caption</summary>
          <div class="stack" style="margin-top:10px">
            <div>
              <label class="muted xs">BotFather Short Name (e.g. academy)</label>
              <input class="input" id="ol-edit-short" value="${esc(info.short_name || "academy")}" placeholder="academy" />
            </div>
            <div>
              <label class="muted xs">Custom Override Link (optional — leave blank for auto t.me link)</label>
              <input class="input" id="ol-edit-custom" value="${esc(info.custom_link || "")}" placeholder="https://t.me/Elisha_m_bot/academy" />
            </div>
            <div>
              <label class="muted xs">Share Message Caption</label>
              <textarea class="input" id="ol-edit-text" rows="2">${esc(info.share_text || "")}</textarea>
            </div>
            <button class="btn btn-primary btn-sm btn-block" id="ol-save-btn">💾 Save Link Settings</button>
          </div>
        </details>
      </div>`);

    $("ol-x").onclick = closeModal;
    $("ol-tg-link-box").onclick = (e) => e.target.select();
    $("ol-copy-tg").onclick = () => copyTextSafe(activeLink, "Mini App link");
    $("ol-share-tg").onclick = () => shareOnTelegram(activeLink, info.share_text);
    $("ol-copy-srv").onclick = () => copyTextSafe(serverUrl, "Server URL");
    $("ol-copy-start").onclick = () => copyTextSafe(info.direct_start_link, "StartApp link");

    $("ol-save-btn").onclick = async () => {
      const btn = $("ol-save-btn");
      btn.disabled = true;
      btn.textContent = "Saving...";
      try {
        const res = await api("/api/owner/app_link", {
          method: "POST",
          body: {
            short_name: $("ol-edit-short").value,
            custom_link: $("ol-edit-custom").value,
            share_text: $("ol-edit-text").value,
          },
        });
        _linkCache = res;
        toast("✅ Mini App link settings saved!");
        injectOwnerDashboardCard();
        openOwnerLinkModal();
      } catch (e) {
        toast("❌ " + e.message);
        btn.disabled = false;
        btn.textContent = "💾 Save Link Settings";
      }
    };
  }

  function ensureOwnerButtons() {
    if (!_isOwner) return;

    // 1) Topbar 1-tap "🔗 Link" pill (Owner-Only)
    const tr = document.querySelector(".topbar-right");
    if (tr && !$("top-owner-link-btn")) {
      const b = document.createElement("button");
      b.id = "top-owner-link-btn";
      b.className = "pill-btn owner-only";
      b.style.borderColor = "var(--primary)";
      b.style.color = "var(--primary)";
      b.title = "Copy & Share Mini App Link";
      b.textContent = "🔗 Link";
      b.onclick = openOwnerLinkModal;
      tr.prepend(b);
    }

    // ELISHA_NO_SIDE_SHARELINK_V64: Sidebar Share Link removed (available via Topbar Link icon & Owner Studio Overview)
  }

  async function injectOwnerDashboardCard() {
    if (!_isOwner) return;
    const vr = $("view-root");
    if (!vr) return;
    // Only inject inside Owner Studio -> Dashboard view (where Quick Executive Actions lives)
    if (!vr.textContent.includes("Quick Executive Actions")) return;
    if ($("owner-live-link-card")) return;

    const info = await fetchOwnerLink(false);
    if (!info || $("owner-live-link-card")) return;

    const activeLink = info.telegram_link || info.live_server_url || window.location.origin;
    const serverUrl = info.live_server_url || window.location.origin;

    const card = document.createElement("div");
    card.id = "owner-live-link-card";
    card.className = "card stack";
    card.style.borderColor = "var(--primary)";
    card.style.background = "color-mix(in srgb, var(--primary) 8%, var(--card))";
    card.innerHTML = `
      <div class="row-between">
        <div class="row-wrap" style="gap:8px">
          <div class="bold" style="font-size:15.5px">🔗 Live Online Mini App Link</div>
          <span class="badge badge-free">🟢 ONLINE</span>
        </div>
        <button class="btn btn-ghost btn-sm" id="odl-edit">⚙️ Edit</button>
      </div>
      <div class="switch-row" style="padding:9px 12px;background:var(--card)">
        <div style="min-width:0;flex:1">
          <div class="muted xs">Telegram Mini App Link</div>
          <div class="bold small" style="word-break:break-all;color:var(--primary)">${esc(activeLink)}</div>
          <div class="muted xs" style="word-break:break-all;margin-top:2px">Server: ${esc(serverUrl)}</div>
        </div>
      </div>
      <div class="row-wrap">
        <button class="btn btn-primary btn-sm" id="odl-copy">📋 Copy Link</button>
        <button class="btn btn-accent btn-sm" id="odl-share">📤 Share on Telegram</button>
        <button class="btn btn-soft btn-sm" id="odl-copy-srv">🌐 Copy Server URL</button>
      </div>`;

    const quickExec = $("ov-quick-maint")?.closest(".card");
    if (quickExec && quickExec.parentElement) {
      quickExec.parentElement.insertBefore(card, quickExec);
    }

    $("odl-copy")?.addEventListener("click", () => copyTextSafe(activeLink, "Mini App link"));
    $("odl-share")?.addEventListener("click", () => shareOnTelegram(activeLink, info.share_text));
    $("odl-copy-srv")?.addEventListener("click", () => copyTextSafe(serverUrl, "Server URL"));
    $("odl-edit")?.addEventListener("click", openOwnerLinkModal);
  }

  async function initOwnerLinkFeature() {
    try {
      const boot = (typeof window.__ELISHA_GET_BOOT__ === "function") ? await window.__ELISHA_GET_BOOT__(false) : await api("/api/bootstrap");
      if (!boot || !boot.user || !boot.user.is_owner) {
        _isOwner = false;
        return;
      }
      _isOwner = true;
      ensureOwnerButtons();
      injectOwnerDashboardCard();

      const obs = new MutationObserver(() => {
        if (!_isOwner) return;
        ensureOwnerButtons();
        injectOwnerDashboardCard();
      });
      const vr = $("view-root");
      if (vr) obs.observe(vr, { childList: true, subtree: true });
    } catch (_) {}
  }

  initOwnerLinkFeature();
})();
