/* ✨ ELISHA ACADEMY v66.0 — ELISHA Prep Vault (Silk-Matte Studio Edition)
   - Zero cartoon emojis in UI chrome: 100% crisp Lucide SVG icons in pastel rounded badges
   - Real KaTeX LaTeX mathematical & chemical equation typesetting (with instant clean fallback)
   - All 87 Class 11 & 12 NCERT Chapters across 6 subjects + live uploaded `ncert_reference/*.txt` notes
   - Cinema-grade Dark Presentation Theater (Cover Slide -> Cross-Blur Formula + Blur-to-Sharp Reveal -> TRAP/TRICK -> Chapter Done)
   - 100% isolated native tab + Cloud Vault SQLite sync (`data/elisha_prep_vault_v56.db`)
*/
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const LOCAL_CACHE_KEY = "elisha_prep_vault_state_v57";

  // ── CRISP MONOCHROME LUCIDE SVG ICON LIBRARY (Zero Emojis!) ──
  const SVG = {
    vault:     `<svg viewBox="0 0 24 24"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>`,
    sigma:     `<svg viewBox="0 0 24 24"><path d="M18 7V4H6l6 8-6 8h12v-3"/></svg>`,
    notes:     `<svg viewBox="0 0 24 24"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/><path d="M8 7h8"/><path d="M8 11h6"/></svg>`,
    cards:     `<svg viewBox="0 0 24 24"><rect x="3" y="5" width="14" height="14" rx="2"/><path d="M7 3h12a2 2 0 0 1 2 2v12"/></svg>`,
    table:     `<svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18"/><path d="M3 15h18"/><path d="M9 3v18"/></svg>`,
    ruler:     `<svg viewBox="0 0 24 24"><path d="M21.3 15.3a2.4 2.4 0 0 1 0 3.4l-2.6 2.6a2.4 2.4 0 0 1-3.4 0L2.7 8.7a2.41 2.41 0 0 1 0-3.4l2.6-2.6a2.41 2.41 0 0 1 3.4 0Z"/><path d="m14.5 12.5 2-2"/><path d="m11.5 9.5 2-2"/><path d="m8.5 6.5 2-2"/><path d="m17.5 15.5 2-2"/></svg>`,
    flask:     `<svg viewBox="0 0 24 24"><path d="M9 3h6"/><path d="M10 3v6.5L4.5 18a2 2 0 0 0 1.7 3h11.6a2 2 0 0 0 1.7-3L14 9.5V3"/><path d="M8.5 14h7"/></svg>`,
    beaker:    `<svg viewBox="0 0 24 24"><path d="M4.5 3h15"/><path d="M6 3v16a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V3"/><path d="M6 14h12"/></svg>`,
    atom:      `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="1.5"/><path d="M20.2 20.2c2.04-2.03.02-7.36-4.5-11.9-4.54-4.52-9.87-6.54-11.9-4.5-2.04 2.03-.02 7.36 4.5 11.9 4.54 4.52 9.87 6.54 11.9 4.5Z"/><path d="M15.7 15.7c4.52-4.54 6.54-9.87 4.5-11.9-2.03-2.04-7.36-.02-11.9 4.5-4.52 4.54-6.54 9.87-4.5 11.9 2.03 2.04 7.36.02 11.9-4.5Z"/></svg>`,
    hexagon:   `<svg viewBox="0 0 24 24"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/></svg>`,
    leaf:      `<svg viewBox="0 0 24 24"><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/></svg>`,
    dna:       `<svg viewBox="0 0 24 24"><path d="M2 15c6.667-6 13.333 0 20-6"/><path d="M9 22c1.798-1.998 2.518-3.995 2.807-5.993"/><path d="M15 2c-1.798 1.998-2.518 3.995-2.807 5.993"/><path d="m17 6-2.5-2.5"/><path d="m14 8-1-1"/><path d="m7 18 2.5 2.5"/><path d="m3.5 14.5.5.5"/><path d="m20 9 .5.5"/><path d="m6.5 12.5 1 1"/><path d="m16.5 10.5 1 1"/><path d="m10 16 1.5 1.5"/></svg>`,
    grid:      `<svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/></svg>`,
    search:    `<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>`,
    back:      `<svg viewBox="0 0 24 24"><path d="m15 18-6-6 6-6"/></svg>`,
    chevR:     `<svg viewBox="0 0 24 24"><path d="m9 18 6-6-6-6"/></svg>`,
    chevL:     `<svg viewBox="0 0 24 24"><path d="m15 18-6-6 6-6"/></svg>`,
    play:      `<svg viewBox="0 0 24 24"><polygon points="6 4 20 12 6 20 6 4" fill="currentColor" stroke="none"/></svg>`,
    pause:     `<svg viewBox="0 0 24 24"><rect x="6" y="4" width="4" height="16" fill="currentColor" stroke="none"/><rect x="14" y="4" width="4" height="16" fill="currentColor" stroke="none"/></svg>`,
    close:     `<svg viewBox="0 0 24 24"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>`,
    eyeOff:    `<svg viewBox="0 0 24 24"><path d="M9.88 9.88a3 3 0 1 0 4.24 4.24"/><path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68"/><path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61"/><line x1="2" x2="22" y1="2" y2="22"/></svg>`,
    eye:       `<svg viewBox="0 0 24 24"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg>`,
    check:     `<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>`,
    checkCirc: `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="m9 12 2 2 4-4"/></svg>`,
    bookmark:  `<svg viewBox="0 0 24 24"><path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z"/></svg>`,
    bookmarkF: `<svg viewBox="0 0 24 24"><path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z" fill="currentColor"/></svg>`,
    copy:      `<svg viewBox="0 0 24 24"><rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>`,
    alert:     `<svg viewBox="0 0 24 24"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4"/><path d="M12 17h.01"/></svg>`,
    bulb:      `<svg viewBox="0 0 24 24"><path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/><path d="M9 18h6"/><path d="M10 22h4"/></svg>`,
    book:      `<svg viewBox="0 0 24 24"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>`,
    list:      `<svg viewBox="0 0 24 24"><line x1="8" x2="21" y1="6" y2="6"/><line x1="8" x2="21" y1="12" y2="12"/><line x1="8" x2="21" y1="18" y2="18"/><line x1="3" x2="3.01" y1="6" y2="6"/><line x1="3" x2="3.01" y1="12" y2="12"/><line x1="3" x2="3.01" y1="18" y2="18"/></svg>`,
    flame:     `<svg viewBox="0 0 24 24"><path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z"/></svg>`,
  };

  function ico(name, sm = false) {
    return `<span class="pv56-ico-svg ${sm ? "pv56-ico-sm" : ""}">${SVG[name] || SVG.vault}</span>`;
  }

  const FAMILY_META = {
    alkali:     { label: "Alkali metal",    color: "#f43f5e" },
    alkaline:   { label: "Alkaline earth",  color: "#f97316" },
    transition: { label: "Transition",      color: "#3b82f6" },
    post:       { label: "Post-transition", color: "#14b8a6" },
    metalloid:  { label: "Metalloid",       color: "#8b5cf6" },
    nonmetal:   { label: "Nonmetal",        color: "#10b981" },
    halogen:    { label: "Halogen",         color: "#eab308" },
    noble:      { label: "Noble gas",       color: "#a855f7" },
    lanthanide: { label: "Lanthanide",      color: "#ec4899" },
    actinide:   { label: "Actinide",        color: "#fb7185" },
  };

  // ── REAL KaTeX RENDERER WITH CLEAN OFFLINE FALLBACK ──
  function renderMath(latex, displayMode = true) {
    const src = String(latex || "").trim();
    if (!src) return "";
    if (window.katex && typeof window.katex.renderToString === "function") {
      try {
        return window.katex.renderToString(src, { displayMode, throwOnError: false, strict: false });
      } catch (_) {}
    }
    // Crisp fallback if KaTeX CDN is still loading
    let f = esc(src)
      .replace(/\\text\{([^}]*)\}/g, "$1")
      .replace(/\\frac\{([^}]*)\}\{([^}]*)\}/g, "($1) / ($2)")
      .replace(/\\sqrt\{([^}]*)\}/g, "√($1)")
      .replace(/\\xrightarrow(?:\[([^\]]*)\])?\{([^}]*)\}/g, " —[$2]→ ")
      .replace(/\\xrightleftharpoons(?:\[([^\]]*)\])?\{([^}]*)\}/g, " ⇌[$2] ")
      .replace(/\\longrightarrow/g, " → ")
      .replace(/\\to/g, " → ")
      .replace(/\\implies/g, " ⇒ ")
      .replace(/\\times/g, " × ")
      .replace(/\\cdot/g, " · ")
      .replace(/\\Delta/g, "Δ")
      .replace(/\\theta/g, "θ")
      .replace(/\\phi/g, "φ")
      .replace(/\\lambda/g, "λ")
      .replace(/\\mu/g, "μ")
      .replace(/\\sigma/g, "σ")
      .replace(/\\varepsilon/g, "ε")
      .replace(/\\omega/g, "ω")
      .replace(/\\pi/g, "π")
      .replace(/\\alpha/g, "α")
      .replace(/\\beta/g, "β")
      .replace(/\\gamma/g, "γ")
      .replace(/\\circ/g, "°")
      .replace(/\\quad|\\qquad|\\;|\\,/g, " ")
      .replace(/\\left|\\right|\\!/g, "");
    return `<span style="font-family:Georgia,serif;font-weight:600">${f}</span>`;
  }

  // Re-render automatically the moment KaTeX CDN script finishes loading!
  let _katexWatcher = setInterval(() => {
    if (window.katex && typeof window.katex.renderToString === "function") {
      clearInterval(_katexWatcher);
      _katexWatcher = null;
      if (_open) render();
      if (_th.open) paintTheater();
    }
  }, 350);
  setTimeout(() => { if (_katexWatcher) { clearInterval(_katexWatcher); _katexWatcher = null; } }, 12000);

  let _open = false;
  let _catalog = null;
  let _userState = _loadLocalState();

  // Navigation state
  let _view = "hub"; // hub | formulas | formula_sub | formula_ch | all_formulas | saved_formulas | notes | note_sub | note_ch | flashcards | fc_play | tables | constants | reactions | rxn_sub | periodic
  let _subjId = "";
  let _chapId = "";
  let _hubSearch = "";

  // Module filters
  let _fFilter = "all";
  let _fSection = "";
  let _testMe = false;
  let _peekSet = new Set();
  let _allFQ = "";
  let _notesOnlyHY = false;
  let _qaOpen = new Set();

  let _lastRenderedView = '';
  // Flashcards (v59)
  let _fcKind = "all";
  let _fcSubjs = new Set();
  let _fcSize = 20;
  let _fcQueue = [];
  let _fcIdx = 0;
  let _fcFlipped = false;
  let _fcGoodCount = 0;
  let _fcReviewedCount = 0;

  // Tables (10 tabs in v59)
  let _tblTab = "log";
  let _tblFind = "";

  // Constants
  let _constCat = "All";
  let _constQ = "";

  // Reactions (v59)
  let _rxnFilter = "all";
  let _rxnChapter = "";
  let _rxnQ = "";
  let _rxnTestMe = false;
  let _rxnPeek = new Set();

  // Periodic table (5 colour modes in v59)
  let _ptMode = "table";
  let _ptColorMode = "family";
  let _ptFamily = "";
  let _ptQ = "";
  let _ptInspect = null;

  // Cinema Presentation Theater (v59 Aurora + Directional Morph + Speed + Font Scale)
  let _th = {
    open: false, slides: [], idx: 0, revealed: false, autoplay: false, timer: null,
    spot: "#2563eb", title: "", chapterItemIds: [], dir: "fwd", speedMs: 3200, fontScale: 1.0,
  };

  function haptic(type = "light") {
    try {
      if (!tg || !tg.HapticFeedback) return;
      if (type === "selection") tg.HapticFeedback.selectionChanged();
      else if (type === "success") tg.HapticFeedback.notificationOccurred("success");
      else tg.HapticFeedback.impactOccurred(type);
    } catch (_) {}
  }

  function toast(msg) {
    const root = $("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 2300);
  }

  function _loadLocalState() {
    try {
      const raw = localStorage.getItem(LOCAL_CACHE_KEY);
      if (raw) {
        const o = JSON.parse(raw);
        if (o && typeof o === "object") {
          return {
            learned: Array.isArray(o.learned) ? o.learned : [],
            saved: Array.isArray(o.saved) ? o.saved : [],
            continue: o.continue || {},
            streak_days: Number(o.streak_days || 0),
            total_reviews: Number(o.total_reviews || 0),
            srs: o.srs || {},
          };
        }
      }
    } catch (_) {}
    return { learned: [], saved: [], continue: {}, streak_days: 0, total_reviews: 0, srs: {} };
  }

  function _saveLocalState() {
    try { localStorage.setItem(LOCAL_CACHE_KEY, JSON.stringify(_userState)); } catch (_) {}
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
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) {
      data = { error: /<!DOCTYPE|<html/i.test(txt) ? `Server busy (HTTP ${res.status}) — retry in 5s` : String(txt || "").slice(0, 160) };
    }
    if (!res.ok) throw new Error(data.error || `Error (${res.status})`);
    return data;
  }

  function isLearned(id) { return (_userState.learned || []).includes(id); }
  function isSaved(id) { return (_userState.saved || []).includes(id); }

  async function toggleMark(kind, itemId) {
    haptic("light");
    const arr = kind === "learned" ? _userState.learned : _userState.saved;
    const idx = arr.indexOf(itemId);
    if (idx >= 0) arr.splice(idx, 1); else arr.push(itemId);
    _saveLocalState();
    render();
    try {
      const fresh = await api("/api/v56/vault/toggle", { method: "POST", body: { kind, item_id: itemId } });
      if (fresh && Array.isArray(fresh.learned)) { _userState = fresh; _saveLocalState(); }
    } catch (_) {}
  }

  async function markBulkLearned(itemIds, markAll = true) {
    haptic("success");
    const lset = new Set(_userState.learned || []);
    if (markAll) itemIds.forEach((id) => lset.add(id));
    else itemIds.forEach((id) => lset.delete(id));
    _userState.learned = [...lset];
    _saveLocalState();
    toast(markAll ? "Marked all items learned" : "Unmarked chapter items");
    render();
    if (_th.open) paintTheater();
    try {
      const fresh = await api("/api/v56/vault/mark_bulk", { method: "POST", body: { item_ids: itemIds, mark_all: markAll } });
      if (fresh && Array.isArray(fresh.learned)) { _userState = fresh; _saveLocalState(); }
    } catch (_) {}
  }

  function recordContinue(module, title, subtitle, subject_id = "", chapter_id = "") {
    _userState.continue = { module, title, subtitle, subject_id, chapter_id, ts: Math.floor(Date.now() / 1000) };
    _saveLocalState();
    api("/api/v56/vault/continue", {
      method: "POST",
      body: { module, title, subtitle, subject_id, chapter_id },
    }).catch(() => {});
  }

  function subjectById(sid) {
    return ((_catalog && _catalog.subjects) || []).find((s) => s.id === sid) || {
      id: sid, name: sid, short: "ALL", color: "#3b82f6", wash: "rgba(59,130,246,0.14)", spot: "#2563eb", icon: "atom",
    };
  }

  // ============================================================================
  // NATIVE TAB MOUNTING & OPEN / CLOSE
  // ============================================================================
  function mountTabs() {
    const sideNav = $("side-nav");
    if (sideNav && !$("pv56-nav-side")) {
      const btn = document.createElement("button");
      btn.id = "pv56-nav-side";
      btn.type = "button";
      btn.className = "nav-item pv56-snav-tab";
      btn.innerHTML = `<span class="nav-ico">${SVG.vault}</span><span>Prep Vault</span><span class="pv58-new-pill">NEW</span>`;
      btn.onclick = (e) => { e.preventDefault(); e.stopPropagation(); openVault("hub"); };
      const libBtn = sideNav.querySelector('[data-tab="library"]');
      if (libBtn && libBtn.nextSibling) sideNav.insertBefore(btn, libBtn.nextSibling);
      else sideNav.appendChild(btn);
    }

    const bNav = $("bottom-nav");
    if (bNav && !$("pv56-nav-bottom")) {
      bNav.classList.add("pv56-has-tab");
      const btn = document.createElement("button");
      btn.id = "pv56-nav-bottom";
      btn.type = "button";
      btn.className = "bnav-item pv56-bnav-tab";
      btn.innerHTML = `<span class="bnav-ico">${SVG.vault}</span><small>Vault</small><span class="pv58-bnav-new">NEW</span>`;
      btn.onclick = (e) => { e.preventDefault(); e.stopPropagation(); openVault("hub"); };
      const libBtn = bNav.querySelector('[data-tab="library"]');
      if (libBtn && libBtn.nextSibling) bNav.insertBefore(btn, libBtn.nextSibling);
      else bNav.appendChild(btn);
    }

    const vr = $("view-root");
    const homeActive = document.querySelector('.bnav-item[data-tab="home"].active, .nav-item[data-tab="home"].active');
    if (vr && !_open && homeActive && vr.children.length > 0 && !vr.querySelector(".loader-wrap") && !$("pv56-home-card")) {
      const card = document.createElement("div");
      card.id = "pv56-home-card";
      card.className = "pv56-home-launch";
      card.innerHTML = `
        <div class="pv57-row-left">
          <div class="pv57-bento-ico" style="--pv-col:#4f46e5">${ico("vault")}</div>
          <div style="min-width:0">
            <div style="display:flex;align-items:center;gap:7px"><span class="pv58-new-pill" style="margin-left:0">NEW</span><span class="pv57-kicker" style="color:#4f46e5">REVISION SUITE</span></div>
            <div class="pv57-row-title">ELISHA Prep Vault</div>
            <div class="pv57-row-sub">NCERT Formulas, Notes, Flashcards, Log Tables &amp; 118 Elements</div>
          </div>
        </div>
        <span class="pv57-chev">${ico("chevR", true)}</span>
      `;
      card.onclick = () => openVault("hub");
      const slot = vr.children[1] || vr.firstChild;
      if (slot) vr.insertBefore(card, slot); else vr.appendChild(card);
    }
  }

  function setVaultNavActive(active) {
    const sBtn = $("pv56-nav-side");
    const bBtn = $("pv56-nav-bottom");
    if (active) {
      document.querySelectorAll("#side-nav .nav-item, #bottom-nav .bnav-item").forEach((el) => {
        if (el !== sBtn && el !== bBtn) el.classList.remove("active");
      });
      if (sBtn) sBtn.classList.add("active");
      if (bBtn) bBtn.classList.add("active");
    } else {
      if (sBtn) sBtn.classList.remove("active");
      if (bBtn) bBtn.classList.remove("active");
    }
  }

  function ensureRootEl() {
    let root = $("pv56-root");
    const mainWrap = $("main-scroll") || document.body;
    const vr = $("view-root");
    if (!root) {
      root = document.createElement("section");
      root.id = "pv56-root";
      root.className = "hidden";
      if (vr && vr.parentNode) vr.parentNode.insertBefore(root, vr.nextSibling);
      else mainWrap.appendChild(root);
    }
    return root;
  }

  async function ensureLoaded() {
    if (!_catalog) {
      try {
        _catalog = await api("/api/v56/vault/catalog");
      } catch (err) {
        toast("Could not load Prep Vault: " + err.message);
        return false;
      }
    }
    try {
      const st = await api("/api/v56/vault/state");
      if (st && Array.isArray(st.learned)) { _userState = st; _saveLocalState(); }
    } catch (_) {}
    return true;
  }

  async function openVault(targetView = "hub") {
    haptic("light");
    _open = true;
    _view = targetView || "hub";
    setVaultNavActive(true);
    const vr = $("view-root");
    const root = ensureRootEl();
    if (vr) vr.style.display = "none";
    root.classList.remove("hidden");
    const sc = $("main-scroll"); if (sc) sc.scrollTop = 0;

    if (!_catalog) {
      root.innerHTML = `<div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading ELISHA Prep Vault...</div></div>`;
      if (!(await ensureLoaded())) return;
    } else {
      ensureLoaded().then(() => { if (_open) render(); });
    }
    render();
  }

  function closeVault() {
    if (!_open) return;
    _open = false;
    closeTheater();
    _ptInspect = null;
    setVaultNavActive(false);
    const root = $("pv56-root");
    const vr = $("view-root");
    if (root) root.classList.add("hidden");
    if (vr) vr.style.display = "";
  }

  function jumpToPractice() {
    closeVault();
    const pBtn = document.querySelector('#bottom-nav .bnav-item[data-tab="practice"], #side-nav .nav-item[data-tab="practice"]');
    if (pBtn) pBtn.click();
  }

  document.addEventListener("click", (ev) => {
    const navBtn = ev.target && ev.target.closest ? ev.target.closest(".nav-item, .bnav-item") : null;
    if (!navBtn || navBtn.id === "pv56-nav-side" || navBtn.id === "pv56-nav-bottom") return;
    if (_open) closeVault();
  }, true);

  // ============================================================================
  // CINEMA-GRADE DARK PRESENTATION THEATER v59 (Aurora Orbs + Directional Morph + Speed + Confetti!)
  // ============================================================================
  function openTheater(title, kicker, slides, spotColor = "#2563eb", chapterItemIds = []) {
    if (!slides || !slides.length) { toast("No slides in this view."); return; }
    haptic("medium");
    stopAutoplay();
    const fullDeck = [
      { kind: "cover", kicker, title, countLabel: `${slides.length} slides · tap or swipe to begin` },
      ...slides,
      { kind: "done", title, count: slides.length },
    ];
    _th = {
      open: true, slides: fullDeck, idx: 0, revealed: false, autoplay: false, timer: null,
      spot: spotColor, title, chapterItemIds, dir: "fwd", speedMs: 3200, fontScale: 1.0,
    };
    paintTheater();
  }

  function stopAutoplay() {
    if (_th.timer) { clearInterval(_th.timer); _th.timer = null; }
    _th.autoplay = false;
  }

  function closeTheater() {
    stopAutoplay();
    _th.open = false;
    const el = $("pv57-theater");
    if (el) el.remove();
  }

  function theaterStep(delta) {
    if (!_th.open) return;
    const nxt = _th.idx + delta;
    if (nxt < 0 || nxt >= _th.slides.length) {
      if (_th.autoplay) { stopAutoplay(); paintTheater(); }
      return;
    }
    haptic("selection");
    _th.dir = delta >= 0 ? "fwd" : "back";
    _th.idx = nxt;
    _th.revealed = false;
    paintTheater();
  }

  function _armAutoplayInterval() {
    if (_th.timer) clearInterval(_th.timer);
    _th.timer = setInterval(() => {
      if (!_th.open) { stopAutoplay(); return; }
      const cur = _th.slides[_th.idx];
      if (cur && cur.kind === "card" && !_th.revealed) {
        _th.revealed = true;
        const rev = document.querySelector("#pv57-theater .pv57-th-reveal");
        const hint = document.querySelector("#pv57-theater .pv57-th-hint");
        if (rev) rev.classList.remove("blurred");
        if (hint) hint.textContent = "TAP FOR NEXT SLIDE";
      } else if (_th.idx + 1 < _th.slides.length) {
        _th.dir = "fwd";
        _th.idx += 1;
        _th.revealed = false;
        paintTheater();
      } else {
        stopAutoplay();
        paintTheater();
      }
    }, _th.speedMs || 3200);
  }

  function toggleAutoplay() {
    if (_th.autoplay) stopAutoplay();
    else { _th.autoplay = true; _armAutoplayInterval(); }
    paintTheater();
  }

  function cycleTheaterSpeed() {
    const speeds = [3200, 2000, 5000];
    const curI = speeds.indexOf(_th.speedMs);
    _th.speedMs = speeds[(curI + 1) % speeds.length];
    if (_th.autoplay) _armAutoplayInterval();
    haptic("selection");
    paintTheater();
  }

  function paintTheater() {
    let el = $("pv57-theater");
    if (!_th.open) { if (el) el.remove(); return; }
    if (!el) {
      el = document.createElement("div");
      el.id = "pv57-theater";
      document.body.appendChild(el);
    }
    const sl = _th.slides[_th.idx];
    const pct = Math.round(((_th.idx + 1) / _th.slides.length) * 100);
    el.style.setProperty("--th-spot", `${_th.spot}55`);
    el.style.setProperty("--th-accent", _th.spot);
    const fs = _th.fontScale || 1.0;
    const spdLbl = _th.speedMs <= 2100 ? "Fast 2s" : (_th.speedMs >= 4800 ? "Slow 5s" : "3.2s");

    let slideHtml = "";
    let hintText = "TAP TO CONTINUE";
    let confettiHtml = "";
    if (sl.kind === "cover") {
      hintText = "TAP OR SWIPE TO BEGIN";
      slideHtml = `
        <div class="pv57-th-kicker">${esc(sl.kicker)}</div>
        <div class="pv57-th-cover-title">${esc(sl.title)}</div>
        <div style="font-size:15px;color:#94a3b8;font-weight:500">${esc(sl.countLabel)}</div>
      `;
    } else if (sl.kind === "trap" || sl.kind === "trick") {
      hintText = "TAP FOR NEXT SLIDE";
      const isTrap = sl.kind === "trap";
      slideHtml = `
        <div class="pv57-th-kicker">${esc(sl.kicker || _th.title)}</div>
        <div class="pv57-th-halo ${isTrap ? "" : "trick"}">${ico(isTrap ? "alert" : "bulb")}</div>
        <div style="font-size:12px;font-weight:800;letter-spacing:0.16em;color:${isTrap ? "#fda4af" : "#fcd34d"}">${isTrap ? "EXAM TRAP" : "SMART TRICK"}</div>
        <div class="pv57-th-slide-title" style="max-width:580px;font-size:calc(${fs} * clamp(19px, 3.8vw, 26px))">${esc(sl.text)}</div>
      `;
    } else if (sl.kind === "done") {
      hintText = "";
      const cols = ["#38bdf8", "#a78bfa", "#f472b6", "#34d399", "#fbbf24", "#60a5fa"];
      confettiHtml = `<div class="pv59-confetti-wrap">${Array.from({ length: 24 }, (_, i) =>
        `<span class="pv59-conf" style="left:${(i * 4.2 + 2) % 98}%;background:${cols[i % cols.length]};animation-delay:${(i % 7) * 90}ms"></span>`
      ).join("")}</div>`;
      const allMarked = _th.chapterItemIds.length > 0 && _th.chapterItemIds.every((id) => isLearned(id));
      slideHtml = `
        <div class="pv57-th-halo done">${ico("check")}</div>
        <div class="pv57-th-cover-title" style="font-size:34px">Chapter complete</div>
        <div style="font-size:15px;color:#94a3b8">${esc(sl.title)} · ${sl.count} slides reviewed</div>
        <div style="display:flex;gap:10px;flex-wrap:wrap;justify-content:center;margin-top:10px">
          ${_th.chapterItemIds.length ? `<button class="pv57-present-bar" id="pv57-th-markall" style="width:auto;padding:12px 22px">${allMarked ? "All learned ✓" : "Mark all learned"}</button>` : ""}
          <button class="pv57-util-btn" id="pv57-th-replay" style="background:rgba(255,255,255,0.09);border-color:rgba(255,255,255,0.2);color:#fff">Play again</button>
          <button class="pv57-util-btn" id="pv57-th-done" style="background:rgba(255,255,255,0.09);border-color:rgba(255,255,255,0.2);color:#fff">Exit</button>
        </div>
      `;
    } else {
      hintText = _th.revealed ? "TAP FOR NEXT SLIDE" : "TAP TO REVEAL EXPLANATION";
      const itemId = sl.itemId || "";
      const lrn = itemId ? isLearned(itemId) : false;
      const svd = itemId ? isSaved(itemId) : false;
      slideHtml = `
        <div class="pv57-th-kicker">${esc(sl.kicker || "ACTIVE RECALL")}</div>
        <div class="pv57-th-slide-title" style="font-size:calc(${fs} * clamp(20px, 4vw, 28px))">${esc(sl.title)}</div>
        ${sl.latex ? `<div class="pv57-th-math pv59-glow-pulse" style="font-size:calc(${fs} * clamp(16px, 3vw, 22px))">${renderMath(sl.latex, true)}</div>`
          : (sl.mainText ? `<div class="pv57-th-math pv59-glow-pulse" style="font-size:calc(${fs} * 16.5px);font-weight:600">${esc(sl.mainText)}</div>` : "")}
        <div class="pv57-th-reveal ${_th.revealed ? "" : "blurred"}" style="font-size:calc(${fs} * 15.5px)">
          <div>${esc(sl.explain)}</div>
          ${sl.vars ? `<div style="margin-top:8px;font-size:13px;color:#94a3b8">${esc(sl.vars)}</div>` : ""}
        </div>
        ${itemId ? `
          <div style="display:flex;gap:8px;margin-top:4px" id="pv59-th-item-acts">
            <button class="pv59-th-spd" id="pv59-th-lrn" style="${lrn ? "background:rgba(16,185,129,0.28);border-color:#34d399;color:#6ee7b7" : ""}">${lrn ? "✓ Learned" : "○ Mark learned"}</button>
            <button class="pv59-th-spd" id="pv59-th-svd" style="${svd ? "background:rgba(245,158,11,0.28);border-color:#fbbf24;color:#fde68a" : ""}">${svd ? "★ Saved" : "☆ Save"}</button>
          </div>
        ` : ""}
      `;
    }

    el.innerHTML = `
      <div class="pv59-th-aurora"><div class="pv59-th-orb a"></div><div class="pv59-th-orb b"></div></div>
      <div class="pv57-th-spot"></div>
      ${confettiHtml}
      <div class="pv57-th-prog"><div class="pv57-th-prog-fill" style="width:${pct}%"></div></div>
      ${_th.autoplay ? `<div class="pv59-th-auto-bar"><div class="pv59-th-auto-fill" style="--auto-ms:${_th.speedMs}ms"></div></div>` : ""}
      <div class="pv57-th-top">
        <div class="pv57-th-meta">
          <span class="pv57-th-count">${_th.idx + 1} / ${_th.slides.length}</span>
          <span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(_th.title)}</span>
        </div>
        <div class="pv59-th-tools">
          <button class="pv59-th-spd" id="pv59-th-font" title="Text Size">Aa</button>
          <button class="pv59-th-spd" id="pv59-th-spd" title="Auto-play Speed">${spdLbl}</button>
          <button class="pv57-th-circle ${_th.autoplay ? "active" : ""}" id="pv57-th-auto" title="Auto-play">${ico(_th.autoplay ? "pause" : "play", true)}</button>
          <button class="pv57-th-circle" id="pv57-th-close" title="Close">${ico("close", true)}</button>
        </div>
      </div>
      <div class="pv57-th-stage" id="pv57-th-stage">
        <div class="pv57-th-slide ${_th.dir === "back" ? "dir-back" : "dir-fwd"}">${slideHtml}</div>
      </div>
      ${hintText ? `<div class="pv57-th-hint">${hintText}</div>` : ""}
      <button class="pv57-th-edge left" id="pv57-th-prev" ${_th.idx === 0 ? "disabled" : ""}>${ico("chevL")}</button>
      <button class="pv57-th-edge right" id="pv57-th-next" ${_th.idx + 1 >= _th.slides.length ? "disabled" : ""}>${ico("chevR")}</button>
    `;

    $("pv57-th-close").onclick = closeTheater;
    $("pv57-th-auto").onclick = toggleAutoplay;
    $("pv59-th-spd").onclick = cycleTheaterSpeed;
    $("pv59-th-font").onclick = () => {
      _th.fontScale = _th.fontScale >= 1.18 ? 0.92 : Number((_th.fontScale + 0.13).toFixed(2));
      haptic("selection"); paintTheater();
    };
    $("pv57-th-prev").onclick = (e) => { e.stopPropagation(); theaterStep(-1); };
    $("pv57-th-next").onclick = (e) => { e.stopPropagation(); theaterStep(1); };

    if (sl.itemId) {
      $("pv59-th-lrn")?.addEventListener("click", (e) => { e.stopPropagation(); toggleMark("learned", sl.itemId); paintTheater(); });
      $("pv59-th-svd")?.addEventListener("click", (e) => { e.stopPropagation(); toggleMark("saved", sl.itemId); paintTheater(); });
    }
    $("pv57-th-markall")?.addEventListener("click", (e) => { e.stopPropagation(); markBulkLearned(_th.chapterItemIds, true); });
    $("pv57-th-replay")?.addEventListener("click", (e) => { e.stopPropagation(); _th.dir = "fwd"; _th.idx = 0; _th.revealed = false; paintTheater(); });
    $("pv57-th-done")?.addEventListener("click", (e) => { e.stopPropagation(); closeTheater(); });

    const stg = $("pv57-th-stage");
    let sx = 0;
    stg.ontouchstart = (e) => { sx = e.changedTouches[0].clientX; };
    stg.ontouchend = (e) => {
      const dx = e.changedTouches[0].clientX - sx;
      if (Math.abs(dx) > 48) theaterStep(dx < 0 ? 1 : -1);
    };
    stg.onclick = () => {
      if (sl.kind === "done") return;
      haptic("selection");
      if (sl.kind === "card" && !_th.revealed) {
        _th.revealed = true;
        // Smooth in-place unblur without re-mounting slide animation!
        const rev = el.querySelector(".pv57-th-reveal");
        const hint = el.querySelector(".pv57-th-hint");
        if (rev) rev.classList.remove("blurred");
        if (hint) hint.textContent = "TAP FOR NEXT SLIDE";
      } else {
        theaterStep(1);
      }
    };
  }

  // ============================================================================
  // LOG & ANTILOG CALCULATOR HELPERS
  // ============================================================================
  function computeLogInfo(rawStr) {
    const val = parseFloat(String(rawStr || "").trim());
    if (!isFinite(val) || val <= 0) return null;
    const exact = Math.log10(val);
    const charac = Math.floor(exact);
    const norm = val / Math.pow(10, charac);
    const clamped = Math.min(9999, Math.max(1000, Math.round(norm * 1000)));
    const row = Math.floor(clamped / 100);
    const col = Math.floor((clamped % 100) / 10);
    const md = clamped % 10;
    const baseMant = Math.round(Math.log10((row * 10 + col) / 100) * 10000);
    const mdVal = md > 0 ? Math.round((Math.log10((row * 10 + col + md / 10) / 100) - Math.log10((row * 10 + col) / 100)) * 10000) : 0;
    return { val, exact, charac, row, col, md, baseMant, mdVal, totalMant: baseMant + mdVal };
  }

  function computeAntilogInfo(rawStr) {
    const val = parseFloat(String(rawStr || "").trim());
    if (!isFinite(val)) return null;
    const charac = Math.floor(val);
    const mant = val - charac;
    const scaled = Math.min(9999, Math.max(0, Math.round(mant * 10000)));
    const row = Math.floor(scaled / 100);
    const col = Math.floor((scaled % 100) / 10);
    const md = scaled % 10;
    const baseVal = Math.round(Math.pow(10, (row * 10 + col) / 1000) * 1000);
    const mdVal = md > 0 ? Math.round((Math.pow(10, (row * 10 + col + md / 10) / 1000) - Math.pow(10, (row * 10 + col) / 1000)) * 1000) : 0;
    return { val, exact: Math.pow(10, val), charac, mant, row, col, md, baseVal, mdVal };
  }

  function computeDueCount() {
    if (!_catalog) return 0;
    const now = Date.now() / 1000;
    return _catalog.flashcards.filter((fc) => {
      const r = (_userState.srs || {})[fc.id];
      return !r || r.due_ts <= now;
    }).length;
  }

  // ============================================================================
  // VIEW RENDERERS (SILK-MATTE STUDIO DESIGN)
  // ============================================================================
  function renderHeader(title, sub, hasBack = true) {
    return `
      <div class="pv57-head">
        <div class="pv57-head-left">
          ${hasBack ? `<button class="pv57-back-btn" id="pv57-back" aria-label="Back">${ico("back", true)}</button>` : ""}
          <div style="min-width:0">
            <h1 class="pv57-title">${esc(title)}</h1>
            <div class="pv57-sub">${esc(sub)}</div>
          </div>
        </div>
        <div class="pv57-head-pills">
          ${_userState.streak_days > 0 ? `<span class="pv57-stat-chip" style="color:#d97706">${ico("flame", true)}${_userState.streak_days}d</span>` : ""}
          <span class="pv57-stat-chip">${ico("check", true)}${(_userState.learned || []).length}</span>
        </div>
      </div>
    `;
  }

  function renderHubSearchResults(q) {
    const ql = q.toLowerCase();
    const hits = [];
    for (const ch of _catalog.formula_chapters) {
      if (ch.name.toLowerCase().includes(ql)) {
        hits.push({ badge: `${subjectById(ch.subject_id).short} Chapter`, title: ch.name, sub: `${ch.items.length} formulas`, go: () => openFormulaChapter(ch.subject_id, ch.id) });
      }
      for (const it of ch.items) {
        if ((it.title + " " + it.latex + " " + it.explanation).toLowerCase().includes(ql)) {
          hits.push({ badge: "Formula", title: it.title, sub: ch.name, latex: it.latex, go: () => openFormulaChapter(ch.subject_id, ch.id) });
        }
      }
    }
    for (const nc of _catalog.notes_chapters) {
      if (nc.name.toLowerCase().includes(ql) || (nc.summary || "").toLowerCase().includes(ql)) {
        hits.push({ badge: nc.source || "Notes", title: nc.name, sub: subjectById(nc.subject_id).name, go: () => openNoteChapter(nc.id) });
      }
    }
    for (const rx of _catalog.named_reactions) {
      if ((rx.name + " " + rx.chapter + " " + rx.latex + " " + rx.mechanism).toLowerCase().includes(ql)) {
        hits.push({ badge: "Reaction", title: rx.name, sub: rx.chapter, latex: rx.latex, go: () => { _view = "reactions"; _rxnFilter = "all"; _rxnQ = rx.name; render(); } });
      }
    }
    for (const c of _catalog.constants) {
      if ((c.name + " " + c.cat + " " + c.latex + " " + c.tip).toLowerCase().includes(ql)) {
        hits.push({ badge: "Constant", title: c.name, sub: c.cat, latex: c.latex, go: () => { _view = "constants"; _constQ = q; render(); } });
      }
    }
    for (const el of _catalog.elements) {
      if ((el.name + " " + el.sym + " " + el.z + " " + el.note).toLowerCase().includes(ql)) {
        hits.push({ badge: `Element #${el.z}`, title: `${el.sym} — ${el.name}`, sub: `${el.config} · ${el.mass}`, go: () => { _view = "periodic"; _ptInspect = el; render(); } });
      }
    }
    if (!hits.length) {
      return `<div class="pv57-fcard" style="text-align:center;color:var(--muted)">No matches found for "${esc(q)}". Try Kinematics, Nernst, Aldol, Planck, or Gold.</div>`;
    }
    window.__PV57_HITS__ = hits.slice(0, 26);
    return `
      <div style="display:flex;flex-direction:column;gap:9px">
        <div class="pv57-kicker">${hits.length} matches found</div>
        ${hits.slice(0, 26).map((h, i) => `
          <div class="pv57-row-card" data-pv-hit="${i}" style="flex-direction:column;align-items:stretch;gap:6px">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
              <div class="pv57-row-title">${esc(h.title)}</div>
              <span class="pv57-ch-mcq">${esc(h.badge)}</span>
            </div>
            ${h.latex ? `<div class="pv57-math-slab" style="padding:8px 10px;font-size:13.5px">${renderMath(h.latex, false)}</div>` : `<div class="pv57-row-sub">${esc(h.sub)}</div>`}
          </div>
        `).join("")}
      </div>
    `;
  }

  function renderHub() {
    const c = _catalog.counts;
    const cont = _userState.continue && _userState.continue.module ? _userState.continue : null;
    const dueN = computeDueCount();
    return `
      ${renderHeader("ELISHA Prep Vault", "NEET & JEE Class 11–12 · Physics, Chemistry, Biology", false)}

      <div class="pv57-search-wrap">
        <span class="pv57-search-ico">${ico("search", true)}</span>
        <input id="pv57-hub-q" class="pv57-search" type="search" placeholder="Search formulas, notes, chapters, elements..." value="${esc(_hubSearch)}" />
        ${_hubSearch ? `<button class="pv57-search-clr" id="pv57-hub-clr">✕</button>` : ""}
      </div>

      ${_hubSearch.trim().length >= 2 ? renderHubSearchResults(_hubSearch.trim()) : `
        ${cont ? `
          <div class="pv57-row-card" id="pv57-continue-go">
            <div class="pv57-row-left">
              <div class="pv57-bento-ico" style="--pv-col:#3b82f6">${ico("book")}</div>
              <div style="min-width:0">
                <div class="pv57-kicker">CONTINUE</div>
                <div class="pv57-row-title">${esc(cont.title)}</div>
                <div class="pv57-row-sub">${esc(cont.subtitle)}</div>
              </div>
            </div>
            <span class="pv57-chev">${ico("chevR", true)}</span>
          </div>
        ` : ""}

        <div class="pv57-grid-2">
          <div class="pv57-bento-card" data-pv-mod="formulas" style="--pv-col:#3b82f6;--pv-wash:rgba(59,130,246,0.14);--pv-wash-d:rgba(59,130,246,0.22)">
            <div class="pv57-bento-ico">${ico("sigma")}</div>
            <div>
              <div class="pv57-bento-name">Formulas</div>
              <div class="pv57-bento-desc">Class 11 &amp; 12 NCERT formulas as crisp cards</div>
              <div class="pv57-bento-meta">${c.formulas} formulas · ${c.formula_chapters} chapters</div>
            </div>
          </div>

          <div class="pv57-bento-card" data-pv-mod="notes" style="--pv-col:#f59e0b;--pv-wash:rgba(245,158,11,0.14);--pv-wash-d:rgba(245,158,11,0.22)">
            <div class="pv57-bento-ico">${ico("notes")}</div>
            <div>
              <div class="pv57-bento-name">Important notes</div>
              <div class="pv57-bento-desc">NCERT high-yield points, tables, traps &amp; Q&amp;A</div>
              <div class="pv57-bento-meta">${c.note_points} points · ${c.notes_chapters} chapters</div>
            </div>
          </div>

          <div class="pv57-bento-card" data-pv-mod="flashcards" style="--pv-col:#8b5cf6;--pv-wash:rgba(139,92,246,0.14);--pv-wash-d:rgba(139,92,246,0.22)">
            <div class="pv57-bento-ico">${ico("cards")}</div>
            <div>
              <div class="pv57-bento-name">Flashcards</div>
              <div class="pv57-bento-desc">Spaced-repetition active recall drills</div>
              <div class="pv57-bento-meta">${c.flashcards} cards · ${dueN} due</div>
            </div>
          </div>

          <div class="pv57-bento-card" data-pv-mod="tables" style="--pv-col:#10b981;--pv-wash:rgba(16,185,129,0.14);--pv-wash-d:rgba(16,185,129,0.22)">
            <div class="pv57-bento-ico">${ico("table")}</div>
            <div>
              <div class="pv57-bento-name">Log &amp; tables</div>
              <div class="pv57-bento-desc">Log, antilog, trig, squares, roots &amp; SI</div>
              <div class="pv57-bento-meta">20 tables · Bio · Graphs · IUPAC</div>
            </div>
          </div>

          <div class="pv57-bento-card" data-pv-mod="constants" style="--pv-col:#d97706;--pv-wash:rgba(217,119,6,0.13);--pv-wash-d:rgba(217,119,6,0.22)">
            <div class="pv57-bento-ico">${ico("ruler")}</div>
            <div>
              <div class="pv57-bento-name">Constants &amp; units</div>
              <div class="pv57-bento-desc">Values, SI units, dimensions &amp; 1-tap copy</div>
              <div class="pv57-bento-meta">${c.constants} entries · 10 groups</div>
            </div>
          </div>

          <div class="pv57-bento-card" data-pv-mod="reactions" style="--pv-col:#ec4899;--pv-wash:rgba(236,72,153,0.14);--pv-wash-d:rgba(236,72,153,0.22)">
            <div class="pv57-bento-ico">${ico("flask")}</div>
            <div>
              <div class="pv57-bento-name">Named reactions</div>
              <div class="pv57-bento-desc">Reaction, reagent, conditions &amp; exam traps</div>
              <div class="pv57-bento-meta">${c.reactions} reactions</div>
            </div>
          </div>

          <div class="pv57-bento-card span-2" data-pv-mod="periodic" style="--pv-col:#0ea5e9;--pv-wash:rgba(14,165,233,0.14);--pv-wash-d:rgba(14,165,233,0.22)">
            <div class="pv57-bento-ico">${ico("grid")}</div>
            <div>
              <div class="pv57-bento-name">Periodic table</div>
              <div class="pv57-bento-desc">All 118 elements with electronic configuration, family spotlight &amp; NCERT highlights</div>
              <div class="pv57-bento-meta">118 elements · 5 colour maps</div>
            </div>
          </div>
        </div>
      `}
    `;
  }

  // ── FORMULAS: SUBJECTS -> CHAPTERS -> DETAIL ──
  function renderFormulasSubjects() {
    const allF = _catalog.formula_chapters.flatMap((c) => c.items);
    const doneN = allF.filter((f) => isLearned(f.id)).length;
    const pct = allF.length ? Math.round((doneN / allF.length) * 100) : 0;
    const savedN = allF.filter((f) => isSaved(f.id)).length;

    return `
      ${renderHeader("Formulas", "Every Class 11 & 12 NCERT chapter as clean formula cards")}
      <div class="pv57-kpi-row">
        <div class="pv57-kpi"><div class="pv57-kpi-val">${allF.length}</div><div class="pv57-kpi-lbl">formulas</div></div>
        <div class="pv57-kpi"><div class="pv57-kpi-val">${_catalog.formula_chapters.length}</div><div class="pv57-kpi-lbl">chapters ready</div></div>
        <div class="pv57-kpi"><div class="pv57-kpi-val">${pct}%</div><div class="pv57-kpi-lbl">learned</div></div>
      </div>

      <div class="pv57-grid-2">
        ${_catalog.subjects.map((s) => {
          const chs = _catalog.formula_chapters.filter((c) => c.subject_id === s.id);
          const fcnt = chs.reduce((a, b) => a + b.items.length, 0);
          return `
            <div class="pv57-bento-card" data-pv-fsub="${s.id}" style="--pv-col:${s.color};--pv-wash:${s.wash};--pv-wash-d:${s.wash.replace("0.14","0.24")}">
              <div class="pv57-bento-ico">${ico(s.icon)}</div>
              <div>
                <div class="pv57-bento-name">${esc(s.name)}</div>
                <div class="pv57-bento-desc">${chs.length} chapters · ${fcnt} formulas</div>
              </div>
            </div>
          `;
        }).join("")}
      </div>

      <div style="display:flex;flex-direction:column;gap:10px">
        <div class="pv57-row-card" id="pv57-all-f-btn">
          <div class="pv57-row-left">
            <div class="pv57-bento-ico" style="--pv-col:#3b82f6">${ico("list")}</div>
            <div>
              <div class="pv57-row-title">All formulas together</div>
              <div class="pv57-row-sub">One searchable list across every chapter and subject</div>
            </div>
          </div>
          <span class="pv57-chev">${ico("chevR", true)}</span>
        </div>

        <div class="pv57-row-card" id="pv57-saved-f-btn">
          <div class="pv57-row-left">
            <div class="pv57-bento-ico" style="--pv-col:#f59e0b">${ico("bookmark")}</div>
            <div>
              <div class="pv57-row-title">Saved${savedN ? ` (${savedN})` : ""}</div>
              <div class="pv57-row-sub">Tap the bookmark on any card to keep it here</div>
            </div>
          </div>
          <span class="pv57-chev">${ico("chevR", true)}</span>
        </div>
      </div>
    `;
  }

  function renderFormulaSubjectChapters() {
    const s = subjectById(_subjId);
    const chs = _catalog.formula_chapters.filter((c) => c.subject_id === _subjId);
    const c11 = chs.filter((c) => c.cls === 11);
    const c12 = chs.filter((c) => c.cls === 12);

    const renderGroup = (label, list) => !list.length ? "" : `
      <div class="pv57-kicker" style="margin-top:4px">${label}</div>
      <div style="display:flex;flex-direction:column;gap:9px">
        ${list.map((ch) => {
          const done = ch.items.filter((x) => isLearned(x.id)).length;
          return `
            <div class="pv57-ch-row" data-pv-fch="${ch.id}" style="--pv-col:${s.color}">
              <div class="pv57-row-left">
                <div class="pv57-ch-num">${String(ch.num).padStart(2, "0")}</div>
                <div style="min-width:0">
                  <div class="pv57-row-title">${esc(ch.name)}</div>
                  <div class="pv57-row-sub">${ch.items.length} formulas${done ? ` · ${done} learned` : ""}</div>
                </div>
              </div>
              <div style="display:flex;align-items:center;gap:6px">
                ${ch.mcqs > 0 ? `<span class="pv57-ch-mcq">${ch.mcqs} Q</span>` : ""}
                <span class="pv57-chev">${ico("chevR", true)}</span>
              </div>
            </div>
          `;
        }).join("")}
      </div>
    `;

    return `
      ${renderHeader(s.name, `${chs.length} NCERT chapters · Class 11 & 12`)}
      ${renderGroup("CLASS 11 NCERT", c11)}
      ${renderGroup("CLASS 12 NCERT", c12)}
    `;
  }

  function openFormulaChapter(sid, cid) {
    _subjId = sid; _chapId = cid; _fFilter = "all"; _fSection = ""; _testMe = false; _peekSet.clear();
    _view = "formula_ch";
    const ch = _catalog.formula_chapters.find((c) => c.id === cid);
    if (ch) recordContinue("formula_ch", ch.name, `Formulas · ${subjectById(sid).name}`, sid, cid);
    render();
    const sc = $("main-scroll"); if (sc) sc.scrollTop = 0;
  }

  function renderFormulaCardHtml(it, accentColor) {
    const lrn = isLearned(it.id);
    const svd = isSaved(it.id);
    const blurred = _testMe && !_peekSet.has(it.id);
    return `
      <div class="pv57-fcard ${lrn ? "learned" : ""}" style="--pv-col:${accentColor}">
        <div class="pv57-fcard-top">
          <div class="pv57-fcard-title">${esc(it.title)}</div>
          <div style="display:flex;align-items:center;gap:5px;flex-shrink:0"><span class="pv66-src-badge">NCERT</span>${it.key ? `<span class="pv57-key-pill">★ Key</span>` : ""}</div>
        </div>

        <div class="pv57-math-wrap" data-pv-peek="${it.id}">
          <div class="pv57-math-slab ${blurred ? "blurred" : ""}">${renderMath(it.latex, true)}</div>
          ${blurred ? `<div class="pv57-peek-overlay">Tap to reveal formula</div>` : ""}
        </div>

        <div style="font-size:13.5px;color:var(--text);line-height:1.5">${esc(it.explanation)}</div>
        ${it.vars ? `<div style="font-size:12.5px;color:var(--muted)">${esc(it.vars)}</div>` : ""}

        ${it.trap ? `<div class="pv57-callout trap">${ico("alert", true)}<div><div class="pv57-callout-lbl">TRAP</div>${esc(it.trap)}</div></div>` : ""}
        ${it.trick ? `<div class="pv57-callout trick">${ico("bulb", true)}<div><div class="pv57-callout-lbl">TRICK</div>${esc(it.trick)}</div></div>` : ""}

        <div class="pv57-fcard-foot">
          <button class="pv57-learn-btn ${lrn ? "on" : ""}" data-pv-tog="learned:${it.id}">
            ${ico("check", true)}<span>${lrn ? "Learned" : "Mark learned"}</span>
          </button>
          <div style="display:flex;gap:6px">
            <button class="pv57-ico-btn" data-pv-copylatex="${esc(it.latex)}" title="Copy formula">${ico("copy", true)}</button>
            <button class="pv57-ico-btn ${svd ? "saved" : ""}" data-pv-tog="saved:${it.id}" title="Bookmark">${ico(svd ? "bookmarkF" : "bookmark", true)}</button>
          </div>
        </div>
      </div>
    `;
  }

  function renderFormulaChapterDetail() {
    const ch = _catalog.formula_chapters.find((c) => c.id === _chapId);
    if (!ch) { _view = "formulas"; return renderFormulasSubjects(); }
    const s = subjectById(ch.subject_id);
    const sameSubj = _catalog.formula_chapters.filter((c) => c.subject_id === ch.subject_id);
    const idxInSubj = sameSubj.findIndex((c) => c.id === ch.id);
    const prevCh = idxInSubj > 0 ? sameSubj[idxInSubj - 1] : null;
    const nextCh = idxInSubj >= 0 && idxInSubj + 1 < sameSubj.length ? sameSubj[idxInSubj + 1] : null;

    const totalN = ch.items.length;
    const keyN = ch.items.filter((x) => x.key).length;
    const savedN = ch.items.filter((x) => isSaved(x.id)).length;
    const doneN = ch.items.filter((x) => isLearned(x.id)).length;
    const leftN = totalN - doneN;

    let items = ch.items.slice();
    if (_fFilter === "key") items = items.filter((x) => x.key);
    else if (_fFilter === "saved") items = items.filter((x) => isSaved(x.id));
    else if (_fFilter === "left") items = items.filter((x) => !isLearned(x.id));
    if (_fSection) items = items.filter((x) => x.section === _fSection);

    const sections = [...new Set(ch.items.map((x) => x.section))];
    const grouped = {};
    items.forEach((it) => { (grouped[it.section] = grouped[it.section] || []).push(it); });

    return `
      ${renderHeader(ch.name, `${s.name} · Class ${ch.cls} NCERT`)}

      <button class="pv57-present-bar" id="pv57-present-ch">
        <div style="display:flex;align-items:center;gap:12px;text-align:left">
          <div class="pv57-present-play">${ico("play", true)}</div>
          <div>
            <div style="font-size:15px;font-weight:800">Present this chapter</div>
            <div style="font-size:12px;opacity:0.86">${totalN} formulas · one slide at a time</div>
          </div>
        </div>
        <span>${ico("chevR", true)}</span>
      </button>

      <div style="font-size:12.5px;font-weight:600;color:var(--muted)">${doneN} of ${totalN} learned</div>

      <div class="pv57-seg">
        <button class="pv57-seg-btn ${_fFilter === "all" ? "active" : ""}" data-pv-ff="all">All ${totalN}</button>
        <button class="pv57-seg-btn ${_fFilter === "key" ? "active" : ""}" data-pv-ff="key">Key ${keyN}</button>
        <button class="pv57-seg-btn ${_fFilter === "saved" ? "active" : ""}" data-pv-ff="saved">Saved ${savedN}</button>
        <button class="pv57-seg-btn ${_fFilter === "left" ? "active" : ""}" data-pv-ff="left">Left ${leftN}</button>
      </div>

      <div class="pv57-util-row">
        <button class="pv57-util-btn ${_testMe ? "active" : ""}" id="pv57-testme">
          ${ico(_testMe ? "eye" : "eyeOff", true)}<span>${_testMe ? "Show formulas" : "Test me · hide formulas"}</span>
        </button>
        <button class="pv57-util-btn ${doneN === totalN && totalN > 0 ? "active" : ""}" id="pv57-markall">
          ${ico("check", true)}<span>${doneN === totalN ? "All learned" : "Mark all learned"}</span>
        </button>
      </div>

      ${sections.length > 1 ? `
        <div>
          <div class="pv57-kicker" style="margin-bottom:6px">JUMP TO</div>
          <div class="pv57-chip-row">
            <button class="pv57-chip ${!_fSection ? "active" : ""}" data-pv-fsec="">All sections</button>
            ${sections.map((sec) => `<button class="pv57-chip ${_fSection === sec ? "active" : ""}" data-pv-fsec="${esc(sec)}">${esc(sec)}</button>`).join("")}
          </div>
        </div>
      ` : ""}

      <div style="display:flex;flex-direction:column;gap:12px">
        ${!items.length ? `<div class="pv57-fcard" style="text-align:center;color:var(--muted)">No formulas in this filter.</div>` :
          Object.entries(grouped).map(([secName, list]) => `
            <div class="pv57-sec-hdr" style="--pv-col:${s.color}">${esc(secName)}</div>
            ${list.map((it) => renderFormulaCardHtml(it, s.color)).join("")}
          `).join("")
        }
      </div>

      <div style="display:flex;flex-direction:column;gap:10px;margin-top:8px">
        <button class="pv57-present-bar" id="pv57-go-prac" style="justify-content:center">
          ${ico("book", true)}<span>Practise this chapter${ch.mcqs > 0 ? ` · ${ch.mcqs} questions` : ""}</span>
        </button>
        <button class="pv57-util-btn" id="pv57-ch-fc" style="justify-content:center;width:100%">
          ${ico("cards", true)}<span>Flashcards for this chapter</span>
        </button>
        <div style="display:flex;justify-content:space-between;gap:10px;padding-top:4px">
          ${prevCh ? `<button class="pv57-util-btn" data-pv-fch="${prevCh.id}" style="flex:1;justify-content:flex-start">${ico("chevL", true)}<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(prevCh.name)}</span></button>` : `<div style="flex:1"></div>`}
          ${nextCh ? `<button class="pv57-util-btn" data-pv-fch="${nextCh.id}" style="flex:1;justify-content:flex-end"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(nextCh.name)}</span>${ico("chevR", true)}</button>` : `<div style="flex:1"></div>`}
        </div>
      </div>
    `;
  }

  function renderAllOrSavedFormulas(onlySaved) {
    let list = _catalog.formula_chapters.flatMap((ch) =>
      ch.items.map((it) => Object.assign({ _chName: ch.name, _subId: ch.subject_id }, it))
    );
    if (onlySaved) list = list.filter((x) => isSaved(x.id));
    if (_allFQ.trim()) {
      const ql = _allFQ.toLowerCase();
      list = list.filter((x) => (x.title + " " + x.latex + " " + x._chName + " " + x.explanation).toLowerCase().includes(ql));
    }
    return `
      ${renderHeader(onlySaved ? "Saved formulas" : "All formulas", `${list.length} formula${list.length === 1 ? "" : "s"}`)}
      <div class="pv57-search-wrap">
        <span class="pv57-search-ico">${ico("search", true)}</span>
        <input id="pv57-allf-q" class="pv57-search" type="search" placeholder="Filter formulas by name, chapter or symbol..." value="${esc(_allFQ)}" />
      </div>
      <div style="display:flex;flex-direction:column;gap:12px">
        ${!list.length ? `<div class="pv57-fcard" style="text-align:center;color:var(--muted)">${onlySaved ? "No bookmarked formulas yet. Tap the bookmark icon on any card." : "No matching formulas."}</div>` :
          list.slice(0, 60).map((it) => renderFormulaCardHtml(it, subjectById(it._subId).color)).join("")
        }
      </div>
    `;
  }

  // ── MODULE 2: IMPORTANT NOTES (Curated + Live Uploaded `ncert_reference/*.txt`!) ──
  function renderNotesSubjects() {
    const c = _catalog.counts;
    return `
      ${renderHeader("Important notes", "High-yield NCERT points, tables, traps & uploaded chapter summaries")}
      <div class="pv57-kpi-row">
        <div class="pv57-kpi"><div class="pv57-kpi-val">${c.note_points}</div><div class="pv57-kpi-lbl">points</div></div>
        <div class="pv57-kpi"><div class="pv57-kpi-val">${c.notes_chapters}</div><div class="pv57-kpi-lbl">chapters ready</div></div>
        <div class="pv57-kpi"><div class="pv57-kpi-val">${c.ncert_txt_loaded}</div><div class="pv57-kpi-lbl">NCERT files live</div></div>
      </div>

      <div class="pv57-grid-2">
        ${_catalog.subjects.map((s) => {
          const chs = _catalog.notes_chapters.filter((n) => n.subject_id === s.id);
          const pts = chs.reduce((acc, nc) => acc + (nc.sections || []).reduce((a2, sc) => a2 + (sc.bullets || []).length + (sc.table ? sc.table.rows.length : 0), 0), 0);
          return `
            <div class="pv57-bento-card" data-pv-nsub="${s.id}" style="--pv-col:${s.color};--pv-wash:${s.wash};--pv-wash-d:${s.wash.replace("0.14","0.24")}">
              <div class="pv57-bento-ico">${ico(s.icon)}</div>
              <div>
                <div class="pv57-bento-name">${esc(s.name)}</div>
                <div class="pv57-bento-desc">${chs.length ? `${chs.length} chapters · ${pts} points` : "Covered via Formulas & Flashcards"}</div>
              </div>
            </div>
          `;
        }).join("")}
      </div>
    `;
  }

  function renderNotesSubjectList() {
    const s = subjectById(_subjId);
    const list = _catalog.notes_chapters.filter((n) => n.subject_id === _subjId);
    return `
      ${renderHeader(`${s.name} Notes`, `${list.length} NCERT chapters ready`)}
      <div style="display:flex;flex-direction:column;gap:9px">
        ${!list.length ? `<div class="pv57-fcard" style="text-align:center;color:var(--muted)">Upload NCERT .txt files into ncert_reference/${esc(_subjId)}/ to auto-populate here.</div>` :
          list.map((nc, idx) => `
            <div class="pv57-ch-row" data-pv-nch="${nc.id}" style="--pv-col:${s.color}">
              <div class="pv57-row-left">
                <div class="pv57-ch-num">${String(nc.num || idx + 1).padStart(2, "0")}</div>
                <div style="min-width:0">
                  <div class="pv57-row-title">${esc(nc.name)}</div>
                  <div class="pv57-row-sub">${esc(nc.summary)}</div>
                </div>
              </div>
              <div style="display:flex;align-items:center;gap:6px">
                <span class="pv57-ch-mcq">${esc(nc.source || "NCERT")}</span>
                <span class="pv57-chev">${ico("chevR", true)}</span>
              </div>
            </div>
          `).join("")
        }
      </div>
    `;
  }

  function openNoteChapter(nid) {
    _chapId = nid; _view = "note_ch"; _qaOpen.clear();
    const nc = _catalog.notes_chapters.find((n) => n.id === nid);
    if (nc) {
      _subjId = nc.subject_id;
      recordContinue("note_ch", nc.name, `Important notes · ${subjectById(nc.subject_id).name}`, nc.subject_id, nid);
    }
    render();
    const sc = $("main-scroll"); if (sc) sc.scrollTop = 0;
  }

  function renderNoteDetail() {
    const nc = _catalog.notes_chapters.find((n) => n.id === _chapId);
    if (!nc) { _view = "notes"; return renderNotesSubjects(); }
    const s = subjectById(nc.subject_id);
    return `
      ${renderHeader(nc.name, `${s.name} · ${nc.source || "NCERT"} High-Yield Notes`)}
      <button class="pv57-present-bar" id="pv57-present-note">
        <div style="display:flex;align-items:center;gap:12px;text-align:left">
          <div class="pv57-present-play">${ico("play", true)}</div>
          <div>
            <div style="font-size:15px;font-weight:800">Present these notes</div>
            <div style="font-size:12px;opacity:0.86">Blur-to-sharp active recall slides</div>
          </div>
        </div>
        <span>${ico("chevR", true)}</span>
      </button>

      ${(nc.sections || []).map((sec) => `
        <div class="pv57-fcard" style="--pv-col:${s.color}">
          <div class="pv57-sec-hdr" style="margin-top:0">${esc(sec.title)}</div>
          ${sec.bullets ? `<ul style="margin:0;padding-left:18px;display:flex;flex-direction:column;gap:8px;font-size:13.8px;line-height:1.55;color:var(--text)">${sec.bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>` : ""}
          ${sec.table ? `
            <div class="pv57-tbl-wrap">
              <table class="pv57-tbl">
                <thead><tr>${sec.table.headers.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>
                <tbody>${sec.table.rows.map((r) => `<tr>${r.map((cell) => `<td>${esc(cell)}</td>`).join("")}</tr>`).join("")}</tbody>
              </table>
            </div>
          ` : ""}
          ${sec.ncert ? `<div class="pv57-callout ncert">${ico("book", true)}<div><div class="pv57-callout-lbl">NCERT</div>${esc(sec.ncert)}</div></div>` : ""}
          ${sec.trap ? `<div class="pv57-callout trap">${ico("alert", true)}<div><div class="pv57-callout-lbl">TRAP</div>${esc(sec.trap)}</div></div>` : ""}
          ${sec.trick ? `<div class="pv57-callout trick">${ico("bulb", true)}<div><div class="pv57-callout-lbl">TRICK</div>${esc(sec.trick)}</div></div>` : ""}
        </div>
      `).join("")}

      ${(nc.qa || []).length ? `
        <div class="pv57-kicker">QUICK RECALL Q&amp;A</div>
        ${nc.qa.map((qa) => {
          const open = _qaOpen.has(qa.id);
          return `
            <div class="pv57-fcard">
              <div class="pv57-fcard-title">${esc(qa.q)}</div>
              <div><button class="pv57-util-btn" data-pv-qa="${qa.id}">${ico(open ? "eyeOff" : "eye", true)}<span>${open ? "Hide answer" : "Show answer"}</span></button></div>
              ${open ? `<div class="pv57-callout ncert">${ico("check", true)}<div>${esc(qa.a)}</div></div>` : ""}
            </div>
          `;
        }).join("")}
      ` : ""}
    `;
  }

  // ── MODULE 3: SRS FLASHCARDS v59 (FIXED 3D FLIP + TOP START + 1-TAP DECK PLAY + ZERO FLICKER!) ──
  function renderFlashcardsDeck() {
    const now = Date.now() / 1000;
    const all = _catalog.flashcards;
    let dueN = 0, newN = 0, mastN = 0;
    all.forEach((fc) => {
      const r = (_userState.srs || {})[fc.id];
      if (!r) { newN++; dueN++; }
      else { if (r.due_ts <= now) dueN++; if (r.box >= 2) mastN++; }
    });
    const pool = all.filter((fc) => {
      if (_fcKind !== "all" && fc.kind !== _fcKind) return false;
      if (_fcSubjs.size > 0 && !_fcSubjs.has(fc.subject_id)) return false;
      return true;
    });
    const sessN = _fcSize === 0 ? pool.length : Math.min(_fcSize, pool.length);

    return `
      ${renderHeader("Flashcards", "Spaced-repetition active recall drills across every chapter")}
      <div class="pv57-kpi-row cols-4">
        <div class="pv57-kpi"><div class="pv57-kpi-val">${dueN}</div><div class="pv57-kpi-lbl">due now</div></div>
        <div class="pv57-kpi"><div class="pv57-kpi-val">${newN}</div><div class="pv57-kpi-lbl">new</div></div>
        <div class="pv57-kpi"><div class="pv57-kpi-val" style="color:#10b981">${mastN}</div><div class="pv57-kpi-lbl">mastered</div></div>
        <div class="pv57-kpi"><div class="pv57-kpi-val" style="color:#f59e0b">${_userState.streak_days || 0}</div><div class="pv57-kpi-lbl">day streak</div></div>
      </div>

      <!-- PROMINENT TOP LAUNCH BAR (Always visible without scrolling!) -->
      <div class="pv59-fc-topbar">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
          <span class="pv57-kicker" style="margin-right:4px">SESSION</span>
          ${[[10, "10"], [20, "20"], [30, "30"], [0, "All"]].map(([n, lbl]) =>
            `<button type="button" class="pv57-chip ${_fcSize === n ? "active" : ""}" data-pv-fcsz="${n}" style="padding:5px 11px;font-size:12px">${lbl}</button>`
          ).join("")}
        </div>
        <button type="button" class="pv57-present-bar" id="pv57-fc-start" style="width:auto;padding:11px 20px;border-radius:14px" ${sessN === 0 ? "disabled" : ""}>
          ${ico("play", true)}<span>Start session · ${sessN} cards</span>
        </button>
      </div>

      <div class="pv57-seg cols-3">
        <button type="button" class="pv57-seg-btn ${_fcKind === "all" ? "active" : ""}" data-pv-fck="all">Everything (${all.length})</button>
        <button type="button" class="pv57-seg-btn ${_fcKind === "formula" ? "active" : ""}" data-pv-fck="formula">Formulas</button>
        <button type="button" class="pv57-seg-btn ${_fcKind === "qa" ? "active" : ""}" data-pv-fck="qa">Terms &amp; Q&amp;A</button>
      </div>

      <div style="display:flex;justify-content:space-between;align-items:center">
        <div class="pv57-kicker">TAP SUBJECT TO FILTER · OR TAP PLAY TO START IMMEDIATELY</div>
        ${_fcSubjs.size ? `<button type="button" class="pv57-util-btn" id="pv57-fc-clr" style="padding:5px 10px;font-size:12px">Clear (${_fcSubjs.size})</button>` : ""}
      </div>

      <div class="pv57-grid-2">
        ${_catalog.subjects.map((s) => {
          const cnt = all.filter((fc) => fc.subject_id === s.id && (_fcKind === "all" || fc.kind === _fcKind)).length;
          const sel = _fcSubjs.has(s.id);
          return `
            <div class="pv57-bento-card ${sel ? "selected" : ""}" data-pv-fcsub="${s.id}" style="min-height:118px;--pv-col:${s.color};--pv-wash:${s.wash};--pv-wash-d:${s.wash.replace("0.14","0.24")}">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
                <div class="pv57-bento-ico">${ico(s.icon)}</div>
                ${cnt > 0 ? `<button type="button" class="pv59-deck-play" data-pv-fcplay="${s.id}">${ico("play", true)}<span>Play</span></button>` : ""}
              </div>
              <div>
                <div class="pv57-bento-name">${esc(s.name)}</div>
                <div class="pv57-bento-desc">${cnt} cards${sel ? " · selected" : ""}</div>
              </div>
            </div>
          `;
        }).join("")}
      </div>
      <div class="pv57-sub" style="text-align:center">Expanding SRS gaps (1, 3, 7, 14, 30 days) synced to ELISHA Cloud Vault.</div>
    `;
  }

  function startFlashcardSession(customPool = null) {
    let pool = customPool || _catalog.flashcards.filter((fc) => {
      if (_fcKind !== "all" && fc.kind !== _fcKind) return false;
      if (_fcSubjs.size > 0 && !_fcSubjs.has(fc.subject_id)) return false;
      return true;
    });
    if (!pool.length) { toast("No flashcards in this selection."); return; }
    pool = pool.slice().sort((a, b) => {
      const ra = (_userState.srs || {})[a.id];
      const rb = (_userState.srs || {})[b.id];
      return (ra ? ra.due_ts : 0) - (rb ? rb.due_ts : 0);
    });
    _fcQueue = _fcSize === 0 ? pool.slice(0, 80) : pool.slice(0, _fcSize);
    _fcIdx = 0; _fcFlipped = false; _fcGoodCount = 0; _fcReviewedCount = 0;
    _view = "fc_play";
    recordContinue("flashcards", "SRS Flashcards", `${_fcQueue.length} cards session`);
    render();
    const sc = $("main-scroll"); if (sc) sc.scrollTop = 0;
  }

  function renderFlashcardPlayer() {
    if (!_fcQueue.length || _fcIdx >= _fcQueue.length) {
      const acc = _fcReviewedCount ? Math.round((_fcGoodCount / _fcReviewedCount) * 100) : 100;
      return `
        ${renderHeader("Session complete", "Great active recall drill")}
        <div class="pv57-fcard" style="text-align:center;padding:30px 20px;align-items:center">
          <div class="pv57-bento-ico" style="width:54px;height:54px;--pv-col:#10b981">${ico("checkCirc")}</div>
          <div class="pv57-title" style="font-size:22px">All ${_fcQueue.length} cards reviewed</div>
          <div class="pv57-sub">Recall accuracy: ${acc}% · Streak: ${_userState.streak_days || 1} day(s) · Synced to Cloud Vault</div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;justify-content:center;margin-top:8px">
            <button type="button" class="pv57-present-bar" id="pv57-fc-again-sess" style="width:auto;padding:12px 22px">New Session</button>
            <button type="button" class="pv57-util-btn" id="pv57-fc-back">Back to Decks</button>
          </div>
        </div>
      `;
    }
    const card = _fcQueue[_fcIdx];
    const s = subjectById(card.subject_id);
    const pct = Math.round(((_fcIdx + 1) / _fcQueue.length) * 100);
    return `
      ${renderHeader(`Flashcards`, `Card ${_fcIdx + 1} of ${_fcQueue.length} · ${s.name}`)}
      <div style="height:6px;border-radius:99px;background:rgba(15,23,42,0.08);overflow:hidden"><div style="height:100%;width:${pct}%;background:linear-gradient(90deg,#2563eb,#7c3aed);transition:width 0.3s ease"></div></div>

      <div class="pv57-fc-scene">
        <div class="pv57-fc-card pv59-fc-enter ${_fcFlipped ? "flipped" : ""}" id="pv57-fc-card">
          <div class="pv57-fc-face pv57-fc-front">
            <div class="pv57-kicker" style="color:${s.color}">${esc(card.front_hint || s.name)}</div>
            <div style="font-size:21px;font-weight:800;color:var(--text);line-height:1.35;max-width:520px">${esc(card.front)}</div>
            <div class="pv57-sub" style="margin-top:8px">Tap card or press Space to flip</div>
            <div class="pv57-sub" style="font-size:11.5px;margin-top:auto">${esc(card.chapter)}</div>
          </div>
          <div class="pv57-fc-face pv57-fc-back">
            <div class="pv57-kicker" style="color:#10b981">ANSWER</div>
            ${card.back_latex
              ? `<div class="pv57-math-slab" style="width:100%">${renderMath(card.back_latex, true)}</div>`
              : `<div style="font-size:16px;font-weight:700;color:var(--text);line-height:1.48;max-width:520px">${esc(card.back_main || "")}</div>`}
            ${card.back_sub ? `<div class="pv57-sub" style="max-width:500px">${esc(card.back_sub)}</div>` : ""}
          </div>
        </div>
      </div>

      <div style="display:flex;justify-content:center" id="pv59-fc-flipwrap" class="${_fcFlipped ? "hidden" : ""}">
        <button type="button" class="pv57-present-bar" id="pv59-fc-flipbtn" style="width:auto;padding:12px 28px;border-radius:14px">
          ${ico("eye", true)}<span>Show Answer</span>
        </button>
      </div>

      <div id="pv59-srs-wrap" class="pv59-srs-wrap ${_fcFlipped ? "" : "hidden-srs"}">
        <div class="pv57-srs-row">
          <button type="button" class="pv57-srs-btn again" data-pv-srs="again"><span>Again</span><small>Soon (10m)</small></button>
          <button type="button" class="pv57-srs-btn good"  data-pv-srs="good"><span>Good</span><small>1–7 days</small></button>
          <button type="button" class="pv57-srs-btn easy"  data-pv-srs="easy"><span>Easy</span><small>3–30 days</small></button>
        </div>
      </div>
    `;
  }

  function flipFlashcardInPlace() {
    const fcc = $("pv57-fc-card");
    if (!fcc) return;
    haptic("selection");
    _fcFlipped = !_fcFlipped;
    fcc.classList.remove("pv59-fc-enter");
    fcc.classList.toggle("flipped", _fcFlipped);
    const srsWrap = $("pv59-srs-wrap");
    const flipWrap = $("pv59-fc-flipwrap");
    if (srsWrap) srsWrap.classList.toggle("hidden-srs", !_fcFlipped);
    if (flipWrap) flipWrap.classList.toggle("hidden", _fcFlipped);
  }

  function rateCurrentFlashcard(rating) {
    const card = _fcQueue[_fcIdx];
    if (!card) return;
    haptic(rating === "easy" ? "success" : "light");
    _fcReviewedCount += 1;
    if (rating !== "again") _fcGoodCount += 1;
    const now = Date.now() / 1000;
    const prev = (_userState.srs || {})[card.id] || { box: 0 };
    _userState.srs[card.id] = {
      box: rating === "again" ? 0 : prev.box + (rating === "easy" ? 2 : 1),
      due_ts: now + (rating === "again" ? 600 : (rating === "easy" ? 3 : 1) * 86400),
    };
    _saveLocalState();
    api("/api/v56/vault/srs", { method: "POST", body: { card_id: card.id, rating } })
      .then((f) => { if (f && f.srs) { _userState = f; _saveLocalState(); } })
      .catch(() => {});
    if (rating === "again" && _fcQueue.length < 40) _fcQueue.push(card);
    _fcIdx += 1; _fcFlipped = false; render();
  }

  // ── MODULE 4: LOG & REFERENCE TABLES v59 (10 POWERHOUSE TABS!) ──
  function renderTables() {
    const tabs = [
      ["log", "Log table"], ["antilog", "Antilog"], ["trig", "Trigonometry"],
      ["powers", "Powers & roots"], ["calculus", "Calculus & Math"],
      ["electrochem", "Electrochem E°"], ["pka", "pKa & Indicators"],
      ["solubility", "Solubility & Flame"], ["org_tests", "Organic Tests"],
      ["iupac_prio", "IUPAC Priority"], ["periodic_exc", "Periodic Exceptions"],
      ["ores_alloys", "Ores & Alloys"], ["phy_graphs", "Physics Graphs"],
      ["dim_pairs", "Dimensions Pairs"], ["bio_data", "Bio Scientists"],
      ["hormones", "Hormones"], ["diseases_vec", "Diseases & Vectors"],
      ["genetics_rat", "Genetics Ratios"], ["handy", "Handy values"], ["si", "SI & Greek"],
    ];
    let body = "";
    if (_tblTab === "log" || _tblTab === "antilog") {
      const isLog = _tblTab === "log";
      const info = isLog ? computeLogInfo(_tblFind) : computeAntilogInfo(_tblFind);
      const calcStrip = info ? (isLog ? `
        <div class="pv57-calc-strip">
          <b>log₁₀(${info.val}) = ${info.exact.toFixed(4)}</b><br/>
          Characteristic: <b>${info.charac}</b> · Row <b>${info.row}</b>, Col <b>${info.col}</b> = <b>${String(info.baseMant).padStart(4,"0")}</b>${info.md ? ` + Mean diff (${info.md}) = <b>+${info.mdVal}</b>` : ""}
        </div>` : `
        <div class="pv57-calc-strip">
          <b>antilog(${info.val}) = ${info.exact.toPrecision(5)}</b><br/>
          Row <b>.${String(info.row).padStart(2,"0")}</b>, Col <b>${info.col}</b> = <b>${info.baseVal}</b>${info.md ? ` + Mean diff (${info.md}) = <b>+${info.mdVal}</b>` : ""} × 10<sup>${info.charac}</sup>
        </div>`) : "";

      let rowsHtml = "";
      const startR = isLog ? 10 : 0;
      for (let r = startR; r <= 99; r++) {
        const hl = info && info.row === r;
        let tds = `<td class="pv-rh">${isLog ? r : "." + String(r).padStart(2, "0")}</td>`;
        for (let c = 0; c <= 9; c++) {
          const val = isLog
            ? String(Math.round(Math.log10((r * 10 + c) / 100) * 10000)).padStart(4, "0")
            : String(Math.round(Math.pow(10, (r * 10 + c) / 1000) * 1000));
          tds += `<td class="${hl && info.col === c ? "pv-hl-c" : ""}">${val}</td>`;
        }
        for (let d = 1; d <= 9; d++) {
          const diff = isLog
            ? Math.round((Math.log10((r * 10 + d / 10) / 100) - Math.log10((r * 10) / 100)) * 10000)
            : Math.round((Math.pow(10, (r * 10 + d / 10) / 1000) - Math.pow(10, (r * 10) / 1000)) * 1000);
          tds += `<td class="pv-md ${hl && info.md === d ? "pv-hl-m" : ""}">${diff}</td>`;
        }
        rowsHtml += `<tr class="${hl ? "pv-hl" : ""}" ${hl ? 'id="pv57-hl-row"' : ""}>${tds}</tr>`;
      }
      body = `
        <div style="display:flex;gap:8px;align-items:center">
          <div class="pv57-search-wrap" style="flex:1">
            <span class="pv57-search-ico">${ico("search", true)}</span>
            <input id="pv57-tbl-find" class="pv57-search" type="number" step="any" placeholder="${isLog ? "Number, e.g. 3.456 or 0.0724" : "Log value, e.g. 1.3892 or 0.3010"}" value="${esc(_tblFind)}" />
          </div>
          <button type="button" class="pv57-present-bar" id="pv57-tbl-go" style="width:auto;padding:12px 18px;border-radius:14px">Find</button>
        </div>
        ${calcStrip}
        <div class="pv57-log-scroll">
          <table class="pv57-log-tbl">
            <thead>
              <tr><th>${isLog ? "x" : ".x"}</th>${[0,1,2,3,4,5,6,7,8,9].map((c) => `<th>${c}</th>`).join("")}${[1,2,3,4,5,6,7,8,9].map((d) => `<th style="color:#059669">${d}</th>`).join("")}</tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </div>
      `;
    } else if (_tblTab === "trig") {
      const std = [[0,"0","1","0"],[15,"(√3−1)/2√2","(√3+1)/2√2","2−√3"],[30,"1/2","√3/2","1/√3"],[37,"3/5","4/5","3/4"],[45,"1/√2","1/√2","1"],[53,"4/5","3/5","4/3"],[60,"√3/2","1/2","√3"],[75,"(√3+1)/2√2","(√3−1)/2√2","2+√3"],[90,"1","0","∞"]];
      const idents = [
        ["\\sin^2\\theta + \\cos^2\\theta = 1", "1 + \\tan^2\\theta = \\sec^2\\theta"],
        ["\\sin 2\\theta = 2\\sin\\theta\\cos\\theta", "\\cos 2\\theta = 1 - 2\\sin^2\\theta = 2\\cos^2\\theta - 1"],
        ["\\sin(A\\pm B) = \\sin A\\cos B \\pm \\cos A\\sin B", "\\cos(A\\pm B) = \\cos A\\cos B \\mp \\sin A\\sin B"],
        ["\\sin\\theta \\approx \\theta,\\;\\tan\\theta \\approx \\theta,\\;\\cos\\theta \\approx 1-\\frac{\\theta^2}{2}", "\\text{Small angles } (\\theta < 10^\\circ \\text{ in rad})"],
      ];
      let degRows = "";
      for (let d = 0; d <= 90; d++) {
        const rad = (d * Math.PI) / 180;
        degRows += `<tr><td><b>${d}°</b></td><td>${Math.sin(rad).toFixed(4)}</td><td>${Math.cos(rad).toFixed(4)}</td><td>${d === 90 ? "∞" : Math.tan(rad).toFixed(4)}</td><td>${d === 0 ? "∞" : (1 / Math.tan(rad)).toFixed(4)}</td></tr>`;
      }
      body = `
        <div class="pv57-sec-hdr">Standard angles (incl. 15°, 37°, 53°, 75°)</div>
        <div class="pv57-tbl-wrap"><table class="pv57-tbl" style="font-family:JetBrains Mono,monospace"><thead><tr><th>θ</th><th>sin θ</th><th>cos θ</th><th>tan θ</th></tr></thead><tbody>${std.map((r) => `<tr><td><b>${r[0]}°</b></td><td>${r[1]}</td><td>${r[2]}</td><td>${r[3]}</td></tr>`).join("")}</tbody></table></div>
        <div class="pv57-sec-hdr">Key Physics Trigonometry Identities</div>
        <div style="display:flex;flex-direction:column;gap:8px">${idents.map(([a, b]) => `<div class="pv57-math-slab" style="padding:11px;font-size:14px">${renderMath(a + " \\quad | \\quad " + b, false)}</div>`).join("")}</div>
        <div class="pv57-sec-hdr">Every degree (0° – 90°)</div>
        <div class="pv57-log-scroll"><table class="pv57-tbl" style="font-family:JetBrains Mono,monospace"><thead><tr><th>θ</th><th>sin</th><th>cos</th><th>tan</th><th>cot</th></tr></thead><tbody>${degRows}</tbody></table></div>
      `;
    } else if (_tblTab === "powers") {
      let rows = "";
      for (let n = 1; n <= 50; n++) rows += `<tr><td><b>${n}</b></td><td>${n*n}</td><td>${n*n*n}</td><td>${Math.sqrt(n).toFixed(4)}</td><td>${Math.cbrt(n).toFixed(4)}</td><td>${(1/n).toFixed(4)}</td></tr>`;
      body = `<div class="pv57-log-scroll"><table class="pv57-tbl" style="font-family:JetBrains Mono,monospace"><thead><tr><th>n</th><th>n²</th><th>n³</th><th>√n</th><th>∛n</th><th>1/n</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    } else if (_tblTab === "calculus") {
      const calcRows = [
        ["Power Rule", "\\frac{d}{dx}(x^n) = n x^{n-1}", "\\int x^n\\,dx = \\frac{x^{n+1}}{n+1} + C\\;(n\\neq -1)"],
        ["Exponential", "\\frac{d}{dx}(e^{ax}) = a e^{ax}", "\\int e^{ax}\\,dx = \\frac{e^{ax}}{a} + C"],
        ["Logarithm", "\\frac{d}{dx}(\\ln x) = \\frac{1}{x}", "\\int \\frac{1}{x}\\,dx = \\ln|x| + C"],
        ["Sine", "\\frac{d}{dx}(\\sin ax) = a\\cos ax", "\\int \\sin(ax)\\,dx = -\\frac{\\cos ax}{a} + C"],
        ["Cosine", "\\frac{d}{dx}(\\cos ax) = -a\\sin ax", "\\int \\cos(ax)\\,dx = \\frac{\\sin ax}{a} + C"],
        ["Tangent", "\\frac{d}{dx}(\\tan x) = \\sec^2 x", "\\int \\sec^2 x\\,dx = \\tan x + C"],
        ["Binomial (|x|≪1)", "(1 + x)^n \\approx 1 + nx", "(1 - x)^{-n} \\approx 1 + nx"],
        ["Quadratic Roots", "x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}", "\\text{Sum} = -\\frac{b}{a},\\quad \\text{Prod} = \\frac{c}{a}"],
        ["AP & GP Sum", "S_{\\text{AP}} = \\frac{n}{2}[2a + (n-1)d]", "S_{\\infty,\\text{GP}} = \\frac{a}{1 - r}\\;(|r|<1)"],
      ];
      body = `
        <div class="pv57-sec-hdr">Physics Essential Calculus &amp; Algebra Toolkit</div>
        <div style="display:flex;flex-direction:column;gap:10px">
          ${calcRows.map(([nm, l1, l2]) => `
            <div class="pv57-fcard" style="padding:14px 16px">
              <div class="pv57-fcard-title" style="font-size:13.5px">${esc(nm)}</div>
              <div class="pv57-math-slab" style="padding:11px;font-size:14.5px">${renderMath(l1 + " \\qquad \\big| \\qquad " + l2, false)}</div>
            </div>
          `).join("")}
        </div>
      `;
    } else if (_tblTab === "electrochem") {
      const ecs = [
        ["Li⁺ + e⁻ → Li", "−3.05 V", "Strongest reducing agent in water ★"],
        ["K⁺ + e⁻ → K", "−2.93 V", "Highly reactive alkali metal"],
        ["Ca²⁺ + 2e⁻ → Ca", "−2.87 V", "Displaces H₂ from cold water"],
        ["Na⁺ + e⁻ → Na", "−2.71 V", "Alkali metal"],
        ["Mg²⁺ + 2e⁻ → Mg", "−2.36 V", "Sacrificial anode"],
        ["Al³⁺ + 3e⁻ → Al", "−1.66 V", "Thermite reductant"],
        ["Zn²⁺ + 2e⁻ → Zn", "−0.76 V", "Daniell cell anode"],
        ["Cr³⁺ + 3e⁻ → Cr", "−0.74 V", "3d transition metal"],
        ["Fe²⁺ + 2e⁻ → Fe", "−0.44 V", "Rusting / corrosion"],
        ["Ni²⁺ + 2e⁻ → Ni", "−0.25 V", "Above H₂"],
        ["2H⁺ + 2e⁻ → H₂ (SHE)", "0.00 V", "Standard Hydrogen Electrode Reference ★"],
        ["Cu²⁺ + 2e⁻ → Cu", "+0.34 V", "ONLY 3d metal with +ve E° ★"],
        ["I₂ + 2e⁻ → 2I⁻", "+0.54 V", "Weakest oxidising halogen"],
        ["Fe³⁺ + e⁻ → Fe²⁺", "+0.77 V", "Oxidises I⁻ to I₂"],
        ["Ag⁺ + e⁻ → Ag", "+0.80 V", "Noble coinage metal"],
        ["Br₂ + 2e⁻ → 2Br⁻", "+1.09 V", "Oxidises I⁻"],
        ["O₂ + 4H⁺ + 4e⁻ → 2H₂O", "+1.23 V", "Water oxidation potential"],
        ["Cr₂O₇²⁻ + 14H⁺ + 6e⁻ → 2Cr³⁺", "+1.33 V", "Acidic dichromate oxidant"],
        ["Cl₂ + 2e⁻ → 2Cl⁻", "+1.36 V", "Oxidises Br⁻ & I⁻"],
        ["MnO₄⁻ + 8H⁺ + 5e⁻ → Mn²⁺", "+1.51 V", "Strong permanganate oxidant"],
        ["F₂ + 2e⁻ → 2F⁻", "+2.87 V", "Strongest oxidising agent ★"],
      ];
      body = `
        <div class="pv57-callout ncert">${ico("book", true)}<div><div class="pv57-callout-lbl">NCERT RULE</div>More NEGATIVE E° ⇒ Stronger Reducing Agent (Anode). More POSITIVE E° ⇒ Stronger Oxidising Agent (Cathode).</div></div>
        <div class="pv57-log-scroll"><table class="pv57-tbl"><thead><tr><th>Reduction Half-Reaction</th><th>E° (298 K)</th><th>NEET Note</th></tr></thead><tbody>${ecs.map((r) => `<tr><td style="font-family:JetBrains Mono,monospace;font-weight:700">${esc(r[0])}</td><td style="font-family:JetBrains Mono,monospace;color:${r[1].startsWith("+") ? "#dc2626" : (r[1].startsWith("−") ? "#2563eb" : "#059669")};font-weight:800">${esc(r[1])}</td><td>${esc(r[2])}</td></tr>`).join("")}</tbody></table></div>
      `;
    } else if (_tblTab === "pka") {
      const inds = [
        ["Methyl Orange", "3.1 – 4.4", "Red", "Yellow", "Strong Acid vs Weak Base"],
        ["Methyl Red", "4.2 – 6.3", "Red", "Yellow", "Acidic range"],
        ["Litmus", "5.0 – 8.0", "Red", "Blue", "Neutral check"],
        ["Bromothymol Blue", "6.0 – 7.6", "Yellow", "Blue", "Neutral titration"],
        ["Phenol Red", "6.8 – 8.4", "Yellow", "Red", "Physiological pH"],
        ["Phenolphthalein", "8.3 – 10.0", "Colourless", "Pink", "Weak Acid vs Strong Base ★"],
      ];
      const pkas = [
        ["Picric acid", "0.38", "Reacts with NaHCO₃"], ["Formic acid (HCOOH)", "3.75", "Stronger than Benzoic & Acetic"],
        ["Benzoic acid (PhCOOH)", "4.20", "Stronger than Acetic"], ["Acetic acid (CH₃COOH)", "4.76", "Classic buffer acid"],
        ["Carbonic acid (H₂CO₃)", "6.35", "NaHCO₃ cutoff threshold ★"], ["Phenol (PhOH)", "10.0", "Does NOT react with NaHCO₃"],
        ["Water (H₂O)", "15.7", "Neutral reference"], ["Ethanol (C₂H₅OH)", "15.9", "Weaker than H₂O (MeOH = 15.5!)"],
      ];
      body = `
        <div class="pv57-sec-hdr">Acid–Base Indicators (pH Range &amp; Colour)</div>
        <div class="pv57-tbl-wrap"><table class="pv57-tbl"><thead><tr><th>Indicator</th><th>pH Range</th><th>Acidic</th><th>Basic</th><th>Best Titration</th></tr></thead><tbody>${inds.map((r) => `<tr><td><b>${r[0]}</b></td><td style="font-family:JetBrains Mono,monospace">${r[1]}</td><td>${r[2]}</td><td>${r[3]}</td><td>${r[4]}</td></tr>`).join("")}</tbody></table></div>
        <div class="pv57-sec-hdr">Important NCERT pKa Values (Lower pKa = Stronger Acid)</div>
        <div class="pv57-tbl-wrap"><table class="pv57-tbl"><thead><tr><th>Acid</th><th>pKa</th><th>Exam Fact</th></tr></thead><tbody>${pkas.map((r) => `<tr><td><b>${r[0]}</b></td><td style="font-family:JetBrains Mono,monospace;color:#2563eb;font-weight:800">${r[1]}</td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>
      `;
    } else if (_tblTab === "solubility") {
      const flames = [
        ["Lithium (Li⁺)", "Crimson Red", "670.8 nm"], ["Sodium (Na⁺)", "Golden Yellow", "589.2 nm (D-line)"],
        ["Potassium (K⁺)", "Lilac / Violet", "766.5 nm"], ["Rubidium (Rb⁺)", "Red-Violet", "780.0 nm"],
        ["Cesium (Cs⁺)", "Blue", "455.5 nm"], ["Calcium (Ca²⁺)", "Brick Red", "s-Block Group 2"],
        ["Strontium (Sr²⁺)", "Crimson", "s-Block Group 2"], ["Barium (Ba²⁺)", "Apple Green", "s-Block Group 2 ★"],
        ["Copper (Cu²⁺)", "Bluish Green", "d-Block"], ["Be & Mg", "NO Flame Colour ★", "High IE — electrons not excited!"],
      ];
      const ppts = [
        ["AgCl / BaSO₄ / PbSO₄", "White ppt", "AgCl soluble in NH₄OH; BaSO₄ insoluble in acids"],
        ["AgBr", "Pale Yellow ppt", "Sparingly soluble in NH₄OH"],
        ["AgI / PbI₂ / CHI₃", "Bright Yellow ppt", "AgI insoluble in NH₄OH"],
        ["CuS / PbS / Ag₂S / HgS", "Black ppt", "Group II sulphides"],
        ["CdS / As₂S₃", "Yellow ppt", "Group II sulphides"],
        ["ZnS", "White ppt", "Group IV sulphide"],
        ["MnS", "Buff / Flesh Pink", "Group IV sulphide"],
        ["Fe₄[Fe(CN)₆]₃", "Prussian Blue", "Confirms N in Lassaigne / Fe³⁺"],
      ];
      body = `
        <div class="pv57-sec-hdr">Flame Test Colours (NCERT s-Block &amp; Salt Analysis)</div>
        <div class="pv57-tbl-wrap"><table class="pv57-tbl"><thead><tr><th>Cation</th><th>Flame Colour</th><th>Key Fact</th></tr></thead><tbody>${flames.map((r) => `<tr><td><b>${r[0]}</b></td><td style="font-weight:700">${r[1]}</td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>
        <div class="pv57-sec-hdr">Important Precipitate Colours (Qualitative Analysis)</div>
        <div class="pv57-tbl-wrap"><table class="pv57-tbl"><thead><tr><th>Precipitate</th><th>Colour</th><th>Solubility / Test Note</th></tr></thead><tbody>${ppts.map((r) => `<tr><td style="font-family:JetBrains Mono,monospace;font-weight:700">${r[0]}</td><td><b>${r[1]}</b></td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>
      `;
    } else if (_tblTab === "org_tests") {
      const ot = [
        ["Lucas Test", "conc. HCl + anh. ZnCl₂", "3° immediate turbidity, 2° ~5 min, 1° only on heating", "1°, 2°, 3° Alcohols"],
        ["Tollens' Test", "Ammoniacal AgNO₃ (Δ)", "Bright silver mirror on tube wall", "All Aldehydes, HCOOH, Terminal alkynes"],
        ["Fehling's Test", "CuSO₄ + Rochelle salt + NaOH", "Brick-red Cu₂O precipitate", "Aliphatic aldehydes ONLY (NOT Benzaldehyde ★)"],
        ["Iodoform Test", "I₂ + NaOH (warm)", "Yellow CHI₃ precipitate (antiseptic smell)", "CH₃CO– or CH₃CH(OH)– (Ethanol, Acetone, Me-ketones)"],
        ["2,4-DNP (Brady's)", "2,4-Dinitrophenylhydrazine", "Yellow / Orange / Red crystalline ppt", "All Aldehydes & Ketones"],
        ["Neutral FeCl₃", "Aq. neutral FeCl₃", "Violet / Blue / Purple colouration", "Phenols & Enols"],
        ["NaHCO₃ Test", "Sat. aq. NaHCO₃", "Brisk CO₂ effervescence", "Carboxylic acids, Picric acid (NOT Phenol ★)"],
        ["Carbylamine Test", "CHCl₃ + alc. KOH (Δ)", "Foul-smelling isocyanide (R–NC)", "1° Amines ONLY (Aliphatic & Aromatic)"],
        ["Hinsberg Test", "PhSO₂Cl + aq. KOH", "1° soluble, 2° insoluble, 3° no reaction", "1°, 2°, 3° Amine distinction"],
        ["Bromine Water", "Br₂ / H₂O", "Orange-brown decolourises; white ppt with Phenol/Aniline", "Unsaturation (C=C, C≡C), Phenol, Aniline"],
      ];
      body = `<div class="pv57-sec-hdr">NCERT Qualitative Organic Functional Group Tests</div><div class="pv57-log-scroll"><table class="pv57-tbl"><thead><tr><th>Test</th><th>Reagent</th><th>Positive Observation</th><th>Compounds</th></tr></thead><tbody>${ot.map((r) => `<tr><td><b>${r[0]}</b></td><td style="font-family:JetBrains Mono,monospace;font-size:12px">${r[1]}</td><td>${r[2]}</td><td>${r[3]}</td></tr>`).join("")}</tbody></table></div>`;
    } else if (_tblTab === "iupac_prio") {
      const iu = [
        ["1 (Highest)", "Carboxylic Acid (–COOH)", "carboxy-", "-oic acid"],
        ["2", "Sulphonic Acid (–SO₃H)", "sulpho-", "-sulphonic acid"],
        ["3", "Anhydride (–CO–O–CO–)", "—", "-oic anhydride"],
        ["4", "Ester (–COOR)", "alkoxycarbonyl-", "-oate"],
        ["5", "Acyl Halide (–COCl)", "halocarbonyl-", "-oyl halide"],
        ["6", "Amide (–CONH₂)", "carbamoyl-", "-amide"],
        ["7", "Nitrile (–CN)", "cyano-", "-nitrile"],
        ["8", "Aldehyde (–CHO)", "formyl- / oxo-", "-al"],
        ["9", "Ketone (>C=O)", "oxo- / keto-", "-one"],
        ["10", "Alcohol (–OH)", "hydroxy-", "-ol"],
        ["11", "Amine (–NH₂)", "amino-", "-amine"],
        ["12", "Alkene / Alkyne", "—", "-ene / -yne (C=C beats C≡C at tie!)"],
        ["Always Prefix", "Ether (–OR), Halo (–X), Nitro (–NO₂)", "alkoxy-, halo-, nitro-", "Never principal suffix ★"],
      ];
      body = `<div class="pv57-sec-hdr">IUPAC Functional Group Seniority Order (Highest → Lowest)</div><div class="pv57-log-scroll"><table class="pv57-tbl"><thead><tr><th>Rank</th><th>Functional Group</th><th>Prefix</th><th>Suffix</th></tr></thead><tbody>${iu.map((r) => `<tr><td style="font-weight:800;color:#2563eb">${r[0]}</td><td><b>${r[1]}</b></td><td>${r[2]}</td><td style="font-family:JetBrains Mono,monospace">${r[3]}</td></tr>`).join("")}</tbody></table></div>`;
    } else if (_tblTab === "periodic_exc") {
      const pe = [
        ["Ionisation Energy (P2)", "Li < B < Be < C < O < N < F < Ne", "Be > B (full 2s²); N > O (half 2p³) ★"],
        ["Ionisation Energy (P3)", "Na < Al < Mg < Si < S < P < Cl < Ar", "Mg > Al (3s²); P > S (3p³) ★"],
        ["Electron Affinity", "Cl > F > Br > I  |  S > Se > Te > O", "Compact 2p causes e⁻ repulsion in F & O!"],
        ["Group 13 Radius", "B < Ga < Al < In < Tl", "Ga < Al due to poor 3d shielding ★"],
        ["Group 1 Density", "Li < K < Na < Rb < Cs", "K < Na due to vacant 3d volume jump!"],
        ["Halogen Bond Energy", "Cl₂ > Br₂ > F₂ > I₂", "F–F weakened by lone-pair repulsion ★"],
        ["Hydride Boiling Point", "H₂O > HF > NH₃  |  SbH₃ > NH₃ > AsH₃ > PH₃", "H-bonding + molar mass dispersion"],
        ["Oxides Nature", "Amphoteric: BeO, Al₂O₃, ZnO, SnO, PbO, Cr₂O₃", "Neutral: CO, NO, N₂O ★"],
      ];
      body = `<div class="pv57-sec-hdr">Must-Know NCERT Periodic &amp; Inorganic Exceptions</div><div class="pv57-log-scroll"><table class="pv57-tbl"><thead><tr><th>Property</th><th>Exact NCERT Order</th><th>Reason</th></tr></thead><tbody>${pe.map((r) => `<tr><td><b>${r[0]}</b></td><td style="font-family:JetBrains Mono,monospace;font-size:12px">${r[1]}</td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>`;
    } else if (_tblTab === "ores_alloys") {
      const oa = [
        ["Bauxite", "Al₂O₃·xH₂O", "Chief ore of Aluminium (Baeyer's leaching)"],
        ["Haematite / Magnetite", "Fe₂O₃ / Fe₃O₄", "Iron oxide ores (Siderite = FeCO₃, Iron pyrites = FeS₂)"],
        ["Copper Pyrites / Malachite", "CuFeS₂ / CuCO₃·Cu(OH)₂", "Copper ores (Cuprite = Cu₂O, Copper glance = Cu₂S)"],
        ["Zinc Blende / Calamine", "ZnS / ZnCO₃", "Zinc ores (Zincite = ZnO)"],
        ["Galena / Cinnabar", "PbS / HgS", "Lead & Mercury sulphide ores (Froth floatation)"],
        ["Brass", "Cu (60–80%) + Zn (20–40%)", "Classic alloy (Cu + Zn)"],
        ["Bronze", "Cu (75–90%) + Sn (10–25%)", "Statues & coins (Cu + Tin)"],
        ["German Silver", "Cu + Zn + Ni", "Contains ZERO Silver (Ag = 0% ★)!"],
        ["Solder / Nichrome", "Pb + Sn / Ni + Cr + Fe", "Low-MP electrical solder / High-resistance heating coils"],
        ["Stainless Steel", "Fe + Cr + Ni + C", "Corrosion-resistant alloy"],
      ];
      body = `<div class="pv57-sec-hdr">NCERT Metallurgy Ores &amp; High-Yield Alloys</div><div class="pv57-log-scroll"><table class="pv57-tbl"><thead><tr><th>Name</th><th>Formula / Composition</th><th>NCERT Note</th></tr></thead><tbody>${oa.map((r) => `<tr><td><b>${r[0]}</b></td><td style="font-family:JetBrains Mono,monospace;font-size:12px">${r[1]}</td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>`;
    } else if (_tblTab === "phy_graphs") {
      const pg = [
        ["x–t Graph", "Slope = Velocity v", "Concave up ⇒ a > 0; Concave down ⇒ a < 0"],
        ["v–t Graph", "Slope = Acc. a · Area = Displacement", "Area of |v|–t = Total Distance!"],
        ["F–x Graph", "Area = Work Done W", "Slope of U–x = −Force (−dU/dx)"],
        ["P–V Graph", "Area = Work W", "Adiabatic curve ALWAYS steeper than Isothermal by γ!"],
        ["SHM a–x & v–x", "a–x: Straight line (slope −ω²)", "v–x: Ellipse (Circle if ω = 1)"],
        ["Photoelectric V₀–ν", "Straight line · Slope = h/e ★", "Universal slope (same for ALL metals!); x-int = ν₀"],
        ["1/v vs 1/u (Mirror)", "Straight line · Slope = −1", "Intercepts = 1/f on both axes"],
        ["Radioactive ln N–t", "Straight line · Slope = −λ", "N vs t is exponential decay curve"],
        ["AC X_L & X_C vs f", "X_L: Straight line through origin", "X_C: Rectangular hyperbola (1/f)"],
      ];
      body = `<div class="pv57-sec-hdr">High-Yield Physics Graphs, Slopes &amp; Areas</div><div class="pv57-log-scroll"><table class="pv57-tbl"><thead><tr><th>Graph</th><th>Slope / Area</th><th>Exam Trick</th></tr></thead><tbody>${pg.map((r) => `<tr><td><b>${r[0]}</b></td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>`;
    } else if (_tblTab === "dim_pairs") {
      const dp = [
        ["[ML²T⁻²]", "Work, Energy, Torque, Heat, Couple", "Torque is vector, Work is scalar!"],
        ["[ML⁻¹T⁻²]", "Pressure, Stress, Y, K, η, Energy Density (u_E, u_B)", "All 6 have identical dimensions ★"],
        ["[ML²T⁻¹]", "Planck's Constant h & Angular Momentum L", "L = nh / 2π proves exact match!"],
        ["[MLT⁻¹]", "Linear Momentum p & Impulse J", "J = Δp"],
        ["[T]", "RC, L/R, √(LC), √(L/g)", "Circuit Time Constant Triplet ★"],
        ["[LT⁻¹]", "Velocity, 1/√(μ₀ε₀), E/B, √(gR), √(P/ρ)", "Wave & EM speed identities!"],
        ["[MT⁻²]", "Surface Tension T & Spring Constant k", "Force per unit length"],
        ["[M⁰L⁰T⁰]", "Angle, Strain, μ, Relative Density, Q-factor, Power factor", "Dimensionless constants"],
      ];
      body = `<div class="pv57-sec-hdr">NEET Favourite Same-Dimension Quantity Pairs</div><div class="pv57-log-scroll"><table class="pv57-tbl"><thead><tr><th>Dimension</th><th>Identical Quantities</th><th>Memory Hook</th></tr></thead><tbody>${dp.map((r) => `<tr><td style="font-family:JetBrains Mono,monospace;font-weight:800;color:#2563eb">${r[0]}</td><td><b>${r[1]}</b></td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>`;
    } else if (_tblTab === "bio_data") {
      const bd = [
        ["1838–39", "Schleiden & Schwann", "Cell Theory (Rudolf Virchow 1855: Omnis cellula-e cellula)"],
        ["1856–63", "Gregor Mendel", "Hybridisation experiments on Garden Pea (Pisum sativum — 7 traits)"],
        ["1869", "Friedrich Miescher", "Discovered DNA as 'Nuclein' from pus cell nuclei"],
        ["1928", "Frederick Griffith", "Transforming principle in Streptococcus pneumoniae (R & S strains)"],
        ["1944", "Avery, MacLeod, McCarty", "Biochemical proof that transforming principle is DNA"],
        ["1952", "Hershey & Chase", "Unequivocal proof DNA is genetic material (³²P DNA vs ³⁵S Protein)"],
        ["1953", "Watson & Crick / Miller", "Double-helix DNA model · Miller-Urey origin of life spark experiment"],
        ["1958", "Meselson & Stahl", "Semiconservative DNA replication in E. coli using ¹⁵N density gradient"],
        ["1969", "R.H. Whittaker", "Five-Kingdom Classification (Monera, Protista, Fungi, Plantae, Animalia)"],
        ["1971", "T.O. Diener", "Discovered Viroids (free infectious RNA without protein coat)"],
        ["1972", "Singer & Nicolson / Cohen & Boyer", "Fluid Mosaic membrane model · First Recombinant DNA plasmid"],
        ["1983", "Eli Lilly", "First genetically engineered human Insulin (Humulin — Chains A & B)"],
        ["1990", "First Gene Therapy", "4-year-old girl treated for ADA (Adenosine Deaminase) deficiency"],
        ["1997", "Rosie Transgenic Cow", "Produced human α-lactalbumin enriched milk (2.4 g/L)"],
      ];
      body = `<div class="pv57-sec-hdr">Must-Know NCERT Biology Years &amp; Scientists</div><div class="pv57-log-scroll"><table class="pv57-tbl"><thead><tr><th>Year</th><th>Scientist / Event</th><th>NCERT Contribution</th></tr></thead><tbody>${bd.map((r) => `<tr><td style="font-family:JetBrains Mono,monospace;font-weight:800;color:#2563eb">${r[0]}</td><td><b>${r[1]}</b></td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>`;
    } else if (_tblTab === "hormones") {
      const hm = [
        ["GH (Somatotropin)", "Anterior Pituitary", "Body growth · Excess: Gigantism/Acromegaly · Low: Dwarfism"],
        ["Prolactin (PRL)", "Anterior Pituitary", "Mammary gland growth & milk formation"],
        ["TSH / ACTH / LH / FSH", "Anterior Pituitary", "Stimulate Thyroid, Adrenal cortex & Gonads (LH surge = Ovulation Day 14)"],
        ["Oxytocin", "Hypothalamus (Post. Pit.)", "Vigorous uterine contractions (parturition) & milk ejection"],
        ["ADH (Vasopressin)", "Hypothalamus (Post. Pit.)", "Water reabsorption in DCT/CD · Low → Diabetes Insipidus"],
        ["Melatonin", "Pineal Gland", "24-hour diurnal rhythm (sleep-wake cycle), body temp, pigmentation"],
        ["Thyroxine (T₃, T₄)", "Thyroid Gland", "BMR, RBCs, CNS · High: Graves' · Low: Goitre / Cretinism"],
        ["PTH vs TCT", "Parathyroid / Thyroid", "PTH raises blood Ca²⁺ (Hypercalcemic); TCT lowers blood Ca²⁺"],
        ["Thymosins", "Thymus", "T-lymphocyte differentiation (degenerates in old age ★)"],
        ["Cortisol / Aldosterone", "Adrenal Cortex", "Anti-inflammatory, stress, Na⁺/water retention · Low → Addison's"],
        ["Insulin vs Glucagon", "Pancreas (β vs α cells)", "Hypoglycemic vs Hyperglycemic · Low Insulin → Diabetes Mellitus"],
        ["Auxin / GA / Cytokinin", "Plant PGRs (Promoters)", "Apical dominance / Bolting & Sugarcane length / Delay senescence"],
        ["Ethylene / ABA", "Plant PGRs (Inhibitors)", "Fruit ripening & Cucumber femaleness / Stomatal closure (Stress)"],
      ];
      body = `<div class="pv57-sec-hdr">Human Endocrine &amp; Plant Hormones Quick Sheet (NCERT)</div><div class="pv57-log-scroll"><table class="pv57-tbl"><thead><tr><th>Hormone</th><th>Source</th><th>Action &amp; Exam Disorder</th></tr></thead><tbody>${hm.map((r) => `<tr><td><b>${r[0]}</b></td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>`;
    } else if (_tblTab === "diseases_vec") {
      const dv = [
        ["Typhoid", "Salmonella typhi (Bacteria)", "Contaminated food/water · Widal Test"],
        ["Pneumonia", "Strep. pneumoniae / Haemophilus", "Droplets · Alveoli fill with fluid"],
        ["Common Cold", "Rhinoviruses (Virus)", "Droplets · Nose & upper tract (NOT lungs ★)"],
        ["Malaria", "Plasmodium vivax/falciparum (Protozoa)", "Female Anopheles · Haemozoin fever"],
        ["Amoebiasis", "Entamoeba histolytica (Protozoa)", "Houseflies (mechanical carrier) · Large intestine"],
        ["Filariasis", "Wuchereria bancrofti/malayi (Helminth)", "Female Culex · Lower limb lymphatics"],
        ["Dengue & Chikungunya", "Viruses", "Aedes mosquito ★"],
        ["Ascariasis", "Ascaris (Roundworm)", "Soil/water/veg · Internal bleeding & blockage"],
        ["Ringworm", "Microsporum, Trichophyton, Epidermophyton", "Fungi · Dry scaly skin/scalp/nail lesions"],
        ["AIDS", "HIV (Retrovirus — ssRNA)", "Destroys Helper T-cells · ELISA test"],
      ];
      body = `<div class="pv57-sec-hdr">NCERT Human Diseases, Pathogens, Vectors &amp; Tests</div><div class="pv57-log-scroll"><table class="pv57-tbl"><thead><tr><th>Disease</th><th>Pathogen</th><th>Vector / Diagnostic Key</th></tr></thead><tbody>${dv.map((r) => `<tr><td><b>${r[0]}</b></td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>`;
    } else if (_tblTab === "genetics_rat") {
      const gr = [
        ["Monohybrid F₂", "3 : 1 (Pheno) · 1 : 2 : 1 (Geno)", "Complete dominance (Law of Segregation)"],
        ["Incomplete Dominance", "1 : 2 : 1 (Both Pheno & Geno!)", "Snapdragon / Dog flower (Antirrhinum)"],
        ["Dihybrid F₂", "9 : 3 : 3 : 1", "Independent Assortment (16 boxes, 9 genotypes)"],
        ["Monohybrid / Dihybrid Test Cross", "1 : 1  |  1 : 1 : 1 : 1", "Hybrid × Homozygous recessive parent"],
        ["ABO Blood Group", "3 Alleles · 6 Genotypes · 4 Phenotypes", "Codominance (IᴬIᴮ) + Multiple Allelism"],
        ["Stop Codons (3)", "UAA, UAG, UGA", "Do NOT code for any amino acid (Release factors)"],
        ["Start Codon", "AUG (Methionine)", "Dual role: Initiation + Codes Methionine"],
        ["Down's / Klinefelter / Turner", "47 (+21) · 47 (XXY) · 45 (XO)", "Chromosomal aneuploidy (Non-disjunction)"],
      ];
      body = `<div class="pv57-sec-hdr">Genetics Ratios, Codons &amp; Chromosomal Disorders</div><div class="pv57-log-scroll"><table class="pv57-tbl"><thead><tr><th>Concept</th><th>Exact Ratio / Code</th><th>NCERT Highlight</th></tr></thead><tbody>${gr.map((r) => `<tr><td><b>${r[0]}</b></td><td style="font-family:JetBrains Mono,monospace;font-weight:700;color:#2563eb">${r[1]}</td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>`;
    } else if (_tblTab === "handy") {
      const h = [
        ["π", "3.1416", "π² ≈ 9.87 ≈ g"], ["1/π", "0.3183", "Used in AC avg = 2I₀/π ≈ 0.637 I₀"],
        ["e (Euler)", "2.7183", "1/e ≈ 0.3679 (37% remaining at t = τ)"], ["e²", "7.3891", "1 − 1/e ≈ 0.632 (63% charging!)"],
        ["ln 2", "0.6931", "T½ = 0.693/λ = 0.693/k"], ["ln 10", "2.3026", "ln x = 2.303 log₁₀ x"],
        ["log₁₀ 2", "0.3010", "log 4 = 0.602, log 8 = 0.903"], ["log₁₀ 3", "0.4771", "log 6 = 0.778, log 9 = 0.954"],
        ["log₁₀ 5", "0.6990", "1 − log 2"], ["log₁₀ 7", "0.8451", "pH numericals"],
        ["√2", "1.4142", "1/√2 ≈ 0.7071 (I_rms = 0.707 I₀)"], ["√3", "1.7321", "√3/2 ≈ 0.8660"],
        ["√5", "2.2361", "√10 ≈ 3.1623"], ["1/6 / 1/7 / 1/8", "0.167 / 0.143 / 0.125", "Fast mental division"],
      ];
      body = `<div class="pv57-tbl-wrap"><table class="pv57-tbl"><thead><tr><th>Expression</th><th>Value</th><th>Exam Shortcut</th></tr></thead><tbody>${h.map((r) => `<tr><td style="font-family:JetBrains Mono,monospace"><b>${r[0]}</b></td><td style="font-family:JetBrains Mono,monospace;color:#2563eb;font-weight:700">${r[1]}</td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>`;
    } else {
      const si = [["yotta","Y","10²⁴"],["zetta","Z","10²¹"],["exa","E","10¹⁸"],["peta","P","10¹⁵"],["tera","T","10¹²"],["giga","G","10⁹"],["mega","M","10⁶"],["kilo","k","10³"],["deci","d","10⁻¹"],["centi","c","10⁻²"],["milli","m","10⁻³"],["micro","μ","10⁻⁶"],["nano","n","10⁻⁹"],["pico","p","10⁻¹²"],["femto","f","10⁻¹⁵"],["atto","a","10⁻¹⁸"]];
      const greek = [
        ["Α, α","Alpha","Angular acc / α-decay / Temp coeff"], ["Β, β","Beta","Fringe width / β-decay / COP"],
        ["Γ, γ","Gamma","Cp/Cv ratio / Volume expansion"], ["Δ, δ","Delta","Change / Angle of dip / Deviation"],
        ["Ε, ε","Epsilon","Permittivity (ε₀) / EMF / Strain"], ["Ζ, ζ","Zeta","Damping ratio"],
        ["Η, η","Eta","Efficiency / Viscosity / Shear modulus"], ["Θ, θ","Theta","Angle / Temperature"],
        ["Κ, κ","Kappa","Conductivity / Dielectric constant"], ["Λ, λ","Lambda","Wavelength / Decay const / Molar cond."],
        ["Μ, μ","Mu","Friction / Refractive index / Permeability"], ["Ν, ν","Nu","Frequency / Wave number ν̄"],
        ["Ξ, ξ","Xi","Extent of reaction"], ["Π, π","Pi","3.1416 / Osmotic pressure"],
        ["Ρ, ρ","Rho","Density / Resistivity"], ["Σ, σ","Sigma","Summation / Stefan const / Surface charge"],
        ["Τ, τ","Tau","Torque / Time constant / Mean life"], ["Φ, φ","Phi","Flux / Phase / Work function"],
        ["Χ, χ","Chi","Mole fraction / Susceptibility"], ["Ψ, ψ","Psi","Wavefunction / Water potential"],
        ["Ω, ω","Omega","Ohm (Ω) / Angular velocity (ω)"],
      ];
      body = `
        <div class="pv57-sec-hdr">SI prefixes</div>
        <div class="pv57-tbl-wrap"><table class="pv57-tbl"><thead><tr><th>Prefix</th><th>Symbol</th><th>Factor</th></tr></thead><tbody>${si.map((r) => `<tr><td>${r[0]}</td><td><b>${r[1]}</b></td><td style="font-family:JetBrains Mono,monospace">${r[2]}</td></tr>`).join("")}</tbody></table></div>
        <div class="pv57-sec-hdr">Greek Alphabet (Physics &amp; Chemistry Usage)</div>
        <div class="pv57-tbl-wrap"><table class="pv57-tbl"><thead><tr><th>Letter</th><th>Name</th><th>Common Symbol Meaning</th></tr></thead><tbody>${greek.map((r) => `<tr><td style="font-family:JetBrains Mono,monospace;font-weight:800">${r[0]}</td><td><b>${r[1]}</b></td><td>${r[2]}</td></tr>`).join("")}</tbody></table></div>
      `;
    }

    return `
      ${renderHeader("Log & tables", "20 interactive reference tables — Log, Trig, Calc, E°, IUPAC, Graphs, Dimensions, Bio & Diseases")}
      <div class="pv57-utabs">
        ${tabs.map(([k, lbl]) => `<button type="button" class="pv57-utab ${_tblTab === k ? "active" : ""}" data-pv-tbl="${k}">${lbl}</button>`).join("")}
      </div>
      ${body}
    `;
  }

  // ── MODULE 5: CONSTANTS & UNITS v59 (80 ENTRIES · 8 CATEGORIES) ──
  function renderConstants() {
    const cats = [
      "All", "Fundamental constants", "Atomic and nuclear", "Thermodynamics & chem",
      "Electromagnetism & optics", "Conversions", "Earth and Solar system",
      "Chemistry & Lab Values", "Biology & NEET Benchmarks", "SI base units", "Derived units and dimensions",
    ];
    let list = _catalog.constants.slice();
    if (_constCat !== "All") list = list.filter((c) => c.cat === _constCat);
    if (_constQ.trim()) {
      const ql = _constQ.toLowerCase();
      list = list.filter((c) => (c.name + " " + c.cat + " " + c.latex + " " + c.tip).toLowerCase().includes(ql));
    }
    return `
      ${renderHeader("Constants & units", `${_catalog.constants.length} NCERT/JEE values, conversions & dimension pairs`)}
      <div class="pv57-search-wrap">
        <span class="pv57-search-ico">${ico("search", true)}</span>
        <input id="pv57-const-q" class="pv57-search" type="search" placeholder="Search Planck, Nernst, Debye, dimensions..." value="${esc(_constQ)}" />
      </div>
      <div class="pv57-chip-row">
        ${cats.map((c) => `<button type="button" class="pv57-chip ${_constCat === c ? "active" : ""}" data-pv-ccat="${esc(c)}">${esc(c)}</button>`).join("")}
      </div>
      <div style="font-size:12px;font-weight:700;color:var(--muted)">Showing ${list.length} of ${_catalog.constants.length} entries</div>
      <div style="display:flex;flex-direction:column;gap:11px">
        ${list.map((c) => `
          <div class="pv57-fcard">
            <div class="pv57-fcard-top">
              <div>
                <div class="pv57-kicker">${esc(c.cat)}</div>
                <div class="pv57-fcard-title" style="margin-top:2px">${esc(c.name)}</div>
              </div>
              <div style="display:flex;align-items:center;gap:5px;flex-shrink:0">${c.key ? `<span class="pv57-key-pill">★ Key</span>` : ""}<button type="button" class="pv57-ico-btn" data-pv-copy="${esc(c.copy)}" data-pv-copylbl="${esc(c.name)}" title="Copy value">${ico("copy", true)}</button></div>
            </div>
            <div class="pv57-math-slab">${renderMath(c.latex, true)}</div>
            ${c.tip ? `<div style="font-size:12.5px;color:var(--muted)">${esc(c.tip)}</div>` : ""}
          </div>
        `).join("")}
      </div>
    `;
  }

  // ── MODULE 6: NAMED REACTIONS v59 (80 REACTIONS · REAGENT/CONDITION PILLS · CHAPTER FILTER · TEST-ME BLUR!) ──
  function renderReactions() {
    const allR = _catalog.named_reactions;
    const orgN = allR.filter((r) => r.subject_id === "organic_chem").length;
    const inorgN = allR.filter((r) => r.subject_id === "inorganic_chem").length;
    const lrnN = allR.filter((r) => isLearned(r.id)).length;
    const pct = allR.length ? Math.round((lrnN / allR.length) * 100) : 0;

    let list = allR.slice();
    if (_rxnFilter === "saved") list = list.filter((r) => isSaved(r.id));
    else if (_rxnFilter === "key") list = list.filter((r) => r.key || r.trap);
    else if (_rxnFilter !== "all") list = list.filter((r) => r.subject_id === _rxnFilter);

    const chapters = [...new Set(list.map((r) => r.chapter))];
    if (_rxnChapter && chapters.includes(_rxnChapter)) list = list.filter((r) => r.chapter === _rxnChapter);
    else if (_rxnChapter && !chapters.includes(_rxnChapter)) _rxnChapter = "";

    if (_rxnQ.trim()) {
      const ql = _rxnQ.toLowerCase();
      list = list.filter((r) => (r.name + " " + r.chapter + " " + r.latex + " " + r.mechanism + " " + (r.reagent || "")).toLowerCase().includes(ql));
    }

    return `
      ${renderHeader("Named reactions", `${allR.length} Class 11 & 12 reactions · reagent, conditions & exam traps`)}

      <div class="pv57-kpi-row">
        <div class="pv57-kpi"><div class="pv57-kpi-val" style="color:#db2777">${orgN}</div><div class="pv57-kpi-lbl">Organic</div></div>
        <div class="pv57-kpi"><div class="pv57-kpi-val" style="color:#d97706">${inorgN}</div><div class="pv57-kpi-lbl">Inorganic</div></div>
        <div class="pv57-kpi"><div class="pv57-kpi-val" style="color:#10b981">${pct}%</div><div class="pv57-kpi-lbl">Learned</div></div>
      </div>

      <button type="button" class="pv57-present-bar" id="pv57-present-rxn" style="background:linear-gradient(135deg,#db2777,#7c3aed)">
        <div style="display:flex;align-items:center;gap:12px;text-align:left">
          <div class="pv57-present-play">${ico("play", true)}</div>
          <div>
            <div style="font-size:15px;font-weight:800">Present named reactions</div>
            <div style="font-size:12px;opacity:0.88">${list.length} reactions · cinematic active recall</div>
          </div>
        </div>
        <span>${ico("chevR", true)}</span>
      </button>

      <div class="pv57-search-wrap">
        <span class="pv57-search-ico">${ico("search", true)}</span>
        <input id="pv57-rxn-q" class="pv57-search" type="search" placeholder="Search Aldol, Wittig, Darzen, Haber, PCC..." value="${esc(_rxnQ)}" />
      </div>

      <div class="pv57-seg" style="grid-template-columns:repeat(5,1fr)">
        <button type="button" class="pv57-seg-btn ${_rxnFilter === "all" ? "active" : ""}" data-pv-rf="all">All</button>
        <button type="button" class="pv57-seg-btn ${_rxnFilter === "organic_chem" ? "active" : ""}" data-pv-rf="organic_chem">Organic</button>
        <button type="button" class="pv57-seg-btn ${_rxnFilter === "inorganic_chem" ? "active" : ""}" data-pv-rf="inorganic_chem">Inorganic</button>
        <button type="button" class="pv57-seg-btn ${_rxnFilter === "key" ? "active" : ""}" data-pv-rf="key">Key</button>
        <button type="button" class="pv57-seg-btn ${_rxnFilter === "saved" ? "active" : ""}" data-pv-rf="saved">Saved</button>
      </div>

      <div class="pv57-util-row">
        <button type="button" class="pv57-util-btn ${_rxnTestMe ? "active" : ""}" id="pv59-rxn-testme">
          ${ico(_rxnTestMe ? "eye" : "eyeOff", true)}<span>${_rxnTestMe ? "Show reactions" : "Test me · hide equations"}</span>
        </button>
      </div>

      ${chapters.length > 1 ? `
        <div class="pv57-chip-row">
          <button type="button" class="pv57-chip ${!_rxnChapter ? "active" : ""}" data-pv-rch="">All chapters</button>
          ${chapters.map((c) => `<button type="button" class="pv57-chip ${_rxnChapter === c ? "active" : ""}" data-pv-rch="${esc(c)}">${esc(c)}</button>`).join("")}
        </div>
      ` : ""}

      <div style="display:flex;flex-direction:column;gap:12px">
        ${!list.length ? `<div class="pv57-fcard" style="text-align:center;color:var(--muted)">No reactions match this filter.</div>` : list.map((rx) => {
          const lrn = isLearned(rx.id);
          const svd = isSaved(rx.id);
          const blurred = _rxnTestMe && !_rxnPeek.has(rx.id);
          const isOrg = rx.subject_id === "organic_chem";
          return `
            <div class="pv57-fcard ${lrn ? "learned" : ""}" style="--pv-col:${isOrg ? "#ec4899" : "#f59e0b"}">
              <div class="pv57-fcard-top">
                <div>
                  <div class="pv57-kicker" style="color:${isOrg ? "#db2777" : "#d97706"}">${esc(rx.chapter)}</div>
                  <div class="pv57-fcard-title" style="margin-top:2px;font-size:16px">${esc(rx.name)}</div>
                </div>
                <div style="display:flex;align-items:center;gap:6px">
                  <span class="pv66-src-badge">NCERT</span>
                  ${rx.key ? `<span class="pv57-key-pill">★ Key</span>` : ""}
                  <button type="button" class="pv57-ico-btn ${svd ? "saved" : ""}" data-pv-tog="saved:${rx.id}">${ico(svd ? "bookmarkF" : "bookmark", true)}</button>
                </div>
              </div>
              ${(rx.reagent || rx.cond) ? `
                <div class="pv59-rxn-meta">
                  ${rx.reagent ? `<span class="pv59-rxn-pill">${ico("flask", true)}${esc(rx.reagent)}</span>` : ""}
                  ${rx.cond ? `<span class="pv59-rxn-pill cond">${esc(rx.cond)}</span>` : ""}
                </div>
              ` : ""}
              <div class="pv57-math-wrap" data-pv-rpeek="${rx.id}">
                <div class="pv57-math-slab ${blurred ? "blurred" : ""}">${renderMath(rx.latex, true)}</div>
                ${blurred ? `<div class="pv57-peek-overlay">Tap to reveal reaction</div>` : ""}
              </div>
              <div style="font-size:13.5px;color:var(--text);line-height:1.5">${esc(rx.mechanism)}</div>
              ${rx.trap ? `<div class="pv57-callout trap">${ico("alert", true)}<div><div class="pv57-callout-lbl">TRAP</div>${esc(rx.trap)}</div></div>` : ""}
              ${rx.trick ? `<div class="pv57-callout trick">${ico("bulb", true)}<div><div class="pv57-callout-lbl">TRICK</div>${esc(rx.trick)}</div></div>` : ""}
              <div class="pv57-fcard-foot">
                <button type="button" class="pv57-learn-btn ${lrn ? "on" : ""}" data-pv-tog="learned:${rx.id}">${ico("check", true)}<span>${lrn ? "Learned" : "Mark learned"}</span></button>
                <button type="button" class="pv57-ico-btn" data-pv-copylatex="${esc(rx.latex)}" title="Copy equation">${ico("copy", true)}</button>
              </div>
            </div>
          `;
        }).join("")}
      </div>
    `;
  }

  // ── MODULE 7: PERIODIC TABLE v59 (5 COLOUR MAPS + TRENDS STRIP + EN/STATE/MP/BP + PREV/NEXT INSPECTOR!) ──
  function _ptCellColor(e) {
    if (_ptColorMode === "block") {
      return { s: "#f43f5e", p: "#3b82f6", d: "#f59e0b", f: "#a855f7" }[e.block] || "#3b82f6";
    }
    if (_ptColorMode === "state") {
      return { Solid: "#3b82f6", Liquid: "#06b6d4", Gas: "#10b981" }[e.state] || "#3b82f6";
    }
    if (_ptColorMode === "metal") {
      return { Metal: "#3b82f6", Metalloid: "#8b5cf6", Nonmetal: "#10b981" }[e.metal_type] || "#3b82f6";
    }
    if (_ptColorMode === "en") {
      if (!e.en) return "#94a3b8";
      if (e.en >= 3.0) return "#ef4444";
      if (e.en >= 2.2) return "#f97316";
      if (e.en >= 1.6) return "#eab308";
      if (e.en >= 1.1) return "#10b981";
      return "#3b82f6";
    }
    return (FAMILY_META[e.family] || { color: "#3b82f6" }).color;
  }

  function renderPeriodic() {
    const els = _catalog.elements;
    const ql = _ptQ.trim().toLowerCase();
    const main = [], lanth = [], actin = [];
    els.forEach((e) => {
      if (e.z >= 57 && e.z <= 71) lanth.push(e);
      else if (e.z >= 89 && e.z <= 103) actin.push(e);
      else main.push(e);
    });

    const cellHtml = (e, st) => {
      const col = _ptCellColor(e);
      let dimFilter = false;
      if (_ptFamily) {
        if (_ptColorMode === "block") dimFilter = e.block !== _ptFamily;
        else if (_ptColorMode === "state") dimFilter = e.state !== _ptFamily;
        else if (_ptColorMode === "metal") dimFilter = e.metal_type !== _ptFamily;
        else if (_ptColorMode === "family") dimFilter = e.family !== _ptFamily;
      }
      const dim = dimFilter || (ql && !(e.name.toLowerCase().includes(ql) || e.sym.toLowerCase().includes(ql) || String(e.z) === ql));
      const subTxt = _ptColorMode === "en" ? (e.en ? e.en.toFixed(2) : "—")
        : (_ptColorMode === "state" ? (e.state || "Solid")
        : (_ptColorMode === "block" ? `${e.block}-blk` : e.name));
      return `<div class="pv57-el ${dim ? "dimmed" : ""}" data-pv-el="${e.z}" style="--el-col:${col};${st}"><span class="pv57-el-z">${e.z}</span><span class="pv57-el-sym">${esc(e.sym)}</span><span class="pv57-el-nm">${esc(subTxt)}</span></div>`;
    };

    const legendItems = _ptColorMode === "block"
      ? [["s","s-block","#f43f5e"],["p","p-block","#3b82f6"],["d","d-block","#f59e0b"],["f","f-block","#a855f7"]]
      : _ptColorMode === "state"
      ? [["Solid","Solid (105)","#3b82f6"],["Liquid","Liquid (Br, Hg)","#06b6d4"],["Gas","Gas (11)","#10b981"]]
      : _ptColorMode === "metal"
      ? [["Metal","Metals","#3b82f6"],["Metalloid","Metalloids (7)","#8b5cf6"],["Nonmetal","Nonmetals","#10b981"]]
      : _ptColorMode === "en"
      ? [["","Low (<1.1)","#3b82f6"],["","Mid (1.1–2.2)","#10b981"],["","High (2.2–3.0)","#f97316"],["","Ultra (≥3.0)","#ef4444"]]
      : Object.entries(FAMILY_META).map(([k, m]) => [k, m.label, m.color]);

    const body = _ptMode === "table" ? `
      <div class="pv57-pt-scroll">
        <div class="pv57-pt-grid">
          ${main.map((e) => cellHtml(e, `grid-column:${e.group};grid-row:${e.period}`)).join("")}
          <div style="grid-column:3;grid-row:6;display:grid;place-items:center;font-size:10px;font-weight:700;color:#ec4899;border:1px dashed rgba(236,72,153,0.45);border-radius:8px">57–71</div>
          <div style="grid-column:3;grid-row:7;display:grid;place-items:center;font-size:10px;font-weight:700;color:#fb7185;border:1px dashed rgba(251,113,133,0.45);border-radius:8px">89–103</div>
          <div style="grid-column:1/19;grid-row:8;height:8px"></div>
          ${lanth.map((e, i) => cellHtml(e, `grid-column:${i + 4};grid-row:9`)).join("")}
          ${actin.map((e, i) => cellHtml(e, `grid-column:${i + 4};grid-row:10`)).join("")}
        </div>
      </div>
    ` : `
      <div style="display:flex;flex-direction:column;gap:8px">
        ${els.filter((e) => {
          let okF = true;
          if (_ptFamily) {
            if (_ptColorMode === "block") okF = e.block === _ptFamily;
            else if (_ptColorMode === "state") okF = e.state === _ptFamily;
            else if (_ptColorMode === "metal") okF = e.metal_type === _ptFamily;
            else if (_ptColorMode === "family") okF = e.family === _ptFamily;
          }
          return okF && (!ql || e.name.toLowerCase().includes(ql) || e.sym.toLowerCase().includes(ql) || String(e.z) === ql);
        }).map((e) => {
          const col = _ptCellColor(e);
          return `
            <div class="pv57-row-card" data-pv-el="${e.z}" style="padding:12px 15px">
              <div class="pv57-row-left">
                <div class="pv57-ch-num" style="--pv-col:${col};width:38px;height:38px;font-size:14px">${esc(e.sym)}</div>
                <div>
                  <div class="pv57-row-title">${esc(e.name)} <span style="font-size:12px;color:var(--muted)">(${esc(e.state || "Solid")}${e.en ? ` · EN ${e.en}` : ""})</span></div>
                  <div class="pv57-row-sub" style="font-family:JetBrains Mono,monospace">${esc(e.config)}</div>
                </div>
              </div>
              <span style="font-size:12.5px;font-weight:700;color:var(--muted)">#${e.z}</span>
            </div>
          `;
        }).join("")}
      </div>
    `;

    const trendsStrip = `
      <div class="pv57-sec-hdr">NCERT Periodic Trends Cheat-Strip</div>
      <div class="pv59-trends-grid">
        <div class="pv59-trend-card"><div class="pv59-trend-t">Atomic Radius</div><div class="pv59-trend-d">→ Decreases · ↓ Increases<br/><i>Trap: Ga (135) &lt; Al (143 pm); Zr ≈ Hf</i></div></div>
        <div class="pv59-trend-card"><div class="pv59-trend-t">1st Ionisation Enthalpy</div><div class="pv59-trend-d">→ Increases · ↓ Decreases<br/><i>Trap: Be &gt; B and N &gt; O (He max!)</i></div></div>
        <div class="pv59-trend-card"><div class="pv59-trend-t">Electron Gain Enthalpy</div><div class="pv59-trend-d">→ More −ve · ↓ Less −ve<br/><i>Trap: Cl &gt; F &gt; Br &gt; I; S &gt; ... &gt; O</i></div></div>
        <div class="pv59-trend-card"><div class="pv59-trend-t">Electronegativity</div><div class="pv59-trend-d">→ Increases · ↓ Decreases<br/><i>Max: F (3.98) · Min: Cs (0.79)</i></div></div>
      </div>
    `;

    const sheet = _ptInspect ? (() => {
      const e = _ptInspect;
      const fm = FAMILY_META[e.family] || { color: "#3b82f6", label: e.family };
      return `
        <div class="pv57-sheet-bg" id="pv57-sheet-bg">
          <div class="pv57-sheet">
            <div class="pv57-sheet-bar"></div>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:12px">
              <div style="display:flex;align-items:center;gap:14px">
                <div style="width:60px;height:60px;border-radius:16px;border:1.5px solid ${fm.color};background:${fm.color}1a;display:grid;place-items:center">
                  <div style="text-align:center"><div style="font-size:10px;font-weight:700;color:${fm.color}">${e.z}</div><div style="font-size:22px;font-weight:800;line-height:1">${esc(e.sym)}</div></div>
                </div>
                <div>
                  <div style="font-size:21px;font-weight:800">${esc(e.name)}</div>
                  <div class="pv57-sub" style="color:${fm.color}">${esc(fm.label)} · ${esc(e.block)}-block · ${esc(e.metal_type || "Metal")}</div>
                </div>
              </div>
              <button type="button" class="pv57-ico-btn" id="pv57-sheet-close">${ico("close", true)}</button>
            </div>
            <div class="pv57-kpi-row">
              <div class="pv57-kpi"><div class="pv57-kpi-val" style="font-size:15.5px">${esc(e.mass)}</div><div class="pv57-kpi-lbl">Atomic mass</div></div>
              <div class="pv57-kpi"><div class="pv57-kpi-val" style="font-size:15.5px">G${e.group} · P${e.period}</div><div class="pv57-kpi-lbl">Group / Period</div></div>
              <div class="pv57-kpi"><div class="pv57-kpi-val" style="font-size:14px">${esc(e.ox)}</div><div class="pv57-kpi-lbl">Oxidation</div></div>
            </div>
            <div class="pv57-kpi-row">
              <div class="pv57-kpi"><div class="pv57-kpi-val" style="font-size:15px">${e.en ? e.en.toFixed(2) : "—"}</div><div class="pv57-kpi-lbl">Pauling EN</div></div>
              <div class="pv57-kpi"><div class="pv57-kpi-val" style="font-size:15px">${esc(e.state || "Solid")}</div><div class="pv57-kpi-lbl">State (298 K)</div></div>
              <div class="pv57-kpi"><div class="pv57-kpi-val" style="font-size:13px">${esc(e.mp || "—")} / ${esc(e.bp || "—")}</div><div class="pv57-kpi-lbl">MP / BP</div></div>
            </div>
            <div class="pv57-math-slab" style="font-family:JetBrains Mono,monospace;font-size:14px">${esc(e.config)}</div>
            <div class="pv57-callout ncert">${ico("book", true)}<div><div class="pv57-callout-lbl">NCERT HIGHLIGHT</div>${esc(e.note)}</div></div>
            <div style="display:flex;justify-content:space-between;gap:10px">
              <button type="button" class="pv57-util-btn" id="pv59-el-prev" ${e.z <= 1 ? "disabled" : ""} style="flex:1;justify-content:center">${ico("chevL", true)}<span>Prev (#${Math.max(1, e.z - 1)})</span></button>
              <button type="button" class="pv57-util-btn" id="pv59-el-next" ${e.z >= 118 ? "disabled" : ""} style="flex:1;justify-content:center"><span>Next (#${Math.min(118, e.z + 1)})</span>${ico("chevR", true)}</button>
            </div>
          </div>
        </div>
      `;
    })() : "";

    return `
      ${renderHeader("Periodic table", "All 118 elements · 5 colour maps · Pauling EN · States · NCERT trends")}
      <div class="pv57-seg cols-2">
        <button type="button" class="pv57-seg-btn ${_ptMode === "table" ? "active" : ""}" data-pv-ptm="table">Table</button>
        <button type="button" class="pv57-seg-btn ${_ptMode === "list" ? "active" : ""}" data-pv-ptm="list">List</button>
      </div>
      <div class="pv57-chip-row">
        ${[["family","By Family"],["block","s / p / d / f Block"],["state","Solid / Liquid / Gas"],["en","Electronegativity"],["metal","Metal / Nonmetal"]].map(([k, lbl]) =>
          `<button type="button" class="pv57-chip ${_ptColorMode === k ? "active" : ""}" data-pv-ptcm="${k}">${lbl}</button>`
        ).join("")}
      </div>
      <div class="pv57-search-wrap">
        <span class="pv57-search-ico">${ico("search", true)}</span>
        <input id="pv57-pt-q" class="pv57-search" type="search" placeholder="Find element (e.g. Cr, 24, Gold)..." value="${esc(_ptQ)}" />
      </div>
      ${body}
      <div class="pv57-chip-row">
        ${_ptColorMode !== "en" ? `<button type="button" class="pv57-chip ${!_ptFamily ? "active" : ""}" data-pv-pfam="">All 118</button>` : ""}
        ${legendItems.map(([k, lbl, col]) =>
          `<button type="button" class="pv57-chip ${_ptFamily === k && k ? "active" : ""}" data-pv-pfam="${k}" style="${_ptFamily === k && k ? "" : `border-color:${col}55;color:${col}`}">${esc(lbl)}</button>`
        ).join("")}
      </div>
      ${trendsStrip}
      ${sheet}
    `;
  }

  // ============================================================================
  // MASTER RENDER & EVENT WIRING
  // ============================================================================
  function render() {
    if (!_open || !_catalog) return;
    const root = ensureRootEl();
    let html = "";
    if (_view === "hub") html = renderHub();
    else if (_view === "formulas") html = renderFormulasSubjects();
    else if (_view === "formula_sub") html = renderFormulaSubjectChapters();
    else if (_view === "formula_ch") html = renderFormulaChapterDetail();
    else if (_view === "all_formulas") html = renderAllOrSavedFormulas(false);
    else if (_view === "saved_formulas") html = renderAllOrSavedFormulas(true);
    else if (_view === "notes") html = renderNotesSubjects();
    else if (_view === "note_sub") html = renderNotesSubjectList();
    else if (_view === "note_ch") html = renderNoteDetail();
    else if (_view === "flashcards") html = renderFlashcardsDeck();
    else if (_view === "fc_play") html = renderFlashcardPlayer();
    else if (_view === "tables") html = renderTables();
    else if (_view === "constants") html = renderConstants();
    else if (_view === "reactions") html = renderReactions();
    else if (_view === "periodic") html = renderPeriodic();

    const viewChanged = (_lastRenderedView !== _view);
    _lastRenderedView = _view;
    root.classList.toggle("pv59-enter", viewChanged);
    root.innerHTML = html;
    bindEvents(root);
  }

  function bindEvents(root) {
    const bk = $("pv57-back");
    if (bk) {
      bk.onclick = () => {
        haptic("light");
        if (_view === "formula_ch") _view = "formula_sub";
        else if (_view === "formula_sub" || _view === "all_formulas" || _view === "saved_formulas") _view = "formulas";
        else if (_view === "note_ch") _view = "note_sub";
        else if (_view === "note_sub") _view = "notes";
        else if (_view === "fc_play") _view = "flashcards";
        else _view = "hub";
        _ptInspect = null;
        render();
        const sc = $("main-scroll"); if (sc) sc.scrollTop = 0;
      };
    }

    const hq = $("pv57-hub-q");
    if (hq) hq.oninput = (e) => { _hubSearch = e.target.value; render(); const n = $("pv57-hub-q"); if (n) { n.focus(); n.setSelectionRange(n.value.length, n.value.length); } };
    const hclr = $("pv57-hub-clr");
    if (hclr) hclr.onclick = () => { _hubSearch = ""; render(); };

    root.querySelectorAll("[data-pv-hit]").forEach((el) => {
      el.onclick = () => { const h = (window.__PV57_HITS__ || [])[Number(el.dataset.pvHit)]; if (h && h.go) { _hubSearch = ""; h.go(); } };
    });

    const cgo = $("pv57-continue-go");
    if (cgo) {
      cgo.onclick = () => {
        const c = _userState.continue || {};
        if (c.module === "formula_ch" && c.chapter_id) openFormulaChapter(c.subject_id, c.chapter_id);
        else if (c.module === "note_ch" && c.chapter_id) openNoteChapter(c.chapter_id);
        else if (c.module) { _view = c.module; render(); }
      };
    }

    root.querySelectorAll("[data-pv-mod]").forEach((el) => {
      el.onclick = () => {
        haptic("light"); _view = el.dataset.pvMod;
        if (_view === "reactions") recordContinue("reactions", "Named reactions", "Organic & Inorganic Chemistry");
        if (_view === "tables") recordContinue("tables", "Log & tables", "Log, antilog, trig & roots");
        if (_view === "periodic") recordContinue("periodic", "Periodic table", "118 elements");
        render(); const sc = $("main-scroll"); if (sc) sc.scrollTop = 0;
      };
    });

    // Formulas nav
    root.querySelectorAll("[data-pv-fsub]").forEach((el) => {
      el.onclick = () => { haptic("light"); _subjId = el.dataset.pvFsub; _view = "formula_sub"; render(); const sc = $("main-scroll"); if (sc) sc.scrollTop = 0; };
    });
    const afb = $("pv57-all-f-btn"); if (afb) afb.onclick = () => { _allFQ = ""; _view = "all_formulas"; render(); };
    const sfb = $("pv57-saved-f-btn"); if (sfb) sfb.onclick = () => { _allFQ = ""; _view = "saved_formulas"; render(); };
    const afq = $("pv57-allf-q"); if (afq) afq.oninput = (e) => { _allFQ = e.target.value; render(); const n = $("pv57-allf-q"); if (n) { n.focus(); n.setSelectionRange(n.value.length, n.value.length); } };

    root.querySelectorAll("[data-pv-fch]").forEach((el) => {
      el.onclick = () => {
        const ch = _catalog.formula_chapters.find((c) => c.id === el.dataset.pvFch);
        if (ch) openFormulaChapter(ch.subject_id, ch.id);
      };
    });
    root.querySelectorAll("[data-pv-ff]").forEach((el) => { el.onclick = () => { haptic("selection"); _fFilter = el.dataset.pvFf; render(); }; });
    root.querySelectorAll("[data-pv-fsec]").forEach((el) => { el.onclick = () => { haptic("selection"); _fSection = el.dataset.pvFsec; render(); }; });

    const tm = $("pv57-testme"); if (tm) tm.onclick = () => { haptic("medium"); _testMe = !_testMe; _peekSet.clear(); render(); };
    root.querySelectorAll("[data-pv-peek]").forEach((el) => {
      el.onclick = () => { if (!_testMe) return; haptic("selection"); const id = el.dataset.pvPeek; if (_peekSet.has(id)) _peekSet.delete(id); else _peekSet.add(id); render(); };
    });

    const ma = $("pv57-markall");
    if (ma) {
      ma.onclick = () => {
        const ch = _catalog.formula_chapters.find((c) => c.id === _chapId);
        if (!ch) return;
        const ids = ch.items.map((x) => x.id);
        const allDone = ids.every((id) => isLearned(id));
        markBulkLearned(ids, !allDone);
      };
    }

    const prac = $("pv57-go-prac"); if (prac) prac.onclick = jumpToPractice;
    const chfc = $("pv57-ch-fc");
    if (chfc) {
      chfc.onclick = () => {
        const ch = _catalog.formula_chapters.find((c) => c.id === _chapId);
        if (!ch) return;
        const pool = _catalog.flashcards.filter((fc) => fc.chapter === ch.name);
        startFlashcardSession(pool.length ? pool : null);
      };
    }

    const presCh = $("pv57-present-ch");
    if (presCh) {
      presCh.onclick = () => {
        const ch = _catalog.formula_chapters.find((c) => c.id === _chapId);
        if (!ch) return;
        const s = subjectById(ch.subject_id);
        const slides = [];
        ch.items.forEach((it) => {
          slides.push({ kind: "card", itemId: it.id, kicker: it.section.toUpperCase(), title: it.title, latex: it.latex, explain: it.explanation, vars: it.vars });
          if (it.trap) slides.push({ kind: "trap", kicker: it.section.toUpperCase(), text: it.trap });
          if (it.trick) slides.push({ kind: "trick", kicker: it.section.toUpperCase(), text: it.trick });
        });
        openTheater(ch.name, `${s.name.toUpperCase()} · FORMULAS`, slides, s.spot, ch.items.map((x) => x.id));
      };
    }

    root.querySelectorAll("[data-pv-tog]").forEach((el) => {
      el.onclick = (e) => { e.stopPropagation(); const [k, id] = el.dataset.pvTog.split(":"); toggleMark(k, id); };
    });
    root.querySelectorAll("[data-pv-copylatex]").forEach((el) => {
      el.onclick = async (e) => {
        e.stopPropagation(); haptic("success");
        try { await navigator.clipboard.writeText(el.dataset.pvCopylatex); } catch (_) {}
        toast("Copied formula");
      };
    });

    // Notes
    root.querySelectorAll("[data-pv-nsub]").forEach((el) => { el.onclick = () => { haptic("light"); _subjId = el.dataset.pvNsub; _view = "note_sub"; render(); }; });
    root.querySelectorAll("[data-pv-nch]").forEach((el) => { el.onclick = () => openNoteChapter(el.dataset.pvNch); });
    root.querySelectorAll("[data-pv-qa]").forEach((el) => { el.onclick = () => { haptic("selection"); const id = el.dataset.pvQa; if (_qaOpen.has(id)) _qaOpen.delete(id); else _qaOpen.add(id); render(); }; });
    const presNote = $("pv57-present-note");
    if (presNote) {
      presNote.onclick = () => {
        const nc = _catalog.notes_chapters.find((n) => n.id === _chapId);
        if (!nc) return;
        const s = subjectById(nc.subject_id);
        const slides = [];
        (nc.sections || []).forEach((sec) => {
          if (sec.bullets && sec.bullets.length) {
            sec.bullets.slice(0, 8).forEach((b, i) => slides.push({ kind: "card", kicker: sec.title.toUpperCase(), title: `Point ${i + 1}`, mainText: b, explain: sec.ncert || nc.summary }));
          }
          if (sec.trap) slides.push({ kind: "trap", kicker: sec.title.toUpperCase(), text: sec.trap });
          if (sec.trick) slides.push({ kind: "trick", kicker: sec.title.toUpperCase(), text: sec.trick });
        });
        (nc.qa || []).forEach((qa) => slides.push({ kind: "card", kicker: "QUICK RECALL Q&A", title: qa.q, mainText: "", explain: qa.a }));
        openTheater(nc.name, `${s.name.toUpperCase()} · NOTES`, slides, s.spot, []);
      };
    }

    // Flashcards v59 (In-place 3D flip + 1-tap Deck Play + Session Size)
    root.querySelectorAll("[data-pv-fck]").forEach((el) => { el.onclick = () => { haptic("selection"); _fcKind = el.dataset.pvFck; render(); }; });
    root.querySelectorAll("[data-pv-fcsz]").forEach((el) => { el.onclick = () => { haptic("selection"); _fcSize = Number(el.dataset.pvFcsz); render(); }; });
    root.querySelectorAll("[data-pv-fcplay]").forEach((el) => {
      el.onclick = (e) => {
        e.stopPropagation();
        const sid = el.dataset.pvFcplay;
        const pool = _catalog.flashcards.filter((fc) => fc.subject_id === sid && (_fcKind === "all" || fc.kind === _fcKind));
        startFlashcardSession(pool);
      };
    });
    root.querySelectorAll("[data-pv-fcsub]").forEach((el) => { el.onclick = () => { haptic("selection"); const sid = el.dataset.pvFcsub; if (_fcSubjs.has(sid)) _fcSubjs.delete(sid); else _fcSubjs.add(sid); render(); }; });
    const fclr = $("pv57-fc-clr"); if (fclr) fclr.onclick = () => { _fcSubjs.clear(); render(); };
    const fcs = $("pv57-fc-start"); if (fcs) fcs.onclick = () => startFlashcardSession();
    const fca = $("pv57-fc-again-sess"); if (fca) fca.onclick = () => startFlashcardSession();
    const fcb = $("pv57-fc-back"); if (fcb) fcb.onclick = () => { _view = "flashcards"; render(); };
    const ffb = $("pv59-fc-flipbtn"); if (ffb) ffb.onclick = (e) => { e.stopPropagation(); flipFlashcardInPlace(); };
    const fcc = $("pv57-fc-card");
    if (fcc) {
      fcc.onclick = () => flipFlashcardInPlace();
      let sx = 0;
      fcc.ontouchstart = (e) => { sx = e.changedTouches[0].clientX; };
      fcc.ontouchend = (e) => { const dx = e.changedTouches[0].clientX - sx; if (_fcFlipped && Math.abs(dx) > 55) rateCurrentFlashcard(dx > 0 ? "easy" : "again"); };
    }
    root.querySelectorAll("[data-pv-srs]").forEach((el) => { el.onclick = () => rateCurrentFlashcard(el.dataset.pvSrs); });

    // Tables
    root.querySelectorAll("[data-pv-tbl]").forEach((el) => { el.onclick = () => { haptic("selection"); _tblTab = el.dataset.pvTbl; _tblFind = ""; render(); }; });
    const tf = $("pv57-tbl-find");
    const tgo = $("pv57-tbl-go");
    const runFind = () => {
      if (tf) _tblFind = tf.value;
      render();
      const hlr = $("pv57-hl-row");
      if (hlr) hlr.scrollIntoView({ block: "center", behavior: "smooth" });
    };
    if (tgo) tgo.onclick = runFind;
    if (tf) tf.onkeydown = (e) => { if (e.key === "Enter") runFind(); };

    // Constants
    const cq = $("pv57-const-q"); if (cq) cq.oninput = (e) => { _constQ = e.target.value; render(); const n = $("pv57-const-q"); if (n) { n.focus(); n.setSelectionRange(n.value.length, n.value.length); } };
    root.querySelectorAll("[data-pv-ccat]").forEach((el) => { el.onclick = () => { haptic("selection"); _constCat = el.dataset.pvCcat; render(); }; });
    root.querySelectorAll("[data-pv-copy]").forEach((el) => {
      el.onclick = async () => { haptic("success"); try { await navigator.clipboard.writeText(el.dataset.pvCopy); } catch (_) {} toast(`Copied ${el.dataset.pvCopylbl}`); };
    });

    // Reactions v59
    const rq = $("pv57-rxn-q"); if (rq) rq.oninput = (e) => { _rxnQ = e.target.value; render(); const n = $("pv57-rxn-q"); if (n) { n.focus(); n.setSelectionRange(n.value.length, n.value.length); } };
    root.querySelectorAll("[data-pv-rf]").forEach((el) => { el.onclick = () => { haptic("selection"); _rxnFilter = el.dataset.pvRf; _rxnChapter = ""; render(); }; });
    root.querySelectorAll("[data-pv-rch]").forEach((el) => { el.onclick = () => { haptic("selection"); _rxnChapter = el.dataset.pvRch; render(); }; });
    const rtm = $("pv59-rxn-testme"); if (rtm) rtm.onclick = () => { haptic("medium"); _rxnTestMe = !_rxnTestMe; _rxnPeek.clear(); render(); };
    root.querySelectorAll("[data-pv-rpeek]").forEach((el) => { el.onclick = () => { if (!_rxnTestMe) return; haptic("selection"); const id = el.dataset.pvRpeek; if (_rxnPeek.has(id)) _rxnPeek.delete(id); else _rxnPeek.add(id); render(); }; });
    const presRxn = $("pv57-present-rxn");
    if (presRxn) {
      presRxn.onclick = () => {
        let list = _catalog.named_reactions.slice();
        if (_rxnFilter === "saved") list = list.filter((r) => isSaved(r.id));
        else if (_rxnFilter === "key") list = list.filter((r) => r.key || r.trap);
        else if (_rxnFilter !== "all") list = list.filter((r) => r.subject_id === _rxnFilter);
        if (_rxnChapter) list = list.filter((r) => r.chapter === _rxnChapter);
        const slides = [];
        list.forEach((rx) => {
          slides.push({ kind: "card", itemId: rx.id, kicker: rx.chapter.toUpperCase(), title: rx.name, latex: rx.latex, explain: rx.mechanism, vars: [rx.reagent, rx.cond].filter(Boolean).join(" · ") });
          if (rx.trap) slides.push({ kind: "trap", kicker: rx.name.toUpperCase(), text: rx.trap });
        });
        openTheater("Named Reactions", "CHEMISTRY · NAMED REACTIONS", slides, "#db2777", list.map((x) => x.id));
      };
    }

    // Periodic Table v59 (5 Colour Modes + Prev/Next Inspector)
    root.querySelectorAll("[data-pv-ptm]").forEach((el) => { el.onclick = () => { haptic("selection"); _ptMode = el.dataset.pvPtm; render(); }; });
    root.querySelectorAll("[data-pv-ptcm]").forEach((el) => { el.onclick = () => { haptic("selection"); _ptColorMode = el.dataset.pvPtcm; _ptFamily = ""; render(); }; });
    const ptq = $("pv57-pt-q"); if (ptq) ptq.oninput = (e) => { _ptQ = e.target.value; render(); const n = $("pv57-pt-q"); if (n) { n.focus(); n.setSelectionRange(n.value.length, n.value.length); } };
    root.querySelectorAll("[data-pv-pfam]").forEach((el) => { el.onclick = () => { haptic("selection"); _ptFamily = el.dataset.pvPfam; render(); }; });
    root.querySelectorAll("[data-pv-el]").forEach((el) => { el.onclick = () => { haptic("light"); _ptInspect = _catalog.elements.find((x) => x.z === Number(el.dataset.pvEl)) || null; render(); }; });
    const sBg = $("pv57-sheet-bg"); if (sBg) sBg.onclick = (e) => { if (e.target === sBg) { _ptInspect = null; render(); } };
    const sClr = $("pv57-sheet-close"); if (sClr) sClr.onclick = () => { _ptInspect = null; render(); };
    $("pv59-el-prev")?.addEventListener("click", () => { if (_ptInspect && _ptInspect.z > 1) { _ptInspect = _catalog.elements.find((x) => x.z === _ptInspect.z - 1); haptic("selection"); render(); } });
    $("pv59-el-next")?.addEventListener("click", () => { if (_ptInspect && _ptInspect.z < 118) { _ptInspect = _catalog.elements.find((x) => x.z === _ptInspect.z + 1); haptic("selection"); render(); } });
  }

  document.addEventListener("keydown", (e) => {
    if (_th.open) {
      if (e.key === "Escape") closeTheater();
      else if (e.key === "ArrowRight") theaterStep(1);
      else if (e.key === "ArrowLeft") theaterStep(-1);
      else if (e.key === " ") { e.preventDefault(); _th.revealed = !_th.revealed; paintTheater(); }
    } else if (_open && _view === "fc_play") {
      if (e.key === " ") { e.preventDefault(); flipFlashcardInPlace(); }
      else if (_fcFlipped && e.key === "1") rateCurrentFlashcard("again");
      else if (_fcFlipped && e.key === "2") rateCurrentFlashcard("good");
      else if (_fcFlipped && e.key === "3") rateCurrentFlashcard("easy");
    } else if (_ptInspect && e.key === "Escape") {
      _ptInspect = null; render();
    }
  });

  function boot() {
    mountTabs();
    setTimeout(mountTabs, 700);
    setTimeout(mountTabs, 2000);
    if (typeof MutationObserver !== "undefined") {
      let t = null;
      new MutationObserver(() => {
        if (t) return;
        t = setTimeout(() => { t = null; mountTabs(); }, 260);
      }).observe(document.body, { childList: true, subtree: true });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();


  // ============================================================================
  // 60FPS CURSOR-TRACKING LUMINOUS SHINE ENGINE (EXACT ELISHA v49 FEEL!)
  // ============================================================================
  const PV57_SHINE_SEL = [
    ".pv57-bento-card",
    ".pv57-row-card",
    ".pv57-ch-row",
    ".pv57-kpi",
    ".pv57-fcard",
    ".pv56-home-launch",
    ".pv57-present-bar",
    ".pv57-util-btn",
    ".pv57-chip",
    ".pv57-seg-btn",
    ".pv57-learn-btn",
    ".pv57-ico-btn",
    ".pv57-back-btn",
    ".pv57-srs-btn",
  ].join(",");

  let _pvLit = null;
  let _pvRaf = 0;
  let _pvPt = null;

  function applyPvShine() {
    _pvRaf = 0;
    const pt = _pvPt;
    if (!pt || !pt.target || typeof pt.target.closest !== "function") return;
    const hit = pt.target.closest(PV57_SHINE_SEL);
    if (_pvLit && _pvLit !== hit) {
      _pvLit.classList.remove("pv57-lit");
    }
    _pvLit = hit;
    if (!hit) return;
    const r = hit.getBoundingClientRect();
    if (!r.width || !r.height) return;
    hit.style.setProperty("--mx", `${(pt.clientX - r.left).toFixed(1)}px`);
    hit.style.setProperty("--my", `${(pt.clientY - r.top).toFixed(1)}px`);
    hit.classList.add("pv57-lit");
  }

  document.addEventListener("pointermove", (ev) => {
    if (!_open && !(ev.target && ev.target.closest && ev.target.closest(".pv56-home-launch"))) return;
    _pvPt = { target: ev.target, clientX: ev.clientX, clientY: ev.clientY };
    if (!_pvRaf) _pvRaf = requestAnimationFrame(applyPvShine);
  }, { passive: true });

  document.addEventListener("pointerdown", (ev) => {
    if (!_open && !(ev.target && ev.target.closest && ev.target.closest(".pv56-home-launch"))) return;
    _pvPt = { target: ev.target, clientX: ev.clientX, clientY: ev.clientY };
    applyPvShine();
  }, { passive: true });

  document.addEventListener("pointerleave", () => {
    if (_pvLit) { _pvLit.classList.remove("pv57-lit"); _pvLit = null; }
  });

  window.__ELISHA_OPEN_PREP_VAULT__ = openVault;
})();
