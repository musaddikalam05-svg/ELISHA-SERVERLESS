/* ✨ ELISHA ACADEMY v62.0 — Complete Silk-Matte 6-Workspace Owner Command Studio
   Isolated native workspace (#os62-root) — zero duplicate legacy addon boxes, real synced live DB telemetry,
   pure monochrome Lucide SVGs, 3-state Subject Access Matrix, Labeled Coupons, Unified Tests & QOTD Studio.
*/
(() => {
  "use strict";

  if (window.__ELISHA_OWNER_STUDIO_V62__) return;
  window.__ELISHA_OWNER_STUDIO_V62__ = true;

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;

  const ICO = {
    dash:    `<svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>`,
    lock:    `<svg viewBox="0 0 24 24"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>`,
    cpu:     `<svg viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/></svg>`,
    users:   `<svg viewBox="0 0 24 24"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
    layers:  `<svg viewBox="0 0 24 24"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>`,
    bulb:    `<svg viewBox="0 0 24 24"><path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/><path d="M9 18h6"/><path d="M10 22h4"/></svg>`,
    refresh: `<svg viewBox="0 0 24 24"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>`,
    link:    `<svg viewBox="0 0 24 24"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>`,
    copy:    `<svg viewBox="0 0 24 24"><rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>`,
    shield:  `<svg viewBox="0 0 24 24"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>`,
    close:   `<svg viewBox="0 0 24 24"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>`,
    trash:   `<svg viewBox="0 0 24 24"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>`,
    upload:  `<svg viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" x2="12" y1="3" y2="15"/></svg>`,
    flag:    `<svg viewBox="0 0 24 24"><path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><line x1="4" y1="22" x2="4" y2="15"/></svg>`,
  };
  const svg = (k, sm = false) => `<span class="os62-ico ${sm ? "os62-ico-sm" : ""}">${ICO[k] || ICO.dash}</span>`;

  let _open = false;
  let _ws = "overview";
  let _ov = null;

  let _botSub = "gen10";
  let _userSub = "members";
  let _contSub = "tests";

  let _appLink = null;
  let _supTickets = null;
  let _supFilter = "all";
  let _reports = null;
  let _activity = null;
  let _v37Meta = null;
  let _liveBank = null;
  let _apiKeys = null;
  let _qAudit = null;
  let _autoQuiz = null;
  let _apCfg = null;
  let _apOrders = null;
  let _cbtTests = null;
  let _qotdAdmin = null;
  let _qotdSearch = [];
  let _qotdQ = "";
  let _qotdSub = "All";

  let _uSearch = "";
  let _uFilter = "all";
  let _genSubj = "Physics";
  let _genChap = "";
  let _genType = "0";
  let _genLvl = "AUTO";
  let _genCnt = "5";
  let _genMode = "single";
  let _genBusy = false;
  let _showLinkEdit = false;
  let _armedDelTestId = '';

  function toast(msg) {
    const root = $("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 2600);
  }

  async function api(path, opts = {}) {
    const headers = Object.assign({}, opts.isForm ? {} : { "Content-Type": "application/json" }, opts.headers || {});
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
      body: opts.isForm ? opts.body : (opts.body ? JSON.stringify(opts.body) : undefined),
    });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) throw new Error(data.error || `Error (${res.status})`);
    return data;
  }

  function ensureRoot() {
    let root = $("os62-root");
    const vr = $("view-root");
    if (!root) {
      root = document.createElement("section");
      root.id = "os62-root";
      root.className = "hidden";
      if (vr && vr.parentNode) vr.parentNode.insertBefore(root, vr.nextSibling);
      else document.body.appendChild(root);
    }
    return root;
  }

  function setOwnerNavActive(active) {
    const sBtn = $("side-owner-btn");
    if (active) {
      document.querySelectorAll("#side-nav .nav-item, #bottom-nav .bnav-item").forEach((b) => {
        if (b !== sBtn) b.classList.remove("active");
      });
      if (sBtn) sBtn.classList.add("active");
    } else if (sBtn) {
      sBtn.classList.remove("active");
    }
  }

  async function openOwnerStudio(workspace = "overview") {
    _open = true;
    _ws = workspace || "overview";
    const pv = $("pv56-root");
    if (pv) pv.classList.add("hidden");
    const vr = $("view-root");
    if (vr) vr.style.display = "none";
    setOwnerNavActive(true);

    const root = ensureRoot();
    root.classList.remove("hidden");
    const sc = $("main-scroll"); if (sc) sc.scrollTop = 0;

    if (!_ov) {
      root.innerHTML = `<div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading Owner Studio...</div></div>`;
    }
    await loadWorkspaceData(_ws, !_ov);
    paint();
  }

  function closeOwnerStudio() {
    if (!_open) return;
    _open = false;
    setOwnerNavActive(false);
    $("os62-root")?.classList.add("hidden");
    $("os62-modal-bg")?.classList.add("hidden");
    const vr = $("view-root");
    if (vr) vr.style.display = "";
  }

  async function loadWorkspaceData(ws, forceOv = false) {
    try {
      if (forceOv || !_ov) _ov = await api("/api/owner/overview");
    } catch (err) {
      toast("Owner access error: " + err.message);
      return;
    }

    if (ws === "overview") {
      const [lnk, sup, rep, act] = await Promise.all([
        api("/api/owner/app_link").catch(() => null),
        api(`/api/owner/v24/support/tickets?status=${encodeURIComponent(_supFilter)}`).catch(() => null),
        api("/api/owner/reports").catch(() => null),
        api("/api/owner/activity_feed").catch(() => null),
      ]);
      if (lnk) _appLink = lnk;
      if (sup) _supTickets = sup;
      if (rep) _reports = rep;
      if (act) _activity = act;
    } else if (ws === "bot") {
      if (_botSub === "gen10" && !_v37Meta) _v37Meta = await api("/api/owner/v37/aiquestions/meta").catch(() => null);
      else if (_botSub === "live" && !_liveBank) _liveBank = await api("/api/owner/bot/livequestions").catch(() => null);
      else if (_botSub === "keys" && !_apiKeys) _apiKeys = await api("/api/owner/bot/aikeystatus").catch(() => null);
      else if (_botSub === "audit" && !_qAudit) _qAudit = await api("/api/owner/bot/qaudit").catch(() => null);
      else if (_botSub === "autoquiz" && !_autoQuiz) _autoQuiz = await api("/api/owner/bot/autoquiz").catch(() => null);
    } else if (ws === "users" && _userSub === "pricing") {
      const [cfg, ords] = await Promise.all([
        api("/api/owner/v24/autopay/config").catch(() => null),
        api("/api/owner/v24/autopay/orders").catch(() => null),
      ]);
      if (cfg) _apCfg = cfg;
      if (ords) _apOrders = ords;
    } else if (ws === "content" && _contSub === "tests") {
      _cbtTests = await api("/api/owner/v21/tests/access").catch(() => null);
    } else if (ws === "qotd") {
      const [qa, qs] = await Promise.all([
        api("/api/owner/qotd").catch(() => null),
        api(`/api/owner/qotd/search?subject=${encodeURIComponent(_qotdSub)}&q=${encodeURIComponent(_qotdQ)}&limit=12`).catch(() => null),
      ]);
      if (qa) _qotdAdmin = qa;
      if (qs) _qotdSearch = qs.items || [];
    }
  }

  function renderOverview() {
    const cnt = (_ov && _ov.counts) || {};
    const st = (_ov && _ov.settings) || {};
    const escCnt = Number((_supTickets && _supTickets.escalated_count) || 0);
    const tickets = (_supTickets && _supTickets.tickets) || [];
    const reps = (_reports && (_reports.reports || _reports.items)) || [];
    const openReps = reps.filter((r) => String(r.status || "open").toLowerCase() === "open");
    const linkUrl = (_appLink && (_appLink.share_link || _appLink.url || _appLink.link)) || window.location.origin;
    const feed = (_activity && (_activity.events || _activity.items || _activity.feed)) || [];

    return `
      <div class="os62-kpi-grid">
        <div class="os62-kpi" style="--kpi-wash:rgba(59,130,246,0.13);--kpi-wash-d:rgba(59,130,246,0.22)">
          <div class="os62-kpi-lbl">Total Members</div>
          <div class="os62-kpi-val">${Number(cnt.miniapp_users || 0).toLocaleString("en-IN")}</div>
          <div class="os62-kpi-sub">${Number(cnt.active_today || 0)} active today</div>
        </div>
        <div class="os62-kpi" style="--kpi-wash:rgba(16,185,129,0.13);--kpi-wash-d:rgba(16,185,129,0.22)">
          <div class="os62-kpi-lbl">Active Passes</div>
          <div class="os62-kpi-val" style="color:#10b981">${Number(cnt.active_passes || 0)}</div>
          <div class="os62-kpi-sub">${Number(cnt.total_orders || 0)} total unlocks</div>
        </div>
        <div class="os62-kpi" style="--kpi-wash:rgba(245,158,11,0.13);--kpi-wash-d:rgba(245,158,11,0.22)">
          <div class="os62-kpi-lbl">Action Needed</div>
          <div class="os62-kpi-val" style="color:${(cnt.pending_payments || escCnt) ? "#f59e0b" : "var(--text)"}">${Number(cnt.pending_payments || 0) + escCnt}</div>
          <div class="os62-kpi-sub">${Number(cnt.pending_payments || 0)} UPI · ${escCnt} Support</div>
        </div>
        <div class="os62-kpi" style="--kpi-wash:rgba(139,92,246,0.13);--kpi-wash-d:rgba(139,92,246,0.22)">
          <div class="os62-kpi-lbl">Question Bank</div>
          <div class="os62-kpi-val" style="color:#8b5cf6">${Number(cnt.question_bank || 0).toLocaleString("en-IN")}</div>
          <div class="os62-kpi-sub">${Number(cnt.answers_today || 0)} answered today</div>
        </div>
      </div>

      <div class="os62-card">
        <div class="os62-card-hdr">
          <div>
            <div class="os62-card-title">${svg("link")}Mini App Live Link</div>
            <div class="os62-card-sub" style="font-family:JetBrains Mono,monospace;word-break:break-all">${esc(linkUrl)}</div>
          </div>
          <div style="display:flex;gap:7px;flex-wrap:wrap">
            <button type="button" class="os62-btn sm pri" id="os62-copy-link">${svg("copy", true)}Copy Link</button>
            <button type="button" class="os62-btn sm" id="os62-edit-link">${_showLinkEdit ? "Cancel" : "Edit Link"}</button>
            <button type="button" class="os62-btn sm ${st.maintenance_mode ? "pri" : "danger"}" id="os62-quick-maint">
              ${svg("lock", true)}${st.maintenance_mode ? "Unlock App" : "Maintenance Mode"}
            </button>
          </div>
        </div>
        ${_showLinkEdit ? `
          <div class="os62-grid-2">
            <div class="os62-field"><label class="os62-lbl">Custom Link URL</label><input class="os62-inp" id="os62-lnk-url" value="${esc((_appLink && _appLink.custom_link) || "")}" placeholder="https://t.me/YourBot/academy" /></div>
            <div class="os62-field"><label class="os62-lbl">Share Caption</label><input class="os62-inp" id="os62-lnk-txt" value="${esc((_appLink && _appLink.share_text) || "")}" /></div>
          </div>
          <div><button type="button" class="os62-btn pri sm" id="os62-lnk-save">Save Link Settings</button></div>
        ` : ""}
      </div>

      <div class="os62-card">
        <div class="os62-card-hdr">
          <div>
            <div class="os62-card-title">${svg("shield")}Owner Direct Support Inbox</div>
            <div class="os62-card-sub">Verified structured tickets only · <b>${escCnt} waiting</b> for your reply</div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${[["all","All"],["escalated","Waiting"],["owner_replied","Replied"],["resolved","Resolved"]].map(([k,l]) =>
              `<button type="button" class="os62-chip ${_supFilter === k ? "active" : ""}" data-os-sf="${k}" style="padding:5px 11px;font-size:11.5px">${l}</button>`
            ).join("")}
          </div>
        </div>
        ${tickets.length ? `
          <div style="display:flex;flex-direction:column;gap:9px;max-height:360px;overflow-y:auto">
            ${tickets.slice(0, 15).map((t) => `
              <div class="os62-row" style="flex-direction:column;align-items:stretch;gap:8px">
                <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;align-items:center">
                  <div class="os62-row-name">#${t.id} · ${esc(t.user_name)}${t.username ? ` (@${esc(t.username)})` : ""} · ${esc(t.category)}</div>
                  <div style="display:flex;gap:5px">
                    <span class="os62-pill ${t.priority === "URGENT" ? "bad" : "info"}">${esc(t.priority || "NORMAL")}</span>
                    <span class="os62-pill ${t.status === "escalated" ? "warn" : "ok"}">${esc(t.status === "escalated" ? "WAITING" : t.status.toUpperCase())}</span>
                  </div>
                </div>
                ${t.subject ? `<div style="font-size:13.5px;font-weight:700">${esc(t.subject)}</div>` : ""}
                ${(t.reference_info || t.contact_info) ? `<div style="font-size:12px;color:var(--muted)">${t.reference_info ? `Ref: <code>${esc(t.reference_info)}</code> ` : ""}${t.contact_info ? `· Contact: ${esc(t.contact_info)}` : ""}</div>` : ""}
                <div style="padding:8px 10px;border-radius:10px;background:var(--card);border:1px solid var(--border);font-size:12.5px;display:flex;flex-direction:column;gap:4px">
                  ${(t.messages || []).slice(-4).map((m) => `<div><b>${m.sender === "user" ? "Member" : (m.sender === "owner" ? "You" : "System")}:</b> ${esc(m.message)}</div>`).join("")}
                </div>
                <div style="display:flex;gap:7px;flex-wrap:wrap">
                  <input class="os62-inp" style="flex:1;min-width:160px;padding:7px 10px" id="os62-srep-${t.id}" placeholder="Write reply to member..." />
                  <button type="button" class="os62-btn pri sm" data-os-srep="${t.id}">Reply</button>
                  ${t.status !== "resolved" ? `<button type="button" class="os62-btn sm" data-os-sres="${t.id}">Resolve</button>` : ""}
                </div>
              </div>
            `).join("")}
          </div>
        ` : `<div class="os62-sub">No support tickets in this filter. ELISHA Assistant is handling general chats cleanly.</div>`}
      </div>

      <div class="os62-grid-2">
        <div class="os62-card">
          <div class="os62-card-hdr">
            <div><div class="os62-card-title">${svg("flag")}Reported Questions</div><div class="os62-card-sub">${openReps.length} open report(s)</div></div>
          </div>
          ${openReps.length ? openReps.slice(0, 8).map((r) => `
            <div class="os62-row">
              <div class="os62-row-info">
                <div class="os62-row-name">Q#${r.question_id || r.id} · ${esc(r.reason || "Flagged")}</div>
                <div class="os62-row-meta">${esc(r.subject || "")} ${r.chapter ? `· ${esc(r.chapter)}` : ""}</div>
              </div>
              <button type="button" class="os62-btn sm" data-os-rep-ok="${r.id}">Dismiss</button>
            </div>
          `).join("") : `<div class="os62-sub">Zero open question reports right now.</div>`}
        </div>

        <div class="os62-card">
          <div class="os62-card-hdr">
            <div><div class="os62-card-title">${svg("dash")}Recent Activity</div><div class="os62-card-sub">Live unlocks &amp; member events</div></div>
          </div>
          ${feed.length ? feed.slice(0, 8).map((ev) => `
            <div class="os62-row" style="padding:9px 12px">
              <div class="os62-row-info">
                <div class="os62-row-name" style="font-size:13px">${esc(ev.title || ev.summary || ev.action || "Event")}</div>
                <div class="os62-row-meta">${esc(ev.subtitle || ev.user_name || "")} · ${esc(String(ev.created_at || ev.time || "").slice(0, 16))}</div>
              </div>
            </div>
          `).join("") : `<div class="os62-sub">No recent events logged yet.</div>`}
        </div>
      </div>
    `;
  }

  function renderLocks() {
    const st = (_ov && _ov.settings) || {};
    const locks = (_ov && _ov.subject_locks) || {};
    const subjects = [
      "Physics", "Physical Chemistry", "Organic Chemistry", "Inorganic Chemistry",
      "Botany", "Zoology", "Mathematics",
    ];
    const features = [
      ["lock_practice", "Practice Studio", "Chapter-wise NEET & JEE practice questions"],
      ["lock_tests", "Mock Tests (NTA CBT)", "Full 180-question exam simulator"],
      ["lock_vault", "ELISHA Prep Vault", "Formulas, High-Yield Notes, Flashcards & Periodic Table"],
      ["lock_store", "PDF Store & Library", "Study booklets & Glass Watermark Reader"],
      ["lock_custom_mix", "Custom Mix Practice", "Multi-subject custom question builder"],
      ["lock_ai_tutor", "AI Deep Explanations", "Step-by-step AI explanations on questions"],
    ];

    return `
      <div class="os62-card ${st.maintenance_mode ? "danger-ring" : ""}">
        <div class="os62-card-hdr">
          <div>
            <div class="os62-card-title">${svg("lock")}Global App Maintenance Lock</div>
            <div class="os62-card-sub">Temporarily locks the entire Mini App for all non-owner members during updates.</div>
          </div>
          <button type="button" class="os62-sw ${st.maintenance_mode ? "off" : "on"}" id="os62-maint-sw">
            ${st.maintenance_mode ? "LOCKED (Maintenance)" : "LIVE (Open)"}
          </button>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <input class="os62-inp" style="flex:1;min-width:200px" id="os62-maint-msg" value="${esc(st.maintenance_message || "")}" placeholder="Maintenance screen message..." />
          <button type="button" class="os62-btn pri" id="os62-maint-save">Save Message</button>
        </div>
      </div>

      <div class="os62-card">
        <div class="os62-card-hdr">
          <div>
            <div class="os62-card-title">${svg("shield")}Practice Subject Access Rules</div>
            <div class="os62-card-sub">Choose exactly one mode per subject — synced instantly to Practice backend &amp; UI.</div>
          </div>
        </div>
        <div style="display:flex;flex-direction:column;gap:8px">
          ${subjects.map((subj) => {
            const lk = locks[subj] || {};
            const mode = lk.is_locked ? "off" : (lk.requires_pass ? "pass" : "free");
            return `
              <div class="os62-row">
                <div class="os62-row-info">
                  <div class="os62-row-name">${esc(subj)}</div>
                  <div class="os62-row-meta">${mode === "free" ? "Open for all members" : (mode === "pass" ? "Requires active Scholar Pass" : "Temporarily disabled for members")}</div>
                </div>
                <div class="os62-seg3">
                  <button type="button" class="os62-seg3-btn free ${mode === "free" ? "active" : ""}" data-os-sub="${esc(subj)}" data-os-mode="free">Free</button>
                  <button type="button" class="os62-seg3-btn pass ${mode === "pass" ? "active" : ""}" data-os-sub="${esc(subj)}" data-os-mode="pass">Pass Only</button>
                  <button type="button" class="os62-seg3-btn off ${mode === "off" ? "active" : ""}" data-os-sub="${esc(subj)}" data-os-mode="off">Disabled</button>
                </div>
              </div>
            `;
          }).join("")}
        </div>
      </div>

      <div class="os62-card">
        <div class="os62-card-hdr">
          <div>
            <div class="os62-card-title">${svg("layers")}Global Feature Switches</div>
            <div class="os62-card-sub">Instantly open or lock any major Mini App section for non-owner members.</div>
          </div>
        </div>
        <div class="os62-grid-2">
          ${features.map(([k, lbl, desc]) => {
            const isLocked = !!st[k];
            return `
              <div class="os62-row">
                <div class="os62-row-info">
                  <div class="os62-row-name">${esc(lbl)}</div>
                  <div class="os62-row-meta">${esc(desc)}</div>
                </div>
                <button type="button" class="os62-sw ${isLocked ? "off" : "on"}" data-os-flock="${k}">
                  ${isLocked ? "LOCKED" : "OPEN"}
                </button>
              </div>
            `;
          }).join("")}
        </div>
      </div>

      <div class="os62-card">
        <div class="os62-card-hdr">
          <div><div class="os62-card-title">${svg("refresh")}Branding, Announcement &amp; Cloud Sync</div></div>
          <button type="button" class="os62-btn sm" id="os62-sync-all">${svg("refresh", true)}Sync All DBs &amp; Bank</button>
        </div>
        <div class="os62-grid-2">
          <div class="os62-field"><label class="os62-lbl">App Display Name</label><input class="os62-inp" id="os62-app-name" value="${esc(st.app_name || "✨ELISHA ACADEMY")}" /></div>
          <div class="os62-field">
            <label class="os62-lbl">Default Theme</label>
            <select class="os62-sel" id="os62-def-theme">
              ${["dark","light","midnight","amoled","paper"].map((th) => `<option value="${th}" ${st.default_theme === th ? "selected" : ""}>${th.toUpperCase()}</option>`).join("")}
            </select>
          </div>
        </div>
        <div class="os62-field"><label class="os62-lbl">Top Announcement Banner (leave blank to hide)</label><input class="os62-inp" id="os62-ann" value="${esc(st.announcement || "")}" placeholder="e.g. New Mock Test live this Sunday at 2 PM!" /></div>
        <div><button type="button" class="os62-btn pri" id="os62-save-brand">Save Branding &amp; Banner</button></div>
      </div>
    `;
  }

  function renderBotWorkspace() {
    const subs = [
      ["gen10", "10-Type AI Generator"],
      ["live", "Live Question Bank"],
      ["keys", "AI API Keys"],
      ["audit", "Quality Audit"],
      ["autoquiz", "Group AutoQuiz"],
    ];

    let inner = "";
    if (_botSub === "gen10") {
      const meta = _v37Meta;
      if (!meta) {
        inner = `<div class="os62-card"><div class="os62-sub">Loading 10-Type AI Question Engine...</div></div>`;
      } else {
        const subMap = meta.subjects || {};
        const subNames = Object.keys(subMap);
        if (!subMap[_genSubj] && subNames.length) _genSubj = subNames[0];
        const chList = Array.isArray(subMap[_genSubj]) ? subMap[_genSubj] : [];
        const types = meta.types || [];
        inner = `
          <div class="os62-card">
            <div class="os62-card-hdr">
              <div>
                <div class="os62-card-title">${svg("cpu")}10-Type × L1–L4 AI Question Generator</div>
                <div class="os62-card-sub">Live Bank: <b>${Number(meta.live_qb_count || 0).toLocaleString("en-IN")}</b> questions · Daily target: ${meta.daily_target || 200}</div>
              </div>
              <button type="button" class="os62-sw ${meta.enabled ? "on" : "off"}" id="os62-g37-en">${meta.enabled ? "AUTO ENGINE ON" : "AUTO ENGINE OFF"}</button>
            </div>
            <div class="os62-grid-2">
              <div class="os62-field">
                <label class="os62-lbl">Generation Mode</label>
                <select class="os62-sel" id="os62-g37-mode">
                  <option value="single" ${_genMode === "single" ? "selected" : ""}>Single Subject / Chapter</option>
                  <option value="mixed" ${_genMode === "mixed" ? "selected" : ""}>Mixed Multi-Subject Wave</option>
                </select>
              </div>
              <div class="os62-field">
                <label class="os62-lbl">Subject</label>
                <select class="os62-sel" id="os62-g37-subj">
                  ${subNames.map((s) => `<option value="${esc(s)}" ${s === _genSubj ? "selected" : ""}>${esc(s)}</option>`).join("")}
                </select>
              </div>
              <div class="os62-field">
                <label class="os62-lbl">Chapter</label>
                <select class="os62-sel" id="os62-g37-chap">
                  <option value="">Auto-pick high-yield chapter</option>
                  ${chList.map((c) => `<option value="${esc(c)}" ${c === _genChap ? "selected" : ""}>${esc(c)}</option>`).join("")}
                </select>
              </div>
              <div class="os62-field">
                <label class="os62-lbl">Question Pattern (10 Types)</label>
                <select class="os62-sel" id="os62-g37-type">
                  <option value="0" ${_genType === "0" ? "selected" : ""}>Auto-Mix All 10 Patterns</option>
                  ${types.map((t) => `<option value="${t.id}" ${String(t.id) === _genType ? "selected" : ""}>${esc(t.short || t.name)}</option>`).join("")}
                </select>
              </div>
              <div class="os62-field">
                <label class="os62-lbl">Difficulty Level</label>
                <select class="os62-sel" id="os62-g37-lvl">
                  ${["AUTO","L1","L2","L3","L4"].map((lv) => `<option value="${lv}" ${lv === _genLvl ? "selected" : ""}>${lv}</option>`).join("")}
                </select>
              </div>
              <div class="os62-field">
                <label class="os62-lbl">Batch Size (1–25)</label>
                <input class="os62-inp" type="number" min="1" max="25" id="os62-g37-cnt" value="${esc(_genCnt)}" />
              </div>
            </div>
            <div><button type="button" class="os62-btn pri" id="os62-g37-run" ${_genBusy ? "disabled" : ""}>${_genBusy ? "Generating & Verifying..." : "Generate Questions Now"}</button></div>
          </div>
        `;
      }
    } else if (_botSub === "live") {
      const lb = _liveBank;
      const rows = (lb && (lb.subjects || lb.breakdown)) || [];
      inner = `
        <div class="os62-card">
          <div class="os62-card-hdr">
            <div>
              <div class="os62-card-title">${svg("layers")}Live Question Bank Breakdown</div>
              <div class="os62-card-sub">Total indexed: <b>${Number((lb && lb.total) || (_ov && _ov.counts && _ov.counts.question_bank) || 0).toLocaleString("en-IN")}</b> questions</div>
            </div>
            <button type="button" class="os62-btn sm" id="os62-bot-ref">${svg("refresh", true)}Refresh</button>
          </div>
          ${Array.isArray(rows) && rows.length ? rows.map((r) => `
            <div class="os62-row">
              <div class="os62-row-info"><div class="os62-row-name">${esc(r.subject || r.name || "")}</div><div class="os62-row-meta">${r.chapters ? `${r.chapters} chapters` : ""}</div></div>
              <span class="os62-pill info">${Number(r.count || r.total || 0).toLocaleString("en-IN")} Qs</span>
            </div>
          `).join("") : `<div class="os62-sub">${lb && lb.summary_text ? esc(lb.summary_text) : "Click Refresh to load live question bank breakdown."}</div>`}
        </div>
      `;
    } else if (_botSub === "keys") {
      const ak = _apiKeys;
      if (!ak) {
        inner = `<div class="os62-card"><div class="os62-sub">Fetching live Groq / Gemini / Cloudflare key pool...</div></div>`;
      } else {
        const ready = Number(ak.ready_keys ?? ak.active_keys ?? 0);
        const total = Number(ak.total_keys ?? 0);
        const groqN = Number(ak.groq_count ?? 0);
        const gemN = Number(ak.gemini_count ?? 0);
        const cfOk = !!ak.cloudflare_ready;
        const route = ak.route_mode || ak.active_route || ak.route || "Auto";
        const actNow = ak.active_now || "Ready";
        const qSlot = ak.qgen_slot || "Balanced";
        const ovTxt = ak.overview_text || ak.routing_text || ak.text || ak.summary || "";
        inner = `
          <div class="os62-card">
            <div class="os62-card-hdr">
              <div>
                <div class="os62-card-title">${svg("cpu")}AI API Keys &amp; Routing Status</div>
                <div class="os62-card-sub">Route: <b>${esc(route)}</b> · Active: <b>${esc(actNow)}</b></div>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                <button type="button" class="os62-btn sm" id="os62-ak-test">Test Keys</button>
                <button type="button" class="os62-btn sm" id="os62-ak-cd">Clear Cooldowns</button>
                <button type="button" class="os62-btn sm pri" id="os62-ak-cyc">Cycle Route</button>
              </div>
            </div>
            <div class="os62-kpi-grid">
              <div class="os62-kpi"><div class="os62-kpi-lbl">Ready Pool</div><div class="os62-kpi-val" style="color:#10b981">${ready} / ${total}</div><div class="os62-kpi-sub">Live active keys</div></div>
              <div class="os62-kpi"><div class="os62-kpi-lbl">Groq Keys</div><div class="os62-kpi-val" style="color:#3b82f6">${groqN}</div><div class="os62-kpi-sub">TPD Used: ${Number(ak.groq_tpd_pct || 0)}%</div></div>
              <div class="os62-kpi"><div class="os62-kpi-lbl">Gemini Keys</div><div class="os62-kpi-val" style="color:#8b5cf6">${gemN}</div><div class="os62-kpi-sub">RPD Used: ${Number(ak.gemini_rpd_pct || 0)}%</div></div>
              <div class="os62-kpi"><div class="os62-kpi-lbl">Cloudflare AI</div><div class="os62-kpi-val" style="color:${cfOk ? "#10b981" : "var(--muted)"}">${cfOk ? "READY" : "OFF"}</div><div class="os62-kpi-sub">Q-Gen: ${esc(qSlot)}</div></div>
            </div>
            ${ovTxt ? `
              <details style="border:1px solid var(--border);border-radius:12px;padding:10px 12px;background:var(--card-2)">
                <summary style="cursor:pointer;font-size:12.5px;font-weight:700;color:var(--muted)">Detailed Pool Telemetry</summary>
                <pre style="margin:8px 0 0;white-space:pre-wrap;font-size:12px;line-height:1.5;color:var(--text)">${esc(ovTxt)}</pre>
              </details>` : ""}
          </div>
        `;
      }
    } else if (_botSub === "audit") {
      const qa = _qAudit;
      if (!qa) {
        inner = `<div class="os62-card"><div class="os62-sub">Loading Question Bank Quality Audit...</div></div>`;
      } else {
        const ac = qa.ai_cache || {};
        const hg = qa.hygiene || {};
        const nat = qa.native || {};
        const st = nat.stats || {};
        const subMap = st.subjects || qa.subjects || {};
        const recent = (qa.recent_ai || []).slice(0, 10);
        inner = `
          <div class="os62-card">
            <div class="os62-card-hdr">
              <div>
                <div class="os62-card-title">${svg("shield")}Question Bank Quality Audit</div>
                <div class="os62-card-sub">Live Bank: <b>${Number(qa.total_questions || st.bank_total || 0).toLocaleString("en-IN")}</b> Qs · Engine: <b>${st.running ? "Running" : "Ready"}</b></div>
              </div>
              <div style="display:flex;gap:7px">
                <button type="button" class="os62-btn sm" id="os62-qa-reset">Re-Audit Rejected</button>
                <button type="button" class="os62-btn sm pri" id="os62-qa-run">Run Live Audit</button>
              </div>
            </div>
            <div class="os62-kpi-grid">
              <div class="os62-kpi"><div class="os62-kpi-lbl">Verified</div><div class="os62-kpi-val" style="color:#10b981">${Number(st.verified || ac.verified || 0).toLocaleString("en-IN")}</div><div class="os62-kpi-sub">AI Checked OK</div></div>
              <div class="os62-kpi"><div class="os62-kpi-lbl">Auto-Healed</div><div class="os62-kpi-val" style="color:#f59e0b">${Number(st.healed || ac.healed || 0)}</div><div class="os62-kpi-sub">Keys / Text fixed</div></div>
              <div class="os62-kpi"><div class="os62-kpi-lbl">Quarantined</div><div class="os62-kpi-val" style="color:#ef4444">${Number(st.quarantined || ac.rejected || 0)}</div><div class="os62-kpi-sub">Blocked bad Qs</div></div>
              <div class="os62-kpi"><div class="os62-kpi-lbl">Hygiene Flags</div><div class="os62-kpi-val">${Number(hg.duplicate_stems || 0)}</div><div class="os62-kpi-sub">Dupes · ${Number(hg.missing_explanation || 0)} no-exp</div></div>
            </div>
            ${Object.keys(subMap).length ? `
              <div style="display:flex;flex-direction:column;gap:6px">
                <div class="os62-lbl">Subject Distribution</div>
                <div class="os62-grid-2">
                  ${Object.entries(subMap).map(([sn, sc]) => `
                    <div class="os62-row" style="padding:9px 12px">
                      <div class="os62-row-name">${esc(sn)}</div>
                      <span class="os62-pill info">${Number(sc || 0).toLocaleString("en-IN")} Qs</span>
                    </div>
                  `).join("")}
                </div>
              </div>` : ""}
            ${recent.length ? `
              <div style="display:flex;flex-direction:column;gap:6px">
                <div class="os62-lbl">Latest AI Audit Checks</div>
                ${recent.map((r) => `
                  <div class="os62-row" style="padding:9px 12px">
                    <div class="os62-row-info">
                      <div class="os62-row-name">Q#${r.question_id} · Opt ${esc(r.verified_option || "—")}</div>
                      <div class="os62-row-meta">${esc(r.reason || "")}</div>
                    </div>
                    <span class="os62-pill ${r.status === "verified" ? "ok" : (r.status === "healed" ? "warn" : "bad")}">${esc(String(r.status || "").toUpperCase())}</span>
                  </div>
                `).join("")}
              </div>` : ""}
          </div>
        `;
      }
    } else {
      const aq = _autoQuiz;
      const cfg = (aq && (aq.config || aq)) || {};
      const groupsObj = cfg.groups || {};
      const activeId = String(cfg.active_group_id || "");
      const activeGrp = (activeId && groupsObj[activeId]) || cfg.active_group || cfg;
      const grpEntries = Object.entries(groupsObj);
      inner = `
        <div class="os62-card">
          <div class="os62-card-hdr">
            <div>
              <div class="os62-card-title">${svg("bulb")}Group AutoQuiz Scheduler</div>
              <div class="os62-card-sub">Global status: <b>${cfg.enabled ? "RUNNING" : "PAUSED"}</b> · Active Group: <b>${esc(activeGrp.title || activeId || "None")}</b></div>
            </div>
            <div style="display:flex;gap:7px">
              <button type="button" class="os62-btn sm pri" id="os62-aq-tog">${cfg.enabled ? "Pause AutoQuiz" : "Enable AutoQuiz"}</button>
              <button type="button" class="os62-btn sm" id="os62-aq-now">Send 1 Now</button>
            </div>
          </div>
          <div class="os62-kpi-grid">
            <div class="os62-kpi"><div class="os62-kpi-lbl">Daily Time</div><div class="os62-kpi-val" style="font-size:20px">${esc(activeGrp.time_ist || cfg.time_ist || "—")}</div><div class="os62-kpi-sub">Asia/Kolkata (IST)</div></div>
            <div class="os62-kpi"><div class="os62-kpi-lbl">Questions / Day</div><div class="os62-kpi-val">${Number(activeGrp.question_count || cfg.question_count || 0)}</div><div class="os62-kpi-sub">${Number(activeGrp.seconds_per_question || cfg.seconds_per_question || 60)}s per Q</div></div>
            <div class="os62-kpi"><div class="os62-kpi-lbl">Topic Thread</div><div class="os62-kpi-val" style="font-size:18px">#${esc(activeGrp.thread_id || cfg.thread_id || "Main")}</div><div class="os62-kpi-sub">Mode: ${esc(activeGrp.mode || cfg.mode || "daily")}</div></div>
            <div class="os62-kpi"><div class="os62-kpi-lbl">Groups Linked</div><div class="os62-kpi-val">${grpEntries.length || 1}</div><div class="os62-kpi-sub">${esc((activeGrp.days || cfg.days || []).join(", ") || "Daily")}</div></div>
          </div>
          ${grpEntries.length ? `
            <div style="display:flex;flex-direction:column;gap:7px">
              <div class="os62-lbl">Configured Telegram Groups</div>
              ${grpEntries.map(([gid, g]) => `
                <div class="os62-row">
                  <div class="os62-row-info">
                    <div class="os62-row-name">${esc(g.title || gid)}</div>
                    <div class="os62-row-meta">ID ${esc(gid)} · Thread #${esc(g.thread_id || 0)} · ${esc(g.time_ist || "—")} IST · ${g.question_count || 0} Qs</div>
                  </div>
                  <span class="os62-pill ${g.enabled ? "ok" : "warn"}">${g.enabled ? "ACTIVE" : "PAUSED"}</span>
                </div>
              `).join("")}
            </div>` : ""}
        </div>
      `;
    }

    return `
      <div class="os62-subtabs">
        ${subs.map(([k, lbl]) => `<button type="button" class="os62-chip ${_botSub === k ? "active" : ""}" data-os-bsub="${k}">${lbl}</button>`).join("")}
      </div>
      ${inner}
    `;
  }

  function renderUsersPricingWorkspace() {
    const users = (_ov && _ov.users) || [];
    const ps = (_ov && _ov.payment_settings) || {};
    const reqs = (_ov && _ov.payment_requests) || [];
    const coupons = (_ov && _ov.coupons) || [];

    let inner = "";
    if (_userSub === "members") {
      const ql = _uSearch.trim().toLowerCase();
      const list = users.filter((u) => {
        const hasP = !!u.has_pass;
        const isLk = !!u.is_blocked;
        if (_uFilter === "pass" && !hasP) return false;
        if (_uFilter === "free" && hasP) return false;
        if (_uFilter === "locked" && !isLk) return false;
        if (ql && !(String(u.first_name || "") + " " + String(u.username || "") + " " + String(u.user_id || "")).toLowerCase().includes(ql)) return false;
        return true;
      });
      inner = `
        <div class="os62-card">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <input class="os62-inp" style="flex:1;min-width:180px" id="os62-u-q" placeholder="Search name, @username or user ID..." value="${esc(_uSearch)}" />
            <div style="display:flex;gap:5px;flex-wrap:wrap">
              ${[["all","All"],["pass","Pass"],["free","Free"],["locked","Locked"]].map(([k,l]) =>
                `<button type="button" class="os62-chip ${_uFilter === k ? "active" : ""}" data-os-uf="${k}" style="padding:6px 11px;font-size:12px">${l}</button>`
              ).join("")}
            </div>
          </div>
          <div style="font-size:12px;font-weight:700;color:var(--muted)">Showing ${list.length} of ${users.length} members</div>
          <div style="display:flex;flex-direction:column;gap:8px;max-height:540px;overflow-y:auto">
            ${list.slice(0, 60).map((u) => `
              <div class="os62-row">
                <div style="display:flex;align-items:center;gap:10px;min-width:0;flex:1 1 200px">
                  <div class="os62-u-av">${u.avatar_url ? `<img data-el-avatar="${esc(u.avatar_url)}" alt="" />` : esc((u.first_name || "S")[0])}</div>
                  <div class="os62-row-info">
                    <div class="os62-row-name">${esc(u.first_name || "Scholar")}</div>
                    <div class="os62-row-meta">ID ${u.user_id}${u.username ? ` · @${esc(u.username)}` : ""} · ${u.answered_count || 0} Q (${u.accuracy_pct || 0}%)</div>
                  </div>
                </div>
                <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;flex-shrink:0">
                  <span class="os62-pill ${u.has_pass ? "ok" : "info"}">${u.has_pass ? "PASS" : "FREE"}</span>
                  <button type="button" class="os62-btn sm" data-os-uinsp="${u.user_id}">Inspect</button>
                  <button type="button" class="os62-btn sm ${u.has_pass ? "" : "pri"}" data-os-upass="${u.user_id}" data-os-has="${u.has_pass ? "1" : "0"}">${u.has_pass ? "Revoke Pass" : "+30d Pass"}</button>
                  <button type="button" class="os62-btn sm ${u.is_blocked ? "pri" : "danger"}" data-os-ublk="${u.user_id}" data-os-blk="${u.is_blocked ? "1" : "0"}">${u.is_blocked ? "Unblock" : "Block"}</button>
                </div>
              </div>
            `).join("")}
          </div>
        </div>
      `;
    } else if (_userSub === "pricing") {
      const pendReqs = reqs.filter((r) => r.status === "pending");
      const apCfg = (_apCfg && (_apCfg.config || _apCfg)) || {};
      const apOrders = (_apOrders && (_apOrders.orders || [])) || [];
      inner = `
        ${pendReqs.length ? `
          <div class="os62-card danger-ring">
            <div class="os62-card-title">Pending Manual UPI Approvals (${pendReqs.length})</div>
            ${pendReqs.map((r) => `
              <div class="os62-row">
                <div class="os62-row-info">
                  <div class="os62-row-name">#${r.id} · ${esc(r.user_name || r.user_id)} · ₹${r.amount_inr || 0}</div>
                  <div class="os62-row-meta">${esc(r.target_label || r.target_id)} · UTR: <code>${esc(r.utr || "—")}</code></div>
                </div>
                <div style="display:flex;gap:6px">
                  <button type="button" class="os62-btn sm pri" data-os-pact="${r.id}:approve">Approve</button>
                  <button type="button" class="os62-btn sm danger" data-os-pact="${r.id}:reject">Reject</button>
                </div>
              </div>
            `).join("")}
          </div>
        ` : ""}

        <div class="os62-card">
          <div class="os62-card-title">Scholar Pass &amp; UPI Pricing</div>
          <div class="os62-grid-2">
            <div class="os62-field"><label class="os62-lbl">1-Month Pass (₹ INR)</label><input class="os62-inp" type="number" id="os62-p1-inr" value="${ps.pass_price_inr ?? 79}" /></div>
            <div class="os62-field"><label class="os62-lbl">1-Month Pass (Stars)</label><input class="os62-inp" type="number" id="os62-p1-st" value="${ps.pass_price_stars ?? 40}" /></div>
            <div class="os62-field"><label class="os62-lbl">3-Month Pass (₹ INR)</label><input class="os62-inp" type="number" id="os62-p3-inr" value="${ps.pass_3m_inr ?? 199}" /></div>
            <div class="os62-field"><label class="os62-lbl">6-Month Pass (₹ INR)</label><input class="os62-inp" type="number" id="os62-p6-inr" value="${ps.pass_6m_inr ?? 349}" /></div>
            <div class="os62-field"><label class="os62-lbl">1-Year Pass (₹ INR)</label><input class="os62-inp" type="number" id="os62-p12-inr" value="${ps.pass_1y_inr ?? 599}" /></div>
            <div class="os62-field"><label class="os62-lbl">UPI ID</label><input class="os62-inp" id="os62-upi-id" value="${esc(ps.upi_id || "")}" placeholder="merchant@upi" /></div>
          </div>
          <div><button type="button" class="os62-btn pri" id="os62-save-pay">Save Pricing &amp; UPI</button></div>
        </div>

        <div class="os62-card">
          <div class="os62-card-hdr">
            <div><div class="os62-card-title">Zero-UTR Dynamic QR AutoPay</div><div class="os62-card-sub">${apOrders.length} recent AutoPay order(s)</div></div>
            <span class="os62-pill ${apCfg.enabled ? "ok" : "warn"}">${apCfg.enabled ? "ACTIVE" : "MANUAL"}</span>
          </div>
          ${apOrders.slice(0, 8).map((o) => `
            <div class="os62-row">
              <div class="os62-row-info">
                <div class="os62-row-name">${esc(o.order_id)} · User ${o.user_id} · ₹${o.payable_amount_inr || o.amount_inr}</div>
                <div class="os62-row-meta">${esc(o.target_label || o.target_id)} · ${esc(String(o.created_at || "").slice(0, 16))}</div>
              </div>
              <div style="display:flex;gap:6px;align-items:center">
                <span class="os62-pill ${o.status === "approved" ? "ok" : "warn"}">${esc(String(o.status || "").toUpperCase())}</span>
                ${o.status !== "approved" ? `<button type="button" class="os62-btn sm pri" data-os-apapp="${esc(o.order_id)}">Approve</button>` : `<button type="button" class="os62-btn sm danger" data-os-aprev="${esc(o.order_id)}">Revoke</button>`}
              </div>
            </div>
          `).join("") || `<div class="os62-sub">No dynamic QR orders yet.</div>`}
        </div>
      `;
    } else {
      inner = `
        <div class="os62-card">
          <div class="os62-card-hdr">
            <div><div class="os62-card-title">Create Private Coupon Code</div><div class="os62-card-sub">Every field clearly labeled — members redeem from Profile or Pass modal.</div></div>
          </div>
          <div class="os62-grid-2">
            <div class="os62-field"><label class="os62-lbl">Coupon Code *</label><input class="os62-inp" id="os62-cp-code" placeholder="e.g. SCHOLAR30" /></div>
            <div class="os62-field">
              <label class="os62-lbl">Reward Type</label>
              <select class="os62-sel" id="os62-cp-type">
                <option value="pass">Scholar Pass (Days)</option>
                <option value="points">Bonus Points</option>
              </select>
            </div>
            <div class="os62-field"><label class="os62-lbl">Validity Days (for Pass)</label><input class="os62-inp" type="number" id="os62-cp-days" value="30" min="1" /></div>
            <div class="os62-field"><label class="os62-lbl">Max Total Uses</label><input class="os62-inp" type="number" id="os62-cp-max" value="50" min="1" /></div>
          </div>
          <div class="os62-field"><label class="os62-lbl">Internal Note (Optional)</label><input class="os62-inp" id="os62-cp-note" placeholder="e.g. Top 10 All-Day Quiz Winners" /></div>
          <div><button type="button" class="os62-btn pri" id="os62-cp-create">Create Coupon</button></div>
        </div>

        <div class="os62-card">
          <div class="os62-card-title">Existing Coupons (${coupons.length})</div>
          ${coupons.length ? coupons.map((c) => `
            <div class="os62-row">
              <div class="os62-row-info">
                <div class="os62-row-name"><code>${esc(c.code)}</code> · ${c.reward_type === "pass" ? `${c.pass_days}d Pass` : `${c.reward_value} Pts`}</div>
                <div class="os62-row-meta">Used ${c.used_count || 0} / ${c.max_uses || 50}${c.note ? ` · ${esc(c.note)}` : ""}</div>
              </div>
              <div style="display:flex;gap:6px">
                <button type="button" class="os62-sw ${c.active ? "on" : "off"}" data-os-cptog="${esc(c.code)}">${c.active ? "ACTIVE" : "OFF"}</button>
                <button type="button" class="os62-btn sm danger" data-os-cpdel="${esc(c.code)}">${svg("trash", true)}</button>
              </div>
            </div>
          `).join("") : `<div class="os62-sub">No coupon codes created yet.</div>`}
        </div>
      `;
    }

    return `
      <div class="os62-subtabs">
        <button type="button" class="os62-chip ${_userSub === "members" ? "active" : ""}" data-os-usub="members">Members (${users.length})</button>
        <button type="button" class="os62-chip ${_userSub === "pricing" ? "active" : ""}" data-os-usub="pricing">Pricing &amp; AutoPay</button>
        <button type="button" class="os62-chip ${_userSub === "coupons" ? "active" : ""}" data-os-usub="coupons">Coupons (${coupons.length})</button>
      </div>
      ${inner}
    `;
  }

  function renderContentWorkspace() {
    const store = (_ov && _ov.store) || [];
    const avatars = (_ov && _ov.avatars) || [];
    const tests = (_cbtTests && (_cbtTests.tests || _cbtTests.items)) || (_ov && _ov.tests) || [];

    let inner = "";
    if (_contSub === "tests") {
      inner = `
        <div class="os62-card">
          <div class="os62-card-hdr">
            <div>
              <div class="os62-card-title">${svg("layers")}Unified Mock Tests Manager (${tests.length})</div>
              <div class="os62-card-sub">Set Free, Pass Only, Paid (₹), or Locked per test — or delete any test cleanly.</div>
            </div>
          </div>
          <div style="display:flex;flex-direction:column;gap:9px;max-height:520px;overflow-y:auto">
            ${tests.map((t) => {
              const tid = String(t.id || t.test_id);
              const locked = !!t.is_locked;
              const inr = Number(t.price_inr || 0);
              const stars = Number(t.price_stars || 0);
              const allowPass = !!t.allow_pass;
              const mode = !locked ? "free" : (inr > 0 || stars > 0 ? "paid" : (allowPass ? "pass" : "off"));
              const armed = _armedDelTestId === tid;
              const modeDesc = mode === "free" ? "Open free for all members"
                : (mode === "pass" ? "Opens ONLY for active Scholar Pass holders"
                : (mode === "paid" ? `Opens after ₹${inr} payment${allowPass ? " (or Scholar Pass)" : " (Strict Paid)"}`
                : "Locked — hidden/closed for members (Owner preview only)"));
              return `
                <div class="os62-row" style="flex-direction:column;align-items:stretch;gap:9px">
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap">
                    <div class="os62-row-info">
                      <div class="os62-row-name">${esc(t.title || tid)}</div>
                      <div class="os62-row-meta">${t.total_questions || 180} Q · ${t.duration_minutes || 180}m · ${esc(modeDesc)}</div>
                    </div>
                    <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                      <div class="os62-seg4">
                        <button type="button" class="os62-seg4-btn free ${mode === "free" ? "active" : ""}" data-os-tmode="${esc(tid)}" data-os-tm="free">Free</button>
                        <button type="button" class="os62-seg4-btn pass ${mode === "pass" ? "active" : ""}" data-os-tmode="${esc(tid)}" data-os-tm="pass">Pass Only</button>
                        <button type="button" class="os62-seg4-btn paid ${mode === "paid" ? "active" : ""}" data-os-tmode="${esc(tid)}" data-os-tm="paid" data-os-inr="${inr || 49}">Paid ₹</button>
                        <button type="button" class="os62-seg4-btn off ${mode === "off" ? "active" : ""}" data-os-tmode="${esc(tid)}" data-os-tm="off">Locked</button>
                      </div>
                      <button type="button" class="os62-btn sm danger" data-os-tdel="${esc(tid)}" title="Delete test">${svg("trash", true)}${armed ? "Confirm?" : "Delete"}</button>
                    </div>
                  </div>
                  ${mode === "paid" ? `
                    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding-top:6px;border-top:1px solid var(--border)">
                      <span class="os62-lbl">Price ₹:</span>
                      <input class="os62-inp" type="number" min="1" style="width:86px;padding:5px 9px;font-size:12.5px" id="os62-tinr-${esc(tid)}" value="${inr || 49}" />
                      <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;font-weight:700;color:var(--muted);cursor:pointer">
                        <input type="checkbox" id="os62-tap-${esc(tid)}" ${allowPass ? "checked" : ""} /> Also allow Scholar Pass
                      </label>
                      <button type="button" class="os62-btn sm pri" data-os-tsave="${esc(tid)}">Save Price</button>
                    </div>
                  ` : ""}
                </div>
              `;
            }).join("")}
          </div>
        </div>

        <details class="os62-card" style="cursor:pointer">
          <summary style="font-size:14.5px;font-weight:800;color:var(--text)">+ Create Mock Test From Syllabus PDF (AI Auto-Builder)</summary>
          <form id="os62-syl-form" style="display:flex;flex-direction:column;gap:11px;margin-top:12px">
            <div class="os62-grid-2">
              <div class="os62-field"><label class="os62-lbl">Test Title</label><input class="os62-inp" id="os62-sf-title" placeholder="e.g. Yakeen NEET-6 Part Test" required /></div>
              <div class="os62-field"><label class="os62-lbl">Syllabus PDF / Image</label><input class="os62-inp" type="file" id="os62-sf-file" accept=".pdf,image/*" required /></div>
            </div>
            <div><button type="submit" class="os62-btn pri" id="os62-sf-go">${svg("upload", true)}Parse Syllabus &amp; Build Test</button></div>
          </form>
        </details>
      `;
    } else if (_contSub === "pdfs") {
      inner = `
        <div class="os62-card">
          <div class="os62-card-title">${svg("upload")}Upload PDF to Study Store</div>
          <form id="os62-pdf-form" style="display:flex;flex-direction:column;gap:11px">
            <div class="os62-grid-2">
              <div class="os62-field"><label class="os62-lbl">Book / PDF Title *</label><input class="os62-inp" id="os62-pf-title" placeholder="e.g. Organic Chemistry Rapid Notes" required /></div>
              <div class="os62-field"><label class="os62-lbl">Subject</label><input class="os62-inp" id="os62-pf-sub" value="NEET Mix" /></div>
              <div class="os62-field"><label class="os62-lbl">Price (₹ INR, 0 = Free)</label><input class="os62-inp" type="number" id="os62-pf-inr" value="0" min="0" /></div>
              <div class="os62-field"><label class="os62-lbl">Select .PDF File *</label><input class="os62-inp" type="file" id="os62-pf-file" accept=".pdf" required /></div>
            </div>
            <div><button type="submit" class="os62-btn pri" id="os62-pf-go">Upload &amp; Publish PDF</button></div>
          </form>
        </div>

        <div class="os62-card">
          <div class="os62-card-title">Live Store PDFs (${store.length})</div>
          ${store.length ? store.map((p) => `
            <div class="os62-row">
              <div class="os62-row-info">
                <div class="os62-row-name">${esc(p.title)}</div>
                <div class="os62-row-meta">${esc(p.subject || "General")} · ${p.is_free || !p.price_inr ? "Free" : `₹${p.price_inr}`} · ${esc(p.size_label || "")}</div>
              </div>
              <button type="button" class="os62-sw ${p.is_locked ? "off" : "on"}" data-os-pdflk="${esc(p.id)}" data-os-lk="${p.is_locked ? "1" : "0"}">${p.is_locked ? "LOCKED" : "LIVE"}</button>
            </div>
          `).join("") : `<div class="os62-sub">Store currently has 0 PDFs. Upload one above to publish immediately.</div>`}
        </div>
      `;
    } else {
      inner = `
        <div class="os62-card">
          <div class="os62-card-title">Preset Avatars Pricing (${avatars.length})</div>
          <div class="os62-grid-2">
            ${avatars.map((a) => `
              <div class="os62-row">
                <div style="display:flex;align-items:center;gap:10px;min-width:0;flex:1">
                  <div class="os62-u-av"><img src="${esc(a.url)}" alt="" /></div>
                  <div class="os62-row-info"><div class="os62-row-name">${esc(a.name || a.id)}</div><div class="os62-row-meta">${a.price_inr ? `₹${a.price_inr} · ${a.price_stars}★` : "Free"}</div></div>
                </div>
                <div style="display:flex;gap:5px;align-items:center">
                  <input class="os62-inp" type="number" style="width:62px;padding:5px 7px;font-size:12px" id="os62-av-inr-${esc(a.id)}" value="${a.price_inr || 0}" title="INR" />
                  <input class="os62-inp" type="number" style="width:62px;padding:5px 7px;font-size:12px" id="os62-av-st-${esc(a.id)}" value="${a.price_stars || 0}" title="Stars" />
                  <button type="button" class="os62-btn sm pri" data-os-avsave="${esc(a.id)}">Save</button>
                </div>
              </div>
            `).join("")}
          </div>
        </div>
      `;
    }

    return `
      <div class="os62-subtabs">
        <button type="button" class="os62-chip ${_contSub === "tests" ? "active" : ""}" data-os-csub="tests">Mock Tests (${tests.length})</button>
        <button type="button" class="os62-chip ${_contSub === "pdfs" ? "active" : ""}" data-os-csub="pdfs">PDF Store (${store.length})</button>
        <button type="button" class="os62-chip ${_contSub === "avatars" ? "active" : ""}" data-os-csub="avatars">Avatars (${avatars.length})</button>
      </div>
      ${inner}
    `;
  }

  function renderQotdWorkspace() {
    const info = _qotdAdmin || {};
    const cur = info.qotd || info.current || null;
    const subs = info.subjects || ["Physics", "Physical Chemistry", "Organic Chemistry", "Inorganic Chemistry", "Botany", "Zoology"];

    return `
      <div class="os62-card">
        <div class="os62-card-hdr">
          <div>
            <div class="os62-card-title">${svg("bulb")}Today's Live QOTD (${esc(info.today || "")})</div>
            <div class="os62-card-sub">${Number(info.today_attempts || 0)} scholar attempt(s) today · Answering window 9 AM – 9 PM IST</div>
          </div>
          <div style="display:flex;gap:7px">
            <button type="button" class="os62-btn sm" id="os62-q-aipick">AI Auto-Pick</button>
            ${cur && cur.is_override ? `<button type="button" class="os62-btn sm danger" id="os62-q-reset">Revert Auto</button>` : ""}
          </div>
        </div>
        ${cur ? `
          <div style="padding:13px 15px;border-radius:14px;background:var(--card-2);border:1px solid var(--border);display:flex;flex-direction:column;gap:8px">
            <div style="font-size:12px;font-weight:700;color:#2563eb">${esc(cur.subject)} · ${esc(cur.chapter)} · Correct: Option ${esc(cur.correct_option)}</div>
            <div style="font-size:14px;font-weight:600;line-height:1.5">${esc(cur.question_text)}</div>
            <div class="os62-grid-2" style="font-size:12.5px;color:var(--muted)">
              <div><b>A)</b> ${esc(cur.option_a)}</div><div><b>B)</b> ${esc(cur.option_b)}</div>
              <div><b>C)</b> ${esc(cur.option_c)}</div><div><b>D)</b> ${esc(cur.option_d)}</div>
            </div>
          </div>
        ` : `<div class="os62-sub">Loading today's QOTD...</div>`}
      </div>

      <div class="os62-card">
        <div class="os62-card-title">Pick From Question Bank</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <select class="os62-sel" id="os62-qs-sub" style="width:auto;min-width:150px">
            <option value="All">All Subjects</option>
            ${subs.map((s) => `<option value="${esc(s)}" ${s === _qotdSub ? "selected" : ""}>${esc(s)}</option>`).join("")}
          </select>
          <input class="os62-inp" style="flex:1;min-width:160px" id="os62-qs-q" value="${esc(_qotdQ)}" placeholder="Search chapter or keyword..." />
          <button type="button" class="os62-btn pri" id="os62-qs-go">Search</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:8px;max-height:360px;overflow-y:auto">
          ${_qotdSearch.map((q) => `
            <div class="os62-row">
              <div class="os62-row-info">
                <div class="os62-row-name">#${q.id} · ${esc(q.subject)} · ${esc(q.chapter)} (Ans: ${esc(q.correct_option)})</div>
                <div class="os62-row-meta">${esc(q.question_text)}</div>
              </div>
              <button type="button" class="os62-btn sm pri" data-os-qset="${q.id}">Set QOTD</button>
            </div>
          `).join("") || `<div class="os62-sub">Tap Search to pick any question from your bank.</div>`}
        </div>
      </div>

      <details class="os62-card" style="cursor:pointer">
        <summary style="font-size:14.5px;font-weight:800;color:var(--text)">+ Write Custom QOTD Manually</summary>
        <form id="os62-qcustom-form" style="display:flex;flex-direction:column;gap:10px;margin-top:12px">
          <div class="os62-grid-2">
            <div class="os62-field"><label class="os62-lbl">Subject</label><select class="os62-sel" id="os62-qc-sub">${subs.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("")}</select></div>
            <div class="os62-field"><label class="os62-lbl">Chapter</label><input class="os62-inp" id="os62-qc-ch" placeholder="e.g. Human Reproduction" required /></div>
          </div>
          <div class="os62-field"><label class="os62-lbl">Question Stem</label><textarea class="os62-ta" id="os62-qc-stem" required></textarea></div>
          <div class="os62-grid-2">
            <input class="os62-inp" id="os62-qc-a" placeholder="Option A" required />
            <input class="os62-inp" id="os62-qc-b" placeholder="Option B" required />
            <input class="os62-inp" id="os62-qc-c" placeholder="Option C" required />
            <input class="os62-inp" id="os62-qc-d" placeholder="Option D" required />
          </div>
          <div class="os62-grid-2">
            <div class="os62-field"><label class="os62-lbl">Correct Option</label><select class="os62-sel" id="os62-qc-cor"><option value="A">A</option><option value="B">B</option><option value="C">C</option><option value="D">D</option></select></div>
            <div class="os62-field"><label class="os62-lbl">Explanation</label><input class="os62-inp" id="os62-qc-exp" placeholder="Concise NCERT explanation..." /></div>
          </div>
          <div><button type="submit" class="os62-btn pri">Publish Custom QOTD</button></div>
        </form>
      </details>
    `;
  }

  function paint() {
    if (!_open) return;
    const root = ensureRoot();
    if (!_ov) return;

    const cnt = _ov.counts || {};
    const escCnt = Number((_supTickets && _supTickets.escalated_count) || 0);
    const navItems = [
      ["overview", "dash", "Overview", escCnt > 0 ? String(escCnt) : ""],
      ["locks", "lock", "Access & Locks", ""],
      ["bot", "cpu", "Bot & AI", ""],
      ["users", "users", "Users & Pay", cnt.pending_payments > 0 ? String(cnt.pending_payments) : ""],
      ["content", "layers", "Tests & Store", ""],
      ["qotd", "bulb", "QOTD", ""],
    ];

    let body = "";
    if (_ws === "overview") body = renderOverview();
    else if (_ws === "locks") body = renderLocks();
    else if (_ws === "bot") body = renderBotWorkspace();
    else if (_ws === "users") body = renderUsersPricingWorkspace();
    else if (_ws === "content") body = renderContentWorkspace();
    else if (_ws === "qotd") body = renderQotdWorkspace();

    root.innerHTML = `
      <div class="os62-head">
        <div>
          <h1 class="os62-title">Owner Studio</h1>
          <div class="os62-sub">Unified live control center · Zero duplicates · Synced to SQLite &amp; Cloud Vault</div>
        </div>
        <div class="os62-head-acts">
          <button type="button" class="os62-btn sm" id="os62-ref-all">${svg("refresh", true)}Refresh</button>
        </div>
      </div>

      <div class="os62-nav">
        ${navItems.map(([k, ic, lbl, badge]) => `
          <button type="button" class="os62-nav-btn ${_ws === k ? "active" : ""}" data-os-ws="${k}">
            ${svg(ic, true)}<span>${lbl}</span>${badge ? `<span class="os62-nav-badge">${badge}</span>` : ""}
          </button>
        `).join("")}
      </div>

      ${body}
    `;

    bindEvents(root);
  }

  // v64.0 FULL 360° MEMBER INSPECTOR DOSSIER (Profile + Pass + Lock/PW + All KPIs + Timeline + Subjects + Mocks + Purchases + Controls!)
  async function openUserInspector(uid) {
    let bg = $("os62-modal-bg");
    if (!bg) {
      bg = document.createElement("div");
      bg.id = "os62-modal-bg";
      bg.addEventListener("click", (e) => { if (e.target === bg) bg.classList.add("hidden"); });
      document.body.appendChild(bg);
    }
    bg.classList.remove("hidden");

    let rng = "30d";
    let tab = "timeline"; // timeline | subjects | orders | controls
    let tlCat = "all";    // all | practice | mock | store | security
    let dossier = null;

    async function loadAndDraw() {
      bg.innerHTML = `<div class="os62-modal wide"><div class="os64-m-head"><b>Loading Member Dossier #${esc(uid)}...</b><button type="button" class="os62-btn sm" id="os64-m-x">${svg("close", true)}</button></div><div class="os64-m-body"><div class="loader-wrap"><div class="spinner"></div></div></div></div>`;
      $("os64-m-x").onclick = () => bg.classList.add("hidden");
      try {
        dossier = await api(`/api/owner/member_audit/${uid}?range=${encodeURIComponent(rng)}&category=${encodeURIComponent(tlCat)}`);
      } catch (_) {
        try {
          dossier = await api(`/api/owner/user/${uid}`);
        } catch (err) {
          bg.innerHTML = `<div class="os62-modal"><div>${esc(err.message)}</div></div>`;
          return;
        }
      }
      paintDossier();
    }

    function paintDossier() {
      const d = dossier || {};
      const u = d.user || {};
      const st = d.stats || {};
      const lk = d.lock || {};
      const subs = d.subjects || [];
      const tl = d.timeline || [];
      const purchases = d.purchases || [];
      const attempts = d.attempts || [];

      let tabBody = "";
      if (tab === "timeline") {
        tabBody = `
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${[["all","All"],["practice","Practice"],["mock","Mocks"],["store","Store / PDF"],["security","Security / Login"]].map(([k, l]) =>
              `<button type="button" class="os62-chip ${tlCat === k ? "active" : ""}" data-os64-cat="${k}" style="padding:5px 10px;font-size:11.5px">${l}</button>`
            ).join("")}
          </div>
          <div style="display:flex;flex-direction:column;gap:7px;max-height:320px;overflow-y:auto">
            ${tl.length ? tl.map((ev) => `
              <div class="os64-tl-row">
                <div style="min-width:0;flex:1">
                  <div style="font-size:13px;font-weight:700;color:var(--text)">${esc(String(ev.title || ev.action || "Activity").replace(/[\u{1F300}-\u{1FAFF}\uFE0F]/gu, "").trim())}</div>
                  ${ev.details ? `<div style="font-size:11.8px;color:var(--muted);margin-top:2px">${esc(ev.details)}</div>` : ""}
                  <div style="font-size:11px;color:var(--muted);margin-top:3px">${esc(ev.time_label || ev.timestamp || "")}</div>
                </div>
                <span class="os64-tl-cat">${esc(ev.badge || ev.category || "LOG")}</span>
              </div>
            `).join("") : `<div class="os62-sub" style="text-align:center;padding:18px">No activity events in this range / filter.</div>`}
          </div>
        `;
      } else if (tab === "subjects") {
        tabBody = `
          <div class="os62-lbl">Subject-Wise Performance (${esc(rng.toUpperCase())})</div>
          <div style="display:flex;flex-direction:column;gap:8px">
            ${subs.length ? subs.map((s) => {
              const acc = Number(s.accuracy || s.accuracy_pct || 0);
              return `
                <div class="os64-stat">
                  <div style="display:flex;justify-content:space-between;font-size:13px;font-weight:700">
                    <span>${esc(s.subject)}</span>
                    <span>${s.correct || 0}/${s.total || 0} (${acc}%)</span>
                  </div>
                  <div class="os64-sub-bar"><div class="os64-sub-fill" style="width:${Math.max(4, acc)}%"></div></div>
                </div>`;
            }).join("") : `<div class="os62-sub">No subject answer history in this period.</div>`}
          </div>

          <div class="os62-lbl" style="margin-top:6px">Submitted Mock Tests (${attempts.length})</div>
          <div style="display:flex;flex-direction:column;gap:7px">
            ${attempts.length ? attempts.map((a) => `
              <div class="os64-tl-row">
                <div>
                  <div style="font-size:13px;font-weight:700">${esc(a.title || a.test_id)}</div>
                  <div style="font-size:11.5px;color:var(--muted)">Correct: ${a.correct_count || 0} · Wrong: ${a.wrong_count || 0} · ${esc(String(a.created_at || "").slice(0, 16))}</div>
                </div>
                <span class="os62-pill ok">Score ${a.score ?? 0}</span>
              </div>
            `).join("") : `<div class="os62-sub">No submitted mock tests yet.</div>`}
          </div>
        `;
      } else if (tab === "orders") {
        tabBody = `
          <div class="os62-lbl">Unlocked Items &amp; Purchases (${purchases.length})</div>
          <div style="display:flex;flex-direction:column;gap:7px">
            ${purchases.length ? purchases.map((p) => `
              <div class="os64-tl-row">
                <div>
                  <div style="font-size:13px;font-weight:700">${esc(String(p.item_type || "item").toUpperCase())} · ${esc(p.item_id)}</div>
                  <div style="font-size:11.5px;color:var(--muted)">via ${esc(p.method || "—")} · ${esc(String(p.purchased_at || "").slice(0, 16))}</div>
                </div>
                <span class="os62-pill info">${esc(p.amount_label || "Unlocked")}</span>
              </div>
            `).join("") : `<div class="os62-sub">No orders or unlocked items yet.</div>`}
          </div>
        `;
      } else {
        const isBlk = !!(u.is_blocked || u.is_locked);
        tabBody = `
          <div class="os64-stat" style="display:flex;flex-direction:column;gap:10px">
            <div style="font-size:13.5px;font-weight:800">Scholar Pass Access</div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end">
              <div class="os62-field" style="flex:1;min-width:140px"><label class="os62-lbl">Grant Days (0 = Revoke)</label><input class="os62-inp" type="number" id="os64-m-days" value="${u.has_pass ? 30 : 30}" min="0" /></div>
              <button type="button" class="os62-btn pri" id="os64-m-pass">Update Pass</button>
              ${u.has_pass ? `<button type="button" class="os62-btn danger" id="os64-m-rev">Revoke Pass</button>` : ""}
            </div>
          </div>

          <div class="os64-stat" style="display:flex;flex-direction:column;gap:9px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
              <div>
                <div style="font-size:13.5px;font-weight:800">Account Access &amp; App Password Lock</div>
                <div style="font-size:12px;color:var(--muted)">
                  Account: <b>${isBlk ? "BLOCKED" : "ACTIVE"}</b> · App Lock: <b>${lk.enabled ? "ON" : "OFF"}</b>
                  ${lk.recovery_email ? ` · Email: ${esc(lk.recovery_email)}` : ""}
                  ${lk.password_plain ? ` · PW: <code>${esc(lk.password_plain)}</code>` : ""}
                </div>
              </div>
            </div>
            <div style="display:flex;gap:7px;flex-wrap:wrap">
              <button type="button" class="os62-btn sm ${isBlk ? "pri" : "danger"}" id="os64-m-blk">${isBlk ? "Unblock Member" : "Block Member"}</button>
              ${lk.enabled ? `<button type="button" class="os62-btn sm" id="os64-m-lko">Disable App Lock</button>` : ""}
              <input class="os62-inp" id="os64-m-newpw" style="width:155px;padding:6px 9px;font-size:12px" placeholder="New lock password..." />
              <button type="button" class="os62-btn sm pri" id="os64-m-setpw">Set Lock PW</button>
            </div>
          </div>
        `;
      }

      bg.innerHTML = `
        <div class="os62-modal wide">
          <div class="os64-m-head">
            <div style="display:flex;align-items:center;gap:11px;min-width:0">
              <div class="os62-u-av" style="width:44px;height:44px">${u.avatar_url ? `<img data-el-avatar="${esc(u.avatar_url)}" alt="" />` : esc((u.first_name || "S")[0])}</div>
              <div style="min-width:0">
                <div style="font-size:17px;font-weight:800;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(u.first_name || "Scholar")}</div>
                <div style="font-size:12px;color:var(--muted)">ID <code>${u.user_id || uid}</code>${u.username ? ` · @${esc(u.username)}` : ""}${u.linked_gmail ? ` · ${esc(u.linked_gmail)}` : ""}</div>
              </div>
            </div>
            <div style="display:flex;align-items:center;gap:6px;flex-shrink:0">
              <span class="os62-pill ${u.has_pass ? "ok" : "info"}">${u.has_pass ? `PASS${u.pass_expires_at ? ` · ${esc(String(u.pass_expires_at).slice(0,10))}` : ""}` : "FREE"}</span>
              <button type="button" class="os62-btn sm" id="os64-m-x">${svg("close", true)}</button>
            </div>
          </div>

          <div class="os64-m-body">
            <!-- Timeframe Switcher -->
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <div class="os62-lbl">Member Performance &amp; Audit Dossier</div>
              <div style="display:flex;gap:5px">
                ${[["7d","7 Days"],["30d","30 Days"],["all","All Time"]].map(([k,l]) =>
                  `<button type="button" class="os62-chip ${rng === k ? "active" : ""}" data-os64-rng="${k}" style="padding:4px 10px;font-size:11.5px">${l}</button>`
                ).join("")}
              </div>
            </div>

            <!-- 8 Live KPIs -->
            <div class="os64-stat-grid">
              <div class="os64-stat"><div class="os64-stat-l">Questions</div><div class="os64-stat-v">${Number(st.answered || 0)}</div></div>
              <div class="os64-stat"><div class="os64-stat-l">Accuracy</div><div class="os64-stat-v" style="color:#10b981">${Number(st.accuracy || 0)}%</div></div>
              <div class="os64-stat"><div class="os64-stat-l">Right / Wrong</div><div class="os64-stat-v" style="font-size:15px">${Number(st.correct || 0)} / ${Number(st.wrong || 0)}</div></div>
              <div class="os64-stat"><div class="os64-stat-l">Active Days</div><div class="os64-stat-v">${Number(st.active_days || u.streak_days || 0)}</div></div>
              <div class="os64-stat"><div class="os64-stat-l">Practice Sets</div><div class="os64-stat-v">${Number(st.practice_sessions || 0)}</div></div>
              <div class="os64-stat"><div class="os64-stat-l">Mock Tests</div><div class="os64-stat-v">${Number(st.mock_tests || attempts.length || 0)}</div></div>
              <div class="os64-stat"><div class="os64-stat-l">QOTD / Flash</div><div class="os64-stat-v" style="font-size:15px">${Number(st.qotd_count || 0)} / ${Number(st.flash_runs || 0)}</div></div>
              <div class="os64-stat"><div class="os64-stat-l">Focus / Orders</div><div class="os64-stat-v" style="font-size:15px">${Number(st.focus_minutes || 0)}m · ${Number(st.orders_count || purchases.length || 0)}</div></div>
            </div>

            <!-- 4 Clean Dossier Tabs -->
            <div class="os62-subtabs">
              ${[["timeline",`Activity Timeline (${tl.length})`],["subjects","Subjects & Mocks"],["orders",`Orders (${purchases.length})`],["controls","Manage Member"]].map(([k,l]) =>
                `<button type="button" class="os62-chip ${tab === k ? "active" : ""}" data-os64-tab="${k}">${l}</button>`
              ).join("")}
            </div>

            ${tabBody}
          </div>
        </div>
      `;

      $("os64-m-x").onclick = () => bg.classList.add("hidden");
      bg.querySelectorAll("[data-os64-rng]").forEach((b) => { b.onclick = () => { rng = b.getAttribute("data-os64-rng"); loadAndDraw(); }; });
      bg.querySelectorAll("[data-os64-tab]").forEach((b) => { b.onclick = () => { tab = b.getAttribute("data-os64-tab"); paintDossier(); }; });
      bg.querySelectorAll("[data-os64-cat]").forEach((b) => { b.onclick = () => { tlCat = b.getAttribute("data-os64-cat"); loadAndDraw(); }; });

      $("os64-m-pass")?.addEventListener("click", async () => {
        const days = Number($("os64-m-days").value || 0);
        try {
          const r = await api("/api/owner/user/pass_days", { method: "POST", body: { user_id: Number(uid), days } });
          toast(r.message || "Pass updated!");
          await loadWorkspaceData(_ws, true);
          loadAndDraw();
          paint();
        } catch (err) { toast(err.message); }
      });
      $("os64-m-rev")?.addEventListener("click", async () => {
        try {
          await api("/api/owner/user/pass_days", { method: "POST", body: { user_id: Number(uid), days: 0 } });
          toast("Pass revoked!");
          await loadWorkspaceData(_ws, true);
          loadAndDraw();
          paint();
        } catch (err) { toast(err.message); }
      });
      $("os64-m-blk")?.addEventListener("click", async () => {
        const isBlk = !!(u.is_blocked || u.is_locked);
        try {
          await api("/api/owner/user", { method: "POST", body: { user_id: Number(uid), is_locked: !isBlk, is_blocked: !isBlk } });
          toast(isBlk ? "Member unblocked!" : "Member blocked!");
          await loadWorkspaceData(_ws, true);
          loadAndDraw();
          paint();
        } catch (err) { toast(err.message); }
      });
      $("os64-m-lko")?.addEventListener("click", async () => {
        try {
          await api("/api/owner/member_lock", { method: "POST", body: { user_id: Number(uid), action: "disable" } });
          toast("App Password Lock disabled!");
          loadAndDraw();
        } catch (err) { toast(err.message); }
      });
      $("os64-m-setpw")?.addEventListener("click", async () => {
        const pw = ($("os64-m-newpw")?.value || "").trim();
        if (pw.length < 4) { toast("Password must be at least 4 characters."); return; }
        try {
          await api("/api/owner/member_lock", { method: "POST", body: { user_id: Number(uid), action: "set_password", new_password: pw } });
          toast("Lock password updated!");
          loadAndDraw();
        } catch (err) { toast(err.message); }
      });
    }

    await loadAndDraw();
  }

  function bindEvents(root) {
    root.querySelectorAll("[data-os-ws]").forEach((b) => {
      b.onclick = async () => {
        _ws = b.getAttribute("data-os-ws") || "overview";
        paint();
        await loadWorkspaceData(_ws, false);
        paint();
      };
    });
    $("os62-ref-all")?.addEventListener("click", async () => {
      _v37Meta = null; _liveBank = null; _apiKeys = null; _qAudit = null; _autoQuiz = null;
      await loadWorkspaceData(_ws, true);
      toast("Synced live data");
      paint();
    });

    $("os62-copy-link")?.addEventListener("click", async () => {
      const u = (_appLink && (_appLink.share_link || _appLink.url || _appLink.link)) || window.location.origin;
      try { await navigator.clipboard.writeText(u); } catch (_) {}
      toast("Mini App link copied!");
    });
    $("os62-edit-link")?.addEventListener("click", () => { _showLinkEdit = !_showLinkEdit; paint(); });
    $("os62-lnk-save")?.addEventListener("click", async () => {
      try {
        await api("/api/owner/app_link", { method: "POST", body: { custom_link: $("os62-lnk-url").value.trim(), share_text: $("os62-lnk-txt").value.trim() } });
        _showLinkEdit = false;
        _appLink = await api("/api/owner/app_link").catch(() => _appLink);
        toast("Link updated!");
        paint();
      } catch (err) { toast(err.message); }
    });
    $("os62-quick-maint")?.addEventListener("click", async () => {
      const next = !(_ov && _ov.settings && _ov.settings.maintenance_mode);
      await api("/api/owner/settings", { method: "POST", body: { maintenance_mode: next } });
      await loadWorkspaceData(_ws, true);
      toast(next ? "Maintenance Lock ON" : "App Unlocked for All");
      paint();
    });
    root.querySelectorAll("[data-os-sf]").forEach((b) => {
      b.onclick = async () => {
        _supFilter = b.getAttribute("data-os-sf") || "all";
        _supTickets = await api(`/api/owner/v24/support/tickets?status=${encodeURIComponent(_supFilter)}`).catch(() => _supTickets);
        paint();
      };
    });
    root.querySelectorAll("[data-os-srep]").forEach((b) => {
      b.onclick = async () => {
        const tid = Number(b.getAttribute("data-os-srep"));
        const val = ($("os62-srep-" + tid)?.value || "").trim();
        if (!val) return;
        try {
          await api("/api/owner/v24/support/reply", { method: "POST", body: { ticket_id: tid, reply_text: val, mark_resolved: false } });
          toast("Reply sent to member!");
          _supTickets = await api(`/api/owner/v24/support/tickets?status=${encodeURIComponent(_supFilter)}`);
          paint();
        } catch (err) { toast(err.message); }
      };
    });
    root.querySelectorAll("[data-os-sres]").forEach((b) => {
      b.onclick = async () => {
        const tid = Number(b.getAttribute("data-os-sres"));
        const val = ($("os62-srep-" + tid)?.value || "").trim();
        try {
          await api("/api/owner/v24/support/reply", { method: "POST", body: { ticket_id: tid, reply_text: val, mark_resolved: true } });
          toast(`Ticket #${tid} resolved!`);
          _supTickets = await api(`/api/owner/v24/support/tickets?status=${encodeURIComponent(_supFilter)}`);
          paint();
        } catch (err) { toast(err.message); }
      };
    });
    root.querySelectorAll("[data-os-rep-ok]").forEach((b) => {
      b.onclick = async () => {
        const rid = Number(b.getAttribute("data-os-rep-ok"));
        await api("/api/owner/reports/action", { method: "POST", body: { report_id: rid, action: "dismiss" } }).catch(() => {});
        _reports = await api("/api/owner/reports").catch(() => _reports);
        toast("Report dismissed");
        paint();
      };
    });

    $("os62-maint-sw")?.addEventListener("click", async () => {
      const next = !(_ov.settings && _ov.settings.maintenance_mode);
      await api("/api/owner/settings", { method: "POST", body: { maintenance_mode: next } });
      await loadWorkspaceData("locks", true);
      toast(next ? "Maintenance Mode ON" : "App Live for All");
      paint();
    });
    $("os62-maint-save")?.addEventListener("click", async () => {
      await api("/api/owner/settings", { method: "POST", body: { maintenance_message: $("os62-maint-msg").value.trim() } });
      await loadWorkspaceData("locks", true);
      toast("Maintenance message saved!");
      paint();
    });
    root.querySelectorAll("[data-os-sub]").forEach((b) => {
      b.onclick = async () => {
        const subj = b.getAttribute("data-os-sub");
        const mode = b.getAttribute("data-os-mode");
        const payload = { subject: subj, is_locked: mode === "off", requires_pass: mode === "pass" };
        try {
          await api("/api/owner/subject_lock", { method: "POST", body: payload });
          if (!_ov.subject_locks) _ov.subject_locks = {};
          _ov.subject_locks[subj] = { is_locked: payload.is_locked, requires_pass: payload.requires_pass };
          toast(`${subj}: ${mode === "free" ? "Free" : (mode === "pass" ? "Pass Only" : "Disabled")}`);
          paint();
        } catch (err) { toast(err.message); }
      };
    });
    root.querySelectorAll("[data-os-flock]").forEach((b) => {
      b.onclick = async () => {
        const k = b.getAttribute("data-os-flock");
        const next = !(_ov.settings && _ov.settings[k]);
        await api("/api/owner/settings", { method: "POST", body: { [k]: next } });
        _ov.settings[k] = next;
        toast(next ? "Feature locked" : "Feature opened");
        paint();
      };
    });
    $("os62-save-brand")?.addEventListener("click", async () => {
      await api("/api/owner/settings", {
        method: "POST",
        body: {
          app_name: $("os62-app-name").value.trim(),
          default_theme: $("os62-def-theme").value,
          announcement: $("os62-ann").value.trim(),
        },
      });
      await loadWorkspaceData("locks", true);
      toast("Branding & announcement saved!");
      paint();
    });
    $("os62-sync-all")?.addEventListener("click", async () => {
      await api("/api/owner/sync", { method: "POST", body: {} });
      toast("All DBs & Question Bank synced!");
      await loadWorkspaceData(_ws, true);
      paint();
    });

    root.querySelectorAll("[data-os-bsub]").forEach((b) => {
      b.onclick = async () => { _botSub = b.getAttribute("data-os-bsub"); paint(); await loadWorkspaceData("bot", false); paint(); };
    });
    $("os62-g37-en")?.addEventListener("click", async () => {
      const next = !(_v37Meta && _v37Meta.enabled);
      await api("/api/owner/v37/aiquestions/config", { method: "POST", body: { enabled: next } });
      _v37Meta.enabled = next;
      toast(next ? "24×7 AI Engine ON" : "24×7 AI Engine OFF");
      paint();
    });
    $("os62-g37-mode")?.addEventListener("change", (e) => { _genMode = e.target.value; });
    $("os62-g37-subj")?.addEventListener("change", (e) => { _genSubj = e.target.value; _genChap = ""; paint(); });
    $("os62-g37-chap")?.addEventListener("change", (e) => { _genChap = e.target.value; });
    $("os62-g37-type")?.addEventListener("change", (e) => { _genType = e.target.value; });
    $("os62-g37-lvl")?.addEventListener("change", (e) => { _genLvl = e.target.value; });
    $("os62-g37-cnt")?.addEventListener("input", (e) => { _genCnt = e.target.value; });
    $("os62-g37-run")?.addEventListener("click", async () => {
      if (_genBusy) return;
      _genBusy = true; paint();
      try {
        const r = await api("/api/owner/v37/aiquestions/generate", {
          method: "POST",
          body: { mix_mode: _genMode, subject: _genSubj, chapter: _genChap, type_id: Number(_genType), level: _genLvl, count: Number(_genCnt || 5) },
        });
        toast(`Generated ${r.saved || r.inserted || r.count || 0} verified question(s)!`);
        _v37Meta = await api("/api/owner/v37/aiquestions/meta").catch(() => _v37Meta);
      } catch (err) { toast(err.message); }
      finally { _genBusy = false; paint(); }
    });
    $("os62-bot-ref")?.addEventListener("click", async () => { _liveBank = null; await loadWorkspaceData("bot", false); paint(); });
    $("os62-ak-test")?.addEventListener("click", async () => { await api("/api/owner/bot/aikeystatus/test", { method: "POST", body: {} }); _apiKeys = null; await loadWorkspaceData("bot", false); toast("Keys tested!"); paint(); });
    $("os62-ak-cd")?.addEventListener("click", async () => { await api("/api/owner/bot/aikeystatus/clear_cooldowns", { method: "POST", body: {} }); _apiKeys = null; await loadWorkspaceData("bot", false); toast("Cooldowns cleared!"); paint(); });
    $("os62-ak-cyc")?.addEventListener("click", async () => { await api("/api/owner/bot/aikeystatus/cycle_route", { method: "POST", body: {} }); _apiKeys = null; await loadWorkspaceData("bot", false); toast("Route cycled!"); paint(); });
    $("os62-qa-reset")?.addEventListener("click", async () => { await api("/api/owner/ai_guard", { method: "POST", body: { action: "clear_rejected" } }); toast("Rejected queue cleared!"); });
    $("os62-qa-run")?.addEventListener("click", async () => { await api("/api/owner/bot/qaudit/run", { method: "POST", body: {} }); _qAudit = null; await loadWorkspaceData("bot", false); toast("Audit updated!"); paint(); });
    $("os62-aq-tog")?.addEventListener("click", async () => {
      const next = !(_autoQuiz && (_autoQuiz.config || _autoQuiz).enabled);
      await api("/api/owner/bot/autoquiz", { method: "POST", body: { enabled: next } });
      _autoQuiz = null; await loadWorkspaceData("bot", false); toast(next ? "AutoQuiz enabled" : "AutoQuiz paused"); paint();
    });
    $("os62-aq-now")?.addEventListener("click", async () => { await api("/api/owner/bot/autoquiz/action", { method: "POST", body: { action: "send_now" } }); toast("Triggered AutoQuiz question!"); });

    root.querySelectorAll("[data-os-usub]").forEach((b) => {
      b.onclick = async () => { _userSub = b.getAttribute("data-os-usub"); paint(); await loadWorkspaceData("users", false); paint(); };
    });
    const uq = $("os62-u-q");
    if (uq) uq.oninput = (e) => { _uSearch = e.target.value; paint(); const n = $("os62-u-q"); if (n) { n.focus(); n.setSelectionRange(n.value.length, n.value.length); } };
    root.querySelectorAll("[data-os-uf]").forEach((b) => { b.onclick = () => { _uFilter = b.getAttribute("data-os-uf"); paint(); }; });
    root.querySelectorAll("[data-os-uinsp]").forEach((b) => { b.onclick = () => openUserInspector(b.getAttribute("data-os-uinsp")); });
    root.querySelectorAll("[data-os-upass]").forEach((b) => {
      b.onclick = async () => {
        const uid = Number(b.getAttribute("data-os-upass"));
        const has = b.getAttribute("data-os-has") === "1";
        await api("/api/owner/user/pass_days", { method: "POST", body: { user_id: uid, days: has ? 0 : 30 } });
        toast(has ? "Pass revoked" : "+30 days Pass granted!");
        await loadWorkspaceData("users", true);
        paint();
      };
    });
    root.querySelectorAll("[data-os-ublk]").forEach((b) => {
      b.onclick = async () => {
        const uid = Number(b.getAttribute("data-os-ublk"));
        const isBlk = b.getAttribute("data-os-blk") === "1";
        await api("/api/owner/user", { method: "POST", body: { user_id: uid, is_blocked: !isBlk } });
        toast(isBlk ? "User unblocked" : "User blocked");
        await loadWorkspaceData("users", true);
        paint();
      };
    });
    root.querySelectorAll("[data-os-pact]").forEach((b) => {
      b.onclick = async () => {
        const [rid, act] = b.getAttribute("data-os-pact").split(":");
        await api("/api/owner/payments/action", { method: "POST", body: { request_id: rid, action: act } });
        toast(`Payment #${rid} ${act}d!`);
        await loadWorkspaceData("users", true);
        paint();
      };
    });
    $("os62-save-pay")?.addEventListener("click", async () => {
      await api("/api/owner/payments", {
        method: "POST",
        body: {
          pass_price_inr: Number($("os62-p1-inr").value || 79),
          pass_price_stars: Number($("os62-p1-st").value || 40),
          pass_3m_inr: Number($("os62-p3-inr").value || 199),
          pass_6m_inr: Number($("os62-p6-inr").value || 349),
          pass_1y_inr: Number($("os62-p12-inr").value || 599),
          upi_id: $("os62-upi-id").value.trim(),
        },
      });
      toast("Pricing & UPI saved!");
      await loadWorkspaceData("users", true);
      paint();
    });
    root.querySelectorAll("[data-os-apapp]").forEach((b) => {
      b.onclick = async () => { await api("/api/owner/v24/autopay/approve", { method: "POST", body: { order_id: b.getAttribute("data-os-apapp") } }); toast("Order approved!"); await loadWorkspaceData("users", true); paint(); };
    });
    root.querySelectorAll("[data-os-aprev]").forEach((b) => {
      b.onclick = async () => { await api("/api/owner/v24/autopay/revoke", { method: "POST", body: { order_id: b.getAttribute("data-os-aprev") } }); toast("Order revoked!"); await loadWorkspaceData("users", true); paint(); };
    });
    $("os62-cp-create")?.addEventListener("click", async () => {
      const code = $("os62-cp-code").value.trim().toUpperCase();
      if (!code) { toast("Enter coupon code"); return; }
      try {
        await api("/api/owner/coupons/create", {
          method: "POST",
          body: {
            code,
            reward_type: $("os62-cp-type").value,
            pass_days: Number($("os62-cp-days").value || 30),
            max_uses: Number($("os62-cp-max").value || 50),
            note: $("os62-cp-note").value.trim(),
          },
        });
        toast(`Coupon ${code} created!`);
        await loadWorkspaceData("users", true);
        paint();
      } catch (err) { toast(err.message); }
    });
    root.querySelectorAll("[data-os-cptog]").forEach((b) => {
      b.onclick = async () => { await api("/api/owner/coupons/action", { method: "POST", body: { code: b.getAttribute("data-os-cptog"), delete: false } }); await loadWorkspaceData("users", true); paint(); };
    });
    root.querySelectorAll("[data-os-cpdel]").forEach((b) => {
      b.onclick = async () => { await api("/api/owner/coupons/action", { method: "POST", body: { code: b.getAttribute("data-os-cpdel"), delete: true } }); toast("Coupon deleted"); await loadWorkspaceData("users", true); paint(); };
    });

    root.querySelectorAll("[data-os-csub]").forEach((b) => {
      b.onclick = async () => { _contSub = b.getAttribute("data-os-csub"); paint(); await loadWorkspaceData("content", false); paint(); };
    });
    root.querySelectorAll("[data-os-tmode]").forEach((b) => {
      b.onclick = async () => {
        const tid = b.getAttribute("data-os-tmode");
        const tm = b.getAttribute("data-os-tm");
        let payload = { test_id: tid, is_locked: false, price_inr: 0, price_stars: 0, allow_pass: false };
        if (tm === "pass") payload = { test_id: tid, is_locked: true, price_inr: 0, price_stars: 0, allow_pass: true };
        else if (tm === "paid") {
          const defInr = Math.max(1, Number(b.getAttribute("data-os-inr") || 49));
          payload = { test_id: tid, is_locked: true, price_inr: defInr, price_stars: defInr, allow_pass: false };
        } else if (tm === "off") {
          payload = { test_id: tid, is_locked: true, price_inr: 0, price_stars: 0, allow_pass: false };
        }
        try {
          await api("/api/owner/v21/tests/access", { method: "POST", body: payload });
          _armedDelTestId = "";
          toast(tm === "free" ? "Set to Free" : (tm === "pass" ? "Set to Pass Only" : (tm === "paid" ? `Set to Paid ₹${payload.price_inr}` : "Test Locked")));
          await loadWorkspaceData("content", true);
          paint();
        } catch (err) { toast(err.message); }
      };
    });
    root.querySelectorAll("[data-os-tsave]").forEach((b) => {
      b.onclick = async () => {
        const tid = b.getAttribute("data-os-tsave");
        const inr = Math.max(1, Number($("os62-tinr-" + tid)?.value || 49));
        const ap = !!$("os62-tap-" + tid)?.checked;
        try {
          await api("/api/owner/v21/tests/access", { method: "POST", body: { test_id: tid, is_locked: true, price_inr: inr, price_stars: inr, allow_pass: ap } });
          toast(`Saved Paid ₹${inr}${ap ? " (Pass OK)" : " (Strict Paid)"}`);
          await loadWorkspaceData("content", true);
          paint();
        } catch (err) { toast(err.message); }
      };
    });
    root.querySelectorAll("[data-os-tdel]").forEach((b) => {
      b.onclick = async () => {
        const tid = b.getAttribute("data-os-tdel");
        if (_armedDelTestId !== tid) {
          _armedDelTestId = tid;
          paint();
          return;
        }
        try {
          await api("/api/owner/v22/syllabus_pdf/delete", { method: "POST", body: { test_id: tid } });
          _armedDelTestId = "";
          toast("Mock test deleted!");
          await loadWorkspaceData("content", true);
          paint();
        } catch (err) {
          _armedDelTestId = "";
          toast(err.message);
          paint();
        }
      };
    });
    $("os62-syl-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = $("os62-sf-file").files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append("file", f);
      fd.append("title", $("os62-sf-title").value.trim());
      const btn = $("os62-sf-go"); btn.disabled = true; btn.textContent = "Building test...";
      try {
        await api("/api/owner/v22/syllabus_pdf/auto_create", { method: "POST", isForm: true, body: fd });
        toast("Mock test created from syllabus!");
        await loadWorkspaceData("content", true);
        paint();
      } catch (err) { toast(err.message); btn.disabled = false; btn.textContent = "Parse Syllabus & Build Test"; }
    });
    $("os62-pdf-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = $("os62-pf-file").files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append("file", f);
      fd.append("title", $("os62-pf-title").value.trim());
      fd.append("subject", $("os62-pf-sub").value.trim());
      fd.append("price_inr", $("os62-pf-inr").value || "0");
      const btn = $("os62-pf-go"); btn.disabled = true; btn.textContent = "Uploading...";
      try {
        await api("/api/owner/store/upload_pdf", { method: "POST", isForm: true, body: fd });
        toast("PDF published to Store!");
        await loadWorkspaceData("content", true);
        paint();
      } catch (err) { toast(err.message); btn.disabled = false; btn.textContent = "Upload & Publish PDF"; }
    });
    root.querySelectorAll("[data-os-pdflk]").forEach((b) => {
      b.onclick = async () => {
        const pid = b.getAttribute("data-os-pdflk");
        const isLk = b.getAttribute("data-os-lk") === "1";
        await api("/api/owner/store/upsert", { method: "POST", body: { id: pid, patch_only: true, is_locked: !isLk } });
        toast(!isLk ? "PDF locked" : "PDF unlocked");
        await loadWorkspaceData("content", true);
        paint();
      };
    });
    root.querySelectorAll("[data-os-avsave]").forEach((b) => {
      b.onclick = async () => {
        const aid = b.getAttribute("data-os-avsave");
        const inr = Number($("os62-av-inr-" + aid)?.value || 0);
        const st = Number($("os62-av-st-" + aid)?.value || 0);
        await api("/api/owner/avatars", { method: "POST", body: { id: aid, price_inr: inr, price_stars: st } });
        toast("Avatar pricing saved!");
        await loadWorkspaceData("content", true);
        paint();
      };
    });

    $("os62-q-aipick")?.addEventListener("click", async () => {
      const r = await api("/api/owner/qotd/ai_pick", { method: "POST", body: { subject: "All", reset_today_attempts: true } });
      toast(r.message || "AI Picked fresh QOTD!");
      if (typeof window.__ELISHA_REFRESH_QOTD_V62__ === "function") window.__ELISHA_REFRESH_QOTD_V62__();
      await loadWorkspaceData("qotd", true);
      paint();
    });
    $("os62-q-reset")?.addEventListener("click", async () => {
      const r = await api("/api/owner/qotd/reset", { method: "POST", body: { reset_today_attempts: false } });
      toast(r.message || "Reverted to auto daily QOTD!");
      if (typeof window.__ELISHA_REFRESH_QOTD_V62__ === "function") window.__ELISHA_REFRESH_QOTD_V62__();
      await loadWorkspaceData("qotd", true);
      paint();
    });
    const runQSearch = async () => {
      _qotdSub = $("os62-qs-sub")?.value || "All";
      _qotdQ = $("os62-qs-q")?.value || "";
      const r = await api(`/api/owner/qotd/search?subject=${encodeURIComponent(_qotdSub)}&q=${encodeURIComponent(_qotdQ)}&limit=15`);
      _qotdSearch = r.items || [];
      paint();
    };
    $("os62-qs-go")?.addEventListener("click", runQSearch);
    $("os62-qs-sub")?.addEventListener("change", runQSearch);
    root.querySelectorAll("[data-os-qset]").forEach((b) => {
      b.onclick = async () => {
        const qid = Number(b.getAttribute("data-os-qset"));
        const r = await api("/api/owner/qotd/set_bank", { method: "POST", body: { question_id: qid, verify_with_ai: true, reset_today_attempts: true } });
        toast(r.message || `Q#${qid} set as QOTD!`);
        if (typeof window.__ELISHA_REFRESH_QOTD_V62__ === "function") window.__ELISHA_REFRESH_QOTD_V62__();
        await loadWorkspaceData("qotd", true);
        paint();
      };
    });
    $("os62-qcustom-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const r = await api("/api/owner/qotd/set_custom", {
          method: "POST",
          body: {
            subject: $("os62-qc-sub").value,
            chapter: $("os62-qc-ch").value.trim(),
            question_text: $("os62-qc-stem").value.trim(),
            option_a: $("os62-qc-a").value.trim(),
            option_b: $("os62-qc-b").value.trim(),
            option_c: $("os62-qc-c").value.trim(),
            option_d: $("os62-qc-d").value.trim(),
            correct_option: $("os62-qc-cor").value,
            explanation: $("os62-qc-exp").value.trim(),
            verify_with_ai: true,
            reset_today_attempts: true,
          },
        });
        toast(r.message || "Custom QOTD published!");
        if (typeof window.__ELISHA_REFRESH_QOTD_V62__ === "function") window.__ELISHA_REFRESH_QOTD_V62__();
        await loadWorkspaceData("qotd", true);
        paint();
      } catch (err) { toast(err.message); }
    });
  }

  document.addEventListener("click", (ev) => {
    const tgt = ev.target && ev.target.closest ? ev.target.closest("#side-owner-btn, #top-owner-btn, .nav-item, .bnav-item") : null;
    if (!tgt) return;
    if (tgt.id === "side-owner-btn" || tgt.id === "top-owner-btn" || tgt.dataset.tab === "owner") {
      ev.preventDefault();
      ev.stopImmediatePropagation();
      openOwnerStudio("overview");
      return;
    }
    if (_open) closeOwnerStudio();
  }, true);

  window.__ELISHA_OPEN_OWNER_STUDIO_V62__ = openOwnerStudio;
})();
