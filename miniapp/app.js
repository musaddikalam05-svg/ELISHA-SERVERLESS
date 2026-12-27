/* ELISHA Academy Pro v3.0 — Unified Zero-Lag SPA (Smooth Scroll, Real DPs, 10 Paid Avatars, In-App PDF Reader, Owner Command Studio) */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;

  // Safe once-only Fullscreen + Viewport Sync (NEVER traps vertical scrolling!)
  function syncViewport() {
    const vh = (tg && tg.viewportStableHeight) || window.innerHeight || document.documentElement.clientHeight;
    if (vh && vh > 220) {
      document.documentElement.style.setProperty("--tg-vh", `${vh}px`);
    }
    const topPad = (tg && tg.contentSafeAreaInset && tg.contentSafeAreaInset.top)
      || (tg && tg.safeAreaInset && tg.safeAreaInset.top) || 0;
    document.documentElement.style.setProperty("--tg-safe-top", `${Math.max(0, Number(topPad) || 0)}px`);
  }

  if (tg) {
    try {
      tg.ready();
      tg.expand();
      if (typeof tg.requestFullscreen === "function") {
        const p = tg.requestFullscreen();
        if (p && typeof p.catch === "function") p.catch(() => {});
      }
      if (typeof tg.disableVerticalSwipes === "function") tg.disableVerticalSwipes();
      if (typeof tg.onEvent === "function") {
        tg.onEvent("viewportChanged", syncViewport);
        tg.onEvent("fullscreenChanged", syncViewport);
      }
    } catch (_) {}
  }
  syncViewport();
  window.addEventListener("resize", syncViewport, { passive: true });

  const THEMES = [
    { id: "dark", name: "Dark Emerald", desc: "Deep emerald & gold night mode", dot: "#10b981" },
    { id: "light", name: "Clean Light", desc: "Crisp white & indigo daylight UI", dot: "#4f46e5" },
    { id: "midnight", name: "Midnight Indigo", desc: "Royal twilight navy-purple", dot: "#818cf8" },
    { id: "amoled", name: "AMOLED Black", desc: "True pitch black battery saver", dot: "#22c55e" },
    { id: "paper", name: "Warm Paper", desc: "Eye-care warm sepia for reading", dot: "#d97706" },
  ];

  const S = {
    tab: "home",
    boot: null,
    practiceCatalog: null,
    testsData: null,
    testFilter: "All",
    lbScope: "weekly",
    lbData: null,
    storeCat: "All",
    storeSub: "All",
    storeQ: "",
    storeItems: [],
    libQ: "",
    libItems: [],
    ownerSubTab: "overview",
    ownerData: null,
    userSearch: "",
    userFilter: "all",
    payFilter: "pending",
    uiScale: "normal",
    pomo: { running: false, sec: 25 * 60, total: 25 * 60, timer: null, subject: "Physics" },
  };

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");


  function triggerPageAnim(el = $("view-root")) {
    if (!el) return;
    el.classList.remove("page-anim");
    void el.offsetWidth;
    el.classList.add("page-anim");
  }

  function animateCountUp(el, target, opts = {}) {
    if (!el) return;
    const end = Number(target) || 0;
    const prefix = opts.prefix || "";
    const suffix = opts.suffix || "";
    const fmt = opts.locale !== false;
    const dur = opts.duration || 480;
    if (end === 0) {
      el.textContent = prefix + "0" + suffix;
      return;
    }
    const startTs = performance.now();
    function step(now) {
      const t = Math.min(1, (now - startTs) / dur);
      const eased = 1 - Math.pow(1 - t, 3);
      const cur = Math.round(end * eased);
      el.textContent = prefix + (fmt ? cur.toLocaleString("en-IN") : String(cur)) + suffix;
      if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  function runDataCountAnimations(scope = document) {
    scope.querySelectorAll("[data-count-to]").forEach((el) => {
      const val = Number(el.dataset.countTo || 0);
      animateCountUp(el, val, {
        prefix: el.dataset.countPrefix || "",
        suffix: el.dataset.countSuffix || "",
        duration: Number(el.dataset.countDur || 520),
      });
    });
  }

  function spawnScorePop(text, good = true) {
    const el = document.createElement("div");
    el.className = "score-pop-float";
    el.textContent = text;
    if (!good) {
      el.style.color = "var(--danger)";
      el.style.textShadow = "0 4px 14px rgba(244,63,94,0.4)";
    }
    el.style.left = `${Math.round(window.innerWidth * 0.5 - 30)}px`;
    el.style.top = `${Math.round(window.innerHeight * 0.38)}px`;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 880);
  }

  function haptic(type = "light") {
    try { if (tg && tg.HapticFeedback) tg.HapticFeedback.impactOccurred(type); } catch (_) {}
  }

  function toast(msg, ms = 2700) {
    const root = $("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, ms);
  }

  function getAuthHeaders(extra = {}) {
    const h = Object.assign({}, extra);
    if (tg && tg.initData) {
      h["X-Telegram-Init-Data"] = tg.initData;
    } else {
      const qs = new URLSearchParams(window.location.search);
      if (qs.get("dev_uid")) h["X-Dev-User-Id"] = qs.get("dev_uid");
      if (qs.get("owner_key")) h["X-Owner-Key"] = qs.get("owner_key");
    }
    return h;
  }

  function authQuerySuffix() {
    if (tg && tg.initData) return `?initData=${encodeURIComponent(tg.initData)}`;
    const qs = new URLSearchParams(window.location.search);
    const p = new URLSearchParams();
    if (qs.get("dev_uid")) p.set("dev_uid", qs.get("dev_uid"));
    if (qs.get("owner_key")) p.set("owner_key", qs.get("owner_key"));
    const str = p.toString();
    return str ? `?${str}` : "";
  }

  async function api(path, opts = {}) {
    const isForm = opts.body instanceof FormData;
    const headers = getAuthHeaders(isForm ? (opts.headers || {}) : Object.assign({ "Content-Type": "application/json" }, opts.headers || {}));
    const res = await fetch(path, {
      method: opts.method || "GET",
      headers,
      body: isForm ? opts.body : (opts.body ? JSON.stringify(opts.body) : undefined),
    });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.payload = data;
      err.status = res.status;
      throw err;
    }
    return data;
  }


  const SCALES = [
    { id: "normal", label: "Balanced (Default)", desc: "Sleek, crisp & compact sizing" },
    { id: "large", label: "Large", desc: "Slightly zoomed text & cards" },
    { id: "xlarge", label: "Extra Large", desc: "Maximum reading comfort" },
  ];

  function applyScale(scale) {
    const val = ["normal", "large", "xlarge"].includes(scale) ? scale : "normal";
    S.uiScale = val;
    document.documentElement.setAttribute("data-scale", val);
  }

  async function setUiScale(scale) {
    applyScale(scale);
    if (S.boot && S.boot.user) S.boot.user.ui_scale = scale;
    try { await api("/api/user/prefs", { method: "POST", body: { ui_scale: scale } }); } catch (_) {}
  }

  function cycleZoom(dir = 1) {
    const order = ["normal", "large", "xlarge"];
    const cur = order.indexOf(S.uiScale || "large");
    const nxt = order[Math.max(0, Math.min(order.length - 1, cur + dir))];
    if (nxt !== S.uiScale) {
      setUiScale(nxt);
      toast(`🔍 Zoom: ${nxt === "xlarge" ? "Extra Large" : nxt === "large" ? "Comfortable" : "Compact"}`);
    }
  }

  function openZoomModal() {
    haptic("light");
    const cur = S.uiScale || "large";
    openModal(`
      <div class="stack">
        <div class="row-between"><h3 class="section-title">🔍 Display &amp; Text Zoom</h3><button class="btn btn-ghost btn-sm" id="zm-x">✕</button></div>
        <div class="muted small">Adjust font &amp; card zoom across Home, Practice, Questions, Tests &amp; Profile.</div>
        <div class="stack">
          ${SCALES.map((sc) => `
            <div class="switch-row" style="cursor:pointer;${cur === sc.id ? "border-color:var(--primary);background:var(--primary-soft)" : ""}" data-pick-scale="${sc.id}">
              <div><div class="bold">${sc.label}</div><div class="muted small">${sc.desc}</div></div>
              <span class="bold small">${cur === sc.id ? "✅ Active" : "Select"}</span>
            </div>`).join("")}
        </div>
      </div>`);
    $("zm-x").onclick = closeModal;
    document.querySelectorAll("[data-pick-scale]").forEach((row) => {
      row.onclick = async () => {
        await setUiScale(row.dataset.pickScale);
        toast("✅ Display zoom updated!");
        closeModal();
      };
    });
  }

  function applyTheme(theme) {
    const policy = (S.boot && S.boot.settings && S.boot.settings.theme_policy) || "user_choice";
    const isOwner = !!(S.boot && S.boot.user && S.boot.user.is_owner);
    let finalTheme = theme || "dark";
    if (!isOwner && policy !== "user_choice" && THEMES.some((t) => t.id === policy)) {
      finalTheme = policy;
    }
    document.documentElement.setAttribute("data-theme", finalTheme);
    const bgMap = { dark: "#071314", light: "#f4f5fb", midnight: "#0b1021", amoled: "#000000", paper: "#f6f1e7" };
    try {
      const c = bgMap[finalTheme] || "#071314";
      if (tg && tg.setHeaderColor) tg.setHeaderColor(c);
      if (tg && tg.setBackgroundColor) tg.setBackgroundColor(c);
    } catch (_) {}
  }

  function fmtTimeMMSS(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = sec % 60;
    return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
  }

  function getGreeting() {
    const h = new Date().getHours();
    return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
  }

  function scrollTopSmooth() {
    const sc = $("main-scroll");
    if (sc) sc.scrollTop = 0;
  }

  function renderMaintenanceScreen(msg) {
    if (typeof window.__ELISHA_HIDE_SPLASH__ === "function") window.__ELISHA_HIDE_SPLASH__();
    const sp = document.getElementById("elisha-splash");
    if (sp) sp.remove();
    const ov = $("overlay-root");
    if (ov) {
      ov.classList.remove("hidden");
      ov.style.zIndex = "9800";
      ov.style.background = "transparent";
      ov.innerHTML = `
        <div id="elisha-global-lock-screen" class="elisha-lock-notice">
          <div class="elisha-splash-orb o1"></div>
          <div class="elisha-splash-orb o2"></div>
          <div class="elisha-lock-card">
            <div class="elisha-orbit-stage">
              <div class="elisha-ring-outer"></div>
              <div class="elisha-ring-inner"></div>
              <div class="elisha-splash-logo"><img data-el-avatar="/api/avatar/bot" alt="ELISHA" /></div>
            </div>
            <div class="elisha-splash-title">✨ELISHA ACADEMY</div>
            <div class="elisha-splash-sub">✦ by 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪</div>
            <div class="elisha-lock-pill">🔒 APP LOCKED · UPDATE IN PROGRESS</div>
            <div class="elisha-lock-msg-box">
              <div class="elisha-lock-headline">${esc(msg || "The app is currently being updated. Please try again after some time.")}</div>
              <div class="elisha-lock-sub">We are upgrading features and syncing fresh study content. Please check back shortly.</div>
              <div class="elisha-lock-dots"><span></span><span></span><span></span></div>
            </div>
          </div>
        </div>`;
    }
  }

  function updateHeader() {
    if (!S.boot || S.boot.maintenance) return;
    const u = S.boot.user;
    const st = S.boot.settings || {};
    $("brand-title").textContent = st.app_name || "✨ELISHA ACADEMY";
    $("top-greet").textContent = getGreeting();
    $("top-name").textContent = u.first_name || "Scholar";
    animateCountUp($("top-points"), Number(S.boot.total_points || 0), { duration: 420 });

    // Real Bot DP
    const bImg = $("brand-logo-img");
    if (bImg) bImg.dataset.elAvatar = (S.boot.bot_avatar_url || "/api/avatar/bot") + `?t=${Math.floor(Date.now() / 60000)}`;

    // Real User DP (original Telegram DP OR equipped custom avatar)
    const av = $("top-avatar");
    const avUrl = (u.photo_url || `/api/avatar/user/${u.user_id}`) + `${(u.photo_url || "").includes("?") ? "&" : "?"}v=${encodeURIComponent(u.selected_avatar || "original")}`;
    av.innerHTML = `<img data-el-avatar="${esc(avUrl)}" alt="" />`;

    // Top Pass / Pro pill
    const payBtn = $("top-pay-btn");
    if (payBtn) {
      if (u.has_pass || u.is_owner) {
        payBtn.textContent = u.is_owner ? "✨ PRO" : (u.pass_days_left !== null && u.pass_days_left !== undefined ? `✨ PRO · ${u.pass_days_left}d` : "✨ PRO");
        payBtn.style.borderColor = "var(--primary)";
        payBtn.style.color = "var(--primary)";
      } else {
        payBtn.textContent = "💳 Pay Pass";
        payBtn.style.borderColor = "var(--accent)";
        payBtn.style.color = "var(--accent)";
      }
    }

    // STRICT OWNER-ONLY UI (Owner Studio + Ranks are 100% hidden from normal members!)
    document.querySelectorAll(".owner-only").forEach((el) => {
      el.classList.toggle("hidden", !u.is_owner);
    });

    // Owner Maintenance Banner
    const mbar = $("owner-maint-bar");
    if (u.is_owner && st.maintenance_mode) {
      mbar.innerHTML = `<div class="row-between"><span>🚧 <b>App Update Lock is ON for all members</b></span><button class="btn btn-primary btn-sm" id="quick-unlock-app">🔓 Unlock App</button></div>`;
      mbar.classList.remove("hidden");
      $("quick-unlock-app").onclick = async () => {
        await api("/api/owner/settings", { method: "POST", body: { maintenance_mode: false } });
        toast("✅ App unlocked for all members!");
        await refreshBoot();
      };
    } else {
      mbar.classList.add("hidden");
    }

    const ann = $("announcement-bar");
    if (st.announcement && st.announcement.trim()) {
      ann.textContent = "📢 " + st.announcement.trim();
      ann.classList.remove("hidden");
    } else {
      ann.classList.add("hidden");
    }
    applyTheme(u.theme || st.default_theme || "dark");
    applyScale(u.ui_scale || S.uiScale || "normal");
  }

  function setActiveNav(tab) {
    S.tab = tab;
    document.querySelectorAll(".nav-item, .bnav-item").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tab);
    });
  }

  async function refreshBoot(force = true) {
    S.boot = (typeof window.__ELISHA_GET_BOOT__ === "function") ? await window.__ELISHA_GET_BOOT__(force) : await api("/api/bootstrap");
    if (S.boot && S.boot.maintenance && !(S.boot.user && S.boot.user.is_owner)) {
      renderMaintenanceScreen(S.boot.maintenance_message);
      return false;
    }
    updateHeader();
    return true;
  }

  async function switchTab(tab) {
    if ((tab === "owner" || tab === "ranks") && !(S.boot && S.boot.user && S.boot.user.is_owner)) {
      return;
    }
    haptic("light");
    setActiveNav(tab);
    scrollTopSmooth();
    const root = $("view-root");
    root.innerHTML = `<div class="loader-wrap"><div class="spinner"></div></div>`;
    try {
      if (!S.boot || tab === "home" || tab === "profile") {
        const ok = await refreshBoot(false);
        if (!ok) return;
      }
      triggerPageAnim($("view-root"));
      if (tab === "home") renderHome();
      else if (tab === "practice") { S.practiceCatalog = await api("/api/practice/catalog"); renderPractice(); }
      else if (tab === "tests") { if (S.boot?.user?.is_owner) await window.__ELISHA_LOAD_FEATURE__?.("syllabus"); S.testsData = await api("/api/tests"); renderTests(); }
      else if (tab === "store") {
        const r = await api(`/api/store?category=${encodeURIComponent(S.storeCat)}&subject=${encodeURIComponent(S.storeSub)}&q=${encodeURIComponent(S.storeQ)}`);
        S.storeItems = r.items || [];
        renderStore();
      } else if (tab === "library") {
        const r = await api(`/api/library?q=${encodeURIComponent(S.libQ)}`);
        S.libItems = r.items || [];
        renderLibrary();
      } else if (tab === "ranks") {
        S.lbData = await api(`/api/leaderboard?scope=${encodeURIComponent(S.lbScope)}`);
        renderRanks();
      } else if (tab === "profile") {
        renderProfile();
      } else if (tab === "owner") {
        S.ownerData = await api("/api/owner/overview");
        renderOwnerStudio();
      }
    } catch (err) {
      if (err.payload && err.payload.maintenance) {
        renderMaintenanceScreen(err.message);
        return;
      }
      root.innerHTML = `<div class="card stack">
        <div class="section-title">Notice</div>
        <div class="muted">${esc(err.message)}</div>
        <div class="row-wrap">
          <button class="btn btn-soft btn-sm" id="err-retry">🔄 Retry</button>
          <button class="btn btn-primary btn-sm" id="err-pay">💳 Unlock Pass</button>
        </div>
      </div>`;
      $("err-retry")?.addEventListener("click", () => switchTab(tab));
      $("err-pay")?.addEventListener("click", () => openPayModal("pass", "practice_pass"));
    }
  }

  // ============================================================================
  // UNIFIED PAY MODAL (TELEGRAM STARS INSTANT UNLOCK + UPI QR + OPTIONAL COUPON)
  // Works for: Practice Pass, Individual Paid PDF, Extra-Paid Custom Test, Paid Avatar
  // ============================================================================

  async function openPracticePassPlansOverlay(reason = "") {
    haptic("medium");
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    ov.classList.remove("overlay-anim");
    void ov.offsetWidth;
    ov.classList.add("overlay-anim");
    ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ov-back">← Back</button><div class="bold">ELISHA Scholar Pass</div><div></div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading Scholar Pass tiers...</div></div></div>`;
    $("ov-back").onclick = closeOverlay;

    try {
      const data = await api("/api/payments/pass_plans");
      const plans = data.plans || [];
      let selectedId = (plans.find((p) => p.id === "6m") || plans[0] || {}).id || "1m";

      function drawPlans() {
        const activePlan = plans.find((p) => p.id === selectedId) || plans[0];
        ov.querySelector(".overlay-body").innerHTML = `
          <div class="plans-wrap page-anim">
            <div class="card card-hero stack" style="text-align:center;padding:20px 18px">
              <div class="elisha-pass-emblem" style="margin:0 auto;width:54px;height:54px;font-size:25px">✦</div>
              <div class="bold xs" style="letter-spacing:1.4px;color:var(--primary)">ELISHA SCHOLAR PASS</div>
              <h1 class="page-title" style="margin:0">Upgrade Your NEET Prep</h1>
              <div class="muted small" style="max-width:460px;margin:0 auto">
                ${reason ? esc(reason) + " · " : ""}One-time pass with zero auto-renewal. Unlock AI-verified MCQs, Flash Quiz speed rounds, Hard High-Yield drills &amp; full NTA mocks.
              </div>
            </div>

            <div class="row-between">
              <div class="bold">Select Your Plan</div>
              <span class="muted xs">Instant unlock via Stars or UPI QR</span>
            </div>

            <!-- Original ELISHA 2x2 Plan Grid -->
            <div class="elisha-plans-grid">
              ${plans.map((p) => {
                const isSel = p.id === selectedId;
                const tagHtml = p.tag
                  ? `<div class="elisha-plan-badge ${p.tag.includes("MAX") ? "max" : ""}">${esc(p.tag)}</div>`
                  : "";
                return `
                  <div class="elisha-plan-tile ${isSel ? "selected" : ""}" data-plan-id="${esc(p.id)}">
                    ${tagHtml}
                    <div class="row-between">
                      <div>
                        <div class="bold" style="font-size:16px">${esc(p.label)}</div>
                        <div class="muted xs">${esc(p.duration_lbl || (p.days + " Days"))} ${p.months > 1 ? `· ₹${p.per_month_inr}/mo` : ""}</div>
                      </div>
                      <div class="plan-radio">${isSel ? "✓" : ""}</div>
                    </div>
                    <div class="row-between" style="align-items:flex-end;margin-top:4px">
                      <div>
                        <div class="bold" style="font-size:22px;line-height:1">₹${p.price_inr}</div>
                        <div class="muted xs">or ${p.price_stars} ⭐ Stars</div>
                      </div>
                      <div style="text-align:right">
                        ${p.original_inr ? `<div class="plan-strike">₹${p.original_inr}</div>` : ""}
                        ${p.save_pct > 0 ? `<span class="plan-save-pill">Save ${p.save_pct}%</span>` : `<span class="badge badge-lock">Starter</span>`}
                      </div>
                    </div>
                  </div>`;
              }).join("")}
            </div>

            <button class="elisha-plan-cta" id="plan-continue-btn">
              <span class="bold" style="font-size:16px">Unlock ${esc(activePlan.label)} · ₹${activePlan.price_inr} (${activePlan.price_stars} ⭐)</span>
              <span style="font-size:12px;opacity:0.92">Valid for ${activePlan.days} days · active until ${esc(activePlan.active_until)}</span>
            </button>

            <div class="plan-perks-grid">
              <div class="plan-perk"><span>🛡</span><span>AI-Verified Practice Sets</span></div>
              <div class="plan-perk"><span>⚡</span><span>Flash Quiz Speed Rounds</span></div>
              <div class="plan-perk"><span>🔥</span><span>Hard High-Yield + Mixed</span></div>
              <div class="plan-perk"><span>📝</span><span>NTA Mocks + Deep Analysis</span></div>
            </div>
          </div>`;

        ov.querySelectorAll("[data-plan-id]").forEach((card) => {
          card.onclick = () => {
            haptic("light");
            selectedId = card.dataset.planId;
            drawPlans();
          };
        });
        $("plan-continue-btn").onclick = () => {
          openDirectCheckoutModal("pass", selectedId, `${activePlan.label} · active until ${activePlan.active_until}`);
        };
      }
      drawPlans();
    } catch (err) {
      toast(err.message);
      closeOverlay();
    }
  }

  async function openPayModal(targetType = "pass", targetId = "practice_pass", reason = "") {
    if (targetType === "pass" && (targetId === "practice_pass" || !targetId)) {
      return openPracticePassPlansOverlay(reason);
    }
    return openDirectCheckoutModal(targetType, targetId, reason);
  }

  async function openDirectCheckoutModal(targetType = "pass", targetId = "1m", reason = "") {
    haptic("medium");
    openModal(`<div class="loader-wrap"><div class="spinner"></div><div class="muted">Preparing secure checkout...</div></div>`);
    try {
      const res = await api(`/api/payments/checkout?target_type=${encodeURIComponent(targetType)}&target_id=${encodeURIComponent(targetId)}`);
      const c = res.checkout;

      // Append auth query suffix for our own backend colourful QR SVG endpoint
      let qrImgSrc = c.qr_url || "";
      if (qrImgSrc.startsWith("/api/")) {
        const sep = qrImgSrc.includes("?") ? "&" : "?";
        const authSuf = authQuerySuffix().replace(/^\?/, "");
        qrImgSrc = authSuf ? `${qrImgSrc}${sep}${authSuf}&t=${Date.now()}` : `${qrImgSrc}${sep}t=${Date.now()}`;
      }

      const starsBtn = c.stars_enabled && c.price_stars > 0
        ? `<button class="ck-stars-btn" id="pay-stars-go">
             <span>⭐ Pay ${c.price_stars} Telegram Stars</span>
             <span class="ck-stars-tag">INSTANT UNLOCK</span>
           </button>`
        : "";

      const hasUpiQr = !!(c.upi_enabled && c.price_inr > 0 && qrImgSrc);
      const dividerHtml = (starsBtn && hasUpiQr) ? `<div class="ck-or-div">OR SCAN &amp; PAY VIA UPI</div>` : "";

      // STRICT PRIVACY: UPI ID is NEVER rendered anywhere on the checkout modal!
      const qrSection = hasUpiQr
        ? `<div class="ck-qr-stage">
             <div class="bold" style="font-size:14.5px">Scan &amp; Pay <span style="color:var(--primary)">₹${c.price_inr}</span> via UPI</div>
             <div class="ck-qr-frame">
               <div class="ck-qr-inner">
                 <img id="ck-qr-img" src="${esc(qrImgSrc)}" alt="ELISHA Colourful UPI QR" crossorigin="anonymous" />
               </div>
             </div>
             <div class="ck-upi-apps">
               <span class="ck-app-chip gpay">GPay</span>
               <span class="ck-app-chip phonepe">PhonePe</span>
               <span class="ck-app-chip paytm">Paytm</span>
               <span class="ck-app-chip bhim">BHIM UPI</span>
             </div>
             <div class="row-wrap" style="justify-content:center;gap:8px">
               <button type="button" class="btn btn-soft btn-sm" id="ck-save-qr">⬇️ Save QR Image</button>
               <span class="muted xs">🔒 Amount ₹${c.price_inr} Auto-Locked</span>
             </div>
             <div class="ck-utr-box">
               <div class="bold xs muted">ALREADY PAID? ENTER 12-DIGIT UTR / REF NUMBER</div>
               <div class="ck-utr-row">
                 <input class="input" id="pay-utr-in" style="flex:1" placeholder="e.g. 633512345678" inputmode="numeric" />
                 <button type="button" class="ck-utr-btn" id="pay-utr-go">Verify →</button>
               </div>
             </div>
           </div>`
        : (c.upi_enabled && c.price_inr > 0
            ? `<div class="card muted small" style="text-align:center">UPI QR is currently being configured. Pay instantly with Telegram Stars above!</div>`
            : "");

      openModal(`
        <div class="ck-modal-wrap">
          <div class="ck-hero">
            <div class="ck-hero-top">
              <span class="ck-secure-pill">✦ SECURE CHECKOUT</span>
              <button type="button" class="ck-close-btn" id="pm-x">✕</button>
            </div>
            <div>
              <div class="ck-title">${esc(c.title)}</div>
              ${reason ? `<div class="xs" style="color:#fde047;font-weight:700;margin-top:3px">✨ ${esc(reason)}</div>` : ""}
              <div class="ck-sub" style="margin-top:4px">${esc(c.subtitle)}</div>
            </div>
            <div class="ck-price-bar">
              <div>
                <div style="font-size:11px;opacity:0.8;font-weight:700">TOTAL PAYABLE</div>
                <div style="font-size:11.5px;color:#5eead4;font-weight:700">One-time · No auto-renew</div>
              </div>
              <div class="ck-price-main">₹${c.price_inr} <span style="font-size:13px;opacity:0.8;color:#fff">or</span> ${c.price_stars} ⭐</div>
            </div>
          </div>

          ${starsBtn}
          ${dividerHtml}
          ${qrSection}

          <details class="ck-coupon-box small muted">
            <summary class="bold small" style="cursor:pointer;color:var(--text)">🎟 Have an official coupon code?</summary>
            <div class="row-wrap" style="margin-top:9px">
              <input class="input" id="pm-cp-in" style="flex:1;text-transform:uppercase" placeholder="Enter coupon code" />
              <button type="button" class="btn btn-soft btn-sm" id="pm-cp-go">Apply</button>
            </div>
          </details>
        </div>`);

      $("pm-x").onclick = closeModal;

      // Save colourful QR as crisp white PNG card (zero UPI ID text!) for single-phone Gallery Scan
      $("ck-save-qr")?.addEventListener("click", async () => {
        haptic("light");
        const img = $("ck-qr-img");
        if (!img || !img.complete) { toast("QR still loading..."); return; }
        try {
          const cv = document.createElement("canvas");
          cv.width = 720; cv.height = 840;
          const ctx = cv.getContext("2d");
          ctx.fillStyle = "#ffffff";
          ctx.fillRect(0, 0, cv.width, cv.height);
          // Top emerald-indigo banner
          const gr = ctx.createLinearGradient(0, 0, 720, 120);
          gr.addColorStop(0, "#062c2b"); gr.addColorStop(0.6, "#0d4a45"); gr.addColorStop(1, "#312e81");
          ctx.fillStyle = gr;
          ctx.fillRect(0, 0, 720, 118);
          ctx.fillStyle = "#fde047";
          ctx.font = "bold 30px sans-serif";
          ctx.textAlign = "center";
          ctx.fillText("ELISHA ACADEMY", 360, 56);
          ctx.fillStyle = "#ccfbf1";
          ctx.font = "600 20px sans-serif";
          ctx.fillText(`Scan & Pay Rs. ${c.price_inr} via any UPI App`, 360, 92);
          ctx.drawImage(img, 80, 150, 560, 560);
          ctx.fillStyle = "#475569";
          ctx.font = "bold 20px sans-serif";
          ctx.fillText("GPay  •  PhonePe  •  Paytm  •  BHIM UPI", 360, 765);
          ctx.fillStyle = "#94a3b8";
          ctx.font = "600 17px sans-serif";
          ctx.fillText("After payment, enter your 12-digit UTR in the app", 360, 802);

          const a = document.createElement("a");
          a.href = cv.toDataURL("image/png");
          a.download = `ELISHA_UPI_QR_${c.price_inr}.png`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          toast("✅ Colourful QR saved! Open GPay/PhonePe → Scan from Gallery.");
        } catch (_) {
          toast("Take a screenshot of the QR to scan from your UPI app.");
        }
      });

      $("pay-stars-go")?.addEventListener("click", async () => {
        const btn = $("pay-stars-go");
        btn.disabled = true;
        btn.innerHTML = `<span>⏳ Opening Telegram Stars...</span>`;
        try {
          const inv = await api("/api/payments/stars_invoice", {
            method: "POST",
            body: { target_type: c.target_type, target_id: c.target_id },
          });
          if (tg && tg.openInvoice && inv.invoice_url) {
            tg.openInvoice(inv.invoice_url, async (status) => {
              if (status === "paid") {
                toast("🎉 Payment successful! Unlocked immediately!");
                closeModal();
                closeOverlay();
                await refreshBoot();
                switchTab(S.tab);
              } else {
                btn.disabled = false;
                btn.innerHTML = `<span>⭐ Pay ${c.price_stars} Telegram Stars</span><span class="ck-stars-tag">INSTANT UNLOCK</span>`;
              }
            });
          } else {
            toast(inv.message || "Open inside Telegram to pay with Stars.");
            btn.disabled = false;
            btn.innerHTML = `<span>⭐ Pay ${c.price_stars} Telegram Stars</span><span class="ck-stars-tag">INSTANT UNLOCK</span>`;
          }
        } catch (err) {
          toast(err.message);
          btn.disabled = false;
          btn.innerHTML = `<span>⭐ Pay ${c.price_stars} Telegram Stars</span><span class="ck-stars-tag">INSTANT UNLOCK</span>`;
        }
      });

      $("pay-utr-go")?.addEventListener("click", async () => {
        const utrVal = ($("pay-utr-in")?.value || "").trim();
        if (utrVal.length < 6) { toast("Please enter a valid 12-digit UTR / Ref ID."); return; }
        const btn = $("pay-utr-go");
        btn.disabled = true; btn.textContent = "Verifying...";
        try {
          const r = await api("/api/payments/upi_submit", {
            method: "POST",
            body: { target_type: c.target_type, target_id: c.target_id, utr_ref: utrVal },
          });
          toast("✅ " + r.message);
          closeModal();
        } catch (err) {
          toast("❌ " + err.message);
          btn.disabled = false; btn.textContent = "Verify →";
        }
      });

      $("pm-cp-go")?.addEventListener("click", async () => {
        try {
          const r = await api("/api/coupons/redeem", { method: "POST", body: { code: $("pm-cp-in").value } });
          toast("🎉 " + r.message);
          closeModal();
          closeOverlay();
          await refreshBoot();
          switchTab(S.tab);
        } catch (err) { toast("❌ " + err.message); }
      });
    } catch (err) { toast(err.message); closeModal(); }
  }

  // ============================================================================
  // THEME PICKER MODAL (5 USER-SELECTABLE THEMES)
  // ============================================================================
  function openThemeModal() {
    haptic("light");
    const policy = (S.boot && S.boot.settings && S.boot.settings.theme_policy) || "user_choice";
    const isOwner = !!(S.boot && S.boot.user && S.boot.user.is_owner);
    if (!isOwner && policy !== "user_choice") {
      toast("Theme is currently fixed by the Owner.");
      return;
    }
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    openModal(`
      <div class="stack">
        <div class="row-between"><h3 class="section-title">🎨 Choose Your Theme</h3><button class="btn btn-ghost btn-sm" id="tm-x">✕</button></div>
        <div class="stack">
          ${THEMES.map((t) => `
            <div class="switch-row" style="cursor:pointer;${cur === t.id ? "border-color:var(--primary);background:var(--primary-soft)" : ""}" data-pick-theme="${t.id}">
              <div class="row-wrap">
                <span style="width:20px;height:20px;border-radius:50%;background:${t.dot};display:inline-block"></span>
                <div><div class="bold small">${t.name}</div><div class="muted small">${t.desc}</div></div>
              </div>
              <span class="bold small">${cur === t.id ? "✅ Active" : "Select"}</span>
            </div>`).join("")}
        </div>
      </div>`);
    $("tm-x").onclick = closeModal;
    document.querySelectorAll("[data-pick-theme]").forEach((row) => {
      row.onclick = async () => {
        const tid = row.dataset.pickTheme;
        applyTheme(tid);
        if (S.boot && S.boot.user) S.boot.user.theme = tid;
        try { await api("/api/user/prefs", { method: "POST", body: { theme: tid } }); } catch (_) {}
        toast(`🎨 Theme switched!`);
        closeModal();
      };
    });
  }

  async function openAvatarGalleryModal() {
    haptic("light");
    openModal(`<div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading avatars...</div></div>`);
    try {
      const data = await api("/api/avatars");
      const sel = data.selected_avatar || "original";
      const tiles = `
        <div class="avatar-tile ${sel === "original" ? "equipped" : ""}" data-av-id="original" data-av-unlocked="1">
          <img src="${esc(data.original_url)}" alt="Telegram DP" />
          <div class="bold small">Telegram DP</div>
          <span class="badge ${sel === "original" ? "badge-free" : "badge-lock"}">${sel === "original" ? "Equipped" : "Original · Free"}</span>
        </div>
        ${(data.avatars || []).map((a) => `
          <div class="avatar-tile ${a.equipped ? "equipped" : ""}" data-av-id="${esc(a.id)}" data-av-unlocked="${a.unlocked ? "1" : "0"}">
            <img src="${esc(a.url)}" alt="${esc(a.name)}" />
            <div class="bold small">${esc(a.name)}</div>
            <span class="badge ${a.equipped ? "badge-free" : a.unlocked ? "badge-pass" : "badge-paid"}">
              ${a.equipped ? "Equipped" : a.unlocked ? "Owned · Equip" : `🔒 ₹${a.price_inr} / ${a.price_stars}⭐`}
            </span>
          </div>`).join("")}`;

      openModal(`
        <div class="stack">
          <div class="row-between"><h3 class="section-title">🖼 Profile Picture Studio</h3><button class="btn btn-ghost btn-sm" id="av-x">✕</button></div>
          <div class="muted small">Use your Original Telegram Photo for free, or unlock any of the 10 exclusive avatars!</div>
          <div class="avatar-grid">${tiles}</div>
        </div>`);

      $("av-x").onclick = closeModal;
      document.querySelectorAll("[data-av-id]").forEach((tile) => {
        tile.onclick = async () => {
          const aid = tile.dataset.avId;
          if (tile.dataset.avUnlocked !== "1") {
            openPayModal("avatar", aid, "Unlock Custom Profile Avatar");
            return;
          }
          try {
            await api("/api/avatars/equip", { method: "POST", body: { avatar_id: aid } });
            toast("✅ Profile picture updated!");
            closeModal();
            await refreshBoot();
            if (S.tab === "profile") renderProfile();
          } catch (e) { toast(e.message); }
        };
      });
    } catch (e) { toast(e.message); closeModal(); }
  }

  // ============================================================================
  // BUILT-IN IN-APP PDF READER (PDF.JS CANVAS — NEVER REDIRECTS TO DM!)
  // ============================================================================
  async function openInAppPdfViewer(item) {
    haptic("medium");
    if (!item.can_read) {
      openPayModal("pdf", item.id, "Paid PDF (Not Included in Practice Pass)");
      return;
    }
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    const pdfUrl = `/api/pdf/file/${encodeURIComponent(item.id)}${authQuerySuffix()}`;

    if (!item.has_local_pdf) {
      ov.innerHTML = `
        <div class="overlay-header"><button class="btn btn-ghost btn-sm" id="pdf-back">← Back</button><div class="bold small">${esc(item.title)}</div><div></div></div>
        <div class="overlay-body"><div class="card stack"><div class="bold">PDF File Not Uploaded Yet</div><div class="muted small">Ask the Owner to upload the .pdf file inside Owner Studio → PDFs.</div></div></div>`;
      $("pdf-back").onclick = closeOverlay;
      return;
    }

    const storageKey = `elisha_pdf_state_${item.id}`;
    let savedState = { lastPage: 1, bookmarks: [], zoom: "fit" };
    try {
      const raw = localStorage.getItem(storageKey);
      if (raw) savedState = Object.assign(savedState, JSON.parse(raw));
    } catch (_) {}

    function persistState() {
      try { localStorage.setItem(storageKey, JSON.stringify(savedState)); } catch (_) {}
    }

    let pdfDoc = null;
    let totalPages = 0;
    let currentPage = Math.max(1, Number(savedState.lastPage) || 1);
    let zoomMode = savedState.zoom || "fit"; // "fit" or number scale (e.g. 1.0, 1.25, 1.5, 2.0)
    let readMode = "normal"; // normal | night | sepia
    let observer = null;
    let basePageWidth = 595;
    let basePageHeight = 842;
    const renderedPages = new Set();
    const renderingPages = new Set();

    function cleanupPdf() {
      if (observer) { observer.disconnect(); observer = null; }
      const pill = $("pdf-float-pill");
      if (pill) pill.remove();
      closeOverlay();
    }

    function computeScale(containerW) {
      const safeW = Math.max(280, (containerW || window.innerWidth) - 24);
      const fitScale = Math.min(2.2, safeW / Math.max(300, basePageWidth));
      if (zoomMode === "fit") return fitScale;
      return Math.max(0.65, Math.min(2.6, Number(zoomMode) || fitScale));
    }

    ov.innerHTML = `
      <div class="pdf-pro-bar">
        <div class="row-wrap" style="gap:8px;min-width:0">
          <button class="btn btn-ghost btn-sm" id="pdf-back">← Back</button>
          <div class="bold small" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:34vw">${esc(item.title)}</div>
        </div>
        <div class="pdf-pro-tools">
          <button class="btn btn-ghost btn-sm" id="pdf-zm-out" title="Zoom Out">−</button>
          <button class="btn btn-soft btn-sm" id="pdf-zm-lbl" title="Reset Fit Width">Fit</button>
          <button class="btn btn-ghost btn-sm" id="pdf-zm-in" title="Zoom In">+</button>
          <button class="btn btn-ghost btn-sm" id="pdf-bm-page" title="Bookmark Current Page">🔖</button>
          <button class="btn btn-ghost btn-sm" id="pdf-bm-list" title="Bookmarks & Jump">📑</button>
          <button class="btn btn-ghost btn-sm" id="pdf-mode-btn" title="Reading Mode">🌙</button>
        </div>
      </div>
      <div class="pdf-scroll-container" id="pdf-scroll-box">
        <div class="loader-wrap"><div class="spinner"></div><div class="muted">Opening continuous PDF reader...</div></div>
      </div>`;

    $("pdf-back").onclick = cleanupPdf;

    // Floating current-page indicator pill
    const oldPill = $("pdf-float-pill");
    if (oldPill) oldPill.remove();
    const floatPill = document.createElement("div");
    floatPill.id = "pdf-float-pill";
    floatPill.className = "pdf-floating-pill hidden";
    floatPill.innerHTML = `<span id="pdf-pg-stat">Page 1 / 1</span><button class="btn btn-soft btn-sm" id="pdf-jump-quick" style="padding:3px 9px;font-size:11.5px">Jump</button>`;
    document.body.appendChild(floatPill);

    function updateFloatPill() {
      const stat = $("pdf-pg-stat");
      if (stat) stat.textContent = `Page ${currentPage} / ${totalPages}`;
      const bmBtn = $("pdf-bm-page");
      if (bmBtn) {
        const isBm = (savedState.bookmarks || []).includes(currentPage);
        bmBtn.style.borderColor = isBm ? "var(--primary)" : "";
        bmBtn.style.color = isBm ? "var(--primary)" : "";
      }
      const zLbl = $("pdf-zm-lbl");
      if (zLbl) {
        zLbl.textContent = zoomMode === "fit" ? "Fit" : `${Math.round(Number(zoomMode) * 100)}%`;
      }
    }

    async function renderSinglePage(pNum) {
      if (!pdfDoc || renderedPages.has(pNum) || renderingPages.has(pNum)) return;
      const slot = document.getElementById(`pdf-slot-${pNum}`);
      if (!slot) return;
      renderingPages.add(pNum);
      try {
        const box = $("pdf-scroll-box");
        const sc = computeScale(box ? box.clientWidth : window.innerWidth);
        const page = await pdfDoc.getPage(pNum);
        const vp = page.getViewport({ scale: sc });
        const dpr = Math.min(window.devicePixelRatio || 1, 2);

        slot.style.width = `${Math.floor(vp.width)}px`;
        slot.style.height = `${Math.floor(vp.height)}px`;

        const canvas = document.createElement("canvas");
        canvas.width = Math.floor(vp.width * dpr);
        canvas.height = Math.floor(vp.height * dpr);
        canvas.style.width = `${Math.floor(vp.width)}px`;
        canvas.style.height = `${Math.floor(vp.height)}px`;

        slot.innerHTML = "";
        slot.appendChild(canvas);
        const tag = document.createElement("span");
        tag.className = "pdf-page-num-tag";
        tag.textContent = `${pNum} / ${totalPages}`;
        slot.appendChild(tag);

        const ctx = canvas.getContext("2d");
        ctx.scale(dpr, dpr);
        await page.render({ canvasContext: ctx, viewport: vp }).promise;
        renderedPages.add(pNum);
      } catch (_) {
      } finally {
        renderingPages.delete(pNum);
      }
    }

    function unloadFarPages(centerPage) {
      // Keep memory super lean on 200+ page PDFs (keep ±6 pages rendered)
      for (const p of Array.from(renderedPages)) {
        if (Math.abs(p - centerPage) > 6) {
          const slot = document.getElementById(`pdf-slot-${p}`);
          if (slot) {
            slot.innerHTML = `<span class="muted xs">Page ${p}</span><span class="pdf-page-num-tag">${p} / ${totalPages}</span>`;
          }
          renderedPages.delete(p);
        }
      }
    }

    function buildContinuousSlots(jumpToPage = currentPage) {
      const box = $("pdf-scroll-box");
      if (!box || !pdfDoc) return;
      if (observer) { observer.disconnect(); observer = null; }
      renderedPages.clear();
      renderingPages.clear();

      box.className = `pdf-scroll-container ${readMode === "night" ? "pdf-night" : readMode === "sepia" ? "pdf-sepia" : ""}`;
      const sc = computeScale(box.clientWidth);
      const estW = Math.floor(basePageWidth * sc);
      const estH = Math.floor(basePageHeight * sc);

      const frag = document.createDocumentFragment();
      for (let p = 1; p <= totalPages; p++) {
        const slot = document.createElement("div");
        slot.id = `pdf-slot-${p}`;
        slot.className = "pdf-page-slot";
        slot.dataset.page = String(p);
        slot.style.width = `${estW}px`;
        slot.style.height = `${estH}px`;
        slot.innerHTML = `<span class="muted xs">Loading page ${p}...</span><span class="pdf-page-num-tag">${p} / ${totalPages}</span>`;
        frag.appendChild(slot);
      }
      box.innerHTML = "";
      box.appendChild(frag);

      observer = new IntersectionObserver(
        (entries) => {
          let topVisible = null;
          for (const ent of entries) {
            const p = Number(ent.target.dataset.page || 1);
            if (ent.isIntersecting) {
              renderSinglePage(p);
              if (p + 1 <= totalPages) renderSinglePage(p + 1);
              if (topVisible === null || p < topVisible) topVisible = p;
            }
          }
          if (topVisible !== null && topVisible !== currentPage) {
            currentPage = topVisible;
            savedState.lastPage = currentPage;
            persistState();
            updateFloatPill();
            unloadFarPages(currentPage);
          }
        },
        { root: box, rootMargin: "550px 0px 550px 0px", threshold: 0.05 }
      );

      for (let p = 1; p <= totalPages; p++) {
        const el = document.getElementById(`pdf-slot-${p}`);
        if (el) observer.observe(el);
      }

      const targetEl = document.getElementById(`pdf-slot-${Math.max(1, Math.min(totalPages, jumpToPage))}`);
      if (targetEl) {
        targetEl.scrollIntoView({ behavior: "instant", block: "start" });
      }
      renderSinglePage(jumpToPage);
      if (jumpToPage + 1 <= totalPages) renderSinglePage(jumpToPage + 1);
      updateFloatPill();
    }

    function openPdfJumpAndBookmarksModal() {
      const bms = (savedState.bookmarks || []).slice().sort((a, b) => a - b);
      openModal(`
        <div class="stack">
          <div class="row-between"><h3 class="section-title">📑 Jump &amp; Bookmarks</h3><button class="btn btn-ghost btn-sm" id="pj-x">✕</button></div>
          <div class="row-wrap">
            <input class="input" id="pj-num" type="number" min="1" max="${totalPages}" value="${currentPage}" style="flex:1" placeholder="Page number (1 - ${totalPages})" />
            <button class="btn btn-primary btn-sm" id="pj-go">Go to Page</button>
          </div>
          <div class="bold small">🔍 Quick Zoom Presets</div>
          <div class="row-wrap">
            ${[["fit", "Fit Width"], [1.0, "100%"], [1.25, "125%"], [1.5, "150%"], [2.0, "200%"]].map(([zv, zl]) => `<button class="chip ${String(zoomMode) === String(zv) ? "active" : ""}" data-pzm="${zv}">${zl}</button>`).join("")}
          </div>
          <div class="bold small">🔖 Bookmarked Pages (${bms.length})</div>
          ${bms.length ? `<div class="row-wrap">${bms.map((bp) => `<button class="chip" data-pbm="${bp}">Page ${bp}</button>`).join("")}</div>` : `<div class="muted xs">Tap 🔖 on the top bar while reading to save any page.</div>`}
        </div>`);
      $("pj-x").onclick = closeModal;
      $("pj-go").onclick = () => {
        const pg = Math.max(1, Math.min(totalPages, Number($("pj-num").value) || 1));
        currentPage = pg;
        closeModal();
        const el = document.getElementById(`pdf-slot-${pg}`);
        if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
        renderSinglePage(pg);
        updateFloatPill();
      };
      document.querySelectorAll("[data-pzm]").forEach((b) => {
        b.onclick = () => {
          zoomMode = b.dataset.pzm === "fit" ? "fit" : Number(b.dataset.pzm);
          savedState.zoom = zoomMode;
          persistState();
          closeModal();
          buildContinuousSlots(currentPage);
        };
      });
      document.querySelectorAll("[data-pbm]").forEach((b) => {
        b.onclick = () => {
          const pg = Number(b.dataset.pbm);
          currentPage = pg;
          closeModal();
          const el = document.getElementById(`pdf-slot-${pg}`);
          if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
          renderSinglePage(pg);
          updateFloatPill();
        };
      });
    }

    $("pdf-zm-in").onclick = () => {
      const box = $("pdf-scroll-box");
      const cur = computeScale(box ? box.clientWidth : window.innerWidth);
      zoomMode = Math.min(2.6, +(cur + 0.25).toFixed(2));
      savedState.zoom = zoomMode;
      persistState();
      buildContinuousSlots(currentPage);
    };
    $("pdf-zm-out").onclick = () => {
      const box = $("pdf-scroll-box");
      const cur = computeScale(box ? box.clientWidth : window.innerWidth);
      zoomMode = Math.max(0.65, +(cur - 0.25).toFixed(2));
      savedState.zoom = zoomMode;
      persistState();
      buildContinuousSlots(currentPage);
    };
    $("pdf-zm-lbl").onclick = () => {
      zoomMode = "fit";
      savedState.zoom = "fit";
      persistState();
      buildContinuousSlots(currentPage);
    };
    $("pdf-bm-page").onclick = () => {
      haptic("light");
      const arr = new Set(savedState.bookmarks || []);
      if (arr.has(currentPage)) { arr.delete(currentPage); toast(`Removed bookmark for Page ${currentPage}`); }
      else { arr.add(currentPage); toast(`🔖 Bookmarked Page ${currentPage}!`); }
      savedState.bookmarks = Array.from(arr);
      persistState();
      updateFloatPill();
    };
    $("pdf-bm-list").onclick = openPdfJumpAndBookmarksModal;
    $("pdf-jump-quick").onclick = openPdfJumpAndBookmarksModal;
    $("pdf-mode-btn").onclick = () => {
      readMode = readMode === "normal" ? "night" : readMode === "night" ? "sepia" : "normal";
      $("pdf-mode-btn").textContent = readMode === "night" ? "☀️" : readMode === "sepia" ? "📄" : "🌙";
      const box = $("pdf-scroll-box");
      if (box) box.className = `pdf-scroll-container ${readMode === "night" ? "pdf-night" : readMode === "sepia" ? "pdf-sepia" : ""}`;
    };

    try {
      if (!window.pdfjsLib && typeof window.__ELISHA_ENSURE_PDFJS__ === "function") await window.__ELISHA_ENSURE_PDFJS__();
      if (!window.pdfjsLib) throw new Error("PDF engine failed to load — tap again.");
      if (!window.pdfjsLib.GlobalWorkerOptions.workerSrc) {
        window.pdfjsLib.GlobalWorkerOptions.workerSrc = window.__ELISHA_PDF_WORKER__ || "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
      }
      const resp = await fetch(pdfUrl, { headers: getAuthHeaders(), credentials: "same-origin" });
      if (!resp.ok) {
        const errTxt = await resp.text().catch(() => "");
        throw new Error(errTxt || `Could not load PDF file (HTTP ${resp.status}).`);
      }
      const buf = await resp.arrayBuffer();
      pdfDoc = await window.pdfjsLib.getDocument({ data: buf }).promise;
      totalPages = pdfDoc.numPages;
      const p1 = await pdfDoc.getPage(1);
      const vp1 = p1.getViewport({ scale: 1.0 });
      basePageWidth = vp1.width || 595;
      basePageHeight = vp1.height || 842;
      currentPage = Math.max(1, Math.min(totalPages, currentPage));
      floatPill.classList.remove("hidden");
      buildContinuousSlots(currentPage);
    } catch (err) {
      $("pdf-scroll-box").innerHTML = `<div class="card stack" style="max-width:600px"><div class="bold">PDF Viewer Notice</div><div class="muted small">${esc(err.message)}</div></div>`;
    }
  }
  window.__ELISHA_OPEN_PDF__ = openInAppPdfViewer;


  // ============================================================================
  // 1. HOME TAB v9.0 (1-Line Collapsed QOTD after attempt + Crisp SVG Jump-In + Mistakes Vault)
  // ============================================================================
  function _relTimeAgo(isoStr) {
    if (!isoStr) return "";
    try {
      const d = new Date(isoStr);
      if (isNaN(d.getTime())) return String(isoStr).slice(0, 10);
      const diffSec = Math.max(0, Math.floor((Date.now() - d.getTime()) / 1000));
      if (diffSec < 60) return "Just now";
      if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
      if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
      const days = Math.floor(diffSec / 86400);
      if (days === 1) return "Yesterday";
      if (days < 7) return `${days}d ago`;
      return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
    } catch (_) {
      return "";
    }
  }

  function openRecentQuestionInspectorModal(qObj, onChanged) {
    haptic("light");
    let aiExp = null;
    const opts = [["A", qObj.option_a], ["B", qObj.option_b], ["C", qObj.option_c], ["D", qObj.option_d]];

    function drawQModal() {
      openModal(`
        <div class="stack">
          <div class="row-between">
            <div class="row-wrap" style="gap:6px">
              <span class="pp-sub-pill" style="${_subjectPillStyle(qObj.subject)}">${esc(qObj.subject)}</span>
              <span class="badge ${qObj.is_correct ? "badge-free" : "badge-live"}">${qObj.is_correct ? "✓ Correct +4" : "✕ Wrong −1"}</span>
            </div>
            <button class="btn btn-ghost btn-sm" id="rqm-x">✕</button>
          </div>
          <div class="muted xs">${esc(qObj.chapter)} · ${esc((qObj.mode || "practice").toUpperCase())} · ${esc(_relTimeAgo(qObj.answered_at))}</div>

          ${typeof formatQuestionStemLinesHtml === "function" ? formatQuestionStemLinesHtml(qObj.question_text, qObj) : `<div class="bold">${esc(qObj.question_text)}</div>`}

          <div class="opt-list" style="margin-top:2px;gap:7px">
            ${opts.map(([k, txt]) => {
              let cls = "";
              let kd = k;
              if (k === qObj.correct_option) { cls = "is-correct"; kd = "✓"; }
              else if (k === qObj.selected_option) { cls = "is-wrong"; kd = "✕"; }
              else { cls = "dimmed"; }
              return `<div class="pp-opt ${cls}" style="padding:10px 12px;cursor:default">
                <span class="pp-opt-badge" style="width:26px;height:26px;font-size:12px">${kd}</span>
                <span style="font-size:13.5px">${esc(txt)}</span>
              </div>`;
            }).join("")}
          </div>

          <div class="row-wrap">
            <button class="btn btn-soft btn-sm" id="rqm-ai">🧠 AI Explain</button>
            <button class="btn btn-ghost btn-sm" id="rqm-bm">${qObj.is_saved ? "🔖 Saved" : "📑 Save"}</button>
            <button class="btn btn-ghost btn-sm" id="rqm-retry">⚡ Retry</button>
            <button class="btn btn-ghost btn-sm" id="rqm-rep">⚑ Report</button>
          </div>

          ${qObj.explanation && !aiExp ? `<div class="muted xs" style="padding:10px;background:var(--card-2);border-radius:11px;line-height:1.45">${esc(qObj.explanation)}</div>` : ""}
          ${aiExp ? `<div class="ai-box"><div class="bold">${esc(aiExp.concept)}</div><div><b>Why correct:</b> ${esc(aiExp.why_correct)}</div>${(aiExp.why_others_wrong || []).length ? `<div><b>Why others are wrong:</b><ul style="margin:4px 0 0 18px;padding:0">${aiExp.why_others_wrong.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}<div><b>Remember:</b> ${esc(aiExp.remember)}</div></div>` : ""}
        </div>`);

      $("rqm-x").onclick = closeModal;
      $("rqm-ai").onclick = async () => {
        const b = $("rqm-ai");
        b.disabled = true; b.textContent = "🧠 Explaining...";
        try { aiExp = await api("/api/ai/explain", { method: "POST", body: { question_id: qObj.question_id } }); drawQModal(); }
        catch (e) { toast(e.message); b.disabled = false; b.textContent = "🧠 AI Explain"; }
      };
      $("rqm-bm").onclick = async () => {
        const r = await api("/api/practice/bookmark", { method: "POST", body: { question_id: qObj.question_id } });
        qObj.is_saved = r.saved;
        toast(r.saved ? "🔖 Bookmarked!" : "Removed bookmark");
        drawQModal();
        if (typeof onChanged === "function") onChanged();
      };
      $("rqm-retry").onclick = () => {
        closeModal();
        startPracticeSession({
          title: `Retry · ${qObj.chapter}`,
          presetQuestions: [{
            id: qObj.question_id, subject: qObj.subject, chapter: qObj.chapter,
            question_text: qObj.question_text, option_a: qObj.option_a, option_b: qObj.option_b,
            option_c: qObj.option_c, option_d: qObj.option_d, is_saved: !!qObj.is_saved,
          }],
          mode: "practice",
        });
      };
      $("rqm-rep").onclick = () => {
        if (typeof openReportQuestionModal === "function") {
          openReportQuestionModal({ id: qObj.question_id, subject: qObj.subject, chapter: qObj.chapter, question_text: qObj.question_text });
        }
      };
    }
    drawQModal();
  }

  async function openFullRecentActivityOverlay(initialTab = "practice") {
    haptic("light");
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ov-back">← Home</button><div class="bold">🕒 Recent Practice &amp; Questions</div><div></div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading your activity history...</div></div></div>`;
    $("ov-back").onclick = closeOverlay;

    let tab = initialTab; // practice | questions
    let statusFilter = "all";
    let subFilter = "All";
    let searchTxt = "";
    let data = { recent_practice: [], recent_questions: [] };

    async function load() {
      try {
        data = await api(`/api/activity/recent?limit_sessions=25&limit_questions=60&subject=${encodeURIComponent(subFilter)}&status=${encodeURIComponent(statusFilter)}&q=${encodeURIComponent(searchTxt)}`);
      } catch (e) { toast(e.message); }
      draw();
    }

    function draw() {
      const sessions = data.recent_practice || [];
      const qs = data.recent_questions || [];
      const subs = ["All", "Physics", "Physical Chemistry", "Organic Chemistry", "Inorganic Chemistry", "Botany", "Zoology"];

      const listHtml = tab === "practice"
        ? (sessions.length ? sessions.map((s) => {
            const scCls = s.accuracy >= 75 ? "good" : s.accuracy >= 45 ? "mid" : "low";
            return _renderWholeSessionCardHtml(s, "fh");
          }).join("") : `<div class="card muted small" style="text-align:center;padding:24px">No practice sessions in this filter yet.</div>`)
        : (qs.length ? qs.map((q, idx) => `
            <div class="ra-q-row" data-full-qidx="${idx}">
              <div class="ra-q-mark ${q.is_correct ? "ok" : "no"}">${q.is_correct ? "✓" : "✕"}</div>
              <div style="flex:1;min-width:0">
                <div class="ra-sess-meta" style="margin-bottom:3px">
                  <span class="pp-sub-pill" style="padding:2px 7px;font-size:10px;${_subjectPillStyle(q.subject)}">${esc(q.subject)}</span>
                  <span class="bold" style="color:var(--text)">${esc(q.chapter)}</span>
                  <span>· ${esc(_relTimeAgo(q.answered_at))}</span>
                </div>
                <div class="ra-q-snip">${esc(q.question_text)}</div>
                <div class="muted xs" style="margin-top:4px">
                  You: <b style="color:${q.is_correct ? "#10b981" : "#ef4444"}">${esc(q.selected_option || "—")}</b> ·
                  Correct: <b style="color:#10b981">${esc(q.correct_option)}</b> ·
                  <span style="color:var(--primary);font-weight:700">Tap for Solution &amp; AI Explain ›</span>
                </div>
              </div>
            </div>`).join("") : `<div class="card muted small" style="text-align:center;padding:24px">No solved questions matched your filter.</div>`);

      ov.querySelector(".overlay-body").innerHTML = `
        <div class="stack">
          <div class="ra-tabs">
            <button class="ra-tab-btn ${tab === "practice" ? "active" : ""}" data-ftab="practice">📖 Recent Practice (${sessions.length})</button>
            <button class="ra-tab-btn ${tab === "questions" ? "active" : ""}" data-ftab="questions">⚡ Recent Questions (${qs.length})</button>
          </div>
          <div class="chip-bar">${subs.map((s) => `<button class="chip ${subFilter === s ? "active" : ""}" data-fsub="${esc(s)}">${esc(s)}</button>`).join("")}</div>
          ${tab === "questions" ? `
            <div class="row-wrap">
              <input class="input" id="fa-search" style="flex:1" placeholder="Search solved questions..." value="${esc(searchTxt)}" />
              <div class="ra-filter-pills">
                ${[["all", "All"], ["correct", "✓ Right"], ["wrong", "✕ Wrong"]].map(([k, l]) => `<button class="ra-fpill ${statusFilter === k ? "active" : ""}" data-fstat="${k}">${l}</button>`).join("")}
              </div>
            </div>` : ""}
          <div class="stack" style="gap:9px">${listHtml}</div>
        </div>`;

      ov.querySelectorAll("[data-ftab]").forEach((b) => (b.onclick = () => { tab = b.dataset.ftab; draw(); }));
      ov.querySelectorAll("[data-fsub]").forEach((b) => (b.onclick = () => { subFilter = b.dataset.fsub; load(); }));
      ov.querySelectorAll("[data-fstat]").forEach((b) => (b.onclick = () => { statusFilter = b.dataset.fstat; load(); }));
      let deb = null;
      $("fa-search")?.addEventListener("input", (e) => { searchTxt = e.target.value; clearTimeout(deb); deb = setTimeout(load, 260); });
      ov.querySelectorAll("[data-fh-sid]").forEach((el) => {
        el.onclick = () => {
          const sid = Number(el.dataset.fhSid || 0);
          if (sid > 0) openPracticeSessionDetailOverlay(sid);
          else openPracticeHistoryOverlay();
        };
      });
      ov.querySelectorAll("[data-full-qidx]").forEach((el) => {
        el.onclick = () => { const q = qs[Number(el.dataset.fullQidx)]; if (q) openRecentQuestionInspectorModal(q); };
      });
    }

    load();
  }


  function renderHome() {
    const b = S.boot;
    const u = b.user;
    const isPro = !!(u.has_pass || u.is_owner);
    const goal = Math.max(10, u.daily_goal || 100);
    const done = b.today_answered || 0;
    const pct = Math.min(100, Math.round((done / goal) * 100));
    const rem = Math.max(0, goal - done);
    const circ = 2 * Math.PI * 36;
    const offset = circ - (pct / 100) * circ;
    const lvl = b.level;
    const qotd = b.qotd;

    let qotdSelected = null;
    let qotdAiExp = null;
    // CRITICAL: When QOTD is already attempted, collapse it cleanly into a sleek 1-line bar!
    let qotdExpanded = !(qotd && qotd.attempted);

    const bubblesHtml = (b.week_bubbles || []).map((d) => `<div class="bubble ${d.active ? "active" : ""} ${d.is_today ? "today" : ""}">${esc(d.label)}</div>`).join("");
    // Advanced Recent Practice & Recent Questions Widget (Replaces Focus areas!)
    let raTab = "practice"; // "practice" | "questions"
    let raQFilter = "all";  // "all" | "correct" | "wrong"
    const recPractice = b.recent_practice || [];
    const recQuestions = b.recent_questions || [];

    function buildRecentActivityCardHtml() {
      const headHtml = `
        <div class="row-between">
          <div class="bold" style="font-size:15.5px">🕒 Recent Activity</div>
          <button class="btn btn-ghost btn-sm" id="ra-view-all" style="padding:4px 9px;font-size:11.5px">History ›</button>
        </div>
        <div class="ra-tabs">
          <button class="ra-tab-btn ${raTab === "practice" ? "active" : ""}" data-ratab="practice">📖 Practice (${recPractice.length})</button>
          <button class="ra-tab-btn ${raTab === "questions" ? "active" : ""}" data-ratab="questions">⚡ Questions (${recQuestions.length})</button>
        </div>`;

      if (raTab === "practice") {
        const list = recPractice.slice(0, 5);
        if (!list.length) {
          return `${headHtml}<div class="muted small" style="text-align:center;padding:16px 6px">Start a practice chapter and your live session history will appear here with 1-tap Resume!</div>`;
        }
        return `${headHtml}
          <div class="stack" style="gap:8px">
            ${list.map((s) => {
              const scCls = s.accuracy >= 75 ? "good" : s.accuracy >= 45 ? "mid" : "low";
              const dtTxt = _fmtDateTimeFull(s);
              return `
                <div class="ra-sess-row" style="border-left-color:${esc(s.color || "var(--primary)")}" data-ra-sid="${s.session_id || 0}" data-ra-sub="${esc(s.subject)}" data-ra-ch="${esc(s.chapter)}">
                  <div class="ra-sess-top">
                    <div style="min-width:0">
                      <div class="ra-sess-ch">${esc(s.title || s.chapter)}</div>
                      <div class="ra-sess-meta" style="margin-top:2px">
                        <span class="ps-mode-pill">${esc(_modeLabel(s.mode))}</span>
                        <span>${s.correct}/${s.total} right</span>
                        <span>· ${esc(dtTxt || _relTimeAgo(s.last_at))}</span>
                      </div>
                    </div>
                    <div style="text-align:right;flex-shrink:0">
                      <span class="ra-score-pill ${scCls}">${s.accuracy}%</span>
                      <div class="xs bold" style="color:var(--primary);margin-top:3px">Review ›</div>
                    </div>
                  </div>
                  <div class="ra-mini-bar"><div class="ra-mini-fill" style="width:${Math.max(5, s.accuracy)}%;background:${esc(s.color || "var(--primary)")}"></div></div>
                </div>`;
            }).join("")}
          </div>`;
      }

      const filteredQs = recQuestions.filter((q) => {
        if (raQFilter === "correct") return !!q.is_correct;
        if (raQFilter === "wrong") return !q.is_correct;
        return true;
      }).slice(0, 6);

      return `${headHtml}
        <div class="ra-filter-pills">
          <button class="ra-fpill ${raQFilter === "all" ? "active" : ""}" data-raqf="all">All</button>
          <button class="ra-fpill ${raQFilter === "correct" ? "active" : ""}" data-raqf="correct">✓ Right</button>
          <button class="ra-fpill ${raQFilter === "wrong" ? "active" : ""}" data-raqf="wrong">✕ Wrong</button>
        </div>
        ${filteredQs.length ? `
          <div class="stack" style="gap:8px">
            ${filteredQs.map((q) => {
              const qIdx = recQuestions.indexOf(q);
              return `
                <div class="ra-q-row" data-ra-qidx="${qIdx}">
                  <div class="ra-q-mark ${q.is_correct ? "ok" : "no"}">${q.is_correct ? "✓" : "✕"}</div>
                  <div style="flex:1;min-width:0">
                    <div class="ra-sess-meta" style="margin-bottom:2px">
                      <span class="bold" style="color:var(--primary)">${esc(q.subject)}</span>
                      <span>· ${esc(q.chapter)}</span>
                      <span>· ${esc(_relTimeAgo(q.answered_at))}</span>
                    </div>
                    <div class="ra-q-snip">${esc(q.question_text)}</div>
                    <div class="muted xs" style="margin-top:3px">
                      You: <b style="color:${q.is_correct ? "#10b981" : "#ef4444"}">${esc(q.selected_option || "—")}</b> ·
                      Ans: <b style="color:#10b981">${esc(q.correct_option)}</b> ·
                      <span style="color:var(--primary);font-weight:700">Explain ›</span>
                    </div>
                  </div>
                </div>`;
            }).join("")}
          </div>` : `<div class="muted small" style="text-align:center;padding:14px 6px">No solved questions in this filter yet.</div>`}`;
    }

    const icoBook = `<svg viewBox="0 0 24 24"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>`;
    const icoTest = `<svg viewBox="0 0 24 24"><path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"/><rect x="9" y="3" width="6" height="4" rx="1"/><path d="m9 14 2 2 4-4"/></svg>`;
    const icoBolt = `<svg viewBox="0 0 24 24"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>`;
    const icoAlert = `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>`;
    const icoLib = `<svg viewBox="0 0 24 24"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>`;
    const icoCal = `<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>`;
    const icoBulb = `<svg viewBox="0 0 24 24" width="16" height="16" stroke="currentColor" fill="none" stroke-width="2.2"><path d="M9 18h6"/><path d="M10 22h4"/><path d="M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z"/></svg>`;

    function buildQotdHtml() {
      if (!qotd) return `<div class="card muted small">No Question of the Day available right now.</div>`;
      const doneQ = !!qotd.attempted;
      const winOpen = qotd.window_open !== false;
      const revealAns = doneQ || !winOpen;

      // 1-LINE COLLAPSED BAR when already attempted (OR when view-only & user collapsed it)!
      if ((doneQ || !winOpen) && !qotdExpanded) {
        const pillHtml = doneQ
          ? `<span class="badge ${qotd.is_correct ? "badge-free" : "badge-live"}">${qotd.is_correct ? "✓ Correct" : "✕ Wrong"}</span>`
          : `<span class="badge badge-lock">🔒 Closed · 9 AM Next</span>`;
        return `
          <div class="qotd-mini-bar" id="qotd-mini-toggle">
            <div class="qotd-mini-left">
              <div class="qotd-mini-ico">${icoBulb}</div>
              <div class="bold" style="font-size:14.5px;white-space:nowrap">Question of the Day</div>
            </div>
            <div class="row-between" style="gap:6px">
              <div class="qotd-mini-right">
                ${pillHtml}
                ${u.is_owner ? `<button class="btn btn-soft btn-sm" id="hq-owner-edit" style="padding:3px 8px;font-size:11px">✏️</button>` : ""}
                <span class="muted small bold" style="color:var(--primary)">View ›</span>
              </div>
            </div>
          </div>`;
      }

      const opts = [["A", qotd.option_a], ["B", qotd.option_b], ["C", qotd.option_c], ["D", qotd.option_d]];
      const topBadgeHtml = doneQ
        ? `<span class="badge ${qotd.is_correct ? "badge-free" : "badge-live"}">${qotd.is_correct ? "✓ Correct (+4)" : "✕ Wrong (-1)"}</span><button class="btn btn-ghost btn-sm" id="qotd-collapse-btn" style="padding:3px 8px;font-size:11.5px">Hide ▴</button>`
        : (!winOpen
          ? `<span class="badge badge-lock">🔒 Closed (9 PM)</span><button class="btn btn-ghost btn-sm" id="qotd-collapse-btn" style="padding:3px 8px;font-size:11.5px">Hide ▴</button>`
          : `<span class="badge badge-pass">⏰ Till 9:00 PM</span>`);

      let footerHtml = "";
      if (winOpen && !doneQ) {
        footerHtml = `<button class="btn btn-primary btn-block" id="hq-lock-btn" ${qotdSelected ? "" : "disabled"}>Lock in answer</button>`;
      } else if (doneQ) {
        footerHtml = `
          <div class="row-between">
            <span class="bold small" style="color:${qotd.is_correct ? "#10b981" : "var(--danger)"}">${qotd.is_correct ? "✓ Spot on! +4 pts" : `✕ Correct: Option ${qotd.correct_option}`}</span>
            <button class="btn btn-soft btn-sm" id="hq-ai-btn">🧠 AI Explain</button>
          </div>
          <div class="muted xs">⏰ ${esc(qotd.window_label || "Next QOTD at 9:00 AM IST")}</div>
          ${qotdAiExp ? `<div class="ai-box"><div class="bold">${esc(qotdAiExp.concept)}</div><div>${esc(qotdAiExp.why_correct)}</div><div><b>Remember:</b> ${esc(qotdAiExp.remember)}</div></div>` : ""}`;
      } else {
        // Window CLOSED (9:00 PM – 9:00 AM IST) and user did not attempt: View-only + Answer revealed!
        footerHtml = `
          <div class="switch-row" style="border-color:rgba(245,158,11,0.45);background:rgba(245,158,11,0.1);padding:10px 12px">
            <div style="min-width:0">
              <div class="bold small" style="color:var(--accent)">🔒 Answering Closed (9:00 AM – 9:00 PM IST)</div>
              <div class="muted xs">View-only mode · Correct Answer: <b>Option ${esc(qotd.correct_option || "")}</b> · ${esc(qotd.window_label || "Next QOTD at 9:00 AM IST")}</div>
            </div>
            <button class="btn btn-soft btn-sm" id="hq-ai-btn">🧠 AI Explain</button>
          </div>
          ${qotd.explanation && !qotdAiExp ? `<div class="muted xs" style="padding:10px;background:var(--card-2);border-radius:11px;line-height:1.45">${esc(qotd.explanation)}</div>` : ""}
          ${qotdAiExp ? `<div class="ai-box"><div class="bold">${esc(qotdAiExp.concept)}</div><div>${esc(qotdAiExp.why_correct)}</div><div><b>Remember:</b> ${esc(qotdAiExp.remember)}</div></div>` : ""}`;
      }

      return `
        <div class="card stack">
          <div class="row-between">
            <div class="row-wrap" style="gap:7px">
              <div class="bold" style="font-size:15.5px">💡 Question of the Day</div>
              ${u.is_owner ? `<button class="btn btn-soft btn-sm" id="hq-owner-edit" style="padding:3px 8px;font-size:11px">✏️ Change</button>` : ""}
            </div>
            <div class="row-wrap" style="gap:6px">${topBadgeHtml}</div>
          </div>
          <div class="row-between muted xs">
            <span>${esc(qotd.subject)} · ${esc(qotd.chapter)}</span>
            <span>${winOpen ? esc(qotd.window_label || "Open 9 AM – 9 PM") : "Next at 9:00 AM"}</span>
          </div>
          ${typeof formatQuestionStemLinesHtml === "function" ? formatQuestionStemLinesHtml(qotd.question_text, qotd) : `<div style="font-size:15.5px;font-weight:700;line-height:1.5">${esc(qotd.question_text)}</div>`}
          <div class="opt-list" style="margin-top:4px;gap:8px">
            ${opts.map(([k, txt]) => {
              let cls = "";
              if (revealAns) {
                if (k === qotd.correct_option) cls = "correct";
                else if (doneQ && k === qotd.selected_option) cls = "wrong";
              } else if (qotdSelected === k) {
                cls = "selected";
              }
              return `<button class="opt-btn ${cls}" style="padding:11px 13px;font-size:14.5px" data-hqopt="${k}" ${revealAns ? "disabled" : ""}>
                <span class="opt-key" style="width:28px;height:28px;font-size:12.5px">${k}</span>
                <span>${esc(txt)}</span>
              </button>`;
            }).join("")}
          </div>
          ${footerHtml}
        </div>`;
    }

    $("view-root").innerHTML = `
      <div class="grid-home">
        <div class="stack">
          <!-- Goal Ring & Streak Card -->
          <div class="card card-hero stack">
            <div class="goal-row">
              <div class="ring-wrap">
                <svg viewBox="0 0 88 88"><circle class="ring-bg" cx="44" cy="44" r="36"></circle><circle class="ring-fg" id="home-goal-fg" cx="44" cy="44" r="36" stroke-dasharray="${circ}" stroke-dashoffset="${circ}"></circle></svg>
                <div class="ring-center"><div class="ring-num" data-count-to="${done}">0</div><div class="ring-sub">of ${goal}</div></div>
              </div>
              <div style="flex:1;min-width:0">
                <div class="row-between"><h2 class="section-title">Today's goal</h2><button class="btn btn-ghost btn-sm" id="edit-goal-btn">Edit</button></div>
                <div class="muted" style="margin-top:4px">${rem > 0 ? `${rem} more questions to hit your daily target.` : "🎉 Daily target smashed!"}</div>
                <div class="bubbles-row">${bubblesHtml}</div>
              </div>
            </div>
            <div class="row-wrap">
              <button class="btn btn-primary" style="flex:1" id="home-continue-btn">Continue practice →</button>
              <button class="btn btn-soft" id="home-ai-plan-btn">🧠 AI Planner &amp; Timer</button>
            </div>
          </div>

          <!-- 3 KPI Tiles -->
          <div class="grid-3">
            <div class="stat-box"><div class="stat-lbl">Streak</div><div class="stat-val" data-count-to="${b.streak_days}" data-count-suffix="d">0d</div><div class="muted xs">Best: ${b.best_streak}d</div></div>
            <div class="stat-box"><div class="stat-lbl">Accuracy</div><div class="stat-val" data-count-to="${b.accuracy_pct}" data-count-suffix="%">0%</div><div class="muted xs">${b.total_questions.toLocaleString("en-IN")} Qs</div></div>
            <div class="stat-box"><div class="stat-lbl">This week</div><div class="stat-val" data-count-to="${b.week_score}" data-count-prefix="${b.week_score > 0 ? "+" : ""}">0</div><div class="muted xs">${u.is_owner && b.rank ? "Rank #" + b.rank : "Points earned"}</div></div>
          </div>

          <!-- Level Card -->
          <div class="card stack">
            <div class="row-between">
              <div class="row-wrap"><span style="font-size:24px">${lvl.icon}</span><div><div class="bold" style="font-size:16px">${esc(lvl.name)}</div><div class="muted xs">Next: ${lvl.next_icon} ${esc(lvl.next_name)} · ${lvl.remaining_q} more questions</div></div></div>
              <div class="bold" style="color:var(--primary)" data-count-to="${lvl.progress_pct}" data-count-suffix="%">0%</div>
            </div>
            <div class="pbar"><div class="pbar-fill" style="width:${lvl.progress_pct}%"></div></div>
            <div class="row-between muted xs"><span>Level ${lvl.level} of ${lvl.total_levels}</span><span>${isPro ? "✨ Scholar Pass Active" : "Unlock Scholar Pass"}</span></div>
          </div>

          <!-- JUMP IN Grid with Crisp SVG Icons -->
          <div class="stack">
            <h2 class="section-title">Jump in</h2>
            <div class="jump-grid">
              <button class="jump-card" id="jump-practice">
                <div class="jump-ico" style="background:rgba(79,70,229,0.14);color:#6366f1">${icoBook}</div>
                <div><div class="bold" style="font-size:15px">Practice</div><div class="muted xs">Chapter-wise &amp; Mixed</div></div>
              </button>

              <button class="jump-card" id="jump-tests">
                <div class="jump-ico" style="background:rgba(245,158,11,0.16);color:#f59e0b">${icoTest}</div>
                <div><div class="bold" style="font-size:15px">Mock tests</div><div class="muted xs">Timed full NTA papers</div></div>
              </button>

              <button class="jump-card" id="jump-flash">
                <div class="row-between" style="width:100%">
                  <div class="jump-ico" style="background:rgba(16,185,129,0.16);color:#10b981">${icoBolt}</div>
                  ${!isPro ? `<div class="lock-sq" style="width:26px;height:26px;font-size:12px">🔒</div>` : `<span class="badge badge-free">PRO</span>`}
                </div>
                <div><div class="bold" style="font-size:15px">Flash quiz</div><div class="muted xs">${isPro ? "Quick-fire speed rounds" : "Unlocks with Pass"}</div></div>
              </button>

              <button class="jump-card" id="jump-mistakes">
                <div class="row-between" style="width:100%">
                  <div class="jump-ico" style="background:rgba(244,63,94,0.14);color:#f43f5e">${icoAlert}</div>
                  ${b.app_summary.mistakes_count ? `<span class="badge badge-live">${b.app_summary.mistakes_count}</span>` : ""}
                </div>
                <div><div class="bold" style="font-size:15px">Mistakes Vault</div><div class="muted xs">Log, date &amp; revision</div></div>
              </button>

              <button class="jump-card" id="jump-lib">
                <div class="jump-ico" style="background:rgba(14,165,233,0.15);color:#0ea5e9">${icoLib}</div>
                <div><div class="bold" style="font-size:15px">My Library</div><div class="muted xs">${b.app_summary.library_count} saved PDFs</div></div>
              </button>

              <button class="jump-card" id="home-planner-banner">
                <div class="jump-ico" style="background:rgba(168,85,247,0.15);color:#a855f7">${icoCal}</div>
                <div><div class="bold" style="font-size:15px">AI Timetable</div><div class="muted xs">Plan, Timer &amp; Guard</div></div>
              </button>
            </div>
          </div>
        </div>

        <div class="stack">
          <!-- QOTD Container (1-Line Bar when attempted, click to expand!) -->
          <div id="home-qotd-card">${buildQotdHtml()}</div>

          <!-- Advanced Recent Practice & Recent Questions Hub -->
          <div class="card ra-card" id="home-recent-activity-card">${buildRecentActivityCardHtml()}</div>
        </div>
      </div>`;

    requestAnimationFrame(() => {
      const fg = $("home-goal-fg");
      if (fg) fg.style.strokeDashoffset = String(offset);
      runDataCountAnimations($("view-root"));
    });

    function wireQotd() {
      const wrap = $("home-qotd-card");
      if (!wrap) return;

      $("qotd-mini-toggle")?.addEventListener("click", (e) => {
        if (e.target.closest("#hq-who-btn") || e.target.closest("#hq-owner-edit")) return;
        haptic("light");
        qotdExpanded = true;
        wrap.innerHTML = buildQotdHtml();
        wireQotd();
      });

      $("qotd-collapse-btn")?.addEventListener("click", () => {
        haptic("light");
        qotdExpanded = false;
        wrap.innerHTML = buildQotdHtml();
        wireQotd();
      });

      wrap.querySelectorAll("[data-hqopt]").forEach((btn) => {
        btn.onclick = () => {
          haptic("light");
          qotdSelected = btn.dataset.hqopt;
          wrap.innerHTML = buildQotdHtml();
          wireQotd();
        };
      });

      $("hq-lock-btn")?.addEventListener("click", async () => {
        if (!qotdSelected) return;
        haptic("medium");
        const bEl = $("hq-lock-btn");
        bEl.disabled = true; bEl.textContent = "Checking...";
        try {
          const r = await api("/api/qotd/answer", { method: "POST", body: { option: qotdSelected } });
          qotd.attempted = true;
          qotd.selected_option = r.selected_option;
          qotd.correct_option = r.correct_option;
          qotd.is_correct = r.is_correct;
          qotd.explanation = r.explanation;
          qotdExpanded = true; // Keep visible right after answering; user can tap Hide or next visit collapses to 1 line!
          wrap.innerHTML = buildQotdHtml();
          wireQotd();
          refreshBoot();
        } catch (e) { toast(e.message); }
      });

      $("hq-owner-edit")?.addEventListener("click", (e) => {
        e.stopPropagation();
        S.ownerSubTab = "qotd";
        switchTab("owner");
      });

      $("hq-ai-btn")?.addEventListener("click", async () => {
        const ab = $("hq-ai-btn");
        ab.disabled = true; ab.textContent = "🧠 Explaining...";
        try {
          qotdAiExp = await api("/api/ai/explain", { method: "POST", body: { question_id: qotd.id } });
          wrap.innerHTML = buildQotdHtml();
          wireQotd();
        } catch (e) { toast(e.message); ab.disabled = false; ab.textContent = "🧠 AI Explain"; }
      });
    }
    wireQotd();

    $("edit-goal-btn").onclick = openGoalModal;
    $("home-continue-btn").onclick = () => switchTab("practice");
    $("home-ai-plan-btn").onclick = openStudyPlannerOverlay;
    $("home-planner-banner").onclick = openStudyPlannerOverlay;
    $("jump-practice").onclick = () => switchTab("practice");
    $("jump-tests").onclick = () => switchTab("tests");
    $("jump-lib").onclick = () => switchTab("library");
    $("jump-flash").onclick = openFlashQuizLobbyOverlay;
    // CRITICAL: Opens Detailed Mistakes Vault Studio instead of auto-launching quiz!
    $("jump-mistakes").onclick = openMistakesNotebookOverlay;
    function wireRecentActivity() {
      const box = $("home-recent-activity-card");
      if (!box) return;
      $("ra-view-all")?.addEventListener("click", () => openFullRecentActivityOverlay(raTab));
      box.querySelectorAll("[data-ratab]").forEach((b) => {
        b.onclick = () => {
          haptic("light");
          raTab = b.dataset.ratab;
          box.innerHTML = buildRecentActivityCardHtml();
          wireRecentActivity();
        };
      });
      box.querySelectorAll("[data-raqf]").forEach((b) => {
        b.onclick = () => {
          haptic("light");
          raQFilter = b.dataset.raqf;
          box.innerHTML = buildRecentActivityCardHtml();
          wireRecentActivity();
        };
      });
      box.querySelectorAll("[data-ra-sub]").forEach((row) => {
        row.onclick = () => {
          const sid = Number(row.dataset.raSid || 0);
          if (sid > 0) openPracticeSessionDetailOverlay(sid);
          else openPracticeHistoryOverlay();
        };
      });
      box.querySelectorAll("[data-ra-qidx]").forEach((row) => {
        row.onclick = () => {
          const q = recQuestions[Number(row.dataset.raQidx)];
          if (q) openRecentQuestionInspectorModal(q);
        };
      });
    }
    wireRecentActivity();
  }

  // ============================================================================
  // DETAILED MISTAKES VAULT & ANALYTICS STUDIO (Subject, Chapter, Mode, Date/Time, AI Explain, Mastered)
  // ============================================================================
  async function openMistakesNotebookOverlay() {
    haptic("light");
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ov-back">← Home</button><div class="bold">🔴 Mistakes Vault</div><div></div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div><div class="muted">Analyzing your mistakes history...</div></div></div>`;
    $("ov-back").onclick = closeOverlay;

    let subFilter = "All";
    let modeFilter = "All";
    let searchTxt = "";
    const aiCache = {};
    let payload = null;

    async function fetchAndDraw() {
      try {
        payload = await api(`/api/mistakes?subject=${encodeURIComponent(subFilter)}&mode=${encodeURIComponent(modeFilter)}&q=${encodeURIComponent(searchTxt)}`);
      } catch (e) {
        ov.querySelector(".overlay-body").innerHTML = `<div class="card muted">${esc(e.message)}</div>`;
        return;
      }
      drawVault();
    }

    function fmtIstNice(isoStr) {
      if (!isoStr) return "";
      try {
        const d = new Date(isoStr);
        if (isNaN(d.getTime())) return String(isoStr).replace("T", " ").slice(0, 16);
        return d.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: true });
      } catch (_) {
        return String(isoStr).replace("T", " ").slice(0, 16);
      }
    }

    function drawVault() {
      const items = (payload && payload.items) || [];
      const bySub = (payload && payload.by_subject) || [];
      const topWeak = (payload && payload.top_weak_chapters) || [];
      const totalAll = (payload && payload.total_mistakes) || 0;

      ov.querySelector(".overlay-body").innerHTML = `
        <div class="stack">
          <!-- Hero Analytics Bar -->
          <div class="card card-hero stack">
            <div class="row-between">
              <div>
                <h2 class="section-title" style="font-size:20px">🔴 Mistakes Vault &amp; Error Tracker</h2>
                <div class="muted small">Inspect where &amp; when each question went wrong — then master them systematically.</div>
              </div>
              <span class="badge badge-live" style="font-size:13px">${totalAll} Active Mistake${totalAll === 1 ? "" : "s"}</span>
            </div>

            ${topWeak.length ? `
              <div class="row-wrap">
                <span class="muted xs bold">Top Weak Chapters:</span>
                ${topWeak.slice(0, 3).map((w) => `<span class="badge badge-pass">${esc(w.chapter)} (${w.count})</span>`).join("")}
              </div>` : ""}

            <div class="row-wrap">
              <button class="btn btn-primary" style="flex:1" id="mv-practice-filtered" ${items.length ? "" : "disabled"}>
                🔄 Practice ${items.length} Filtered Mistake${items.length === 1 ? "" : "s"} →
              </button>
              ${topWeak.length ? `<button class="btn btn-soft btn-sm" id="mv-drill-weak">🎯 Drill ${esc(topWeak[0].chapter.slice(0, 22))}</button>` : ""}
            </div>
          </div>

          <!-- Subject Chips + Mode Filter + Search -->
          <div class="chip-bar">
            <button class="chip ${subFilter === "All" ? "active" : ""}" data-mv-sub="All">All Subjects (${totalAll})</button>
            ${bySub.map((s) => `<button class="chip ${subFilter === s.subject ? "active" : ""}" data-mv-sub="${esc(s.subject)}">${esc(s.subject)} (${s.count})</button>`).join("")}
          </div>

          <div class="row-wrap">
            <input class="input" id="mv-search" style="flex:1" placeholder="Search chapter or question text..." value="${esc(searchTxt)}" />
            <select class="input" id="mv-mode" style="width:auto">
              <option value="All" ${modeFilter === "All" ? "selected" : ""}>All Modes</option>
              <option value="practice" ${modeFilter === "practice" ? "selected" : ""}>Practice</option>
              <option value="flash" ${modeFilter === "flash" ? "selected" : ""}>Flash Quiz</option>
              <option value="qotd" ${modeFilter === "qotd" ? "selected" : ""}>QOTD</option>
              <option value="hard" ${modeFilter === "hard" ? "selected" : ""}>Hard Drill</option>
            </select>
          </div>

          <!-- Detailed Mistake Cards -->
          ${items.length ? items.map((m) => {
            const exp = aiCache[m.question_id];
            const wrongOptTxt = m.selected_option && ["A", "B", "C", "D"].includes(m.selected_option)
              ? `(${m.selected_option}) ${m["option_" + m.selected_option.toLowerCase()] || ""}`
              : (m.selected_option === "TIMEOUT" ? "Timed Out (0s left)" : "Skipped");
            const rightOptTxt = `(${m.correct_option}) ${m["option_" + m.correct_option.toLowerCase()] || ""}`;
            return `
              <div class="mistake-card">
                <div class="mistake-meta-row">
                  <div class="row-wrap" style="gap:6px">
                    <span class="pp-sub-pill" style="${_subjectPillStyle(m.subject)}">${esc(m.subject)}</span>
                    <span class="bold small">${esc(m.chapter)}</span>
                  </div>
                  <div class="row-wrap" style="gap:6px">
                    <span class="badge badge-pass">${esc((m.mode || "practice").toUpperCase())}</span>
                    ${m.miss_count > 1 ? `<span class="badge badge-live">Missed ${m.miss_count}x</span>` : ""}
                  </div>
                </div>

                <div class="muted xs">🕒 Wrong on: <b>${esc(fmtIstNice(m.answered_at))}</b></div>

                ${formatQuestionStemLinesHtml(m.question_text, m)}

                <div class="mistake-compare">
                  <div><span class="bold" style="color:var(--danger)">✕ Your Pick:</span> ${esc(wrongOptTxt)}</div>
                  <div><span class="bold" style="color:#10b981">✓ Correct:</span> ${esc(rightOptTxt)}</div>
                </div>

                <div class="row-between">
                  <div class="row-wrap">
                    <button class="btn btn-soft btn-sm" data-mv-ai="${m.question_id}">🧠 AI Deep Explain</button>
                    <button class="btn btn-ghost btn-sm" data-mv-retest="${m.question_id}">⚡ Retry Q</button>
                  </div>
                  <button class="btn btn-ghost btn-sm" style="color:#10b981;border-color:rgba(16,185,129,0.4)" data-mv-master="${m.question_id}">✓ Mark Mastered</button>
                </div>

                ${exp ? `<div class="ai-box"><div class="bold">${esc(exp.concept)}</div><div><b>Why correct:</b> ${esc(exp.why_correct)}</div>${(exp.why_others_wrong || []).length ? `<div><b>Why others are wrong:</b><ul style="margin:4px 0 0 18px;padding:0">${exp.why_others_wrong.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}<div><b>Remember:</b> ${esc(exp.remember)}</div></div>` : ""}
              </div>`;
          }).join("") : `
            <div class="card stack" style="text-align:center;padding:34px 18px">
              <div style="font-size:40px">🎉</div>
              <div class="bold" style="font-size:17px">Zero unmastered mistakes here!</div>
              <div class="muted small">Every wrong answer from Practice, Flash Quiz &amp; QOTD automatically logs here with exact date, time, subject &amp; chapter.</div>
            </div>`}
        </div>`;

      ov.querySelectorAll("[data-mv-sub]").forEach((b) => (b.onclick = () => { subFilter = b.dataset.mvSub; fetchAndDraw(); }));
      $("mv-mode").onchange = (e) => { modeFilter = e.target.value; fetchAndDraw(); };
      let deb = null;
      $("mv-search").oninput = (e) => { searchTxt = e.target.value; clearTimeout(deb); deb = setTimeout(fetchAndDraw, 260); };

      $("mv-practice-filtered")?.addEventListener("click", () => {
        if (!items.length) return;
        startPracticeSession({
          title: subFilter === "All" ? `Mistakes Drill (${items.length} Qs)` : `${subFilter} Mistakes (${items.length} Qs)`,
          presetQuestions: items.map((m) => ({
            id: m.question_id,
            subject: m.subject,
            chapter: m.chapter,
            question_text: m.question_text,
            option_a: m.option_a,
            option_b: m.option_b,
            option_c: m.option_c,
            option_d: m.option_d,
            is_saved: false,
          })),
          mode: "mistakes",
        });
      });

      $("mv-drill-weak")?.addEventListener("click", () => {
        if (!topWeak.length) return;
        startPracticeSession({
          title: `🎯 Weak Chapter · ${topWeak[0].chapter}`,
          subject: topWeak[0].subject,
          chapters: [topWeak[0].chapter],
          limit: 25,
        });
      });

      ov.querySelectorAll("[data-mv-retest]").forEach((b) => {
        b.onclick = () => {
          const m = items.find((x) => String(x.question_id) === b.dataset.mvRetest);
          if (!m) return;
          startPracticeSession({
            title: `Retry · ${m.chapter}`,
            presetQuestions: [{
              id: m.question_id, subject: m.subject, chapter: m.chapter,
              question_text: m.question_text, option_a: m.option_a, option_b: m.option_b,
              option_c: m.option_c, option_d: m.option_d, is_saved: false,
            }],
            mode: "mistakes",
          });
        };
      });

      ov.querySelectorAll("[data-mv-ai]").forEach((b) => {
        b.onclick = async () => {
          const qid = Number(b.dataset.mvAi);
          b.disabled = true; b.textContent = "🧠 Explaining...";
          try { aiCache[qid] = await api("/api/ai/explain", { method: "POST", body: { question_id: qid } }); drawVault(); }
          catch (e) { toast(e.message); b.disabled = false; b.textContent = "🧠 AI Deep Explain"; }
        };
      });

      ov.querySelectorAll("[data-mv-master]").forEach((b) => {
        b.onclick = async () => {
          haptic("medium");
          await api("/api/mistakes/master", { method: "POST", body: { question_id: Number(b.dataset.mvMaster) } });
          toast("✅ Marked as Mastered!");
          fetchAndDraw();
          refreshBoot();
        };
      });
    }

    fetchAndDraw();
  }


  // ============================================================================
  // FLASH QUIZ MODE (PRO PASS ONLY — Ref: 54377.jpg)
  // ============================================================================
  async function openFlashQuizLobbyOverlay() {
    const u = (S.boot && S.boot.user) || {};
    if (!u.has_pass && !u.is_owner) {
      openPracticePassPlansOverlay("Flash Quiz unlocks after Practice Pass!");
      return;
    }
    haptic("medium");
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    ov.classList.remove("overlay-anim");
    void ov.offsetWidth;
    ov.classList.add("overlay-anim");
    ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ov-back">← Back</button><div class="bold">⚡ Flash Quiz</div><div></div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading Flash Quiz stats...</div></div></div>`;
    $("ov-back").onclick = closeOverlay;

    try {
      const res = await api("/api/flash/stats");
      const st = res.stats || { rounds_played: 0, best_score: 0, best_run: 0, accuracy_pct: null, coins_today: 0, coins_daily_cap: 100 };
      const subjects = ["Mixed", "Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology"];
      let pickedSub = "Mixed";
      let pickedCnt = 10;
      let pickedPace = 15;

      function drawLobby() {
        const coinPct = Math.min(100, Math.round(((st.coins_today || 0) / (st.coins_daily_cap || 100)) * 100));
        ov.querySelector(".overlay-body").innerHTML = `
          <div class="plans-wrap page-anim">
            <div>
              <h1 class="page-title">⚡ Flash quiz</h1>
              <div class="muted">Quick-fire speed rounds · Streak multipliers · Mistakes auto-saved.</div>
            </div>

            <!-- Beat Your Best Run Hero -->
            <div class="flash-hero">
              <div class="row-wrap" style="gap:14px">
                <div class="jump-ico" style="background:linear-gradient(135deg,#0d9488,#10b981);color:#fff;width:54px;height:54px;font-size:26px">⚡</div>
                <div>
                  <div class="bold" style="font-size:21px">Beat your best run</div>
                  <div class="muted small">${st.rounds_played} round${st.rounds_played === 1 ? "" : "s"} played</div>
                </div>
              </div>
              <div class="grid-3">
                <div class="stat-box" style="text-align:center"><div class="stat-val" data-count-to="${st.best_score}">0</div><div class="stat-lbl">🏆 Best Score</div></div>
                <div class="stat-box" style="text-align:center"><div class="stat-val" data-count-to="${st.best_run}">0</div><div class="stat-lbl">🔥 Best Run</div></div>
                <div class="stat-box" style="text-align:center"><div class="stat-val">${st.accuracy_pct !== null ? st.accuracy_pct + "%" : "—"}</div><div class="stat-lbl">🎯 Accuracy</div></div>
              </div>
            </div>

            <!-- Coins Today Progress -->
            <div class="card stack" style="padding:16px">
              <div class="row-between">
                <div class="bold">🪙 Coins today</div>
                <div class="bold" style="color:var(--primary)">${st.coins_today} / ${st.coins_daily_cap}</div>
              </div>
              <div class="pbar"><div class="pbar-fill" style="width:${coinPct}%"></div></div>
              <div class="muted xs">+10 per correct answer, +5 bonus for a perfect round</div>
            </div>

            <!-- Subject Pills -->
            <div class="stack" style="gap:8px">
              <div class="stat-lbl">SUBJECT</div>
              <div class="row-wrap">
                ${subjects.map((s) => `<button class="chip ${pickedSub === s ? "active" : ""}" data-fsub="${esc(s)}">• ${esc(s)}</button>`).join("")}
              </div>
            </div>

            <!-- Questions Segmented Control -->
            <div class="stack" style="gap:8px">
              <div class="stat-lbl">QUESTIONS</div>
              <div class="seg-tabs">
                ${[10, 15, 20].map((n) => `<button class="seg-btn ${pickedCnt === n ? "active" : ""}" data-fcnt="${n}">${n}</button>`).join("")}
              </div>
            </div>

            <!-- Pace Segmented Control -->
            <div class="stack" style="gap:8px">
              <div class="stat-lbl">PACE</div>
              <div class="seg-tabs">
                <button class="seg-btn ${pickedPace === 10 ? "active" : ""}" data-fpace="10">⚡ Blitz 10s</button>
                <button class="seg-btn ${pickedPace === 15 ? "active" : ""}" data-fpace="15">🔥 Quick 15s</button>
                <button class="seg-btn ${pickedPace === 20 ? "active" : ""}" data-fpace="20">🌿 Chill 20s</button>
              </div>
              <div class="muted xs">Each correct answer scores 10, plus a bonus for speed and streaks. Wrong answers or timeouts land in your Mistakes notebook.</div>
            </div>

            <button class="plan-cta-btn" id="flash-start-go">
              <span class="bold" style="font-size:18px">⚡ Start Flash Quiz (${pickedCnt} Qs · ${pickedPace}s) →</span>
            </button>
          </div>`;

        runDataCountAnimations(ov);
        ov.querySelectorAll("[data-fsub]").forEach((b) => (b.onclick = () => { haptic("light"); pickedSub = b.dataset.fsub; drawLobby(); }));
        ov.querySelectorAll("[data-fcnt]").forEach((b) => (b.onclick = () => { haptic("light"); pickedCnt = Number(b.dataset.fcnt); drawLobby(); }));
        ov.querySelectorAll("[data-fpace]").forEach((b) => (b.onclick = () => { haptic("light"); pickedPace = Number(b.dataset.fpace); drawLobby(); }));
        $("flash-start-go").onclick = async () => {
          const btn = $("flash-start-go");
          btn.disabled = true;
          btn.innerHTML = `<span class="bold">⚡ Loading AI-verified questions...</span>`;
          try {
            const sess = await api("/api/flash/start", { method: "POST", body: { subject: pickedSub, count: pickedCnt, pace_sec: pickedPace } });
            if (!(sess.questions || []).length) { toast("No questions found for this subject."); drawLobby(); return; }
            launchFlashQuizArena(sess);
          } catch (e) {
            toast(e.message);
            drawLobby();
          }
        };
      }
      drawLobby();
    } catch (err) {
      closeOverlay();
      if (err.payload && err.payload.pay_target === "pass") openPracticePassPlansOverlay(err.message);
      else toast(err.message);
    }
  }

  function launchFlashQuizArena(sess) {
    const ov = $("overlay-root");
    const qs = sess.questions || [];
    const pace = sess.pace_sec || 15;
    const results = [];
    let idx = 0, score = 0, streak = 0, bestStreak = 0, locked = false, leftMs = pace * 1000, tick = null;

    function stopTick() { if (tick) { clearInterval(tick); tick = null; } }

    async function finishRound() {
      stopTick();
      ov.innerHTML = `<div class="loader-wrap"><div class="spinner"></div><div class="bold">⚡ Calculating your Flash Score...</div></div>`;
      try {
        const res = await api("/api/flash/finish", {
          method: "POST",
          body: { subject: sess.subject, pace_sec: pace, results },
        });
        ov.innerHTML = `
          <div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ov-back">← Home</button><div class="bold">⚡ Flash Quiz Result</div><div></div></div>
          <div class="overlay-body">
            <div class="plans-wrap page-anim">
              <div class="card card-hero stack" style="text-align:center;padding:30px 20px">
                <div style="font-size:52px">${res.accuracy_pct >= 80 ? "🏆" : res.accuracy_pct >= 50 ? "⚡" : "🔥"}</div>
                <div class="muted bold" style="letter-spacing:1.2px">FLASH SCORE</div>
                <div class="bold" style="font-size:46px;color:var(--primary);line-height:1" data-count-to="${res.score}">0</div>
                <div class="muted small">🪙 +${res.coins_awarded} coins earned · ${res.accuracy_pct}% accuracy</div>
                <div class="grid-3" style="margin-top:10px">
                  <div class="stat-box"><div class="stat-val" style="color:#10b981" data-count-to="${res.correct}">0</div><div class="stat-lbl">Correct</div></div>
                  <div class="stat-box"><div class="stat-val" style="color:var(--danger)" data-count-to="${res.wrong}">0</div><div class="stat-lbl">Missed</div></div>
                  <div class="stat-box"><div class="stat-val" style="color:var(--accent)" data-count-to="${res.best_streak}">0</div><div class="stat-lbl">🔥 Best Run</div></div>
                </div>
                <div class="row-wrap" style="justify-content:center;margin-top:6px">
                  <span class="badge badge-pass">Speed Bonus: +${res.speed_bonus}</span>
                  <span class="badge badge-free">Streak Bonus: +${res.streak_bonus}</span>
                  ${res.perfect_bonus ? `<span class="badge badge-live">Perfect Round: +${res.perfect_bonus}</span>` : ""}
                </div>
              </div>
              <div class="grid-2">
                <button class="btn btn-primary" id="fl-again">⚡ Play Another Round</button>
                <button class="btn btn-soft" id="fl-mistakes">🔴 Review Mistakes</button>
              </div>
            </div>
          </div>`;
        runDataCountAnimations(ov);
        $("ov-back").onclick = () => { closeOverlay(); switchTab("home"); };
        $("fl-again").onclick = openFlashQuizLobbyOverlay;
        $("fl-mistakes").onclick = () => startPracticeSession({ title: "🔴 Mistakes Notebook", mode: "mistakes", limit: 30 });
        refreshBoot();
      } catch (e) { toast(e.message); closeOverlay(); }
    }

    function nextOrEnd() {
      idx++;
      if (idx >= qs.length) finishRound();
      else renderFlashQ();
    }

    function submitChoice(optKey) {
      if (locked) return;
      locked = true;
      stopTick();
      const q = qs[idx];
      const timeLeftSec = Math.max(0, leftMs / 1000);
      const isCor = !!optKey && optKey === q.correct_option;
      results.push({ question_id: q.id, selected_option: optKey || "", time_left_sec: +timeLeftSec.toFixed(2) });

      if (isCor) {
        haptic("medium");
        streak++;
        bestStreak = Math.max(bestStreak, streak);
        const spdB = Math.round((timeLeftSec / pace) * 5);
        const strB = streak >= 2 ? Math.min(10, (streak - 1) * 2) : 0;
        const pts = 10 + spdB + strB;
        score += pts;
        spawnScorePop(`+${pts}${streak >= 2 ? ` 🔥x${streak}` : ""}`, true);
      } else {
        haptic("heavy");
        streak = 0;
        spawnScorePop(optKey ? "Wrong!" : "⏱ Time up!", false);
      }

      // Visually reveal correct / wrong right away
      ov.querySelectorAll("[data-fopt]").forEach((b) => {
        b.disabled = true;
        const k = b.dataset.fopt;
        if (k === q.correct_option) b.classList.add("correct");
        else if (k === optKey) b.classList.add("wrong");
      });
      const scEl = $("fl-live-score");
      if (scEl) scEl.textContent = String(score);

      setTimeout(nextOrEnd, 780);
    }

    function renderFlashQ() {
      locked = false;
      leftMs = pace * 1000;
      const q = qs[idx];
      const opts = [["A", q.option_a], ["B", q.option_b], ["C", q.option_c], ["D", q.option_d]];

      ov.innerHTML = `
        <div class="overlay-header">
          <button class="btn btn-ghost btn-sm" id="fl-exit">← Quit</button>
          <div class="bold">⚡ Q${idx + 1} / ${qs.length}</div>
          <div class="row-wrap">
            ${streak >= 2 ? `<span class="flash-streak-badge">🔥 x${streak}</span>` : ""}
            <div class="points-pill">✦ <span id="fl-live-score">${score}</span></div>
          </div>
        </div>
        <div class="overlay-body">
          <div class="q-stage page-anim">
            <div class="row-between">
              <span class="badge badge-pass">${esc(q.subject)} · ${esc(q.chapter)}</span>
              <span class="bold" id="fl-sec-lbl">${pace}s</span>
            </div>
            <div class="flash-timer-bar"><div class="flash-timer-fill" id="fl-tbar" style="width:100%"></div></div>
            <div class="q-card-big">
              <div class="q-stem">${esc(q.question_text)}</div>
              <div class="opt-list">
                ${opts.map(([k, txt]) => `<button class="opt-btn" data-fopt="${k}"><span class="opt-key">${k}</span><span>${esc(txt)}</span></button>`).join("")}
              </div>
            </div>
          </div>
        </div>`;

      $("fl-exit").onclick = () => { stopTick(); closeOverlay(); };
      ov.querySelectorAll("[data-fopt]").forEach((b) => (b.onclick = () => submitChoice(b.dataset.fopt)));

      stopTick();
      tick = setInterval(() => {
        leftMs -= 100;
        const pct = Math.max(0, (leftMs / (pace * 1000)) * 100);
        const bar = $("fl-tbar");
        const lbl = $("fl-sec-lbl");
        if (bar) {
          bar.style.width = `${pct}%`;
          bar.style.background = pct < 30 ? "#ef4444" : pct < 60 ? "#f59e0b" : "#10b981";
        }
        if (lbl) lbl.textContent = `${Math.ceil(Math.max(0, leftMs) / 1000)}s`;
        if (leftMs <= 0) submitChoice(null);
      }, 100);
    }

    renderFlashQ();
  }

  // ============================================================================
  // 2. REDESIGNED PRACTICE STUDIO (Mixed Subject + Multi-Chapter + Custom Q Count + Zoomed Question Player)
  // ============================================================================
  function _fmtDateTimeFull(s) {
    if (s && s.date_label && s.time_label) return `${s.date_label} · ${s.time_label}`;
    const raw = (s && (s.finished_at || s.last_at || s.started_at)) || "";
    if (!raw) return "";
    try {
      const d = new Date(raw);
      if (isNaN(d.getTime())) return String(raw).replace("T", " ").slice(0, 16);
      return d.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "numeric", minute: "2-digit", hour12: true });
    } catch (_) {
      return String(raw).replace("T", " ").slice(0, 16);
    }
  }

  function _modeLabel(m) {
    const low = String(m || "practice").toLowerCase();
    if (low === "custom_mix" || low === "mixed_all") return "MIXED";
    if (low === "hard") return "HARD";
    if (low === "saved") return "BOOKMARKS";
    if (low === "mistakes") return "MISTAKES";
    if (low === "flash") return "FLASH";
    if (low === "qotd") return "QOTD";
    return "PRACTICE";
  }

  function _renderWholeSessionCardHtml(s, attrPrefix = "ps") {
    const scCls = s.accuracy >= 75 ? "good" : s.accuracy >= 45 ? "mid" : "low";
    const dtTxt = _fmtDateTimeFull(s);
    const durTxt = s.duration_sec ? fmtTimeMMSS(s.duration_sec) : "";
    const tot = s.total_questions || s.total || 0;
    const maxM = s.max_marks || tot * 4;
    return `
      <div class="ps-card" style="border-left-color:${esc(s.color || "var(--primary)")}"
           data-${attrPrefix}-sid="${s.session_id || 0}"
           data-${attrPrefix}-sub="${esc(s.subject || "")}"
           data-${attrPrefix}-title="${esc(s.title || "")}"
           data-${attrPrefix}-mode="${esc(s.mode || "practice")}">
        <div class="ps-top">
          <div style="min-width:0;flex:1">
            <div class="ps-title">${esc(s.title || s.chapter || "Practice Session")}</div>
            <div class="ps-time-row" style="margin-top:4px">
              <span class="ps-mode-pill">${esc(_modeLabel(s.mode))}</span>
              <span>📅 ${esc(dtTxt)}</span>
              ${durTxt ? `<span>· ⏱ ${esc(durTxt)}</span>` : ""}
            </div>
          </div>
          <div style="text-align:right;flex-shrink:0">
            <span class="ra-score-pill ${scCls}">${s.accuracy}%</span>
            <div class="xs bold" style="color:var(--primary);margin-top:4px">Review ›</div>
          </div>
        </div>
        <div class="ps-stats-line">
          <span>
            <span class="ps-c-ok">✓ ${s.correct}</span> ·
            <span class="ps-c-no">✕ ${s.wrong}</span>
            ${s.skipped ? `· <span class="ps-c-sk">⏭ ${s.skipped}</span>` : ""}
            <span class="muted xs"> (${tot} Qs)</span>
          </span>
          <span class="small bold" style="color:var(--primary)">${s.score >= 0 ? "+" + s.score : s.score} <span class="muted xs">/ ${maxM}</span></span>
        </div>
        <div class="ra-mini-bar"><div class="ra-mini-fill" style="width:${Math.max(5, s.accuracy)}%;background:${esc(s.color || "var(--primary)")}"></div></div>
      </div>`;
  }

  async function openPracticeSessionDetailOverlay(sessionId) {
    haptic("light");
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    ov.innerHTML = `<div class="pp-topbar"><button class="pp-ico-btn" id="psd-back">✕</button><div class="bold">Loading Practice Session...</div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div></div></div>`;
    $("psd-back").onclick = closeOverlay;

    try {
      const data = await api(`/api/practice/sessions/${sessionId}`);
      const s = data.session;
      const qs = data.questions || [];
      const missedList = qs.filter((q) => !q.is_correct);
      const circ = 2 * Math.PI * 46;
      const off = circ - ((s.accuracy || 0) / 100) * circ;
      let revFilter = "ALL";
      let pdfState = { busy: false, sent: false, msg: "", dlUrl: "" };
      const aiCache = {};

      function drawDetail() {
        const revQs = qs.filter((q) => revFilter === "ALL" || q.status === revFilter);
        ov.innerHTML = `
          <div class="pp-topbar">
            <button class="pp-ico-btn" id="psd-back">✕</button>
            <div style="min-width:0;flex:1">
              <div class="bold small" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(s.title)}</div>
              <div class="muted xs">📅 ${esc(_fmtDateTimeFull(s))} · ⏱ ${fmtTimeMMSS(s.duration_sec || 0)}</div>
            </div>
            <span class="ps-mode-pill">${esc(_modeLabel(s.mode))}</span>
          </div>
          <div class="overlay-body">
            <div class="res-wrap page-anim">
              <div class="card card-hero res-hero">
                <div class="res-ring">
                  <svg viewBox="0 0 112 112">
                    <circle class="ring-bg" cx="56" cy="56" r="46"></circle>
                    <circle class="ring-fg" cx="56" cy="56" r="46" stroke-dasharray="${circ}" stroke-dashoffset="${off}"></circle>
                  </svg>
                  <div class="res-ring-center">
                    <div class="bold" style="font-size:23px">${s.accuracy}%</div>
                    <div class="muted xs">accuracy</div>
                  </div>
                </div>
                <h2 class="section-title" style="margin:2px 0 0">${esc(s.title)}</h2>
                <div class="muted xs">Completed on ${esc(_fmtDateTimeFull(s))} · ${s.total_questions} Questions</div>
                <div class="bold" style="font-size:17px;color:var(--accent)">✦ ${s.score >= 0 ? "+" + s.score : s.score} <span class="muted small">/ ${s.max_marks} pts</span></div>
                <div class="grid-4" style="width:100%;margin-top:8px">
                  <div class="stat-box"><div class="stat-val" style="color:#10b981">${s.correct}</div><div class="stat-lbl">Correct</div></div>
                  <div class="stat-box"><div class="stat-val" style="color:var(--danger)">${s.wrong}</div><div class="stat-lbl">Wrong</div></div>
                  <div class="stat-box"><div class="stat-val" style="color:var(--accent)">${s.skipped}</div><div class="stat-lbl">Skipped</div></div>
                  <div class="stat-box"><div class="stat-val">${fmtTimeMMSS(s.duration_sec || 0)}</div><div class="stat-lbl">Time</div></div>
                </div>
              </div>

              <div class="stack" style="gap:8px">
                <div class="grid-2">
                  ${missedList.length ? `<button class="btn btn-primary" id="psd-retry-missed">🔄 Retry ${missedList.length} Missed</button>` : ""}
                  <button class="btn btn-soft" id="psd-practice-again">⚡ Practice Again (${qs.length} Qs)</button>
                </div>
                <button class="res-pdf-btn" id="psd-pdf-dm" ${pdfState.busy ? "disabled" : ""}>
                  ${pdfState.busy ? "⏳ Generating Colourful AI PDF..." : (pdfState.sent ? "✅ AI PDF Sent to Telegram DM! (Send Again)" : "📄 Get Detailed AI PDF in DM")}
                </button>
                ${pdfState.msg ? `<div class="muted xs" style="text-align:center">${esc(pdfState.msg)} ${pdfState.dlUrl ? `· <a href="${esc(pdfState.dlUrl)}" download="ELISHA_Practice.pdf" style="color:var(--primary);font-weight:800">Download PDF</a>` : ""}</div>` : ""}
              </div>

              <div class="stack" style="margin-top:6px">
                <div class="row-between">
                  <h3 class="section-title">Session Questions (${qs.length})</h3>
                  <div class="row-wrap">
                    ${[["ALL", "All"], ["CORRECT", "✓ Right"], ["WRONG", "✕ Wrong"], ["SKIPPED", "Skipped"]].map(([k, l]) => `<button class="chip ${revFilter === k ? "active" : ""}" data-psdf="${k}">${l}</button>`).join("")}
                  </div>
                </div>
                ${revQs.map((q) => {
                  const exp = aiCache[q.id];
                  const bCls = q.status === "CORRECT" ? "badge-free" : q.status === "WRONG" ? "badge-live" : "badge-pass";
                  return `
                    <div class="card stack" style="gap:9px">
                      <div class="row-between">
                        <div class="row-wrap"><span class="badge ${bCls}">Q${q.index + 1} · ${q.status}</span><span class="muted xs">${esc(q.subject)} · ${esc(q.chapter)}</span></div>
                        <button class="pp-ico-btn" style="width:30px;height:30px;font-size:12px" data-psd-rep="${q.id}" title="Report">⚑</button>
                      </div>
                      ${formatQuestionStemLinesHtml(q.question_text, q)}
                      <div class="mistake-compare">
                        <div><span class="bold" style="color:#10b981">✓ Correct:</span> (${q.correct_option}) ${esc(q["option_" + q.correct_option.toLowerCase()])}</div>
                        <div>${q.selected_option ? `<span class="bold" style="color:${q.is_correct ? "#10b981" : "#ef4444"}">Your Pick:</span> (${q.selected_option}) ${esc(q["option_" + q.selected_option.toLowerCase()])}` : `<span class="muted">Skipped</span>`}</div>
                      </div>
                      <button class="btn btn-soft btn-sm" style="width:fit-content" data-psd-ai="${q.id}">🧠 AI Deep Explain</button>
                      ${exp ? `<div class="ai-box"><div class="bold">${esc(exp.concept)}</div><div><b>Why correct:</b> ${esc(exp.why_correct)}</div>${(exp.why_others_wrong || []).length ? `<div><b>Why others are wrong:</b><ul style="margin:4px 0 0 18px;padding:0">${exp.why_others_wrong.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}<div><b>Remember:</b> ${esc(exp.remember)}</div></div>` : ""}
                    </div>`;
                }).join("")}
              </div>
            </div>
          </div>`;

        $("psd-back").onclick = closeOverlay;
        $("psd-retry-missed")?.addEventListener("click", () => {
          startPracticeSession({
            title: `Retry Missed · ${s.title}`,
            presetQuestions: missedList.map((x) => Object.assign({}, x)),
            mode: s.mode || "practice",
            subject: s.subject,
            subjects: s.subjects,
            chapters: s.chapters,
          });
        });
        $("psd-practice-again").onclick = () => {
          startPracticeSession({
            title: s.title,
            presetQuestions: qs.map((x) => Object.assign({}, x)),
            mode: s.mode || "practice",
            subject: s.subject,
            subjects: s.subjects,
            chapters: s.chapters,
          });
        };
        $("psd-pdf-dm").onclick = async () => {
          haptic("medium");
          pdfState.busy = true;
          pdfState.msg = "Building AI-powered colourful ELISHA PDF booklet...";
          drawDetail();
          try {
            const uAns = {};
            qs.forEach((q) => { if (q.selected_option) uAns[String(q.id)] = q.selected_option; });
            const r = await api("/api/practice/send_pdf_dm", {
              method: "POST",
              body: { title: s.title, question_ids: qs.map((q) => q.id), user_answers: uAns, time_spent_sec: s.duration_sec || 60 },
            });
            pdfState.busy = false;
            pdfState.sent = !!r.sent_dm;
            pdfState.msg = `${r.message} (${r.size_kb || 0} KB)`;
            pdfState.dlUrl = r.download_url || "";
            toast(r.sent_dm ? "📄 AI PDF sent to your Telegram DM!" : "📄 PDF ready!");
          } catch (e) { pdfState.busy = false; pdfState.msg = "❌ " + e.message; toast(e.message); }
          drawDetail();
        };
        ov.querySelectorAll("[data-psdf]").forEach((b) => (b.onclick = () => { revFilter = b.dataset.psdf; drawDetail(); }));
        ov.querySelectorAll("[data-psd-rep]").forEach((b) => {
          b.onclick = () => {
            const q = qs.find((x) => String(x.id) === b.dataset.psdRep);
            if (q && typeof openReportQuestionModal === "function") openReportQuestionModal(q);
          };
        });
        ov.querySelectorAll("[data-psd-ai]").forEach((b) => {
          b.onclick = async () => {
            const qid = Number(b.dataset.psdAi);
            b.disabled = true; b.textContent = "🧠 Thinking...";
            try { aiCache[qid] = await api("/api/ai/explain", { method: "POST", body: { question_id: qid } }); drawDetail(); }
            catch (e) { toast(e.message); b.disabled = false; b.textContent = "🧠 AI Deep Explain"; }
          };
        });
      }
      drawDetail();
    } catch (err) {
      toast("❌ " + err.message);
      closeOverlay();
    }
  }

  async function openPracticeHistoryOverlay() {
    haptic("light");
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ov-back">← Back</button><div class="bold">🕒 Practice History</div><div></div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading your practice sessions...</div></div></div>`;
    $("ov-back").onclick = closeOverlay;

    let modeFilter = "All";
    let subFilter = "All";
    let searchTxt = "";
    let sessions = [];

    async function load() {
      try {
        const r = await api(`/api/practice/sessions?limit=50&mode=${encodeURIComponent(modeFilter)}&subject=${encodeURIComponent(subFilter)}&q=${encodeURIComponent(searchTxt)}`);
        sessions = r.sessions || [];
      } catch (e) { toast(e.message); }
      draw();
    }

    function draw() {
      const modes = [["All", "All Modes"], ["practice", "Practice"], ["custom_mix", "Mixed"], ["hard", "Hard"], ["mistakes", "Mistakes"], ["saved", "Bookmarks"]];
      const subs = ["All", "Physics", "Physical Chemistry", "Organic Chemistry", "Inorganic Chemistry", "Botany", "Zoology", "Mixed"];

      const grouped = [];
      const byDate = new Map();
      for (const s of sessions) {
        const key = s.date_label || s.played_date || "Recent";
        if (!byDate.has(key)) { byDate.set(key, []); grouped.push([key, byDate.get(key)]); }
        byDate.get(key).push(s);
      }

      const listHtml = grouped.length
        ? grouped.map(([dateKey, arr]) => `
            <div class="stack" style="gap:9px">
              <div class="ps-hist-group-lbl">📅 ${esc(dateKey)} (${arr.length} session${arr.length === 1 ? "" : "s"})</div>
              <div class="ps-grid">${arr.map((s) => _renderWholeSessionCardHtml(s, "ph")).join("")}</div>
            </div>`).join("")
        : `<div class="card stack" style="text-align:center;padding:28px"><div style="font-size:36px">📖</div><div class="bold">No practice sessions found</div><div class="muted small">Complete a practice session and your full history with date, time, score &amp; review will appear here.</div></div>`;

      ov.querySelector(".overlay-body").innerHTML = `
        <div class="stack">
          <div class="row-between">
            <div><h2 class="section-title">🕒 Practice Session History</h2><div class="muted xs">Whole practice runs with exact date, time, duration &amp; 1-tap full review.</div></div>
            <span class="badge badge-pass">${sessions.length} Session${sessions.length === 1 ? "" : "s"}</span>
          </div>
          <input class="input" id="ph-search" placeholder="Search by chapter, subject or session title..." value="${esc(searchTxt)}" />
          <div class="chip-bar">${modes.map(([k, l]) => `<button class="chip ${modeFilter === k ? "active" : ""}" data-phm="${k}">${l}</button>`).join("")}</div>
          <div class="chip-bar">${subs.map((s) => `<button class="chip ${subFilter === s ? "active" : ""}" data-phs="${esc(s)}">${esc(s)}</button>`).join("")}</div>
          ${listHtml}
        </div>`;

      let deb = null;
      $("ph-search").oninput = (e) => { searchTxt = e.target.value; clearTimeout(deb); deb = setTimeout(load, 260); };
      ov.querySelectorAll("[data-phm]").forEach((b) => (b.onclick = () => { modeFilter = b.dataset.phm; load(); }));
      ov.querySelectorAll("[data-phs]").forEach((b) => (b.onclick = () => { subFilter = b.dataset.phs; load(); }));
      ov.querySelectorAll("[data-ph-sid]").forEach((card) => {
        card.onclick = () => {
          const sid = Number(card.dataset.phSid || 0);
          if (sid > 0) openPracticeSessionDetailOverlay(sid);
          else toast("Session details unavailable.");
        };
      });
    }

    load();
  }


  function renderPractice() {
    const cat = S.practiceCatalog;
    const u = S.boot.user;
    const st = S.boot.settings || {};
    const isPro = !!(u.has_pass || u.is_owner);

    const subIconMap = {
      "Physics": ["⚡", "#3b82f6"],
      "Physical Chemistry": ["⚗️", "#f59e0b"],
      "Inorganic Chemistry": ["🧪", "#ea580c"],
      "Organic Chemistry": ["🧬", "#8b5cf6"],
      "Botany": ["🌿", "#10b981"],
      "Zoology": ["🫀", "#f43f5e"],
    };

    const passBanner = !isPro
      ? `<div class="elisha-pass-banner" id="prac-pay-btn">
           <div class="row-wrap" style="gap:12px">
             <div class="elisha-pass-emblem">✦</div>
             <div>
               <div class="bold" style="font-size:16px">ELISHA Scholar Pass</div>
               <div style="font-size:12.5px;opacity:0.88">Starting at ₹${st.pass_price_inr || 79} or ${st.pass_price_stars || 40} ⭐ · Unlock all subjects, Flash Quiz &amp; Mocks</div>
             </div>
           </div>
           <span class="elisha-pass-cta">Plans →</span>
         </div>`
      : `<div class="card row-between" style="border-color:var(--primary);background:var(--primary-soft);cursor:pointer" id="prac-pro-chip">
           <div class="bold small" style="color:var(--primary)">✦ ELISHA Scholar Pass Active — All Practice Modes Unlocked</div>
           <span class="badge badge-free">PRO</span>
         </div>`;

    const subCards = (cat.subjects || []).map((s) => {
      const [ico, col] = subIconMap[s.subject] || [s.subject.slice(0, 1), s.color || "#10b981"];
      const accPct = s.accuracy !== null ? s.accuracy : 0;
      const rightTag = s.effective_locked
        ? `<span class="elisha-lock-pill">🔒 Pass</span>`
        : (s.accuracy !== null ? `<span class="badge badge-free">${s.accuracy}% acc</span>` : `<span class="muted xs">Start →</span>`);
      return `
        <div class="elisha-sub-card" style="border-left-color:${col}" data-sub="${esc(s.subject)}" data-sub-locked="${s.effective_locked ? "1" : "0"}" data-lock-kind="${esc(s.lock_kind)}">
          <div class="row-between">
            <div class="row-wrap" style="gap:9px">
              <span style="font-size:20px">${ico}</span>
              <div class="bold" style="font-size:16px">${esc(s.subject)}</div>
            </div>
            ${rightTag}
          </div>
          <div class="muted xs">${s.questions.toLocaleString("en-IN")} MCQs · ${s.chapters} chapters ${s.answered ? `· ${s.answered} solved` : ""}</div>
          <div class="pbar" style="height:6px"><div class="pbar-fill" style="width:${s.answered ? Math.max(8, accPct) : 0}%;background:${col}"></div></div>
        </div>`;
    }).join("");

    $("view-root").innerHTML = `
      <div class="stack">
        <div class="row-between">
          <div>
            <h1 class="page-title">Practice Studio</h1>
            <div class="muted small">Multi-chapter drills, custom question counts &amp; AI-verified MCQs.</div>
          </div>
          <div class="row-wrap" style="gap:7px"><button class="btn btn-soft btn-sm" id="prac-history-btn">🕒 History</button><button class="btn btn-primary btn-sm" id="open-custom-mix">🔀 Mixed Subjects</button></div>
        </div>

        ${passBanner}

        <div class="mode-grid">
          <div class="mode-card mode-card-featured" id="mode-mixed-all">
            <div class="row-between"><span style="font-size:22px">🔀</span>${!isPro ? `<span class="elisha-lock-pill">🔒 Pass</span>` : `<span class="badge badge-free">MULTI-SUBJECT</span>`}</div>
            <div><div class="bold">Mixed Subject Practice</div><div class="muted xs">Combine subjects + chapters + custom count</div></div>
          </div>

          <div class="mode-card" id="mode-hard">
            <div class="row-between"><span style="font-size:22px">🔥</span>${!isPro ? `<span class="elisha-lock-pill">🔒 Pass</span>` : `<span class="badge badge-live">HIGH-YIELD</span>`}</div>
            <div><div class="bold">Hard High-Yield Practice</div><div class="muted xs">${cat.hard_count.toLocaleString("en-IN")} tough AI-verified MCQs</div></div>
          </div>

          <div class="mode-card" id="mode-saved">
            <div class="row-between"><span style="font-size:22px">🔖</span><span class="badge badge-pass">${cat.saved_count} Saved</span></div>
            <div><div class="bold">Saved Bookmarks</div><div class="muted xs">Quick revision of tricky questions</div></div>
          </div>
        </div>

        <h2 class="section-title">Subjects</h2>
        <div class="sub-grid-3">${subCards}</div>

        <div class="ps-section-head">
          <div><h2 class="section-title">🕒 Recent Practice</h2><div class="muted xs">Whole practice sessions with exact date, time &amp; full review</div></div>
          <button class="btn btn-ghost btn-sm" id="prac-see-all-hist">All History ›</button>
        </div>
        ${(cat.recent_sessions || []).length
          ? `<div class="ps-grid">${cat.recent_sessions.slice(0, 4).map((s) => _renderWholeSessionCardHtml(s, "pr")).join("")}</div>`
          : `<div class="card muted small" style="text-align:center;padding:18px">Finish a practice session and your whole session card (with date, time, score &amp; PDF review) will show up here!</div>`}
      </div>`;

    $("prac-pay-btn")?.addEventListener("click", () => openPracticePassPlansOverlay());
    $("prac-pro-chip")?.addEventListener("click", openProStatusModal);
    $("open-custom-mix").onclick = openCustomMixOverlay;
    $("prac-history-btn")?.addEventListener("click", openPracticeHistoryOverlay);
    $("prac-see-all-hist")?.addEventListener("click", openPracticeHistoryOverlay);
    document.querySelectorAll("[data-pr-sid]").forEach((card) => {
      card.onclick = () => {
        const sid = Number(card.dataset.prSid || 0);
        if (sid > 0) openPracticeSessionDetailOverlay(sid);
        else openPracticeHistoryOverlay();
      };
    });
    $("mode-mixed-all").onclick = openCustomMixOverlay;
    $("mode-hard").onclick = openHardPracticeBuilderOverlay;
    $("mode-saved").onclick = () => startPracticeSession({ title: "Saved Bookmarks", mode: "saved", limit: 50 });

    document.querySelectorAll("[data-sub]").forEach((el) => {
      el.onclick = () => {
        if (el.dataset.subLocked === "1") {
          if (el.dataset.lockKind === "pass") openPracticePassPlansOverlay(`${el.dataset.sub} unlocks with ELISHA Scholar Pass`);
          else toast(`${el.dataset.sub} is temporarily locked by the Owner.`);
          return;
        }
        openSubjectChaptersOverlay(el.dataset.sub);
      };
    });
  }

  function _renderCountPickerHtml(qCount, prefix) {
    const presets = [10, 20, 30, 45, 60, 90, 120];
    return `
      <div class="card stack" style="padding:14px 16px">
        <div class="row-between">
          <div class="bold small">🎯 Number of Questions</div>
          <div class="row-wrap">
            <span class="muted small">Custom:</span>
            <input class="input" id="${prefix}-custom-cnt" type="number" min="5" max="200" value="${qCount}" style="width:82px;padding:6px 10px;text-align:center;font-weight:800" />
          </div>
        </div>
        <div class="chip-bar">
          ${presets.map((n) => `<button class="chip ${qCount === n ? "active" : ""}" data-${prefix}-cnt="${n}">${n} Qs</button>`).join("")}
        </div>
      </div>`;
  }

  async function openHardPracticeBuilderOverlay() {
    const u = (S.boot && S.boot.user) || {};
    if (!u.has_pass && !u.is_owner) {
      openPayModal("pass", "practice_pass", "Hard High-Yield Practice requires Practice Pass");
      return;
    }
    haptic("light");
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ov-back">← Back</button><div class="bold">🔥 Hard High-Yield Practice</div><div></div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading hard chapters...</div></div></div>`;
    $("ov-back").onclick = closeOverlay;

    try {
      const res = await api("/api/practice/hard_catalog");
      const subs = res.subjects || [];
      if (!subs.length) {
        ov.querySelector(".overlay-body").innerHTML = `<div class="card muted">No hard questions found in question bank yet.</div>`;
        return;
      }
      let activeSub = "ALL";
      const picked = new Set();
      let qCount = 45;
      let searchQ = "";

      function drawHard() {
        const chs = activeSub === "ALL"
          ? subs.flatMap((s) => (s.chapters || []).map((c) => ({ ...c, subject: s.subject })))
          : ((subs.find((s) => s.subject === activeSub) || {}).chapters || []).map((c) => ({ ...c, subject: activeSub }));
        const filtered = chs.filter((c) => !searchQ || c.chapter.toLowerCase().includes(searchQ.toLowerCase()));

        ov.querySelector(".overlay-body").innerHTML = `
          <div class="stack">
            <div class="card card-hero row-between">
              <div>
                <div class="bold" style="font-size:18px">🔥 Hard High-Yield Builder</div>
                <div class="muted small">Pick multiple chapters across any subject + custom question count (🛡 AI Verified).</div>
              </div>
              <button class="btn btn-primary" id="hard-go-btn">Start (${picked.size ? picked.size + " ch" : (activeSub === "ALL" ? "All Mixed" : activeSub)} · ${qCount} Qs) →</button>
            </div>

            ${_renderCountPickerHtml(qCount, "h")}

            <div class="chip-bar">
              <button class="chip ${activeSub === "ALL" ? "active" : ""}" data-hsub="ALL">🔀 Mixed All Hard</button>
              ${subs.map((s) => `<button class="chip ${s.subject === activeSub ? "active" : ""}" data-hsub="${esc(s.subject)}">${esc(s.subject)} (${s.questions})</button>`).join("")}
            </div>

            <div class="row-wrap">
              <input class="input" id="h-search" style="flex:1" placeholder="Search chapters..." value="${esc(searchQ)}" />
              <button class="btn btn-soft btn-sm" id="h-sel-all">Select All</button>
              <button class="btn btn-ghost btn-sm" id="h-clr">Clear (${picked.size})</button>
            </div>

            <div class="stack">
              ${filtered.map((c) => `
                <div class="switch-row" style="cursor:pointer;${picked.has(c.chapter) ? "border-color:var(--primary);background:var(--primary-soft)" : ""}" data-hch="${esc(c.chapter)}">
                  <div>
                    <div class="bold">${picked.has(c.chapter) ? "✅ " : ""}${esc(c.chapter)}</div>
                    <div class="muted small">${esc(c.subject)} · ${c.questions} hard questions</div>
                  </div>
                  <button class="btn btn-soft btn-sm" data-hquick="${esc(c.chapter)}" data-hqsub="${esc(c.subject)}">Play →</button>
                </div>`).join("")}
            </div>
          </div>`;

        $("h-custom-cnt").onchange = (e) => { qCount = Math.max(5, Math.min(200, Number(e.target.value) || 30)); drawHard(); };
        ov.querySelectorAll("[data-h-cnt]").forEach((b) => (b.onclick = () => { qCount = Number(b.dataset.hCnt); drawHard(); }));
        ov.querySelectorAll("[data-hsub]").forEach((b) => (b.onclick = () => { activeSub = b.dataset.hsub; drawHard(); }));
        $("h-search").oninput = (e) => { searchQ = e.target.value; drawHard(); $("h-search")?.focus(); };
        $("h-sel-all").onclick = () => { filtered.forEach((c) => picked.add(c.chapter)); drawHard(); };
        $("h-clr").onclick = () => { picked.clear(); drawHard(); };
        ov.querySelectorAll("[data-hch]").forEach((r) => {
          r.onclick = (e) => {
            if (e.target.closest("[data-hquick]")) return;
            const c = r.dataset.hch;
            picked.has(c) ? picked.delete(c) : picked.add(c);
            drawHard();
          };
        });
        ov.querySelectorAll("[data-hquick]").forEach((b) => {
          b.onclick = (e) => {
            e.stopPropagation();
            startPracticeSession({ title: `🔥 Hard · ${b.dataset.hquick}`, subject: b.dataset.hqsub, chapters: [b.dataset.hquick], mode: "hard", limit: qCount });
          };
        });
        $("hard-go-btn").onclick = () => {
          const finalCnt = Math.max(5, Math.min(200, Number($("h-custom-cnt")?.value || qCount)));
          startPracticeSession({
            title: picked.size ? `🔥 Hard (${picked.size} ch)` : (activeSub === "ALL" ? "🔥 Mixed All Hard" : `🔥 Hard ${activeSub}`),
            subject: activeSub === "ALL" ? null : activeSub,
            chapters: Array.from(picked),
            mode: "hard",
            limit: finalCnt,
          });
        };
      }
      drawHard();
    } catch (err) {
      closeOverlay();
      if (err.payload && err.payload.pay_target === "pass") openPayModal("pass", "practice_pass", err.message);
      else toast(err.message);
    }
  }

  async function openSubjectChaptersOverlay(subject) {
    haptic("light");
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ov-back">← Back</button><div class="bold">${esc(subject)}</div><div></div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div></div></div>`;
    $("ov-back").onclick = closeOverlay;
    try {
      const res = await api(`/api/practice/chapters?subject=${encodeURIComponent(subject)}`);
      const chs = res.chapters || [];
      const selected = new Set();
      let qCount = 30;
      let searchQ = "";

      const draw = () => {
        const filtered = chs.filter((c) => !searchQ || c.chapter.toLowerCase().includes(searchQ.toLowerCase()));
        ov.querySelector(".overlay-body").innerHTML = `
          <div class="stack">
            <div class="card card-hero row-between">
              <div>
                <div class="bold" style="font-size:19px">${esc(subject)} (${chs.length} Chapters)</div>
                <div class="muted small">Tap multiple chapters below &amp; pick any custom question count</div>
              </div>
              <button class="btn btn-primary" id="start-sub-btn">Start (${selected.size ? selected.size + " ch" : "All"} · ${qCount} Qs) →</button>
            </div>

            ${_renderCountPickerHtml(qCount, "s")}

            <div class="row-wrap">
              <input class="input" id="s-search" style="flex:1" placeholder="Search ${esc(subject)} chapters..." value="${esc(searchQ)}" />
              <button class="btn btn-soft btn-sm" id="s-all">Select All</button>
              <button class="btn btn-ghost btn-sm" id="s-clr">Clear (${selected.size})</button>
            </div>

            <div class="stack">
              ${filtered.map((c) => `
                <div class="switch-row" style="cursor:pointer;${selected.has(c.chapter) ? "border-color:var(--primary);background:var(--primary-soft)" : ""}" data-ch="${esc(c.chapter)}">
                  <div>
                    <div class="bold">${selected.has(c.chapter) ? "✅ " : ""}${esc(c.chapter)}</div>
                    <div class="muted small">${c.questions} questions ${c.answered ? `· ${c.accuracy}% accuracy (${c.answered} done)` : ""}</div>
                  </div>
                  <button class="btn btn-soft btn-sm" data-quick-ch="${esc(c.chapter)}">Play →</button>
                </div>`).join("")}
            </div>
          </div>`;

        $("s-custom-cnt").onchange = (e) => { qCount = Math.max(5, Math.min(200, Number(e.target.value) || 30)); draw(); };
        ov.querySelectorAll("[data-s-cnt]").forEach((b) => (b.onclick = () => { qCount = Number(b.dataset.sCnt); draw(); }));
        $("s-search").oninput = (e) => { searchQ = e.target.value; draw(); $("s-search")?.focus(); };
        $("s-all").onclick = () => { filtered.forEach((c) => selected.add(c.chapter)); draw(); };
        $("s-clr").onclick = () => { selected.clear(); draw(); };

        $("start-sub-btn").onclick = () => {
          const finalCnt = Math.max(5, Math.min(200, Number($("s-custom-cnt")?.value || qCount)));
          startPracticeSession({
            title: selected.size ? `${subject} (${selected.size} ch)` : `${subject} Full`,
            subject,
            chapters: Array.from(selected),
            limit: finalCnt,
          });
        };
        ov.querySelectorAll("[data-ch]").forEach((row) => {
          row.onclick = (e) => {
            if (e.target.closest("[data-quick-ch]")) return;
            const ch = row.dataset.ch;
            selected.has(ch) ? selected.delete(ch) : selected.add(ch);
            draw();
          };
        });
        ov.querySelectorAll("[data-quick-ch]").forEach((b) => {
          b.onclick = (e) => {
            e.stopPropagation();
            const finalCnt = Math.max(5, Math.min(200, Number($("s-custom-cnt")?.value || qCount)));
            startPracticeSession({ title: `${subject} · ${b.dataset.quickCh}`, subject, chapters: [b.dataset.quickCh], limit: finalCnt });
          };
        });
      };
      draw();
    } catch (err) {
      closeOverlay();
      if (err.payload && err.payload.pay_target === "pass") openPayModal("pass", "practice_pass", err.message);
      else toast(err.message);
    }
  }

  async function openCustomMixOverlay() {
    haptic("light");
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    const subs = ((S.practiceCatalog && S.practiceCatalog.subjects) || []).filter((s) => !s.effective_locked);
    if (!subs.length) {
      closeOverlay();
      openPayModal("pass", "practice_pass", "Unlock Practice Pass to use Mixed Subject Practice");
      return;
    }

    let activeSub = subs[0].subject;
    const pickedSubs = new Set();
    const pickedChs = new Set();
    const chCache = {};
    let qCount = 30;
    let searchQ = "";

    ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ov-back">← Back</button><div class="bold">🔀 Mixed Subject Practice</div><button class="btn btn-primary btn-sm" id="mix-go">Start</button></div><div class="overlay-body" id="mix-body"></div>`;
    $("ov-back").onclick = closeOverlay;

    async function loadSub(sub) {
      activeSub = sub;
      if (!chCache[sub]) {
        $("mix-body").innerHTML = `<div class="loader-wrap"><div class="spinner"></div></div>`;
        try {
          const res = await api(`/api/practice/chapters?subject=${encodeURIComponent(sub)}`);
          chCache[sub] = res.chapters || [];
        } catch (e) {
          $("mix-body").innerHTML = `<div class="card muted">${esc(e.message)}</div>`;
          return;
        }
      }
      drawMix();
    }

    function drawMix() {
      const chs = (chCache[activeSub] || []).filter((c) => !searchQ || c.chapter.toLowerCase().includes(searchQ.toLowerCase()));
      $("mix-body").innerHTML = `
        <div class="stack">
          <div class="card card-hero stack">
            <div class="row-between">
              <div>
                <div class="bold" style="font-size:19px">🔀 Mixed Subject &amp; Multi-Chapter Builder</div>
                <div class="muted small">Mix chapters from multiple subjects OR launch an instant All-Subjects NEET Mix!</div>
              </div>
              <button class="btn btn-accent btn-sm" id="mix-instant-all">⚡ Instant All-Subjects Mix</button>
            </div>
            <div class="row-wrap">
              ${subs.map((s) => `
                <button class="chip ${pickedSubs.has(s.subject) ? "active" : ""}" data-tog-sub="${esc(s.subject)}">
                  ${pickedSubs.has(s.subject) ? "✅ " : "+ "}${esc(s.subject)}
                </button>`).join("")}
            </div>
            <div class="row-between">
              <div class="small bold">Selected: ${pickedSubs.size} subject(s) · ${pickedChs.size} chapter(s)</div>
              <button class="btn btn-primary" id="mix-go-2">Start Practice (${qCount} Qs) →</button>
            </div>
          </div>

          ${_renderCountPickerHtml(qCount, "m")}

          <div class="bold small">Browse Chapters by Subject (Optional — leave empty to mix whole selected subjects):</div>
          <div class="chip-bar">
            ${subs.map((s) => `<button class="chip ${s.subject === activeSub ? "active" : ""}" data-ms="${esc(s.subject)}">${esc(s.subject)}</button>`).join("")}
          </div>

          <div class="row-wrap">
            <input class="input" id="m-search" style="flex:1" placeholder="Search ${esc(activeSub)} chapters..." value="${esc(searchQ)}" />
            <button class="btn btn-ghost btn-sm" id="m-clr">Clear All</button>
          </div>

          <div class="stack">
            ${chs.map((c) => `
              <div class="switch-row" style="cursor:pointer;${pickedChs.has(c.chapter) ? "border-color:var(--primary);background:var(--primary-soft)" : ""}" data-mch="${esc(c.chapter)}">
                <div><div class="bold">${pickedChs.has(c.chapter) ? "✅ " : ""}${esc(c.chapter)}</div><div class="muted small">${esc(activeSub)} · ${c.questions} Qs</div></div>
                <span class="small bold" style="color:var(--primary)">${pickedChs.has(c.chapter) ? "Selected" : "+ Add"}</span>
              </div>`).join("")}
          </div>
        </div>`;

      const launchSelected = () => {
        const finalCnt = Math.max(5, Math.min(200, Number($("m-custom-cnt")?.value || qCount)));
        if (!pickedChs.size && !pickedSubs.size) {
          startPracticeSession({ title: `🔀 All-Subjects Mix (${finalCnt} Qs)`, mode: "mixed_all", limit: finalCnt });
          return;
        }
        startPracticeSession({
          title: pickedChs.size ? `🔀 Mixed (${pickedChs.size} ch)` : `🔀 ${Array.from(pickedSubs).slice(0, 2).join(" + ")} Mix`,
          mode: "custom_mix",
          subjects: Array.from(pickedSubs),
          chapters: Array.from(pickedChs),
          limit: finalCnt,
        });
      };

      $("mix-go").onclick = launchSelected;
      $("mix-go-2").onclick = launchSelected;
      $("mix-instant-all").onclick = () => {
        const finalCnt = Math.max(5, Math.min(200, Number($("m-custom-cnt")?.value || qCount)));
        startPracticeSession({ title: `⚡ All-Subjects NEET Mix`, mode: "mixed_all", limit: finalCnt });
      };
      $("m-custom-cnt").onchange = (e) => { qCount = Math.max(5, Math.min(200, Number(e.target.value) || 30)); drawMix(); };
      $("mix-body").querySelectorAll("[data-m-cnt]").forEach((b) => (b.onclick = () => { qCount = Number(b.dataset.mCnt); drawMix(); }));
      $("mix-body").querySelectorAll("[data-tog-sub]").forEach((b) => {
        b.onclick = () => {
          const s = b.dataset.togSub;
          pickedSubs.has(s) ? pickedSubs.delete(s) : pickedSubs.add(s);
          drawMix();
        };
      });
      $("mix-body").querySelectorAll("[data-ms]").forEach((b) => (b.onclick = () => { searchQ = ""; loadSub(b.dataset.ms); }));
      $("m-search").oninput = (e) => { searchQ = e.target.value; drawMix(); $("m-search")?.focus(); };
      $("m-clr").onclick = () => { pickedSubs.clear(); pickedChs.clear(); drawMix(); };
      $("mix-body").querySelectorAll("[data-mch]").forEach((r) => {
        r.onclick = () => {
          const c = r.dataset.mch;
          if (pickedChs.has(c)) pickedChs.delete(c);
          else { pickedChs.add(c); pickedSubs.add(activeSub); }
          drawMix();
        };
      });
    }
    loadSub(activeSub);
  }

  function _parseLabeledItems(chunk) {
    if (!chunk || chunk.length < 3) return [];
    const s = String(chunk).replace(/\s+/g, " ").trim();
    const out = [];
    // Support: (1) / (A) / (i) / 1. / A. / I. / 1) / A) / i)
    const tokenRe = /(?:^|\s)(\([A-Ea-e1-6iIvV]{1,3}\)|(?:[1-6]|[A-E]|I{1,3}|IV|V|i{1,3}|iv|v)[\.\)])\s+/g;
    const matches = [];
    let m;
    while ((m = tokenRe.exec(s)) !== null) {
      matches.push({
        rawLabel: m[1].replace(/[\(\)\.\)]/g, "").trim(),
        start: m.index,
        contentStart: m.index + m[0].length,
      });
    }
    if (matches.length < 2) return [];
    for (let i = 0; i < matches.length; i++) {
      const end = i + 1 < matches.length ? matches[i + 1].start : s.length;
      const val = s.slice(matches[i].contentStart, end).replace(/[;,]\s*$/, "").trim();
      if (val.length >= 1) {
        out.push({ tag: matches[i].rawLabel, text: val });
      }
    }
    return out.slice(0, 6);
  }

  function _extractMatchColumnsFromOptions(optsArr) {
    if (!Array.isArray(optsArr) || !optsArr.length) return null;
    const leftItems = [];
    const rightItems = [];
    const seenL = new Set();
    const seenR = new Set();
    const pairRe = /(?:^|[;,])\s*(?:(?:I{1,3}|IV|V|[A-D]|[1-5])\s*[\-\.\):]\s*)?([^;→\->]+?)\s*(?:→|->|=>)\s*([^;]+)/gi;
    const lTags = ["I", "II", "III", "IV", "V"];
    const rTags = ["A", "B", "C", "D", "E"];

    let totalPairs = 0;
    for (const raw of optsArr) {
      const s = String(raw || "");
      let m;
      pairRe.lastIndex = 0;
      while ((m = pairRe.exec(s)) !== null) {
        const l = m[1].replace(/^(?:I{1,3}|IV|V|[A-D]|[1-5])\s*[\-\.\):]\s*/i, "").trim();
        const r = m[2].trim();
        if (l.length >= 2 && r.length >= 2 && l.length <= 75 && r.length <= 95) {
          totalPairs++;
          const lk = l.toLowerCase();
          const rk = r.toLowerCase();
          if (!seenL.has(lk)) { seenL.add(lk); leftItems.push({ tag: lTags[leftItems.length] || String(leftItems.length + 1), text: l }); }
          if (!seenR.has(rk)) { seenR.add(rk); rightItems.push({ tag: rTags[rightItems.length] || String(rightItems.length + 1), text: r }); }
        }
      }
    }
    if (totalPairs >= 2 && leftItems.length >= 2 && rightItems.length >= 2) {
      return { left: leftItems.slice(0, 5), right: rightItems.slice(0, 5) };
    }
    return null;
  }

  function _extractMatchColumnsFromStem(rawText) {
    const s = String(rawText || "").replace(/\s+/g, " ").trim();

    // 1) Explicit "Column I: ... Column II: ..." or "List I: ... List II: ..."
    // Find ALL occurrences so intro mentions ("Match the pollutant in Column I with ... in Column II.") are NEVER mistaken for the actual list headers!
    const col1Matches = Array.from(s.matchAll(/\b(Column|List)[\s\-]*(I|1)\s*[:\-]/gi));
    const col2Matches = Array.from(s.matchAll(/\b(Column|List)[\s\-]*(II|2)\s*[:\-]/gi));

    if (col1Matches.length && col2Matches.length) {
      const c2 = col2Matches[col2Matches.length - 1];
      // Pick the last Column I header that appears BEFORE Column II header
      let c1 = null;
      for (const m1 of col1Matches) {
        if (m1.index < c2.index) c1 = m1;
      }
      if (c1) {
        const intro = s.slice(0, c1.index).trim();
        const col1Raw = s.slice(c1.index + c1[0].length, c2.index).trim();
        let col2Raw = s.slice(c2.index + c2[0].length).trim();
        let outro = "";
        const mOut = col2Raw.match(/^(.*?)\s*((?:Choose|Select)\s+the\s+correct.*)$/i);
        if (mOut) {
          col2Raw = mOut[1].trim();
          outro = mOut[2].trim();
        }
        const left = _parseLabeledItems(col1Raw);
        const right = _parseLabeledItems(col2Raw);
        if (left.length >= 2 && right.length >= 2) {
          const t1 = `${c1[1].toUpperCase()} I`;
          const t2 = `${c2[1].toUpperCase()} II`;
          return { intro, outro, left, right, title1: t1, title2: t2 };
        }
      }
    }

    // 2) Implicit dual series without "Column I / II" headers (Ref: 54495.jpg!):
    //    "Match the type of hydride... 1. Ionic hydride 2. Covalent hydride 3. Metallic hydride A. Conducts... B. Exists... C. Reacts..."
    if (/\bmatch\b/i.test(s)) {
      let body = s;
      let outro = "";
      const mOut = body.match(/^(.*?)\s*((?:Choose|Select)\s+the\s+correct.*)$/i);
      if (mOut) { body = mOut[1].trim(); outro = mOut[2].trim(); }

      // Pattern 2A: Numbers (1. 2. 3. or (1) (2) (3)) followed by Letters (A. B. C. or (A) (B) (C) or i. ii. iii.)
      const mNumStart = body.match(/(?:^|\s)(\(1\)|1[\.\)])\s+/);
      const mLetStart = body.match(/(?:^|\s)(\(A\)|A[\.\)]|\(i\)|i[\.\)])\s+/);
      if (mNumStart && mLetStart && mNumStart.index < mLetStart.index) {
        const intro = body.slice(0, mNumStart.index).trim();
        const col1Raw = body.slice(mNumStart.index, mLetStart.index).trim();
        const col2Raw = body.slice(mLetStart.index).trim();
        const left = _parseLabeledItems(col1Raw);
        const right = _parseLabeledItems(col2Raw);
        if (left.length >= 2 && right.length >= 2) {
          return { intro, outro, left, right, title1: "COLUMN I", title2: "COLUMN II" };
        }
      }

      // Pattern 2B: Letters (A. B. C. or (A) (B) (C)) followed by Numbers/Roman (1. 2. 3. or (1) (2) or I. II. or (i) (ii))
      const mAStart = body.match(/(?:^|\s)(\(A\)|A[\.\)])\s+/);
      const mSecond = body.match(/(?:^|\s)(\(1\)|1[\.\)]|\(I\)|I[\.\)]|\(i\)|i[\.\)])\s+/);
      if (mAStart && mSecond && mAStart.index < mSecond.index) {
        const intro = body.slice(0, mAStart.index).trim();
        const col1Raw = body.slice(mAStart.index, mSecond.index).trim();
        const col2Raw = body.slice(mSecond.index).trim();
        const left = _parseLabeledItems(col1Raw);
        const right = _parseLabeledItems(col2Raw);
        if (left.length >= 2 && right.length >= 2) {
          return { intro, outro, left, right, title1: "COLUMN I", title2: "COLUMN II" };
        }
      }
    }

    return null;
  }

  function _renderTwoColumnMatchTable(left, right, title1 = "COLUMN I", title2 = "COLUMN II") {
    const rows = Math.max(left.length, right.length);
    let rowsHtml = "";
    for (let i = 0; i < rows; i++) {
      const lObj = left[i];
      const rObj = right[i];
      const lTag = lObj ? (typeof lObj === "string" ? String(i + 1) : lObj.tag) : "";
      const lTxt = lObj ? (typeof lObj === "string" ? lObj : lObj.text) : "";
      const rTag = rObj ? (typeof rObj === "string" ? String.fromCharCode(65 + i) : rObj.tag) : "";
      const rTxt = rObj ? (typeof rObj === "string" ? rObj : rObj.text) : "";
      rowsHtml += `
        <div class="match-cols-row">
          <div class="match-col-cell">${lTxt ? `<span class="match-col-tag">${esc(lTag)}</span><span>${esc(lTxt)}</span>` : ""}</div>
          <div class="match-col-cell">${rTxt ? `<span class="match-col-tag c2">${esc(rTag)}</span><span>${esc(rTxt)}</span>` : ""}</div>
        </div>`;
    }
    return `
      <div class="match-cols-wrap">
        <div class="match-cols-head">
          <div>${esc(title1)}</div>
          <div>${esc(title2)}</div>
        </div>
        ${rowsHtml}
      </div>`;
  }

  function formatOptionTextHtml(optText) {
    const s = String(optText || "").trim();
    if (/(?:→|->|=>)/.test(s) && s.includes(";")) {
      const segs = s.split(";").map((x) => x.trim()).filter(Boolean);
      if (segs.length >= 2) {
        return `<span class="opt-match-pairs">${segs.map((seg) => {
          const p = seg.split(/\s*(?:→|->|=>)\s*/);
          if (p.length === 2) {
            return `<span class="opt-match-chip"><span>${esc(p[0])}</span><span class="opt-match-arrow">→</span><span>${esc(p[1])}</span></span>`;
          }
          return `<span class="opt-match-chip">${esc(seg)}</span>`;
        }).join("")}</span>`;
      }
    }
    return `<span>${esc(s)}</span>`;
  }

  function formatQuestionStemLinesHtml(rawText, qObj = null) {
    let s = String(rawText || "").replace(/\s+/g, " ").trim();
    if (!s) return "";

    // 1) Explicit or Implicit 2-Column Match Table (54494.jpg & 54495.jpg!)
    const stemMatch = _extractMatchColumnsFromStem(s);
    if (stemMatch) {
      return `
        <div class="pp-stem-lines">
          ${stemMatch.intro ? `<p class="pp-stem-line">${esc(stemMatch.intro)}</p>` : ""}
          ${_renderTwoColumnMatchTable(stemMatch.left, stemMatch.right, stemMatch.title1 || "COLUMN I", stemMatch.title2 || "COLUMN II")}
          ${stemMatch.outro ? `<p class="pp-stem-line pp-stem-prompt">${esc(stemMatch.outro)}</p>` : ""}
        </div>`;
    }

    // 2) Option-embedded Match Table (54479.png!)
    let matchTableHtml = "";
    if (qObj && /(?:column[\s\-]*(?:i|1)|list[\s\-]*(?:i|1)|match\s+the)/i.test(s)) {
      const fromOpts = _extractMatchColumnsFromOptions([qObj.option_a, qObj.option_b, qObj.option_c, qObj.option_d]);
      if (fromOpts) {
        matchTableHtml = _renderTwoColumnMatchTable(fromOpts.left, fromOpts.right, "COLUMN I", "COLUMN II");
      }
    }

    // 3) Clean line-by-line breaks for Statements, Assertion/Reason (with or without (A)/(R)), (I)/(II)/(III)
    s = s.replace(/((?:Consider|Read|Given\s+below\s+are|Which\s+of\s+the\s+following)\s+[^:]{0,65}statements?\s*:)\s*/gi, "$1\n");
    s = s.replace(/\s+(?=(?:Statement\s*(?:I{1,3}|IV|V|[1-5])\s*[:\-]))/gi, "\n");
    s = s.replace(/(?:^|\s+)(?=(?:Assertion(?:\s*\(\s*A\s*\)|\s+A)?\s*[:\-]))/gi, "\n");
    s = s.replace(/(?:^|\s+)(?=(?:Reason(?:\s*\(\s*R\s*\)|\s+R)?\s*[:\-]))/gi, "\n");
    s = s.replace(/(?:^|\s+)(?=\((?:I{1,3}|IV|V|i{1,3}|iv|v|[1-5])\)\s+[A-Za-z0-9])/g, "\n");
    s = s.replace(/([.;:?])\s+(?=(?:I{1,3}|IV|V)\.\s+[A-Z])/g, "$1\n");
    s = s.replace(/\s+(?=(?:Choose\s+the\s+correct|Select\s+the\s+correct|In\s+the\s+light\s+of\s+the\s+above|Which\s+of\s+the\s+above\s+statements))/gi, "\n");

    const lines = s.split("\n").map((x) => x.trim()).filter(Boolean);
    return `<div class="pp-stem-lines">${lines.map((ln) => {
      if (/^(?:Choose\s+the\s+correct|Select\s+the\s+correct|In\s+the\s+light\s+of|Which\s+of\s+the\s+above)/i.test(ln)) {
        return `<p class="pp-stem-line pp-stem-prompt">${esc(ln)}</p>`;
      }
      const mStmt = ln.match(/^((?:Statement\s*(?:I{1,3}|IV|V|[1-5])|Assertion(?:\s*\(\s*A\s*\)|\s+A)?|Reason(?:\s*\(\s*R\s*\)|\s+R)?)\s*[:\-])\s*(.*)$/i);
      if (mStmt) {
        return `<p class="pp-stem-line"><span class="pp-stem-lbl">${esc(mStmt[1])}</span> ${esc(mStmt[2])}</p>`;
      }
      const mParen = ln.match(/^(\((?:I{1,3}|IV|V|i{1,3}|iv|v|[1-5])\))\s+(.*)$/);
      if (mParen) {
        return `<p class="pp-stem-line"><span class="pp-stem-lbl">${esc(mParen[1])}</span> ${esc(mParen[2])}</p>`;
      }
      const mRom = ln.match(/^((?:I{1,3}|IV|V)\.)\s+(.*)$/);
      if (mRom) {
        return `<p class="pp-stem-line"><span class="pp-stem-lbl">${esc(mRom[1])}</span> ${esc(mRom[2])}</p>`;
      }
      return `<p class="pp-stem-line">${esc(ln)}</p>`;
    }).join("")}${matchTableHtml}</div>`;
  }


  function _subjectPillStyle(sub) {
    const low = String(sub || "").toLowerCase();
    if (low.includes("physics")) return "background:rgba(59,130,246,0.16);color:#3b82f6";
    if (low.includes("botan")) return "background:rgba(16,185,129,0.16);color:#10b981";
    if (low.includes("zool")) return "background:rgba(244,63,94,0.16);color:#f43f5e";
    if (low.includes("organic")) return "background:rgba(139,92,246,0.16);color:#8b5cf6";
    if (low.includes("chem")) return "background:rgba(245,158,11,0.16);color:#d97706";
    return "background:var(--primary-soft);color:var(--primary)";
  }

  function openReportQuestionModal(q, onReported) {
    haptic("light");
    const reasons = [
      "The marked answer is wrong",
      "Diagram or picture is broken or unclear",
      "Question is unclear or incomplete",
      "Spelling or formatting mistake",
      "The explanation is wrong or missing",
      "Repeated or duplicate question",
      "Out of syllabus",
      "Something else",
    ];
    let picked = "";

    function drawRep() {
      openModal(`
        <div class="stack">
          <div class="row-between">
            <div>
              <h3 class="section-title" style="font-size:19px">Report this question</h3>
              <div class="muted xs">What is wrong with it? An admin will check.</div>
            </div>
            <button class="btn btn-ghost btn-sm" id="rep-x">✕</button>
          </div>
          <div class="stat-lbl" style="margin-top:2px">WHAT IS WRONG?</div>
          <div class="rep-list">
            ${reasons.map((r) => `
              <div class="rep-opt ${picked === r ? "selected" : ""}" data-rep-r="${esc(r)}">
                <span class="rep-radio"></span>
                <span>${esc(r)}</span>
              </div>`).join("")}
          </div>
          <input class="input" id="rep-note" placeholder="Tell us more (optional)" />
          <button class="btn btn-primary btn-block" id="rep-send" ${picked ? "" : "disabled"}>⚑ Send report</button>
        </div>`);

      $("rep-x").onclick = closeModal;
      document.querySelectorAll("[data-rep-r]").forEach((row) => {
        row.onclick = () => {
          haptic("light");
          const curNote = $("rep-note") ? $("rep-note").value : "";
          picked = row.dataset.repR;
          drawRep();
          if ($("rep-note")) $("rep-note").value = curNote;
        };
      });
      $("rep-send").onclick = async () => {
        if (!picked) return;
        const btn = $("rep-send");
        btn.disabled = true;
        btn.textContent = "⏳ Sending report...";
        try {
          await api("/api/practice/report", {
            method: "POST",
            body: {
              question_id: q.id,
              subject: q.subject || "",
              chapter: q.chapter || "",
              question_text: q.question_text || "",
              reason: picked,
              details: ($("rep-note") ? $("rep-note").value : "").trim(),
            },
          });
          toast("⚑ Report sent to ELISHA Admin! Thank you.");
          closeModal();
          if (typeof onReported === "function") onReported();
        } catch (err) {
          toast("❌ " + err.message);
          btn.disabled = false;
          btn.textContent = "⚑ Send report";
        }
      };
    }
    drawRep();
  }

  // ---- REDESIGNED PRACTICE PLAYER v8.0 (Report + Subject/Chapter + Skip/Previous + Line-by-Line + Animations + AI PDF DM) ----
  async function startPracticeSession(params) {
    haptic("medium");
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    ov.classList.remove("overlay-anim");
    void ov.offsetWidth;
    ov.classList.add("overlay-anim");

    let qs = Array.isArray(params.presetQuestions) ? params.presetQuestions : null;
    if (!qs) {
      ov.innerHTML = `<div class="pp-topbar"><button class="pp-ico-btn" id="ov-back">✕</button><div class="bold">${esc(params.title || "Practice")}</div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div><div class="bold">🛡 Preparing AI-verified questions...</div></div></div>`;
      $("ov-back").onclick = closeOverlay;
      try {
        const res = await api("/api/practice/start", { method: "POST", body: params });
        qs = res.questions || [];
      } catch (err) {
        closeOverlay();
        if (err.payload && err.payload.pay_target === "pass") openPayModal("pass", "practice_pass", err.message);
        else toast(err.message);
        return;
      }
    }

    if (!qs.length) {
      ov.innerHTML = `<div class="pp-topbar"><button class="pp-ico-btn" id="ov-back">✕</button><div class="bold">${esc(params.title || "Practice")}</div></div><div class="overlay-body"><div class="card stack" style="text-align:center;padding:30px"><div class="bold">No questions found for this selection.</div><button class="btn btn-primary btn-sm" id="eb">Go Back</button></div></div>`;
      $("ov-back").onclick = closeOverlay;
      $("eb").onclick = closeOverlay;
      return;
    }

    let idx = 0;
    const sessionStartTs = Date.now();
    let qStart = Date.now();
    const answered = {}; // q.id -> response obj
    const skippedSet = new Set();
    const reportedSet = new Set();
    const aiCache = {};

    function computeStats() {
      let right = 0, wrong = 0, skipped = 0;
      const missedList = [];
      for (const q of qs) {
        const st = answered[q.id];
        if (!st) {
          skipped++;
          missedList.push(q);
        } else if (st.is_correct) {
          right++;
        } else {
          wrong++;
          missedList.push(q);
        }
      }
      const att = right + wrong;
      const acc = att > 0 ? Math.round((right / att) * 100) : 0;
      const pts = right * 4 - wrong;
      return { right, wrong, skipped, acc, pts, maxPts: qs.length * 4, missedList };
    }

    let _sessionSavedOnce = false;
    function renderSummaryScreen() {
      const elapsedSec = Math.max(1, Math.round((Date.now() - sessionStartTs) / 1000));
      const st = computeStats();
      if (!_sessionSavedOnce && qs.length > 0) {
        _sessionSavedOnce = true;
        const _ansPay = {};
        const _subSet = new Set();
        const _chSet = new Set();
        for (const q of qs) {
          if (answered[q.id]) _ansPay[String(q.id)] = answered[q.id].selected_option;
          if (q.subject) _subSet.add(q.subject);
          if (q.chapter) _chSet.add(q.chapter);
        }
        api("/api/practice/sessions/save", {
          method: "POST",
          body: {
            title: params.title || (Array.from(_subSet)[0] || "Practice Session"),
            mode: params.mode || "practice",
            subject: params.subject || (_subSet.size === 1 ? Array.from(_subSet)[0] : "Mixed"),
            subjects: Array.from(_subSet),
            chapters: Array.from(_chSet),
            question_ids: qs.map((q) => q.id),
            user_answers: _ansPay,
            correct_count: st.right,
            wrong_count: st.wrong,
            skipped_count: st.skipped,
            duration_sec: elapsedSec,
            started_at: new Date(sessionStartTs).toISOString(),
          },
        }).then(() => {
          api("/api/practice/catalog").then((c) => { S.practiceCatalog = c; }).catch(() => {});
          refreshBoot().catch(() => {});
        }).catch(() => {});
      }
      const circ = 2 * Math.PI * 46;
      const off = circ - (st.acc / 100) * circ;
      const headline = st.acc >= 85 ? "Outstanding!" : st.acc >= 60 ? "Solid work!" : "Keep going";
      const subQuote = st.acc >= 85
        ? "Sharp accuracy — keep pushing toward 700+!"
        : "Every mistake you review is a mark you win later.";

      let revFilter = "ALL";
      let pdfState = { busy: false, sent: false, msg: "", dlUrl: "" };

      function drawSummary() {
        const revQs = qs.filter((q) => {
          const a = answered[q.id];
          if (revFilter === "ALL") return true;
          if (revFilter === "CORRECT") return !!(a && a.is_correct);
          if (revFilter === "WRONG") return !!(a && !a.is_correct);
          return !a;
        });

        ov.innerHTML = `
          <div class="pp-topbar">
            <button class="pp-ico-btn" id="res-back">✕</button>
            <div class="bold" style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(params.title || "Practice Results")}</div>
          </div>
          <div class="overlay-body">
            <div class="res-wrap page-anim">
              <div class="card card-hero res-hero">
                <div class="res-ring">
                  <svg viewBox="0 0 112 112">
                    <circle class="ring-bg" cx="56" cy="56" r="46"></circle>
                    <circle class="ring-fg" id="res-ring-fg" cx="56" cy="56" r="46" stroke-dasharray="${circ}" stroke-dashoffset="${circ}"></circle>
                  </svg>
                  <div class="res-ring-center">
                    <div class="bold" style="font-size:24px" data-count-to="${st.acc}" data-count-suffix="%">0%</div>
                    <div class="muted xs">accuracy</div>
                  </div>
                </div>
                <h1 class="page-title" style="margin:2px 0 0">${headline}</h1>
                <div class="muted small">${subQuote}</div>
                <div class="bold" style="font-size:17px;color:var(--accent);margin-top:2px">✦ ${st.pts >= 0 ? "+" + st.pts : st.pts} <span class="muted small">/ ${st.maxPts} pts</span></div>

                <div class="grid-4" style="width:100%;margin-top:10px">
                  <div class="stat-box"><div class="stat-val" style="color:#10b981" data-count-to="${st.right}">0</div><div class="stat-lbl">Correct</div></div>
                  <div class="stat-box"><div class="stat-val" style="color:var(--danger)" data-count-to="${st.wrong}">0</div><div class="stat-lbl">Wrong</div></div>
                  <div class="stat-box"><div class="stat-val" style="color:var(--accent)" data-count-to="${st.skipped}">0</div><div class="stat-lbl">Skipped</div></div>
                  <div class="stat-box"><div class="stat-val">${fmtTimeMMSS(elapsedSec)}</div><div class="stat-lbl">Time</div></div>
                </div>
              </div>

              <!-- Action Buttons Stack (Ref: 54430.jpg) -->
              <div class="stack" style="gap:9px">
                ${st.missedList.length > 0
                  ? `<button class="btn btn-primary btn-block" id="res-retry-missed">🔄 Retry ${st.missedList.length} missed</button>`
                  : ""}
                <button class="res-pdf-btn" id="res-pdf-dm" ${pdfState.busy ? "disabled" : ""}>
                  ${pdfState.busy ? "⏳ Generating Colourful AI PDF Booklet..." : (pdfState.sent ? "✅ AI PDF Sent to Your Telegram DM! (Send Again)" : "📄 Get Detailed AI PDF in DM")}
                </button>
                ${pdfState.msg ? `<div class="muted xs" style="text-align:center">${esc(pdfState.msg)} ${pdfState.dlUrl ? `· <a href="${esc(pdfState.dlUrl)}" download="ELISHA_Practice.pdf" style="color:var(--primary);font-weight:800">Download PDF directly</a>` : ""}</div>` : ""}
                <button class="btn btn-soft btn-block" id="res-prac-more">📖 Practice more</button>
                <button class="btn btn-ghost btn-block" id="res-go-home">Back to Home</button>
              </div>

              <!-- Review Answers Section -->
              <div class="stack" style="margin-top:8px">
                <div class="row-between">
                  <h3 class="section-title">Review answers (${qs.length})</h3>
                  <div class="row-wrap">
                    ${[["ALL", "All"], ["CORRECT", "✓ Right"], ["WRONG", "✗ Wrong"], ["SKIPPED", "Skipped"]].map(([k, l]) => `<button class="chip ${revFilter === k ? "active" : ""}" data-rf="${k}">${l}</button>`).join("")}
                  </div>
                </div>
                ${revQs.map((q) => {
                  const a = answered[q.id];
                  const qNum = qs.indexOf(q) + 1;
                  const exp = aiCache[q.id];
                  const statusBadge = !a
                    ? `<span class="badge badge-pass">Q${qNum} · SKIPPED</span>`
                    : (a.is_correct ? `<span class="badge badge-free">Q${qNum} · CORRECT +4</span>` : `<span class="badge badge-live">Q${qNum} · WRONG -1</span>`);
                  return `
                    <div class="card stack" style="gap:10px">
                      <div class="row-between">
                        <div class="row-wrap">${statusBadge}<span class="muted xs">${esc(q.subject)} · ${esc(q.chapter)}</span></div>
                        <button class="pp-ico-btn ${reportedSet.has(q.id) ? "reported" : ""}" style="width:32px;height:32px;font-size:13px" data-rev-rep="${q.id}" title="Report question">⚑</button>
                      </div>
                      ${formatQuestionStemLinesHtml(q.question_text, q)}
                      ${a ? `<div class="small"><span style="color:#10b981;font-weight:800">✓ Correct: (${a.correct_option}) ${esc(q["option_" + a.correct_option.toLowerCase()])}</span>${!a.is_correct ? `<br/><span style="color:var(--danger)">✕ Your pick: (${a.selected_option}) ${esc(q["option_" + a.selected_option.toLowerCase()])}</span>` : ""}</div>` : `<div class="muted small">Skipped during practice — tap AI Explain or Get PDF in DM for the complete solution.</div>`}
                      <button class="btn btn-soft btn-sm" style="width:fit-content" data-rev-ai="${q.id}">🧠 AI Deep Explain</button>
                      ${exp ? `<div class="ai-box"><div class="bold">${esc(exp.concept)}</div><div><b>Why correct:</b> ${esc(exp.why_correct)}</div>${(exp.why_others_wrong || []).length ? `<div><b>Why others are wrong:</b><ul style="margin:4px 0 0 18px;padding:0">${exp.why_others_wrong.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}<div><b>Remember:</b> ${esc(exp.remember)}</div></div>` : ""}
                    </div>`;
                }).join("")}
              </div>
            </div>
          </div>`;

        requestAnimationFrame(() => {
          const rfg = $("res-ring-fg");
          if (rfg) rfg.style.strokeDashoffset = String(off);
          runDataCountAnimations(ov);
        });

        $("res-back").onclick = () => { closeOverlay(); switchTab(S.tab); };
        $("res-prac-more").onclick = () => { closeOverlay(); switchTab("practice"); };
        $("res-go-home").onclick = () => { closeOverlay(); switchTab("home"); };

        $("res-retry-missed")?.addEventListener("click", () => {
          startPracticeSession({
            title: `Retry (${st.missedList.length} missed)`,
            presetQuestions: st.missedList.map((x) => Object.assign({}, x)),
            mode: params.mode || "practice",
          });
        });

        $("res-pdf-dm").onclick = async () => {
          haptic("medium");
          pdfState.busy = true;
          pdfState.msg = "AI is compiling detailed solutions, OMR key, Scorecard & Weak-Spot Finder...";
          drawSummary();
          try {
            const ansPayload = {};
            for (const q of qs) {
              if (answered[q.id]) ansPayload[String(q.id)] = answered[q.id].selected_option;
            }
            const r = await api("/api/practice/send_pdf_dm", {
              method: "POST",
              body: {
                title: params.title || (qs[0] ? qs[0].chapter : "ELISHA Practice Set"),
                question_ids: qs.map((q) => q.id),
                user_answers: ansPayload,
                time_spent_sec: elapsedSec,
              },
            });
            pdfState.busy = false;
            pdfState.sent = !!r.sent_dm;
            pdfState.msg = `${r.message} (${r.size_kb || 0} KB)`;
            pdfState.dlUrl = r.download_url || "";
            toast(r.sent_dm ? "📄 Detailed AI PDF sent to your Telegram DM!" : "📄 PDF generated!");
          } catch (err) {
            pdfState.busy = false;
            pdfState.msg = "❌ " + err.message;
            toast("❌ " + err.message);
          }
          drawSummary();
        };

        ov.querySelectorAll("[data-rf]").forEach((b) => (b.onclick = () => { revFilter = b.dataset.rf; drawSummary(); }));
        ov.querySelectorAll("[data-rev-rep]").forEach((b) => {
          b.onclick = () => {
            const q = qs.find((x) => String(x.id) === b.dataset.revRep);
            if (q) openReportQuestionModal(q, () => { reportedSet.add(q.id); drawSummary(); });
          };
        });
        ov.querySelectorAll("[data-rev-ai]").forEach((b) => {
          b.onclick = async () => {
            const qid = Number(b.dataset.revAi);
            b.disabled = true; b.textContent = "🧠 Thinking...";
            try { aiCache[qid] = await api("/api/ai/explain", { method: "POST", body: { question_id: qid } }); drawSummary(); }
            catch (e) { toast(e.message); b.disabled = false; b.textContent = "🧠 AI Deep Explain"; }
          };
        });
      }
      drawSummary();
    }

    function renderQ() {
      const q = qs[idx];
      const st = answered[q.id];
      const aiExp = aiCache[q.id];
      const opts = [["A", q.option_a], ["B", q.option_b], ["C", q.option_c], ["D", q.option_d]];
      const pctProg = Math.round(((idx + 1) / qs.length) * 100);
      const isLast = idx + 1 >= qs.length;

      ov.innerHTML = `
        <div class="pp-topbar">
          <button class="pp-ico-btn" id="ov-back" title="Exit Practice">✕</button>
          <div class="pp-prog-wrap">
            <div class="pp-prog-track"><div class="pp-prog-fill" style="width:${pctProg}%"></div></div>
            <div class="row-between muted xs">
              <span><b>${idx + 1}</b> / ${qs.length}</span>
              <span>🛡 AI Verified</span>
            </div>
          </div>
          <button class="pp-ico-btn" id="q-zm-btn" title="Text Zoom" style="font-size:12.5px">Aa</button>
          <button class="pp-ico-btn ${q.is_saved ? "saved" : ""}" id="bm-btn" title="Bookmark Question">🔖</button>
          <button class="pp-ico-btn ${reportedSet.has(q.id) ? "reported" : ""}" id="rep-btn" title="Report Question">⚑</button>
        </div>

        <div class="overlay-body">
          <div class="q-stage page-anim">
            <!-- Question Card with Subject Pill + Chapter Name + Line-by-Line Stem -->
            <div class="q-card-big">
              <div class="pp-sub-row">
                <span class="pp-sub-pill" style="${_subjectPillStyle(q.subject)}">${esc(q.subject || "NEET")}</span>
                <span class="pp-ch-name">${esc(q.chapter || "")}</span>
              </div>

              ${formatQuestionStemLinesHtml(q.question_text, q)}
            </div>

            <!-- Options Stack with Instant Correct / Incorrect Animations -->
            <div class="opt-list" style="margin-top:0">
              ${opts.map(([k, txt]) => {
                let cls = "";
                let keyDisp = k;
                if (st) {
                  if (k === st.correct_option) { cls = "is-correct"; keyDisp = "✓"; }
                  else if (k === st.selected_option) { cls = "is-wrong"; keyDisp = "✕"; }
                  else { cls = "dimmed"; }
                }
                return `<button class="pp-opt ${cls}" data-opt="${k}" ${st ? "disabled" : ""}>
                  <span class="pp-opt-badge">${keyDisp}</span>
                  ${formatOptionTextHtml(txt)}
                </button>`;
              }).join("")}
            </div>

            <!-- Feedback Banner + AI Deep Explain -->
            ${st ? `
              <div class="pp-fb-banner ${st.is_correct ? "ok" : "bad"}">
                <span>${st.is_correct ? "✓ Spot on! +4" : "✕ Not quite −1"}</span>
                <button class="btn btn-soft btn-sm" id="ai-exp-btn">🧠 AI Explain</button>
              </div>
              ${st.explanation && !aiExp ? `<div class="card small muted" style="padding:12px 14px;line-height:1.5">${esc(st.explanation)}</div>` : ""}
              ${aiExp ? `
                <div class="ai-box">
                  <div class="bold" style="font-size:15px">🧠 ${esc(aiExp.concept)}</div>
                  <div><b>Why correct:</b> ${esc(aiExp.why_correct)}</div>
                  ${(aiExp.why_others_wrong || []).length ? `<div><b>Why others are wrong:</b><ul style="margin:5px 0 0 18px;padding:0">${aiExp.why_others_wrong.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
                  <div><b>Remember:</b> ${esc(aiExp.remember)}</div>
                </div>` : ""}` : ""}

            <!-- Bottom Navigation: Previous + Skip / Next -->
            <div class="pp-nav-bar">
              ${idx > 0 ? `<button class="pp-prev-btn" id="q-prev">← Previous</button>` : ""}
              ${!st
                ? `<button class="pp-skip-btn" id="q-skip">${isLast ? "Skip & Submit" : "Skip"}</button>`
                : `<button class="pp-next-btn" id="q-next">${isLast ? "Submit & View Results →" : "Next →"}</button>`}
            </div>
          </div>
        </div>`;

      $("ov-back").onclick = () => {
        if (Object.keys(answered).length > 0) renderSummaryScreen();
        else closeOverlay();
      };
      $("q-zm-btn").onclick = openZoomModal;
      $("bm-btn").onclick = async () => {
        haptic("light");
        const r = await api("/api/practice/bookmark", { method: "POST", body: { question_id: q.id } });
        q.is_saved = r.saved;
        toast(r.saved ? "🔖 Question bookmarked!" : "Removed bookmark");
        renderQ();
      };
      $("rep-btn").onclick = () => openReportQuestionModal(q, () => { reportedSet.add(q.id); renderQ(); });

      ov.querySelectorAll("[data-opt]").forEach((btn) => {
        btn.onclick = async () => {
          const opt = btn.dataset.opt;
          ov.querySelectorAll("[data-opt]").forEach((b) => (b.disabled = true));
          try {
            const r = await api("/api/practice/answer", {
              method: "POST",
              body: { question_id: q.id, option: opt, time_spent_sec: (Date.now() - qStart) / 1000, mode: params.mode || "practice" },
            });
            answered[q.id] = r;
            skippedSet.delete(q.id);
            haptic(r.is_correct ? "medium" : "heavy");
            renderQ();
          } catch (e) {
            toast(e.message);
            renderQ();
          }
        };
      });

      $("ai-exp-btn")?.addEventListener("click", async () => {
        const b = $("ai-exp-btn");
        b.disabled = true; b.textContent = "🧠 Explaining...";
        try { aiCache[q.id] = await api("/api/ai/explain", { method: "POST", body: { question_id: q.id } }); renderQ(); }
        catch (e) { toast(e.message); b.disabled = false; b.textContent = "🧠 AI Explain"; }
      });

      $("q-prev")?.addEventListener("click", () => {
        if (idx > 0) { idx--; qStart = Date.now(); renderQ(); ov.scrollTop = 0; }
      });

      $("q-skip")?.addEventListener("click", () => {
        haptic("light");
        skippedSet.add(q.id);
        if (isLast) renderSummaryScreen();
        else { idx++; qStart = Date.now(); renderQ(); ov.scrollTop = 0; }
      });

      $("q-next")?.addEventListener("click", () => {
        haptic("light");
        if (isLast) renderSummaryScreen();
        else { idx++; qStart = Date.now(); renderQ(); ov.scrollTop = 0; }
      });
    }

    renderQ();
  }


  function openQotdOverlay(qotd) {
    if (!qotd) return;
    const ov = $("overlay-root"); ov.classList.remove("hidden");
    let state = qotd.attempted ? { selected_option: qotd.selected_option, correct_option: qotd.correct_option, is_correct: qotd.is_correct, explanation: qotd.explanation } : null;
    let aiExp = null;
    function draw() {
      const opts = [["A", qotd.option_a], ["B", qotd.option_b], ["C", qotd.option_c], ["D", qotd.option_d]];
      ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ov-back">← Back</button><div class="bold">💡 Question of the Day</div><div></div></div><div class="overlay-body"><div class="card stack"><span class="badge badge-pass" style="width:fit-content">${esc(qotd.subject)} · ${esc(qotd.chapter)}</span><div style="font-size:16px;font-weight:600;line-height:1.5">${esc(qotd.question_text)}</div><div class="opt-list">${opts.map(([k, txt]) => `<button class="opt-btn ${state ? (k === state.correct_option ? "correct" : k === state.selected_option ? "wrong" : "") : ""}" data-qopt="${k}" ${state ? "disabled" : ""}><span class="opt-key">${k}</span><span>${esc(txt)}</span></button>`).join("")}</div>${state ? `<div class="row-between"><div class="bold" style="color:${state.is_correct ? "#10b981" : "var(--danger)"}">${state.is_correct ? "✅ Correct! +4 pts" : `❌ Wrong (-1) · Correct: ${state.correct_option}`}</div><button class="btn btn-soft btn-sm" id="qai">🧠 AI Explain</button></div>${aiExp ? `<div class="ai-box"><div class="bold">${esc(aiExp.concept)}</div><div>${esc(aiExp.why_correct)}</div><div><b>Remember:</b> ${esc(aiExp.remember)}</div></div>` : ""}` : ""}</div></div>`;
      $("ov-back").onclick = () => { closeOverlay(); switchTab("home"); };
      ov.querySelectorAll("[data-qopt]").forEach((b) => (b.onclick = async () => { state = await api("/api/qotd/answer", { method: "POST", body: { option: b.dataset.qopt } }); draw(); }));
      $("qai")?.addEventListener("click", async () => { $("qai").textContent = "🧠 Thinking..."; aiExp = await api("/api/ai/explain", { method: "POST", body: { question_id: qotd.id } }); draw(); });
    }
    draw();
  }

  // ============================================================================
  // 3. MOCK TESTS TAB (SEPARATE EXTRA-PAID CUSTOM TESTS NOT UNLOCKED BY PASS!)
  // ============================================================================
  function renderTests() {
    const td = S.testsData || { tests: [], recent_results: [] };
    const cats = ["All", "My Custom Tests", "Yakeen NEET 2.0", "RTS / NRTS", "Owner Custom", "Quick Sprint"];
    const filtered = (td.tests || []).filter((t) => S.testFilter === "All" || t.category === S.testFilter || t.batch === S.testFilter);

    const cardsHtml = filtered.map((t) => {
      const hrs = Math.floor(t.duration_minutes / 60), mins = t.duration_minutes % 60;
      const durTxt = hrs ? `${hrs}h ${mins ? mins + "m" : ""}` : `${mins}m`;
      let tag = `<span class="badge badge-free">FREE</span>`;
      if (!t.can_access) {
        if (t.access_reason === "extra_paid") tag = `<span class="badge badge-paid">🔒 ₹${t.price_inr} / ${t.price_stars}⭐ (Extra Paid)</span>`;
        else if (t.access_reason === "pass_required") tag = `<span class="badge badge-pass">🔒 Practice Pass</span>`;
        else tag = `<span class="badge badge-lock">🔒 Locked</span>`;
      } else if (t.purchased) {
        tag = `<span class="badge badge-free">✓ Purchased</span>`;
      }
      return `
        <div class="card stack" style="cursor:pointer" data-test-id="${esc(t.id)}">
          <div class="row-between">
            <div class="row-wrap"><span class="badge ${t.is_live ? "badge-live" : "badge-pass"}">${esc(t.badge)}</span><span class="muted small">${esc(t.batch)}</span></div>
            ${tag}
          </div>
          <div class="bold" style="font-size:17px">${esc(t.title)}</div>
          <div class="muted small">${durTxt} · ${t.total_questions} questions · ${t.max_marks} marks</div>
          <div class="row-between">
            <span class="small bold" style="color:var(--primary)">${!t.can_access ? (t.access_reason === "extra_paid" ? `💳 Pay ₹${t.price_inr} to Unlock →` : "🔒 Unlock to Start →") : (t.best_score !== null ? `${t.best_score >= 0 ? "+" : ""}${t.best_score}/${t.max_marks} best · ${t.attempts} attempt(s)` : "Start test →")}</span>
            <span class="bold">›</span>
          </div>
        </div>`;
    }).join("");

    const recentHtml = (td.recent_results || []).length
      ? `<div class="stack"><h3 class="section-title">Your recent results</h3>${td.recent_results.map((r) => `<div class="card row-between" style="cursor:pointer" data-result-id="${r.id}"><div class="row-wrap"><div class="sub-icon" style="background:${r.score > 0 ? "#10b981" : "var(--danger)"}">${r.score >= 0 ? "+" + r.score : r.score}</div><div><div class="bold">${esc(r.title || r.test_id)}</div><div class="muted small">${r.correct_count} right · ${r.wrong_count} wrong · ${r.skipped_count} skipped</div></div></div><span>›</span></div>`).join("")}</div>`
      : "";

    $("view-root").innerHTML = `
      <div class="stack">
        <div class="row-between">
          <div><h2 class="section-title" style="font-size:22px">Mock tests</h2><div class="muted">Standard mocks unlock with Practice Pass. Build your own private Custom Test anytime!</div></div>
          <button class="btn btn-primary btn-sm" id="open-user-custom-test">⚡ Create Custom Test (₹${td.custom_test_price_inr || 49})</button>
        </div>
        <div class="chip-bar">${cats.map((c) => `<button class="chip ${S.testFilter === c ? "active" : ""}" data-tf="${esc(c)}">${esc(c)}</button>`).join("")}</div>
        <div class="grid-2">${cardsHtml || `<div class="card muted">No tests in this category yet.</div>`}</div>
        ${recentHtml}
      </div>`;

    $("open-user-custom-test")?.addEventListener("click", openUserCustomTestBuilderOverlay);
    document.querySelectorAll("[data-tf]").forEach((b) => (b.onclick = () => { S.testFilter = b.dataset.tf; renderTests(); }));
    document.querySelectorAll("[data-test-id]").forEach((el) => {
      el.onclick = () => {
        const t = (td.tests || []).find((x) => x.id === el.dataset.testId);
        if (!t) return;
        if (!t.can_access) {
          if (t.access_reason === "extra_paid") openPayModal("test", t.id, "Exclusive Paid Custom Test (Not Included in Practice Pass)");
          else if (t.access_reason === "pass_required") openPayModal("pass", "practice_pass", "Unlock Practice Pass to access this test");
          else toast("This test is currently locked by the Owner.");
          return;
        }
        openTestOverviewOverlay(t);
      };
    });
    document.querySelectorAll("[data-result-id]").forEach((el) => (el.onclick = () => openMockResultOverlay(Number(el.dataset.resultId))));
  }


  async function openUserCustomTestBuilderOverlay() {
    haptic("medium");
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ov-back">← Back</button><div class="bold">⚡ Create Your Custom Test</div><div></div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading all NEET subjects &amp; chapters...</div></div></div>`;
    $("ov-back").onclick = closeOverlay;

    try {
      const res = await api("/api/tests/builder_catalog");
      const subs = res.subjects || [];
      const priceInr = res.price_inr || 49;
      const priceStars = res.price_stars || 49;
      const isOwn = !!(S.boot && S.boot.user && S.boot.user.is_owner);

      let activeSub = subs[0] ? subs[0].subject : "Physics";
      let titleVal = "";
      let qCount = 60;
      let durMin = 60;
      const pickedSubs = new Set();
      const pickedChs = new Set();

      function drawBuilder() {
        const curObj = subs.find((s) => s.subject === activeSub) || subs[0];
        const chs = curObj ? (curObj.chapters || []) : [];
        ov.querySelector(".overlay-body").innerHTML = `
          <div class="stack">
            <div class="card card-hero stack">
              <div class="row-between">
                <div>
                  <div class="bold" style="font-size:18px">⚡ Build Your Private NTA Custom Test</div>
                  <div class="muted small">Choose any subjects &amp; chapters below. Only YOU can take this test. All questions are 🛡 AI-verified!</div>
                </div>
                <span class="badge badge-paid">${isOwn ? "OWNER FREE" : `Extra ₹${priceInr} / ${priceStars}⭐`}</span>
              </div>
              <input class="input" id="uct-title" value="${esc(titleVal)}" placeholder="Test Name (e.g. My Physics + Botany Grand Revision)" />
              <div class="grid-2">
                <div>
                  <label class="muted small">Total Questions</label>
                  <select class="input" id="uct-q">
                    ${[30, 45, 60, 90, 120, 180].map((n) => `<option value="${n}" ${n === qCount ? "selected" : ""}>${n} Questions (${n * 4} marks)</option>`).join("")}
                  </select>
                </div>
                <div>
                  <label class="muted small">Duration</label>
                  <select class="input" id="uct-dur">
                    ${[30, 45, 60, 90, 120, 180].map((m) => `<option value="${m}" ${m === durMin ? "selected" : ""}>${m} minutes</option>`).join("")}
                  </select>
                </div>
              </div>
              <div class="row-between">
                <span class="small bold">Selected: ${pickedChs.size} chapter(s) across ${pickedSubs.size} subject(s)</span>
                <button class="btn btn-primary" id="uct-create-go">${isOwn ? "🚀 Create & Launch Test" : `💳 Create & Pay ₹${priceInr}`}</button>
              </div>
            </div>

            <div class="chip-bar">
              ${subs.map((s) => `<button class="chip ${s.subject === activeSub ? "active" : ""}" data-usub="${esc(s.subject)}">${esc(s.subject)}</button>`).join("")}
            </div>

            <div class="stack">
              ${chs.map((c) => `
                <div class="switch-row" style="cursor:pointer;${pickedChs.has(c.chapter) ? "border-color:var(--primary);background:var(--primary-soft)" : ""}" data-uch="${esc(c.chapter)}">
                  <div><div class="bold small">${pickedChs.has(c.chapter) ? "✅ " : ""}${esc(c.chapter)}</div><div class="muted small">${c.questions} questions available</div></div>
                  <span class="small bold" style="color:var(--primary)">${pickedChs.has(c.chapter) ? "Selected" : "+ Add"}</span>
                </div>`).join("")}
            </div>
          </div>`;

        $("uct-title").oninput = (e) => { titleVal = e.target.value; };
        $("uct-q").onchange = (e) => { qCount = Number(e.target.value); durMin = qCount; drawBuilder(); };
        $("uct-dur").onchange = (e) => { durMin = Number(e.target.value); };
        ov.querySelectorAll("[data-usub]").forEach((b) => (b.onclick = () => { activeSub = b.dataset.usub; drawBuilder(); }));
        ov.querySelectorAll("[data-uch]").forEach((r) => {
          r.onclick = () => {
            const ch = r.dataset.uch;
            if (pickedChs.has(ch)) {
              pickedChs.delete(ch);
            } else {
              pickedChs.add(ch);
              pickedSubs.add(activeSub);
            }
            drawBuilder();
          };
        });
        $("uct-create-go").onclick = async () => {
          if (!pickedChs.size) { toast("Please select at least 1 chapter!"); return; }
          const btn = $("uct-create-go");
          btn.disabled = true;
          btn.textContent = "⏳ Building AI-Verified Test...";
          try {
            const created = await api("/api/tests/custom_create", {
              method: "POST",
              body: {
                title: titleVal,
                subjects: Array.from(pickedSubs),
                chapters: Array.from(pickedChs),
                total_questions: qCount,
                duration_minutes: durMin,
              },
            });
            const tObj = created.test;
            closeOverlay();
            if (tObj.unlocked) {
              toast("✅ Custom Test ready! Launching...");
              S.testsData = await api("/api/tests");
              const found = (S.testsData.tests || []).find((x) => x.id === tObj.id);
              if (found) openTestOverviewOverlay(found);
              else switchTab("tests");
            } else {
              toast("✅ Custom Test created! Complete payment to unlock.");
              await switchTab("tests");
              openPayModal("test", tObj.id, `Extra ₹${tObj.price_inr} / ${tObj.price_stars}⭐ to unlock your Private Custom Test (Not included in Practice Pass)`);
            }
          } catch (err) {
            toast("❌ " + err.message);
            btn.disabled = false;
            btn.textContent = isOwn ? "🚀 Create & Launch Test" : `💳 Create & Pay ₹${priceInr}`;
          }
        };
      }
      drawBuilder();
    } catch (err) {
      toast(err.message);
      closeOverlay();
    }
  }

  function openTestOverviewOverlay(t) {
    const ov = $("overlay-root"); ov.classList.remove("hidden");
    const perSec = Math.round(t.total_questions / 4);
    const hrs = Math.floor(t.duration_minutes / 60), mins = t.duration_minutes % 60;
    const durStr = hrs ? `${hrs}h ${mins ? mins + "m" : ""}` : `${mins}m`;

    ov.innerHTML = `
      <div class="overlay-header">
        <button class="btn btn-ghost btn-sm" id="ov-back">← All Tests</button>
        <div class="bold small">${esc(t.badge)} · ${esc(t.batch)}</div>
        <div></div>
      </div>
      <div class="overlay-body">
        <div class="res-wrap">
          <!-- Modern Emerald-Indigo Mock Hero Banner -->
          <div class="mock-hero-card">
            <div class="row-between">
              <span class="badge" style="background:rgba(255,255,255,0.18);color:#fff">${esc(t.badge)} PAPER</span>
              <span class="badge" style="background:rgba(250,204,21,0.22);color:#fde047">NTA NEET PATTERN</span>
            </div>
            <div>
              <h1 class="page-title" style="color:#fff;margin:0">${esc(t.title)}</h1>
              <div style="font-size:13px;opacity:0.86;margin-top:4px">${esc(t.batch)} · AI-Verified Questions &amp; Deep Post-Test Analytics</div>
            </div>
            <div class="mock-kpi-strip">
              <div class="mock-kpi-glass"><div class="bold" style="font-size:21px">${t.total_questions}</div><div style="font-size:11px;opacity:0.85">QUESTIONS</div></div>
              <div class="mock-kpi-glass"><div class="bold" style="font-size:21px">${durStr}</div><div style="font-size:11px;opacity:0.85">DURATION</div></div>
              <div class="mock-kpi-glass"><div class="bold" style="font-size:21px">${t.max_marks}</div><div style="font-size:11px;opacity:0.85">MAX MARKS</div></div>
            </div>
          </div>

          <!-- Marking Scheme Pills -->
          <div class="grid-3">
            <div class="stat-box" style="border-color:rgba(16,185,129,0.35);background:rgba(16,185,129,0.08);text-align:center">
              <div class="stat-val" style="color:#10b981">+4</div><div class="stat-lbl">Correct</div>
            </div>
            <div class="stat-box" style="border-color:rgba(239,68,68,0.35);background:rgba(239,68,68,0.08);text-align:center">
              <div class="stat-val" style="color:#ef4444">−1</div><div class="stat-lbl">Wrong</div>
            </div>
            <div class="stat-box" style="text-align:center">
              <div class="stat-val">0</div><div class="stat-lbl">Skipped</div>
            </div>
          </div>

          <!-- 4-Section Blueprint Grid -->
          <div class="card stack">
            <div class="bold">SECTION BLUEPRINT</div>
            <div class="mock-sec-grid">
              <div class="mock-sec-box" style="border-left-color:#3b82f6"><div class="bold">⚡ Physics</div><div class="muted xs">${perSec} Qs · ${perSec * 4} marks</div></div>
              <div class="mock-sec-box" style="border-left-color:#f59e0b"><div class="bold">⚗️ Chemistry</div><div class="muted xs">${perSec} Qs · ${perSec * 4} marks</div></div>
              <div class="mock-sec-box" style="border-left-color:#10b981"><div class="bold">🌿 Botany</div><div class="muted xs">${perSec} Qs · ${perSec * 4} marks</div></div>
              <div class="mock-sec-box" style="border-left-color:#ec4899"><div class="bold">🫀 Zoology</div><div class="muted xs">${perSec} Qs · ${perSec * 4} marks</div></div>
            </div>
          </div>

          <!-- NTA Exam Rules & Launch -->
          <div class="card stack">
            <div class="bold">Before You Begin</div>
            <div class="muted small" style="line-height:1.6">
              • Server-synced exam timer runs continuously and auto-submits at 0:00.<br/>
              • Use <b>SAVE &amp; MARK FOR REVIEW</b> to keep an answer evaluated while flagging it.<br/>
              • Every question is checked by ELISHA AI Verification Guard.
            </div>
            <label class="row-wrap small" style="cursor:pointer"><input type="checkbox" id="inst-chk" checked /><span>I have read and understood the NTA exam rules.</span></label>
            <button class="btn btn-primary btn-block" id="begin-cbt-btn">🚀 Launch NTA Exam Room →</button>
          </div>
        </div>
      </div>`;

    $("ov-back").onclick = closeOverlay;
    $("begin-cbt-btn").onclick = async () => {
      if (!$("inst-chk").checked) { toast("Confirm instructions first."); return; }
      $("begin-cbt-btn").disabled = true; $("begin-cbt-btn").textContent = "⏳ Launching NTA CBT Room...";
      try {
        launchCbtExamRoom(await api("/api/tests/start", { method: "POST", body: { test_id: t.id } }));
      } catch (err) {
        closeOverlay();
        if (err.payload && err.payload.pay_target) openPayModal(err.payload.pay_target, err.payload.target_id || "practice_pass", err.message);
        else toast(err.message);
      }
    };
  }


  function launchCbtExamRoom(sess) {
    const ov = $("overlay-root");
    const qs = sess.questions || [];
    const answers = Object.assign({}, sess.answers || {});
    const marked = new Set(sess.marked || []);
    const visited = new Set(sess.visited || [0]);
    const timeMap = {};
    let idx = 0, remaining = sess.remaining_sec || 3600, qTickStart = Date.now(), timerHandle = null;

    const u = (S.boot && S.boot.user) || {};
    const candAvatar = (u.photo_url || `/api/avatar/user/${u.user_id || 0}`) + `${(u.photo_url || "").includes("?") ? "&" : "?"}v=${encodeURIComponent(u.selected_avatar || "original")}`;

    function recTime() {
      timeMap[String(idx)] = (timeMap[String(idx)] || 0) + Math.max(0, Math.round((Date.now() - qTickStart) / 1000));
      qTickStart = Date.now();
    }
    async function sync() {
      try {
        await api("/api/tests/save", {
          method: "POST",
          body: { attempt_id: sess.attempt_id, answers, marked: Array.from(marked), visited: Array.from(visited), time_map: timeMap },
        });
      } catch (_) {}
    }
    function counts() {
      let ans = 0, notAns = 0, notVis = 0, rev = 0, ansRev = 0;
      for (let i = 0; i < qs.length; i++) {
        const a = !!answers[String(i)], m = marked.has(i), v = visited.has(i);
        if (a && m) ansRev++; else if (m) rev++; else if (a) ans++; else if (v) notAns++; else notVis++;
      }
      return { ans, notAns, notVis, rev, ansRev };
    }
    async function doSubmit() {
      if (timerHandle) clearInterval(timerHandle);
      recTime();
      ov.innerHTML = `<div class="loader-wrap"><div class="spinner"></div><div class="bold">Evaluating AI-verified NEET score...</div></div>`;
      try {
        renderMockResultView(await api("/api/tests/submit", { method: "POST", body: { attempt_id: sess.attempt_id, answers, time_map: timeMap } }));
      } catch (e) { toast(e.message); closeOverlay(); }
    }
    function openSubConfirm() {
      const c = counts();
      openModal(`
        <div class="stack">
          <h3 class="section-title">Submit test?</h3>
          <div class="muted small">${fmtTimeMMSS(remaining)} still on the clock.</div>
          <div class="grid-2">
            <div class="stat-box"><div class="stat-val" style="color:#16a34a">${c.ans + c.ansRev}</div><div class="stat-lbl">Answered</div></div>
            <div class="stat-box"><div class="stat-val" style="color:#dc2626">${c.notAns}</div><div class="stat-lbl">Not answered</div></div>
            <div class="stat-box"><div class="stat-val">${c.notVis}</div><div class="stat-lbl">Not visited</div></div>
            <div class="stat-box"><div class="stat-val" style="color:#3b2f9e">${c.rev + c.ansRev}</div><div class="stat-lbl">For review</div></div>
          </div>
          <div class="row-wrap">
            <button class="btn btn-primary" style="flex:1" id="cs-now">Submit now</button>
            <button class="btn btn-ghost" style="flex:1" id="cs-back">Back to test</button>
          </div>
        </div>`);
      $("cs-now").onclick = () => { closeModal(); doSubmit(); };
      $("cs-back").onclick = closeModal;
    }
    function openInstructionsQuick() {
      openModal(`
        <div class="stack">
          <div class="row-between"><h3 class="section-title">📋 Exam Instructions</h3><button class="btn btn-ghost btn-sm" id="qi-x">✕</button></div>
          <div class="muted small" style="line-height:1.6">
            • Marking Scheme: <b>+4</b> for Correct, <b>-1</b> for Wrong, <b>0</b> for Skipped.<br/>
            • <b>SAVE &amp; NEXT</b> saves your choice and moves forward.<br/>
            • <b>SAVE &amp; MARK FOR REVIEW</b> keeps your answer counted for evaluation and flags the question.<br/>
            • <b>MARK FOR REVIEW &amp; NEXT</b> clears selection and flags for later.<br/>
            • All questions are checked by ELISHA AI Verification Guard.
          </div>
          <button class="btn btn-primary btn-block" id="qi-ok">Resume Test</button>
        </div>`);
      $("qi-x").onclick = closeModal;
      $("qi-ok").onclick = closeModal;
    }

    function drawExam() {
      visited.add(idx);
      const q = qs[idx], curSec = q.section, c = counts();
      const secs = ["Physics", "Chemistry", "Botany", "Zoology"].filter((s) => qs.some((x) => x.section === s));
      const secQs = qs.filter((x) => x.section === curSec);
      const palHtml = secQs.map((x) => {
        const i = x.index, a = !!answers[String(i)], m = marked.has(i), v = visited.has(i);
        const cls = (a && m) ? "ansreview" : m ? "review" : a ? "ans" : v ? "notans" : "";
        return `<button class="nta-pbtn ${cls} ${i === idx ? "current" : ""}" data-jump="${i}">${i + 1}</button>`;
      }).join("");
      const opts = [["A", q.option_a], ["B", q.option_b], ["C", q.option_c], ["D", q.option_d]];
      const sel = answers[String(idx)] || "";

      ov.innerHTML = `
        <div class="nta-shell">
          <!-- Authentic NTA Candidate Header (with real Candidate DP & Safe Clearance) -->
          <div class="nta-header">
            <div class="nta-cand-block">
              <button class="btn btn-ghost btn-sm" id="cbt-exit-btn">← Back</button>
              <div class="nta-cand-dp"><img data-el-avatar="${esc(candAvatar)}" alt="" /></div>
              <div class="nta-meta-grid">
                <span class="nta-meta-lbl">Candidate Name</span>
                <span class="nta-meta-val accent">: ${esc(u.first_name || "Scholar")}</span>
                <span class="nta-meta-lbl">Test Name</span>
                <span class="nta-meta-val accent">: ${esc(sess.test.title)} ${sess.test.is_live ? '<span class="badge badge-live" style="padding:1px 7px;margin-left:4px">Live</span>' : ""}</span>
                <span class="nta-meta-lbl">Remaining Time</span>
                <span>: <span class="nta-timer-badge" id="cbt-timer">${fmtTimeMMSS(remaining)}</span></span>
              </div>
            </div>
            <button class="btn btn-ghost btn-sm" id="cbt-inst-btn">View Instructions</button>
          </div>

          <!-- Subject Tabs Strip -->
          <div class="nta-sub-strip">
            ${secs.map((s) => `<button class="nta-sub-pill ${s === curSec ? "active" : ""}" data-sec="${s}">${s}</button>`).join("")}
          </div>

          <!-- Full-Width NTA Split Workspace -->
          <div class="nta-split">
            <div class="nta-main-pane">
              <div>
                <div class="nta-q-head">
                  <div class="nta-q-title">Question ${idx + 1}:</div>
                  <span class="nta-pill-meta">Marks: <b style="color:#16a34a">+4</b> <b style="color:#dc2626">-1</b></span>
                  <span class="nta-pill-meta">Type: Single</span>
                  <span class="badge badge-free">🛡 AI Verified</span>
                </div>
                <div class="nta-q-text">${formatQuestionStemLinesHtml(q.question_text, q)}</div>
                <div class="opt-list">
                  ${opts.map(([k, txt]) => `
                    <button class="nta-opt-row ${sel === k ? "selected" : ""}" data-copt="${k}">
                      <span class="nta-opt-circle">${k}</span>
                      <span>${esc(txt)}</span>
                    </button>`).join("")}
                </div>
              </div>

              <!-- Authentic 2-Row NTA Action Bar -->
              <div class="nta-footer-bar">
                <div class="nta-footer-row">
                  <div class="row-wrap">
                    <button class="btn nta-btn-green btn-sm" id="cbt-sn">SAVE &amp; NEXT</button>
                    <button class="btn btn-ghost btn-sm" id="cbt-clr">CLEAR</button>
                  </div>
                  <div class="row-wrap">
                    <button class="btn nta-btn-blue btn-sm" id="cbt-smr">SAVE &amp; MARK FOR REVIEW</button>
                    <button class="btn nta-btn-amber btn-sm" id="cbt-mrn">MARK FOR REVIEW &amp; NEXT</button>
                  </div>
                </div>
                <div class="nta-footer-row">
                  <div class="row-wrap">
                    <button class="btn btn-ghost btn-sm" id="cbt-prev" ${idx === 0 ? "disabled" : ""}>← BACK</button>
                    <button class="btn btn-ghost btn-sm" id="cbt-next" ${idx + 1 >= qs.length ? "disabled" : ""}>NEXT →</button>
                  </div>
                  <button class="btn nta-btn-green btn-sm" style="padding:9px 26px" id="cbt-sub-b">SUBMIT</button>
                </div>
              </div>
            </div>

            <!-- Right NTA Palette Panel -->
            <div class="nta-side-pane">
              <div class="nta-legend-2col">
                <div class="nta-leg-row"><span class="nta-chip-shape nta-chip-ans">${c.ans}</span><span>Answered</span></div>
                <div class="nta-leg-row"><span class="nta-chip-shape nta-chip-notans">${c.notAns}</span><span>Not Answered</span></div>
                <div class="nta-leg-row"><span class="nta-chip-shape nta-chip-notvis">${c.notVis}</span><span>Not Visited</span></div>
                <div class="nta-leg-row"><span class="nta-chip-shape nta-chip-rev">${c.rev}</span><span>Mark for review</span></div>
                <div class="nta-leg-row nta-leg-full"><span class="nta-chip-shape nta-chip-ansrev">${c.ansRev}</span><span>Answered &amp; Marked for Revision (will be considered for evaluation)</span></div>
              </div>
              <div class="bold small" style="color:var(--primary);letter-spacing:0.6px;margin-top:4px">• ${esc(curSec.toUpperCase())}</div>
              <div class="nta-pal-grid-8">${palHtml}</div>
            </div>
          </div>
        </div>`;

      $("cbt-exit-btn").onclick = openSubConfirm;
      $("cbt-inst-btn").onclick = openInstructionsQuick;
      $("cbt-sub-b").onclick = openSubConfirm;
      ov.querySelectorAll("[data-sec]").forEach((b) => (b.onclick = () => { const f = qs.find((x) => x.section === b.dataset.sec); if (f) { recTime(); idx = f.index; drawExam(); } }));
      ov.querySelectorAll("[data-copt]").forEach((b) => (b.onclick = () => { haptic("light"); answers[String(idx)] = b.dataset.copt; drawExam(); sync(); }));
      $("cbt-clr").onclick = () => { delete answers[String(idx)]; marked.delete(idx); drawExam(); sync(); };
      $("cbt-prev").onclick = () => { if (idx > 0) { recTime(); idx--; drawExam(); } };
      $("cbt-next").onclick = () => { if (idx + 1 < qs.length) { recTime(); idx++; drawExam(); } };
      $("cbt-sn").onclick = () => { marked.delete(idx); recTime(); if (idx + 1 < qs.length) idx++; drawExam(); sync(); };
      $("cbt-smr").onclick = () => { marked.add(idx); recTime(); if (idx + 1 < qs.length) idx++; drawExam(); sync(); };
      $("cbt-mrn").onclick = () => { delete answers[String(idx)]; marked.add(idx); recTime(); if (idx + 1 < qs.length) idx++; drawExam(); sync(); };
      ov.querySelectorAll("[data-jump]").forEach((b) => (b.onclick = () => { recTime(); idx = Number(b.dataset.jump); drawExam(); }));
    }

    timerHandle = setInterval(() => {
      remaining--;
      const el = $("cbt-timer");
      if (el) el.textContent = fmtTimeMMSS(remaining);
      if (remaining <= 0) doSubmit();
    }, 1000);
    drawExam();
  }

  async function openMockResultOverlay(attemptId) {
    const ov = $("overlay-root"); ov.classList.remove("hidden");
    ov.innerHTML = `<div class="loader-wrap"><div class="spinner"></div></div>`;
    try { renderMockResultView(await api(`/api/tests/result/${attemptId}`)); } catch (e) { toast(e.message); closeOverlay(); }
  }

  function renderMockResultView(res) {
    const ov = $("overlay-root");
    const isOwner = !!(S.boot && S.boot.user && S.boot.user.is_owner);
    let subView = "analysis", revFilter = "ALL", revSec = "ALL";
    const aiRevCache = {};

    const totalQs = Math.max(1, (res.correct || 0) + (res.wrong || 0) + (res.skipped || 0));
    const attempted = (res.correct || 0) + (res.wrong || 0);
    const accPct = attempted > 0 ? Math.round((res.correct / attempted) * 100) : 0;
    const attPct = Math.round((attempted / totalQs) * 100);
    const avgSecPerQ = attempted > 0 ? Math.round((res.duration_used_sec || 0) / attempted) : 0;
    const posMarks = (res.correct || 0) * 4;
    const negLost = res.wrong || 0;
    const scorePct = Math.max(0, Math.min(100, Math.round((Math.max(0, res.score) / Math.max(1, res.max_marks)) * 100)));
    const circ = 2 * Math.PI * 46;
    const off = circ - (scorePct / 100) * circ;

    function draw() {
      let body = "";
      if (subView === "analysis") {
        const secColors = { Physics: "#3b82f6", Chemistry: "#f59e0b", Botany: "#10b981", Zoology: "#ec4899" };
        body = `
          <div class="stack">
            <!-- Hero Score Gauge & Key Telemetry -->
            <div class="card card-hero stack">
              <div class="row-between" style="flex-wrap:wrap;gap:14px">
                <div class="row-wrap" style="gap:16px">
                  <div class="res-ring" style="width:104px;height:104px">
                    <svg viewBox="0 0 112 112" style="width:104px;height:104px">
                      <circle class="ring-bg" cx="56" cy="56" r="46"></circle>
                      <circle class="ring-fg" cx="56" cy="56" r="46" stroke-dasharray="${circ}" stroke-dashoffset="${off}"></circle>
                    </svg>
                    <div class="res-ring-center">
                      <div class="bold" style="font-size:21px;color:var(--primary)">${res.score >= 0 ? "+" + res.score : res.score}</div>
                      <div class="muted xs">of ${res.max_marks}</div>
                    </div>
                  </div>
                  <div>
                    <span class="badge badge-pass">NTA EVALUATION REPORT</span>
                    <div class="bold" style="font-size:19px;margin-top:4px">${esc(res.test_title)}</div>
                    <div class="muted small">Time Taken: <b>${fmtTimeMMSS(res.duration_used_sec)}</b> · Pace: <b>${avgSecPerQ}s / Q</b></div>
                  </div>
                </div>
                <div class="row-wrap">
                  <button class="btn btn-primary btn-sm" id="mr-go-rev">📖 Review All ${totalQs} Qs →</button>
                </div>
              </div>

              <div class="grid-4">
                <div class="stat-box"><div class="stat-lbl">Accuracy</div><div class="stat-val" style="color:var(--primary)">${accPct}%</div><div class="muted xs">${attPct}% attempted</div></div>
                <div class="stat-box"><div class="stat-lbl">Correct</div><div class="stat-val" style="color:#10b981">${res.correct}</div><div class="muted xs">+${posMarks} marks</div></div>
                <div class="stat-box"><div class="stat-lbl">Wrong</div><div class="stat-val" style="color:#ef4444">${res.wrong}</div><div class="muted xs">−${negLost} lost</div></div>
                <div class="stat-box"><div class="stat-lbl">Skipped</div><div class="stat-val" style="color:var(--accent)">${res.skipped}</div><div class="muted xs">0 marks</div></div>
              </div>
            </div>

            <!-- Positive vs Negative Impact Card -->
            <div class="card stack">
              <div class="row-between">
                <div class="bold">⚖️ Positive vs Negative Marking Impact</div>
                <span class="muted xs">Net: <b>${res.score >= 0 ? "+" + res.score : res.score}</b></span>
              </div>
              <div class="grid-2 small">
                <div class="switch-row" style="border-color:rgba(16,185,129,0.35)">
                  <span>✅ Marks Gained</span>
                  <b style="color:#10b981">+${posMarks}</b>
                </div>
                <div class="switch-row" style="border-color:rgba(239,68,68,0.35)">
                  <span>⚠️ Lost to Negative Marking</span>
                  <b style="color:#ef4444">−${negLost} (Potential +${negLost * 5} swing!)</b>
                </div>
              </div>
            </div>

            <!-- Subject-wise Deep Performance Matrix -->
            <div class="stack">
              <h3 class="section-title">📊 Section-wise Breakdown</h3>
              <div class="grid-2">
                ${(res.sections || []).map((s) => {
                  const col = secColors[s.section] || "#10b981";
                  const pctBar = Math.max(0, Math.min(100, Math.round((Math.max(0, s.score) / Math.max(1, s.max_marks)) * 100)));
                  return `
                    <div class="card stack" style="border-left:4px solid ${col}">
                      <div class="row-between">
                        <div class="bold" style="font-size:16px">${esc(s.section)}</div>
                        <div class="bold" style="color:${col};font-size:16px">${s.score} <span class="muted xs">/ ${s.max_marks}</span></div>
                      </div>
                      <div class="pbar"><div class="pbar-fill" style="width:${pctBar}%;background:${col}"></div></div>
                      <div class="row-between muted xs">
                        <span><b style="color:#10b981">${s.right}✓</b> · <b style="color:#ef4444">${s.wrong}✗</b> · ${s.skipped} skip</span>
                        <span><b>${s.accuracy}% acc</b> · ${fmtTimeMMSS(s.time_sec || 0)}</span>
                      </div>
                    </div>`;
                }).join("")}
              </div>
            </div>

            <!-- Weak Chapters Action Plan -->
            ${(res.focus_areas || []).length ? `
              <div class="card stack">
                <div class="row-between"><div class="bold">🎯 Weak Chapters to Drill Next</div><span class="muted xs">Highest mark recovery</span></div>
                ${res.focus_areas.map((f) => `
                  <div class="switch-row">
                    <div><div class="bold small">${esc(f.chapter)}</div><div class="muted xs">${esc(f.subject)} · ${f.wrong} wrong · ${f.skipped} skipped of ${f.total}</div></div>
                    <button class="btn btn-soft btn-sm" data-rf-sub="${esc(f.subject)}" data-rf-ch="${esc(f.chapter)}">Practise →</button>
                  </div>`).join("")}
              </div>` : ""}
          </div>`;
      } else if (subView === "leaderboard" && isOwner) {
        body = `<div class="stack">${(res.leaderboard || []).map((r) => `<div class="lb-row ${r.is_me ? "me" : ""}"><div class="row-wrap"><div class="bold" style="width:24px">#${r.rank}</div><div class="avatar-sm" style="width:32px;height:32px"><img data-el-avatar="${esc(r.avatar_url)}" /></div><div><div class="bold small">${esc(r.name)}</div><div class="muted xs">${r.right} right · ${r.wrong} wrong</div></div></div><div class="bold" style="color:var(--primary)">${r.score}</div></div>`).join("") || `<div class="card muted">No attempts yet.</div>`}</div>`;
      } else {
        const allRev = res.review || [];
        const items = allRev.filter((q) => (revFilter === "ALL" || q.status === revFilter) && (revSec === "ALL" || q.section === revSec));
        body = `
          <div class="stack">
            <!-- Filter Bar -->
            <div class="chip-bar">
              ${[["ALL", `All (${allRev.length})`], ["CORRECT", `✓ Right (${res.correct})`], ["WRONG", `✕ Wrong (${res.wrong})`], ["SKIPPED", `Skipped (${res.skipped})`]].map(([f, lbl]) => `<button class="chip ${revFilter === f ? "active" : ""}" data-revf="${f}">${lbl}</button>`).join("")}
            </div>
            <div class="chip-bar">
              ${["ALL", "Physics", "Chemistry", "Botany", "Zoology"].map((s) => `<button class="chip ${revSec === s ? "active" : ""}" data-revs="${s}">${s === "ALL" ? "All Sections" : s}</button>`).join("")}
            </div>

            <!-- Interactive Color-Coded Question Jump Map -->
            <div class="rev-jump-grid">
              ${items.slice(0, 180).map((q) => {
                const c = q.status === "CORRECT" ? "cor" : q.status === "WRONG" ? "wrg" : "skp";
                return `<button class="rev-q-dot ${c}" data-jump-rev="rev-card-${q.index}">${q.index + 1}</button>`;
              }).join("")}
            </div>

            <!-- Detailed Review Cards with Line-by-Line Stems -->
            ${items.slice(0, 60).map((q) => {
              const exp = aiRevCache[q.id];
              const badgeCls = q.status === "CORRECT" ? "badge-free" : q.status === "WRONG" ? "badge-live" : "badge-lock";
              return `
                <div class="card stack" id="rev-card-${q.index}" style="gap:10px">
                  <div class="row-between">
                    <div class="row-wrap">
                      <span class="badge ${badgeCls}">Q${q.index + 1} · ${q.status}</span>
                      <span class="pp-sub-pill" style="${_subjectPillStyle(q.subject)}">${esc(q.section)}</span>
                      <span class="muted xs">${esc(q.chapter || "")}</span>
                    </div>
                    <div class="row-wrap">
                      <span class="muted xs">⏱ ${fmtTimeMMSS(q.time_sec || 0)}</span>
                      <button class="pp-ico-btn" style="width:30px;height:30px;font-size:12px" data-mrev-rep="${q.id}" title="Report">⚑</button>
                    </div>
                  </div>
                  ${formatQuestionStemLinesHtml(q.question_text, q)}
                  <div class="mistake-compare">
                    <div><span class="bold" style="color:#10b981">✓ Correct:</span> (${q.correct_option}) ${esc(q["option_" + q.correct_option.toLowerCase()])}</div>
                    <div>${q.selected_option ? `<span class="bold" style="color:${q.selected_option === q.correct_option ? "#10b981" : "#ef4444"}">Your Pick:</span> (${q.selected_option}) ${esc(q["option_" + q.selected_option.toLowerCase()])}` : `<span class="muted">Not Attempted (Skipped)</span>`}</div>
                  </div>
                  <button class="btn btn-soft btn-sm" style="width:fit-content" data-rev-ai="${q.id}">🧠 AI Deep Explanation</button>
                  ${exp ? `<div class="ai-box"><div class="bold">${esc(exp.concept)}</div><div><b>Why correct:</b> ${esc(exp.why_correct)}</div>${(exp.why_others_wrong || []).length ? `<div><b>Why others are wrong:</b><ul style="margin:4px 0 0 18px;padding:0">${exp.why_others_wrong.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}<div><b>Remember:</b> ${esc(exp.remember)}</div></div>` : ""}
                </div>`;
            }).join("")}
          </div>`;
      }

      ov.innerHTML = `
        <div class="overlay-header">
          <button class="btn btn-ghost btn-sm" id="ov-back">← All Tests</button>
          <div class="bold">Test Analysis &amp; Review</div>
          <div></div>
        </div>
        <div class="overlay-body">
          <div class="seg-tabs" style="margin-bottom:14px;grid-template-columns:repeat(${isOwner ? 3 : 2},1fr)">
            <button class="seg-btn ${subView === "analysis" ? "active" : ""}" data-sv="analysis">📊 Analysis</button>
            ${isOwner ? `<button class="seg-btn ${subView === "leaderboard" ? "active" : ""}" data-sv="leaderboard">🏆 Ranks</button>` : ""}
            <button class="seg-btn ${subView === "review" ? "active" : ""}" data-sv="review">📖 Review (${totalQs})</button>
          </div>
          ${body}
        </div>`;

      $("ov-back").onclick = () => { closeOverlay(); switchTab("tests"); };
      $("mr-go-rev")?.addEventListener("click", () => { subView = "review"; draw(); });
      ov.querySelectorAll("[data-sv]").forEach((b) => (b.onclick = () => { subView = b.dataset.sv; draw(); }));
      ov.querySelectorAll("[data-revf]").forEach((b) => (b.onclick = () => { revFilter = b.dataset.revf; draw(); }));
      ov.querySelectorAll("[data-revs]").forEach((b) => (b.onclick = () => { revSec = b.dataset.revs; draw(); }));
      ov.querySelectorAll("[data-jump-rev]").forEach((b) => (b.onclick = () => { const el = $(b.dataset.jumpRev); if (el) el.scrollIntoView({ behavior: "smooth", block: "start" }); }));
      ov.querySelectorAll("[data-rf-sub]").forEach((b) => (b.onclick = () => startPracticeSession({ title: b.dataset.rfCh, subject: b.dataset.rfSub, chapters: [b.dataset.rfCh], limit: 20 })));
      ov.querySelectorAll("[data-mrev-rep]").forEach((b) => {
        b.onclick = () => {
          const q = (res.review || []).find((x) => String(x.id) === b.dataset.mrevRep);
          if (q && typeof openReportQuestionModal === "function") openReportQuestionModal(q);
        };
      });
      ov.querySelectorAll("[data-rev-ai]").forEach((b) => (b.onclick = async () => {
        const qid = Number(b.dataset.revAi);
        b.disabled = true; b.textContent = "🧠 Loading...";
        try { aiRevCache[qid] = await api("/api/ai/explain", { method: "POST", body: { question_id: qid } }); draw(); }
        catch (e) { toast(e.message); b.disabled = false; b.textContent = "🧠 AI Deep Explanation"; }
      }));
    }
    draw();
  }


  // ============================================================================
  // 4. STORE & LIBRARY (SEPARATE PDF PRICING + IN-APP PDF READER — NO DM!)
  // ============================================================================
  function renderStore() {
    const cats = ["All", "Notes", "Q-banks", "Bundles"];
    const subs = ["All", "Physics", "Chemistry", "Botany", "Zoology", "General"];

    const grid = S.storeItems.length
      ? S.storeItems.map((it) => {
          const priceBadge = it.is_locked
            ? `<span class="badge badge-lock">🔒 Locked</span>`
            : it.is_free
            ? `<span class="badge badge-free">FREE</span>`
            : it.can_read
            ? `<span class="badge badge-free">✓ Owned</span>`
            : `<span class="badge badge-paid">🔒 ₹${it.price_inr} / ${it.price_stars}⭐</span>`;
          const actionBtn = it.is_locked && !S.boot.user.is_owner
            ? `<button class="btn btn-ghost btn-sm" disabled>Locked</button>`
            : it.can_read
            ? `<button class="btn btn-primary btn-sm" data-read-pdf="${esc(it.id)}">📖 Read PDF</button>`
            : `<button class="btn btn-accent btn-sm" data-buy-pdf="${esc(it.id)}">💳 Buy PDF</button>`;
          return `
            <div class="book-card">
              <div class="book-cover" style="background:linear-gradient(145deg, ${esc(it.cover_color || "#10b981")}, #064e3b)">
                <div class="row-between"><span class="badge" style="background:rgba(0,0,0,0.3);color:#fff">${esc(it.category)}</span>${it.pages ? `<span class="small" style="opacity:0.9">${it.pages}p</span>` : ""}</div>
                <div class="book-cover-title">${esc(it.title)}</div>
              </div>
              <div class="book-body">
                <div class="muted small">${esc(it.subject)} · ${esc(it.size_label || "PDF")}</div>
                <div class="row-between">${priceBadge}${actionBtn}</div>
              </div>
            </div>`;
        }).join("")
      : `<div class="card stack" style="text-align:center;padding:30px"><div style="font-size:36px">📄</div><div class="bold">No PDFs in Store yet</div><div class="muted small">PDFs uploaded by the Owner appear here and open directly inside the built-in PDF reader.</div></div>`;

    $("view-root").innerHTML = `
      <div class="stack">
        <div class="row-between">
          <div><h2 class="section-title" style="font-size:22px">Store</h2><div class="muted">Read PDFs smoothly inside the app. Paid PDFs unlock individually (separate from Pass).</div></div>
          <button class="btn btn-soft btn-sm" id="go-lib-btn">📚 Library</button>
        </div>
        <input class="input" id="store-search" placeholder="Search notes, Q-banks, modules..." value="${esc(S.storeQ)}" />
        <div class="seg-tabs" style="grid-template-columns:repeat(4,1fr)">${cats.map((c) => `<button class="seg-btn ${S.storeCat === c ? "active" : ""}" data-sc="${c}">${c}</button>`).join("")}</div>
        <div class="chip-bar">${subs.map((s) => `<button class="chip ${S.storeSub === s ? "active" : ""}" data-ss="${s}">${s === "All" ? "All subjects" : s}</button>`).join("")}</div>
        <div class="store-grid">${grid}</div>
      </div>`;

    let deb = null;
    $("store-search").oninput = (e) => { S.storeQ = e.target.value; clearTimeout(deb); deb = setTimeout(() => switchTab("store"), 280); };
    $("go-lib-btn").onclick = () => switchTab("library");
    document.querySelectorAll("[data-sc]").forEach((b) => (b.onclick = () => { S.storeCat = b.dataset.sc; switchTab("store"); }));
    document.querySelectorAll("[data-ss]").forEach((b) => (b.onclick = () => { S.storeSub = b.dataset.ss; switchTab("store"); }));
    document.querySelectorAll("[data-read-pdf]").forEach((b) => {
      b.onclick = async () => {
        const it = S.storeItems.find((x) => x.id === b.dataset.readPdf);
        if (!it) return;
        if (!it.in_library && it.is_free) { try { await api("/api/store/claim", { method: "POST", body: { item_id: it.id } }); } catch (_) {} }
        openInAppPdfViewer(it);
      };
    });
    document.querySelectorAll("[data-buy-pdf]").forEach((b) => {
      b.onclick = () => openPayModal("pdf", b.dataset.buyPdf, "Paid PDF (Separate from Practice Pass)");
    });
  }

  function renderLibrary() {
    const listHtml = S.libItems.length
      ? S.libItems.map((it) => `
          <div class="card row-between">
            <div class="row-wrap"><div class="sub-icon" style="background:${esc(it.cover_color || "#10b981")}">📄</div><div><div class="bold">${esc(it.title)}</div><div class="muted small">${esc(it.subject)} · ${esc(it.category)} · ${esc(it.size_label || "PDF")}</div></div></div>
            <button class="btn btn-primary btn-sm" data-lib-read="${esc(it.id)}">📖 Read Now</button>
          </div>`).join("")
      : `<div class="card stack" style="text-align:center;padding:28px"><div style="font-size:36px">📚</div><div class="bold">Your library is empty</div><div class="muted small">Open Store to add free or purchased PDFs — all readable inside the app!</div><button class="btn btn-primary btn-sm" id="lib-go-store">Browse Store →</button></div>`;

    $("view-root").innerHTML = `
      <div class="stack">
        <div class="row-between"><h2 class="section-title" style="font-size:22px">Library</h2><button class="btn btn-soft btn-sm" id="lib-store-btn">🛍 Store</button></div>
        <input class="input" id="lib-search" placeholder="Search your library..." value="${esc(S.libQ)}" />
        <div class="stack">${listHtml}</div>
      </div>`;
    let deb = null;
    $("lib-search").oninput = (e) => { S.libQ = e.target.value; clearTimeout(deb); deb = setTimeout(() => switchTab("library"), 280); };
    $("lib-store-btn").onclick = () => switchTab("store");
    $("lib-go-store")?.addEventListener("click", () => switchTab("store"));
    document.querySelectorAll("[data-lib-read]").forEach((b) => {
      b.onclick = () => { const it = S.libItems.find((x) => x.id === b.dataset.libRead); if (it) openInAppPdfViewer(it); };
    });
  }

  // ============================================================================
  // 5. OWNER-ONLY RANKS TAB (REAL USER TELEGRAM PROFILE PICTURES!)
  // ============================================================================
  function renderRanks() {
    if (!(S.boot && S.boot.user && S.boot.user.is_owner)) return;
    const lb = S.lbData || { podium: [], entries: [] };
    const p = lb.podium || [];
    const podCol = (item, cls, num) => item
      ? `<div class="podium-col ${cls}">${num === 1 ? "<div>👑</div>" : ""}<div class="podium-avatar"><img data-el-avatar="${esc(item.avatar_url)}" alt="" /></div><div class="bold small" style="max-width:95px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(item.name)}</div><div class="bold" style="color:var(--primary)">${Number(item.points).toLocaleString("en-IN")}</div><div class="podium-bar">${num}</div></div>`
      : `<div class="podium-col ${cls}"><div class="podium-bar" style="opacity:0.2">${num}</div></div>`;

    const restRows = (lb.entries || []).slice(3).map((r) => `
      <div class="lb-row ${r.is_me ? "me" : ""}">
        <div class="row-wrap"><div class="bold muted" style="width:26px">${r.rank}</div><div class="avatar-sm" style="width:34px;height:34px"><img data-el-avatar="${esc(r.avatar_url)}" alt="" /></div><div><div class="bold small">${esc(r.name)}</div><div class="muted small">${r.accuracy}% · ${r.answers} answers</div></div></div>
        <div class="bold">${Number(r.points).toLocaleString("en-IN")}</div>
      </div>`).join("");

    $("view-root").innerHTML = `
      <div class="stack">
        <div class="row-between"><div><h2 class="section-title" style="font-size:22px">🏆 Leaderboard (Owner Only)</h2><div class="muted">Hidden from normal members. Real user profile pictures live.</div></div></div>
        <div class="seg-tabs">
          <button class="seg-btn ${S.lbScope === "weekly" ? "active" : ""}" data-lbs="weekly">Weekly</button>
          <button class="seg-btn ${S.lbScope === "all" ? "active" : ""}" data-lbs="all">All-time</button>
          <button class="seg-btn ${S.lbScope === "today" ? "active" : ""}" data-lbs="today">Today</button>
        </div>
        <div class="podium">${podCol(p[1], "podium-2", 2)}${podCol(p[0], "podium-1", 1)}${podCol(p[2], "podium-3", 3)}</div>
        <div class="stack">${restRows}</div>
      </div>`;
    document.querySelectorAll("[data-lbs]").forEach((b) => (b.onclick = () => { S.lbScope = b.dataset.lbs; switchTab("ranks"); }));
  }

  // ============================================================================
  // 6. REDESIGNED FLAGSHIP PROFILE DASHBOARD
  // ============================================================================
  function renderProfile() {
    const b = S.boot, u = b.user, lvl = b.level, pb = b.points_breakdown;
    const max14 = Math.max(1, ...(b.last_14_days || []).map((d) => d.count));
    const avUrl = (u.photo_url || `/api/avatar/user/${u.user_id}`) + `${(u.photo_url || "").includes("?") ? "&" : "?"}v=${encodeURIComponent(u.selected_avatar || "original")}`;

    // Animated Accuracy Donut Ring
    const accCirc = 2 * Math.PI * 36;
    const accOffset = accCirc - ((b.accuracy_pct || 0) / 100) * accCirc;

    const segHtml = Array.from({ length: lvl.total_levels || 12 }, (_, i) => {
      const idx1 = i + 1;
      const cls = idx1 < lvl.level ? "done" : idx1 === lvl.level ? "cur" : "";
      return `<div class="level-seg ${cls}"></div>`;
    }).join("");

    const badges = [
      { name: "3-Day Streak", req: 3, icon: "🔥" },
      { name: "Week Warrior", req: 7, icon: "⚔️" },
      { name: "Two-Week Titan", req: 14, icon: "🛡" },
      { name: "Monthly Master", req: 30, icon: "👑" },
    ];

    const subMasteryHtml = (b.subject_stats || []).length
      ? b.subject_stats.map((s) => `
          <div class="switch-row" style="cursor:pointer" data-pm-sub="${esc(s.subject)}">
            <div style="flex:1;min-width:0">
              <div class="row-between">
                <div class="bold">${esc(s.subject)}</div>
                <div class="bold" style="color:${s.accuracy >= 75 ? "#10b981" : "var(--accent)"}">${s.accuracy}% <span class="muted small">(${s.answered} Qs)</span></div>
              </div>
              <div class="pbar" style="margin-top:7px"><div class="pbar-fill" style="width:${Math.max(4, s.accuracy)}%;background:${esc(s.color || "var(--primary)")}"></div></div>
            </div>
            <span class="bold" style="color:var(--primary)">→</span>
          </div>`).join("")
      : `<div class="muted small">Complete a practice session to unlock your Subject Mastery tracker!</div>`;

    const curTheme = document.documentElement.getAttribute("data-theme") || "dark";
    const curScale = S.uiScale || "normal";

    $("view-root").innerHTML = `
      <div class="stack">
        <!-- Hero Profile Card -->
        <div class="card card-hero stack">
          <div class="profile-hero">
            <div class="row-wrap" style="gap:16px">
              <div class="profile-av-wrap" id="prof-av-click" title="Change Profile Picture">
                <div class="profile-av-ring"><img data-el-avatar="${esc(avUrl)}" alt="" /></div>
                <div class="profile-av-edit">✏️</div>
              </div>
              <div>
                <div class="bold" style="font-size:24px;letter-spacing:-0.3px">${esc(u.first_name)} ${esc(u.last_name || "")}</div>
                <div class="muted">${u.username ? "@" + esc(u.username) + " · " : ""}Telegram ID ${u.user_id}</div>
                <div class="row-wrap" style="margin-top:8px">
                  <span class="badge badge-pass">${lvl.icon} ${esc(lvl.name)} · Level ${lvl.level}</span>
                  ${u.has_pass || u.is_owner
                    ? `<span class="badge badge-free" style="cursor:pointer" id="prof-pass-chip">✨ ${u.is_owner ? "Owner PRO" : `PRO · ${u.pass_days_left ?? 30}d left`}</span>`
                    : `<span class="badge badge-paid" style="cursor:pointer" id="prof-pass-chip">💳 Get Practice Pass</span>`}
                </div>
              </div>
            </div>

            <div class="row-wrap" style="gap:18px">
              <div style="text-align:right">
                <div class="stat-lbl">TOTAL SCORE</div>
                <div class="bold" style="font-size:34px;color:var(--primary);line-height:1.1" data-count-to="${b.total_points}">0</div>
                <div class="muted small">${b.total_correct} right · ${b.total_wrong} wrong</div>
              </div>
              <div class="ring-wrap" style="width:88px;height:88px">
                <svg viewBox="0 0 88 88" style="width:88px;height:88px">
                  <circle class="ring-bg" cx="44" cy="44" r="36"></circle>
                  <circle class="ring-fg" id="prof-acc-fg" cx="44" cy="44" r="36" stroke-dasharray="${accCirc}" stroke-dashoffset="${accCirc}"></circle>
                </svg>
                <div class="ring-center"><div class="ring-num" style="font-size:19px" data-count-to="${b.accuracy_pct}" data-count-suffix="%">0%</div><div class="ring-sub">acc</div></div>
              </div>
            </div>
          </div>

          <div class="grid-4">
            <div class="stat-box"><div class="stat-lbl">🔥 Streak</div><div class="stat-val">${b.streak_days}d</div><div class="muted xs">Best: ${b.best_streak}d</div></div>
            <div class="stat-box"><div class="stat-lbl">📚 Questions</div><div class="stat-val">${b.total_questions.toLocaleString("en-IN")}</div><div class="muted xs">${b.today_answered} today</div></div>
            <div class="stat-box"><div class="stat-lbl">📝 Mock Tests</div><div class="stat-val">${b.app_summary.mock_tests}</div><div class="muted xs">Best: ${b.app_summary.best_test_score}</div></div>
            <div class="stat-box"><div class="stat-lbl">📖 Library</div><div class="stat-val">${b.app_summary.library_count}</div><div class="muted xs">${b.app_summary.saved_count} bookmarks</div></div>
          </div>
        </div>

        <!-- 12-Tier Level Journey -->
        <div class="card stack">
          <div class="row-between">
            <div class="row-wrap"><span style="font-size:28px">${lvl.icon}</span><div><div class="bold" style="font-size:17px">Level Journey · ${esc(lvl.name)}</div><div class="muted small">Next milestone: ${lvl.next_icon} ${esc(lvl.next_name)} (${lvl.remaining_q} more questions)</div></div></div>
            <div class="bold" style="font-size:18px;color:var(--primary)">${lvl.progress_pct}%</div>
          </div>
          <div class="level-segs">${segHtml}</div>
        </div>

        <!-- Two-Column Bento: Subject Mastery + Points Breakdown -->
        <div class="grid-2">
          <div class="card stack">
            <div class="row-between"><h3 class="section-title">🎯 Subject Mastery</h3><span class="muted small">Tap to practise</span></div>
            ${subMasteryHtml}
          </div>

          <div class="card stack">
            <h3 class="section-title">⚡ Points Breakdown</h3>
            <div class="switch-row"><div><div class="bold">Group Quizzes</div><div class="muted small">${pb.live_quiz_right} right · ${pb.live_quiz_wrong} wrong</div></div><div class="bold" style="font-size:17px;color:var(--primary)">+${pb.live_quiz_points}</div></div>
            <div class="switch-row"><div><div class="bold">Mini App Practice</div><div class="muted small">${pb.app_practice_right} right · ${pb.app_practice_wrong} wrong</div></div><div class="bold" style="font-size:17px;color:var(--primary)">+${pb.app_practice_points}</div></div>
            <div class="switch-row"><div><div class="bold">Question of the Day</div><div class="muted small">${pb.qotd_right} right · ${pb.qotd_wrong} wrong</div></div><div class="bold" style="font-size:17px;color:var(--primary)">+${pb.qotd_points}</div></div>
          </div>
        </div>

        <!-- Streak Badges + 14-Day Activity -->
        <div class="grid-2">
          <div class="card stack">
            <div class="row-between"><h3 class="section-title">🏅 Streak Badges</h3><span class="muted small">Best: ${b.best_streak}d</span></div>
            <div class="grid-2">
              ${badges.map((bg) => `
                <div class="switch-row" style="${b.best_streak >= bg.req ? "border-color:var(--accent);background:var(--accent-soft)" : "opacity:0.65"}">
                  <div class="row-wrap"><span style="font-size:22px">${bg.icon}</span><div><div class="bold small">${bg.name}</div><div class="muted xs">${bg.req} days</div></div></div>
                  <span class="bold xs">${b.best_streak >= bg.req ? "✓" : "🔒"}</span>
                </div>`).join("")}
            </div>
          </div>

          <div class="card stack">
            <div class="row-between"><h3 class="section-title">📈 Last 14 Days</h3><span class="muted small">${b.active_days} active days</span></div>
            <div class="bars-14">${(b.last_14_days || []).map((d) => `<div class="bar-col" title="${esc(d.label)}: ${d.count} Qs (${d.accuracy}%)"><div class="bar-stick" style="height:${Math.max(10, Math.round((d.count / max14) * 100))}%"></div></div>`).join("")}</div>
          </div>
        </div>

        <!-- Personalization: Avatar + 5 Themes + Text Zoom -->
        <div class="card stack">
          <div class="row-between">
            <h3 class="section-title">🎨 Appearance, Zoom &amp; Profile Picture</h3>
            <button class="btn btn-primary btn-sm" id="prof-av-btn">🖼 Avatar Studio (10 Styles + Telegram DP)</button>
          </div>

          <div class="bold small">Choose Theme:</div>
          <div class="theme-swatch-grid">
            ${THEMES.map((t) => `
              <div class="theme-swatch ${curTheme === t.id ? "active" : ""}" data-prof-theme="${t.id}">
                <span class="theme-dot" style="background:${t.dot}"></span>
                <div class="bold small">${t.name}</div>
              </div>`).join("")}
          </div>

          <div class="row-between" style="margin-top:4px;flex-wrap:wrap">
            <div class="bold small">🔍 Text &amp; UI Zoom:</div>
            <div class="row-wrap">
              ${SCALES.map((sc) => `<button class="chip ${curScale === sc.id ? "active" : ""}" data-prof-scale="${sc.id}">${sc.id === "normal" ? "Balanced (Default)" : sc.id === "large" ? "Large" : "Extra Large"}</button>`).join("")}
            </div>
          </div>
        </div>
      </div>`;

    requestAnimationFrame(() => {
      const pfg = $("prof-acc-fg");
      if (pfg) pfg.style.strokeDashoffset = String(accOffset);
      runDataCountAnimations($("view-root"));
    });
    $("prof-av-click").onclick = openAvatarGalleryModal;
    $("prof-av-btn").onclick = openAvatarGalleryModal;
    $("prof-pass-chip").onclick = openProStatusModal;
    document.querySelectorAll("[data-pm-sub]").forEach((r) => (r.onclick = () => openSubjectChaptersOverlay(r.dataset.pmSub)));
    document.querySelectorAll("[data-prof-theme]").forEach((el) => {
      el.onclick = async () => {
        const tid = el.dataset.profTheme;
        applyTheme(tid);
        if (S.boot && S.boot.user) S.boot.user.theme = tid;
        try { await api("/api/user/prefs", { method: "POST", body: { theme: tid } }); } catch (_) {}
        toast("🎨 Theme applied!");
        renderProfile();
      };
    });
    document.querySelectorAll("[data-prof-scale]").forEach((el) => {
      el.onclick = async () => {
        await setUiScale(el.dataset.profScale);
        toast("🔍 Display zoom updated!");
        renderProfile();
      };
    });
  }

  // ============================================================================
  // 7. ADVANCED AI STUDY TIMETABLE + DEEP FOCUS TIMER + ALLOWED APPS FOCUS GUARD
  // ============================================================================
  async function openStudyPlannerOverlay() {
    haptic("light");
    const ov = $("overlay-root");
    ov.classList.remove("hidden");
    ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ov-back">← Home</button><div class="bold">🧠 AI Study Planner &amp; Focus Studio</div><div></div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading your study blueprint &amp; focus stats...</div></div></div>`;

    let activeTab = "timetable"; // timetable | timer | guard
    let planData = null;
    let checkedBlocks = new Set();
    let focusDash = { today_minutes: 0, week_minutes: 0, avg_integrity: 100, logs: [], allowed_apps: [] };
    let showBuilderForm = false;

    // Focus Timer & Strict Allowed-Apps Focus Guard State
    const fState = {
      mode: "deep50", // pomo25 | deep50 | sprint90 | custom | stopwatch
      subject: "Physics",
      totalSec: 50 * 60,
      sec: 50 * 60,
      elapsed: 0,
      running: false,
      strictGuard: true,
      distractions: 0,
      whitelistedJumpTs: 0,
      timerHandle: null,
    };

    function playChime() {
      try {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(660, ctx.currentTime);
        osc.frequency.exponentialRampToValueAtTime(880, ctx.currentTime + 0.25);
        gain.gain.setValueAtTime(0.18, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.6);
        osc.connect(gain); gain.connect(ctx.destination);
        osc.start(); osc.stop(ctx.currentTime + 0.65);
      } catch (_) {}
    }

    // Track distractions ONLY when Strict Focus Guard is ON & timer is actively running!
    function onVisibilityChange() {
      if (!fState.running || !fState.strictGuard) return;
      if (document.hidden) {
        // Ignore if user tapped one of their Allowed Study Apps within the last 12 seconds!
        if (Date.now() - fState.whitelistedJumpTs < 12000) return;
        fState.distractions += 1;
      } else {
        if (fState.distractions > 0) {
          toast(`⚠️ Focus Guard: Distraction Strike #${fState.distractions} logged! Stay on your Allowed Study Apps.`);
          drawStudio();
        }
      }
    }
    document.addEventListener("visibilitychange", onVisibilityChange);

    function closePlannerClean() {
      if (fState.running && fState.strictGuard) {
        toast("🛡 Pause or Finish your Focus Timer first to unlock exit!");
        return;
      }
      if (fState.timerHandle) { clearInterval(fState.timerHandle); fState.timerHandle = null; }
      document.removeEventListener("visibilitychange", onVisibilityChange);
      closeOverlay();
    }

    try {
      const [pRes, fRes] = await Promise.all([
        api("/api/study/plan"),
        api("/api/study/focus/dashboard"),
      ]);
      planData = pRes.study_plan;
      checkedBlocks = new Set(pRes.checked_blocks || []);
      focusDash = fRes || focusDash;
      if (!planData || !planData.plan) showBuilderForm = true;
    } catch (_) {}

    const DEFAULT_APPS = [
      { id: "elisha", name: "✨ELISHA ACADEMY", cat: "Core Study", url: "", enabled: true },
      { id: "pw", name: "Physics Wallah", cat: "Lectures", url: "https://www.pw.live", enabled: true },
      { id: "ncert", name: "NCERT eBooks", cat: "Textbooks", url: "https://ncert.nic.in/textbook.php", enabled: true },
      { id: "calc", name: "Scientific Calculator", cat: "Tool", url: "https://www.desmos.com/scientific", enabled: true },
      { id: "yt", name: "YouTube Lectures", cat: "Videos", url: "https://m.youtube.com", enabled: false },
      { id: "anki", name: "AnkiWeb Flashcards", cat: "Recall", url: "https://ankiweb.net", enabled: false },
    ];
    let allowedApps = (focusDash.allowed_apps && focusDash.allowed_apps.length) ? focusDash.allowed_apps : DEFAULT_APPS.map((x) => Object.assign({}, x));

    function updateTimerReadoutOnly() {
      const clk = $("ft-clock");
      if (clk) clk.textContent = fmtTimeMMSS(fState.mode === "stopwatch" ? fState.elapsed : fState.sec);
      const ring = $("ft-ring-fg");
      if (ring && fState.mode !== "stopwatch") {
        const c = 2 * Math.PI * 84;
        const ratio = Math.max(0, Math.min(1, fState.sec / Math.max(1, fState.totalSec)));
        ring.style.strokeDashoffset = String(c * (1 - ratio));
      }
    }

    async function completeAndLogFocus() {
      if (fState.timerHandle) { clearInterval(fState.timerHandle); fState.timerHandle = null; }
      fState.running = false;
      playChime();
      const mins = Math.max(1, Math.round((fState.mode === "stopwatch" ? fState.elapsed : (fState.totalSec - fState.sec || fState.totalSec)) / 60));
      const integrity = Math.max(20, 100 - fState.distractions * 15);
      try {
        await api("/api/study/focus", {
          method: "POST",
          body: { minutes: mins, subject: fState.subject, distractions: fState.distractions, integrity_pct: integrity },
        });
        focusDash = await api("/api/study/focus/dashboard");
        toast(`🎉 Logged ${mins}m Focus (${integrity}% Integrity)!`);
      } catch (e) { toast(e.message); }
      fState.distractions = 0;
      fState.elapsed = 0;
      fState.sec = fState.totalSec;
      drawStudio();
    }

    function drawStudio() {
      const p = planData && planData.plan ? planData.plan : null;
      const meta = (p && p.meta) || {};
      const blocks = (p && p.daily_blocks) || [];
      const doneCnt = blocks.filter((b) => checkedBlocks.has(b.id)).length;
      const progPct = blocks.length ? Math.round((doneCnt / blocks.length) * 100) : 0;

      let bodyHtml = "";
      if (activeTab === "timetable") {
        const weakSet = new Set(meta.weak_subjects || ["Physics", "Organic Chemistry"]);
        const allSubs = ["Physics", "Physical Chemistry", "Organic Chemistry", "Inorganic Chemistry", "Botany", "Zoology"];
        bodyHtml = `
          <div class="stack">
            ${(!p || showBuilderForm) ? `
              <div class="card card-hero stack">
                <div class="row-between">
                  <div>
                    <div class="bold" style="font-size:17px">✨ Build Precision AI NEET Timetable</div>
                    <div class="muted xs">Tailored to your wake/sleep hours, coaching slot, weak subjects, backlogs &amp; daily MCQ goal.</div>
                  </div>
                  ${p ? `<button class="btn btn-ghost btn-sm" id="tt-cancel-edit">Close</button>` : ""}
                </div>
                <div class="grid-2">
                  <div>
                    <label class="muted xs">Target Exam / Batch</label>
                    <select class="input" id="sp-exam">
                      ${["NEET 2027", "NEET 2026 Dropper", "Yakeen NEET 2.0", "Class 12 + NEET", "Class 11 Foundation"].map((ex) => `<option value="${ex}" ${(planData && planData.target_exam) === ex ? "selected" : ""}>${ex}</option>`).join("")}
                    </select>
                  </div>
                  <div>
                    <label class="muted xs">Daily Self-Study Hours</label>
                    <input class="input" id="sp-hrs" type="number" min="2" max="16" value="${(planData && planData.daily_hours) || 8}" />
                  </div>
                </div>
                <div class="grid-3">
                  <div><label class="muted xs">Wake Up</label><input class="input" id="sp-wake" type="time" value="${esc(meta.wake_time || "06:00")}" /></div>
                  <div><label class="muted xs">Sleep Time</label><input class="input" id="sp-sleep" type="time" value="${esc(meta.sleep_time || "23:00")}" /></div>
                  <div><label class="muted xs">Daily MCQ Goal</label><input class="input" id="sp-mcqs" type="number" min="20" max="400" value="${meta.daily_mcq_target || 120}" /></div>
                </div>
                <div>
                  <label class="muted xs">Coaching / School Slot (Optional)</label>
                  <input class="input" id="sp-coach" value="${esc(meta.coaching_slot || "")}" placeholder="e.g. 9:00 AM - 1:30 PM (or leave blank for Self Study)" />
                </div>
                <div>
                  <label class="muted xs">Priority Weak Subjects (Tap to toggle)</label>
                  <div class="row-wrap" style="margin-top:6px" id="sp-weak-chips">
                    ${allSubs.map((s) => `<button type="button" class="chip ${weakSet.has(s) ? "active" : ""}" data-wsub="${esc(s)}">${esc(s)}</button>`).join("")}
                  </div>
                </div>
                <div>
                  <label class="muted xs">Priority Backlog Chapters</label>
                  <input class="input" id="sp-back" value="${esc((planData && planData.backlogs) || "")}" placeholder="e.g. Rotational Motion, GOC, Plant Physiology" />
                </div>
                <button class="btn btn-primary btn-block" id="sp-gen">🧠 Generate Detailed AI Timetable</button>
              </div>` : ""}

            ${p ? `
              <!-- Active Detailed Timetable Dashboard -->
              <div class="card card-hero stack">
                <div class="row-between">
                  <div>
                    <span class="badge ${p.ai_powered ? "badge-free" : "badge-pass"}">${p.ai_powered ? "🧠 AI STRATEGIST" : "⚡ PRECISION BLUEPRINT"}</span>
                    <h2 class="section-title" style="margin-top:5px">${esc(p.headline)}</h2>
                  </div>
                  <button class="btn btn-soft btn-sm" id="tt-open-edit">⚙️ Customize</button>
                </div>
                ${p.strategy_summary ? `<div class="muted small">${esc(p.strategy_summary)}</div>` : ""}
                <div class="row-between small bold">
                  <span>Today's Execution: ${doneCnt} / ${blocks.length} blocks</span>
                  <span style="color:var(--primary)">${progPct}%</span>
                </div>
                <div class="pbar"><div class="pbar-fill" style="width:${progPct}%"></div></div>
              </div>

              <!-- Hourly Interactive Checklist Blocks -->
              <div class="stack" style="gap:9px">
                <div class="bold">📆 Hourly Time-Blocked Schedule (Tap ☐ to check off)</div>
                ${blocks.map((bl) => {
                  const isDone = checkedBlocks.has(bl.id);
                  return `
                    <div class="tt-block-card ${isDone ? "done" : ""}" data-blk-id="${esc(bl.id)}">
                      <button class="tt-chk" data-chk-blk="${esc(bl.id)}">${isDone ? "✓" : ""}</button>
                      <div style="flex:1;min-width:0">
                        <div class="row-between" style="flex-wrap:wrap">
                          <span class="bold small" style="color:var(--primary)">🕒 ${esc(bl.time)}</span>
                          <div class="row-wrap" style="gap:5px">
                            <span class="badge badge-pass">${esc(bl.subject)}</span>
                            ${bl.mcq_goal ? `<span class="badge badge-free">${bl.mcq_goal} MCQs</span>` : ""}
                          </div>
                        </div>
                        <div class="bold" style="margin-top:3px;${isDone ? "text-decoration:line-through" : ""}">${esc(bl.phase || bl.subject)}</div>
                        <div class="muted xs" style="margin-top:2px;line-height:1.45">${esc(bl.task)}</div>
                      </div>
                      <button class="btn btn-ghost btn-sm" style="padding:5px 9px;font-size:11.5px" data-timer-for="${esc(bl.subject)}" data-timer-min="${bl.duration_min || 50}">⏱ Focus</button>
                    </div>`;
                }).join("")}
              </div>

              <!-- 7-Day Weekly Rotation -->
              ${(p.weekly_blueprint || []).length ? `
                <div class="card stack">
                  <div class="bold">🗓 7-Day Weekly Rotation Blueprint</div>
                  <div class="week-grid-7">
                    ${p.weekly_blueprint.map((d) => `
                      <div class="stat-box" style="padding:10px">
                        <div class="bold small" style="color:var(--primary)">${esc(d.day)}</div>
                        <div class="bold xs" style="margin-top:3px">${esc(d.focus)}</div>
                        <div class="muted xs" style="margin-top:2px">${esc(d.target)}</div>
                      </div>`).join("")}
                  </div>
                </div>` : ""}

              <!-- Spaced Repetition Rules & Coach Tip -->
              ${(p.revision_rules || []).length ? `
                <div class="card stack">
                  <div class="bold">🎯 High-Yield Execution Rules</div>
                  ${p.revision_rules.map((r) => `<div class="muted small">• ${esc(r)}</div>`).join("")}
                  ${p.coach_tip ? `<div class="ai-box"><b>🧠 ELISHA Coach Tip:</b> ${esc(p.coach_tip)}</div>` : ""}
                </div>` : ""}
            ` : ""}
          </div>`;
      } else if (activeTab === "timer") {
        const c = 2 * Math.PI * 84;
        const ratio = fState.mode === "stopwatch" ? 1 : Math.max(0, Math.min(1, fState.sec / Math.max(1, fState.totalSec)));
        const activeAllowed = allowedApps.filter((a) => a.enabled);
        const integrity = Math.max(20, 100 - fState.distractions * 15);

        bodyHtml = `
          <div class="stack">
            <div class="card card-hero stack" style="text-align:center;padding:22px 16px">
              <div class="row-between">
                <span class="badge ${fState.strictGuard ? "badge-free" : "badge-lock"}">${fState.strictGuard ? "🛡 Focus Guard ON" : "Guard OFF"}</span>
                <span class="badge badge-pass">Integrity: ${integrity}% · Strikes: ${fState.distractions}</span>
              </div>

              <div class="focus-ring-lg">
                <svg viewBox="0 0 196 196">
                  <circle class="ring-bg" cx="98" cy="98" r="84" stroke-width="10"></circle>
                  <circle class="ring-fg" id="ft-ring-fg" cx="98" cy="98" r="84" stroke-width="10" stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - ratio)}"></circle>
                </svg>
                <div class="focus-ring-center">
                  <div class="bold" id="ft-clock" style="font-size:36px;letter-spacing:1px">${fmtTimeMMSS(fState.mode === "stopwatch" ? fState.elapsed : fState.sec)}</div>
                  <div class="muted xs">${esc(fState.subject)} · ${fState.running ? "FOCUSING" : "READY"}</div>
                </div>
              </div>

              <div class="row-wrap" style="justify-content:center">
                <button class="btn btn-primary" id="ft-toggle">${fState.running ? "⏸ Pause" : "▶ Start Deep Focus"}</button>
                <button class="btn btn-soft btn-sm" id="ft-finish">✓ Complete &amp; Log</button>
                <button class="btn btn-ghost btn-sm" id="ft-reset">↺ Reset</button>
              </div>

              <!-- Timer Mode Presets -->
              <div class="chip-bar" style="justify-content:center;margin-top:4px">
                ${[["pomo25", "Pomodoro 25m", 25], ["deep50", "Deep NEET 50m", 50], ["sprint90", "Exam Sprint 90m", 90], ["stopwatch", "Stopwatch", 0]].map(([mk, ml]) => `<button class="chip ${fState.mode === mk ? "active" : ""}" data-fmode="${mk}">${ml}</button>`).join("")}
              </div>

              <div class="row-wrap" style="justify-content:center">
                <select class="input" id="ft-sub" style="width:auto">
                  ${["Physics", "Physical Chemistry", "Organic Chemistry", "Inorganic Chemistry", "Botany", "Zoology", "Mixed NEET"].map((s) => `<option value="${s}" ${fState.subject === s ? "selected" : ""}>${s}</option>`).join("")}
                </select>
                <input class="input" id="ft-custom-min" type="number" min="5" max="180" placeholder="Custom min" style="width:110px" />
                <button class="btn btn-ghost btn-sm" id="ft-set-custom">Set</button>
              </div>
            </div>

            <!-- Allowed Apps Quick-Launch Bar (Whitelisted during Focus Session!) -->
            <div class="card stack">
              <div class="row-between">
                <div><div class="bold small">🛡 Allowed Study Apps (Whitelisted Launch)</div><div class="muted xs">Only apps enabled here can be opened during Focus Mode without a Distraction Strike.</div></div>
                <button class="btn btn-soft btn-sm" id="ft-edit-allowed">Manage</button>
              </div>
              <div class="row-wrap">
                ${activeAllowed.map((a) => `
                  <button class="btn btn-ghost btn-sm" data-launch-app="${esc(a.id)}">
                    ✅ ${esc(a.name)}
                  </button>`).join("")}
              </div>
            </div>

            <!-- Today's Focus Analytics -->
            <div class="grid-3">
              <div class="stat-box"><div class="stat-lbl">Today</div><div class="stat-val" style="color:var(--primary)">${focusDash.today_minutes || 0}m</div></div>
              <div class="stat-box"><div class="stat-lbl">Last 7 Days</div><div class="stat-val">${focusDash.week_minutes || 0}m</div></div>
              <div class="stat-box"><div class="stat-lbl">Integrity</div><div class="stat-val" style="color:#10b981">${focusDash.avg_integrity || 100}%</div></div>
            </div>
          </div>`;
      } else {
        // ALLOWED APPS FOCUS GUARD SETTINGS TAB
        bodyHtml = `
          <div class="stack">
            <div class="focus-lock-banner">
              <b>🛡 How Allowed Apps Focus Guard Works:</b><br/>
              Select which study apps are allowed during your Focus Timer sessions. When <b>Strict Focus Lock</b> is ON, ELISHA locks your workspace into distraction-free study mode — launching any whitelisted app below is allowed, while switching away to non-allowed apps logs a <b>Distraction Strike</b> and reduces your Focus Integrity Score.
            </div>

            <div class="card stack">
              <div class="switch-row">
                <div><div class="bold">🔒 Strict Focus Guard Lock</div><div class="muted xs">Prevents exiting timer &amp; logs strikes if you leave for non-allowed apps</div></div>
                <button class="btn btn-sm ${fState.strictGuard ? "btn-primary" : "btn-ghost"}" id="fg-tog-strict">${fState.strictGuard ? "🟢 ON" : "⚪ OFF"}</button>
              </div>
            </div>

            <div class="card stack">
              <div class="bold">✅ Select Your Allowed Study Apps</div>
              <div class="allowed-app-grid">
                ${allowedApps.map((a) => `
                  <div class="allowed-app-card ${a.enabled ? "allowed" : ""}" data-tog-app="${esc(a.id)}">
                    <div style="min-width:0">
                      <div class="bold small">${esc(a.name)}</div>
                      <div class="muted xs">${esc(a.cat || "Study")}</div>
                    </div>
                    <span class="bold small">${a.enabled ? "✅" : "○"}</span>
                  </div>`).join("")}
              </div>

              <div class="bold small" style="margin-top:6px">➕ Add Custom Allowed Study App / Website</div>
              <div class="grid-2">
                <input class="input" id="fg-new-name" placeholder="App Name (e.g. Allen Digital)" />
                <input class="input" id="fg-new-url" placeholder="URL (optional, e.g. https://...)" />
              </div>
              <button class="btn btn-primary btn-sm" id="fg-add-save">➕ Add &amp; Save Whitelist</button>
            </div>
          </div>`;
      }

      ov.innerHTML = `
        <div class="overlay-header">
          <button class="btn btn-ghost btn-sm" id="ov-back">← Home</button>
          <div class="bold">🧠 AI Planner &amp; Focus Studio</div>
          <div></div>
        </div>
        <div class="overlay-body">
          <div class="seg-tabs" style="margin-bottom:14px">
            <button class="seg-btn ${activeTab === "timetable" ? "active" : ""}" data-ptab="timetable">📅 AI Timetable</button>
            <button class="seg-btn ${activeTab === "timer" ? "active" : ""}" data-ptab="timer">⏱ Focus Timer</button>
            <button class="seg-btn ${activeTab === "guard" ? "active" : ""}" data-ptab="guard">🛡 Allowed Apps</button>
          </div>
          ${bodyHtml}
        </div>`;

      $("ov-back").onclick = closePlannerClean;
      ov.querySelectorAll("[data-ptab]").forEach((b) => (b.onclick = () => { activeTab = b.dataset.ptab; drawStudio(); }));

      // Timetable wiring
      $("tt-open-edit")?.addEventListener("click", () => { showBuilderForm = true; drawStudio(); });
      $("tt-cancel-edit")?.addEventListener("click", () => { showBuilderForm = false; drawStudio(); });
      ov.querySelectorAll("[data-wsub]").forEach((b) => (b.onclick = () => b.classList.toggle("active")));
      $("sp-gen")?.addEventListener("click", async () => {
        const btn = $("sp-gen");
        btn.disabled = true; btn.textContent = "🧠 Building Detailed AI Timetable...";
        const pickedWeak = Array.from(ov.querySelectorAll("[data-wsub].active")).map((x) => x.dataset.wsub);
        try {
          const r = await api("/api/study/plan", {
            method: "POST",
            body: {
              target_exam: $("sp-exam").value,
              daily_hours: Number($("sp-hrs").value || 8),
              wake_time: $("sp-wake").value || "06:00",
              sleep_time: $("sp-sleep").value || "23:00",
              coaching_slot: $("sp-coach").value || "None",
              daily_mcq_target: Number($("sp-mcqs").value || 120),
              weak_subjects: pickedWeak,
              backlogs: $("sp-back").value || "",
            },
          });
          planData = r.study_plan;
          showBuilderForm = false;
          toast("✨ Precision AI Study Timetable ready!");
          drawStudio();
        } catch (e) { toast("❌ " + e.message); btn.disabled = false; btn.textContent = "🧠 Generate Detailed AI Timetable"; }
      });

      ov.querySelectorAll("[data-chk-blk]").forEach((b) => {
        b.onclick = async () => {
          haptic("light");
          const bid = b.dataset.chkBlk;
          const r = await api("/api/study/plan/check", { method: "POST", body: { block_id: bid } });
          checkedBlocks = new Set(r.checked_blocks || []);
          drawStudio();
        };
      });

      ov.querySelectorAll("[data-timer-for]").forEach((b) => {
        b.onclick = () => {
          const m = Math.max(15, Math.min(180, Number(b.dataset.timerMin) || 50));
          fState.subject = b.dataset.timerFor;
          fState.mode = "custom";
          fState.totalSec = m * 60;
          fState.sec = m * 60;
          activeTab = "timer";
          drawStudio();
        };
      });

      // Timer wiring
      $("ft-toggle")?.addEventListener("click", () => {
        if (fState.running) {
          clearInterval(fState.timerHandle); fState.timerHandle = null; fState.running = false;
        } else {
          fState.running = true;
          fState.timerHandle = setInterval(() => {
            if (fState.mode === "stopwatch") {
              fState.elapsed += 1;
            } else {
              fState.sec -= 1;
              if (fState.sec <= 0) { completeAndLogFocus(); return; }
            }
            updateTimerReadoutOnly();
          }, 1000);
        }
        drawStudio();
      });
      $("ft-finish")?.addEventListener("click", completeAndLogFocus);
      $("ft-reset")?.addEventListener("click", () => {
        if (fState.timerHandle) { clearInterval(fState.timerHandle); fState.timerHandle = null; }
        fState.running = false; fState.elapsed = 0; fState.sec = fState.totalSec; fState.distractions = 0;
        drawStudio();
      });
      ov.querySelectorAll("[data-fmode]").forEach((b) => {
        b.onclick = () => {
          if (fState.timerHandle) { clearInterval(fState.timerHandle); fState.timerHandle = null; }
          fState.running = false; fState.mode = b.dataset.fmode; fState.elapsed = 0;
          const mapM = { pomo25: 25, deep50: 50, sprint90: 90, stopwatch: 0 };
          fState.totalSec = (mapM[fState.mode] || 50) * 60;
          fState.sec = fState.totalSec;
          drawStudio();
        };
      });
      $("ft-sub")?.addEventListener("change", (e) => { fState.subject = e.target.value; });
      $("ft-set-custom")?.addEventListener("click", () => {
        const m = Math.max(5, Math.min(180, Number($("ft-custom-min").value || 45)));
        if (fState.timerHandle) { clearInterval(fState.timerHandle); fState.timerHandle = null; }
        fState.running = false; fState.mode = "custom"; fState.totalSec = m * 60; fState.sec = m * 60;
        drawStudio();
      });
      $("ft-edit-allowed")?.addEventListener("click", () => { activeTab = "guard"; drawStudio(); });
      ov.querySelectorAll("[data-launch-app]").forEach((b) => {
        b.onclick = () => {
          const appObj = allowedApps.find((x) => x.id === b.dataset.launchApp);
          if (!appObj) return;
          fState.whitelistedJumpTs = Date.now();
          if (appObj.id === "elisha" || !appObj.url) {
            toast(`✅ ${appObj.name} is active & whitelisted!`);
          } else if (tg && tg.openLink) {
            tg.openLink(appObj.url);
          } else {
            window.open(appObj.url, "_blank", "noopener");
          }
        };
      });

      // Allowed Apps Guard wiring
      $("fg-tog-strict")?.addEventListener("click", () => { fState.strictGuard = !fState.strictGuard; toast(fState.strictGuard ? "🛡 Strict Focus Guard ON" : "Guard turned OFF"); drawStudio(); });
      ov.querySelectorAll("[data-tog-app]").forEach((card) => {
        card.onclick = async () => {
          const obj = allowedApps.find((x) => x.id === card.dataset.togApp);
          if (!obj) return;
          obj.enabled = !obj.enabled;
          drawStudio();
          try { await api("/api/study/focus/allowed_apps", { method: "POST", body: { allowed_apps: allowedApps } }); } catch (_) {}
        };
      });
      $("fg-add-save")?.addEventListener("click", async () => {
        const nm = ($("fg-new-name").value || "").trim();
        const ur = ($("fg-new-url").value || "").trim();
        if (!nm) { toast("Enter an app or study website name."); return; }
        allowedApps.push({ id: "custom_" + Date.now(), name: nm.slice(0, 32), cat: "Allowed App", url: ur, enabled: true });
        await api("/api/study/focus/allowed_apps", { method: "POST", body: { allowed_apps: allowedApps } });
        toast(`✅ ${nm} added to Allowed Study Apps!`);
        drawStudio();
      });
    }

    drawStudio();
  }


  // ============================================================================
  // 8. EXECUTIVE OWNER COMMAND STUDIO v5.0 (Live Analytics + AI Guard + Full User Inspector)
  // ============================================================================
  async function openUserInspectorModal(uid) {
    openModal(`<div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading user dossier...</div></div>`);
    try {
      const d = await api(`/api/owner/user/${uid}`);
      const u = d.user;
      const st = d.stats;
      const od = S.ownerData || {};
      const storeOpts = (od.store_items || []).map((x) => `<option value="pdf|${esc(x.id)}">📄 PDF: ${esc(x.title)}</option>`).join("");
      const testOpts = (od.tests || []).map((x) => `<option value="test|${esc(x.id)}">📝 Test: ${esc(x.title)}</option>`).join("");
      const avOpts = (od.avatars || []).map((x) => `<option value="avatar|${esc(x.id)}">🖼 Avatar: ${esc(x.name)}</option>`).join("");

      openModal(`
        <div class="stack">
          <div class="row-between">
            <div class="row-wrap">
              <div class="avatar-sm"><img data-el-avatar="${esc(u.avatar_url)}" /></div>
              <div>
                <div class="bold" style="font-size:17px">${esc(u.first_name)} ${u.username ? "(@" + esc(u.username) + ")" : ""}</div>
                <div class="muted xs">Telegram ID: <b>${u.user_id}</b> · Theme: ${esc(u.theme)}</div>
              </div>
            </div>
            <button class="btn btn-ghost btn-sm" id="ui-x">✕</button>
          </div>

          <div class="grid-3">
            <div class="stat-box"><div class="stat-lbl">Solved</div><div class="stat-val" style="font-size:20px">${st.answered}</div></div>
            <div class="stat-box"><div class="stat-lbl">Accuracy</div><div class="stat-val" style="font-size:20px;color:var(--primary)">${st.accuracy}%</div></div>
            <div class="stat-box"><div class="stat-lbl">Points</div><div class="stat-val" style="font-size:20px">${u.app_points}</div></div>
          </div>

          <!-- Practice Pass Exact Days Control -->
          <div class="card stack" style="padding:14px">
            <div class="row-between">
              <div class="bold small">⭐ Practice Pass Control</div>
              <span class="badge ${u.has_pass ? "badge-free" : "badge-lock"}">${u.has_pass ? `Active (${u.pass_expires_at || "Active"})` : "No Pass"}</span>
            </div>
            <div class="row-wrap">
              <button class="btn btn-soft btn-sm" data-set-days="7">+7d</button>
              <button class="btn btn-soft btn-sm" data-set-days="30">+30d</button>
              <button class="btn btn-soft btn-sm" data-set-days="90">+90d</button>
              <button class="btn btn-soft btn-sm" data-set-days="365">+1 Yr</button>
              <button class="btn btn-danger btn-sm" data-set-days="0">Revoke</button>
            </div>
          </div>

          <!-- Direct Grant PDF / Custom Test / Avatar -->
          <div class="card stack" style="padding:14px">
            <div class="bold small">🎁 Direct Grant Item (Free Unlock for this User)</div>
            <div class="row-wrap">
              <select class="input" id="ui-grant-sel" style="flex:1">${storeOpts}${testOpts}${avOpts}</select>
              <button class="btn btn-primary btn-sm" id="ui-grant-go">Grant</button>
            </div>
          </div>

          <!-- Account Lock with Custom Reason -->
          <div class="card stack" style="padding:14px">
            <div class="bold small">🔒 Account Lock Control</div>
            <input class="input" id="ui-lock-rsn" value="${esc(u.lock_reason || "")}" placeholder="Optional lock reason shown to user" />
            <button class="btn ${u.is_locked ? "btn-primary" : "btn-danger"} btn-sm" id="ui-lock-tog">
              ${u.is_locked ? "🔓 Unlock User Account" : "🔒 Lock User Account"}
            </button>
          </div>

          <!-- Owned Purchases & Recent Mock Tests -->
          <div class="stack small">
            <div class="bold">🧾 Unlocked Items (${(d.purchases || []).length})</div>
            ${(d.purchases || []).length ? d.purchases.slice(0, 6).map((p) => `<div class="muted xs">• [${esc(p.item_type.toUpperCase())}] ${esc(p.item_id)} · ${esc(p.method)} (${esc(p.amount_label || "Free")})</div>`).join("") : `<div class="muted xs">None yet.</div>`}
            <div class="bold" style="margin-top:4px">📝 Recent Mocks (${(d.attempts || []).length})</div>
            ${(d.attempts || []).length ? d.attempts.slice(0, 5).map((a) => `<div class="muted xs">• ${esc(a.title || a.test_id)}: <b>${a.score}</b> (${a.correct_count}✓ / ${a.wrong_count}✗)</div>`).join("") : `<div class="muted xs">No tests taken yet.</div>`}
          </div>
        </div>`);

      $("ui-x").onclick = closeModal;
      document.querySelectorAll("[data-set-days]").forEach((b) => {
        b.onclick = async () => {
          const r = await api("/api/owner/user/pass_days", { method: "POST", body: { user_id: uid, days: Number(b.dataset.setDays) } });
          toast("✅ " + (r.message || "Updated!"));
          openUserInspectorModal(uid);
        };
      });
      $("ui-grant-go")?.addEventListener("click", async () => {
        const val = $("ui-grant-sel").value;
        if (!val) return;
        const [tt, tid] = val.split("|");
        const r = await api("/api/owner/grant_item", { method: "POST", body: { user_id: uid, target_type: tt, target_id: tid } });
        toast("🎁 " + (r.summary || "Granted!"));
        openUserInspectorModal(uid);
      });
      $("ui-lock-tog").onclick = async () => {
        await api("/api/owner/user", { method: "POST", body: { user_id: uid, is_locked: !u.is_locked, lock_reason: $("ui-lock-rsn").value } });
        toast(!u.is_locked ? "🔒 User locked" : "🔓 User unlocked");
        openUserInspectorModal(uid);
      };
    } catch (e) { toast(e.message); closeModal(); }
  }


  async function loadOwnerQotdStudio() {
    const box = $("owner-qotd-root");
    if (!box) return;
    try {
      const info = await api("/api/owner/qotd");
      const cur = info.qotd;
      const subs = info.subjects || ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology"];
      let searchSub = "All";
      let searchTxt = "";
      let searchResults = [];

      function renderQotdBox() {
        const curHtml = cur
          ? `<div class="card card-hero stack">
               <div class="row-between">
                 <div class="row-wrap">
                   <span class="bold">💡 Today's Live QOTD (${esc(info.today)})</span>
                   <span class="badge ${cur.ai_verified ? "badge-free" : "badge-pass"}">${cur.ai_verified ? "🛡 AI Verified" : esc((cur.source_type || "auto").toUpperCase())}</span>
                 </div>
                 <span class="muted xs">${info.today_attempts} attempt(s) today</span>
               </div>
               <div class="muted xs">${esc(cur.subject)} · ${esc(cur.chapter)}</div>
               <div class="bold">${esc(cur.question_text)}</div>
               <div class="grid-2 xs">
                 <div><b>A)</b> ${esc(cur.option_a)}</div>
                 <div><b>B)</b> ${esc(cur.option_b)}</div>
                 <div><b>C)</b> ${esc(cur.option_c)}</div>
                 <div><b>D)</b> ${esc(cur.option_d)}</div>
               </div>
               <div class="row-between">
                 <span class="badge badge-free">Correct: Option ${esc(cur.correct_option)}</span>
                 ${cur.is_override ? `<button class="btn btn-ghost btn-sm" id="qotd-revert-auto">↩️ Revert to Auto Daily</button>` : ""}
               </div>
             </div>`
          : `<div class="card muted">No active QOTD found.</div>`;

        box.innerHTML = `
          ${curHtml}

          <!-- 1) 1-Tap AI Auto-Pick Verified QOTD -->
          <div class="card stack">
            <div class="bold">🤖 Option 1 — AI Auto-Pick Verified Question</div>
            <div class="muted xs">Automatically picks a fresh question from the selected subject and verifies/auto-heals it with Groq AI before publishing.</div>
            <div class="row-wrap">
              <select class="input" id="qotd-ai-sub" style="flex:1">
                <option value="All">Any NEET Subject (Mixed)</option>
                ${subs.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("")}
              </select>
              <label class="xs"><input type="checkbox" id="qotd-ai-reset" checked /> Reset today's attempts</label>
              <button class="btn btn-primary btn-sm" id="qotd-ai-go">🛡 AI Pick &amp; Set QOTD</button>
            </div>
          </div>

          <!-- 2) Browse & Manually Select from Question Bank -->
          <div class="card stack">
            <div class="bold">🔍 Option 2 — Manually Select from Question Bank</div>
            <div class="row-wrap">
              <select class="input" id="qotd-s-sub" style="width:auto;min-width:140px">
                <option value="All">All Subjects</option>
                ${subs.map((s) => `<option value="${esc(s)}" ${s === searchSub ? "selected" : ""}>${esc(s)}</option>`).join("")}
              </select>
              <input class="input" id="qotd-s-q" style="flex:1" placeholder="Search chapter or question text..." value="${esc(searchTxt)}" />
              <button class="btn btn-soft btn-sm" id="qotd-s-btn">Search</button>
            </div>
            <div class="row-wrap xs">
              <label><input type="checkbox" id="qotd-bank-aiverify" checked /> 🛡 Verify with AI before publishing</label>
              <label><input type="checkbox" id="qotd-bank-reset" checked /> Reset today's attempts</label>
            </div>
            <div class="stack" id="qotd-search-list">
              ${searchResults.length ? searchResults.map((q) => `
                <div class="switch-row" style="align-items:flex-start">
                  <div style="flex:1;min-width:0">
                    <div class="muted xs">#${q.id} · <b>${esc(q.subject)}</b> · ${esc(q.chapter)} · Ans: <b>${esc(q.correct_option)}</b></div>
                    <div class="small bold" style="margin-top:3px">${esc(q.question_text)}</div>
                    <div class="muted xs" style="margin-top:3px">A) ${esc(q.option_a)} | B) ${esc(q.option_b)} | C) ${esc(q.option_c)} | D) ${esc(q.option_d)}</div>
                  </div>
                  <button class="btn btn-primary btn-sm" data-set-bank-qotd="${q.id}">Set QOTD</button>
                </div>`).join("") : `<div class="muted xs">Tap Search to browse questions from your 10,000+ bank.</div>`}
            </div>
          </div>

          <!-- 3) Write / Edit Custom QOTD Manually -->
          <div class="card stack">
            <div class="bold">✍️ Option 3 — Write Custom QOTD Manually</div>
            <div class="grid-2">
              <select class="input" id="qc-sub">${subs.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("")}</select>
              <input class="input" id="qc-ch" placeholder="Chapter Name (e.g. Human Reproduction)" />
            </div>
            <textarea class="input" id="qc-stem" rows="3" placeholder="Enter full Question text here..."></textarea>
            <div class="grid-2">
              <input class="input" id="qc-oa" placeholder="Option A" />
              <input class="input" id="qc-ob" placeholder="Option B" />
              <input class="input" id="qc-oc" placeholder="Option C" />
              <input class="input" id="qc-od" placeholder="Option D" />
            </div>
            <div class="grid-2">
              <select class="input" id="qc-cor">
                <option value="A">Correct Answer: A</option>
                <option value="B">Correct Answer: B</option>
                <option value="C">Correct Answer: C</option>
                <option value="D">Correct Answer: D</option>
              </select>
              <input class="input" id="qc-expl" placeholder="Short Explanation (optional)" />
            </div>
            <div class="row-wrap xs">
              <label><input type="checkbox" id="qc-aiverify" checked /> 🛡 Audit &amp; Verify with AI before publishing</label>
              <label><input type="checkbox" id="qc-reset" checked /> Reset today's attempts</label>
            </div>
            <button class="btn btn-primary" id="qc-publish-btn">🚀 Publish Custom QOTD</button>
          </div>`;

        $("qotd-revert-auto")?.addEventListener("click", async () => {
          const r = await api("/api/owner/qotd/reset", { method: "POST", body: { reset_today_attempts: false } });
          toast("↩️ " + r.message);
          await refreshBoot();
          loadOwnerQotdStudio();
        });

        $("qotd-ai-go").onclick = async () => {
          const b = $("qotd-ai-go");
          b.disabled = true; b.textContent = "🤖 AI Picking & Verifying...";
          try {
            const r = await api("/api/owner/qotd/ai_pick", {
              method: "POST",
              body: { subject: $("qotd-ai-sub").value, reset_today_attempts: $("qotd-ai-reset").checked },
            });
            toast("✅ " + r.message);
            await refreshBoot();
            loadOwnerQotdStudio();
          } catch (e) { toast("❌ " + e.message); b.disabled = false; b.textContent = "🛡 AI Pick & Set QOTD"; }
        };

        async function runSearch() {
          searchSub = $("qotd-s-sub").value;
          searchTxt = $("qotd-s-q").value;
          const r = await api(`/api/owner/qotd/search?subject=${encodeURIComponent(searchSub)}&q=${encodeURIComponent(searchTxt)}&limit=20`);
          searchResults = r.items || [];
          renderQotdBox();
        }
        $("qotd-s-btn").onclick = runSearch;
        $("qotd-s-sub").onchange = runSearch;

        box.querySelectorAll("[data-set-bank-qotd]").forEach((b) => {
          b.onclick = async () => {
            b.disabled = true; b.textContent = "⏳ Setting...";
            try {
              const r = await api("/api/owner/qotd/set_bank", {
                method: "POST",
                body: {
                  question_id: Number(b.dataset.setBankQotd),
                  verify_with_ai: $("qotd-bank-aiverify").checked,
                  reset_today_attempts: $("qotd-bank-reset").checked,
                },
              });
              toast("✅ " + r.message);
              await refreshBoot();
              loadOwnerQotdStudio();
            } catch (e) { toast("❌ " + e.message); b.disabled = false; b.textContent = "Set QOTD"; }
          };
        });

        $("qc-publish-btn").onclick = async () => {
          const b = $("qc-publish-btn");
          b.disabled = true; b.textContent = "⏳ Publishing...";
          try {
            const r = await api("/api/owner/qotd/set_custom", {
              method: "POST",
              body: {
                subject: $("qc-sub").value,
                chapter: $("qc-ch").value,
                question_text: $("qc-stem").value,
                option_a: $("qc-oa").value,
                option_b: $("qc-ob").value,
                option_c: $("qc-oc").value,
                option_d: $("qc-od").value,
                correct_option: $("qc-cor").value,
                explanation: $("qc-expl").value,
                verify_with_ai: $("qc-aiverify").checked,
                reset_today_attempts: $("qc-reset").checked,
              },
            });
            toast("✅ " + r.message);
            await refreshBoot();
            loadOwnerQotdStudio();
          } catch (e) { toast("❌ " + e.message); b.disabled = false; b.textContent = "🚀 Publish Custom QOTD"; }
        };
      }

      // Pre-load 10 latest questions immediately so manual selection is 1-tap ready!
      const initSrch = await api("/api/owner/qotd/search?subject=All&limit=10");
      searchResults = initSrch.items || [];
      renderQotdBox();
    } catch (err) {
      box.innerHTML = `<div class="card muted">${esc(err.message)}</div>`;
    }
  }

  function renderOwnerStudio() {
    if (!(S.boot && S.boot.user && S.boot.user.is_owner)) return;
    const od = S.ownerData;
    const st = od.settings || {};
    const ps = od.payment_settings || {};
    const cnt = od.counts || {};
    const pendingBadge = cnt.pending_payments > 0 ? ` (${cnt.pending_payments})` : "";

    const tabs = [
      ["overview", "📊 Dashboard"],
      ["payments", `💳 Payments${pendingBadge}`],
      ["users", `👥 Users (${cnt.miniapp_users || 0})`],
      ["pdfs", `📄 PDFs (${cnt.store_pdfs || 0})`],
      ["tests", `📝 Tests (${cnt.mock_tests || 0})`],
      ["avatars", "🖼 10 Avatars"],
      ["qotd", "💡 QOTD Studio"],
      ["coupons", "🎟 Coupons"],
      ["locks", "🔒 Locks & System"],
    ];

    let panel = "";
    if (S.ownerSubTab === "overview") {
      const rp = od.recent_purchases || [];
      panel = `
        <div class="stack">
          <!-- Executive Quick Action Strip -->
          <div class="card card-hero stack">
            <div class="row-between">
              <div>
                <div class="bold" style="font-size:18px">⚡ Quick Executive Actions</div>
                <div class="muted small">Instant controls for app lock, database sync &amp; AI question audit.</div>
              </div>
              <span class="badge ${st.maintenance_mode ? "badge-live" : "badge-free"}">${st.maintenance_mode ? "🚧 UPDATE LOCK ON" : "🟢 LIVE FOR ALL"}</span>
            </div>
            <div class="row-wrap">
              <button class="btn ${st.maintenance_mode ? "btn-primary" : "btn-danger"} btn-sm" id="ov-quick-maint">
                ${st.maintenance_mode ? "🔓 Unlock App for All" : "🚧 Lock App (Update Mode)"}
              </button>
              <button class="btn btn-soft btn-sm" id="ov-quick-sync">🔄 Auto-Sync DB &amp; Tests</button>
              <button class="btn btn-ghost btn-sm" id="ov-go-pay">💳 Review UPI (${cnt.pending_payments || 0})</button>
              <button class="btn btn-ghost btn-sm" id="ov-go-pdf">📤 Upload PDF</button>
              <button class="btn btn-soft btn-sm" id="ov-go-qotd">💡 Change QOTD</button>
            </div>
          </div>

          <!-- 8 Live Telemetry KPIs -->
          <div class="grid-4">
            <div class="stat-box"><div class="stat-lbl">👥 Total Users</div><div class="stat-val">${cnt.miniapp_users || 0}</div><div class="muted xs">${cnt.active_today || 0} active today</div></div>
            <div class="stat-box"><div class="stat-lbl">⭐ Active Passes</div><div class="stat-val" style="color:var(--primary)">${cnt.active_passes || 0}</div><div class="muted xs">₹${ps.pass_price_inr || 99} / ${ps.pass_price_stars || 50}⭐</div></div>
            <div class="stat-box"><div class="stat-lbl">💳 Orders / UPI</div><div class="stat-val" style="color:${cnt.pending_payments ? "var(--danger)" : "var(--text)"}">${cnt.total_orders || 0}</div><div class="muted xs">${cnt.pending_payments || 0} pending UPI</div></div>
            <div class="stat-box"><div class="stat-lbl">📚 Answers Today</div><div class="stat-val">${cnt.answers_today || 0}</div><div class="muted xs">${(cnt.total_answers || 0).toLocaleString("en-IN")} total</div></div>
          </div>

          <!-- AI Question Guard Live Monitor -->
          <div class="card stack">
            <div class="row-between">
              <div><div class="bold" style="font-size:17px">🛡 AI Question Verification Guard</div><div class="muted small">Live audit stats across ${(cnt.question_bank || 0).toLocaleString("en-IN")} question bank MCQs</div></div>
              <button class="btn btn-ghost btn-sm" id="ov-ai-reset">♻️ Re-Audit Rejected</button>
            </div>
            <div class="grid-3">
              <div class="stat-box"><div class="stat-lbl">✅ AI Verified</div><div class="stat-val" style="color:#10b981">${cnt.ai_verified || 0}</div></div>
              <div class="stat-box"><div class="stat-lbl">🩹 Auto-Healed</div><div class="stat-val" style="color:var(--accent)">${cnt.ai_healed || 0}</div></div>
              <div class="stat-box"><div class="stat-lbl">🚫 Blocked Bad</div><div class="stat-val" style="color:var(--danger)">${cnt.ai_rejected || 0}</div></div>
            </div>
          </div>

          <!-- Recent Purchases & Unlocks Feed -->
          <div class="card stack">
            <div class="bold" style="font-size:17px">🧾 Recent Unlocks &amp; Orders</div>
            ${rp.length ? rp.slice(0, 10).map((p) => `
              <div class="switch-row">
                <div>
                  <div class="bold small">${esc(p.first_name || "User")} (ID ${p.user_id}) · <span class="badge badge-pass">${esc(p.item_type.toUpperCase())}</span></div>
                  <div class="muted xs">${esc(p.item_id)} · via ${esc(p.method)} · ${esc((p.purchased_at || "").replace("T", " "))}</div>
                </div>
                <div class="bold small" style="color:var(--primary)">${esc(p.amount_label || "Unlocked")}</div>
              </div>`).join("") : `<div class="muted small">No individual orders yet.</div>`}
          </div>
        </div>`;
    } else if (S.ownerSubTab === "locks") {
      const featLocks = [
        ["lock_practice", "Practice Studio"],
        ["lock_tests", "Mock Tests"],
        ["lock_store", "PDF Store"],
        ["lock_ai_tutor", "AI Explanations & Planner"],
        ["lock_custom_mix", "Mixed Subject Practice"],
      ];
      const subjects = ["Physics", "Physical Chemistry", "Organic Chemistry", "Inorganic Chemistry", "Botany", "Zoology"];
      panel = `
        <div class="stack">
          <div class="card stack" style="border-color:${st.maintenance_mode ? "var(--danger)" : "var(--border)"}">
            <div class="row-between">
              <div><div class="bold">🚧 Global App Update Lock (All Members)</div><div class="muted small">Every non-owner sees only the update screen below.</div></div>
              <button class="btn btn-sm ${st.maintenance_mode ? "btn-primary" : "btn-danger"}" id="o-maint-tog">${st.maintenance_mode ? "🔓 Unlock App" : "🔒 Lock All Users"}</button>
            </div>
            <input class="input" id="o-maint-msg" value="${esc(st.maintenance_message || "The app is currently being updated. Please try again after some time.")}" />
          </div>

          <div class="card stack">
            <div class="bold">📚 Subject Access Rules (Practice Pass unlocks ⭐ Pass subjects!)</div>
            ${subjects.map((sub) => {
              const sl = (od.subject_locks && od.subject_locks[sub]) || {};
              return `<div class="switch-row">
                <div class="bold">${sub}</div>
                <div class="row-wrap">
                  <button class="btn btn-sm ${sl.requires_pass ? "btn-accent" : "btn-ghost"}" data-spass="${sub}">${sl.requires_pass ? "⭐ Pass Only" : "Free"}</button>
                  <button class="btn btn-sm ${sl.is_locked ? "btn-danger" : "btn-ghost"}" data-slock="${sub}">${sl.is_locked ? "🚫 Disabled" : "✅ Active"}</button>
                </div>
              </div>`;
            }).join("")}
          </div>

          <div class="card stack">
            <div class="bold">🔒 Global Feature Locks</div>
            ${featLocks.map(([k, l]) => `<div class="switch-row"><div class="bold">${l}</div><button class="btn btn-sm ${st[k] ? "btn-danger" : "btn-soft"}" data-glock="${k}">${st[k] ? "🔒 LOCKED" : "🔓 OPEN"}</button></div>`).join("")}
          </div>

          <div class="card stack">
            <div class="bold">🎨 Branding &amp; Theme Control</div>
            <input class="input" id="o-app-name" value="${esc(st.app_name || "✨ELISHA ACADEMY")}" placeholder="App Name" />
            <input class="input" id="o-ann" value="${esc(st.announcement || "")}" placeholder="Global Announcement Banner (leave blank to hide)" />
            <select class="input" id="o-tpol">
              <option value="user_choice" ${st.theme_policy === "user_choice" ? "selected" : ""}>Theme Policy: Users Can Choose Any of 5 Themes (Recommended)</option>
              <option value="dark" ${st.theme_policy === "dark" ? "selected" : ""}>Force Dark Emerald</option>
              <option value="light" ${st.theme_policy === "light" ? "selected" : ""}>Force Clean Light</option>
              <option value="midnight" ${st.theme_policy === "midnight" ? "selected" : ""}>Force Midnight Indigo</option>
            </select>
            <div class="row-wrap">
              <button class="btn btn-primary btn-sm" id="o-save-brand">💾 Save Settings</button>
              <button class="btn btn-soft btn-sm" id="o-sync-now">⚡ Auto-Sync Question Bank &amp; Tests</button>
            </div>
          </div>
        </div>`;
    } else if (S.ownerSubTab === "payments") {
      const allReqs = od.payment_requests || [];
      const reqs = allReqs.filter((r) => S.payFilter === "all" || r.status === S.payFilter);
      panel = `
        <div class="stack">
          <div class="card stack">
            <div class="bold" style="font-size:17px">💳 Pass, Custom Test Pricing, UPI QR &amp; Telegram Stars</div>
            <div class="grid-3">
              <div><label class="muted xs">Pass ₹ INR</label><input class="input" id="op-inr" type="number" value="${ps.pass_price_inr || 79}" /></div>
              <div><label class="muted xs">Pass ⭐ Stars</label><input class="input" id="op-stars" type="number" value="${ps.pass_price_stars || 40}" /></div>
              <div><label class="muted xs">Validity Days</label><input class="input" id="op-days" type="number" value="${ps.pass_duration_days || 30}" /></div>
            </div>
            <div class="grid-2">
              <div><label class="muted xs">User Custom Test ₹ INR</label><input class="input" id="op-ct-inr" type="number" value="${ps.custom_test_price_inr || 49}" /></div>
              <div><label class="muted xs">User Custom Test ⭐ Stars</label><input class="input" id="op-ct-st" type="number" value="${ps.custom_test_price_stars || 49}" /></div>
            </div>
            <div class="muted xs" style="margin-top:4px">Optional Multi-Month Pass Overrides (leave 0 for automatic 10% / 20% / 25% discount from 1-month price):</div>
            <div class="grid-3">
              <div><label class="muted xs">3 Months ₹ / ⭐</label><div class="row-wrap"><input class="input" style="flex:1" id="op-3m-inr" type="number" value="${ps.pass_3m_inr || 0}" /><input class="input" style="flex:1" id="op-3m-st" type="number" value="${ps.pass_3m_stars || 0}" /></div></div>
              <div><label class="muted xs">6 Months ₹ / ⭐</label><div class="row-wrap"><input class="input" style="flex:1" id="op-6m-inr" type="number" value="${ps.pass_6m_inr || 0}" /><input class="input" style="flex:1" id="op-6m-st" type="number" value="${ps.pass_6m_stars || 0}" /></div></div>
              <div><label class="muted xs">1 Year ₹ / ⭐</label><div class="row-wrap"><input class="input" style="flex:1" id="op-1y-inr" type="number" value="${ps.pass_1y_inr || 0}" /><input class="input" style="flex:1" id="op-1y-st" type="number" value="${ps.pass_1y_stars || 0}" /></div></div>
            </div>
            <input class="input" id="op-upi" value="${esc(ps.upi_id || "")}" placeholder="Your UPI ID (e.g. musaddik@upi) — auto-generates dynamic QR!" />
            <input class="input" id="op-qr" value="${esc(ps.upi_qr_url || "")}" placeholder="Custom QR Image URL (optional override)" />
            <input class="input" id="op-note" value="${esc(ps.payment_note || "")}" placeholder="Payment instruction note" />
            <div class="row-wrap">
              <label class="small"><input type="checkbox" id="op-upi-on" ${ps.upi_enabled ? "checked" : ""} /> UPI QR ON</label>
              <label class="small"><input type="checkbox" id="op-stars-on" ${ps.stars_enabled ? "checked" : ""} /> Telegram Stars ON</label>
            </div>
            <button class="btn btn-primary" id="op-save">💾 Save Payment &amp; Pricing Config</button>
          </div>

          <div class="card stack">
            <div class="row-between">
              <div class="bold" style="font-size:17px">📥 UPI Approval Queue</div>
              <div class="row-wrap">
                ${[["pending", "Pending"], ["approved", "Approved"], ["rejected", "Rejected"], ["all", "All"]].map(([k, l]) => `<button class="chip ${S.payFilter === k ? "active" : ""}" data-pf="${k}">${l}</button>`).join("")}
              </div>
            </div>
            ${reqs.length ? reqs.map((r) => `
              <div class="switch-row">
                <div>
                  <div class="bold small">${esc(r.first_name)} (ID ${r.user_id}) · <b>${esc(r.target_label || "Practice Pass")}</b></div>
                  <div class="muted xs">${esc(r.amount_label)} · UTR: <code>${esc(r.utr_ref)}</code> · ${esc((r.created_at || "").replace("T", " "))}</div>
                </div>
                ${r.status === "pending" ? `<div class="row-wrap"><button class="btn btn-primary btn-sm" data-pay-act="approve" data-pay-id="${r.id}">✓ Approve</button><button class="btn btn-danger btn-sm" data-pay-act="reject" data-pay-id="${r.id}">✕</button></div>` : `<span class="badge ${r.status === "approved" ? "badge-free" : "badge-lock"}">${esc(r.status.toUpperCase())}</span>`}
              </div>`).join("") : `<div class="muted small">No requests in this filter.</div>`}
          </div>
        </div>`;
    } else if (S.ownerSubTab === "pdfs") {
      panel = `
        <div class="stack">
          <div class="card stack">
            <div class="bold" style="font-size:17px">📤 Upload PDF to In-App Reader Store</div>
            <div class="muted small">Set ₹0 / 0⭐ for Free, or set an individual price — Paid PDFs NEVER unlock via Practice Pass.</div>
            <input class="input" id="up-file" type="file" accept="application/pdf" />
            <input class="input" id="up-title" placeholder="PDF Title (optional — auto-fills from filename)" />
            <div class="grid-2">
              <select class="input" id="up-cat"><option>Notes</option><option>Q-banks</option><option>Bundles</option></select>
              <select class="input" id="up-sub"><option>Physics</option><option>Chemistry</option><option>Botany</option><option>Zoology</option><option>General</option></select>
            </div>
            <div class="grid-2">
              <div><label class="muted xs">Price ₹ INR (0 = Free)</label><input class="input" id="up-inr" type="number" value="0" /></div>
              <div><label class="muted xs">Price ⭐ Stars (0 = Free)</label><input class="input" id="up-stars" type="number" value="0" /></div>
            </div>
            <div class="row-wrap">
              <button class="btn btn-primary" style="flex:1" id="up-go">📤 Upload PDF to Store</button>
              <button class="btn btn-danger btn-sm" id="up-clear-all">🧹 Clear All PDFs</button>
            </div>
          </div>
          <div class="stack">
            ${(od.store_items || []).map((it) => `
              <div class="card row-between">
                <div><div class="bold">${esc(it.title)}</div><div class="muted small">${esc(it.subject)} · ${esc(it.size_label || "PDF")} · ${it.is_free ? "FREE" : `₹${it.price_inr} / ${it.price_stars}⭐`}</div></div>
                <div class="row-wrap">
                  <button class="btn btn-soft btn-sm" data-pdf-price="${esc(it.id)}" data-pi="${it.price_inr}" data-ps="${it.price_stars}">₹ Price</button>
                  <button class="btn btn-ghost btn-sm" data-pdf-lock="${esc(it.id)}" data-cur="${it.is_locked ? 1 : 0}">${it.is_locked ? "🔒" : "🔓"}</button>
                  <button class="btn btn-danger btn-sm" data-pdf-del="${esc(it.id)}">🗑</button>
                </div>
              </div>`).join("") || `<div class="card muted">Store has 0 PDFs. Upload your first PDF above!</div>`}
          </div>
        </div>`;
    } else if (S.ownerSubTab === "tests") {
      panel = `
        <div class="stack">
          <div class="card stack">
            <div class="bold" style="font-size:17px">➕ Create Owner Custom Test (Separate Extra Price — NOT in Pass!)</div>
            <input class="input" id="ot-title" placeholder="Custom Test Title (e.g. Grand NEET Predictor #1)" />
            <div class="grid-2">
              <div><label class="muted xs">Questions</label><input class="input" id="ot-q" type="number" value="180" /></div>
              <div><label class="muted xs">Duration (min)</label><input class="input" id="ot-dur" type="number" value="180" /></div>
            </div>
            <div class="grid-2">
              <div><label class="muted xs">Extra Price ₹ INR (0 = Free)</label><input class="input" id="ot-inr" type="number" value="49" /></div>
              <div><label class="muted xs">Extra Price ⭐ Stars</label><input class="input" id="ot-stars" type="number" value="49" /></div>
            </div>
            <button class="btn btn-primary" id="ot-add">➕ Create Custom Test</button>
          </div>
          <div class="stack">
            ${(od.tests || []).map((t) => `
              <div class="card row-between">
                <div>
                  <div class="bold">${esc(t.title)} ${t.is_user_custom ? `<span class="badge badge-pass">User ID ${t.owner_user_id}</span>` : ""}</div>
                  <div class="muted small">${t.total_questions} Qs · ${t.duration_minutes}m · ${t.excluded_from_pass && (t.price_inr > 0 || t.price_stars > 0) ? `🔥 Extra Paid ₹${t.price_inr}/${t.price_stars}⭐` : (t.is_free ? "Free" : "Pass Included")}</div>
                </div>
                <div class="row-wrap">
                  <button class="btn btn-soft btn-sm" data-tprice="${esc(t.id)}" data-pi="${t.price_inr || 0}" data-ps="${t.price_stars || 0}">₹ Price</button>
                  <button class="btn btn-ghost btn-sm" data-tlock="${esc(t.id)}" data-cur="${t.is_locked ? 1 : 0}">${t.is_locked ? "🔒" : "🔓"}</button>
                  <button class="btn btn-danger btn-sm" data-tdel="${esc(t.id)}">🗑</button>
                </div>
              </div>`).join("")}
          </div>
        </div>`;
    } else if (S.ownerSubTab === "avatars") {
      panel = `
        <div class="card stack">
          <div class="bold" style="font-size:17px">🖼 10 Custom Profile Avatars — Set Your Own Prices</div>
          <div class="muted small">Original Telegram DP is always free. Set ₹0 / 0⭐ for Free, or custom ₹ INR &amp; ⭐ Stars prices.</div>
          <div class="stack">
            ${(od.avatars || []).map((a) => `
              <div class="switch-row">
                <div class="row-wrap"><img src="${esc(a.url)}" style="width:48px;height:48px;border-radius:50%" /><div><div class="bold">${esc(a.name)}</div><div class="muted small">${esc(a.tagline)}</div></div></div>
                <div class="row-wrap">
                  <input class="input" style="width:74px;padding:7px" type="number" id="av-inr-${a.id}" value="${a.price_inr}" title="INR" />
                  <input class="input" style="width:74px;padding:7px" type="number" id="av-st-${a.id}" value="${a.price_stars}" title="Stars" />
                  <button class="btn btn-primary btn-sm" data-av-save="${a.id}">Save</button>
                </div>
              </div>`).join("")}
          </div>
        </div>`;
    } else if (S.ownerSubTab === "users") {
      const q = S.userSearch.toLowerCase();
      const filteredUsers = (od.users || []).filter((u) => {
        if (S.userFilter === "pro" && !u.has_pass) return false;
        if (S.userFilter === "locked" && !u.is_locked) return false;
        if (S.userFilter === "free" && u.has_pass) return false;
        return !q || String(u.user_id).includes(q) || (u.first_name || "").toLowerCase().includes(q) || (u.username || "").toLowerCase().includes(q);
      });
      panel = `
        <div class="stack">
          <div class="card stack">
            <div class="row-between">
              <div class="bold" style="font-size:17px">👥 Member Directory &amp; Inspector</div>
              <div class="row-wrap">
                ${[["all", "All"], ["pro", "⭐ PRO"], ["free", "Free"], ["locked", "🔒 Locked"]].map(([k, l]) => `<button class="chip ${S.userFilter === k ? "active" : ""}" data-uf="${k}">${l}</button>`).join("")}
              </div>
            </div>
            <input class="input" id="ou-search" placeholder="Search by name, @username or Telegram ID..." value="${esc(S.userSearch)}" />
            <div class="row-wrap">
              <input class="input" id="ou-id" style="flex:1" placeholder="Direct Telegram User ID..." />
              <button class="btn btn-primary btn-sm" id="ou-inspect-id">🔍 Inspect ID</button>
              <button class="btn btn-soft btn-sm" id="ou-pass">⭐ Grant 30d Pass</button>
              <button class="btn btn-danger btn-sm" id="ou-lock">🔒 Lock</button>
            </div>
          </div>
          <div class="stack">
            ${filteredUsers.map((u) => `
              <div class="card row-between">
                <div class="row-wrap">
                  <div class="avatar-sm" style="width:42px;height:42px"><img data-el-avatar="${esc(u.avatar_url)}" /></div>
                  <div>
                    <div class="bold">${esc(u.first_name)} ${u.username ? "(@" + esc(u.username) + ")" : ""}</div>
                    <div class="muted xs">ID ${u.user_id} · ${u.answered_count || 0} Qs (${u.accuracy_pct || 0}%) · ${u.mock_count || 0} mocks · ${u.has_pass ? `⭐ Pass (${u.pass_expires_at || "ON"})` : "Free"}</div>
                  </div>
                </div>
                <div class="row-wrap">
                  <button class="btn btn-soft btn-sm" data-uinspect="${u.user_id}">🔍 Inspect</button>
                  <button class="btn btn-sm ${u.has_pass ? "btn-accent" : "btn-ghost"}" data-upass="${u.user_id}" data-cur="${u.has_pass ? 1 : 0}">${u.has_pass ? "⭐" : "+Pass"}</button>
                  <button class="btn btn-sm ${u.is_locked ? "btn-danger" : "btn-ghost"}" data-ulock="${u.user_id}" data-cur="${u.is_locked ? 1 : 0}">${u.is_locked ? "🔒" : "🔓"}</button>
                </div>
              </div>`).join("") || `<div class="card muted">No users matched this filter.</div>`}
          </div>
        </div>`;
    } else if (S.ownerSubTab === "qotd") {
      panel = `<div id="owner-qotd-root" class="stack"><div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading QOTD Studio...</div></div></div>`;
    } else {
      panel = `
        <div class="stack">
          <div class="card stack">
            <div class="bold" style="font-size:17px">🎟 Create Coupon Code (Private — Share Directly)</div>
            <div class="grid-2"><input class="input" id="cp-code" placeholder="Code (e.g. TOPPER50)" /><select class="input" id="cp-type"><option value="pass">Practice Pass</option><option value="points">Bonus Points</option></select></div>
            <div class="grid-2"><input class="input" id="cp-val" type="number" value="30" placeholder="Days / Points" /><input class="input" id="cp-max" type="number" value="50" placeholder="Max Uses" /></div>
            <button class="btn btn-primary" id="cp-create">➕ Create Coupon</button>
          </div>
          ${(od.coupons || []).map((c) => `
            <div class="card row-between">
              <div style="flex:1">
                <div class="bold">${esc(c.code)} <span class="badge ${c.active ? "badge-free" : "badge-lock"}">${c.active ? "ACTIVE" : "PAUSED"}</span></div>
                <div class="muted small">${c.reward_type} · Used ${c.used_count}/${c.max_uses}</div>
              </div>
              <div class="row-wrap"><button class="btn btn-soft btn-sm" data-cptog="${esc(c.code)}">${c.active ? "Pause" : "Enable"}</button><button class="btn btn-danger btn-sm" data-cpdel="${esc(c.code)}">🗑</button></div>
            </div>`).join("")}
        </div>`;
    }

    $("view-root").innerHTML = `
      <div class="stack">
        <div><h1 class="page-title">👑 Owner Command Studio</h1><div class="muted">Executive telemetry, live pricing, user inspector, AI Guard, PDFs &amp; full platform control.</div></div>
        <div class="chip-bar">${tabs.map(([k, l]) => `<button class="chip ${S.ownerSubTab === k ? "active" : ""}" data-ost="${k}">${l}</button>`).join("")}</div>
        ${panel}
      </div>`;

    document.querySelectorAll("[data-ost]").forEach((b) => (b.onclick = () => { S.ownerSubTab = b.dataset.ost; renderOwnerStudio(); }));
    if (S.ownerSubTab === "qotd") {
      loadOwnerQotdStudio();
    }


    // Dashboard Quick Actions
    $("ov-quick-maint")?.addEventListener("click", async () => {
      await api("/api/owner/settings", { method: "POST", body: { maintenance_mode: !st.maintenance_mode } });
      toast(!st.maintenance_mode ? "🔒 App locked for all users!" : "🔓 App unlocked!");
      await refreshBoot(); switchTab("owner");
    });
    $("ov-quick-sync")?.addEventListener("click", async () => {
      const r = await api("/api/owner/sync", { method: "POST" });
      toast(`✅ Synced ${r.sync.total_questions} MCQs!`);
      switchTab("owner");
    });
    $("ov-go-pay")?.addEventListener("click", () => { S.ownerSubTab = "payments"; renderOwnerStudio(); });
    $("ov-go-pdf")?.addEventListener("click", () => { S.ownerSubTab = "pdfs"; renderOwnerStudio(); });
    $("ov-go-qotd")?.addEventListener("click", () => { S.ownerSubTab = "qotd"; renderOwnerStudio(); });
    $("ov-ai-reset")?.addEventListener("click", async () => {
      const r = await api("/api/owner/ai_guard", { method: "POST", body: { action: "clear_rejected" } });
      toast("♻️ " + (r.message || "Cleared!"));
      switchTab("owner");
    });

    // Locks & Branding
    $("o-maint-tog")?.addEventListener("click", async () => {
      await api("/api/owner/settings", { method: "POST", body: { maintenance_mode: !st.maintenance_mode, maintenance_message: $("o-maint-msg").value } });
      toast(!st.maintenance_mode ? "🔒 App locked for all users!" : "🔓 App unlocked!");
      await refreshBoot(); switchTab("owner");
    });
    document.querySelectorAll("[data-glock]").forEach((b) => (b.onclick = async () => { await api("/api/owner/settings", { method: "POST", body: { [b.dataset.glock]: !st[b.dataset.glock] } }); toast("Lock updated!"); switchTab("owner"); }));
    document.querySelectorAll("[data-spass]").forEach((b) => (b.onclick = async () => { const sub = b.dataset.spass; const cur = !!(od.subject_locks && od.subject_locks[sub] && od.subject_locks[sub].requires_pass); await api("/api/owner/subject_lock", { method: "POST", body: { subject: sub, requires_pass: !cur } }); toast(`${sub} updated!`); switchTab("owner"); }));
    document.querySelectorAll("[data-slock]").forEach((b) => (b.onclick = async () => { const sub = b.dataset.slock; const cur = !!(od.subject_locks && od.subject_locks[sub] && od.subject_locks[sub].is_locked); await api("/api/owner/subject_lock", { method: "POST", body: { subject: sub, is_locked: !cur } }); toast(`${sub} updated!`); switchTab("owner"); }));
    $("o-save-brand")?.addEventListener("click", async () => { await api("/api/owner/settings", { method: "POST", body: { app_name: $("o-app-name").value, announcement: $("o-ann").value, theme_policy: $("o-tpol").value } }); await refreshBoot(); toast("✅ Settings saved!"); switchTab("owner"); });
    $("o-sync-now")?.addEventListener("click", async () => { const r = await api("/api/owner/sync", { method: "POST" }); toast(`✅ Synced ${r.sync.total_questions} MCQs!`); switchTab("owner"); });

    // Payments
    document.querySelectorAll("[data-pf]").forEach((b) => (b.onclick = () => { S.payFilter = b.dataset.pf; renderOwnerStudio(); }));
    $("op-save")?.addEventListener("click", async () => {
      await api("/api/owner/payments", { method: "POST", body: { pass_price_inr: Number($("op-inr").value || 99), pass_price_stars: Number($("op-stars").value || 50), pass_duration_days: Number($("op-days").value || 30), custom_test_price_inr: Number($("op-ct-inr").value || 49), custom_test_price_stars: Number($("op-ct-st").value || 49), pass_3m_inr: Number($("op-3m-inr").value || 0), pass_3m_stars: Number($("op-3m-st").value || 0), pass_6m_inr: Number($("op-6m-inr").value || 0), pass_6m_stars: Number($("op-6m-st").value || 0), pass_1y_inr: Number($("op-1y-inr").value || 0), pass_1y_stars: Number($("op-1y-st").value || 0), upi_id: $("op-upi").value, upi_qr_url: $("op-qr").value, payment_note: $("op-note").value, upi_enabled: $("op-upi-on").checked, stars_enabled: $("op-stars-on").checked } });
      toast("✅ Payment prices & QR saved!"); await refreshBoot(); switchTab("owner");
    });
    document.querySelectorAll("[data-pay-act]").forEach((b) => (b.onclick = async () => { await api("/api/owner/payments/action", { method: "POST", body: { request_id: b.dataset.payId, action: b.dataset.payAct } }); toast(b.dataset.payAct === "approve" ? "✅ Approved & unlocked!" : "❌ Rejected"); switchTab("owner"); }));

    // Upload PDFs
    $("up-go")?.addEventListener("click", async () => {
      const f = $("up-file").files && $("up-file").files[0];
      if (!f) { toast("Please select a .pdf file first!"); return; }
      const btn = $("up-go"); btn.disabled = true; btn.textContent = "⏳ Uploading PDF...";
      try {
        const fd = new FormData();
        fd.append("file", f); fd.append("title", $("up-title").value || "");
        fd.append("category", $("up-cat").value); fd.append("subject", $("up-sub").value);
        fd.append("price_inr", $("up-inr").value || "0"); fd.append("price_stars", $("up-stars").value || "0");
        await api("/api/owner/store/upload_pdf", { method: "POST", body: fd });
        toast("✅ PDF uploaded to Store!"); switchTab("owner");
      } catch (e) { toast("❌ " + e.message); btn.disabled = false; btn.textContent = "📤 Upload PDF to Store"; }
    });
    $("up-clear-all")?.addEventListener("click", async () => { await api("/api/owner/store/clear_all", { method: "POST" }); toast("🧹 Store cleared to 0 PDFs!"); switchTab("owner"); });
    document.querySelectorAll("[data-pdf-price]").forEach((b) => (b.onclick = () => openQuickPriceModal("pdf", b.dataset.pdfPrice, b.dataset.pi, b.dataset.ps)));
    document.querySelectorAll("[data-pdf-lock]").forEach((b) => (b.onclick = async () => { await api("/api/owner/store/upsert", { method: "POST", body: { id: b.dataset.pdfLock, patch_only: true, is_locked: b.dataset.cur !== "1" } }); switchTab("owner"); }));
    document.querySelectorAll("[data-pdf-del]").forEach((b) => (b.onclick = async () => { await api("/api/owner/store/upsert", { method: "POST", body: { id: b.dataset.pdfDel, patch_only: true, delete: true } }); toast("Deleted PDF"); switchTab("owner"); }));

    // Custom Tests
    $("ot-add")?.addEventListener("click", async () => {
      try {
        await api("/api/owner/tests/upsert", { method: "POST", body: { title: $("ot-title").value, total_questions: Number($("ot-q").value || 180), duration_minutes: Number($("ot-dur").value || 180), price_inr: Number($("ot-inr").value || 0), price_stars: Number($("ot-stars").value || 0) } });
        toast("✅ Custom test created!"); switchTab("owner");
      } catch (e) { toast(e.message); }
    });
    document.querySelectorAll("[data-tprice]").forEach((b) => (b.onclick = () => openQuickPriceModal("test", b.dataset.tprice, b.dataset.pi, b.dataset.ps)));
    document.querySelectorAll("[data-tlock]").forEach((b) => (b.onclick = async () => { await api("/api/owner/tests/upsert", { method: "POST", body: { id: b.dataset.tlock, patch_only: true, is_locked: b.dataset.cur !== "1" } }); switchTab("owner"); }));
    document.querySelectorAll("[data-tdel]").forEach((b) => (b.onclick = async () => { await api("/api/owner/tests/upsert", { method: "POST", body: { id: b.dataset.tdel, patch_only: true, delete: true } }); switchTab("owner"); }));

    // 10 Avatars Pricing
    document.querySelectorAll("[data-av-save]").forEach((b) => (b.onclick = async () => {
      const aid = b.dataset.avSave;
      await api("/api/owner/avatars", { method: "POST", body: { id: aid, price_inr: Number($(`av-inr-${aid}`).value || 0), price_stars: Number($(`av-st-${aid}`).value || 0) } });
      toast("✅ Avatar price saved!");
    }));

    // Users & Inspector
    document.querySelectorAll("[data-uf]").forEach((b) => (b.onclick = () => { S.userFilter = b.dataset.uf; renderOwnerStudio(); }));
    $("ou-search")?.addEventListener("input", (e) => { S.userSearch = e.target.value; renderOwnerStudio(); $("ou-search")?.focus(); });
    $("ou-inspect-id")?.addEventListener("click", () => { const uid = Number($("ou-id").value); if (uid) openUserInspectorModal(uid); else toast("Enter valid User ID"); });
    $("ou-pass")?.addEventListener("click", async () => { const uid = Number($("ou-id").value); if (!uid) return; await api("/api/owner/user/pass_days", { method: "POST", body: { user_id: uid, days: 30 } }); toast("⭐ 30d Pass granted!"); switchTab("owner"); });
    $("ou-lock")?.addEventListener("click", async () => { const uid = Number($("ou-id").value); if (!uid) return; await api("/api/owner/user", { method: "POST", body: { user_id: uid, is_locked: true } }); toast("🔒 User locked!"); switchTab("owner"); });
    document.querySelectorAll("[data-uinspect]").forEach((b) => (b.onclick = () => openUserInspectorModal(Number(b.dataset.uinspect))));
    document.querySelectorAll("[data-upass]").forEach((b) => (b.onclick = async () => { await api("/api/owner/user/pass_days", { method: "POST", body: { user_id: Number(b.dataset.upass), days: b.dataset.cur === "1" ? 0 : 30 } }); switchTab("owner"); }));
    document.querySelectorAll("[data-ulock]").forEach((b) => (b.onclick = async () => { await api("/api/owner/user", { method: "POST", body: { user_id: Number(b.dataset.ulock), is_locked: b.dataset.cur !== "1" } }); switchTab("owner"); }));

    // Coupons
    $("cp-create")?.addEventListener("click", async () => { try { const v = Number($("cp-val").value || 30); await api("/api/owner/coupons/create", { method: "POST", body: { code: $("cp-code").value, reward_type: $("cp-type").value, pass_days: v, reward_value: v, max_uses: Number($("cp-max").value || 50) } }); toast("🎟 Coupon created!"); switchTab("owner"); } catch (e) { toast(e.message); } });
    document.querySelectorAll("[data-cptog]").forEach((b) => (b.onclick = async () => { await api("/api/owner/coupons/action", { method: "POST", body: { code: b.dataset.cptog } }); switchTab("owner"); }));
    document.querySelectorAll("[data-cpdel]").forEach((b) => (b.onclick = async () => { await api("/api/owner/coupons/action", { method: "POST", body: { code: b.dataset.cpdel, delete: true } }); switchTab("owner"); }));
  }

  function openQuickPriceModal(kind, id, curInr, curStars) {
    openModal(`
      <div class="stack">
        <div class="row-between"><h3 class="section-title">₹ Edit ${kind === "pdf" ? "PDF" : "Custom Test"} Price</h3><button class="btn btn-ghost btn-sm" id="qp-x">✕</button></div>
        <div class="muted small">Set 0 for Free. Any price &gt; 0 is sold separately (NOT unlocked by Practice Pass).</div>
        <div class="grid-2">
          <div><label class="muted small">₹ INR</label><input class="input" id="qp-inr" type="number" value="${curInr}" /></div>
          <div><label class="muted small">⭐ Stars</label><input class="input" id="qp-st" type="number" value="${curStars}" /></div>
        </div>
        <button class="btn btn-primary btn-block" id="qp-save">Save Price</button>
      </div>`);
    $("qp-x").onclick = closeModal;
    $("qp-save").onclick = async () => {
      const pi = Number($("qp-inr").value || 0), ps = Number($("qp-st").value || 0);
      if (kind === "pdf") {
        await api("/api/owner/store/upsert", { method: "POST", body: { id, patch_only: true, price_inr: pi, price_stars: ps } });
      } else {
        await api("/api/owner/tests/upsert", { method: "POST", body: { id, patch_only: true, price_inr: pi, price_stars: ps, excluded_from_pass: pi > 0 || ps > 0, is_free: pi === 0 && ps === 0 } });
      }
      toast("✅ Price updated!"); closeModal(); switchTab("owner");
    };
  }

  // Utilities
  function closeOverlay() { $("overlay-root").classList.add("hidden"); $("overlay-root").innerHTML = ""; }
  function openModal(html) { const m = $("modal-root"); m.innerHTML = `<div class="modal-card">${html}</div>`; m.classList.remove("hidden"); m.onclick = (e) => { if (e.target === m) closeModal(); }; }
  function closeModal() { $("modal-root").classList.add("hidden"); $("modal-root").innerHTML = ""; }
  function openGoalModal() {
    const cur = (S.boot && S.boot.user && S.boot.user.daily_goal) || 100;
    openModal(`<div class="stack"><div class="row-between"><h3 class="section-title">🎯 Edit Daily Goal</h3><button class="btn btn-ghost btn-sm" id="mg-x">✕</button></div><input class="input" id="mg-val" type="number" min="10" max="500" value="${cur}" /><button class="btn btn-primary btn-block" id="mg-save">Save Goal</button></div>`);
    $("mg-x").onclick = closeModal;
    $("mg-save").onclick = async () => { await api("/api/user/prefs", { method: "POST", body: { daily_goal: Number($("mg-val").value || 100) } }); toast("✅ Goal saved!"); closeModal(); switchTab("home"); };
  }

  // Wire Nav
  document.querySelectorAll(".nav-item, .bnav-item").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
  $("top-owner-btn")?.addEventListener("click", () => switchTab("owner"));
  
  function openProStatusModal() {
    const u = (S.boot && S.boot.user) || {};
    const st = (S.boot && S.boot.settings) || {};
    if (!u.has_pass && !u.is_owner) {
      openPayModal("pass", "practice_pass");
      return;
    }
    const isOwn = !!u.is_owner;
    const daysLeft = u.pass_days_left;
    const expStr = u.pass_expires_at || "";
    const bigBadge = isOwn
      ? "👑 Permanent Owner Access"
      : (daysLeft !== null && daysLeft !== undefined ? `⏳ ${daysLeft} Day${daysLeft === 1 ? "" : "s"} Remaining` : "✨ Active Practice Pass");
    const subLine = isOwn
      ? "You have unlimited lifetime access to all subjects, tests, PDFs & Owner Studio."
      : (expStr ? `Valid until: ${expStr}` : "Your Practice Pass is currently active.");

    openModal(`
      <div class="stack">
        <div class="row-between">
          <h3 class="section-title">✨ Practice Pass Status</h3>
          <button class="btn btn-ghost btn-sm" id="pro-x">✕</button>
        </div>
        <div class="card card-hero stack" style="text-align:center;padding:20px">
          <div style="font-size:38px">${isOwn ? "👑" : "✨"}</div>
          <div class="bold" style="font-size:20px;color:var(--primary)">${esc(bigBadge)}</div>
          <div class="muted small">${esc(subLine)}</div>
        </div>
        <div class="card stack small">
          <div class="bold">✅ Included in your active Pass:</div>
          <div class="muted">• All Practice Subjects &amp; Chapter Drills (AI Verified)</div>
          <div class="muted">• 🔥 Hard High-Yield Practice (Subject &amp; Chapter Picker)</div>
          <div class="muted">• 🔀 Custom Mix Builder &amp; 🧠 AI Deep Explanations</div>
          <div class="muted">• 📝 Standard NTA Mock Tests (Yakeen 2.0 / RTS / NRTS)</div>
        </div>
        <div class="muted small" style="line-height:1.45">
          Note: Paid Store PDFs, Custom Test Builder (₹${st.custom_test_price_inr || 49}), and Paid Avatars are priced individually.
        </div>
        <div class="row-wrap">
          <button class="btn btn-primary" style="flex:1" id="pro-ok">Got it ✓</button>
          ${!isOwn ? `<button class="btn btn-ghost btn-sm" id="pro-renew">Extend Pass</button>` : ""}
        </div>
      </div>`);
    $("pro-x").onclick = closeModal;
    $("pro-ok").onclick = closeModal;
    $("pro-renew")?.addEventListener("click", () => openPayModal("pass", "practice_pass", "Extend your Practice Pass validity"));
  }

  $("top-pay-btn")?.addEventListener("click", openProStatusModal);
  $("top-theme-btn")?.addEventListener("click", openThemeModal);
  $("side-theme-btn")?.addEventListener("click", openThemeModal);
  $("top-zoom-btn")?.addEventListener("click", openZoomModal);
  $("side-zoom-btn")?.addEventListener("click", openZoomModal);
  $("top-profile-tap")?.addEventListener("click", () => switchTab("profile"));

  async function openRequestedSection() {
    if (!S.boot?.user || S.boot.maintenance || S.boot.lock_status?.enabled) return;
    const section = new URLSearchParams(location.search).get("section");
    if (!section) return;
    if (document.readyState === "loading" || !window.__ELISHA_REFRESH_QOTD_V62__) {
      if (document.readyState !== "complete") await new Promise(resolve => window.addEventListener("load", resolve, { once: true }));
    }
    if (section === "prepvault") await window.__ELISHA_OPEN_PREP_VAULT__?.();
    if (section === "qotd") {
      await window.__ELISHA_REFRESH_QOTD_V62__?.();
      $("q67-open-modal-btn")?.click();
    }
  }

  (function instantTurboInit() {
    if ($("view-root")) $("view-root").innerHTML = '<div class="card stack" aria-busy="true"><h2>ELISHA Academy</h2><p class="muted">Loading your study dashboard…</p><div class="spinner"></div></div>';
    requestAnimationFrame(() => window.__ELISHA_HIDE_SPLASH__?.());
    const cached = typeof window.__ELISHA_GET_CACHED_BOOT__ === "function" ? window.__ELISHA_GET_CACHED_BOOT__() : null;
    const lockOn = !!(cached && cached.lock_status && cached.lock_status.enabled);
    if (cached && !cached.maintenance && !lockOn) {
      S.boot = cached;
      setActiveNav("home");
      updateHeader();
      renderHome();
      if (typeof window.__ELISHA_HIDE_SPLASH__ === "function") window.__ELISHA_HIDE_SPLASH__();
      // Silently revalidate fresh live data in background
      refreshBoot(false).then((ok) => {
        if (ok && S.tab === "home") { renderHome(); return openRequestedSection(); }
      }).catch(() => {});
      return;
    }
    switchTab("home").then(openRequestedSection).catch(e => toast(e.message));
  })();
})();
