/* ✨ELISHA ACADEMY v34.0 — Owner Studio Chat History & 2-User PNG Card Studio */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  let _users = [];
  let _query = "";
  let _selectedUid = 0;
  let _range = "24h";
  let _partnerId = 0;
  let _viewMode = "text";       // text | png | sample_png
  let _historyData = null;
  let _pngBlobUrl = "";
  let _busy = false;

  function toast(msg) {
    const root = $("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 2800);
  }

  function authHeaders(extra = {}) {
    const headers = Object.assign({}, extra);
    if (tg && tg.initData) {
      headers["X-Telegram-Init-Data"] = tg.initData;
    } else {
      const qs = new URLSearchParams(window.location.search);
      if (qs.get("dev_uid")) headers["X-Dev-User-Id"] = qs.get("dev_uid");
      if (qs.get("owner_key")) headers["X-Owner-Key"] = qs.get("owner_key");
    }
    return headers;
  }

  async function api(path, opts = {}) {
    const headers = authHeaders(Object.assign({ "Content-Type": "application/json" }, opts.headers || {}));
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

  async function fetchPngBlobUrl(path) {
    if (_pngBlobUrl) { URL.revokeObjectURL(_pngBlobUrl); _pngBlobUrl = ""; }
    const res = await fetch(path, { method: "GET", headers: authHeaders(), credentials: "same-origin" });
    if (!res.ok) throw new Error(`PNG Card Error (${res.status})`);
    const blob = await res.blob();
    _pngBlobUrl = URL.createObjectURL(blob);
    return _pngBlobUrl;
  }

  async function askConfirm(title, message) {
    if (typeof window.__ELISHA_CONFIRM__ === "function") {
      return await window.__ELISHA_CONFIRM__({
        icon: "🗑️",
        tone: "danger",
        title,
        message,
        yesLabel: "✓ Yes, Delete",
        cancelLabel: "✕ Cancel",
        showBack: true,
      });
    }
    return window.confirm(`${title}\n\n${message}`);
  }

  function isOwnerDashboardActive(vr) {
    if (!vr || !vr.textContent.includes("Owner Command Studio")) return false;
    const btns = Array.from(vr.querySelectorAll("button, .pill, .tab-pill"));
    const dashBtn = btns.find((b) => /\b(Dashboard|All Activity|Users)\b/i.test(b.textContent || "") && (
      b.classList.contains("active") || b.classList.contains("btn-primary") ||
      ((getComputedStyle(b).color || "").includes("255, 255, 255") && getComputedStyle(b).backgroundColor && !getComputedStyle(b).backgroundColor.includes("255, 255, 255"))
    ));
    return !!dashBtn;
  }

  function mountChatHistoryStudio() {
    const vr = $("view-root");
    if (!vr || !vr.textContent.includes("Owner Command Studio")) return;
    if (!isOwnerDashboardActive(vr)) return;
    if ($("v34-chat-history-studio")) return;

    const stack = vr.querySelector(".stack") || vr;
    const card = document.createElement("div");
    card.id = "v34-chat-history-studio";
    card.className = "v34-ch-studio";
    stack.appendChild(card);

    async function refreshUsers(q = "") {
      try {
        const res = await api(`/api/owner/v34/chathistory/users?q=${encodeURIComponent(q)}&limit=16`);
        _users = (res && res.users) || [];
      } catch (_) {}
      draw();
    }

    async function loadUserHistory(uid, rk = _range, pid = _partnerId, mode = _viewMode) {
      if (!uid) return;
      _selectedUid = Number(uid);
      _range = rk;
      _partnerId = Number(pid || 0);
      _viewMode = mode;
      _busy = true;
      draw();
      try {
        _historyData = await api(
          `/api/owner/v34/chathistory/view?user_id=${_selectedUid}&range=${encodeURIComponent(_range)}&partner_id=${_partnerId}&page=1`
        );
        if (_viewMode === "png") {
          await fetchPngBlobUrl(
            `/api/owner/v34/chathistory/card.png?user_id=${_selectedUid}&range=${encodeURIComponent(_range)}&partner_id=${_partnerId}`
          );
        }
      } catch (err) {
        toast("❌ " + err.message);
      } finally {
        _busy = false;
        draw();
      }
    }

    async function loadSamplePngCard() {
      _viewMode = "sample_png";
      _busy = true;
      draw();
      try {
        await fetchPngBlobUrl(`/api/owner/v34/chathistory/card.png?sample=1&t=${Date.now()}`);
      } catch (err) {
        toast("❌ " + err.message);
      } finally {
        _busy = false;
        draw();
      }
    }

    function draw() {
      if (!$("v34-chat-history-studio")) return;
      const hd = _historyData;
      const partners = (hd && hd.top_partners) || [];
      const msgs = (hd && hd.messages) || [];

      card.innerHTML = `
        <div class="v34-ch-head">
          <div>
            <div class="bold" style="font-size:15.5px">💬 ELISHA Chat History &amp; 2-User PNG Card</div>
            <div class="muted xs">Track 24h / 7d / 30d / All chats with timestamps, reply partners, PNG card export &amp; selective delete</div>
          </div>
          <span class="badge badge-pass">👑 OWNER ONLY</span>
        </div>

        <div class="v34-ch-search-row">
          <input type="text" class="input" id="v34-q-inp" value="${esc(_query)}" placeholder="User ID or @username..." style="flex:1;min-width:165px" />
          <button type="button" class="btn btn-primary btn-sm" id="v34-q-go" ${_busy ? "disabled" : ""}>🔍 Lookup</button>
          <button type="button" class="btn btn-soft btn-sm" id="v34-test-btn" ${_busy ? "disabled" : ""}>🧪 Test Card</button>
        </div>

        ${_users.length ? `
          <div class="v34-chip-strip">
            ${_users.slice(0, 10).map((u) => `
              <button type="button" class="v34-chip ${Number(u.user_id) === _selectedUid ? "active" : ""}" data-v34-u="${u.user_id}">
                ${esc(u.full_name || ("User " + u.user_id))}${u.username ? ` (@${esc(u.username)})` : ""} · ${u.msg_count}
              </button>`).join("")}
          </div>` : `<div class="muted xs">Active group users will appear here automatically as they chat — or tap <b>🧪 Test Card</b> to preview!</div>`}

        ${_selectedUid > 0 ? `
          <div class="row-between" style="flex-wrap:wrap;gap:8px">
            <div class="v34-chip-strip">
              ${[["24h", "⏱ 24h"], ["7d", "📅 7 Days"], ["30d", "📆 30 Days"], ["all", "🌐 All"]].map(([k, lbl]) => `
                <button type="button" class="v34-chip ${_range === k ? "active" : ""}" data-v34-r="${k}">${lbl}</button>`).join("")}
            </div>
            <div class="v34-chip-strip">
              <button type="button" class="v34-chip ${_viewMode === "text" ? "active" : ""}" id="v34-mode-txt">📝 Text View</button>
              <button type="button" class="v34-chip ${_viewMode === "png" ? "active" : ""}" id="v34-mode-png">🖼️ PNG Card</button>
              <button type="button" class="v34-chip danger" id="v34-del-range">🗑️ Delete ${_range.toUpperCase()}</button>
              <button type="button" class="v34-chip danger" id="v34-del-all">🗑️ Delete All</button>
            </div>
          </div>

          ${partners.length ? `
            <div class="v34-chip-strip">
              <button type="button" class="v34-chip ${_partnerId === 0 ? "active" : ""}" data-v34-p="0">👥 All Partners</button>
              ${partners.map((p) => `
                <button type="button" class="v34-chip ${_partnerId === Number(p.user_id) ? "active" : ""}" data-v34-p="${p.user_id}">
                  💬 vs ${esc(p.full_name)} (${p.count})
                </button>`).join("")}
            </div>` : ""}
        ` : ""}

        ${_busy ? `<div class="muted small" style="text-align:center;padding:16px">⏳ Loading chat archive &amp; rendering card...</div>` : ""}

        ${!_busy && (_viewMode === "png" || _viewMode === "sample_png") && _pngBlobUrl ? `
          <div class="v34-png-stage">
            <img src="${_pngBlobUrl}" alt="2-User Chat History PNG Card" />
            <div class="row-wrap" style="gap:8px">
              <a href="${_pngBlobUrl}" download="ELISHA_Chat_Card_${_viewMode === "sample_png" ? "Sample" : _selectedUid}.png" class="btn btn-primary btn-sm" style="text-decoration:none">⬇️ Download PNG Card</a>
              ${_selectedUid > 0 ? `<button type="button" class="btn btn-soft btn-sm" id="v34-back-txt">📝 Back to Text</button>` : ""}
            </div>
          </div>` : ""}

        ${!_busy && _viewMode === "text" && hd ? `
          <div class="muted xs">
            Showing <b>${msgs.length}</b> of <b>${hd.total_messages}</b> messages · ${esc(hd.range_label)} · ${esc(hd.chat_title)}
          </div>
          ${msgs.length ? `
            <div class="v34-msg-list">
              ${msgs.map((m) => `
                <div class="v34-msg-bub ${m.is_target ? "right" : "left"}">
                  <div class="row-between" style="gap:8px">
                    <span class="xs bold" style="color:${m.is_target ? "var(--primary)" : "#0284c7"}">${esc(m.full_name)}</span>
                    <span style="display:inline-flex;align-items:center;gap:4px">
                      <span class="xs muted">${esc(m.time_short)}</span>
                      <button type="button" class="v34-msg-del" data-v34-delm="${m.id}" title="Delete this message">✕</button>
                    </span>
                  </div>
                  ${m.reply_to_name || m.reply_to_text ? `
                    <div class="v34-rep-quote">
                      <b>↩️ ${esc(m.reply_to_name || "User")}:</b> ${esc((m.reply_to_text || "[message]").slice(0, 90))}
                    </div>` : ""}
                  <div style="white-space:pre-wrap;word-break:break-word">${esc(m.text || `[${m.media_type}]`)}</div>
                </div>`).join("")}
            </div>` : `<div class="muted small" style="padding:10px 0">📭 No messages in ${esc(hd.range_label)}. Try 7 Days / All Time.</div>`}
        ` : ""}`;

      $("v34-q-inp").oninput = (e) => { _query = e.target.value || ""; };
      $("v34-q-go").onclick = async () => {
        const q = (_query || "").trim();
        if (!q) { refreshUsers(""); return; }
        if (/^\d{6,15}$/.test(q)) {
          loadUserHistory(Number(q), _range, 0, "text");
        } else {
          await refreshUsers(q);
          if (_users.length) loadUserHistory(_users[0].user_id, _range, 0, "text");
          else toast("User not found in chat logs yet.");
        }
      };
      $("v34-test-btn").onclick = loadSamplePngCard;

      card.querySelectorAll("[data-v34-u]").forEach((b) => {
        b.onclick = () => loadUserHistory(Number(b.dataset.v34U), _range, 0, "text");
      });
      card.querySelectorAll("[data-v34-r]").forEach((b) => {
        b.onclick = () => loadUserHistory(_selectedUid, b.dataset.v34R, _partnerId, _viewMode === "sample_png" ? "text" : _viewMode);
      });
      card.querySelectorAll("[data-v34-p]").forEach((b) => {
        b.onclick = () => loadUserHistory(_selectedUid, _range, Number(b.dataset.v34P), _viewMode === "sample_png" ? "png" : _viewMode);
      });
      $("v34-mode-txt")?.addEventListener("click", () => loadUserHistory(_selectedUid, _range, _partnerId, "text"));
      $("v34-mode-png")?.addEventListener("click", () => loadUserHistory(_selectedUid, _range, _partnerId, "png"));
      $("v34-back-txt")?.addEventListener("click", () => loadUserHistory(_selectedUid, _range, _partnerId, "text"));

      $("v34-del-range")?.addEventListener("click", async () => {
        const ok = await askConfirm(`Delete ${_range.toUpperCase()} Chat History?`, `Delete saved messages for User ${_selectedUid} (${_range.toUpperCase()})?`);
        if (!ok) return;
        try {
          const r = await api("/api/owner/v34/chathistory/delete", { method: "POST", body: { user_id: _selectedUid, range: _range, partner_id: _partnerId } });
          toast(`🗑️ Deleted ${r.deleted_count} message(s)!`);
          loadUserHistory(_selectedUid, _range, _partnerId, "text");
        } catch (err) { toast("❌ " + err.message); }
      });

      $("v34-del-all")?.addEventListener("click", async () => {
        const ok = await askConfirm("Delete ALL Chat History?", `Permanently delete ALL recorded messages for User ${_selectedUid}?`);
        if (!ok) return;
        try {
          const r = await api("/api/owner/v34/chathistory/delete", { method: "POST", body: { user_id: _selectedUid, range: "all", partner_id: _partnerId } });
          toast(`🗑️ Deleted ${r.deleted_count} message(s)!`);
          refreshUsers(_query);
          loadUserHistory(_selectedUid, "all", 0, "text");
        } catch (err) { toast("❌ " + err.message); }
      });

      card.querySelectorAll("[data-v34-delm]").forEach((b) => {
        b.onclick = async () => {
          const mid = Number(b.dataset.v34Delm);
          try {
            await api("/api/owner/v34/chathistory/delete", { method: "POST", body: { user_id: _selectedUid, row_id: mid } });
            toast("🗑️ Message deleted.");
            loadUserHistory(_selectedUid, _range, _partnerId, "text");
          } catch (err) { toast("❌ " + err.message); }
        };
      });
    }

    refreshUsers("");
  }

  let rafQueued = false;
  function tick() {
    if (rafQueued) return;
    rafQueued = true;
    requestAnimationFrame(() => {
      rafQueued = false;
      mountChatHistoryStudio();
    });
  }

  const vr = $("view-root");
  if (vr) new MutationObserver(tick).observe(vr, { childList: true, subtree: true });
  tick();
})();
