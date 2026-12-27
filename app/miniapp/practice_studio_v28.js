/* ✨ELISHA ACADEMY v31.0 — Complete Unified Practice Redesign (Zero Clutter · NEET/JEE · Flash Quiz Click FX · Timers · Resume · Protected DM PDF) */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const isTelegramMiniApp = !!(tg && tg.initData && String(tg.initData).length > 10);
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  let _track = (localStorage.getItem("elisha_exam_track") || "NEET").toUpperCase() === "JEE" ? "JEE" : "NEET";
  let _homeCache = {};           // track -> catalog/home response
  let _picker = null;            // { mode, track, subjects, activeSubj, search, selectedMap }
  let _run = null;               // active practice session
  let _runTimer = null;
  let _soundOn = localStorage.getItem("elisha_v30_sound") !== "0";
  let _audioCtx = null;

  const _cfg = {
    qPreset: "20",               // "10" | "20" | "30" | "50" | "100" | "custom"
    customCount: 25,
    timerMode: "off",            // "off" | "per_question" | "whole_set"
    perQuestionSec: 60,
    wholeSetMin: 30,
    showAnswers: "each",         // "each" | "end"
    fullScreen: false,
  };

  // Crisp inline vector icons matching reference screenshots
  const SVG_ICONS = {
    phy:  `<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>`,
    chem: `<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>`,
    bot:  `<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3z"/></svg>`,
    zoo:  `<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="3"/><path d="M6 20c0-3.3 2.7-6 6-6s6 2.7 6 6"/></svg>`,
    math: `<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r="1"/></svg>`,
    mix:  `<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>`,
    clock:`<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/></svg>`,
    bm:   `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>`,
    bmFill:`<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="2"><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>`,
    flag: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><line x1="4" y1="22" x2="4" y2="15"/></svg>`,
    lock: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>`,
    doc:  `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>`,
  };

  // ELISHA_PRACTICE_PASS_LOCK_V58
  function _v58OpenPassPrompt(reason) {
    haptic("error");
    toast("🔒 " + (reason || "Requires Scholar Pass to unlock."));
    const payBtn = $("top-pay-btn");
    if (payBtn) setTimeout(() => payBtn.click(), 140);
  }

  function subjectTheme(subj) {
    const low = String(subj || "").toLowerCase();
    if (low.includes("physic") && !low.includes("chem")) return { cls: "c-phy",  ico: SVG_ICONS.phy,  dot: "#3b82f6" };
    if (low.includes("chem"))                            return { cls: "c-chem", ico: SVG_ICONS.chem, dot: "#f59e0b" };
    if (low.includes("botan"))                           return { cls: "c-bot",  ico: SVG_ICONS.bot,  dot: "#10b981" };
    if (low.includes("zoolog"))                          return { cls: "c-zoo",  ico: SVG_ICONS.zoo,  dot: "#f43f5e" };
    if (low.includes("math"))                            return { cls: "c-math", ico: SVG_ICONS.math, dot: "#8b5cf6" };
    return { cls: "c-mix", ico: SVG_ICONS.mix, dot: "#6366f1" };
  }

  function haptic(type = "light") {
    try {
      if (!tg || !tg.HapticFeedback) return;
      if (type === "success" || type === "error") tg.HapticFeedback.notificationOccurred(type);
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
      credentials: "same-origin",
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) throw new Error(data.error || `Error (${res.status})`);
    return data;
  }

  function navigateToSidebarHome() {
    const btns = Array.from(document.querySelectorAll("aside button, .sidebar button, #v23-web-navbar button, .nav-item, [data-tab], [data-view]"));
    const homeBtn = btns.find((b) => {
      const t = (b.textContent || "").trim().toLowerCase();
      const dt = (b.dataset.tab || b.dataset.view || b.dataset.v23Nav || "").toLowerCase();
      return dt === "home" || t === "home";
    });
    if (homeBtn) homeBtn.click();
  }

  function formatMMSS(sec) {
    const s = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    const p = (n) => String(n).padStart(2, "0");
    return h > 0 ? `${p(h)}:${p(m)}:${p(r)}` : `${p(m)}:${p(r)}`;
  }

  function playFeedbackTone(isCorrect) {
    if (!_soundOn) return;
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!_audioCtx) _audioCtx = new Ctx();
      if (_audioCtx.state === "suspended") _audioCtx.resume();
      const now = _audioCtx.currentTime;
      const osc = _audioCtx.createOscillator();
      const gain = _audioCtx.createGain();
      osc.connect(gain); gain.connect(_audioCtx.destination);
      if (isCorrect) {
        osc.type = "triangle";
        osc.frequency.setValueAtTime(660, now);
        osc.frequency.exponentialRampToValueAtTime(990, now + 0.11);
        gain.gain.setValueAtTime(0.001, now);
        gain.gain.exponentialRampToValueAtTime(0.11, now + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.24);
        osc.start(now); osc.stop(now + 0.25);
      } else {
        osc.type = "sine";
        osc.frequency.setValueAtTime(220, now);
        osc.frequency.exponentialRampToValueAtTime(140, now + 0.16);
        gain.gain.setValueAtTime(0.001, now);
        gain.gain.exponentialRampToValueAtTime(0.10, now + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.19);
        osc.start(now); osc.stop(now + 0.20);
      }
    } catch (_) {}
  }

  function triggerFlashAnswerFX(targetEl, isCorrect, streakVal = 0) {
    if (!targetEl) return;
    const rect = targetEl.getBoundingClientRect();
    const cx = rect.left + Math.min(rect.width * 0.5, 160);
    const cy = rect.top + rect.height * 0.5;

    const pill = document.createElement("div");
    pill.className = `v30-float-score ${isCorrect ? "pos" : "neg"}`;
    pill.textContent = isCorrect ? (streakVal >= 3 ? `+4 · 🔥${streakVal}x` : "+4 ✓") : "−1 ✕";
    pill.style.left = `${cx}px`; pill.style.top = `${cy}px`;
    document.body.appendChild(pill);
    setTimeout(() => pill.remove(), 880);

    if (isCorrect) {
      const colors = ["#10b981", "#34d399", "#fbbf24", "#38bdf8", "#818cf8", "#f472b6"];
      const count = streakVal >= 3 ? 16 : 11;
      for (let i = 0; i < count; i++) {
        const sp = document.createElement("span");
        sp.className = "v30-spark";
        const angle = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.35;
        const dist = 34 + Math.random() * 42;
        sp.style.left = `${cx}px`; sp.style.top = `${cy}px`;
        sp.style.background = colors[i % colors.length];
        sp.style.setProperty("--sx", `${Math.round(Math.cos(angle) * dist)}px`);
        sp.style.setProperty("--sy", `${Math.round(Math.sin(angle) * dist)}px`);
        document.body.appendChild(sp);
        setTimeout(() => sp.remove(), 650);
      }
    }
    haptic(isCorrect ? "success" : "error");
    playFeedbackTone(isCorrect);
  }

  function enterFullScreenIfRequested(enable) {
    if (!enable) return;
    try {
      if (tg) {
        if (typeof tg.requestFullscreen === "function") tg.requestFullscreen();
        else if (typeof tg.expand === "function") tg.expand();
      } else if (document.documentElement.requestFullscreen && !document.fullscreenElement) {
        document.documentElement.requestFullscreen().catch(() => {});
      }
    } catch (_) {}
  }

  function exitFullScreenSafely() {
    try {
      if (tg && typeof tg.exitFullscreen === "function") tg.exitFullscreen();
      if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen().catch(() => {});
    } catch (_) {}
  }

  function stopRunTimer() {
    if (_runTimer) { clearInterval(_runTimer); _runTimer = null; }
  }

  function ensurePortal() {
    let p = $("v28-practice-portal");
    if (!p) {
      p = document.createElement("div");
      p.id = "v28-practice-portal";
      p.className = "hidden";
      document.body.appendChild(p);
    }
    return p;
  }

  function closeConfigModal() { $("v28-config-backdrop")?.remove(); }
  function closeBottomSheet() { $("v31-sheet-backdrop")?.remove(); }

  function closePortal(refreshHome = true) {
    stopRunTimer();
    exitFullScreenSafely();
    closeConfigModal();
    closeBottomSheet();
    const p = $("v28-practice-portal");
    if (p) { p.classList.add("hidden"); p.innerHTML = ""; }
    _picker = null;
    _run = null;
    if (refreshHome) {
      delete _homeCache[_track];
      const root = $("v31-unified-practice-root");
      if (root) loadAndRenderPracticeHome(root, true);
    }
  }

  function openBottomSheet(innerHtml) {
    closeBottomSheet();
    const bd = document.createElement("div");
    bd.id = "v31-sheet-backdrop";
    bd.innerHTML = `<div class="v31-sheet"><div class="v31-sheet-handle"></div>${innerHtml}</div>`;
    bd.onclick = (e) => { if (e.target === bd) closeBottomSheet(); };
    document.body.appendChild(bd);
    return bd;
  }

  // ============================================================================
  // 1) UNIFIED PRACTICE HOME (EXACT 54790.jpg & 54797.jpg — REPLACES CLUTTERED OLD VIEW!)
  // ============================================================================
  function isNativePracticeView(vr) {
    if (!vr) return false;
    // ELISHA_NO_PRACTICE_ON_HOME_V67_1: Never hijack Home when Hero Carousel or QOTD is present!
    if (vr.querySelector(".grid-home, #home-qotd-card, #h67-hero-carousel")) return false;
    if (vr.textContent.includes("Owner Command Studio")) return false;
    if (vr.querySelector("#v31-unified-practice-root")) return false;
    const h = vr.querySelector("h1, h2, .page-title");
    if (!h) return false;
    const ht = (h.textContent || "").trim().toLowerCase();
    return ht === "practice" || ht === "practice studio" || ht.startsWith("practice ");
  }

  async function mountUnifiedPractice(vr) {
    if (!vr || vr.querySelector("#v31-unified-practice-root")) return;

    // Hide the entire cluttered legacy Practice DOM cleanly (never breaks other tabs!)
    const hiddenWrap = document.createElement("div");
    hiddenWrap.id = "v31-native-practice-hidden";
    hiddenWrap.style.display = "none";
    while (vr.firstChild) hiddenWrap.appendChild(vr.firstChild);

    const proRoot = document.createElement("div");
    proRoot.id = "v31-unified-practice-root";
    proRoot.className = "v31-shell";
    proRoot.innerHTML = `<div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading Practice...</div></div>`;

    vr.appendChild(hiddenWrap);
    vr.appendChild(proRoot);
    await loadAndRenderPracticeHome(proRoot, false);
  }

  async function loadAndRenderPracticeHome(rootEl, force = false) {
    let data = !force ? _homeCache[_track] : null;
    if (!data) {
      try {
        data = await api(`/api/v28/practice/catalog?track=${encodeURIComponent(_track)}`);
        _homeCache[_track] = data;
      } catch (err) {
        rootEl.innerHTML = `<div class="card"><div class="bold">Could not load Practice</div><div class="muted small">${esc(err.message)}</div></div>`;
        return;
      }
    }
    if (!document.body.contains(rootEl)) return;

    const subjects = data.subjects || [];
    const advCnt = Number(data.advanced_count || 0);
    const figCnt = Number(data.ncert_figures_count || 0);
    const savCnt = Number(data.saved_count || 0);
    const paused = data.paused_session || null;
    const recents = data.recent_sessions || [];

    rootEl.innerHTML = `
      <!-- CLEAN HEADER + [ NEET | JEE ] TOGGLE (ZERO EXTRA BUTTONS!) -->
      <div class="v31-header">
        <div>
          <h1 class="v31-title">Practice</h1>
          <div class="v31-sub">Pick a subject, build a mix, or jump straight in.</div>
        </div>
        <div class="v31-track-pill">
          <button type="button" class="v31-track-btn ${_track === "NEET" ? "active" : ""}" data-v31-tr="NEET">NEET</button>
          <button type="button" class="v31-track-btn ${_track === "JEE" ? "active" : ""}" data-v31-tr="JEE">JEE</button>
        </div>
      </div>

      <!-- HORIZONTAL QUICK ROWS (Advanced practice · NCERT figures · Saved questions · Resume practice) -->
      <div class="v31-list-stack">
        <div class="v31-row-card ${data.advanced_locked ? "v58-pass-locked" : ""}" id="v31-go-adv">
          <div>
            <div class="v31-row-title"><span>🧠</span><span>Advanced practice</span>${data.advanced_locked ? `<span class="v58-lock-pill">PASS</span>` : ""}</div>
            <div class="v31-row-sub">${advCnt.toLocaleString("en-IN")} hard questions for high-yield mastery</div>
          </div>
          <span class="v31-chev">${data.advanced_locked ? SVG_ICONS.lock : "›"}</span>
        </div>

        ${figCnt > 0 ? `
          <div class="v31-row-card" id="v31-go-fig">
            <div>
              <div class="v31-row-title"><span>🖼️</span><span>NCERT figures</span></div>
              <div class="v31-row-sub">${figCnt.toLocaleString("en-IN")} questions on real NCERT diagrams, kept separate</div>
            </div>
            <span class="v31-chev">›</span>
          </div>` : ""}

        <div class="v31-row-card" id="v31-go-saved">
          <div>
            <div class="v31-row-title">Saved questions</div>
            <div class="v31-row-sub">${savCnt} saved · revise or practise them</div>
          </div>
          <span style="color:#64748b">${SVG_ICONS.bm}</span>
        </div>

        ${paused ? `
          <div class="v31-row-card resume" id="v31-go-resume">
            <div style="display:flex;align-items:center;gap:13px;min-width:0">
              <div class="v31-resume-ico">${SVG_ICONS.clock}</div>
              <div style="min-width:0">
                <div class="v31-row-title">Resume practice</div>
                <div class="v31-row-sub">${esc(paused.title)} · ${paused.answered_count}/${paused.total_questions} answered</div>
              </div>
            </div>
            <span class="v31-chev">›</span>
          </div>` : ""}
      </div>

      <!-- 3-COLUMN PASTEL SUBJECT GRID + CUSTOM MIX TILE (EXACT 54790.jpg) -->
      <div class="v31-subj-grid">
        ${subjects.map((s) => {
          const th = subjectTheme(s.subject);
          const hasAcc = s.accuracy_pct !== null && s.accuracy_pct !== undefined;
          const locked = s.can_access === false;
          const lockLbl = s.is_locked ? "LOCKED" : "PASS ONLY";
          return `
            <div class="v31-subj-card ${th.cls} ${locked ? "v58-pass-locked" : ""}" data-v31-subj="${esc(s.subject)}">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
                <div class="v31-sico ${th.cls}">${th.ico}</div>
                ${locked ? `<span class="v58-lock-pill">${SVG_ICONS.lock}<span>${lockLbl}</span></span>` : ""}
              </div>
              <div>
                <div class="v31-sname">${esc(s.subject)}</div>
                <div class="v31-smeta">${Number(s.total_questions || 0).toLocaleString("en-IN")} questions · ${s.total_chapters} chapters</div>
              </div>
              <div>
                ${hasAcc ? `<div class="v31-sbar-bg"><div class="v31-sbar-fg ${th.cls}" style="width:${Math.max(4, s.accuracy_pct)}%"></div></div>` : ""}
                <div class="xs muted" style="font-weight:600">${locked ? "Unlock with Scholar Pass" : (hasAcc ? `${s.accuracy_pct}% accuracy` : "Not started")}</div>
              </div>
            </div>`;
        }).join("")}

        <div class="v31-subj-card c-mix" id="v31-go-mix">
          <div class="v31-sico c-mix">${SVG_ICONS.mix}</div>
          <div>
            <div class="v31-sname">Custom mix</div>
            <div class="v31-smeta">Chapters from any subject</div>
          </div>
          <div class="xs muted" style="font-weight:600">Build your own set</div>
        </div>
      </div>

      <!-- RECENT PRACTICE SECTION (EXACT 54790.jpg) -->
      ${recents.length ? `
        <div class="v31-sec-heading">Recent practice</div>
        <div class="v31-recent-grid">
          ${recents.slice(0, 6).map((r) => {
            const scStr = r.score > 0 ? `+${r.score}` : String(r.score);
            return `
              <div class="v31-rec-card" data-v31-rec="${r.id}">
                <div style="display:flex;align-items:center;gap:12px;min-width:0">
                  <span class="v31-rec-score ${r.score < 0 ? "neg" : ""}">${esc(scStr)}</span>
                  <div style="min-width:0">
                    <div class="bold small" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(r.title)}</div>
                    <div class="muted xs" style="margin-top:2px">${r.correct_count}/${r.total_questions} correct · ${esc(r.time_ago)}</div>
                  </div>
                </div>
                <span class="v31-chev">›</span>
              </div>`;
          }).join("")}
        </div>` : ""}`;

    // Wire NEET / JEE toggle
    rootEl.querySelectorAll("[data-v31-tr]").forEach((btn) => {
      btn.onclick = () => {
        const next = btn.dataset.v31Tr;
        if (next === _track) return;
        _track = next;
        localStorage.setItem("elisha_exam_track", _track);
        haptic("light");
        api("/api/v26/track", { method: "POST", body: { exam_track: _track } }).catch(() => {});
        loadAndRenderPracticeHome(rootEl, false);
      };
    });

    // Wire Quick Rows
    $("v31-go-adv").onclick = () => {
      if (data.advanced_locked) { _v58OpenPassPrompt("Advanced Practice requires Scholar Pass."); return; }
      openStartPracticeConfigModal({ specialMode: "advanced", label: `${_track} Advanced practice`, maxQ: advCnt, track: _track });
    };
    $("v31-go-fig")?.addEventListener("click", () => {
      if (data.ncert_figures_locked) { _v58OpenPassPrompt("NCERT Figures Practice requires Scholar Pass."); return; }
      openStartPracticeConfigModal({ specialMode: "ncert_figures", label: "NCERT figures", maxQ: figCnt, track: _track });
    });
    $("v31-go-saved").onclick = () => {
      if (savCnt <= 0) { toast("Bookmark any question during practice to save it here!"); return; }
      openStartPracticeConfigModal({ specialMode: "saved", label: `${savCnt} saved questions`, maxQ: savCnt, track: _track });
    };
    $("v31-go-resume")?.addEventListener("click", async () => {
      haptic("medium");
      try {
        const res = await api("/api/v28/practice/paused");
        if (res && res.state) launchLivePracticeRunner(res.state, true);
      } catch (err) { toast("❌ " + err.message); }
    });

    // Wire Subject Cards (Opens Clean Chapter Picker matching 54791.jpg!)
    rootEl.querySelectorAll("[data-v31-subj]").forEach((card) => {
      card.onclick = () => {
        const sObj = subjects.find((x) => x.subject === card.dataset.v31Subj);
        if (sObj && sObj.can_access === false) {
          if (sObj.is_locked) { toast("🔒 " + sObj.subject + " is temporarily disabled by the Owner."); return; }
          _v58OpenPassPrompt(sObj.subject + " requires Scholar Pass.");
          return;
        }
        openChapterPicker(card.dataset.v31Subj, false, data);
      };
    });
    $("v31-go-mix").onclick = () => {
      if (data.mix_locked) { _v58OpenPassPrompt("Custom Mix across locked subjects requires Scholar Pass."); return; }
      openChapterPicker(null, true, data);
    };

    // Wire Recent Practice Review
    rootEl.querySelectorAll("[data-v31-rec]").forEach((card) => {
      card.onclick = async () => {
        haptic("light");
        try {
          const res = await api(`/api/v28/practice/session/${Number(card.dataset.v31Rec)}`);
          if (res && res.session) openSavedResultReview(res.session);
        } catch (err) { toast("❌ " + err.message); }
      };
    });
  }

  // ============================================================================
  // 2) CHAPTER PICKER (EXACT 54791.jpg & 54792.jpg — LEFT CHECKBOX + STICKY CONTINUE!)
  // ============================================================================
  async function openChapterPicker(singleSubject, isCustomMix, preloadedData = null) {
    haptic("light");
    const track = singleSubject === "Mathematics" ? "JEE" : _track;
    const portal = ensurePortal();
    portal.classList.remove("hidden");

    let data = preloadedData || _homeCache[track];
    if (!data) {
      portal.innerHTML = `<div class="v31-portal-top"><button type="button" class="v31-back-pill" id="v31-pk-b">← Back</button></div><div class="loader-wrap"><div class="spinner"></div></div>`;
      $("v31-pk-b").onclick = () => closePortal(false);
      try {
        data = await api(`/api/v28/practice/catalog?track=${encodeURIComponent(track)}`);
        _homeCache[track] = data;
      } catch (err) { toast("❌ " + err.message); closePortal(false); return; }
    }

    const rawSubjects = data.subjects || [];
    const subjects = isCustomMix ? rawSubjects.filter((s) => s.can_access !== false) : rawSubjects;
    if (!subjects.length) { _v58OpenPassPrompt("Unlock Scholar Pass to practise these subjects."); closePortal(false); return; }
    if (!isCustomMix && singleSubject) {
      const chk = rawSubjects.find((s) => s.subject === singleSubject);
      if (chk && chk.can_access === false) {
        _v58OpenPassPrompt(singleSubject + " requires Scholar Pass.");
        closePortal(false);
        return;
      }
    }

    const activeSubj = isCustomMix
      ? "ALL"
      : ((singleSubject && subjects.some((s) => s.subject === singleSubject)) ? singleSubject : subjects[0].subject);

    _picker = {
      isCustomMix: !!isCustomMix,
      track,
      subjects,
      activeSubj,
      search: "",
      selectedMap: {},
    };
    renderChapterPicker();
  }

  function renderChapterPicker() {
    if (!_picker) return;
    const portal = ensurePortal();
    const { isCustomMix, track, subjects, activeSubj, search, selectedMap } = _picker;
    const qLow = search.trim().toLowerCase();
    const selList = Object.values(selectedMap);
    const selChCount = selList.length;
    const selQTotal = selList.reduce((acc, x) => acc + (Number(x.count) || 0), 0);

    const shownSubjects = (isCustomMix && activeSubj === "ALL")
      ? subjects
      : [subjects.find((s) => s.subject === activeSubj) || subjects[0]];

    portal.innerHTML = `
      <div class="v31-portal-top">
        <button type="button" class="v31-back-pill" id="v31-pk-back">← Back</button>
        ${selChCount > 0 ? `<button type="button" class="v31-sel-all-btn" id="v31-pk-clear">Clear (${selChCount})</button>` : `<span></span>`}
      </div>

      <div class="v31-picker-wrap">
        <div>
          <h1 style="margin:0;font-size:24px;font-weight:800;letter-spacing:-0.025em">${esc(isCustomMix ? "Custom mix" : shownSubjects[0].subject)}</h1>
          <div class="muted xs" style="margin-top:3px;font-size:13.5px">${isCustomMix ? "Pick chapters from any subject" : "Pick one or more chapters"}</div>
        </div>

        <input type="text" class="v31-search-bar" id="v31-pk-search" value="${esc(search)}" placeholder="Search chapters" />

        ${isCustomMix ? `
          <div class="v31-subj-strip">
            <button type="button" class="v31-stab ${activeSubj === "ALL" ? "active" : ""}" data-pk-s="ALL">All subjects</button>
            ${subjects.map((s) => {
              const cnt = selList.filter((x) => x.subject === s.subject).length;
              return `<button type="button" class="v31-stab ${s.subject === activeSubj ? "active" : ""}" data-pk-s="${esc(s.subject)}">
                ${esc(s.subject)}${cnt ? ` (${cnt})` : ""}
              </button>`;
            }).join("")}
          </div>` : ""}

        ${shownSubjects.map((sObj) => {
          const th = subjectTheme(sObj.subject);
          const visCh = (sObj.chapters || []).filter((c) => !qLow || c.chapter.toLowerCase().includes(qLow) || sObj.subject.toLowerCase().includes(qLow));
          if (!visCh.length) return "";
          const allSecSel = visCh.every((c) => !!selectedMap[`${sObj.subject}::${c.chapter}`]);
          return `
            <div class="v31-sec-bar">
              <span class="v31-sec-dot-lbl"><span class="v31-sec-dot" style="background:${th.dot}"></span>${esc(sObj.subject)}</span>
              <button type="button" class="v31-sel-all-btn" data-pk-selall="${esc(sObj.subject)}">${allSecSel ? "Unselect all" : "Select all"}</button>
            </div>
            <div class="stack" style="gap:9px">
              ${visCh.map((c) => {
                const key = `${sObj.subject}::${c.chapter}`;
                const isSel = !!selectedMap[key];
                const accTxt = (c.accuracy !== null && c.accuracy !== undefined) ? ` · ${c.accuracy}% accuracy` : "";
                return `
                  <div class="v31-ch-row ${isSel ? "selected" : ""}" data-pk-subj="${esc(sObj.subject)}" data-pk-ch="${esc(c.chapter)}">
                    <span class="v31-chk-left">${isSel ? "✓" : ""}</span>
                    <div style="min-width:0;flex:1">
                      <div class="bold small" style="font-size:14.5px;line-height:1.35">${esc(c.chapter)}</div>
                      <div class="muted xs" style="margin-top:2px">${Number(c.count || 0).toLocaleString("en-IN")} questions${esc(accTxt)}</div>
                    </div>
                  </div>`;
              }).join("")}
            </div>`;
        }).join("")}
      </div>

      ${selChCount > 0 ? `
        <div class="v31-sticky-bottom">
          <button type="button" class="v31-continue-btn" id="v31-pk-cont">
            Continue · ${selChCount} chapter${selChCount > 1 ? "s" : ""} · ${selQTotal.toLocaleString("en-IN")} Q
          </button>
        </div>` : ""}`;

    $("v31-pk-back").onclick = () => closePortal(false);
    $("v31-pk-clear")?.addEventListener("click", () => { Object.keys(selectedMap).forEach((k) => delete selectedMap[k]); renderChapterPicker(); });
    portal.querySelectorAll("[data-pk-s]").forEach((b) => { b.onclick = () => { _picker.activeSubj = b.dataset.pkS; renderChapterPicker(); }; });

    const sInp = $("v31-pk-search");
    if (sInp) {
      sInp.oninput = (e) => {
        _picker.search = e.target.value || "";
        renderChapterPicker();
        const ref = $("v31-pk-search");
        if (ref) { ref.focus(); ref.setSelectionRange(ref.value.length, ref.value.length); }
      };
    }

    portal.querySelectorAll("[data-pk-selall]").forEach((btn) => {
      btn.onclick = () => {
        haptic("light");
        const sName = btn.dataset.pkSelall;
        const sObj = subjects.find((s) => s.subject === sName);
        if (!sObj) return;
        const visCh = (sObj.chapters || []).filter((c) => !qLow || c.chapter.toLowerCase().includes(qLow) || sObj.subject.toLowerCase().includes(qLow));
        const allSecSel = visCh.length > 0 && visCh.every((c) => !!selectedMap[`${sName}::${c.chapter}`]);
        visCh.forEach((c) => {
          const key = `${sName}::${c.chapter}`;
          if (allSecSel) delete selectedMap[key];
          else selectedMap[key] = { subject: sName, chapter: c.chapter, count: c.count };
        });
        renderChapterPicker();
      };
    });

    portal.querySelectorAll("[data-pk-ch]").forEach((row) => {
      row.onclick = () => {
        haptic("light");
        const sName = row.dataset.pkSubj;
        const ch = row.dataset.pkCh;
        const sObj = subjects.find((s) => s.subject === sName);
        const chObj = sObj ? sObj.chapters.find((x) => x.chapter === ch) : null;
        const key = `${sName}::${ch}`;
        if (selectedMap[key]) delete selectedMap[key];
        else selectedMap[key] = { subject: sName, chapter: ch, count: chObj ? chObj.count : 0 };
        renderChapterPicker();
      };
    });

    $("v31-pk-cont")?.addEventListener("click", () => {
      openStartPracticeConfigModal({ selections: selList, label: `${selChCount} chapter${selChCount > 1 ? "s" : ""}`, maxQ: selQTotal, track });
    });
  }

  // ============================================================================
  // 3) "START PRACTICE" CONFIG MODAL (EXACT 54792.jpg + CUSTOM QUESTIONS & TIMER!)
  // ============================================================================
  function openStartPracticeConfigModal(opts) {
    haptic("light");
    closeConfigModal();
    const maxAvail = Number(opts.maxQ || 200);
    const track = opts.track || _track;

    const bd = document.createElement("div");
    bd.id = "v28-config-backdrop";
    bd.onclick = (e) => { if (e.target === bd) closeConfigModal(); };
    document.body.appendChild(bd);

    function effCount() {
      const raw = _cfg.qPreset === "custom" ? Number(_cfg.customCount || 20) : Number(_cfg.qPreset || 20);
      const cl = Math.max(1, Math.min(200, Math.round(raw || 20)));
      return maxAvail > 0 ? Math.min(cl, maxAvail) : cl;
    }

    function drawModal() {
      const fsSub = isTelegramMiniApp ? "Hide the Telegram bar while you practise" : "Distraction-free full screen mode";
      bd.innerHTML = `
        <div class="v28-cfg-card">
          <div class="v28-cfg-head">
            <div>
              <h2 class="v28-cfg-title">Start practice</h2>
              <div class="v28-cfg-sub">${esc(opts.label || "Custom practice")}</div>
            </div>
            <button type="button" class="v28-cfg-x" id="v28-cfg-x">✕</button>
          </div>

          <div class="v28-sec-group">
            <div class="v28-sec-lbl">QUESTIONS</div>
            <div class="v28-seg-track">
              ${["10", "20", "30", "50", "100", "custom"].map((v) => `
                <button type="button" class="v28-seg-opt ${_cfg.qPreset === v ? "active" : ""}" data-qp="${v}">
                  ${v === "custom" ? "Custom" : v}
                </button>`).join("")}
            </div>
            ${_cfg.qPreset === "custom" ? `
              <div class="v28-sub-panel">
                <span class="xs bold" style="color:#4f46e5">Custom Questions (1 – ${Math.min(200, Math.max(1, maxAvail))})</span>
                <div class="v28-custom-stepper">
                  <button type="button" class="v28-step-btn" id="v28-cq-dn">−5</button>
                  <input type="number" min="1" max="200" class="v28-num-inp" id="v28-cq-inp" value="${_cfg.customCount}" />
                  <button type="button" class="v28-step-btn" id="v28-cq-up">+5</button>
                </div>
              </div>` : ""}
          </div>

          <div class="v28-sec-group">
            <div class="v28-sec-lbl">TIMER</div>
            <div class="v28-seg-track">
              <button type="button" class="v28-seg-opt ${_cfg.timerMode === "off" ? "active" : ""}" data-tm="off">Off</button>
              <button type="button" class="v28-seg-opt ${_cfg.timerMode === "per_question" ? "active" : ""}" data-tm="per_question">Per question</button>
              <button type="button" class="v28-seg-opt ${_cfg.timerMode === "whole_set" ? "active" : ""}" data-tm="whole_set">Whole set</button>
            </div>
            ${_cfg.timerMode === "per_question" ? `
              <div class="v28-sub-panel">
                <span class="xs bold muted">Seconds / question:</span>
                <div class="v28-mini-pills">
                  ${[15, 30, 45, 60, 90, 120].map((sec) => `<button type="button" class="v28-mpill ${_cfg.perQuestionSec === sec ? "active" : ""}" data-pq="${sec}">${sec}s</button>`).join("")}
                </div>
              </div>` : ""}
            ${_cfg.timerMode === "whole_set" ? `
              <div class="v28-sub-panel">
                <span class="xs bold muted">Total minutes:</span>
                <div class="v28-mini-pills">
                  ${[5, 10, 15, 20, 30, 45, 60].map((mn) => `<button type="button" class="v28-mpill ${_cfg.wholeSetMin === mn ? "active" : ""}" data-ws="${mn}">${mn}m</button>`).join("")}
                </div>
              </div>` : ""}
          </div>

          <div class="v28-sec-group">
            <div class="v28-sec-lbl">SHOW ANSWERS</div>
            <div class="v28-seg-track">
              <button type="button" class="v28-seg-opt ${_cfg.showAnswers === "each" ? "active" : ""}" data-sa="each">After each question</button>
              <button type="button" class="v28-seg-opt ${_cfg.showAnswers === "end" ? "active" : ""}" data-sa="end">At the end</button>
            </div>
          </div>

          <div class="v28-fs-row" id="v28-fs-row">
            <div>
              <div class="bold" style="font-size:15px">Full screen</div>
              <div class="muted xs" style="margin-top:2px">${esc(fsSub)}</div>
            </div>
            <span class="v28-switch ${_cfg.fullScreen ? "on" : ""}"></span>
          </div>

          <button type="button" class="v28-start-btn" id="v28-cfg-start">
            Start${_cfg.qPreset === "custom" ? ` (${effCount()} Qs)` : ""}
          </button>
        </div>`;

      $("v28-cfg-x").onclick = closeConfigModal;
      bd.querySelectorAll("[data-qp]").forEach((b) => { b.onclick = () => { haptic("light"); _cfg.qPreset = b.dataset.qp; drawModal(); if (b.dataset.qp === "custom") $("v28-cq-inp")?.focus(); }; });
      $("v28-cq-dn")?.addEventListener("click", () => { _cfg.customCount = Math.max(1, Number(_cfg.customCount || 20) - 5); drawModal(); });
      $("v28-cq-up")?.addEventListener("click", () => { _cfg.customCount = Math.min(200, Number(_cfg.customCount || 20) + 5); drawModal(); });
      $("v28-cq-inp")?.addEventListener("input", (e) => {
        const v = parseInt(e.target.value || "1", 10);
        if (!isNaN(v)) { _cfg.customCount = Math.max(1, Math.min(200, v)); const sb = $("v28-cfg-start"); if (sb) sb.textContent = `Start (${effCount()} Qs)`; }
      });
      bd.querySelectorAll("[data-tm]").forEach((b) => { b.onclick = () => { haptic("light"); _cfg.timerMode = b.dataset.tm; drawModal(); }; });
      bd.querySelectorAll("[data-pq]").forEach((b) => { b.onclick = () => { _cfg.perQuestionSec = Number(b.dataset.pq); drawModal(); }; });
      bd.querySelectorAll("[data-ws]").forEach((b) => { b.onclick = () => { _cfg.wholeSetMin = Number(b.dataset.ws); drawModal(); }; });
      bd.querySelectorAll("[data-sa]").forEach((b) => { b.onclick = () => { haptic("light"); _cfg.showAnswers = b.dataset.sa; drawModal(); }; });
      $("v28-fs-row").onclick = () => { haptic("light"); _cfg.fullScreen = !_cfg.fullScreen; drawModal(); };

      $("v28-cfg-start").onclick = async () => {
        const btn = $("v28-cfg-start");
        btn.disabled = true; btn.textContent = "⏳ Loading Questions...";
        const reqCount = _cfg.qPreset === "custom" ? Math.max(1, Math.min(200, Number(_cfg.customCount || 20))) : Number(_cfg.qPreset);
        try {
          let data;
          if (opts.specialMode) {
            data = await api("/api/v28/practice/special_start", {
              method: "POST",
              body: { mode: opts.specialMode, count: reqCount, track },
            });
          } else {
            data = await api("/api/v28/practice/start", {
              method: "POST",
              body: {
                selections: (opts.selections || []).map((s) => ({ subject: s.subject, chapter: s.chapter })),
                count: reqCount,
                track,
              },
            });
          }
          closeConfigModal();
          launchLivePracticeRunner({
            title: data.title || opts.label || "Practice",
            track: data.track || track,
            startOpts: opts,
            settings: Object.assign({}, _cfg),
            questions: data.questions || [],
            chaptersCount: data.chapters_count || 1,
          }, false);
        } catch (err) {
          if (String(err.message || "").toLowerCase().includes("pass")) {
            closeConfigModal();
            _v58OpenPassPrompt(err.message);
          } else {
            toast("❌ " + err.message);
            btn.disabled = false; btn.textContent = "Start";
          }
        }
      };
    }

    drawModal();
  }

  // ============================================================================
  // 4) ACTIVE PRACTICE QUESTION SCREEN (54794.jpg + FLASH QUIZ FX + 54795.png LEAVE SHEET)
  // ============================================================================
  function launchLivePracticeRunner(initState, isResumed = false) {
    stopRunTimer();
    const qs = initState.questions || [];
    if (!qs.length) { toast("No questions available."); return; }

    const settings = initState.settings || Object.assign({}, _cfg);
    enterFullScreenIfRequested(settings.fullScreen);

    _run = {
      title: initState.title || "Practice",
      track: initState.track || _track,
      startOpts: initState.startOpts || null,
      settings,
      questions: qs,
      chaptersCount: initState.chaptersCount || 1,
      idx: isResumed ? Math.min(qs.length - 1, Number(initState.idx || 0)) : 0,
      answers: isResumed ? Object.assign({}, initState.answers || {}) : {},
      revealed: isResumed ? Object.assign({}, initState.revealed || {}) : {},
      streak: isResumed ? Number(initState.streak || 0) : 0,
      bestStreak: isResumed ? Number(initState.bestStreak || 0) : 0,
      elapsedSec: isResumed ? Number(initState.elapsedSec || 0) : 0,
      qTotalSec: settings.timerMode === "per_question" ? Number(settings.perQuestionSec || 60) : 0,
      qRemSec: isResumed && initState.qRemSec ? Number(initState.qRemSec) : (settings.timerMode === "per_question" ? Number(settings.perQuestionSec || 60) : 0),
      setTotalSec: settings.timerMode === "whole_set" ? Number(settings.wholeSetMin || 30) * 60 : 0,
      setRemSec: isResumed && initState.setRemSec ? Number(initState.setRemSec) : (settings.timerMode === "whole_set" ? Number(settings.wholeSetMin || 30) * 60 : 0),
      finished: false,
      reviewFilter: "all",
    };

    const portal = ensurePortal();
    portal.classList.remove("hidden");

    function updateTimerUI() {
      const chip = $("v31-live-timer");
      const bar = $("v31-top-fill");
      if (!_run) return;
      if (_run.settings.timerMode === "per_question") {
        const pct = _run.qTotalSec > 0 ? Math.max(0, (_run.qRemSec / _run.qTotalSec) * 100) : 0;
        if (chip) { chip.textContent = `⏱ ${formatMMSS(_run.qRemSec)}`; chip.classList.toggle("urgent", _run.qRemSec <= 10); }
        if (bar) { bar.style.width = `${pct}%`; bar.classList.toggle("warn", pct <= 35 && _run.qRemSec > 10); bar.classList.toggle("danger", _run.qRemSec <= 10); }
      } else if (_run.settings.timerMode === "whole_set") {
        const pct = _run.setTotalSec > 0 ? Math.max(0, (_run.setRemSec / _run.setTotalSec) * 100) : 0;
        if (chip) { chip.textContent = `⏱ ${formatMMSS(_run.setRemSec)}`; chip.classList.toggle("urgent", _run.setRemSec <= 60); }
        if (bar) { bar.style.width = `${pct}%`; bar.classList.toggle("warn", pct <= 25 && _run.setRemSec > 60); bar.classList.toggle("danger", _run.setRemSec <= 60); }
      } else if (chip) {
        chip.textContent = `⏱ ${formatMMSS(_run.elapsedSec)}`;
      }
    }

    function openLeavePracticeSheet() {
      if (!_run) return;
      haptic("light");
      const ansCnt = Object.keys(_run.answers).length;
      const totCnt = _run.questions.length;

      openBottomSheet(`
        <h3 class="v31-sheet-title">Leave practice?</h3>
        <p class="v31-sheet-sub">${ansCnt} of ${totCnt} answered. Your progress is saved — you can resume anytime.</p>
        <div class="stack" style="gap:9px;margin-top:4px">
          <button type="button" class="v31-sheet-btn-pri" id="v31-lv-finish">Finish &amp; see result</button>
          <button type="button" class="v31-sheet-btn-soft" id="v31-lv-save">Save and exit</button>
          <button type="button" class="v31-sheet-btn-txt" id="v31-lv-keep">Keep going</button>
        </div>`);

      $("v31-lv-keep").onclick = closeBottomSheet;
      $("v31-lv-finish").onclick = () => { closeBottomSheet(); finishPracticeNow(); };
      $("v31-lv-save").onclick = async () => {
        const btn = $("v31-lv-save");
        btn.disabled = true; btn.textContent = "⏳ Saving...";
        try {
          await api("/api/v28/practice/pause", {
            method: "POST",
            body: {
              title: _run.title,
              track: _run.track,
              answered_count: ansCnt,
              total_questions: totCnt,
              idx: _run.idx,
              answers: _run.answers,
              revealed: _run.revealed,
              streak: _run.streak,
              bestStreak: _run.bestStreak,
              elapsedSec: _run.elapsedSec,
              qRemSec: _run.qRemSec,
              setRemSec: _run.setRemSec,
              settings: _run.settings,
              chaptersCount: _run.chaptersCount,
              questions: _run.questions,
            },
          });
          toast("💾 Progress saved — resume anytime from Practice!");
          closePortal(true);
        } catch (err) {
          toast("❌ " + err.message);
          closePortal(true);
        }
      };
    }

    function finishPracticeNow() {
      if (!_run || _run.finished) return;
      _run.finished = true;
      stopRunTimer();

      let cor = 0, wrg = 0, skp = 0;
      const reviewItems = [];
      const mathAnswers = [];

      _run.questions.forEach((q, i) => {
        const ans = _run.answers[i];
        let status = "skipped";
        if (ans === undefined || ans === null) {
          skp++;
        } else if (Number(ans) === Number(q.correct_index)) {
          cor++;
          status = "right";
          if (q.subject === "Mathematics") mathAnswers.push({ question_id: q.id, chapter: q.chapter, is_correct: true });
        } else {
          wrg++;
          status = "wrong";
          if (q.subject === "Mathematics") mathAnswers.push({ question_id: q.id, chapter: q.chapter, is_correct: false });
        }
        reviewItems.push({
          id: q.id,
          subject: q.subject,
          chapter: q.chapter,
          text: q.text,
          options: q.options || [],
          image_url: q.image_url || "",
          selected_label: (ans !== undefined && ans !== null) ? `(${"ABCD"[ans]}) ${q.options[ans] || ""}` : "Skipped",
          correct_label: `(${"ABCD"[q.correct_index]}) ${q.options[q.correct_index] || ""}`,
          explanation: q.explanation || "",
          status,
        });
      });

      api("/api/v28/practice/finish", {
        method: "POST",
        body: {
          title: _run.title,
          exam_track: _run.track,
          total_questions: _run.questions.length,
          correct_count: cor,
          wrong_count: wrg,
          skipped_count: skp,
          time_taken_seconds: _run.elapsedSec,
          timer_mode: _run.settings.timerMode,
          show_answers: _run.settings.showAnswers,
          chapters_count: _run.chaptersCount,
          review_items: reviewItems,
          math_answers: mathAnswers,
        },
      }).catch(() => {});

      renderResultDashboard({
        title: _run.title,
        track: _run.track,
        correct: cor,
        wrong: wrg,
        skipped: skp,
        elapsedSec: _run.elapsedSec,
        bestStreak: _run.bestStreak,
        items: reviewItems,
        rawQuestions: _run.questions,
        answersMap: _run.answers,
        startOpts: _run.startOpts,
        settings: _run.settings,
      });
    }

    function goQuestion(nextIdx) {
      if (!_run) return;
      if (nextIdx >= _run.questions.length) { finishPracticeNow(); return; }
      if (nextIdx < 0) return;
      _run.idx = nextIdx;
      if (_run.settings.timerMode === "per_question") _run.qRemSec = _run.qTotalSec;
      renderQuestionScreen();
    }

    function renderQuestionScreen() {
      if (!_run) return;
      const q = _run.questions[_run.idx];
      const chosen = _run.answers[_run.idx];
      const isEach = _run.settings.showAnswers === "each";
      const isRevealed = isEach && !!_run.revealed[_run.idx];
      const hasTimer = _run.settings.timerMode === "per_question" || _run.settings.timerMode === "whole_set";
      const progPct = Math.round(((_run.idx + 1) / _run.questions.length) * 100);
      const isLast = _run.idx + 1 >= _run.questions.length;
      const canNext = chosen !== undefined || isRevealed;

      portal.innerHTML = `
        <div class="v31-run-wrap">
          <!-- CLEAN TOP BAR (EXACT 54794.jpg: X | Progress + 1/20 | Timer | Bookmark | Flag) -->
          <div class="v31-run-topbar">
            <button type="button" class="v28-cfg-x" id="v31-run-close" title="Leave practice">✕</button>
            <div class="v31-run-prog-col">
              <div class="v31-thin-track">
                <div class="v31-thin-fill ${hasTimer ? "timer-fill" : ""}" id="v31-top-fill" style="width:${hasTimer ? 100 : progPct}%"></div>
              </div>
              <div style="display:flex;align-items:center;gap:8px">
                <span class="xs bold muted">${_run.idx + 1} / ${_run.questions.length}</span>
                ${_run.streak >= 2 ? `<span class="v30-streak-pill" id="v30-streak-pill">🔥 ${_run.streak}x</span>` : ""}
              </div>
            </div>
            <div style="display:flex;align-items:center;gap:4px">
              ${hasTimer ? `<span class="v31-timer-pill" id="v31-live-timer">⏱ 00:00</span>` : `<span class="v31-timer-pill" id="v31-live-timer" style="background:transparent;color:#64748b">⏱ 00:00</span>`}
              <button type="button" class="v31-ico-btn ${q.is_saved ? "saved" : ""}" id="v31-bm-btn" title="Save question">${q.is_saved ? SVG_ICONS.bmFill : SVG_ICONS.bm}</button>
              <button type="button" class="v31-ico-btn ${q.is_flagged ? "flagged" : ""}" id="v31-flag-btn" title="Report / Flag issue">${SVG_ICONS.flag}</button>
              <button type="button" class="v31-ico-btn" id="v31-snd-btn" title="Sound" style="font-size:14px">${_soundOn ? "🔊" : "🔇"}</button>
            </div>
          </div>

          <!-- QUESTION CARD -->
          <div class="v31-q-card">
            <div style="display:flex;align-items:center;flex-wrap:wrap;gap:8px">
              <span class="v31-subj-tag">${esc(q.subject)}</span>
              <span class="xs bold muted">${esc(q.chapter)}</span>
            </div>
            <div style="font-size:16px;line-height:1.65;font-weight:600;color:var(--text);white-space:pre-line">${esc(q.text)}</div>
            ${q.image_url ? `<img src="${esc(q.image_url)}" style="max-width:100%;max-height:270px;border-radius:12px;border:1px solid var(--border);align-self:center" />` : ""}
          </div>

          <!-- 4 OPTIONS WITH FLASH QUIZ CLICK ANIMATIONS -->
          <div class="stack" style="gap:9px">
            ${(q.options || []).map((opt, oi) => {
              let cls = "";
              let bTxt = "ABCD"[oi];
              if (isRevealed) {
                if (oi === q.correct_index) {
                  cls = (chosen !== undefined && Number(chosen) === oi) ? "v30-flash-correct" : "v30-reveal-correct";
                  bTxt = "✓";
                } else if (chosen !== undefined && Number(chosen) === oi) {
                  cls = "v30-flash-wrong";
                  bTxt = "✕";
                }
              } else if (chosen !== undefined && Number(chosen) === oi) {
                cls = "selected";
              }
              return `
                <button type="button" class="v31-opt-btn ${cls}" data-ro="${oi}" ${isRevealed ? "disabled" : ""}>
                  <span class="v31-opt-badge">${bTxt}</span>
                  <span style="line-height:1.5">${esc(opt)}</span>
                </button>`;
            }).join("")}
          </div>

          <div id="v31-exp-slot">
            ${isRevealed ? `
              <div class="v31-exp-card">
                <div class="bold small" style="margin-bottom:4px;color:${Number(chosen) === Number(q.correct_index) ? "#10b981" : "#ef4444"}">
                  ${Number(chosen) === Number(q.correct_index) ? "✅ Correct! (+4 marks)" : `❌ Incorrect (−1 mark) · Correct: (${"ABCD"[q.correct_index]})`}
                </div>
                ${q.explanation ? `<div><b>Explanation:</b> ${esc(q.explanation)}</div>` : ""}
              </div>` : ""}
          </div>

          <!-- CLEAN BOTTOM ACTION ROW (NO "null" TEXT!) -->
          <div style="display:flex;align-items:center;gap:10px;margin-top:4px">
            ${_run.idx > 0 ? `<button type="button" class="v31-skip-btn" id="v31-prev-q" style="width:auto;padding:15px 18px">←</button>` : ""}
            <button type="button" class="v31-skip-btn ${canNext ? "primary" : ""}" id="v31-next-q" style="flex:1">
              ${isLast ? (canNext ? "Finish & see result" : "Skip & finish") : (canNext ? "Next →" : "Skip")}
            </button>
          </div>
        </div>`;

      updateTimerUI();

      // Wire Leave Practice Bottom Sheet (54795.png!)
      $("v31-run-close").onclick = openLeavePracticeSheet;
      $("v31-prev-q")?.addEventListener("click", () => goQuestion(_run.idx - 1));
      $("v31-next-q").onclick = () => goQuestion(_run.idx + 1);

      // Wire Bookmark (Saved Questions)
      $("v31-bm-btn").onclick = async () => {
        haptic("light");
        try {
          const r = await api("/api/v28/practice/save_question", {
            method: "POST",
            body: { question_id: q.id, subject: q.subject, chapter: q.chapter },
          });
          q.is_saved = !!r.saved;
          const b = $("v31-bm-btn");
          if (b) { b.classList.toggle("saved", q.is_saved); b.innerHTML = q.is_saved ? SVG_ICONS.bmFill : SVG_ICONS.bm; }
          toast(q.is_saved ? "🔖 Saved to Saved questions" : "Removed from Saved questions");
        } catch (err) { toast("❌ " + err.message); }
      };

      // Wire Flag / Report -> Opens Clean Report Reason Bottom Sheet (v36.1!)
      $("v31-flag-btn").onclick = () => {
        haptic("light");
        const reasons = [
          "Missing Column / Incomplete Question",
          "Wrong Answer Key",
          "Missing Diagram / Figure",
          "Typo / Duplicate Options",
          "Out of Syllabus / Confusing",
        ];
        let selReason = reasons[0];
        openBottomSheet(`
          <h3 class="v31-sheet-title">🚩 Report this question</h3>
          <p class="v31-sheet-sub">Broken or wrong questions are automatically sent to AI Auto-Edit &amp; Double-Verify.</p>
          <div class="v361-rep-chips" id="v361-rep-chips">
            ${reasons.map((rs, i) => `<button type="button" class="v361-rep-chip ${i === 0 ? "active" : ""}" data-rs="${esc(rs)}">${esc(rs)}</button>`).join("")}
          </div>
          <input type="text" class="v31-search-bar" id="v361-rep-note" placeholder="Optional details (e.g. Column II missing)..." style="margin-top:2px" />
          <div class="stack" style="gap:8px;margin-top:4px">
            <button type="button" class="v31-sheet-btn-pri" id="v361-rep-sub" style="background:linear-gradient(90deg,#ef4444,#dc2626)">🚩 Submit Report</button>
            <button type="button" class="v31-sheet-btn-txt" id="v361-rep-cancel">Cancel</button>
          </div>`);

        document.querySelectorAll("#v361-rep-chips [data-rs]").forEach((ch) => {
          ch.onclick = () => {
            selReason = ch.dataset.rs;
            document.querySelectorAll("#v361-rep-chips [data-rs]").forEach((x) => x.classList.toggle("active", x === ch));
          };
        });
        $("v361-rep-cancel").onclick = closeBottomSheet;
        $("v361-rep-sub").onclick = async () => {
          const btn = $("v361-rep-sub");
          btn.disabled = true;
          btn.textContent = "⏳ Submitting Report...";
          const details = ($("v361-rep-note")?.value || "").trim();
          try {
            const r = await api("/api/v28/practice/flag_question", {
              method: "POST",
              body: { question_id: q.id, reason: selReason, details },
            });
            q.is_flagged = true;
            const fb = $("v31-flag-btn");
            if (fb) fb.classList.add("flagged");
            closeBottomSheet();
            toast("🚩 " + (r.message || "Reported & queued for AI Auto-Edit!"));
          } catch (err) {
            toast("❌ " + err.message);
            btn.disabled = false;
            btn.textContent = "🚩 Submit Report";
          }
        };
      };

      $("v31-snd-btn").onclick = () => {
        _soundOn = !_soundOn;
        localStorage.setItem("elisha_v30_sound", _soundOn ? "1" : "0");
        $("v31-snd-btn").textContent = _soundOn ? "🔊" : "🔇";
      };

      // Wire Option Clicks with Instant Flash-Quiz Click Animations!
      portal.querySelectorAll("[data-ro]").forEach((btn) => {
        btn.onclick = () => {
          if (isRevealed) return;
          const oi = Number(btn.dataset.ro);
          if (!isEach) {
            if (_run.answers[_run.idx] === oi) delete _run.answers[_run.idx];
            else _run.answers[_run.idx] = oi;
            haptic("light");
            renderQuestionScreen();
            return;
          }

          _run.answers[_run.idx] = oi;
          _run.revealed[_run.idx] = true;
          const isCorrect = oi === Number(q.correct_index);
          if (isCorrect) { _run.streak++; if (_run.streak > _run.bestStreak) _run.bestStreak = _run.streak; }
          else _run.streak = 0;

          Array.from(portal.querySelectorAll("[data-ro]")).forEach((b) => {
            b.disabled = true;
            const bi = Number(b.dataset.ro);
            const badge = b.querySelector(".v31-opt-badge");
            if (bi === Number(q.correct_index)) {
              b.classList.add(bi === oi ? "v30-flash-correct" : "v30-reveal-correct");
              if (badge) badge.textContent = "✓";
            } else if (bi === oi) {
              b.classList.add("v30-flash-wrong");
              if (badge) badge.textContent = "✕";
            }
          });

          triggerFlashAnswerFX(btn, isCorrect, _run.streak);

          const expSlot = $("v31-exp-slot");
          if (expSlot) {
            expSlot.innerHTML = `
              <div class="v31-exp-card">
                <div class="bold small" style="margin-bottom:4px;color:${isCorrect ? "#10b981" : "#ef4444"}">
                  ${isCorrect ? "✅ Correct! (+4 marks)" : `❌ Incorrect (−1 mark) · Correct: (${"ABCD"[q.correct_index]})`}
                </div>
                ${q.explanation ? `<div><b>Explanation:</b> ${esc(q.explanation)}</div>` : ""}
              </div>`;
          }
          const nxt = $("v31-next-q");
          if (nxt) {
            nxt.classList.add("primary");
            nxt.textContent = isLast ? "Finish & see result" : "Next →";
          }
        };
      });
    }

    renderQuestionScreen();

    _runTimer = setInterval(() => {
      if (!_run || _run.finished) { stopRunTimer(); return; }
      _run.elapsedSec++;
      if (_run.settings.timerMode === "per_question") {
        if (!(_run.settings.showAnswers === "each" && _run.revealed[_run.idx])) {
          _run.qRemSec = Math.max(0, _run.qRemSec - 1);
          updateTimerUI();
          if (_run.qRemSec <= 0) { toast("⏱ Time up!"); goQuestion(_run.idx + 1); }
        }
      } else if (_run.settings.timerMode === "whole_set") {
        _run.setRemSec = Math.max(0, _run.setRemSec - 1);
        updateTimerUI();
        if (_run.setRemSec <= 0) { toast("⏱ Set time up!"); finishPracticeNow(); }
      } else {
        updateTimerUI();
      }
    }, 1000);
  }

  // ============================================================================
  // 5) RESULT SCREEN (EXACT 54798.png) + PROTECTED PDF DM BOTTOM SHEET (EXACT 54799.png!)
  // ============================================================================
  function openSavedResultReview(sessionObj) {
    const items = sessionObj.review_items || [];
    renderResultDashboard({
      title: sessionObj.title || "Practice Review",
      track: sessionObj.exam_track || _track,
      correct: Number(sessionObj.correct_count || 0),
      wrong: Number(sessionObj.wrong_count || 0),
      skipped: Number(sessionObj.skipped_count || 0),
      elapsedSec: Number(sessionObj.time_taken_seconds || 0),
      bestStreak: 0,
      items,
      rawQuestions: null,
      answersMap: {},
      startOpts: null,
      settings: Object.assign({}, _cfg),
    });
  }

  function renderResultDashboard(res) {
    const portal = ensurePortal();
    portal.classList.remove("hidden");

    const items = res.items || [];
    const tot = items.length || (res.correct + res.wrong + res.skipped) || 1;
    const score = res.correct * 4 - res.wrong;
    const maxScore = tot * 4;
    const att = res.correct + res.wrong;
    const acc = att > 0 ? Math.round((res.correct / att) * 100) : 0;
    const missedCount = res.wrong + res.skipped;
    const timeStr = formatMMSS(res.elapsedSec || 0);

    const circum = 2 * Math.PI * 52;
    const dashOff = circum * (1 - Math.max(0, Math.min(100, acc)) / 100);

    let revFilter = "all";

    function openPdfDmSheet() {
      haptic("light");
      openBottomSheet(`
        <h3 class="v31-sheet-title">Get this PDF in your chat?</h3>
        <p class="v31-sheet-sub">Question paper, answer key and detailed solutions for these ${tot} questions.</p>
        <div class="v31-sheet-info">
          <span style="flex-shrink:0;margin-top:2px;color:#4f46e5">${SVG_ICONS.lock}</span>
          <span>${isTelegramMiniApp
            ? "The PDF is sent to your chat with the bot. It is protected, so it cannot be forwarded or saved from Telegram."
            : "Your formatted A4 question paper, answer key & detailed solutions PDF will be generated for instant download."}</span>
        </div>
        <div class="stack" style="gap:8px;margin-top:4px">
          <button type="button" class="v31-sheet-btn-pri" id="v31-pdf-send-go">${SVG_ICONS.doc} <span>${isTelegramMiniApp ? "Send PDF" : "Download PDF"}</span></button>
          <a id="v31-pdf-dl-link" class="v31-sheet-btn-soft" style="display:none;text-decoration:none" target="_blank" download>⬇️ Download PDF Directly</a>
          <div class="xs muted" id="v31-pdf-st" style="text-align:center"></div>
          <button type="button" class="v31-sheet-btn-txt" id="v31-pdf-notnow">Not now</button>
        </div>`);

      $("v31-pdf-notnow").onclick = closeBottomSheet;
      $("v31-pdf-send-go").onclick = async () => {
        const btn = $("v31-pdf-send-go");
        const st = $("v31-pdf-st");
        const dl = $("v31-pdf-dl-link");
        if (!items.length) { toast("No question items available to export."); return; }
        btn.disabled = true;
        btn.innerHTML = `<span>⏳ Generating Protected PDF...</span>`;
        try {
          const out = await api("/api/v29/pdf/practice_report", {
            method: "POST",
            body: {
              title: res.title,
              exam_track: res.track,
              score,
              max_score: maxScore,
              correct: res.correct,
              wrong: res.wrong,
              skipped: res.skipped,
              accuracy_pct: acc,
              time_taken_str: timeStr,
              protect_content: true,
              items,
            },
          });
          if (out.download_url && dl) {
            dl.href = out.download_url;
            dl.download = out.filename || "ELISHA_Practice_Report.pdf";
          }
          if (out.dm_sent) {
            btn.innerHTML = `<span>✅ PDF Sent to Your Chat!</span>`;
            if (st) st.innerHTML = `<b style="color:#10b981">Protected PDF (${out.size_kb} KB) delivered to your Telegram DM.</b>`;
            toast("📄 Protected PDF sent to your Telegram DM!");
          } else {
            if (dl) dl.style.display = "inline-flex";
            btn.disabled = false;
            btn.innerHTML = `${SVG_ICONS.doc} <span>Retry Send PDF</span>`;
            if (st) st.innerHTML = `<b style="color:#d97706">${esc(out.message)}</b>`;
            if (!isTelegramMiniApp && dl) dl.click();
          }
        } catch (err) {
          btn.disabled = false;
          btn.innerHTML = `${SVG_ICONS.doc} <span>Send PDF</span>`;
          if (st) st.innerHTML = `<span style="color:#ef4444">❌ ${esc(err.message)}</span>`;
        }
      };
    }

    function drawRes() {
      const shown = items.filter((x) => revFilter === "all" || x.status === revFilter);
      const headline = acc >= 80 ? "Outstanding!" : (acc >= 50 ? "Great progress!" : "Keep going");
      const subline = acc >= 80 ? "Strong accuracy — keep pushing your speed." : "Every mistake you review is a mark you win later.";

      portal.innerHTML = `
        <div class="v31-portal-top">
          <button type="button" class="v31-back-pill" id="v31-res-back">← Back</button>
          <span class="xs bold muted">${esc(res.title)}</span>
        </div>

        <div class="v31-run-wrap">
          <div class="v31-res-hero">
            <div class="v31-ring-wrap">
              <svg class="v31-ring-svg" viewBox="0 0 120 120">
                <defs>
                  <linearGradient id="v31RingGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                    <stop offset="0%" stop-color="#6366f1"/><stop offset="100%" stop-color="#3b82f6"/>
                  </linearGradient>
                </defs>
                <circle class="v31-ring-bg" cx="60" cy="60" r="52"/>
                <circle class="v31-ring-fg" cx="60" cy="60" r="52" stroke-dasharray="${circum.toFixed(1)}" stroke-dashoffset="${dashOff.toFixed(1)}"/>
              </svg>
              <div class="v31-ring-txt">
                <span style="font-size:26px;font-weight:800;color:var(--text)">${acc}%</span>
                <span class="xs muted" style="font-weight:600">accuracy</span>
              </div>
            </div>

            <h2 style="margin:4px 0 0;font-size:26px;font-weight:800;letter-spacing:-0.025em">${headline}</h2>
            <div class="muted small" style="max-width:340px;line-height:1.45">${subline}</div>
            <div style="font-size:18px;font-weight:800;color:#d97706;margin:2px 0">
              ☆ ${score} <span class="muted" style="font-size:13.5px;font-weight:600">/ ${maxScore} pts</span>
            </div>

            <div class="v31-stat-4">
              <div class="v31-stat-box"><div class="v31-stat-v" style="color:#10b981">${res.correct}</div><div class="v31-stat-l">Correct</div></div>
              <div class="v31-stat-box"><div class="v31-stat-v" style="color:#ef4444">${res.wrong}</div><div class="v31-stat-l">Wrong</div></div>
              <div class="v31-stat-box"><div class="v31-stat-v" style="color:#d97706">${res.skipped}</div><div class="v31-stat-l">Skipped</div></div>
              <div class="v31-stat-box"><div class="v31-stat-v">${esc(timeStr)}</div><div class="v31-stat-l">Time</div></div>
            </div>

            <!-- STACKED CLEAN BUTTONS (EXACT 54798.png!) -->
            <div class="stack" style="gap:9px;width:100%;margin-top:6px">
              ${missedCount > 0 && res.rawQuestions ? `<button type="button" class="v31-sheet-btn-pri" id="v31-res-retry">↻ Retry ${missedCount} missed</button>` : ""}
              ${items.length > 0 ? `<button type="button" class="v31-sheet-btn-soft" id="v31-res-pdf">${SVG_ICONS.doc} <span>Get PDF in DM</span></button>` : ""}
              <button type="button" class="v31-sheet-btn-soft" id="v31-res-more">Practice more</button>
              <button type="button" class="v31-sheet-btn-txt" id="v31-res-home">Back to Home</button>
            </div>
          </div>

          ${items.length ? `
            <div class="row-between" style="flex-wrap:wrap;gap:8px;margin-top:10px">
              <div class="bold" style="font-size:16px">Review answers</div>
              <div class="v28-mini-pills">
                ${[["all", "All"], ["right", "✓ Right"], ["wrong", "✕ Wrong"], ["skipped", "Skipped"]].map(([k, lbl]) => `
                  <button type="button" class="v28-mpill ${revFilter === k ? "active" : ""}" data-rf="${k}">${lbl}</button>`).join("")}
              </div>
            </div>

            <div class="stack" style="gap:10px">
              ${shown.map((it, idx) => {
                const col = it.status === "right" ? "#10b981" : (it.status === "wrong" ? "#ef4444" : "#64748b");
                return `
                  <div class="v31-q-card" style="border-left:4px solid ${col}">
                    <div class="row-between">
                      <span class="xs bold" style="color:var(--primary)">Q${idx + 1} · ${esc(it.subject)}${it.chapter ? ` · ${esc(it.chapter)}` : ""}</span>
                      <span class="xs bold" style="color:${col};text-transform:uppercase">${esc(it.status)}</span>
                    </div>
                    <div style="font-size:14.5px;line-height:1.55;font-weight:600;white-space:pre-line">${esc(it.text)}</div>
                    <div class="xs"><b>Your answer:</b> <span style="color:${col};font-weight:700">${esc(it.selected_label)}</span></div>
                    <div class="xs"><b>Correct answer:</b> <span style="color:#10b981;font-weight:700">${esc(it.correct_label)}</span></div>
                    ${it.explanation ? `<div class="v31-exp-card"><b>Explanation:</b> ${esc(it.explanation)}</div>` : ""}
                  </div>`;
              }).join("")}
            </div>` : ""}
        </div>`;

      $("v31-res-back").onclick = () => closePortal(true);
      $("v31-res-more").onclick = () => closePortal(true);
      $("v31-res-home").onclick = () => { closePortal(true); navigateToSidebarHome(); };
      $("v31-res-pdf")?.addEventListener("click", openPdfDmSheet);
      $("v31-res-retry")?.addEventListener("click", () => {
        const missedQs = (res.rawQuestions || []).filter((q, i) => {
          const ans = (res.answersMap || {})[i];
          return ans === undefined || ans === null || Number(ans) !== Number(q.correct_index);
        });
        if (!missedQs.length) return;
        launchLivePracticeRunner({
          title: `Retry · ${res.title}`,
          track: res.track,
          startOpts: res.startOpts,
          settings: res.settings,
          questions: missedQs,
          chaptersCount: 1,
        }, false);
      });
      portal.querySelectorAll("[data-rf]").forEach((b) => { b.onclick = () => { revFilter = b.dataset.rf; drawRes(); }; });
    }

    drawRes();
  }

  window.__ELISHA_OPEN_PRACTICE_MIX__ = (subj, allSel) => openChapterPicker(subj, !subj, null);
  window.__ELISHA_FLASH_FX__ = triggerFlashAnswerFX;

  let rafQueued = false;
  function tick() {
    if (rafQueued) return;
    rafQueued = true;
    requestAnimationFrame(() => {
      rafQueued = false;
      const vr = $("view-root");
      if (vr && isNativePracticeView(vr)) {
        mountUnifiedPractice(vr);
      }
    });
  }

  const vr = $("view-root");
  if (vr) new MutationObserver(tick).observe(vr, { childList: true, subtree: true });
  tick();
})();
