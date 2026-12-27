/* ✨ELISHA ACADEMY v15.0 — Laptop App Lock, First-Time Setup Highlight & Owner Member Password + Activity Audit */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  let _bootUser = null;
  let _lockStatus = null;
  let _unlockedThisVisit = false;
  let _ownerLocksCache = {};
  let _clockTimer = null;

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
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 2800);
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

  function openModal(html, extraCardClass = "") {
    const m = $("modal-root");
    if (!m) return;
    m.innerHTML = `<div class="modal-card ${extraCardClass}">${html}</div>`;
    m.classList.remove("hidden");
    m.onclick = (e) => { if (e.target === m) closeModal(); };
  }

  function closeModal() {
    const m = $("modal-root");
    if (!m) return;
    m.classList.add("hidden");
    m.innerHTML = "";
  }

  function copySafe(text, label = "Password") {
    const val = String(text || "");
    if (!val) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(val).then(() => toast(`📋 ${label} copied!`)).catch(() => {});
      return;
    }
    try {
      const ta = document.createElement("textarea");
      ta.value = val; ta.style.position = "fixed"; ta.style.top = "-9999px";
      document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove();
      toast(`📋 ${label} copied!`);
    } catch (_) {}
  }

  // ============================================================================
  // 1) LAPTOP-STYLE LOCK SCREEN (Windows / macOS Aesthetic + Forgot Telegram OTP)
  // ============================================================================
  function showLaptopLockScreen() {
    if ($("elisha-laptop-lock")) return;
    const u = _bootUser || { first_name: "Scholar", username: "", user_id: 0 };
    const avUrl = u.photo_url || `/api/avatar/user/${u.user_id || 0}`;

    const scr = document.createElement("div");
    scr.id = "elisha-laptop-lock";
    scr.className = "laptop-lock-screen";
    document.body.appendChild(scr);

    let mode = "login"; // login | forgot
    let otpSentMsg = "";
    let showPw = false;

    function updateClock() {
      const now = new Date();
      const tEl = $("ll-time");
      const dEl = $("ll-date");
      if (tEl) {
        tEl.textContent = now.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: true });
      }
      if (dEl) {
        dEl.textContent = now.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
      }
    }

    function dismissLock() {
      _unlockedThisVisit = true;
      if (_clockTimer) { clearInterval(_clockTimer); _clockTimer = null; }
      scr.classList.add("unlocking");
      setTimeout(() => scr.remove(), 290);
    }

    function draw() {
      if (mode === "login") {
        scr.innerHTML = `
          <div class="laptop-clock-wrap">
            <div class="laptop-clock-time" id="ll-time">12:00</div>
            <div class="laptop-clock-date" id="ll-date"></div>
          </div>

          <div class="laptop-lock-box" id="ll-box">
            <div class="laptop-user-av"><img data-el-avatar="${esc(avUrl)}" alt="" /></div>
            <div class="laptop-user-name">${esc(u.first_name || "Scholar")}</div>
            <div class="laptop-user-sub">${u.username ? "@" + esc(u.username) : "✨ELISHA ACADEMY"}</div>

            <div class="laptop-pw-row">
              <input class="laptop-pw-input" id="ll-pw-in" type="${showPw ? "text" : "password"}" placeholder="Enter your password..." autocomplete="current-password" />
              <button type="button" class="laptop-eye-btn" id="ll-eye" title="Show/Hide">${showPw ? "🙈" : "👁"}</button>
              <button type="button" class="laptop-go-btn" id="ll-unlock-go" title="Unlock">→</button>
            </div>

            <div class="laptop-err-txt" id="ll-err"></div>

            <button type="button" class="laptop-forgot-btn" id="ll-forgot-btn">Forgot Password? Reset via Telegram OTP</button>
          </div>

          <div class="laptop-brand-foot">✨ELISHA ACADEMY · ✦ by 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪</div>`;

        updateClock();
        const inp = $("ll-pw-in");
        setTimeout(() => inp && inp.focus(), 80);

        $("ll-eye").onclick = () => {
          const val = inp ? inp.value : "";
          showPw = !showPw;
          draw();
          if ($("ll-pw-in")) { $("ll-pw-in").value = val; $("ll-pw-in").focus(); }
        };

        async function tryUnlock() {
          const val = ($("ll-pw-in")?.value || "").trim();
          if (!val) { $("ll-err").textContent = "Please enter your password."; return; }
          const goBtn = $("ll-unlock-go");
          goBtn.disabled = true; goBtn.textContent = "·";
          try {
            const r = await api("/api/security/lock/verify", { method: "POST", body: { password: val } });
            if (r.unlocked) {
              haptic("medium");
              dismissLock();
              return;
            }
            throw new Error(r.error || "Incorrect password.");
          } catch (err) {
            haptic("heavy");
            $("ll-err").textContent = err.message;
            const box = $("ll-box");
            if (box) { box.classList.remove("shake"); void box.offsetWidth; box.classList.add("shake"); }
            goBtn.disabled = false; goBtn.textContent = "→";
            if ($("ll-pw-in")) { $("ll-pw-in").value = ""; $("ll-pw-in").focus(); }
          }
        }

        $("ll-unlock-go").onclick = tryUnlock;
        inp.addEventListener("keydown", (e) => { if (e.key === "Enter") tryUnlock(); });
        $("ll-forgot-btn").onclick = () => { mode = "forgot"; otpSentMsg = ""; draw(); };
      } else {
        const maskedEm = (_lockStatus && _lockStatus.masked_email) || "";
        scr.innerHTML = `
          <div class="laptop-clock-wrap">
            <div class="laptop-clock-time" id="ll-time">12:00</div>
            <div class="laptop-clock-date" id="ll-date"></div>
          </div>

          <div class="laptop-lock-box" id="ll-box">
            <div class="bold" style="font-size:18px;color:#fff">🔑 Reset Forgotten Password</div>
            <div class="xs" style="color:rgba(226,232,240,0.8);text-align:center;line-height:1.45">
              We'll send a 6-digit recovery OTP straight to your Telegram DM${maskedEm ? ` (Email saved: ${esc(maskedEm)})` : ""}.
            </div>

            <button type="button" class="btn btn-primary btn-block btn-sm" id="ll-send-otp">📩 Send 6-Digit OTP to Telegram DM</button>
            ${otpSentMsg ? `<div class="xs" style="color:#5eead4;text-align:center">${esc(otpSentMsg)}</div>` : ""}

            <input class="input" id="ll-otp-in" placeholder="Enter 6-digit OTP code" style="background:rgba(255,255,255,0.12);color:#fff;border-color:rgba(255,255,255,0.22)" />
            <input class="input" id="ll-new-pw" type="password" placeholder="Enter New Password (min 4 chars)" style="background:rgba(255,255,255,0.12);color:#fff;border-color:rgba(255,255,255,0.22)" />

            <div class="laptop-err-txt" id="ll-err"></div>

            <button type="button" class="btn btn-primary btn-block btn-sm" id="ll-reset-go">✅ Reset Password &amp; Unlock</button>
            <button type="button" class="laptop-forgot-btn" id="ll-back-login">← Back to Password Login</button>
          </div>`;

        updateClock();
        $("ll-back-login").onclick = () => { mode = "login"; draw(); };

        $("ll-send-otp").onclick = async () => {
          const b = $("ll-send-otp");
          b.disabled = true; b.textContent = "⏳ Sending OTP...";
          try {
            const r = await api("/api/security/lock/forgot", { method: "POST" });
            otpSentMsg = r.message || "6-digit OTP sent to your Telegram DM! Check bot chat.";
            toast("📩 OTP sent to Telegram DM!");
            draw();
          } catch (e) {
            $("ll-err").textContent = e.message;
            b.disabled = false; b.textContent = "📩 Send 6-Digit OTP to Telegram DM";
          }
        };

        $("ll-reset-go").onclick = async () => {
          const otp = ($("ll-otp-in")?.value || "").trim();
          const npw = ($("ll-new-pw")?.value || "").trim();
          if (!otp || npw.length < 4) {
            $("ll-err").textContent = "Enter the 6-digit OTP and a new password (min 4 chars).";
            return;
          }
          const b = $("ll-reset-go");
          b.disabled = true; b.textContent = "⏳ Verifying...";
          try {
            const r = await api("/api/security/lock/reset", { method: "POST", body: { otp_code: otp, new_password: npw } });
            _lockStatus = r.lock || _lockStatus;
            toast("🎉 Password reset & unlocked!");
            dismissLock();
          } catch (e) {
            $("ll-err").textContent = e.message;
            b.disabled = false; b.textContent = "✅ Reset Password & Unlock";
          }
        };
      }
    }

    draw();
    _clockTimer = setInterval(updateClock, 10000);
  }

  // ============================================================================
  // 2) FIRST-TIME HIGHLIGHTED SETUP POPUP & SET/CHANGE PASSWORD MODAL
  // ============================================================================
  function openPasswordSetupModal(isChanging = false) {
    haptic("light");
    const hasPw = !!(_lockStatus && _lockStatus.has_password);
    const curEmail = (_lockStatus && _lockStatus.recovery_email) || "";

    openModal(`
      <div class="stack">
        <div class="row-between">
          <div>
            <h3 class="section-title">${hasPw ? "🔑 Change App Password" : "🔐 Set App Lock Password"}</h3>
            <div class="muted xs">Laptop-style startup lock · Turn ON/OFF anytime from Profile</div>
          </div>
          <button class="btn btn-ghost btn-sm" id="pws-x">✕</button>
        </div>

        ${hasPw && isChanging ? `
          <div>
            <label class="muted xs">Current Password</label>
            <input class="input" id="pws-cur" type="password" placeholder="Enter current password" />
          </div>` : ""}

        <div>
          <label class="muted xs">${hasPw ? "New Password" : "Create Password"} (4–32 characters)</label>
          <input class="input" id="pws-new" type="password" placeholder="e.g. mysecret123 or 4580" />
        </div>

        <div>
          <label class="muted xs">Confirm Password</label>
          <input class="input" id="pws-cfm" type="password" placeholder="Re-enter password" />
        </div>

        <div>
          <label class="muted xs">Recovery Email <span style="opacity:0.7">(Optional)</span></label>
          <input class="input" id="pws-email" type="email" value="${esc(curEmail)}" placeholder="optional@gmail.com (leave blank to skip)" />
        </div>

        <label class="row-wrap small" style="cursor:pointer">
          <input type="checkbox" id="pws-en" checked />
          <span>Turn Laptop Lock Screen <b>ON</b> immediately</span>
        </label>

        <div class="muted xs" style="color:var(--danger)" id="pws-err"></div>

        <button class="btn btn-primary btn-block" id="pws-save">🔐 Save Password</button>
      </div>`, "lock-spotlight-card");

    $("pws-x").onclick = closeModal;
    $("pws-save").onclick = async () => {
      const cur = ($("pws-cur")?.value || "").trim();
      const nw = ($("pws-new")?.value || "").trim();
      const cfm = ($("pws-cfm")?.value || "").trim();
      const em = ($("pws-email")?.value || "").trim();
      const en = !!$("pws-en")?.checked;

      if (nw.length < 4) { $("pws-err").textContent = "Password must be at least 4 characters."; return; }
      if (nw !== cfm) { $("pws-err").textContent = "Passwords do not match."; return; }

      const b = $("pws-save");
      b.disabled = true; b.textContent = "⏳ Saving...";
      try {
        const r = await api("/api/security/lock/setup", {
          method: "POST",
          body: { current_password: cur, new_password: nw, recovery_email: em, enabled: en },
        });
        _lockStatus = r.lock;
        _unlockedThisVisit = true;
        toast(hasPw ? "✅ Password updated!" : "🔐 App Lock Password enabled!");
        closeModal();
        injectProfileSecurityCard(true);
      } catch (e) {
        $("pws-err").textContent = e.message;
        b.disabled = false; b.textContent = "🔐 Save Password";
      }
    };
  }

  function showFirstTimeHighlightPopup() {
    openModal(`
      <div class="stack" style="text-align:center">
        <div style="margin:0 auto"><span class="lock-highlight-badge">✨ NEW SECURITY FEATURE</span></div>
        <div style="font-size:44px;line-height:1">🔐</div>
        <h2 class="section-title" style="font-size:20px">Set Your App Password Lock</h2>
        <div class="muted small" style="line-height:1.5">
          Protect your <b>✨ELISHA ACADEMY</b> study progress with a sleek <b>laptop-style lock screen</b> on startup!
        </div>
        <div class="card stack small" style="text-align:left;padding:12px 14px;gap:6px">
          <div>• <b>ON / OFF anytime</b> directly from your Profile</div>
          <div>• <b>Change or Forgot Password</b> via instant Telegram OTP</div>
          <div>• <b>Optional Recovery Email</b> — totally up to you</div>
        </div>
        <button class="btn btn-primary btn-block" id="ft-set-now">🔐 Set Password Now</button>
        <button class="btn btn-ghost btn-block btn-sm" id="ft-later">Skip for now (Set later in Profile)</button>
      </div>`, "lock-spotlight-card");

    $("ft-set-now").onclick = () => {
      api("/api/security/lock/dismiss_prompt", { method: "POST" }).catch(() => {});
      openPasswordSetupModal(false);
    };
    $("ft-later").onclick = async () => {
      closeModal();
      try { _lockStatus = (await api("/api/security/lock/dismiss_prompt", { method: "POST" })).lock; } catch (_) {}
      toast("ℹ️ You can set App Lock anytime in Profile → 🔐 App Lock & Security!");
    };
  }

  // ============================================================================
  // 3) PROFILE -> 🔐 APP LOCK & SECURITY CARD
  // ============================================================================
  function injectProfileSecurityCard(forceRedraw = false) {
    const vr = $("view-root");
    if (!vr || !vr.textContent.includes("Appearance, Zoom")) return;
    if ($("prof-applock-card") && !forceRedraw) return;

    const existing = $("prof-applock-card");
    if (existing) existing.remove();

    const ls = _lockStatus || { has_password: false, enabled: false, recovery_email: "" };
    const card = document.createElement("div");
    card.id = "prof-applock-card";
    card.className = "card stack";
    card.style.borderColor = ls.enabled ? "var(--primary)" : "var(--border)";
    card.innerHTML = `
      <div class="row-between">
        <div>
          <h3 class="section-title">🔐 App Lock &amp; Password Security</h3>
          <div class="muted xs">Laptop-style lock screen when opening ✨ELISHA ACADEMY</div>
        </div>
        <span class="badge ${ls.enabled ? "badge-free" : ls.has_password ? "badge-pass" : "badge-lock"}">
          ${ls.enabled ? "🟢 LOCK ON" : ls.has_password ? "⚪ LOCK OFF" : "NOT SET"}
        </span>
      </div>

      ${ls.recovery_email ? `<div class="muted xs">📧 Recovery Email: <b>${esc(ls.recovery_email)}</b></div>` : `<div class="muted xs">📧 Recovery Email: <i>Not added (Optional)</i></div>`}

      <div class="row-wrap">
        ${ls.has_password
          ? `<button class="btn btn-sm ${ls.enabled ? "btn-danger" : "btn-primary"}" id="pl-tog">${ls.enabled ? "🔓 Turn Lock OFF" : "🔒 Turn Lock ON"}</button>
             <button class="btn btn-soft btn-sm" id="pl-chg">🔑 Change Password</button>
             <button class="btn btn-ghost btn-sm" id="pl-email">📧 Email</button>
             ${ls.enabled ? `<button class="btn btn-ghost btn-sm" id="pl-lock-now">🖥 Lock Now</button>` : ""}`
          : `<button class="btn btn-primary btn-sm" id="pl-set">🔐 Set App Password</button>
             <button class="btn btn-ghost btn-sm" id="pl-email">📧 Add Optional Email</button>`}
      </div>`;

    const appCard = $("prof-av-btn")?.closest(".card");
    if (appCard && appCard.parentElement) {
      appCard.parentElement.insertBefore(card, appCard);
    }

    $("pl-set")?.addEventListener("click", () => openPasswordSetupModal(false));
    $("pl-chg")?.addEventListener("click", () => openPasswordSetupModal(true));
    $("pl-lock-now")?.addEventListener("click", () => showLaptopLockScreen());

    $("pl-tog")?.addEventListener("click", async () => {
      const targetEn = !ls.enabled;
      try {
        const r = await api("/api/security/lock/toggle", { method: "POST", body: { enabled: targetEn } });
        _lockStatus = r.lock;
        toast(targetEn ? "🔒 App Lock turned ON!" : "🔓 App Lock turned OFF!");
        injectProfileSecurityCard(true);
      } catch (e) { toast("❌ " + e.message); }
    });

    $("pl-email")?.addEventListener("click", () => {
      openModal(`
        <div class="stack">
          <div class="row-between"><h3 class="section-title">📧 Recovery Email (Optional)</h3><button class="btn btn-ghost btn-sm" id="em-x">✕</button></div>
          <input class="input" id="em-in" type="email" value="${esc(ls.recovery_email || "")}" placeholder="yourname@gmail.com (leave empty to remove)" />
          <button class="btn btn-primary btn-block btn-sm" id="em-save">💾 Save Email</button>
        </div>`);
      $("em-x").onclick = closeModal;
      $("em-save").onclick = async () => {
        try {
          const r = await api("/api/security/lock/email", { method: "POST", body: { recovery_email: $("em-in").value } });
          _lockStatus = r.lock;
          toast("✅ Recovery email updated!");
          closeModal();
          injectProfileSecurityCard(true);
        } catch (e) { toast("❌ " + e.message); }
      };
    });
  }

  // ============================================================================
  // 4) OWNER STUDIO -> ENHANCED MEMBER DOSSIER (PASSWORD + 7D / 30D / ALL TIME AUDIT!)
  // ============================================================================
  async function openAdvancedMemberDossier(uid) {
    haptic("light");
    const ov = $("overlay-root");
    if (!ov) return;
    ov.classList.remove("hidden");

    let rangeKey = "30d"; // 7d | 30d | all
    let catFilter = "all";
    let showPwPlain = false;

    async function loadAndDraw() {
      ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="md-back">← Back</button><div class="bold">🔍 Member Dossier &amp; Activity</div><div></div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading member data &amp; activity...</div></div></div>`;
      $("md-back").onclick = () => { ov.classList.add("hidden"); ov.innerHTML = ""; };

      try {
        const d = await api(`/api/owner/member_audit/${uid}?range=${encodeURIComponent(rangeKey)}&category=${encodeURIComponent(catFilter)}`);
        const u = d.user || {};
        const lk = d.lock || {};
        const st = d.stats || {};
        const subs = d.subjects || [];
        const tl = d.timeline || [];

        const rangeLbl = rangeKey === "7d" ? "Last 7 Days" : rangeKey === "30d" ? "Last 30 Days" : "All Time";

        ov.innerHTML = `
          <div class="overlay-header">
            <button class="btn btn-ghost btn-sm" id="md-back">← Studio</button>
            <div class="bold small">${esc(u.first_name || "Member")} · Audit</div>
            <button class="btn btn-soft btn-sm" id="md-ref">🔄</button>
          </div>
          <div class="overlay-body">
            <div class="res-wrap">
              <!-- Member Profile Header -->
              <div class="card card-hero stack">
                <div class="row-between" style="flex-wrap:wrap;gap:10px">
                  <div class="row-wrap" style="gap:12px">
                    <div class="avatar-sm" style="width:52px;height:52px"><img src="${esc(u.avatar_url || "")}" /></div>
                    <div>
                      <div class="bold" style="font-size:18px">${esc(u.first_name || "Member")} ${u.username ? `(@${esc(u.username)})` : ""}</div>
                      <div class="muted xs">ID: <b>${u.user_id}</b> · Theme: ${esc(u.theme || "dark")} · Points: <b>${u.app_points || 0}</b></div>
                    </div>
                  </div>
                  <span class="badge ${u.has_pass ? "badge-free" : "badge-lock"}">${u.has_pass ? `⭐ Pass (${u.pass_expires_at || "ON"})` : "Free Member"}</span>
                </div>

                <!-- Pass Quick Controls -->
                <div class="row-wrap">
                  <button class="btn btn-soft btn-sm" data-md-days="7">+7d Pass</button>
                  <button class="btn btn-soft btn-sm" data-md-days="30">+30d Pass</button>
                  <button class="btn btn-soft btn-sm" data-md-days="90">+90d Pass</button>
                  <button class="btn btn-danger btn-sm" data-md-days="0">Revoke Pass</button>
                  <button class="btn btn-sm ${u.is_locked ? "btn-primary" : "btn-danger"}" id="md-acc-lock">${u.is_locked ? "🔓 Unlock Account" : "🚫 Ban/Lock Account"}</button>
                </div>
              </div>

              <!-- 🔐 Member Password & App Lock Box (Owner-Only!) -->
              <div class="card stack" style="border-color:${lk.enabled ? "var(--primary)" : "var(--border)"}">
                <div class="row-between">
                  <div class="bold">🔐 Member App Lock &amp; Password (Owner View)</div>
                  <span class="badge ${lk.enabled ? "badge-free" : lk.has_password ? "badge-pass" : "badge-lock"}">
                    ${lk.enabled ? "🟢 LOCK ON" : lk.has_password ? "⚪ LOCK OFF" : "NO PASSWORD"}
                  </span>
                </div>

                <div class="switch-row" style="flex-wrap:wrap">
                  <div>
                    <div class="muted xs">App Lock Password</div>
                    <div class="row-wrap" style="margin-top:4px;gap:7px">
                      <span class="pw-secret-pill" id="md-pw-val">${lk.has_password ? (showPwPlain ? esc(lk.password) : "•".repeat(Math.max(6, (lk.password || "").length))) : "Not Set"}</span>
                      ${lk.has_password ? `<button class="btn btn-ghost btn-sm" id="md-pw-eye" style="padding:4px 9px;font-size:12px">${showPwPlain ? "🙈 Hide" : "👁 Show"}</button><button class="btn btn-soft btn-sm" id="md-pw-cp" style="padding:4px 9px;font-size:12px">📋 Copy</button>` : ""}
                    </div>
                  </div>
                  <div style="text-align:right">
                    <div class="muted xs">Recovery Email</div>
                    <div class="bold xs">${esc(lk.recovery_email || "None")}</div>
                    ${lk.last_unlocked_at ? `<div class="muted xs">Last Unlock: ${esc(lk.last_unlocked_at.replace("T", " ").slice(0, 16))}</div>` : ""}
                  </div>
                </div>

                <div class="row-wrap">
                  ${lk.has_password ? `<button class="btn btn-soft btn-sm" id="md-lk-tog">${lk.enabled ? "🔓 Turn Lock OFF" : "🔒 Turn Lock ON"}</button>` : ""}
                  <button class="btn btn-ghost btn-sm" id="md-lk-set">🔑 Set/Change Password</button>
                  ${lk.has_password ? `<button class="btn btn-danger btn-sm" id="md-lk-del">🗑 Remove Lock</button>` : ""}
                </div>
              </div>

              <!-- 🗓 Timeframe Selector: Last 7 Days / Last 30 Days / All Time -->
              <div class="audit-range-bar">
                <button class="audit-range-btn ${rangeKey === "7d" ? "active" : ""}" data-md-rng="7d">Last 7 Days</button>
                <button class="audit-range-btn ${rangeKey === "30d" ? "active" : ""}" data-md-rng="30d">Last 30 Days</button>
                <button class="audit-range-btn ${rangeKey === "all" ? "active" : ""}" data-md-rng="all">All Time</button>
              </div>

              <!-- Period KPIs -->
              <div class="card stack">
                <div class="row-between">
                  <div class="bold">📊 Activity Summary (${rangeLbl})</div>
                  <span class="muted xs">${st.active_days || 0} active day(s)</span>
                </div>
                <div class="grid-4">
                  <div class="stat-box"><div class="stat-lbl">Questions</div><div class="stat-val">${st.answered || 0}</div><div class="muted xs">${st.accuracy || 0}% acc</div></div>
                  <div class="stat-box"><div class="stat-lbl">Practice</div><div class="stat-val" style="color:var(--primary)">${st.practice_sessions || 0}</div><div class="muted xs">sessions</div></div>
                  <div class="stat-box"><div class="stat-lbl">Mocks / Flash</div><div class="stat-val">${st.mock_tests || 0} / ${st.flash_runs || 0}</div><div class="muted xs">QOTD: ${st.qotd_count || 0}</div></div>
                  <div class="stat-box"><div class="stat-lbl">Focus / Orders</div><div class="stat-val">${st.focus_minutes || 0}m</div><div class="muted xs">${st.orders_count || 0} PDF/orders</div></div>
                </div>

                ${subs.length ? `
                  <div class="stack" style="gap:6px;margin-top:4px">
                    <div class="bold xs muted">SUBJECT PERFORMANCE (${rangeLbl.toUpperCase()})</div>
                    ${subs.map((s) => `<div class="switch-row" style="padding:7px 11px"><span class="bold small">${esc(s.subject)}</span><span class="small"><b>${s.answered} Qs</b> · <b style="color:${s.accuracy >= 70 ? "#10b981" : "var(--accent)"}">${s.accuracy}% acc</b></span></div>`).join("")}
                  </div>` : ""}
              </div>

              <!-- Complete Chronological Activity Timeline ("Kisne Kya Kiya, Kab Kiya") -->
              <div class="card stack">
                <div class="row-between">
                  <div class="bold">📜 Complete Activity Timeline (${tl.length})</div>
                  <span class="muted xs">${rangeLbl}</span>
                </div>
                <div class="chip-bar">
                  ${[["all", "All"], ["practice", "📖 Practice"], ["mock", "📝 Mocks"], ["flash", "⚡ Flash"], ["qotd", "💡 QOTD"], ["focus", "⏱ Focus"], ["store", "💳 Store/PDF"], ["security", "🔐 Logins/Lock"]].map(([k, l]) => `<button class="chip ${catFilter === k ? "active" : ""}" data-md-cat="${k}">${l}</button>`).join("")}
                </div>

                ${tl.length ? `
                  <div class="stack" style="gap:8px">
                    ${tl.map((ev) => `
                      <div class="audit-tl-row">
                        <div class="audit-tl-ico">${ev.icon}</div>
                        <div style="flex:1;min-width:0">
                          <div class="row-between" style="flex-wrap:wrap;gap:4px">
                            <div class="bold small">${esc(ev.title)}</div>
                            <span class="muted xs">📅 ${esc(ev.date_label)} · ${esc(ev.time_label)}</span>
                          </div>
                          ${ev.details ? `<div class="muted xs" style="margin-top:2px">${esc(ev.details)}</div>` : ""}
                        </div>
                      </div>`).join("")}
                  </div>` : `<div class="muted small" style="text-align:center;padding:18px">No activity recorded in ${rangeLbl} for this filter.</div>`}
              </div>
            </div>
          </div>`;

        $("md-back").onclick = () => { ov.classList.add("hidden"); ov.innerHTML = ""; };
        $("md-ref").onclick = loadAndDraw;

        // Password show / copy / owner controls
        $("md-pw-eye")?.addEventListener("click", () => { showPwPlain = !showPwPlain; loadAndDraw(); });
        $("md-pw-cp")?.addEventListener("click", () => copySafe(lk.password, "Member password"));
        $("md-lk-tog")?.addEventListener("click", async () => {
          const r = await api("/api/owner/member_lock", { method: "POST", body: { user_id: uid, action: lk.enabled ? "toggle_off" : "toggle_on" } });
          toast("✅ " + r.message); loadAndDraw();
        });
        $("md-lk-del")?.addEventListener("click", async () => {
          const r = await api("/api/owner/member_lock", { method: "POST", body: { user_id: uid, action: "remove_password" } });
          toast("🗑 " + r.message); loadAndDraw();
        });
        $("md-lk-set")?.addEventListener("click", () => {
          openModal(`
            <div class="stack">
              <div class="row-between"><h3 class="section-title">🔑 Set Password for ${esc(u.first_name)}</h3><button class="btn btn-ghost btn-sm" id="olp-x">✕</button></div>
              <input class="input" id="olp-in" placeholder="New password (4-32 chars)" />
              <button class="btn btn-primary btn-block btn-sm" id="olp-go">Save Password</button>
            </div>`);
          $("olp-x").onclick = closeModal;
          $("olp-go").onclick = async () => {
            try {
              const r = await api("/api/owner/member_lock", { method: "POST", body: { user_id: uid, action: "set_password", new_password: $("olp-in").value } });
              toast("✅ " + r.message); closeModal(); loadAndDraw();
            } catch (e) { toast("❌ " + e.message); }
          };
        });

        // Pass & account lock controls
        ov.querySelectorAll("[data-md-days]").forEach((b) => {
          b.onclick = async () => {
            const r = await api("/api/owner/user/pass_days", { method: "POST", body: { user_id: uid, days: Number(b.dataset.mdDays) } });
            toast("✅ " + (r.message || "Updated!")); loadAndDraw();
          };
        });
        $("md-acc-lock")?.addEventListener("click", async () => {
          await api("/api/owner/user", { method: "POST", body: { user_id: uid, is_locked: !u.is_locked } });
          toast(!u.is_locked ? "🚫 Account locked!" : "🔓 Account unlocked!"); loadAndDraw();
        });

        // Range & Category filters
        ov.querySelectorAll("[data-md-rng]").forEach((b) => (b.onclick = () => { rangeKey = b.dataset.mdRng; loadAndDraw(); }));
        ov.querySelectorAll("[data-md-cat]").forEach((b) => (b.onclick = () => { catFilter = b.dataset.mdCat; loadAndDraw(); }));
      } catch (err) {
        toast("❌ " + err.message);
        ov.classList.add("hidden"); ov.innerHTML = "";
      }
    }

    loadAndDraw();
  }

  // ============================================================================
  // 5) OWNER STUDIO -> GLOBAL ALL-MEMBERS ACTIVITY MONITOR (7d / 30d / All Time)
  // ============================================================================
  async function openGlobalActivityOverlay() {
    haptic("light");
    const ov = $("overlay-root");
    if (!ov) return;
    ov.classList.remove("hidden");

    let rangeKey = "7d";
    let catFilter = "all";
    let searchTxt = "";

    async function load() {
      ov.innerHTML = `<div class="overlay-header"><button class="btn btn-ghost btn-sm" id="ga-back">← Studio</button><div class="bold">📜 All Members Activity Log</div><div></div></div><div class="overlay-body"><div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading all members activity...</div></div></div>`;
      $("ga-back").onclick = () => { ov.classList.add("hidden"); ov.innerHTML = ""; };

      try {
        const d = await api(`/api/owner/activity_feed?range=${encodeURIComponent(rangeKey)}&category=${encodeURIComponent(catFilter)}&q=${encodeURIComponent(searchTxt)}`);
        const sm = d.summary || {};
        const evs = d.events || [];

        ov.innerHTML = `
          <div class="overlay-header">
            <button class="btn btn-ghost btn-sm" id="ga-back">← Studio</button>
            <div class="bold">📜 All Members Activity</div>
            <button class="btn btn-soft btn-sm" id="ga-ref">🔄</button>
          </div>
          <div class="overlay-body">
            <div class="res-wrap">
              <div class="audit-range-bar">
                <button class="audit-range-btn ${rangeKey === "7d" ? "active" : ""}" data-ga-rng="7d">Last 7 Days</button>
                <button class="audit-range-btn ${rangeKey === "30d" ? "active" : ""}" data-ga-rng="30d">Last 30 Days</button>
                <button class="audit-range-btn ${rangeKey === "all" ? "active" : ""}" data-ga-rng="all">All Time</button>
              </div>

              <div class="grid-4">
                <div class="stat-box"><div class="stat-lbl">Events</div><div class="stat-val">${sm.total_events || 0}</div></div>
                <div class="stat-box"><div class="stat-lbl">Answers</div><div class="stat-val" style="color:var(--primary)">${Number(sm.answers_in_range || 0).toLocaleString("en-IN")}</div></div>
                <div class="stat-box"><div class="stat-lbl">Active Users</div><div class="stat-val">${sm.active_members || 0}</div></div>
                <div class="stat-box"><div class="stat-lbl">🔐 Lock ON</div><div class="stat-val" style="color:#10b981">${sm.members_with_lock || 0}</div></div>
              </div>

              <input class="input" id="ga-search" placeholder="Filter by member name, ID, subject or action..." value="${esc(searchTxt)}" />

              <div class="chip-bar">
                ${[["all", "All"], ["practice", "📖 Practice"], ["mock", "📝 Mocks"], ["flash", "⚡ Flash"], ["qotd", "💡 QOTD"], ["store", "💳 Store/PDF"], ["security", "🔐 Security/Logins"]].map(([k, l]) => `<button class="chip ${catFilter === k ? "active" : ""}" data-ga-cat="${k}">${l}</button>`).join("")}
              </div>

              <div class="stack" style="gap:8px">
                ${evs.length ? evs.map((ev) => `
                  <div class="audit-tl-row" style="cursor:pointer" data-ga-uid="${ev.user_id}">
                    <div class="avatar-sm" style="width:36px;height:36px"><img data-el-avatar="${esc(ev.avatar_url)}" /></div>
                    <div style="flex:1;min-width:0">
                      <div class="row-between" style="flex-wrap:wrap;gap:4px">
                        <div class="bold small">${ev.icon} ${esc(ev.user_name)} <span class="muted xs">(ID ${ev.user_id})</span></div>
                        <span class="muted xs">📅 ${esc(ev.date_label)} · ${esc(ev.time_label)}</span>
                      </div>
                      <div class="small bold" style="margin-top:2px;color:var(--primary)">${esc(ev.title)}</div>
                      ${ev.details ? `<div class="muted xs">${esc(ev.details)}</div>` : ""}
                    </div>
                  </div>`).join("") : `<div class="card muted small" style="text-align:center;padding:24px">No member activity found in this timeframe.</div>`}
              </div>
            </div>
          </div>`;

        $("ga-back").onclick = () => { ov.classList.add("hidden"); ov.innerHTML = ""; };
        $("ga-ref").onclick = load;
        ov.querySelectorAll("[data-ga-rng]").forEach((b) => (b.onclick = () => { rangeKey = b.dataset.gaRng; load(); }));
        ov.querySelectorAll("[data-ga-cat]").forEach((b) => (b.onclick = () => { catFilter = b.dataset.gaCat; load(); }));
        let deb = null;
        $("ga-search").oninput = (e) => { searchTxt = e.target.value; clearTimeout(deb); deb = setTimeout(load, 280); };
        ov.querySelectorAll("[data-ga-uid]").forEach((row) => (row.onclick = () => openAdvancedMemberDossier(Number(row.dataset.gaUid))));
      } catch (e) { toast("❌ " + e.message); ov.classList.add("hidden"); }
    }

    load();
  }

  // ============================================================================
  // 6) ENHANCE OWNER STUDIO DOM (Show Member Passwords on User Cards + Upgrade Inspect + Add 📜 All Activity)
  // ============================================================================
  function enhanceOwnerUsersDom() {
    const vr = $("view-root");
    if (!vr || !vr.textContent.includes("Owner Command Studio")) return;

    // 1) Add "📜 All Activity" chip in Owner Studio chip bar
    const chipBar = vr.querySelector(".chip-bar");
    if (chipBar && !$("own-global-act-chip")) {
      const btn = document.createElement("button");
      btn.id = "own-global-act-chip";
      btn.className = "chip";
      btn.style.borderColor = "var(--accent)";
      btn.style.color = "var(--accent)";
      btn.textContent = "📜 All Activity";
      btn.onclick = openGlobalActivityOverlay;
      chipBar.insertBefore(btn, chipBar.children[2] || null);
    }

    // 2) Upgrade every "🔍 Inspect" button on Owner -> Users list to open our full Member Dossier (Password + 7d/30d/All Time Audit!)
    const inspectBtns = vr.querySelectorAll("[data-uinspect]");
    if (inspectBtns.length) {
      if (!Object.keys(_ownerLocksCache).length) {
        api("/api/owner/member_locks_map").then((r) => {
          _ownerLocksCache = r.locks || {};
          paintLockBadgesOnUserCards();
        }).catch(() => {});
      } else {
        paintLockBadgesOnUserCards();
      }

      inspectBtns.forEach((b) => {
        if (b.dataset.v15Bound) return;
        b.dataset.v15Bound = "1";
        b.textContent = "🔍 Audit & PW";
        b.onclick = (e) => {
          e.stopPropagation();
          openAdvancedMemberDossier(Number(b.dataset.uinspect));
        };
      });

      const directInspect = $("ou-inspect-id");
      if (directInspect && !directInspect.dataset.v15Bound) {
        directInspect.dataset.v15Bound = "1";
        directInspect.onclick = () => {
          const uid = Number($("ou-id")?.value);
          if (uid) openAdvancedMemberDossier(uid);
          else toast("Enter valid User ID");
        };
      }
    }
  }

  function paintLockBadgesOnUserCards() {
    const vr = $("view-root");
    if (!vr) return;
    vr.querySelectorAll("[data-uinspect]").forEach((b) => {
      const uid = String(b.dataset.uinspect);
      const card = b.closest(".card");
      if (!card || card.querySelector(".v15-user-pw-line")) return;
      const lk = _ownerLocksCache[uid];
      const infoBox = card.querySelector(".muted.xs")?.parentElement;
      if (!infoBox) return;

      const line = document.createElement("div");
      line.className = "v15-user-pw-line row-wrap";
      line.style.marginTop = "4px";
      line.style.gap = "6px";
      if (lk && lk.has_password) {
        line.innerHTML = `
          <span class="badge ${lk.enabled ? "badge-free" : "badge-pass"}" style="padding:2px 7px;font-size:10.5px">${lk.enabled ? "🔐 Lock ON" : "🔓 Lock OFF"}</span>
          <span class="pw-secret-pill" style="padding:2px 7px;font-size:11px" data-pw-mask="1" data-pw-real="${esc(lk.password)}">PW: ••••••</span>
          <button class="btn btn-ghost btn-sm" style="padding:1px 6px;font-size:10.5px" data-pw-reveal="1">👁</button>
          ${lk.recovery_email ? `<span class="muted xs">📧 ${esc(lk.recovery_email)}</span>` : ""}`;
        const revBtn = line.querySelector("[data-pw-reveal]");
        const pill = line.querySelector("[data-pw-mask]");
        if (revBtn && pill) {
          revBtn.onclick = (e) => {
            e.stopPropagation();
            const masked = pill.dataset.pwMask === "1";
            pill.dataset.pwMask = masked ? "0" : "1";
            pill.textContent = masked ? `PW: ${pill.dataset.pwReal}` : "PW: ••••••";
            revBtn.textContent = masked ? "🙈" : "👁";
          };
        }
      } else {
        line.innerHTML = `<span class="muted xs">🔓 No App Password set</span>`;
      }
      infoBox.appendChild(line);
    });
  }

  // ============================================================================
  // 7) BOOTSTRAP STARTUP HOOK (Lock Screen OR First-Time Highlighted Setup Popup!)
  // ============================================================================
  async function bootSecurityAndWatchers() {
    try {
      const bootRes = (typeof window.__ELISHA_GET_BOOT__ === "function") ? await window.__ELISHA_GET_BOOT__(false) : await api("/api/bootstrap");
      if (bootRes && bootRes.user) _bootUser = bootRes.user;
      if (bootRes && bootRes.lock_status) {
        _lockStatus = bootRes.lock_status;
      } else {
        const lockRes = await api("/api/security/lock/status");
        _lockStatus = lockRes.lock || { has_password: false, enabled: false, prompt_seen: false };
      }

      if (_lockStatus.enabled && _lockStatus.has_password && !_unlockedThisVisit) {
        // Show Laptop Lock Screen right away!
        showLaptopLockScreen();
      } else if (!_lockStatus.has_password && !_lockStatus.prompt_seen) {
        // First-time user -> show highlighted Password Setup Popup right after Splash finishes!
        setTimeout(() => {
          if (!$("elisha-laptop-lock") && $("modal-root")?.classList.contains("hidden")) {
            showFirstTimeHighlightPopup();
          }
        }, 950);
      }
    } catch (_) {}

    const obs = new MutationObserver(() => {
      injectProfileSecurityCard(false);
      enhanceOwnerUsersDom();
    });
    obs.observe(document.body, { childList: true, subtree: true });
    injectProfileSecurityCard(false);
    enhanceOwnerUsersDom();
  }

  bootSecurityAndWatchers();
})();
