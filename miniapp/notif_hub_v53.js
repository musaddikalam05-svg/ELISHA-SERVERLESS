/* ✨ ELISHA ACADEMY v58.0 — Redesigned Silk-Matte Notification Hub, Isolated Syllabus View & What's New */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const SEEN_KEY = "elisha_v58_notif_seen_sig";
  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;

  const ICO = {
    bell:     `<svg class="v53-bell-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>`,
    close:    `<svg viewBox="0 0 24 24"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>`,
    back:     `<svg viewBox="0 0 24 24"><path d="m15 18-6-6 6-6"/></svg>`,
    chevR:    `<svg viewBox="0 0 24 24"><path d="m9 18 6-6-6-6"/></svg>`,
    search:   `<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>`,
    filter:   `<svg viewBox="0 0 24 24"><polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/></svg>`,
    calendar: `<svg viewBox="0 0 24 24"><rect width="18" height="18" x="3" y="4" rx="2"/><line x1="16" x2="16" y1="2" y2="6"/><line x1="8" x2="8" y1="2" y2="6"/><line x1="3" x2="21" y1="10" y2="10"/></svg>`,
    book:     `<svg viewBox="0 0 24 24"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>`,
    sparkle:  `<svg viewBox="0 0 24 24"><path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3L12 3Z"/></svg>`,
    vault:    `<svg viewBox="0 0 24 24"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>`,
    atom:     `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="1.5"/><path d="M20.2 20.2c2.04-2.03.02-7.36-4.5-11.9-4.54-4.52-9.87-6.54-11.9-4.5-2.04 2.03-.02 7.36 4.5 11.9 4.54 4.52 9.87 6.54 11.9 4.5Z"/><path d="M15.7 15.7c4.52-4.54 6.54-9.87 4.5-11.9-2.03-2.04-7.36-.02-11.9 4.5-4.52 4.54-6.54 9.87-4.5 11.9 2.03 2.04 7.36.02 11.9-4.5Z"/></svg>`,
    flask:    `<svg viewBox="0 0 24 24"><path d="M9 3h6"/><path d="M10 3v6.5L4.5 18a2 2 0 0 0 1.7 3h11.6a2 2 0 0 0 1.7-3L14 9.5V3"/><path d="M8.5 14h7"/></svg>`,
    leaf:     `<svg viewBox="0 0 24 24"><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/></svg>`,
    dna:      `<svg viewBox="0 0 24 24"><path d="M2 15c6.667-6 13.333 0 20-6"/><path d="M9 22c1.798-1.998 2.518-3.995 2.807-5.993"/><path d="M15 2c-1.798 1.998-2.518 3.995-2.807 5.993"/></svg>`,
    plus:     `<svg viewBox="0 0 24 24"><path d="M12 5v14"/><path d="M5 12h14"/></svg>`,
    edit:     `<svg viewBox="0 0 24 24"><path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/></svg>`,
    trash:    `<svg viewBox="0 0 24 24"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>`,
  };
  const svg = (k, sm = false) => `<span class="v58-ico ${sm ? "v58-ico-sm" : ""}">${ICO[k] || ICO.book}</span>`;

  const SUBJ_META = {
    PHYSICS:   { label: "Physics",   color: "#3b82f6", icon: "atom" },
    CHEMISTRY: { label: "Chemistry", color: "#f59e0b", icon: "flask" },
    BOTANY:    { label: "Botany",    color: "#10b981", icon: "leaf" },
    ZOOLOGY:   { label: "Zoology",   color: "#f43f5e", icon: "dna" },
  };

  let _hubData = null;
  let _hubLoading = false;
  let _activeTab = "upcoming"; // upcoming | alerts | all | news
  let _batchFilter = "all";
  let _groupBy = "name";
  let _dateVal = "";
  let _dateMode = "on_or_after";
  let _searchQuery = "";
  let _showFilters = false;
  let _selectedTestId = null; // When set -> shows DEDICATED ISOLATED SYLLABUS SCREEN ONLY!
  let _savedScrollTop = 0;

  let _showNewsForm = false;
  let _editingNewsId = null;
  let _armedDeleteId = null;

  function haptic(type = "light") {
    try {
      if (!tg || !tg.HapticFeedback) return;
      if (type === "selection") tg.HapticFeedback.selectionChanged();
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
      credentials: "same-origin",
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) throw new Error(data.error || `Error (${res.status})`);
    return data;
  }

  function hubSignature(d) {
    if (!d) return "";
    const topAlert = (d.alerts && d.alerts[0]) ? `${d.alerts[0].id}:${d.alerts[0].days_left}` : "";
    const topNews = (d.news && d.news[0]) ? `${d.news[0].id}:${d.news[0].edited_at || ""}` : "";
    return `v58|${d.today}|${d.imminent_count}|${topAlert}|${topNews}`;
  }

  function updateBellDots() {
    const count = _hubData ? Number(_hubData.badge_count || 0) : 0;
    const sig = hubSignature(_hubData);
    let seen = "";
    try { seen = localStorage.getItem(SEEN_KEY) || ""; } catch (_) {}
    const showDot = (count > 0 || true) && seen !== sig;

    document.querySelectorAll(".v53-bell-btn").forEach((btn) => {
      btn.classList.toggle("has-alert", showDot);
      const dot = btn.querySelector(".v53-bell-dot");
      if (dot) dot.classList.toggle("hidden", !showDot);
    });
  }

  async function fetchHubData(force = false) {
    if (_hubData && !force) return _hubData;
    if (_hubLoading) return _hubData;
    _hubLoading = true;
    try {
      const data = await api("/api/v53/notifications/hub");
      if (data && data.ok) {
        _hubData = data;
        updateBellDots();
      }
    } catch (_) {
    } finally {
      _hubLoading = false;
    }
    return _hubData;
  }

  function createBellButton(id) {
    const btn = document.createElement("button");
    btn.id = id;
    btn.type = "button";
    btn.className = "v53-bell-btn";
    btn.title = "Test Schedule, Alerts & What's New";
    btn.setAttribute("aria-label", "Notifications");
    btn.innerHTML = `${ICO.bell}<span class="v53-bell-dot hidden"></span>`;
    btn.onclick = (e) => { e.preventDefault(); e.stopPropagation(); openNotifHub(); };
    return btn;
  }

  function mountBellButtons() {
    const topRight = document.querySelector(".topbar-right");
    if (topRight && !$("v53-bell-topbar")) {
      const btn = createBellButton("v53-bell-topbar");
      const fsBtn = $("top-fs-btn");
      if (fsBtn && fsBtn.parentNode === topRight) topRight.insertBefore(btn, fsBtn);
      else topRight.appendChild(btn);
    }
    const webNav = $("v23-web-navbar");
    if (webNav && !$("v53-bell-webnav")) {
      const rightSlot = webNav.querySelector(".v23-nb-right, .v23-nb-actions, .v23-nb-user") || webNav.lastElementChild;
      if (rightSlot && rightSlot.parentElement) {
        const btn = createBellButton("v53-bell-webnav");
        if (rightSlot.classList.contains("v23-nb-right") || rightSlot.classList.contains("v23-nb-actions")) rightSlot.prepend(btn);
        else rightSlot.parentElement.insertBefore(btn, rightSlot);
      }
    }
    updateBellDots();
  }

  function cdClass(st) {
    if (st === "today") return "v58-cd-today";
    if (st === "tomorrow") return "v58-cd-tomorrow";
    if (st === "soon") return "v58-cd-soon";
    if (st === "completed") return "v58-cd-done";
    return "v58-cd-upcoming";
  }

  function findTestById(tid) {
    if (!_hubData || !tid) return null;
    for (const pool of [_hubData.all_tests, _hubData.upcoming_tests, _hubData.alerts]) {
      const hit = (pool || []).find((x) => x.id === tid);
      if (hit) return hit;
    }
    return null;
  }

  function filterTestsList(list) {
    const q = (_searchQuery || "").trim().toLowerCase();
    return (list || []).filter((t) => {
      if (_batchFilter !== "all" && t.batch_key !== _batchFilter) return false;
      if (_dateVal) {
        if (_dateMode === "exact" && t.test_date !== _dateVal) return false;
        if (_dateMode === "on_or_after" && t.test_date < _dateVal) return false;
        if (_dateMode === "before" && t.test_date > _dateVal) return false;
      }
      if (q) {
        const hay = [t.test_name, t.batch_name, t.batch_short, t.test_date, t.date_label, t.test_type, ...Object.values(t.sections || {}).flat()].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function testBucket(name) {
    const low = String(name || "").trim().toLowerCase();
    if (low.startsWith("neet")) return { title: "NEET Part & Full Tests", color: "#3b82f6" };
    if (low.startsWith("aits")) return { title: "AITS · All India Test Series", color: "#8b5cf6" };
    if (low.includes("rank booster") || low.startsWith("rbt")) return { title: "Rank Booster Tests", color: "#f59e0b" };
    if (low.includes("nrts") || low.includes("rts")) return { title: "Real Test Series (NRTS)", color: "#0ea5e9" };
    if (low.includes("full")) return { title: "Full Syllabus Tests", color: "#ec4899" };
    return { title: "Practice & Milestone Tests", color: "#10b981" };
  }

  function renderSpotlight(tests) {
    const nextT = (tests || []).find((t) => t.days_left >= 0);
    if (!nextT) return "";
    return `
      <div class="v53-spotlight" data-v58-open-syl="${esc(nextT.id)}">
        <div style="min-width:0">
          <div class="v58-spot-kicker">NEXT UPCOMING TEST · ${esc(nextT.batch_short)}</div>
          <div class="v58-spot-title">${esc(nextT.test_name)}</div>
          <div class="v58-spot-meta">
            <span style="display:inline-flex;align-items:center;gap:5px">${svg("calendar", true)}${esc(nextT.date_label)}</span>
            <span>·</span>
            <span>${nextT.total_chapters ? `${nextT.total_chapters} chapters` : "Full Syllabus"}</span>
          </div>
        </div>
        <div class="v58-spot-badge">${esc(nextT.countdown)}</div>
      </div>
    `;
  }

  function renderTestCard(t) {
    const sc = t.subject_counts || {};
    const subjPills = Object.keys(SUBJ_META)
      .filter((k) => Number(sc[k] || 0) > 0)
      .map((k) => {
        const m = SUBJ_META[k];
        return `<span class="v58-subj-pill"><span class="v58-dot" style="background:${m.color}"></span>${m.label} ${sc[k]}</span>`;
      });
    const hasSyl = Object.values(t.sections || {}).some((arr) => Array.isArray(arr) && arr.length > 0);
    return `
      <article class="v53-test-card ${t.status === "today" ? "is-today" : ""} ${t.status === "completed" ? "is-done" : ""}" style="--v53-bcolor:${esc(t.batch_color || "#3b82f6")}">
        <div class="v58-tc-head">
          <div style="min-width:0">
            <div class="v58-tc-pills">
              <span class="v58-batch-tag"><span class="v58-dot"></span>${esc(t.batch_short)}</span>
              <span class="v58-type-tag">${esc(t.test_type)}</span>
            </div>
            <div class="v58-tc-name">${esc(t.test_name)}</div>
            <div class="v58-tc-date">${svg("calendar", true)}<span>${esc(t.date_label)}</span></div>
          </div>
          <span class="v58-cd-pill ${cdClass(t.status)}">${esc(t.countdown)}</span>
        </div>

        <div class="v58-subj-row">
          ${subjPills.join("") || `<span class="v58-subj-pill">Full / Mixed Syllabus</span>`}
        </div>

        ${hasSyl ? `
          <button type="button" class="v53-syl-btn" data-v58-open-syl="${esc(t.id)}">
            <span style="display:inline-flex;align-items:center;gap:8px">${svg("book", true)}View Syllabus (${t.total_chapters || "All"} chapters)</span>
            ${svg("chevR", true)}
          </button>
        ` : ""}
      </article>
    `;
  }

  // ── DEDICATED ISOLATED SINGLE-TEST SYLLABUS SCREEN (ZERO OTHER TESTS VISIBLE!) ──
  function renderIsolatedSyllabus(t) {
    const secs = t.sections || {};
    const orderedKeys = ["PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY", ...Object.keys(secs).filter((k) => !SUBJ_META[k])];
    const cards = orderedKeys
      .filter((k) => Array.isArray(secs[k]) && secs[k].length > 0)
      .map((k) => {
        const m = SUBJ_META[k] || { label: k, color: "#3b82f6", icon: "book" };
        const chapters = secs[k];
        return `
          <section class="v53-syl-sub" style="--sub-col:${m.color}">
            <div class="v58-syl-sub-head">
              <div class="v58-syl-sub-title">${svg(m.icon, true)}<span>${esc(m.label)}</span></div>
              <span class="v58-type-tag">${chapters.length} chapter${chapters.length === 1 ? "" : "s"}</span>
            </div>
            <div class="v58-syl-ch-list">
              ${chapters.map((ch, idx) => `
                <div class="v58-syl-ch-item">
                  <span class="v58-syl-num">${String(idx + 1).padStart(2, "0")}</span>
                  <span>${esc(ch)}</span>
                </div>
              `).join("")}
            </div>
          </section>
        `;
      }).join("");

    return `
      <div class="v58-syl-screen">
        <div class="v58-syl-backbar">
          <button type="button" class="v58-syl-back" id="v58-syl-back">${svg("back", true)}<span>Back to Tests</span></button>
          <span class="v58-cd-pill ${cdClass(t.status)}">${esc(t.countdown)}</span>
        </div>

        <div class="v58-syl-hero" style="--v53-bcolor:${esc(t.batch_color || "#3b82f6")}">
          <div class="v58-tc-pills">
            <span class="v58-batch-tag"><span class="v58-dot"></span>${esc(t.batch_name || t.batch_short)}</span>
            <span class="v58-type-tag">${esc(t.test_type)}</span>
          </div>
          <div class="v58-tc-name" style="font-size:22px;margin-top:10px">${esc(t.test_name)}</div>
          <div class="v58-tc-date" style="margin-top:6px;font-size:13.5px">${svg("calendar", true)}<span>${esc(t.date_label)} · ${t.total_chapters || 0} Total Chapters</span></div>
        </div>

        <div class="v58-syl-cards">
          ${cards || `<div class="v58-empty">No chapter breakdown uploaded for this test yet.</div>`}
        </div>
      </div>
    `;
  }

  function renderFilterControls(d) {
    const batches = d.batches || [];
    const basePool = _activeTab === "upcoming" ? d.upcoming_tests : (_activeTab === "alerts" ? d.alerts : d.all_tests);
    const hasAdv = !!(_dateVal || _groupBy !== "name");
    return `
      <div class="v58-toolbar">
        <div class="v58-search-wrap">
          <span class="v58-search-ico">${svg("search", true)}</span>
          <input id="v58-q" class="v58-search" type="search" placeholder="Search test name, batch or chapter..." value="${esc(_searchQuery)}" />
        </div>
        <button type="button" class="v58-filter-btn ${_showFilters || hasAdv ? "active" : ""}" id="v58-flt-tog">
          ${svg("filter", true)}<span>Filter</span>
        </button>
      </div>

      ${_showFilters ? `
        <div class="v58-adv-panel">
          <div>
            <div class="v58-adv-lbl">Jump to Date</div>
            <input id="v58-date" class="v58-adv-inp" type="date" value="${esc(_dateVal)}" />
          </div>
          <div>
            <div class="v58-adv-lbl">Date Mode</div>
            <select id="v58-dmode" class="v58-adv-inp">
              <option value="on_or_after" ${_dateMode === "on_or_after" ? "selected" : ""}>On or After</option>
              <option value="exact" ${_dateMode === "exact" ? "selected" : ""}>Exact Date</option>
              <option value="before" ${_dateMode === "before" ? "selected" : ""}>Before Date</option>
            </select>
          </div>
          <div>
            <div class="v58-adv-lbl">Group By</div>
            <select id="v58-grp" class="v58-adv-inp">
              <option value="name" ${_groupBy === "name" ? "selected" : ""}>Test Series (NEET / AITS)</option>
              <option value="batch" ${_groupBy === "batch" ? "selected" : ""}>Batch Name</option>
              <option value="month" ${_groupBy === "month" ? "selected" : ""}>Month</option>
            </select>
          </div>
        </div>
      ` : ""}

      <div class="v58-chip-row">
        <button type="button" class="v53-chip ${_batchFilter === "all" ? "active" : ""}" data-v53-batch="all">All Batches (${(basePool || []).length})</button>
        ${batches.map((b) => {
          const cnt = _activeTab === "all" ? b.total_tests : b.upcoming_tests;
          return `<button type="button" class="v53-chip ${_batchFilter === b.key ? "active" : ""}" data-v53-batch="${esc(b.key)}"><span class="v58-dot" style="background:${esc(b.color || "#3b82f6")}"></span>${esc(b.short)} (${cnt})</button>`;
        }).join("")}
      </div>
    `;
  }

  function renderGroupedTests(tests) {
    if (!tests.length) {
      return `<div class="v58-empty">No scheduled tests match this filter.<br/>Clear the search or select "All Batches" to see everything.</div>`;
    }
    const map = new Map();
    tests.forEach((t) => {
      let key = "", col = "#3b82f6";
      if (_groupBy === "batch") { key = t.batch_name || t.batch_short; col = t.batch_color || "#3b82f6"; }
      else if (_groupBy === "month") { key = t.month_label || t.test_date.slice(0, 7); col = "#6366f1"; }
      else { const b = testBucket(t.test_name); key = b.title; col = b.color; }
      if (!map.has(key)) map.set(key, { col, items: [] });
      map.get(key).items.push(t);
    });

    const parts = [];
    map.forEach((grp, title) => {
      parts.push(`
        <div style="display:flex;flex-direction:column;gap:11px">
          <div class="v58-sec-hdr">
            <div class="v58-sec-title" style="--sec-col:${grp.col}">${esc(title)}</div>
            <span class="v58-sec-cnt">${grp.items.length} test${grp.items.length === 1 ? "" : "s"}</span>
          </div>
          <div class="v58-test-grid">${grp.items.map(renderTestCard).join("")}</div>
        </div>
      `);
    });
    return parts.join("");
  }

  function renderAlertsTab(d) {
    const list = filterTestsList(d.alerts || []);
    const buckets = [
      { title: "Today · Exam Day", col: "#ef4444", items: list.filter((t) => t.days_left === 0) },
      { title: "Tomorrow · Final Revision", col: "#f97316", items: list.filter((t) => t.days_left === 1) },
      { title: "Next 7 Days · Priority", col: "#eab308", items: list.filter((t) => t.days_left >= 2 && t.days_left <= 7) },
      { title: "Coming Up (8–21 Days)", col: "#3b82f6", items: list.filter((t) => t.days_left > 7) },
    ].filter((b) => b.items.length > 0);

    return `
      ${renderSpotlight(list)}
      ${renderFilterControls(d)}
      ${!buckets.length
        ? `<div class="v58-empty">No imminent exam alerts in the next 21 days.<br/>Switch to "Upcoming" or "All" to browse the full test calendar.</div>`
        : buckets.map((b) => `
          <div style="display:flex;flex-direction:column;gap:11px">
            <div class="v58-sec-hdr">
              <div class="v58-sec-title" style="--sec-col:${b.col}">${esc(b.title)}</div>
              <span class="v58-sec-cnt">${b.items.length}</span>
            </div>
            <div class="v58-test-grid">${b.items.map(renderTestCard).join("")}</div>
          </div>
        `).join("")}
    `;
  }

  function renderNewsTab(d) {
    const news = d.news || [];
    const isOwn = !!d.is_owner;

    const pvBanner = `
      <div class="v53-pv-promo">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap">
          <span class="v58-new-badge">${svg("sparkle", true)}NEW RELEASE</span>
          <span style="font-size:12px;font-weight:700;opacity:0.88">v58 · Revision Studio</span>
        </div>
        <div style="font-family:'Plus Jakarta Sans',Outfit,sans-serif;font-size:20px;font-weight:800;line-height:1.2">ELISHA Prep Vault is Now Live</div>
        <div style="font-size:13.5px;opacity:0.93;line-height:1.48">
          Complete Class 11 &amp; 12 NCERT Formula Cards (KaTeX), High-Yield Notes, SRS Flashcards, Log &amp; Antilog Calculator Tables, 42 Named Reactions &amp; Interactive 118-Element Periodic Table.
        </div>
        <button type="button" class="v58-pv-open-btn" id="v58-open-vault-from-news">
          ${svg("vault", true)}<span>Open ELISHA Prep Vault</span>${svg("chevR", true)}
        </button>
      </div>
    `;

    const ownerAddHtml = isOwn ? `
      <div style="display:flex;justify-content:flex-end">
        <button type="button" class="v58-filter-btn ${_showNewsForm ? "active" : ""}" id="v53-toggle-news-form">
          ${svg("plus", true)}<span>${_showNewsForm ? "Cancel" : "Publish App Update"}</span>
        </button>
      </div>
      ${_showNewsForm ? `
        <form id="v53-news-form" class="v53-news-card">
          <div class="v58-tc-name" style="margin-top:0;font-size:16px">Publish New Update</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
            <input id="v53-nf-ver" class="v58-adv-inp" placeholder="Version (e.g. v58.0)" />
            <input id="v53-nf-tag" class="v58-adv-inp" placeholder="Tag (NEW / UPDATE / FIX)" value="NEW" />
          </div>
          <input id="v53-nf-title" class="v58-adv-inp" required placeholder="Headline title..." />
          <textarea id="v53-nf-sum" class="v58-adv-inp" rows="2" required placeholder="Short summary..."></textarea>
          <textarea id="v53-nf-hl" class="v58-adv-inp" rows="3" placeholder="Bullet highlights (one per line)..."></textarea>
          <button type="submit" id="v53-nf-sub" class="v53-syl-btn" style="justify-content:center;background:#2563eb;color:#fff;border-color:#2563eb">Publish Update</button>
        </form>
      ` : ""}
    ` : "";

    const cards = news.map((n) => {
      if (isOwn && _editingNewsId === n.id) {
        return `
          <form id="v53-edit-form" data-v53-edit-id="${esc(n.id)}" class="v53-news-card">
            <div class="v58-tc-name" style="margin-top:0;font-size:16px">Edit Update</div>
            <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px">
              <input id="v53-ef-ver" class="v58-adv-inp" value="${esc(n.version || "")}" placeholder="Version" />
              <input id="v53-ef-tag" class="v58-adv-inp" value="${esc(n.tag || "UPDATE")}" placeholder="Tag" />
              <input id="v53-ef-date" class="v58-adv-inp" type="date" value="${esc(n.date || "")}" />
            </div>
            <input id="v53-ef-title" class="v58-adv-inp" required value="${esc(n.title || "")}" />
            <textarea id="v53-ef-sum" class="v58-adv-inp" rows="2" required>${esc(n.summary || "")}</textarea>
            <textarea id="v53-ef-hl" class="v58-adv-inp" rows="3">${esc((n.highlights || []).join("\n"))}</textarea>
            <div style="display:flex;gap:8px">
              <button type="submit" id="v53-ef-save" class="v53-syl-btn" style="justify-content:center;background:#2563eb;color:#fff">Save Changes</button>
              <button type="button" id="v53-ef-cancel" class="v58-filter-btn">Cancel</button>
            </div>
          </form>
        `;
      }
      const armed = _armedDeleteId === n.id;
      return `
        <article class="v53-news-card">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
            <div style="display:flex;align-items:center;gap:7px">
              <span class="v58-batch-tag" style="--v53-bcolor:#4f46e5">${esc(n.tag || "UPDATE")}</span>
              ${n.version ? `<span class="v58-type-tag">${esc(n.version)}</span>` : ""}
              ${n.date ? `<span style="font-size:12px;color:var(--muted);font-weight:600">${esc(n.date)}</span>` : ""}
            </div>
            ${isOwn ? `
              <div style="display:flex;gap:6px">
                <button type="button" class="v58-filter-btn" style="padding:6px 10px;font-size:12px" data-v53-edit-news="${esc(n.id)}">${svg("edit", true)}Edit</button>
                <button type="button" class="v58-filter-btn" style="padding:6px 10px;font-size:12px;${armed ? "border-color:#ef4444;color:#ef4444" : ""}" data-v53-del-news="${esc(n.id)}">${svg("trash", true)}${armed ? "Confirm?" : "Delete"}</button>
              </div>
            ` : ""}
          </div>
          <div class="v58-tc-name" style="margin-top:2px;font-size:17px">${esc(n.title)}</div>
          <div style="font-size:13.5px;color:var(--muted);line-height:1.5">${esc(n.summary)}</div>
          ${(n.highlights || []).length ? `<ul class="v58-news-hl">${n.highlights.map((h) => `<li>${esc(h)}</li>`).join("")}</ul>` : ""}
        </article>
      `;
    }).join("");

    return pvBanner + ownerAddHtml + cards;
  }

  function paintHub() {
    const bd = $("v53-notif-backdrop");
    if (!bd || bd.classList.contains("hidden")) return;

    if (!_hubData) {
      bd.innerHTML = `
        <div class="v58-nh-shell">
          <div class="v58-nh-head">
            <div class="v58-nh-top">
              <div><h2 class="v58-nh-title">Test Schedule &amp; Updates</h2><div class="v58-nh-sub">Syncing latest batch schedules...</div></div>
              <button type="button" class="v58-nh-close" id="v53-close-btn">${svg("close", true)}</button>
            </div>
          </div>
          <div class="v58-nh-body"><div class="loader-wrap"><div class="spinner"></div></div></div>
        </div>
      `;
      $("v53-close-btn")?.addEventListener("click", closeNotifHub);
      return;
    }

    const d = _hubData;
    const selectedTest = _selectedTestId ? findTestById(_selectedTestId) : null;

    let bodyHtml = "";
    if (selectedTest) {
      bodyHtml = renderIsolatedSyllabus(selectedTest);
    } else if (_activeTab === "upcoming") {
      const list = filterTestsList(d.upcoming_tests || []);
      bodyHtml = renderSpotlight(list) + renderFilterControls(d) + renderGroupedTests(list);
    } else if (_activeTab === "alerts") {
      bodyHtml = renderAlertsTab(d);
    } else if (_activeTab === "all") {
      const list = filterTestsList(d.all_tests || []);
      bodyHtml = renderFilterControls(d) + renderGroupedTests(list);
    } else {
      bodyHtml = renderNewsTab(d);
    }

    bd.innerHTML = `
      <div class="v58-nh-shell">
        <div class="v58-nh-head">
          <div class="v58-nh-top">
            <div>
              <h2 class="v58-nh-title">${selectedTest ? "Test Syllabus" : "Test Schedule &amp; Alerts"}</h2>
              <div class="v58-nh-sub">${selectedTest ? esc(selectedTest.batch_name || selectedTest.batch_short) : `${esc(d.today_label || d.today)} · ${(d.batches || []).length} Batches Live`}</div>
            </div>
            <button type="button" class="v58-nh-close" id="v53-close-btn" aria-label="Close">${svg("close", true)}</button>
          </div>
          ${selectedTest ? "" : `
            <div class="v58-nh-tabs">
              <button type="button" class="v53-tab ${_activeTab === "upcoming" ? "active" : ""}" data-v53-tab="upcoming">Upcoming <span class="v58-tab-cnt">${(d.upcoming_tests || []).length}</span></button>
              <button type="button" class="v53-tab ${_activeTab === "alerts" ? "active" : ""}" data-v53-tab="alerts">Alerts <span class="v58-tab-cnt">${(d.alerts || []).length}</span></button>
              <button type="button" class="v53-tab ${_activeTab === "all" ? "active" : ""}" data-v53-tab="all">All <span class="v58-tab-cnt">${(d.all_tests || []).length}</span></button>
              <button type="button" class="v53-tab ${_activeTab === "news" ? "active" : ""}" data-v53-tab="news">New <span class="v58-tab-cnt new-pill">NEW</span></button>
            </div>
          `}
        </div>
        <div class="v58-nh-body" id="v58-nh-body">${bodyHtml}</div>
      </div>
    `;

    bindHubEvents(bd);
  }

  function bindHubEvents(bd) {
    $("v53-close-btn")?.addEventListener("click", closeNotifHub);

    // Tabs
    bd.querySelectorAll("[data-v53-tab]").forEach((btn) => {
      btn.onclick = () => {
        haptic("selection");
        _activeTab = btn.getAttribute("data-v53-tab") || "upcoming";
        _selectedTestId = null;
        _armedDeleteId = null;
        paintHub();
      };
    });

    // Open Isolated Single-Test Syllabus Screen!
    bd.querySelectorAll("[data-v58-open-syl]").forEach((el) => {
      el.onclick = (e) => {
        e.stopPropagation();
        haptic("light");
        const bodyEl = $("v58-nh-body");
        if (bodyEl) _savedScrollTop = bodyEl.scrollTop;
        _selectedTestId = el.getAttribute("data-v58-open-syl");
        paintHub();
        const nb = $("v58-nh-body");
        if (nb) nb.scrollTop = 0;
      };
    });

    // Back from Isolated Syllabus Screen -> cleanly restores exact previous tab & scroll position!
    $("v58-syl-back")?.addEventListener("click", () => {
      haptic("light");
      _selectedTestId = null;
      paintHub();
      const nb = $("v58-nh-body");
      if (nb) nb.scrollTop = _savedScrollTop;
    });

    // Open ELISHA Prep Vault directly from What's New spotlight
    $("v58-open-vault-from-news")?.addEventListener("click", () => {
      closeNotifHub();
      if (typeof window.__ELISHA_OPEN_PREP_VAULT__ === "function") {
        window.__ELISHA_OPEN_PREP_VAULT__("hub");
      }
    });

    // Search & Filters
    const qInp = $("v58-q");
    if (qInp) {
      qInp.oninput = (e) => {
        _searchQuery = e.target.value;
        paintHub();
        const nq = $("v58-q");
        if (nq) { nq.focus(); nq.setSelectionRange(nq.value.length, nq.value.length); }
      };
    }
    $("v58-flt-tog")?.addEventListener("click", () => { haptic("selection"); _showFilters = !_showFilters; paintHub(); });
    $("v58-date")?.addEventListener("change", (e) => { _dateVal = e.target.value; paintHub(); });
    $("v58-dmode")?.addEventListener("change", (e) => { _dateMode = e.target.value; paintHub(); });
    $("v58-grp")?.addEventListener("change", (e) => { _groupBy = e.target.value; paintHub(); });

    bd.querySelectorAll("[data-v53-batch]").forEach((btn) => {
      btn.onclick = () => { haptic("selection"); _batchFilter = btn.getAttribute("data-v53-batch") || "all"; paintHub(); };
    });

    // Owner News Publish / Edit / Delete
    $("v53-toggle-news-form")?.addEventListener("click", () => {
      _showNewsForm = !_showNewsForm;
      _editingNewsId = null;
      paintHub();
    });
    const nf = $("v53-news-form");
    if (nf) {
      nf.onsubmit = async (e) => {
        e.preventDefault();
        const sub = $("v53-nf-sub");
        sub.disabled = true; sub.textContent = "Publishing...";
        try {
          const hl = ($("v53-nf-hl")?.value || "").split("\n").map((x) => x.trim()).filter(Boolean);
          await api("/api/v53/notifications/news", {
            method: "POST",
            body: {
              version: ($("v53-nf-ver")?.value || "").trim(),
              tag: ($("v53-nf-tag")?.value || "NEW").trim(),
              title: ($("v53-nf-title")?.value || "").trim(),
              summary: ($("v53-nf-sum")?.value || "").trim(),
              highlights: hl,
            },
          });
          _showNewsForm = false;
          await fetchHubData(true);
          paintHub();
          toast("Update published live!");
        } catch (err) {
          toast("Error: " + err.message);
          sub.disabled = false; sub.textContent = "Publish Update";
        }
      };
    }

    bd.querySelectorAll("[data-v53-edit-news]").forEach((btn) => {
      btn.onclick = () => { _editingNewsId = btn.getAttribute("data-v53-edit-news"); _showNewsForm = false; _armedDeleteId = null; paintHub(); };
    });
    $("v53-ef-cancel")?.addEventListener("click", () => { _editingNewsId = null; paintHub(); });
    const ef = $("v53-edit-form");
    if (ef) {
      ef.onsubmit = async (e) => {
        e.preventDefault();
        const nid = ef.getAttribute("data-v53-edit-id");
        const sb = $("v53-ef-save");
        sb.disabled = true; sb.textContent = "Saving...";
        try {
          const hl = ($("v53-ef-hl")?.value || "").split("\n").map((x) => x.trim()).filter(Boolean);
          await api(`/api/v53/notifications/news/${encodeURIComponent(nid)}/edit`, {
            method: "POST",
            body: {
              version: ($("v53-ef-ver")?.value || "").trim(),
              tag: ($("v53-ef-tag")?.value || "UPDATE").trim(),
              date: ($("v53-ef-date")?.value || "").trim(),
              title: ($("v53-ef-title")?.value || "").trim(),
              summary: ($("v53-ef-sum")?.value || "").trim(),
              highlights: hl,
            },
          });
          _editingNewsId = null;
          await fetchHubData(true);
          paintHub();
          toast("Update saved!");
        } catch (err) {
          toast("Error: " + err.message);
          sb.disabled = false; sb.textContent = "Save Changes";
        }
      };
    }

    bd.querySelectorAll("[data-v53-del-news]").forEach((btn) => {
      btn.onclick = async () => {
        const nid = btn.getAttribute("data-v53-del-news");
        if (!nid) return;
        if (_armedDeleteId !== nid) { _armedDeleteId = nid; paintHub(); return; }
        try {
          await api(`/api/v53/notifications/news/${encodeURIComponent(nid)}/delete`, { method: "POST", body: {} });
          _armedDeleteId = null;
          await fetchHubData(true);
          paintHub();
          toast("Deleted!");
        } catch (err) {
          toast("Error: " + err.message);
          _armedDeleteId = null; paintHub();
        }
      };
    });
  }

  async function openNotifHub(initialTab = null) {
    if (initialTab) _activeTab = initialTab;
    _selectedTestId = null;
    let bd = $("v53-notif-backdrop");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v53-notif-backdrop";
      bd.addEventListener("click", (e) => { if (e.target === bd) closeNotifHub(); });
      document.body.appendChild(bd);
    }
    bd.classList.remove("hidden");
    paintHub();
    const fresh = await fetchHubData(!_hubData);
    if (fresh) {
      try { localStorage.setItem(SEEN_KEY, hubSignature(fresh)); } catch (_) {}
      updateBellDots();
    }
    paintHub();
  }

  function closeNotifHub() {
    const bd = $("v53-notif-backdrop");
    if (bd) bd.classList.add("hidden");
    _selectedTestId = null;
    _editingNewsId = null;
    _armedDeleteId = null;
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (_selectedTestId) { _selectedTestId = null; paintHub(); }
      else closeNotifHub();
    }
  });

  function initBellLoop() {
    mountBellButtons();
    setTimeout(() => { mountBellButtons(); fetchHubData(false); }, 800);
    setTimeout(mountBellButtons, 2200);
    if (typeof MutationObserver !== "undefined") {
      let t = null;
      new MutationObserver(() => {
        if (t) return;
        t = setTimeout(() => { t = null; mountBellButtons(); }, 250);
      }).observe(document.body, { childList: true });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initBellLoop);
  else initBellLoop();

  window.__ELISHA_OPEN_NOTIF_HUB__ = openNotifHub;
})();
