/* ✨ELISHA ACADEMY v20.1 — Strict Bot Center Deck, Advanced Store (Cart + Save to Library), Advanced Library Pro & Transparent Watermark Viewer */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  let _bootUser = null;
  let _pdfsResp = null;         // { pdfs, state }
  let _deckCache = null;
  let _activeCmd = "livequestions";
  let _cmdCache = {};
  let _wmMode = "glass";
  let _wmStrength = "normal";
  let _pdfReaderExpectedUntil = 0;

  // Track explicitly clicked Owner Studio sub-tab so Digital Deck NEVER leaks onto Dashboard!
  let _ownerClickedTab = "dashboard";
  let _wasInOwnerStudio = false;

  // Store & Library UI state
  const _storeUI = { q: "", cat: "all", subj: "all", price: "all", sort: "newest" };
  const _libUI = { q: "", subj: "all", filter: "all", view: "grid" };

  const CMD_SPECS = [
    { key: "livequestions", tag: "/livequestions", icon: "📊", label: "Live Bank", accent: "#06b6d4" },
    { key: "qaudit",        tag: "/qaudit",        icon: "🛡", label: "Guard Audit", accent: "#10b981" },
    { key: "aikeystatus",   tag: "/aikeystatus",   icon: "🔑", label: "AI Key Pool", accent: "#f59e0b" },
    { key: "aiquestions",   tag: "/aiquestions",   icon: "🧠", label: "AI Engine", accent: "#d946ef" },
    { key: "autoquiz",      tag: "/autoquiz",      icon: "⏱", label: "Auto-Quiz", accent: "#3b82f6" },
  ];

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
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 2700);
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

  function navigateToSidebarTab(tabName) {
    const target = String(tabName || "").trim().toLowerCase();
    const btns = Array.from(document.querySelectorAll("aside button, nav button, .sidebar button, .nav-item, [data-tab], [data-view]"));
    const match = btns.find((b) => {
      const t = (b.textContent || "").trim().toLowerCase();
      const dt = (b.dataset.tab || b.dataset.view || "").toLowerCase();
      return dt === target || t === target || t.endsWith(target);
    });
    if (match) match.click();
  }

  async function loadUserInfo() {
    if (_bootUser) return _bootUser;
    try {
      if (typeof window.__ELISHA_GET_BOOT__ === "function") {
        const b = await window.__ELISHA_GET_BOOT__(false);
        if (b && b.user) _bootUser = b.user;
      } else if (typeof window.__ELISHA_GET_CACHED_BOOT__ === "function") {
        const b = window.__ELISHA_GET_CACHED_BOOT__();
        if (b && b.user) _bootUser = b.user;
      }
    } catch (_) {}
    if (!_bootUser && tg && tg.initDataUnsafe && tg.initDataUnsafe.user) {
      const tu = tg.initDataUnsafe.user;
      _bootUser = { first_name: tu.first_name || "Scholar", username: tu.username || "", user_id: tu.id || "" };
    }
    return _bootUser || { first_name: "ELISHA Scholar", username: "", user_id: "" };
  }

  async function fetchPdfsData(force = false) {
    if (!force && _pdfsResp) return _pdfsResp;
    try {
      const d = await api("/api/v20/pdfs_meta");
      _pdfsResp = {
        pdfs: (d && d.pdfs) || [],
        state: (d && d.state) || { saved_keys: [], pinned_keys: [], removed_keys: [], cart_keys: [], recent_map: {} },
      };
      return _pdfsResp;
    } catch (_) {
      return _pdfsResp || { pdfs: [], state: { saved_keys: [], pinned_keys: [], removed_keys: [], cart_keys: [], recent_map: {} } };
    }
  }

  function coverGradientForSubject(text) {
    const low = String(text || "").toLowerCase();
    if (low.includes("physic")) return { ico: "⚡", bg: "linear-gradient(145deg, #1d4ed8 0%, #0284c7 60%, #06b6d4 100%)" };
    if (low.includes("organic") && !low.includes("inorganic")) return { ico: "🧬", bg: "linear-gradient(145deg, #6b21a8 0%, #a855f7 58%, #ec4899 100%)" };
    if (low.includes("inorganic")) return { ico: "⚗️", bg: "linear-gradient(145deg, #0e7490 0%, #0284c7 60%, #3b82f6 100%)" };
    if (low.includes("chem")) return { ico: "🧪", bg: "linear-gradient(145deg, #0f766e 0%, #065f46 58%, #047857 100%)" };
    if (low.includes("botan") || low.includes("bio")) return { ico: "🌿", bg: "linear-gradient(145deg, #047857 0%, #059669 60%, #10b981 100%)" };
    if (low.includes("math")) return { ico: "📐", bg: "linear-gradient(145deg, #3730a3 0%, #4f46e5 58%, #06b6d4 100%)" };
    if (low.includes("zoolog")) return { ico: "🫀", bg: "linear-gradient(145deg, #9d174d 0%, #db2777 60%, #f43f5e 100%)" };
    return { ico: "📘", bg: "linear-gradient(145deg, #312e81 0%, #4f46e5 60%, #0ea5e9 100%)" };
  }

  // Listen to Owner Studio sub-tab clicks cleanly
  document.addEventListener("click", (e) => {
    const btn = e.target && e.target.closest ? e.target.closest("button, .pill, .tab-pill") : null;
    if (!btn) return;
    const vr = $("view-root");
    if (!vr || !vr.contains(btn) || !vr.textContent.includes("Owner Command Studio")) return;
    const txt = (btn.textContent || "").trim();
    if (txt.includes("Dashboard")) { _ownerClickedTab = "dashboard"; $("v20-digital-bot-deck")?.remove(); }
    else if (txt.includes("Bot Center")) { _ownerClickedTab = "bot_center"; setTimeout(tick, 40); }
    else if (txt.includes("All Activity") || txt.includes("Payments") || txt.includes("Users") || txt.includes("PDFs") || txt.includes("Tests") || txt.includes("Avatars") || txt.includes("QOTD")) {
      _ownerClickedTab = "other";
      $("v20-digital-bot-deck")?.remove();
    }
  }, true);

  // ============================================================================
  // FEATURE 1: CYBER-DIGITAL BOT COMMAND DECK (STRICTLY BOT CENTER — NEVER DASHBOARD!)
  // ============================================================================
  function isOwnerBotCenterStrictlyActive(vr) {
    if (!vr || !vr.textContent.includes("Owner Command Studio")) return false;

    // Locate the actual sub-tab buttons
    const tabBtns = Array.from(vr.querySelectorAll("button, .pill, .tab-pill")).filter((b) => {
      const t = (b.textContent || "").trim();
      return t.includes("Dashboard") || t.includes("Bot Center") || t.includes("Payments") || t.includes("PDFs");
    });
    const dashBtn = tabBtns.find((b) => (b.textContent || "").includes("Dashboard"));
    const botBtn = tabBtns.find((b) => (b.textContent || "").includes("Bot Center"));

    // Helper: check if button has solid primary filled active appearance (white text on filled bg)
    function isVisuallySelected(el) {
      if (!el) return false;
      if (el.classList.contains("active") || el.classList.contains("btn-primary") || el.classList.contains("tab-active") || el.getAttribute("aria-selected") === "true") {
        return true;
      }
      const cs = getComputedStyle(el);
      const col = cs.color || "";
      const bg = cs.backgroundColor || "";
      const isWhiteTxt = col.includes("255, 255, 255");
      const hasSolidBg = bg && bg !== "rgba(0, 0, 0, 0)" && !bg.includes("255, 255, 255");
      return isWhiteTxt && hasSolidBg;
    }

    // HARD BLOCK: If Dashboard tab is visually active OR user didn't open Bot Center -> NEVER mount on Dashboard!
    if (isVisuallySelected(dashBtn)) return false;
    if (isVisuallySelected(botBtn)) return true;
    return _ownerClickedTab === "bot_center";
  }

  function renderCommandScreenHtml(data) {
    if (!data) {
      return `<div class="muted small" style="text-align:center;padding:18px;color:#94a3b8">Tap any digital command button above to stream live telemetry.</div>`;
    }
    const ledCls = data.status_led === "ONLINE" ? "" : (data.status_led === "STANDBY" ? "standby" : "warn");
    const kpis = (data.kpis || []).map((k) => `
      <div class="v20-hud-kpi">
        <div class="v20-hud-kpi-lbl">${esc(k.label)}</div>
        <div class="v20-hud-kpi-val ${esc(k.tone || "")}">${esc(k.value)}</div>
        <div class="v20-hud-kpi-sub">${esc(k.sub || "")}</div>
      </div>`).join("");

    const bars = (data.bars || []).length ? `
      <div class="v20-bars">
        ${data.bars.map((b) => `
          <div class="v20-bar-row">
            <div class="v20-bar-head">
              <span>${esc(b.label)}</span>
              <span style="font-family:ui-monospace,monospace;color:#cbd5e1">${esc(b.value)} <span style="color:#64748b;font-weight:600">(${esc(b.meta || "")})</span></span>
            </div>
            <div class="v20-bar-track"><div class="v20-bar-fill" style="width:${Math.max(3, Math.min(100, Number(b.pct) || 0))}%;background:${esc(b.color || "#06b6d4")}"></div></div>
          </div>`).join("")}
      </div>` : "";

    const rows = (data.rows || []).length ? `
      <div style="display:flex;flex-direction:column;gap:6px">
        <div style="font-family:ui-monospace,monospace;font-size:10.5px;font-weight:800;letter-spacing:0.7px;color:#94a3b8;text-transform:uppercase">${esc(data.rows_title || "Live Telemetry")}</div>
        <div class="v20-rows">
          ${data.rows.map((r) => `
            <div class="v20-row-item">
              <div style="min-width:0">
                <div style="font-size:12.5px;font-weight:700;color:#f1f5f9;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(r.title)}</div>
                ${r.sub ? `<div style="font-size:11px;color:#94a3b8;margin-top:1px">${esc(r.sub)}</div>` : ""}
              </div>
              <span class="v20-row-badge ${esc(r.tone || "")}">${esc(r.right || "")}</span>
            </div>`).join("")}
        </div>
      </div>` : "";

    return `
      <div class="v20-screen-bar">
        <div style="display:flex;align-items:center;gap:8px;min-width:0">
          <span class="v20-led ${ledCls}"></span>
          <div>
            <div style="font-size:13.5px;font-weight:900;color:#ffffff">${esc(data.title)}</div>
            <div style="font-family:ui-monospace,monospace;font-size:10.5px;color:#64748b">${esc(data.updated_at || "")} · ${esc(data.status_text || "")}</div>
          </div>
        </div>
        <div class="row-wrap" style="gap:6px">
          <button type="button" class="v20-ghost-dark" id="v20-cmd-copy">📋 Copy</button>
          <button type="button" class="v20-ghost-dark" id="v20-cmd-refresh">🔄 Live Refresh</button>
        </div>
      </div>
      ${kpis ? `<div class="v20-hud-kpis">${kpis}</div>` : ""}
      ${bars}
      ${rows}
      ${data.note ? `<div style="font-size:11px;color:#64748b">${esc(data.note)}</div>` : ""}`;
  }

  async function mountDigitalBotDeck() {
    const vr = $("view-root");
    if (!vr) return;
    const inOwner = vr.textContent.includes("Owner Command Studio");
    if (!inOwner) {
      _wasInOwnerStudio = false;
      _ownerClickedTab = "dashboard";
      return;
    }
    if (!_wasInOwnerStudio) {
      _wasInOwnerStudio = true;
      _ownerClickedTab = "dashboard";
    }

    if (!isOwnerBotCenterStrictlyActive(vr)) {
      const stray = $("v20-digital-bot-deck");
      if (stray) stray.remove();
      return;
    }
    if ($("v20-digital-bot-deck")) return;

    const anchorCard = Array.from(vr.querySelectorAll(".card")).find(
      (c) =>
        (c.textContent || "").includes("/livequestions") ||
        (c.textContent || "").includes("/qaudit") ||
        (c.textContent || "").includes("/aikeystatus")
    );
    const parentStack = anchorCard ? anchorCard.parentElement : (vr.querySelector(".stack") || vr);
    if (!parentStack) return;

    const deck = document.createElement("div");
    deck.id = "v20-digital-bot-deck";
    deck.className = "v20-deck";
    deck.innerHTML = `
      <div class="v20-deck-head">
        <div>
          <div class="v20-deck-title">⚡ DIGITAL BOT TELEMETRY DECK</div>
          <div style="font-size:11.5px;color:#94a3b8;margin-top:2px">Real-time SQLite, AI Guard, API Key Pool &amp; Scheduler Console</div>
        </div>
        <span class="v20-live-chip"><span class="v20-led"></span>LIVE SERVER</span>
      </div>
      <div class="v20-cmd-grid" id="v20-cmd-grid"></div>
      <div class="v20-screen" id="v20-cmd-screen">
        <div class="muted small" style="text-align:center;padding:16px;color:#94a3b8">⚡ Connecting to live telemetry...</div>
      </div>`;

    if (anchorCard) {
      parentStack.insertBefore(deck, anchorCard);
      if ((anchorCard.textContent || "").includes("/livequestions") && (anchorCard.textContent || "").includes("/aikeystatus")) {
        anchorCard.style.display = "none";
      }
    } else {
      parentStack.appendChild(deck);
    }

    function drawButtons() {
      const grid = $("v20-cmd-grid");
      if (!grid) return;
      const cmds = (_deckCache && _deckCache.commands) || {};
      grid.innerHTML = CMD_SPECS.map((sp) => {
        const st = cmds[sp.key] || {};
        const ledCls = st.status_led === "ONLINE" ? "" : (st.status_led === "STANDBY" ? "standby" : (st.status_led === "WARN" ? "warn" : ""));
        return `
          <button type="button" class="v20-cmd-btn ${_activeCmd === sp.key ? "active" : ""}" style="--v20-accent:${sp.accent}" data-v20-cmd="${sp.key}">
            <div class="v20-cmd-top">
              <span class="v20-cmd-ico">${sp.icon}</span>
              <span class="v20-led ${ledCls}"></span>
            </div>
            <div class="v20-cmd-val">${esc(st.badge_val || "•••")}</div>
            <div>
              <div class="v20-cmd-tag">${esc(sp.tag)}</div>
              <div class="v20-cmd-sub">${esc(sp.label)}</div>
            </div>
          </button>`;
      }).join("");

      grid.querySelectorAll("[data-v20-cmd]").forEach((btn) => {
        btn.onclick = () => { haptic("medium"); selectCmd(btn.dataset.v20Cmd, true); };
      });
    }

    async function selectCmd(cmdKey, force = false) {
      _activeCmd = cmdKey;
      drawButtons();
      const scr = $("v20-cmd-screen");
      if (!scr) return;
      if (!force && _cmdCache[cmdKey]) {
        scr.innerHTML = renderCommandScreenHtml(_cmdCache[cmdKey]);
        wireScreenActions(cmdKey);
        return;
      }
      scr.innerHTML = `<div class="muted small" style="text-align:center;padding:18px;color:#38bdf8">⚡ Streaming /${esc(cmdKey)} telemetry...</div>`;
      try {
        const data = await api(`/api/owner/v20/cmd/${encodeURIComponent(cmdKey)}`);
        _cmdCache[cmdKey] = data;
        if (_deckCache && _deckCache.commands) {
          _deckCache.commands[cmdKey] = { badge_val: data.badge_val, status_led: data.status_led, status_text: data.status_text };
          drawButtons();
        }
        if ($("v20-cmd-screen")) {
          $("v20-cmd-screen").innerHTML = renderCommandScreenHtml(data);
          wireScreenActions(cmdKey);
        }
      } catch (err) {
        if ($("v20-cmd-screen")) $("v20-cmd-screen").innerHTML = `<div style="color:#fb7185;font-size:12.5px;padding:12px">❌ ${esc(err.message)}</div>`;
      }
    }

    function wireScreenActions(cmdKey) {
      $("v20-cmd-refresh")?.addEventListener("click", () => { haptic("light"); selectCmd(cmdKey, true); });
      $("v20-cmd-copy")?.addEventListener("click", () => {
        const d = _cmdCache[cmdKey];
        if (!d) return;
        const lines = [
          d.title,
          `Status: ${d.status_text} (${d.updated_at})`,
          ...(d.kpis || []).map((k) => `• ${k.label}: ${k.value} (${k.sub})`),
          ...(d.bars || []).map((b) => `• ${b.label}: ${b.value} (${b.meta})`),
        ];
        navigator.clipboard?.writeText(lines.join("\n")).then(() => toast("📋 Telemetry report copied!")).catch(() => toast("Copy unavailable"));
      });
    }

    drawButtons();
    try { _deckCache = await api("/api/owner/v20/deck"); drawButtons(); } catch (_) {}
    selectCmd(_activeCmd, true);
  }

  // ============================================================================
  // FEATURE 2: OWNER PDF RENAME (UPLOAD-TIME + EXISTING PDFs)
  // ============================================================================
  function cleanFilenameToTitle(fname) {
    return String(fname || "").replace(/\.pdf$/i, "").replace(/[_\-]+/g, " ").replace(/\s+/g, " ").trim();
  }

  function enhanceOwnerPdfStudio() {
    const vr = $("view-root");
    if (!vr || !vr.textContent.includes("Upload PDF to In-App Reader Store")) return;

    const fileInput = vr.querySelector('input[type="file"]');
    const titleInput = Array.from(vr.querySelectorAll('input[type="text"], input:not([type])')).find(
      (inp) => (inp.placeholder || "").toLowerCase().includes("pdf title")
    );

    if (fileInput && titleInput && !fileInput.dataset.v20RenameHooked) {
      fileInput.dataset.v20RenameHooked = "1";
      const helper = document.createElement("div");
      helper.className = "v20-upload-renamer";
      helper.innerHTML = `
        <div class="row-between" style="gap:8px">
          <span class="xs bold" id="v20-up-file-lbl" style="color:var(--primary)">✏️ Smart Rename: Select a PDF to auto-fill &amp; edit title before upload</span>
          <span class="xs muted" id="v20-up-size-lbl"></span>
        </div>
        <div class="v20-chip-row">
          <button type="button" class="v20-mini-chip" data-v20-suf=" 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴">+ 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴</button>
          <button type="button" class="v20-mini-chip" data-v20-suf=" NCERT">+ NCERT</button>
          <button type="button" class="v20-mini-chip" data-v20-suf=" PYQ">+ PYQ</button>
          <button type="button" class="v20-mini-chip" data-v20-suf=" 500Q">+ 500Q</button>
          <button type="button" class="v20-mini-chip" data-v20-suf=" Short Notes">+ Short Notes</button>
          <button type="button" class="v20-mini-chip" data-v20-act="upper">UPPER</button>
          <button type="button" class="v20-mini-chip" data-v20-act="clear">Clear</button>
        </div>`;
      titleInput.insertAdjacentElement("afterend", helper);

      fileInput.addEventListener("change", () => {
        const f = fileInput.files && fileInput.files[0];
        if (!f) return;
        const suggested = cleanFilenameToTitle(f.name);
        titleInput.value = suggested;
        titleInput.dispatchEvent(new Event("input", { bubbles: true }));
        titleInput.focus();
        const szMB = f.size >= 1024 * 1024 ? `${(f.size / (1024 * 1024)).toFixed(2)} MB` : `${Math.round(f.size / 1024)} KB`;
        if ($("v20-up-file-lbl")) $("v20-up-file-lbl").textContent = `✏️ Ready to rename: "${suggested}"`;
        if ($("v20-up-size-lbl")) $("v20-up-size-lbl").textContent = szMB;
        toast("✏️ Filename auto-filled — edit title & tap Upload!");
      });
      helper.querySelectorAll("[data-v20-suf]").forEach((b) => {
        b.onclick = () => {
          const suf = b.dataset.v20Suf || "";
          const cur = (titleInput.value || "").trim();
          if (!cur.includes(suf.trim())) { titleInput.value = (cur + suf).trim(); titleInput.dispatchEvent(new Event("input", { bubbles: true })); }
          titleInput.focus();
        };
      });
      helper.querySelector('[data-v20-act="upper"]').onclick = () => { titleInput.value = (titleInput.value || "").toUpperCase(); titleInput.dispatchEvent(new Event("input", { bubbles: true })); };
      helper.querySelector('[data-v20-act="clear"]').onclick = () => { titleInput.value = ""; titleInput.focus(); };
    }

    const pdfRows = Array.from(vr.querySelectorAll(".card")).filter((c) => {
      if (c.textContent.includes("Upload PDF to In-App Reader Store")) return false;
      return Array.from(c.querySelectorAll("button")).some((b) => (b.textContent || "").includes("Price"));
    });

    pdfRows.forEach((rowCard) => {
      if (rowCard.querySelector(".v20-rename-btn")) return;
      const priceBtn = Array.from(rowCard.querySelectorAll("button")).find((b) => (b.textContent || "").includes("Price"));
      if (!priceBtn || !priceBtn.parentElement) return;
      const titleNode = rowCard.querySelector(".bold, strong, h4, h3");
      const currentTitle = titleNode ? (titleNode.textContent || "").trim() : "";
      const pdfIdAttr = rowCard.dataset.pdfId || priceBtn.dataset.pdfId || priceBtn.dataset.id || "";
      const rbtn = document.createElement("button");
      rbtn.type = "button";
      rbtn.className = "v20-rename-btn";
      rbtn.textContent = "✏️ Rename";
      rbtn.onclick = (e) => { e.stopPropagation(); openPdfRenameModal(pdfIdAttr, titleNode ? titleNode.textContent.trim() : currentTitle, titleNode); };
      priceBtn.parentElement.insertBefore(rbtn, priceBtn);
    });
  }

  async function openPdfRenameModal(pdfId, currentTitle, titleNodeEl) {
    haptic("light");
    const data = await fetchPdfsData(true);
    const matched = (data.pdfs || []).find((x) => (pdfId && String(x.id) === String(pdfId)) || x.title.trim().toLowerCase() === currentTitle.trim().toLowerCase());
    const curSubj = matched ? matched.subject : "";
    const curCat = matched ? matched.category : "";
    const resolvedId = matched ? matched.id : pdfId;

    openModal(`
      <div class="stack" style="gap:11px">
        <div class="row-between">
          <div><h3 class="section-title">✏️ Rename PDF</h3><div class="muted xs">Updates live across Store, Library &amp; Owner Studio</div></div>
          <button type="button" class="btn btn-ghost btn-sm" id="v20-rn-x">✕</button>
        </div>
        <label class="stack" style="gap:5px">
          <span class="xs bold muted">NEW PDF TITLE</span>
          <input class="input" id="v20-rn-title" value="${esc(currentTitle)}" placeholder="Enter new PDF title..." />
        </label>
        <div class="v20-chip-row">
          <button type="button" class="v20-mini-chip" data-rn-suf=" 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴">+ 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴</button>
          <button type="button" class="v20-mini-chip" data-rn-suf=" NCERT">+ NCERT</button>
          <button type="button" class="v20-mini-chip" data-rn-suf=" PYQ">+ PYQ</button>
          <button type="button" class="v20-mini-chip" data-rn-suf=" 500Q">+ 500Q</button>
          <button type="button" class="v20-mini-chip" data-rn-suf=" Notes">+ Notes</button>
        </div>
        <div class="grid-2">
          <label class="stack" style="gap:4px">
            <span class="xs bold muted">SUBJECT</span>
            <select class="input" id="v20-rn-subj">
              <option value="">Keep current (${esc(curSubj || "Default")})</option>
              ${["Physics", "Chemistry", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology", "Biology", "Mathematics", "General"].map(
                (s) => `<option value="${s}" ${curSubj.toLowerCase() === s.toLowerCase() ? "selected" : ""}>${s}</option>`
              ).join("")}
            </select>
          </label>
          <label class="stack" style="gap:4px">
            <span class="xs bold muted">CATEGORY</span>
            <select class="input" id="v20-rn-cat">
              <option value="">Keep current (${esc(curCat || "Default")})</option>
              ${["Notes", "Q-banks", "PYQ", "Formula Sheet", "Bundles", "Mind Map", "NCERT"].map(
                (c) => `<option value="${c}" ${curCat.toLowerCase() === c.toLowerCase() ? "selected" : ""}>${c}</option>`
              ).join("")}
            </select>
          </label>
        </div>
        <div class="row-between" style="margin-top:4px">
          <button type="button" class="btn btn-ghost btn-sm" id="v20-rn-cancel">Cancel</button>
          <button type="button" class="btn btn-primary btn-sm" id="v20-rn-save">💾 Save New Name</button>
        </div>
      </div>`);

    const inp = $("v20-rn-title");
    inp?.focus(); inp?.select();
    $("v20-rn-x").onclick = closeModal;
    $("v20-rn-cancel").onclick = closeModal;
    document.querySelectorAll("[data-rn-suf]").forEach((b) => {
      b.onclick = () => { const suf = b.dataset.rnSuf || ""; if (inp && !inp.value.includes(suf.trim())) inp.value = (inp.value.trim() + suf).trim(); inp?.focus(); };
    });
    $("v20-rn-save").onclick = async () => {
      const newTitle = (inp?.value || "").trim();
      if (!newTitle) { toast("Please enter a valid PDF name."); return; }
      const btn = $("v20-rn-save");
      btn.disabled = true; btn.textContent = "⏳ Saving...";
      try {
        const res = await api("/api/owner/v20/pdfs/rename", {
          method: "POST",
          body: { pdf_id: resolvedId || null, old_title: currentTitle, new_title: newTitle, new_subject: $("v20-rn-subj")?.value || "", new_category: $("v20-rn-cat")?.value || "" },
        });
        _pdfsResp = null;
        if (titleNodeEl && res.pdf && res.pdf.title) titleNodeEl.textContent = res.pdf.title;
        toast("✅ PDF renamed to: " + (res.pdf?.title || newTitle));
        closeModal();
      } catch (err) { toast("❌ " + err.message); btn.disabled = false; btn.textContent = "💾 Save New Name"; }
    };
  }

  // ============================================================================
  // FEATURE 3: TRANSPARENT USER-NAME WATERMARK PDF VIEWER (VIEW LAYER ONLY!)
  // ============================================================================
  function buildWatermarkSvgDataUrl(user, isDark) {
    const name = String(user?.first_name || "ELISHA Scholar").slice(0, 26);
    const idTag = user?.username ? `@${user.username}` : (user?.user_id ? `ID ${user.user_id}` : "VERIFIED");
    const color = isDark ? "%2338bdf8" : "%23334155";
    const subCol = isDark ? "%2394a3b8" : "%234f46e5";
    const safeName = encodeURIComponent(name);
    const safeSub = encodeURIComponent(`${idTag} · ✨ELISHA ACADEMY`);
    const svg =
      `<svg xmlns='http://www.w3.org/2000/svg' width='310' height='210' viewBox='0 0 310 210'>` +
      `<g transform='translate(155 105) rotate(-26)'>` +
      `<text x='0' y='-6' text-anchor='middle' font-family='system-ui,-apple-system,sans-serif' font-size='21' font-weight='800' fill='${color}' letter-spacing='0.8'>${safeName}</text>` +
      `<text x='0' y='16' text-anchor='middle' font-family='ui-monospace,monospace' font-size='11' font-weight='700' fill='${subCol}' letter-spacing='0.7'>${safeSub}</text>` +
      `</g></svg>`;
    return `url("data:image/svg+xml,${svg}")`;
  }

  function isPdfViewerOpen(ov) {
    if (!ov || ov.classList.contains("hidden")) return false;
    const txt = (ov.textContent || "").toLowerCase();
    if (
      txt.includes("nta exam") || txt.includes("section blueprint") || txt.includes("launch nta") ||
      txt.includes("practice chapters") || txt.includes("review answers") || txt.includes("keep going") ||
      txt.includes("ai pdf sent") || txt.includes("back to home") || txt.includes("retry ")
    ) {
      return false;
    }
    if (Date.now() < _pdfReaderExpectedUntil) return true;
    if (ov.querySelector('iframe[src*="pdf"], embed[type*="pdf"], object[type*="pdf"], .pdf-stage, .pdf-pages, .pdf-canvas-wrap, #pdf-pages, #pdf-canvas-container, [id*="pdf-"], [class*="pdf-"]')) {
      return true;
    }
    const hasCanvas = !!ov.querySelector("canvas");
    return hasCanvas && (txt.includes("page") || txt.includes("pdf") || txt.includes("zoom") || txt.includes("reader") || txt.includes("bookmark"));
  }

  async function syncTransparentPdfWatermark() {
    const ov = $("overlay-root");
    if (!ov) return;
    if (!isPdfViewerOpen(ov)) {
      ov.classList.remove("v20-pdf-glass", "v20-pdf-paper", "v20-pdf-night", "v20-wm-strong", "v20-wm-soft");
      $("v20-pdf-wm-layer")?.remove();
      $("v20-pdf-toolbar")?.remove();
      return;
    }
    const user = await loadUserInfo();
    const isDark = document.documentElement.getAttribute("data-theme") !== "light" || _wmMode === "night";
    ov.classList.add("v20-pdf-glass");
    ov.classList.toggle("v20-pdf-paper", _wmMode === "paper");
    ov.classList.toggle("v20-pdf-night", _wmMode === "night");
    ov.classList.toggle("v20-wm-strong", _wmStrength === "strong");
    ov.classList.toggle("v20-wm-soft", _wmStrength === "soft");

    let wm = $("v20-pdf-wm-layer");
    if (!wm) { wm = document.createElement("div"); wm.id = "v20-pdf-wm-layer"; ov.appendChild(wm); }
    wm.style.backgroundImage = buildWatermarkSvgDataUrl(user, isDark);

    let tb = $("v20-pdf-toolbar");
    if (!tb) { tb = document.createElement("div"); tb.id = "v20-pdf-toolbar"; tb.className = "v20-pdf-toolbar"; ov.appendChild(tb); }
    tb.innerHTML = `
      <button type="button" class="v20-ptb-btn ${_wmMode === "glass" ? "active" : ""}" data-pm="glass">✨ Glass</button>
      <button type="button" class="v20-ptb-btn ${_wmMode === "paper" ? "active" : ""}" data-pm="paper">📄 Paper</button>
      <button type="button" class="v20-ptb-btn ${_wmMode === "night" ? "active" : ""}" data-pm="night">🌙 Night</button>
      <button type="button" class="v20-ptb-btn" id="v20-wm-cyc">💧 ${_wmStrength === "strong" ? "Bold" : (_wmStrength === "soft" ? "Soft" : "WM")}</button>`;
    tb.querySelectorAll("[data-pm]").forEach((b) => { b.onclick = () => { haptic("light"); _wmMode = b.dataset.pm; syncTransparentPdfWatermark(); }; });
    $("v20-wm-cyc").onclick = () => {
      haptic("light");
      _wmStrength = _wmStrength === "normal" ? "strong" : (_wmStrength === "strong" ? "soft" : "normal");
      syncTransparentPdfWatermark();
    };
  }

  // ============================================================================
  // FEATURE 4: ADVANCED STORE (NO READ BUTTON — ONLY ADD TO CART & SAVE TO LIBRARY)
  //            + ADVANCED LIBRARY PRO (GRID/LIST, PIN, RECENTLY READ, TRANSPARENT READER)
  // ============================================================================
  function detectStoreOrLibraryView(vr) {
    if (!vr) return null;
    if (vr.textContent.includes("Owner Command Studio")) return null;
    const searchInp = vr.querySelector('input[type="text"], input[type="search"], input:not([type])');
    const ph = searchInp ? (searchInp.placeholder || "").toLowerCase() : "";
    if (ph.includes("search notes") || ph.includes("q-banks")) return "store";
    if (ph.includes("search your library")) return "library";

    // Fallback via first heading element inside #view-root
    const heading = vr.querySelector("h1, h2, .page-title");
    const htxt = heading ? (heading.textContent || "").trim().toLowerCase() : "";
    if (htxt === "store" || htxt.includes("pdf store")) return "store";
    if (htxt === "library" || htxt.includes("my library")) return "library";
    return null;
  }

  function findOriginalActionButton(nativeWrap, pdfTitle, preferredLabels = []) {
    if (!nativeWrap) return null;
    const target = String(pdfTitle || "").trim().toLowerCase();
    const btns = Array.from(nativeWrap.querySelectorAll("button"));
    // First search inside the closest card matching pdfTitle
    for (let i = 0; i < btns.length; i++) {
      const b = btns[i];
      const card = b.closest(".card, .pdf-card, .store-card, .lib-card, div");
      if (!card) continue;
      // Walk up a couple levels to find item container
      let box = b.parentElement;
      for (let d = 0; d < 4 && box && box !== nativeWrap; d++) {
        const ctxt = (box.textContent || "").toLowerCase();
        if (ctxt.includes(target)) {
          const btxt = (b.textContent || "").toLowerCase();
          if (!preferredLabels.length || preferredLabels.some((lbl) => btxt.includes(lbl))) {
            return b;
          }
        }
        box = box.parentElement;
      }
    }
    return null;
  }

  function openCartDrawer(pdfs, state, nativeWrap, onRefresh) {
    haptic("light");
    const cartSet = new Set(state.cart_keys || []);
    const items = (pdfs || []).filter((p) => cartSet.has(String(p.id)));
    const freeItems = items.filter((p) => p.is_free);
    const paidItems = items.filter((p) => !p.is_free);
    const totalInr = paidItems.reduce((a, p) => a + (Number(p.price_inr) || 0), 0);
    const totalStars = paidItems.reduce((a, p) => a + (Number(p.price_stars) || 0), 0);

    openModal(`
      <div class="stack" style="gap:12px">
        <div class="row-between">
          <div>
            <h3 class="section-title">🛒 Your Study Cart (${items.length})</h3>
            <div class="muted xs">Save free PDFs directly to Library or checkout paid notes</div>
          </div>
          <button type="button" class="btn btn-ghost btn-sm" id="v20-cart-x">✕</button>
        </div>

        ${items.length ? `
          <div class="stack" style="gap:8px;max-height:46vh;overflow-y:auto">
            ${items.map((p) => `
              <div class="v20-cart-item">
                <div style="min-width:0;flex:1">
                  <div class="bold small" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(p.title)}</div>
                  <div class="muted xs">${esc(p.subject)} · ${esc(p.category)}${p.size_label ? ` · ${esc(p.size_label)}` : ""}</div>
                </div>
                <span class="v20-price-tag ${p.is_free ? "free" : "paid"}">${p.is_free ? "FREE" : (p.price_inr ? `₹${p.price_inr}` : `⭐ ${p.price_stars}`)}</span>
                <button type="button" class="btn btn-ghost btn-sm" data-cart-rm="${esc(p.id)}" style="padding:4px 8px">✕</button>
              </div>`).join("")}
          </div>

          <div class="card" style="padding:11px 13px;background:var(--card-2)">
            <div class="row-between small">
              <span class="muted bold">Free PDFs (${freeItems.length})</span>
              <span class="bold" style="color:#10b981">₹0 (Save to Library)</span>
            </div>
            ${paidItems.length ? `
              <div class="row-between small" style="margin-top:5px">
                <span class="muted bold">Paid PDFs (${paidItems.length})</span>
                <span class="bold">${totalInr ? `₹${totalInr}` : ""}${totalInr && totalStars ? " / " : ""}${totalStars ? `⭐ ${totalStars}` : ""}</span>
              </div>` : ""}
          </div>

          <div class="stack" style="gap:8px">
            ${freeItems.length ? `<button type="button" class="v20-act-main save" id="v20-cart-save-free">📥 Save All ${freeItems.length} Free PDF${freeItems.length > 1 ? "s" : ""} to Library</button>` : ""}
            ${paidItems.length ? `<button type="button" class="v20-act-main cart-add" id="v20-cart-buy-paid">💳 Unlock Paid PDF (${esc(paidItems[0].title.slice(0, 22))}…)</button>` : ""}
            <button type="button" class="btn btn-ghost btn-sm" id="v20-cart-clr">🗑️ Clear Cart</button>
          </div>
        ` : `
          <div class="stack" style="align-items:center;text-align:center;padding:24px 10px;gap:8px">
            <div style="font-size:38px">🛒</div>
            <div class="bold">Your Cart is Empty</div>
            <div class="muted small">Tap <b>Add to Cart</b> or <b>Save to Library</b> on any study PDF in the Store.</div>
            <button type="button" class="btn btn-primary btn-sm" id="v20-cart-ok">Browse Store</button>
          </div>
        `}
      </div>`);

    $("v20-cart-x").onclick = closeModal;
    $("v20-cart-ok")?.addEventListener("click", closeModal);

    document.querySelectorAll("[data-cart-rm]").forEach((btn) => {
      btn.onclick = async () => {
        haptic("light");
        try {
          const st = await api("/api/v20/cart", { method: "POST", body: { action: "remove", pdf_key: btn.dataset.cartRm } });
          if (_pdfsResp) _pdfsResp.state = st;
          onRefresh();
          openCartDrawer(pdfs, st, nativeWrap, onRefresh);
        } catch (e) { toast("❌ " + e.message); }
      };
    });

    $("v20-cart-clr")?.addEventListener("click", async () => {
      try {
        const st = await api("/api/v20/cart", { method: "POST", body: { action: "clear" } });
        if (_pdfsResp) _pdfsResp.state = st;
        toast("🗑️ Cart cleared");
        closeModal();
        onRefresh();
      } catch (e) { toast("❌ " + e.message); }
    });

    $("v20-cart-save-free")?.addEventListener("click", async () => {
      try {
        const keys = freeItems.map((p) => String(p.id));
        const st = await api("/api/v20/cart", { method: "POST", body: { action: "save_free_bulk", bulk_keys: keys } });
        if (_pdfsResp) _pdfsResp.state = st;
        haptic("medium");
        toast(`✅ Saved ${keys.length} PDF${keys.length > 1 ? "s" : ""} to your Library!`);
        closeModal();
        onRefresh();
      } catch (e) { toast("❌ " + e.message); }
    });

    $("v20-cart-buy-paid")?.addEventListener("click", () => {
      const firstPaid = paidItems[0];
      closeModal();
      const origBtn = findOriginalActionButton(nativeWrap, firstPaid.title, ["unlock", "buy", "pay", "₹", "⭐"]);
      if (origBtn) origBtn.click();
      else toast("Tap Buy on the PDF card to complete checkout.");
    });
  }

  async function mountAdvancedStore(vr) {
    if (vr.querySelector("#v20-pro-store-root")) return;

    // Wrap original Store DOM cleanly & keep hidden so original paid-checkout handlers stay alive
    const nativeWrap = document.createElement("div");
    nativeWrap.id = "v20-native-store-hidden";
    nativeWrap.style.display = "none";
    while (vr.firstChild) nativeWrap.appendChild(vr.firstChild);

    const proRoot = document.createElement("div");
    proRoot.id = "v20-pro-store-root";
    proRoot.className = "v20-pro-shell";
    proRoot.innerHTML = `<div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading Digital Store...</div></div>`;
    vr.appendChild(nativeWrap);
    vr.appendChild(proRoot);

    const data = await fetchPdfsData(true);
    if (!$("v20-pro-store-root")) return;

    function renderStore() {
      const pdfs = (data && data.pdfs) || [];
      const st = (data && data.state) || { saved_keys: [], cart_keys: [], removed_keys: [] };
      const savedSet = new Set(st.saved_keys || []);
      const cartSet = new Set(st.cart_keys || []);

      const freeCount = pdfs.filter((p) => p.is_free).length;
      const paidCount = pdfs.length - freeCount;
      const savedCount = pdfs.filter((p) => savedSet.has(String(p.id)) || p.purchased).length;

      const cats = ["all", ...Array.from(new Set(pdfs.map((p) => p.category).filter(Boolean)))];
      const subjs = ["all", ...Array.from(new Set(pdfs.map((p) => p.subject).filter(Boolean)))];

      const qLow = _storeUI.q.trim().toLowerCase();
      let filtered = pdfs.filter((p) => {
        if (qLow && !`${p.title} ${p.subject} ${p.category}`.toLowerCase().includes(qLow)) return false;
        if (_storeUI.cat !== "all" && p.category.toLowerCase() !== _storeUI.cat.toLowerCase()) return false;
        if (_storeUI.subj !== "all" && p.subject.toLowerCase() !== _storeUI.subj.toLowerCase()) return false;
        if (_storeUI.price === "free" && !p.is_free) return false;
        if (_storeUI.price === "paid" && p.is_free) return false;
        return true;
      });
      if (_storeUI.sort === "az") filtered = filtered.slice().sort((a, b) => a.title.localeCompare(b.title));

      proRoot.innerHTML = `
        <div class="v20-shelf-hero store">
          <div class="v20-hero-top">
            <div>
              <div style="font-size:11px;font-weight:900;letter-spacing:0.9px;color:#38bdf8;text-transform:uppercase">✨ ELISHA DIGITAL BOOKSTORE</div>
              <div style="font-size:22px;font-weight:900;margin-top:2px;letter-spacing:-0.3px">NEET Notes, Q-Banks &amp; Modules</div>
              <div style="font-size:12.5px;opacity:0.84;margin-top:3px">Add to Cart or Save to Library — read smoothly inside your Library with Watermark Reader.</div>
            </div>
            <div class="v20-hero-actions">
              <button type="button" class="v20-hero-btn cart" id="v20-open-cart">🛒 Cart <span class="v20-cnt-pill">${cartSet.size}</span></button>
              <button type="button" class="v20-hero-btn" id="v20-go-lib">📚 Library <span class="v20-cnt-pill">${savedCount}</span></button>
            </div>
          </div>

          <div class="v20-shelf-kpis">
            <div class="v20-shelf-kpi"><div class="v20-shelf-kpi-v">${pdfs.length}</div><div class="v20-shelf-kpi-l">Total Catalog</div></div>
            <div class="v20-shelf-kpi"><div class="v20-shelf-kpi-v">${freeCount}</div><div class="v20-shelf-kpi-l">Free PDFs</div></div>
            <div class="v20-shelf-kpi"><div class="v20-shelf-kpi-v">${paidCount}</div><div class="v20-shelf-kpi-l">Premium Packs</div></div>
            <div class="v20-shelf-kpi"><div class="v20-shelf-kpi-v">${cartSet.size}</div><div class="v20-shelf-kpi-l">In Your Cart</div></div>
          </div>

          <div class="v20-search-row">
            <input type="text" class="v20-search-input" id="v20-st-q" value="${esc(_storeUI.q)}" placeholder="🔍 Search notes, Q-banks, chapters, subjects..." />
          </div>
        </div>

        <div class="v20-toolbar-card">
          <div class="v20-seg-tabs">
            ${cats.map((c) => `<button type="button" class="v20-seg-btn ${_storeUI.cat.toLowerCase() === c.toLowerCase() ? "active" : ""}" data-st-cat="${esc(c)}">${c === "all" ? "All Categories" : esc(c)}</button>`).join("")}
          </div>
          <div class="v20-sub-row">
            <div class="v20-seg-tabs" style="flex:1">
              ${subjs.map((s) => `<button type="button" class="v20-seg-btn ${_storeUI.subj.toLowerCase() === s.toLowerCase() ? "active" : ""}" data-st-subj="${esc(s)}" style="border-radius:999px;padding:4px 11px;font-size:11.5px">${s === "all" ? "All Subjects" : esc(s)}</button>`).join("")}
            </div>
            <div class="v20-view-toggle">
              <button type="button" class="v20-vt-btn ${_storeUI.price === "all" ? "active" : ""}" data-st-pr="all">All</button>
              <button type="button" class="v20-vt-btn ${_storeUI.price === "free" ? "active" : ""}" data-st-pr="free">Free</button>
              <button type="button" class="v20-vt-btn ${_storeUI.price === "paid" ? "active" : ""}" data-st-pr="paid">Paid</button>
            </div>
          </div>
        </div>

        ${filtered.length ? `
          <div class="v20-book-grid">
            ${filtered.map((p) => {
              const pid = String(p.id);
              const isSaved = savedSet.has(pid) || p.purchased;
              const inCart = cartSet.has(pid);
              const cv = coverGradientForSubject(p.subject + " " + p.title);
              return `
                <div class="v20-book-card">
                  <div class="v20-cover-top" style="background:${cv.bg}">
                    <div class="v20-cover-badges">
                      <span class="v20-cpill">${cv.ico} ${esc(p.category || "Notes")}</span>
                      ${p.pages ? `<span class="v20-cpill">${p.pages}p</span>` : (p.size_label ? `<span class="v20-cpill">${esc(p.size_label)}</span>` : "")}
                    </div>
                    <div class="v20-cover-title">${esc(p.title)}</div>
                  </div>
                  <div class="v20-card-body">
                    <div class="v20-meta-line">
                      <span>${esc(p.subject)}${p.size_label ? ` · ${esc(p.size_label)}` : ""}</span>
                      <span class="v20-price-tag ${p.is_free ? "free" : "paid"}">${p.is_free ? "FREE" : (p.price_inr ? `₹${p.price_inr}` : `⭐ ${p.price_stars}`)}</span>
                    </div>

                    <!-- STORE ACTIONS: ZERO READ BUTTON — STRICTLY SAVE TO LIBRARY OR ADD TO CART -->
                    <div class="v20-card-actions">
                      ${p.is_free ? (
                        isSaved
                          ? `<button type="button" class="v20-act-main saved" data-st-go-lib="1">✅ Saved · Library →</button>`
                          : `<button type="button" class="v20-act-main save" data-st-save="${esc(pid)}" data-st-title="${esc(p.title)}">📥 Save to Library</button>`
                      ) : (
                        p.purchased
                          ? `<button type="button" class="v20-act-main saved" data-st-go-lib="1">✅ Owned · Library →</button>`
                          : `<button type="button" class="v20-act-main cart-add" data-st-cart="${esc(pid)}" data-st-title="${esc(p.title)}">${inCart ? "✓ In Cart · View" : "🛒 Add to Cart"}</button>`
                      )}
                      ${!isSaved && !p.purchased ? `
                        <button type="button" class="v20-act-ico ${inCart ? "in-cart" : ""}" data-st-cart-ico="${esc(pid)}" data-st-title="${esc(p.title)}" title="${inCart ? "Remove from Cart" : "Add to Cart"}">${inCart ? "✓" : "🛒"}</button>
                      ` : ""}
                    </div>
                  </div>
                </div>`;
            }).join("")}
          </div>
        ` : `
          <div class="card stack" style="align-items:center;text-align:center;padding:30px 16px">
            <div style="font-size:34px">🛍️</div>
            <div class="bold">No matching PDFs found</div>
            <div class="muted small">Try clearing search or changing subject filters.</div>
          </div>
        `}`;

      // Wire Store events
      $("v20-open-cart").onclick = () => openCartDrawer(data.pdfs, data.state, nativeWrap, renderStore);
      $("v20-go-lib").onclick = () => navigateToSidebarTab("library");
      $("v20-st-q").oninput = (e) => { _storeUI.q = e.target.value || ""; renderStore(); const inp = $("v20-st-q"); if (inp) { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); } };
      proRoot.querySelectorAll("[data-st-cat]").forEach((b) => { b.onclick = () => { _storeUI.cat = b.dataset.stCat; renderStore(); }; });
      proRoot.querySelectorAll("[data-st-subj]").forEach((b) => { b.onclick = () => { _storeUI.subj = b.dataset.stSubj; renderStore(); }; });
      proRoot.querySelectorAll("[data-st-pr]").forEach((b) => { b.onclick = () => { _storeUI.price = b.dataset.stPr; renderStore(); }; });
      proRoot.querySelectorAll("[data-st-go-lib]").forEach((b) => { b.onclick = () => navigateToSidebarTab("library"); });

      // Save Free PDF directly to Library
      proRoot.querySelectorAll("[data-st-save]").forEach((b) => {
        b.onclick = async () => {
          haptic("medium");
          b.disabled = true; b.textContent = "⏳ Saving...";
          try {
            const stNew = await api("/api/v20/library", { method: "POST", body: { action: "save", pdf_key: b.dataset.stSave, pdf_title: b.dataset.stTitle } });
            data.state = stNew;
            toast("📥 Saved to your Library! Open Library to read.");
            renderStore();
          } catch (err) { toast("❌ " + err.message); renderStore(); }
        };
      });

      // Paid PDF Add to Cart / View Cart
      proRoot.querySelectorAll("[data-st-cart]").forEach((b) => {
        b.onclick = async () => {
          const pid = b.dataset.stCart;
          if (new Set(data.state.cart_keys || []).has(pid)) {
            openCartDrawer(data.pdfs, data.state, nativeWrap, renderStore);
            return;
          }
          haptic("medium");
          try {
            const stNew = await api("/api/v20/cart", { method: "POST", body: { action: "add", pdf_key: pid, pdf_title: b.dataset.stTitle } });
            data.state = stNew;
            toast("🛒 Added to Cart!");
            renderStore();
          } catch (err) { toast("❌ " + err.message); }
        };
      });

      // Toggle Cart icon (works for both Free & Paid PDFs!)
      proRoot.querySelectorAll("[data-st-cart-ico]").forEach((b) => {
        b.onclick = async () => {
          haptic("light");
          const pid = b.dataset.stCartIco;
          const already = new Set(data.state.cart_keys || []).has(pid);
          try {
            const stNew = await api("/api/v20/cart", { method: "POST", body: { action: already ? "remove" : "add", pdf_key: pid, pdf_title: b.dataset.stTitle } });
            data.state = stNew;
            toast(already ? "Removed from Cart" : "🛒 Added to Cart!");
            renderStore();
          } catch (err) { toast("❌ " + err.message); }
        };
      });
    }

    renderStore();
  }

  async function mountAdvancedLibrary(vr) {
    if (vr.querySelector("#v20-pro-lib-root")) return;

    // Wrap original Library DOM cleanly & keep hidden so native Read Now buttons remain 100% wired!
    const nativeWrap = document.createElement("div");
    nativeWrap.id = "v20-native-lib-hidden";
    nativeWrap.style.display = "none";
    while (vr.firstChild) nativeWrap.appendChild(vr.firstChild);

    const proRoot = document.createElement("div");
    proRoot.id = "v20-pro-lib-root";
    proRoot.className = "v20-pro-shell";
    proRoot.innerHTML = `<div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading Personal Study Library...</div></div>`;
    vr.appendChild(nativeWrap);
    vr.appendChild(proRoot);

    const data = await fetchPdfsData(true);
    if (!$("v20-pro-lib-root")) return;

    function launchNativeRead(pdfObj) {
      haptic("medium");
      _pdfReaderExpectedUntil = Date.now() + 12000;
      api("/api/v20/library", { method: "POST", body: { action: "mark_read", pdf_key: String(pdfObj.id), pdf_title: pdfObj.title } })
        .then((stNew) => { data.state = stNew; })
        .catch(() => {});

      // PRIMARY PATH (v50): Directly launch built-in PDF.js Glass Reader (never breaks even when native DOM is empty!)
      if (typeof window.__ELISHA_OPEN_PDF__ === "function") {
        const readerItem = Object.assign({}, pdfObj, {
          can_read: pdfObj.can_read !== undefined ? !!pdfObj.can_read : !!(pdfObj.owned || pdfObj.purchased || pdfObj.is_free),
          has_local_pdf: pdfObj.has_local_pdf !== undefined ? !!pdfObj.has_local_pdf : true,
        });
        window.__ELISHA_OPEN_PDF__(readerItem);
        setTimeout(syncTransparentPdfWatermark, 120);
        setTimeout(syncTransparentPdfWatermark, 500);
        setTimeout(syncTransparentPdfWatermark, 1100);
        return;
      }

      // Secondary fallback: try hidden native Read button if present
      const origReadBtn = findOriginalActionButton(nativeWrap, pdfObj.title, ["read", "open", "view"]);
      if (origReadBtn) {
        origReadBtn.click();
        setTimeout(syncTransparentPdfWatermark, 120);
        setTimeout(syncTransparentPdfWatermark, 500);
        return;
      }

      const anyRead = Array.from(nativeWrap.querySelectorAll("button")).find((b) => /read/i.test(b.textContent || ""));
      if (anyRead) {
        anyRead.click();
        setTimeout(syncTransparentPdfWatermark, 120);
        return;
      }

      // Final emergency fallback: open native iframe viewer overlay directly
      const ov = $("overlay-root");
      if (ov) {
        const tgInit = tg && tg.initData ? `?initData=${encodeURIComponent(tg.initData)}` : "";
        const pdfUrl = `/api/pdf/file/${encodeURIComponent(pdfObj.id)}${tgInit}`;
        ov.classList.remove("hidden");
        ov.innerHTML = `
          <div class="pdf-pro-bar">
            <button class="btn btn-ghost btn-sm" id="v50-em-back">← Back</button>
            <div class="bold small">${esc(pdfObj.title)}</div>
            <div></div>
          </div>
          <div class="pdf-scroll-container" style="padding:10px">
            <iframe src="${esc(pdfUrl)}" style="width:100%;height:84vh;border:0;border-radius:12px;background:#fff"></iframe>
          </div>`;
        $("v50-em-back").onclick = () => { ov.classList.add("hidden"); ov.innerHTML = ""; };
        setTimeout(syncTransparentPdfWatermark, 150);
      }
    }

    function renderLibrary() {
      const allPdfs = (data && data.pdfs) || [];
      const st = (data && data.state) || { saved_keys: [], pinned_keys: [], removed_keys: [], cart_keys: [], recent_map: {} };
      const savedSet = new Set(st.saved_keys || []);
      const pinnedSet = new Set(st.pinned_keys || []);
      const removedSet = new Set(st.removed_keys || []);
      const recentMap = st.recent_map || {};

      // Show Saved + Purchased + Owned/Free (excluding items user explicitly removed from Library!)
      const myBooks = allPdfs.filter((p) => {
        const pid = String(p.id);
        if (p.purchased) return true;
        if (removedSet.has(pid)) return false;
        return savedSet.has(pid) || p.owned;
      });

      // Sort pinned books first, then most recently read
      myBooks.sort((a, b) => {
        const pa = pinnedSet.has(String(a.id)) ? 1 : 0;
        const pb = pinnedSet.has(String(b.id)) ? 1 : 0;
        if (pa !== pb) return pb - pa;
        const ra = (recentMap[String(a.id)] && recentMap[String(a.id)].last_read_at) || "";
        const rb = (recentMap[String(b.id)] && recentMap[String(b.id)].last_read_at) || "";
        return rb.localeCompare(ra);
      });

      const recentBooks = myBooks.filter((p) => recentMap[String(p.id)]).slice(0, 5);
      const subjs = ["all", ...Array.from(new Set(myBooks.map((p) => p.subject).filter(Boolean)))];

      const qLow = _libUI.q.trim().toLowerCase();
      const filtered = myBooks.filter((p) => {
        const pid = String(p.id);
        if (qLow && !`${p.title} ${p.subject} ${p.category}`.toLowerCase().includes(qLow)) return false;
        if (_libUI.subj !== "all" && p.subject.toLowerCase() !== _libUI.subj.toLowerCase()) return false;
        if (_libUI.filter === "pinned" && !pinnedSet.has(pid)) return false;
        if (_libUI.filter === "recent" && !recentMap[pid]) return false;
        return true;
      });

      proRoot.innerHTML = `
        <div class="v20-shelf-hero library">
          <div class="v20-hero-top">
            <div>
              <div style="font-size:11px;font-weight:900;letter-spacing:0.9px;color:#5eead4;text-transform:uppercase">📚 PERSONAL STUDY LIBRARY</div>
              <div style="font-size:22px;font-weight:900;margin-top:2px;letter-spacing:-0.3px">Your Saved &amp; Unlocked Bookshelf</div>
              <div style="font-size:12.5px;opacity:0.86;margin-top:3px">Transparent Glass Reader · Live User Watermark Protection · Pin &amp; Organize Notes</div>
            </div>
            <div class="v20-hero-actions">
              <button type="button" class="v20-hero-btn" id="v20-lib-go-store">🛍️ Browse Store</button>
            </div>
          </div>

          <div class="v20-shelf-kpis">
            <div class="v20-shelf-kpi"><div class="v20-shelf-kpi-v">${myBooks.length}</div><div class="v20-shelf-kpi-l">My PDFs</div></div>
            <div class="v20-shelf-kpi"><div class="v20-shelf-kpi-v">${pinnedSet.size}</div><div class="v20-shelf-kpi-l">Pinned ⭐</div></div>
            <div class="v20-shelf-kpi"><div class="v20-shelf-kpi-v">${recentBooks.length}</div><div class="v20-shelf-kpi-l">Recently Read</div></div>
            <div class="v20-shelf-kpi"><div class="v20-shelf-kpi-v">${Math.max(0, subjs.length - 1)}</div><div class="v20-shelf-kpi-l">Subjects</div></div>
          </div>

          <div class="v20-search-row">
            <input type="text" class="v20-search-input" id="v20-lb-q" value="${esc(_libUI.q)}" placeholder="🔍 Search your library PDFs, chapters, notes..." />
          </div>
        </div>

        ${recentBooks.length ? `
          <div class="stack" style="gap:7px">
            <div class="bold small" style="padding-left:2px">🕒 Continue Reading</div>
            <div class="v20-recent-strip">
              ${recentBooks.map((p) => {
                const rc = recentMap[String(p.id)]?.read_count || 1;
                return `
                  <div class="v20-recent-pill" data-lb-read="${esc(p.id)}">
                    <div style="min-width:0">
                      <div class="bold xs" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:155px">${esc(p.title)}</div>
                      <div class="muted xs">${esc(p.subject)} · Opened ${rc}×</div>
                    </div>
                    <span style="font-size:16px">📖</span>
                  </div>`;
              }).join("")}
            </div>
          </div>` : ""}

        <div class="v20-toolbar-card">
          <div class="v20-sub-row">
            <div class="v20-seg-tabs">
              <button type="button" class="v20-seg-btn ${_libUI.filter === "all" ? "active" : ""}" data-lb-flt="all">All (${myBooks.length})</button>
              <button type="button" class="v20-seg-btn ${_libUI.filter === "pinned" ? "active" : ""}" data-lb-flt="pinned">⭐ Pinned (${pinnedSet.size})</button>
              <button type="button" class="v20-seg-btn ${_libUI.filter === "recent" ? "active" : ""}" data-lb-flt="recent">🕒 Recent (${recentBooks.length})</button>
            </div>
            <div class="v20-view-toggle">
              <button type="button" class="v20-vt-btn ${_libUI.view === "grid" ? "active" : ""}" data-lb-vw="grid">▦ Grid</button>
              <button type="button" class="v20-vt-btn ${_libUI.view === "list" ? "active" : ""}" data-lb-vw="list">☰ List</button>
            </div>
          </div>
          ${subjs.length > 2 ? `
            <div class="v20-seg-tabs">
              ${subjs.map((s) => `<button type="button" class="v20-seg-btn ${_libUI.subj.toLowerCase() === s.toLowerCase() ? "active" : ""}" data-lb-subj="${esc(s)}" style="border-radius:999px;padding:4px 11px;font-size:11.5px">${s === "all" ? "All Subjects" : esc(s)}</button>`).join("")}
            </div>` : ""}
        </div>

        ${filtered.length ? `
          <div class="v20-book-grid ${_libUI.view === "list" ? "list-mode" : ""}">
            ${filtered.map((p) => {
              const pid = String(p.id);
              const isPin = pinnedSet.has(pid);
              const isSav = savedSet.has(pid);
              const cv = coverGradientForSubject(p.subject + " " + p.title);
              return `
                <div class="v20-book-card">
                  <div class="v20-cover-top" style="background:${cv.bg}">
                    <div class="v20-cover-badges">
                      <span class="v20-cpill">${cv.ico} ${esc(p.category || "Notes")}</span>
                      <span class="v20-cpill">${isPin ? "⭐ PINNED" : (isSav ? "✓ SAVED" : (p.pages ? `${p.pages}p` : "PDF"))}</span>
                    </div>
                    <div class="v20-cover-title">${esc(p.title)}</div>
                  </div>
                  <div class="v20-card-body">
                    <div class="v20-meta-line">
                      <span>${esc(p.subject)}${p.size_label ? ` · ${esc(p.size_label)}` : ""}</span>
                      <span class="v20-price-tag free">💧 Glass Reader</span>
                    </div>
                    <div class="v20-card-actions">
                      <button type="button" class="v20-act-main read" data-lb-read="${esc(pid)}">📖 Read Now</button>
                      <button type="button" class="v20-act-ico ${isPin ? "active" : ""}" data-lb-pin="${esc(pid)}" data-lb-title="${esc(p.title)}" title="${isPin ? "Unpin" : "Pin to Top"}">${isPin ? "★" : "☆"}</button>
                      ${!p.purchased ? `<button type="button" class="v20-act-ico" data-lb-rm="${esc(pid)}" data-lb-title="${esc(p.title)}" title="Remove from Library">🗑️</button>` : ""}
                    </div>
                  </div>
                </div>`;
            }).join("")}
          </div>
        ` : `
          <div class="card stack" style="align-items:center;text-align:center;padding:32px 16px;gap:10px">
            <div style="font-size:38px">📚</div>
            <div class="bold">Your Library is Empty</div>
            <div class="muted small">Go to the <b>Store</b> and tap <b>📥 Save to Library</b> on any study PDF to add it here.</div>
            <button type="button" class="btn btn-primary btn-sm" id="v20-empty-go-store">🛍️ Open Store →</button>
          </div>
        `}`;

      // Wire Library events
      $("v20-lib-go-store").onclick = () => navigateToSidebarTab("store");
      $("v20-empty-go-store")?.addEventListener("click", () => navigateToSidebarTab("store"));
      $("v20-lb-q").oninput = (e) => { _libUI.q = e.target.value || ""; renderLibrary(); const inp = $("v20-lb-q"); if (inp) { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); } };
      proRoot.querySelectorAll("[data-lb-flt]").forEach((b) => { b.onclick = () => { _libUI.filter = b.dataset.lbFlt; renderLibrary(); }; });
      proRoot.querySelectorAll("[data-lb-vw]").forEach((b) => { b.onclick = () => { _libUI.view = b.dataset.lbVw; renderLibrary(); }; });
      proRoot.querySelectorAll("[data-lb-subj]").forEach((b) => { b.onclick = () => { _libUI.subj = b.dataset.lbSubj; renderLibrary(); }; });

      proRoot.querySelectorAll("[data-lb-read]").forEach((b) => {
        b.onclick = () => {
          const obj = myBooks.find((x) => String(x.id) === String(b.dataset.lbRead));
          if (obj) launchNativeRead(obj);
        };
      });

      proRoot.querySelectorAll("[data-lb-pin]").forEach((b) => {
        b.onclick = async () => {
          haptic("light");
          try {
            const stNew = await api("/api/v20/library", { method: "POST", body: { action: "pin", pdf_key: b.dataset.lbPin, pdf_title: b.dataset.lbTitle } });
            data.state = stNew;
            toast("⭐ Updated pinned status");
            renderLibrary();
          } catch (err) { toast("❌ " + err.message); }
        };
      });

      proRoot.querySelectorAll("[data-lb-rm]").forEach((b) => {
        b.onclick = async () => {
          haptic("light");
          try {
            const stNew = await api("/api/v20/library", { method: "POST", body: { action: "remove", pdf_key: b.dataset.lbRm, pdf_title: b.dataset.lbTitle } });
            data.state = stNew;
            toast("🗑️ Removed from Library (re-save anytime from Store)");
            renderLibrary();
          } catch (err) { toast("❌ " + err.message); }
        };
      });
    }

    renderLibrary();
  }

  function enhanceStoreAndLibrary() {
    const vr = $("view-root");
    if (!vr) return;
    const mode = detectStoreOrLibraryView(vr);
    if (mode === "store") mountAdvancedStore(vr);
    else if (mode === "library") mountAdvancedLibrary(vr);
  }

  // ============================================================================
  // MASTER OBSERVER LOOP
  // ============================================================================
  let rafQueued = false;
  function tick() {
    if (rafQueued) return;
    rafQueued = true;
    requestAnimationFrame(() => {
      rafQueued = false;
      mountDigitalBotDeck();
      enhanceOwnerPdfStudio();
      enhanceStoreAndLibrary();
      syncTransparentPdfWatermark();
    });
  }

  loadUserInfo();
  const vr = $("view-root");
  const ov = $("overlay-root");
  if (vr) new MutationObserver(tick).observe(vr, { childList: true, subtree: true });
  if (ov) new MutationObserver(tick).observe(ov, { childList: true, subtree: true, attributes: true });
  tick();
})();
