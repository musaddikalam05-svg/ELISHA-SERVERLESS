/* ELISHA Academy Pro v12.0 — True 2-Way Live Bot Mission Control (/aikeystatus, /aiquestions, /livequestions, /qaudit, /autoquiz) */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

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

  function animateVal(el, endVal, prefix = "", suffix = "", dur = 450) {
    if (!el) return;
    const target = Number(endVal) || 0;
    if (target === 0) { el.textContent = prefix + "0" + suffix; return; }
    const startTs = performance.now();
    function step(now) {
      const t = Math.min(1, (now - startTs) / dur);
      const eased = 1 - Math.pow(1 - t, 3);
      const cur = Math.round(target * eased);
      el.textContent = prefix + cur.toLocaleString("en-IN") + suffix;
      if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  let _lastTopPts = "";
  function watchTopPointsBump() {
    const el = $("top-points");
    if (!el) return;
    const txt = el.textContent.trim();
    if (_lastTopPts && txt !== _lastTopPts) {
      const pill = el.closest(".points-pill");
      if (pill) {
        pill.classList.remove("num-bump");
        void pill.offsetWidth;
        pill.classList.add("num-bump");
      }
    }
    _lastTopPts = txt;
  }

  function openOwnerStatsResetModal() {
    const m = $("modal-root");
    if (!m) return;
    m.innerHTML = `
      <div class="modal-card">
        <div class="stack">
          <div class="row-between">
            <h3 class="section-title">🔄 Sync &amp; Reset My Owner Stats</h3>
            <button class="btn btn-ghost btn-sm" id="osr-x">✕</button>
          </div>
          <div class="muted small" style="line-height:1.5">
            Clean Sync excludes legacy group debug runs and keeps only your real Mini App stats, or Full Reset starts fresh at 0.
          </div>
          <div class="card stack" style="padding:13px;border-color:var(--primary)">
            <div class="bold small">🧹 Option 1 — Clean Sync (Recommended)</div>
            <div class="muted xs">Excludes old group test polls &amp; syncs only your clean Mini App practice stats.</div>
            <button class="btn btn-primary btn-sm" id="osr-clean-sync">🧹 Clean Sync My Stats Now</button>
          </div>
          <div class="card stack" style="padding:13px;border-color:rgba(239,68,68,0.4)">
            <div class="bold small" style="color:var(--danger)">♻️ Option 2 — Full Zero Reset</div>
            <div class="muted xs">Resets your Owner answers, accuracy, streak, mock tests, flash runs &amp; points to 0.</div>
            <button class="btn btn-danger btn-sm" id="osr-full-zero">♻️ Reset My Stats to 0</button>
          </div>
          <button class="btn btn-ghost btn-sm" id="osr-restore-grp">🔗 Re-Include Group Quiz Stats</button>
        </div>
      </div>`;
    m.classList.remove("hidden");
    m.onclick = (e) => { if (e.target === m) { m.classList.add("hidden"); m.innerHTML = ""; } };
    $("osr-x").onclick = () => { m.classList.add("hidden"); m.innerHTML = ""; };

    async function doAction(mode) {
      try {
        const r = await api("/api/owner/reset_my_stats", { method: "POST", body: { mode } });
        toast("✅ " + (r.message || "Stats synced!"));
        m.classList.add("hidden"); m.innerHTML = "";
        setTimeout(() => window.location.reload(), 400);
      } catch (e) { toast("❌ " + e.message); }
    }
    $("osr-clean-sync").onclick = () => doAction("clean_sync");
    $("osr-full-zero").onclick = () => doAction("full_reset");
    $("osr-restore-grp").onclick = () => doAction("include_group");
  }

  // ============================================================================
  // FULL-SCREEN BOT MISSION CONTROL v12.0 (2-WAY LIVE SYNC!)
  // ============================================================================
  async function openBotCommandCenter(initialTab = "livequestions") {
    haptic("medium");
    const ov = $("overlay-root");
    if (!ov) return;
    ov.classList.remove("hidden");

    let subTab = initialTab;
    let liveAutoSync = true;
    let subjectDrill = "";
    let pollTimer = null;
    let cache = { live: null, qaudit: null, keys: null, aiq: null, autoquiz: null };

    function stopPoll() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null; } }
    function closeCenter() { stopPoll(); ov.classList.add("hidden"); ov.innerHTML = ""; }

    function startPollIfNeeded() {
      stopPoll();
      if (!liveAutoSync) return;
      if (subTab === "livequestions" || subTab === "aiquestions" || subTab === "aikeystatus" || subTab === "qaudit") {
        pollTimer = setInterval(() => {
          loadTab(subTab, true, true);
        }, 10000);
      }
    }

    async function loadTab(tab, force = false, silent = false) {
      subTab = tab;
      if (!silent) {
        drawShell(`<div class="loader-wrap"><div class="spinner"></div><div class="muted">Syncing live telemetry from ELISHA Bot...</div></div>`);
      }
      try {
        if (tab === "livequestions") {
          const qs = subjectDrill ? `?subject=${encodeURIComponent(subjectDrill)}` : "";
          cache.live = await api(`/api/owner/bot/livequestions${qs}`);
          renderLiveQuestions();
        } else if (tab === "qaudit") {
          cache.qaudit = await api("/api/owner/bot/qaudit");
          renderQAudit();
        } else if (tab === "aikeystatus") {
          cache.keys = await api("/api/owner/bot/aikeystatus");
          renderAiKeys();
        } else if (tab === "aiquestions") {
          cache.aiq = await api("/api/owner/bot/aiquestions");
          renderAiQuestions();
        } else if (tab === "autoquiz") {
          cache.autoquiz = await api("/api/owner/bot/autoquiz");
          await renderAutoQuiz();
        }
        startPollIfNeeded();
      } catch (err) {
        if (!silent) {
          drawShell(`<div class="card stack"><div class="bold">Sync Notice</div><div class="muted small">${esc(err.message)}</div><button class="btn btn-soft btn-sm" id="bc-retry">🔄 Retry</button></div>`);
          $("bc-retry")?.addEventListener("click", () => loadTab(tab, true));
        }
      }
    }

    function drawShell(innerHtml) {
      const tabs = [
        ["livequestions", "📊 /livequestions"],
        ["qaudit", "🛡 /qaudit"],
        ["aikeystatus", "🔑 /aikeystatus"],
        ["aiquestions", "🧠 /aiquestions"],
        ["autoquiz", "⏱ /autoquiz"],
      ];
      ov.innerHTML = `
        <div class="overlay-header">
          <button class="btn btn-ghost btn-sm" id="bc-back">← Studio</button>
          <div class="bold">🤖 Bot Mission Control</div>
          <div class="row-wrap" style="gap:6px">
            <button class="btn btn-sm ${liveAutoSync ? "btn-primary" : "btn-ghost"}" id="bc-auto-tog" style="padding:5px 9px;font-size:11.5px">${liveAutoSync ? "🟢 Live 10s" : "⏸ Manual"}</button>
            <button class="btn btn-soft btn-sm" id="bc-refresh" style="padding:5px 9px;font-size:11.5px">🔄 Sync</button>
          </div>
        </div>
        <div class="overlay-body">
          <div class="stack">
            <div class="bc-subnav">
              ${tabs.map(([k, l]) => `<button class="bc-subbtn ${subTab === k ? "active" : ""}" data-bctab="${k}">${l}</button>`).join("")}
            </div>
            <div id="bc-content">${innerHtml}</div>
          </div>
        </div>`;
      $("bc-back").onclick = closeCenter;
      $("bc-refresh").onclick = () => loadTab(subTab, true, false);
      $("bc-auto-tog").onclick = () => {
        liveAutoSync = !liveAutoSync;
        toast(liveAutoSync ? "🟢 Auto-refresh every 10s ON" : "⏸ Auto-refresh paused");
        if (liveAutoSync) startPollIfNeeded();
        else stopPoll();
        const b = $("bc-auto-tog");
        if (b) {
          b.className = `btn btn-sm ${liveAutoSync ? "btn-primary" : "btn-ghost"}`;
          b.textContent = liveAutoSync ? "🟢 Live 10s" : "⏸ Manual";
        }
      };
      ov.querySelectorAll("[data-bctab]").forEach((b) => (b.onclick = () => loadTab(b.dataset.bctab, true, false)));
    }

    // ---- 1. /livequestions (Native Live Dashboard + Clickable Subject Chapter Drilldown!) ----
    function renderLiveQuestions() {
      const d = cache.live || {};
      const subs = d.subjects || [];
      const maxS = Math.max(1, ...subs.map((x) => x.questions || 0));
      const diff = d.difficulty || {};
      const ag = d.ai_guard || {};
      const drill = d.chapters_drill || [];
      const verifiedDisp = Math.max((ag.verified || 0) + (ag.healed || 0), ag.native_audited || 0);

      drawShell(`
        <div class="stack">
          <div class="card card-hero stack">
            <div class="row-between">
              <div>
                <div class="muted xs bold">LIVE QUESTION BANK (quiz_bot.db)</div>
                <div class="bold" id="bc-tot-q" style="font-size:32px;color:var(--primary);line-height:1.1">${Number(d.total_questions || 0).toLocaleString("en-IN")}</div>
                <div class="muted xs">Synced: ${esc(d.synced_at || "")} ${liveAutoSync ? "· 🟢 Live 10s" : ""}</div>
              </div>
              <div style="text-align:right">
                <span class="badge badge-free">+${Number(d.added_today || 0).toLocaleString("en-IN")} Today</span><br/>
                <span class="badge badge-pass" style="margin-top:5px">+${Number(d.added_7d || 0).toLocaleString("en-IN")} Last 7d</span>
              </div>
            </div>
            <div class="grid-4">
              <div class="stat-box"><div class="stat-lbl">Subjects</div><div class="stat-val">${d.total_subjects || 0}</div></div>
              <div class="stat-box"><div class="stat-lbl">Chapters</div><div class="stat-val">${d.total_chapters || 0}</div></div>
              <div class="stat-box"><div class="stat-lbl">Hard MCQs</div><div class="stat-val" style="color:var(--danger)">${Number(diff.hard || 0).toLocaleString("en-IN")}</div></div>
              <div class="stat-box"><div class="stat-lbl">AI Audited</div><div class="stat-val" style="color:#10b981">${Number(verifiedDisp).toLocaleString("en-IN")}</div></div>
            </div>
          </div>

          ${d.native_live_text ? `
            <div class="card stack" style="border-color:var(--primary)">
              <div class="row-between"><div class="bold small">📡 Native Bot /livequestions Feed</div><span class="badge badge-free">SYNCED</span></div>
              <pre class="bc-pre">${esc(d.native_live_text)}</pre>
            </div>` : ""}

          <div class="card stack">
            <div class="row-between">
              <div class="bold">📚 Subject-Wise Live Distribution <span class="muted xs">(Tap any subject for chapters)</span></div>
              ${subjectDrill ? `<button class="btn btn-ghost btn-sm" id="lq-clr-drill">Close Drilldown</button>` : ""}
            </div>
            ${subs.map((s) => `
              <div class="stack" style="gap:4px;cursor:pointer;padding:6px 8px;border-radius:10px;${subjectDrill === s.subject ? "background:var(--primary-soft)" : ""}" data-lq-sub="${esc(s.subject)}">
                <div class="row-between small">
                  <span class="bold">${esc(s.subject)} <span class="muted xs">(${s.chapters} ch${s.today_added ? ` · +${s.today_added} today` : ""})</span></span>
                  <span class="bold" style="color:${esc(s.color || "var(--primary)")}">${Number(s.questions).toLocaleString("en-IN")} Qs ›</span>
                </div>
                <div class="pbar"><div class="pbar-fill" style="width:${Math.max(4, Math.round((s.questions / maxS) * 100))}%;background:${esc(s.color || "var(--primary)")}"></div></div>
              </div>`).join("")}

            ${subjectDrill && drill.length ? `
              <div class="card stack" style="margin-top:6px;background:var(--card-2)">
                <div class="bold small">📖 ${esc(subjectDrill)} Chapters (${drill.length})</div>
                <div class="grid-2 xs">
                  ${drill.map((c) => `<div class="switch-row" style="padding:7px 10px"><span>${esc(c.chapter)}</span><b>${c.questions} Qs ${c.hard ? `(${c.hard}H)` : ""}</b></div>`).join("")}
                </div>
              </div>` : ""}
          </div>

          ${(d.formats || []).length ? `
            <div class="card stack">
              <div class="bold small">🧩 Formats &amp; Difficulty Mix</div>
              <div class="row-wrap">
                <span class="badge badge-free">Easy: ${diff.easy || 0}</span>
                <span class="badge badge-pass">Medium: ${diff.medium || 0}</span>
                <span class="badge badge-live">Hard: ${diff.hard || 0}</span>
                ${d.formats.map((f) => `<span class="badge badge-lock">${esc(f.format)}: ${f.count}</span>`).join("")}
              </div>
            </div>` : ""}

          <div class="card stack">
            <div class="bold">🆕 Latest Added Questions</div>
            ${(d.latest_questions || []).map((q) => `
              <div class="switch-row" style="align-items:flex-start">
                <div style="min-width:0;flex:1">
                  <div class="muted xs">#${q.id} · <b>${esc(q.subject)}</b> · ${esc(q.chapter)} · Ans: <b>${esc(q.correct_option)}</b></div>
                  <div class="small" style="margin-top:2px">${esc(q.question_text)}</div>
                </div>
              </div>`).join("")}
          </div>
        </div>`);

      ov.querySelectorAll("[data-lq-sub]").forEach((row) => {
        row.onclick = () => {
          subjectDrill = subjectDrill === row.dataset.lqSub ? "" : row.dataset.lqSub;
          loadTab("livequestions", true, false);
        };
      });
      $("lq-clr-drill")?.addEventListener("click", () => { subjectDrill = ""; loadTab("livequestions", true, false); });
    }

    // ---- 2. /aikeystatus (Exact 20/20 Groq Dual Pool + Gemini Pool + Cloudflare AI Mission Control!) ----
    function renderAiKeys() {
      const d = cache.keys || {};
      const poolPct = d.total_keys ? Math.round(((d.ready_keys || 0) / d.total_keys) * 100) : 0;

      drawShell(`
        <div class="stack">
          <div class="card card-hero stack">
            <div class="row-between" style="flex-wrap:wrap;gap:8px">
              <div>
                <div class="bold" style="font-size:17px">🔐 ELISHA · Live AI Key Mission Control</div>
                <div class="muted xs">
                  ${d.route_mode ? `🔀 ${esc(d.route_mode)}` : "Auto Smart Pool"}
                  ${d.active_now ? ` · ⚡ ${esc(d.active_now)}` : ""}
                </div>
              </div>
              <span class="badge ${d.native_synced ? "badge-free" : "badge-live"}">${d.native_synced ? `🟢 ${d.ready_keys}/${d.total_keys} Ready (${poolPct}%)` : "Fallback"}</span>
            </div>

            <div class="grid-4">
              <div class="stat-box"><div class="stat-lbl">Total Pool</div><div class="stat-val" style="color:var(--primary)">${d.ready_keys || 0}/${d.total_keys || 0}</div></div>
              <div class="stat-box"><div class="stat-lbl">🟠 Groq Pool</div><div class="stat-val">${d.groq_count || 0} Keys</div><div class="muted xs">TPD: ${d.groq_tpd_pct || 0}%</div></div>
              <div class="stat-box"><div class="stat-lbl">🔵 Gemini Pool</div><div class="stat-val">${d.gemini_count || 0} Keys</div><div class="muted xs">RPD: ${d.gemini_rpd_pct || 0}%</div></div>
              <div class="stat-box"><div class="stat-lbl">☁️ Cloudflare</div><div class="stat-val" style="color:${d.cloudflare_ready ? "#10b981" : "var(--muted)"}">${d.cloudflare_ready ? "Ready" : "Off"}</div></div>
            </div>

            <div class="row-wrap">
              <button class="btn btn-primary btn-sm" id="ak-probe-all">⚡ Probe All ${d.total_keys || 20} Keys Live</button>
              <button class="btn btn-soft btn-sm" id="ak-clear-cd">♻️ Clear Cooldowns</button>
              <button class="btn btn-ghost btn-sm" id="ak-cycle-rm">🔀 Cycle Route Mode</button>
            </div>
          </div>

          <!-- Exact Native Mission Control Live Readout -->
          <div class="card stack">
            <div class="row-between">
              <div class="bold small">📡 Exact Live Pool Telemetry (Synced with /aikeystatus)</div>
              <span class="muted xs">${esc(d.checked_at || "")}</span>
            </div>
            <pre class="bc-pre">${esc(d.overview_text || "No live key telemetry available.")}</pre>
          </div>

          ${d.routing_text ? `
            <details class="card" style="padding:12px">
              <summary class="bold small" style="cursor:pointer">🔀 Provider Routing Details</summary>
              <pre class="bc-pre" style="margin-top:8px">${esc(d.routing_text)}</pre>
            </details>` : ""}
        </div>`);

      $("ak-probe-all")?.addEventListener("click", async () => {
        const b = $("ak-probe-all");
        b.disabled = true; b.textContent = "⏳ Probing all 20 keys live...";
        try {
          cache.keys = await api("/api/owner/bot/aikeystatus/test", { method: "POST" });
          toast("✅ " + (cache.keys.message || "Live probe complete!"));
          renderAiKeys();
        } catch (e) { toast("❌ " + e.message); b.disabled = false; b.textContent = "⚡ Probe All Keys Live"; }
      });

      $("ak-clear-cd")?.addEventListener("click", async () => {
        cache.keys = await api("/api/owner/bot/aikeystatus/clear_cooldowns", { method: "POST" });
        toast("♻️ " + (cache.keys.message || "Cooldowns cleared!"));
        renderAiKeys();
      });

      $("ak-cycle-rm")?.addEventListener("click", async () => {
        cache.keys = await api("/api/owner/bot/aikeystatus/cycle_route", { method: "POST" });
        toast("🔀 " + (cache.keys.message || "Route updated!"));
        renderAiKeys();
      });
    }

    // ---- 3. /aiquestions (True 24x7 AI Question Engine Controls + Live Subject Progress + Instant Gen) ----
    function renderAiQuestions() {
      const d = cache.aiq || {};
      const allSubs = d.all_subjects || ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology"];
      const selSet = new Set(d.selected_subjects || []);
      const curTarget = Number(d.daily_target || 500);

      drawShell(`
        <div class="stack">
          <div class="card card-hero stack">
            <div class="row-between" style="flex-wrap:wrap;gap:8px">
              <div>
                <div class="bold" style="font-size:17px">🧠 ELISHA — 24×7 AI Question Engine</div>
                <div class="muted xs">
                  Bank: <b>${Number(d.total_questions || 0).toLocaleString("en-IN")} Qs</b> ·
                  Added Today: <b>+${Number(d.added_today || 0).toLocaleString("en-IN")}</b> ·
                  Target: <b>${curTarget}/subject</b>
                </div>
              </div>
              <button class="btn btn-sm ${d.enabled ? "btn-primary" : "btn-danger"}" id="aiq-engine-tog">
                ${d.enabled ? "🟢 AUTO GENERATION: ON" : "🔴 AUTO GENERATION: OFF"}
              </button>
            </div>

            ${d.live_header_text ? `<pre class="bc-pre">${esc(d.live_header_text)}</pre>` : ""}

            <!-- Daily Target Selector (100 / 250 / 500 / 1000) -->
            <div class="stack" style="gap:6px">
              <div class="bold xs muted">DAILY TARGET PER SUBJECT</div>
              <div class="row-wrap">
                ${[100, 250, 500, 1000].map((n) => `<button class="chip ${curTarget === n ? "active" : ""}" data-aiq-tgt="${n}">${n} / subj</button>`).join("")}
                <button class="btn btn-soft btn-sm" id="aiq-trig-now">⚡ Trigger Batch Now</button>
              </div>
            </div>

            <!-- Subject Selection Synced with Telegram /aiquestions -->
            <div class="stack" style="gap:6px">
              <div class="row-between">
                <div class="bold xs muted">ACTIVE SUBJECTS (${selSet.size}/${allSubs.length} · ${d.selected_chapters_count || 0} chapters)</div>
                <div class="row-wrap" style="gap:5px">
                  <button class="btn btn-ghost btn-sm" id="aiq-sel-all" style="padding:4px 9px;font-size:11.5px">✓ Select All</button>
                  <button class="btn btn-ghost btn-sm" id="aiq-clr-all" style="padding:4px 9px;font-size:11.5px">✕ Clear</button>
                </div>
              </div>
              <div class="row-wrap">
                ${allSubs.map((s) => `<button class="chip ${selSet.has(s) ? "active" : ""}" data-aiq-sub="${esc(s)}">${selSet.has(s) ? "✓ " : ""}${esc(s)}</button>`).join("")}
              </div>
            </div>
          </div>

          <!-- Instant On-Demand AI MCQ Generator -->
          <div class="card stack">
            <div class="bold">⚡ Instant On-Demand AI MCQ Generator</div>
            <div class="muted xs">Generate verified NEET MCQs immediately for any chapter into quiz_bot.db.</div>
            <div class="grid-2">
              <select class="input" id="aiq-gen-sub">${allSubs.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("")}</select>
              <input class="input" id="aiq-gen-ch" placeholder="Chapter Name (e.g. Genetics)" />
            </div>
            <div class="grid-2">
              <select class="input" id="aiq-gen-cnt"><option value="5">5 Questions</option><option value="10" selected>10 Questions</option><option value="15">15 Questions</option></select>
              <select class="input" id="aiq-gen-diff"><option value="hard" selected>Hard (High-Yield NEET)</option><option value="medium">Medium</option><option value="easy">Easy</option></select>
            </div>
            <button class="btn btn-primary btn-sm" id="aiq-gen-go">🚀 Generate &amp; Insert Now</button>
          </div>
        </div>`);

      async function saveAiq(body, msg) {
        cache.aiq = await api("/api/owner/bot/aiquestions/settings", { method: "POST", body });
        toast("✅ " + (msg || cache.aiq.message || "Synced!"));
        renderAiQuestions();
      }
      $("aiq-engine-tog")?.addEventListener("click", () => saveAiq({ enabled: !d.enabled }, !d.enabled ? "Auto Generation ON!" : "Auto Generation PAUSED!"));
      $("aiq-trig-now")?.addEventListener("click", () => saveAiq({ action: "trigger_now" }, "Triggered immediate AI batch!"));
      $("aiq-sel-all")?.addEventListener("click", () => saveAiq({ action: "select_all" }, "Selected all subjects!"));
      $("aiq-clr-all")?.addEventListener("click", () => saveAiq({ action: "clear_all" }, "Cleared subject selection!"));
      ov.querySelectorAll("[data-aiq-tgt]").forEach((b) => (b.onclick = () => saveAiq({ daily_target: Number(b.dataset.aiqTgt) }, `Daily target set to ${b.dataset.aiqTgt}/subject!`)));
      ov.querySelectorAll("[data-aiq-sub]").forEach((b) => (b.onclick = () => saveAiq({ toggle_subject: b.dataset.aiqSub }, `Toggled ${b.dataset.aiqSub}`)));

      $("aiq-gen-go")?.addEventListener("click", async () => {
        const ch = ($("aiq-gen-ch").value || "").trim();
        if (!ch) { toast("Enter a chapter name!"); return; }
        const b = $("aiq-gen-go");
        b.disabled = true; b.textContent = "⏳ Generating via Groq AI...";
        try {
          const r = await api("/api/owner/bot/aiquestions/generate", {
            method: "POST",
            body: { subject: $("aiq-gen-sub").value, chapter: ch, count: Number($("aiq-gen-cnt").value || 10), difficulty: $("aiq-gen-diff").value },
          });
          toast("✅ " + (r.message || "Inserted!"));
          loadTab("aiquestions", true, false);
        } catch (e) { toast("❌ " + e.message); b.disabled = false; b.textContent = "🚀 Generate & Insert Now"; }
      });
    }

    // ---- 4. /qaudit (Native Bot QB Audit Process + Hygiene + Mini App AI Guard) ----
    function renderQAudit() {
      const d = cache.qaudit || {};
      const nq = d.native_qba || {};
      const ag = d.ai_guard || {};
      const hy = d.hygiene || {};
      const pr = d.progress || {};

      drawShell(`
        <div class="stack">
          ${nq.available ? `
            <div class="card card-hero stack">
              <div class="row-between">
                <div><div class="bold" style="font-size:17px">🛡 Native Bot /qaudit Worker</div><div class="muted xs">Mode: <b>${esc(nq.mode_label || nq.mode || "Auto")}</b></div></div>
                <span class="badge ${nq.running ? "badge-free" : "badge-lock"}">${nq.running ? "🟢 RUNNING" : "⏹ STOPPED"}</span>
              </div>
              ${nq.panel_text ? `<pre class="bc-pre">${esc(nq.panel_text)}</pre>` : ""}
              <div class="row-wrap">
                <button class="btn btn-primary btn-sm" id="qba-start" ${nq.running ? "disabled" : ""}>▶ Start /qaudit</button>
                <button class="btn btn-danger btn-sm" id="qba-stop" ${!nq.running ? "disabled" : ""}>⏹ Stop</button>
                <button class="btn btn-soft btn-sm" id="qba-mode">🔀 Cycle Mode</button>
              </div>
            </div>` : ""}

          <div class="card stack">
            <div class="row-between">
              <div class="bold">🤖 Mini App AI Guard Cache</div>
              <span class="badge ${pr.running ? "badge-live" : "badge-free"}">${pr.running ? `Auditing ${pr.checked}/${pr.target}` : "READY"}</span>
            </div>
            <div class="grid-4">
              <div class="stat-box"><div class="stat-lbl">Verified</div><div class="stat-val" style="color:#10b981">${ag.verified || 0}</div></div>
              <div class="stat-box"><div class="stat-lbl">Auto-Healed</div><div class="stat-val" style="color:var(--accent)">${ag.healed || 0}</div></div>
              <div class="stat-box"><div class="stat-lbl">Blocked</div><div class="stat-val" style="color:var(--danger)">${ag.rejected || 0}</div></div>
              <div class="stat-box"><div class="stat-lbl">Duplicates</div><div class="stat-val">${hy.duplicate_stems || 0}</div></div>
            </div>
            <div class="row-wrap">
              <button class="btn btn-primary btn-sm" id="qa-run-20" ${pr.running ? "disabled" : ""}>⚡ Audit 20 Qs</button>
              <button class="btn btn-soft btn-sm" id="qa-run-50" ${pr.running ? "disabled" : ""}>🚀 Audit 50 Qs</button>
              <button class="btn btn-ghost btn-sm" id="qa-reset-rej">♻️ Clear Rejected</button>
            </div>
          </div>

          ${nq.recent_fixes ? `
            <details class="card" style="padding:12px">
              <summary class="bold small" style="cursor:pointer">📜 Recent Native /qaudit Fixes</summary>
              <pre class="bc-pre" style="margin-top:8px">${esc(nq.recent_fixes)}</pre>
            </details>` : ""}
        </div>`);

      async function ctrlQba(action) {
        cache.qaudit = await api("/api/owner/bot/qaudit/native", { method: "POST", body: { action } });
        toast("✅ " + (cache.qaudit.message || "Updated!"));
        renderQAudit();
      }
      $("qba-start")?.addEventListener("click", () => ctrlQba("start"));
      $("qba-stop")?.addEventListener("click", () => ctrlQba("stop"));
      $("qba-mode")?.addEventListener("click", () => ctrlQba("cycle_mode"));
      $("qa-run-20")?.addEventListener("click", async () => { await api("/api/owner/bot/qaudit/run", { method: "POST", body: { batch_size: 20 } }); toast("🛡 Auditing 20 Qs!"); loadTab("qaudit", true, false); });
      $("qa-run-50")?.addEventListener("click", async () => { await api("/api/owner/bot/qaudit/run", { method: "POST", body: { batch_size: 50 } }); toast("🚀 Auditing 50 Qs!"); loadTab("qaudit", true, false); });
      $("qa-reset-rej")?.addEventListener("click", async () => { await api("/api/owner/ai_guard", { method: "POST", body: { action: "clear_rejected" } }); toast("♻️ Cleared!"); loadTab("qaudit", true, false); });
    }

    // ---- 5. /autoquiz (FULL ADVANCED 2-WAY LIVE SYNC — v2 Schema + 7-Day Schedule + Alerts + Preview!) ----
    let aqSelectedDay = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"][new Date().getDay()] || "MON";
    let aqCatalog = null;
    let aqPickSub = "";
    let aqPreviewText = "";

    async function ensureAqCatalog() {
      if (aqCatalog) return aqCatalog;
      try {
        const r = await api("/api/owner/bot/autoquiz/catalog");
        aqCatalog = r.subjects || [];
        if (!aqPickSub && aqCatalog.length) aqPickSub = aqCatalog[0].subject;
      } catch (_) { aqCatalog = []; }
      return aqCatalog;
    }

    async function renderAutoQuiz() {
      const d = cache.autoquiz || {};
      const groups = d.groups || [];
      const ag = d.active_group || groups[0] || null;
      const cat = await ensureAqCatalog();

      const activeCid = ag ? ag.chat_id : "";
      const sched = (ag && ag.schedule) || {};
      const dayItems = sched[aqSelectedDay] || [];
      const curSubObj = cat.find((s) => s.subject === aqPickSub) || cat[0] || { subject: "Physics", chapters: [] };
      const curChList = curSubObj.chapters || [];

      const daysOrder = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"];

      drawShell(`
        <div class="stack">
          <!-- Master Control & Group Switcher -->
          <div class="card card-hero stack">
            <div class="row-between" style="flex-wrap:wrap;gap:8px">
              <div>
                <div class="bold" style="font-size:17px">⏱ /autoquiz — Advanced 2-Way Bot Control</div>
                <div class="muted xs">Exact live sync with Telegram /autoquiz · Synced: ${esc(d.synced_at || "")}</div>
              </div>
              <button class="btn btn-sm ${d.global_enabled ? "btn-primary" : "btn-danger"}" id="aq-global-tog">
                ${d.global_enabled ? "🟢 MASTER: ON" : "🔴 MASTER: OFF"}
              </button>
            </div>

            ${!d.ok && d.error ? `<div class="badge badge-live">${esc(d.error)}</div>` : ""}

            <div class="bold xs muted">CONFIGURED GROUPS (${groups.length}) — TAP TO MANAGE</div>
            <div class="stack" style="gap:7px">
              ${groups.map((g) => `
                <div class="aq-grp-pill ${g.chat_id === activeCid ? "active" : ""}" data-aq-select-grp="${esc(g.chat_id)}">
                  <div style="min-width:0;flex:1">
                    <div class="bold small">${g.chat_id === activeCid ? "▶ " : ""}${esc(g.group_title)}</div>
                    <div class="muted xs">ID ${esc(g.chat_id)}${g.thread_id ? ` · Topic #${g.thread_id}` : ""} · 🕒 ${esc(g.time_ist)} IST · ${g.question_count} Qs · ${g.seconds_per_question}s/Q</div>
                  </div>
                  <button class="btn btn-sm ${g.enabled ? "btn-primary" : "btn-ghost"}" data-aq-grp-tog="${esc(g.chat_id)}" data-cur="${g.enabled ? 1 : 0}">
                    ${g.enabled ? "🟢 ON" : "⚪ OFF"}
                  </button>
                </div>`).join("") || `<div class="muted small">No groups configured yet. Run /autoquizsetgroup in a Telegram group first!</div>`}
            </div>
          </div>

          ${ag ? `
            <!-- Active Group Quiz Timing & Count Settings -->
            <div class="card stack">
              <div class="row-between">
                <div>
                  <div class="bold">⚙️ Group Quiz Settings</div>
                  <div class="muted xs">${esc(ag.group_title)}</div>
                </div>
                <span class="badge ${ag.enabled ? "badge-free" : "badge-lock"}">${ag.enabled ? "GROUP ON" : "GROUP OFF"}</span>
              </div>

              <div class="grid-2">
                <div>
                  <label class="muted xs">Quiz Start Time (IST)</label>
                  <input class="input" id="aq-time" type="time" value="${esc(ag.time_ist || "19:00")}" />
                </div>
                <div>
                  <label class="muted xs">Topic / Thread ID (Optional)</label>
                  <input class="input" id="aq-thread" type="number" value="${ag.thread_id != null ? ag.thread_id : ""}" placeholder="None" />
                </div>
              </div>

              <div class="grid-3">
                <div>
                  <label class="muted xs">Questions</label>
                  <input class="input" id="aq-qcnt" type="number" min="5" max="180" value="${ag.question_count || 45}" />
                </div>
                <div>
                  <label class="muted xs">Timer (sec/Q)</label>
                  <input class="input" id="aq-spq" type="number" min="10" max="180" value="${ag.seconds_per_question || 60}" />
                </div>
                <div>
                  <label class="muted xs">Gen Lead (min)</label>
                  <input class="input" id="aq-lead" type="number" min="5" max="180" value="${ag.generation_lead_minutes || 45}" />
                </div>
              </div>

              <div class="row-wrap xs">
                <span class="muted">Quick Qs:</span>
                ${[15, 30, 45, 60, 90].map((n) => `<button class="chip ${ag.question_count === n ? "active" : ""}" style="padding:4px 10px;font-size:11.5px" data-aq-qq="${n}">${n}</button>`).join("")}
                <span class="muted" style="margin-left:6px">Timer:</span>
                ${[20, 30, 45, 60].map((s) => `<button class="chip ${ag.seconds_per_question === s ? "active" : ""}" style="padding:4px 10px;font-size:11.5px" data-aq-qt="${s}">${s}s</button>`).join("")}
              </div>

              <div>
                <label class="muted xs">Quiz Title Template</label>
                <input class="input" id="aq-title-tpl" value="${esc(ag.title_template || "{DAY} QUIZ • {DATE}")}" />
              </div>

              <button class="btn btn-primary btn-sm" id="aq-save-core">💾 Save Quiz Settings to Bot</button>
            </div>

            <!-- Smart Alert Engine Settings -->
            <div class="card stack">
              <div class="row-between">
                <div>
                  <div class="bold">🔔 Smart Alert Engine</div>
                  <div class="muted xs">Controls morning countdown alerts &amp; auto-delete on quiz start</div>
                </div>
                <button class="btn btn-sm ${ag.alerts_enabled ? "btn-primary" : "btn-ghost"}" id="aq-alerts-tog">
                  ${ag.alerts_enabled ? "🔔 Alerts ON" : "🔕 Alerts OFF"}
                </button>
              </div>

              <div class="grid-3">
                <div>
                  <label class="muted xs">1st Alert (IST)</label>
                  <input class="input" id="aq-astart" type="time" value="${esc(ag.alert_start_time_ist || "08:00")}" />
                </div>
                <div>
                  <label class="muted xs">Cadence Mode</label>
                  <select class="input" id="aq-cadence">
                    <option value="smart" ${ag.alert_cadence_mode === "smart" ? "selected" : ""}>Smart Auto</option>
                    <option value="interval" ${ag.alert_cadence_mode === "interval" ? "selected" : ""}>Fixed Interval</option>
                    <option value="single" ${ag.alert_cadence_mode === "single" ? "selected" : ""}>Single Alert</option>
                  </select>
                </div>
                <div>
                  <label class="muted xs">Interval (min)</label>
                  <input class="input" id="aq-aint" type="number" min="10" max="240" value="${ag.alert_interval_minutes || 45}" />
                </div>
              </div>

              <div class="switch-row">
                <div><div class="bold small">🧹 Auto-Delete Alerts When Quiz Starts</div><div class="muted xs">Keeps the group clean once polls begin</div></div>
                <button class="btn btn-sm ${ag.alert_delete_on_start ? "btn-primary" : "btn-ghost"}" id="aq-del-tog">${ag.alert_delete_on_start ? "ON" : "OFF"}</button>
              </div>

              <button class="btn btn-soft btn-sm" id="aq-save-alerts">💾 Save Alert Settings</button>
            </div>

            <!-- Interactive 7-Day Weekly Syllabus Schedule Editor -->
            <div class="card stack">
              <div class="row-between">
                <div><div class="bold">🗓 7-Day Weekly Schedule (${esc(aqSelectedDay)})</div><div class="muted xs">Add or remove chapters directly into live bot schedule</div></div>
                ${dayItems.length ? `<button class="btn btn-danger btn-sm" id="aq-clr-day" style="padding:4px 9px;font-size:11.5px">Clear ${esc(aqSelectedDay)}</button>` : ""}
              </div>

              <div class="aq-day-tabs">
                ${daysOrder.map((dy) => {
                  const cnt = (sched[dy] || []).length;
                  return `<button class="aq-day-btn ${aqSelectedDay === dy ? "active" : ""}" data-aq-day="${dy}"><span>${dy}</span><span class="aq-day-cnt">${cnt} ch</span></button>`;
                }).join("")}
              </div>

              <div class="stack" style="gap:6px">
                ${dayItems.length ? dayItems.map((it, idx) => `
                  <div class="aq-ch-pill">
                    <div style="min-width:0;flex:1">
                      <span class="bold" style="color:var(--primary)">${esc(it.subject)}</span> · ${esc(it.chapter)}
                    </div>
                    <button class="btn btn-ghost btn-sm" style="padding:2px 8px;font-size:11.5px;color:var(--danger)" data-aq-rm="${idx}">✕</button>
                  </div>`).join("") : `<div class="muted xs" style="text-align:center;padding:10px">No chapters scheduled for ${esc(aqSelectedDay)} yet — add below!</div>`}
              </div>

              <!-- Add Chapter to Selected Day -->
              <div class="grid-2">
                <select class="input" id="aq-add-sub">
                  ${cat.map((s) => `<option value="${esc(s.subject)}" ${s.subject === curSubObj.subject ? "selected" : ""}>${esc(s.subject)}</option>`).join("")}
                </select>
                <select class="input" id="aq-add-ch">
                  ${curChList.map((c) => `<option value="${esc(c.chapter)}">${esc(c.chapter)} (${c.questions})</option>`).join("")}
                </select>
              </div>
              <button class="btn btn-primary btn-sm" id="aq-add-go">➕ Add Chapter to ${esc(aqSelectedDay)}</button>
            </div>

            <!-- Live Preview & Action Controls -->
            <div class="card stack">
              <div class="bold small">🧪 Live Diagnostics &amp; Bot Actions</div>
              <div class="row-wrap">
                <button class="btn btn-soft btn-sm" id="aq-test-prev">🔍 Test Preview</button>
                <button class="btn btn-danger btn-sm" id="aq-cancel-runs">⏹ Cancel Pending Runs</button>
              </div>
              ${aqPreviewText ? `<pre class="bc-pre">${esc(aqPreviewText)}</pre>` : ""}
              ${d.panel_text ? `
                <details style="margin-top:4px">
                  <summary class="bold xs muted" style="cursor:pointer">📡 Native Telegram /autoquiz Status Readout</summary>
                  <pre class="bc-pre" style="margin-top:6px">${esc(d.panel_text)}${d.all_status_text ? "\n\n" + esc(d.all_status_text) : ""}</pre>
                </details>` : ""}
            </div>
          ` : ""}
        </div>`);

      async function saveAq(payload, msg) {
        cache.autoquiz = await api("/api/owner/bot/autoquiz", {
          method: "POST",
          body: Object.assign({ chat_id: activeCid }, payload),
        });
        toast("✅ " + (msg || cache.autoquiz.message || "AutoQuiz synced!"));
        renderAutoQuiz();
      }

      $("aq-global-tog")?.addEventListener("click", () => saveAq({ global_enabled: !d.global_enabled }, !d.global_enabled ? "AutoQuiz MASTER ON!" : "AutoQuiz MASTER OFF!"));
      ov.querySelectorAll("[data-aq-select-grp]").forEach((el) => {
        el.onclick = (e) => {
          if (e.target.closest("[data-aq-grp-tog]")) return;
          saveAq({ set_active_group_id: el.dataset.aqSelectGrp }, "Switched active AutoQuiz group!");
        };
      });
      ov.querySelectorAll("[data-aq-grp-tog]").forEach((b) => {
        b.onclick = (e) => {
          e.stopPropagation();
          saveAq({ chat_id: b.dataset.aqGrpTog, enabled: b.dataset.cur !== "1" }, b.dataset.cur !== "1" ? "Group AutoQuiz ON!" : "Group AutoQuiz OFF!");
        };
      });

      ov.querySelectorAll("[data-aq-qq]").forEach((b) => (b.onclick = () => { if ($("aq-qcnt")) $("aq-qcnt").value = b.dataset.aqQq; }));
      ov.querySelectorAll("[data-aq-qt]").forEach((b) => (b.onclick = () => { if ($("aq-spq")) $("aq-spq").value = b.dataset.aqQt; }));

      $("aq-save-core")?.addEventListener("click", () => saveAq({
        time_ist: $("aq-time").value || "19:00",
        thread_id: $("aq-thread").value,
        question_count: Number($("aq-qcnt").value || 45),
        seconds_per_question: Number($("aq-spq").value || 60),
        generation_lead_minutes: Number($("aq-lead").value || 45),
        title_template: $("aq-title-tpl").value || "{DAY} QUIZ • {DATE}",
      }, "Group quiz timing & count synced!"));

      $("aq-alerts-tog")?.addEventListener("click", () => saveAq({ alerts_enabled: !ag.alerts_enabled }, !ag.alerts_enabled ? "Alerts ON!" : "Alerts OFF!"));
      $("aq-del-tog")?.addEventListener("click", () => saveAq({ alert_delete_on_start: !ag.alert_delete_on_start }, "Auto-delete alerts updated!"));
      $("aq-save-alerts")?.addEventListener("click", () => saveAq({
        alert_start_time_ist: $("aq-astart").value || "08:00",
        alert_cadence_mode: $("aq-cadence").value || "smart",
        alert_interval_minutes: Number($("aq-aint").value || 45),
      }, "Alert engine settings synced!"));

      ov.querySelectorAll("[data-aq-day]").forEach((b) => (b.onclick = () => { aqSelectedDay = b.dataset.aqDay; renderAutoQuiz(); }));
      $("aq-add-sub")?.addEventListener("change", (e) => { aqPickSub = e.target.value; renderAutoQuiz(); });
      $("aq-add-go")?.addEventListener("click", () => {
        const sub = $("aq-add-sub").value;
        const ch = $("aq-add-ch").value;
        if (!sub || !ch) return;
        saveAq({ schedule_day: aqSelectedDay, schedule_action: "add", subject: sub, chapter: ch }, `Added ${ch} to ${aqSelectedDay}!`);
      });
      ov.querySelectorAll("[data-aq-rm]").forEach((b) => (b.onclick = () => saveAq({ schedule_day: aqSelectedDay, schedule_action: "remove", remove_index: Number(b.dataset.aqRm) }, `Removed from ${aqSelectedDay}`)));
      $("aq-clr-day")?.addEventListener("click", () => saveAq({ schedule_day: aqSelectedDay, schedule_action: "clear_day" }, `Cleared ${aqSelectedDay}!`));

      $("aq-test-prev")?.addEventListener("click", async () => {
        const b = $("aq-test-prev");
        b.disabled = true; b.textContent = "⏳ Loading preview...";
        try {
          const r = await api("/api/owner/bot/autoquiz/action", { method: "POST", body: { action: "test_preview", chat_id: activeCid } });
          aqPreviewText = r.preview_text || r.message || "Preview ready.";
          toast("🔍 Live AutoQuiz preview loaded!");
        } catch (e) { toast("❌ " + e.message); }
        renderAutoQuiz();
      });

      $("aq-cancel-runs")?.addEventListener("click", async () => {
        const r = await api("/api/owner/bot/autoquiz/action", { method: "POST", body: { action: "cancel_pending", chat_id: activeCid } });
        cache.autoquiz = r;
        toast("⏹ " + (r.message || "Cancelled pending runs!"));
        renderAutoQuiz();
      });
    }

    loadTab(subTab, true, false);
  }

  function enhanceOwnerStudioDom() {
    watchTopPointsBump();
    const vr = $("view-root");
    if (!vr || !vr.textContent.includes("Owner Command Studio")) return;

    const chipBar = vr.querySelector(".chip-bar");
    if (chipBar && !$("own-bot-center-chip")) {
      const btn = document.createElement("button");
      btn.id = "own-bot-center-chip";
      btn.className = "chip";
      btn.style.background = "var(--primary-soft)";
      btn.style.color = "var(--primary)";
      btn.style.borderColor = "var(--primary)";
      btn.textContent = "🤖 Bot Center";
      btn.onclick = () => openBotCommandCenter("livequestions");
      chipBar.insertBefore(btn, chipBar.children[1] || null);
    }

    const quickCard = $("ov-quick-maint")?.closest(".card");
    if (quickCard && !$("ov-bot-shortcuts-card")) {
      const box = document.createElement("div");
      box.id = "ov-bot-shortcuts-card";
      box.className = "card stack";
      box.style.borderColor = "var(--primary)";
      box.innerHTML = `
        <div class="row-between">
          <div>
            <div class="bold" style="font-size:16px">🤖 Live Bot Mission Control (2-Way Synced)</div>
            <div class="muted xs">Live /aikeystatus (20/20 keys), 24×7 /aiquestions, /livequestions, /qaudit &amp; /autoquiz.</div>
          </div>
          <div style="text-align:right">
            <div class="muted xs">TOTAL BANK</div>
            <div class="bold" id="ov-live-q-kpi" style="font-size:21px;color:var(--primary)">...</div>
          </div>
        </div>
        <div class="row-wrap">
          <button class="btn btn-primary btn-sm" data-open-bc="livequestions">📊 /livequestions</button>
          <button class="btn btn-soft btn-sm" data-open-bc="aikeystatus">🔑 /aikeystatus</button>
          <button class="btn btn-soft btn-sm" data-open-bc="aiquestions">🧠 /aiquestions</button>
          <button class="btn btn-soft btn-sm" data-open-bc="qaudit">🛡 /qaudit</button>
          <button class="btn btn-soft btn-sm" data-open-bc="autoquiz">⏱ /autoquiz</button>
          <button class="btn btn-ghost btn-sm" id="ov-reset-my-stats">🔄 Reset/Sync My Stats</button>
        </div>`;
      quickCard.parentElement.insertBefore(box, quickCard.nextSibling);
      box.querySelectorAll("[data-open-bc]").forEach((b) => (b.onclick = () => openBotCommandCenter(b.dataset.openBc)));
      $("ov-reset-my-stats").onclick = openOwnerStatsResetModal;
      api("/api/owner/bot/livequestions").then((d) => animateVal($("ov-live-q-kpi"), d.total_questions || 0, "", " Qs")).catch(() => {});
    }
  }

  const obs = new MutationObserver(enhanceOwnerStudioDom);
  obs.observe(document.body, { childList: true, subtree: true });
  enhanceOwnerStudioDom();
})();
