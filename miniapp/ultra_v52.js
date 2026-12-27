/* ✨ ELISHA ACADEMY v52.0 ULTRA LEVEL EDITION
   - Animated Glassmorphism Login & Sign-Up Portal (Zero Telegram Needed!)
   - 1-Tap Instant Start (Standalone Web Account in 1 second)
   - Optional Inline Telegram Sync (Linked Email OR 8-Char Sync Code)
   - Inner Dashboard Micro-Interactions, Ripples, Staggered Animations & Top Progress Bar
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

  const authBridge = window.__ELISHA_V52_AUTH__ || {
    isTelegramMiniApp: !!(window.Telegram && window.Telegram.WebApp && window.Telegram.WebApp.initData && String(window.Telegram.WebApp.initData).length > 10),
    getToken: () => "",
    setToken: () => {},
    clearToken: () => {},
    saveUser: () => {},
    LAST_IDENT_KEY: "elisha_web_last_ident_v52",
  };
  const QUICK_CREDS_KEY = "elisha_web_quick_creds_v52";

  function toast(msg) {
    const root = $("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      setTimeout(() => el.remove(), 220);
    }, 2800);
  }

  async function apiJson(path, opts = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    const res = await fetch(path, {
      method: opts.method || "GET",
      headers,
      credentials: "same-origin",
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
    return data;
  }

  let _progEl = null;
  let _progTimer = null;

  function pulseProgress(pct = 0.72) {
    if (!_progEl) {
      _progEl = document.createElement("div");
      _progEl.id = "v52-top-progress";
      document.body.appendChild(_progEl);
    }
    clearTimeout(_progTimer);
    _progEl.classList.add("active");
    _progEl.style.transform = `scaleX(${pct})`;
    _progTimer = setTimeout(() => {
      _progEl.style.transform = "scaleX(1)";
      setTimeout(() => {
        if (_progEl) {
          _progEl.classList.remove("active");
          _progEl.style.transform = "scaleX(0)";
        }
      }, 220);
    }, 260);
  }

  const RIPPLE_SEL = ".btn, .pill-btn, .nav-item, .bnav-item, .v52-btn-ultra, .v52-quick-btn, .v52-tab-btn, .v52-sync-go";
  document.addEventListener("pointerdown", (ev) => {
    const target = ev.target && ev.target.closest ? ev.target.closest(RIPPLE_SEL) : null;
    if (!target || target.disabled) return;
    const rect = target.getBoundingClientRect();
    if (rect.width < 12 || rect.height < 12) return;
    const size = Math.max(rect.width, rect.height) * 0.85;
    const span = document.createElement("span");
    span.className = "v52-ripple";
    span.style.width = `${size}px`;
    span.style.height = `${size}px`;
    span.style.left = `${ev.clientX - rect.left - size / 2}px`;
    span.style.top = `${ev.clientY - rect.top - size / 2}px`;
    target.appendChild(span);
    setTimeout(() => span.remove(), 500);
  }, { passive: true });

  const _animatedNodes = new WeakSet();
  let _animTimer = null;

  function animateFreshViewCards() {
    const vr = $("view-root");
    if (!vr) return;
    const candidates = vr.querySelectorAll(":scope > .stack > *, :scope > .card, :scope > .hero-card, .stats-grid > *, .subjects-grid > *");
    let delayIdx = 0;
    candidates.forEach((node) => {
      if (_animatedNodes.has(node)) return;
      _animatedNodes.add(node);
      if (delayIdx < 8) {
        node.style.setProperty("--v52-delay", `${delayIdx * 34}ms`);
        node.classList.add("v52-anim-in");
        delayIdx += 1;
      }
    });
  }

  document.addEventListener("click", (ev) => {
    const navBtn = ev.target && ev.target.closest ? ev.target.closest("[data-tab], .v23-nb-link") : null;
    if (navBtn) pulseProgress(0.68);
  }, { passive: true });

  function slugUsernameFromName(name) {
    const base = String(name || "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 14);
    if (!base) return "";
    return `${base}_${Math.floor(10 + Math.random() * 89)}`;
  }

  function randomQuickCredentials() {
    const suffix = Math.random().toString(36).replace(/[^a-z0-9]/g, "").slice(0, 5) || String(Date.now()).slice(-5);
    const pwd = "El" + Math.random().toString(36).slice(2, 8) + Math.floor(10 + Math.random() * 89);
    return {
      display_name: `Scholar ${suffix.slice(0, 3).toUpperCase()}`,
      username: `scholar_${suffix}`,
      password: pwd,
    };
  }

  function renderUltraLoginOverlay(ctx = {}) {
    if (authBridge.isTelegramMiniApp) return;

    let ov = $("v23-web-auth-overlay");
    if (!ov) {
      ov = document.createElement("div");
      ov.id = "v23-web-auth-overlay";
      document.body.appendChild(ov);
    }
    ov.className = "v52-ultra-overlay";
    ov.classList.remove("hidden");

    if (typeof window.__ELISHA_HIDE_SPLASH__ === "function") {
      try { window.__ELISHA_HIDE_SPLASH__(); } catch (_) {}
    }

    const authConfig = ctx.authConfig || { google_enabled: false, google_client_id: "" };
    const lastIdent = (() => {
      try { return localStorage.getItem(authBridge.LAST_IDENT_KEY) || ""; } catch (_) { return ""; }
    })();

    let activeTab = lastIdent ? "login" : "signup";
    let syncOpen = false;
    let syncMode = "email";
    let unameTouched = false;

    const showErr = (msg) => {
      const box = $("v52-err-box");
      if (!box) return;
      if (!msg) {
        box.classList.add("hidden");
        box.textContent = "";
        return;
      }
      box.textContent = "⚠️ " + msg;
      box.classList.remove("hidden");
    };

    const completeSuccess = (user, token, extraMsg) => {
      if (token) authBridge.setToken(token);
      if (user) authBridge.saveUser(user);
      const card = ov.querySelector(".v52-auth-card");
      if (card) {
        card.innerHTML = `
          <div class="v52-success-state">
            <div class="v52-success-check">✓</div>
            <div class="v52-title" style="font-size:21px">Welcome, ${esc(user?.first_name || user?.display_name || "Scholar")}!</div>
            <div class="v52-sub">${esc(extraMsg || "Session saved for 30 days. Opening ELISHA Academy...")}</div>
          </div>`;
      }
      pulseProgress(0.9);
      setTimeout(() => window.location.reload(), 420);
    };

    function paint() {
      const isLogin = activeTab === "login";
      const showGoogle = !!(authConfig.google_enabled && authConfig.google_client_id);

      ov.innerHTML = `
        <div class="v52-bg-stage" aria-hidden="true">
          <div class="v52-bg-grid"></div>
          <div class="v52-orb v52-orb-1"></div>
          <div class="v52-orb v52-orb-2"></div>
          <div class="v52-orb v52-orb-3"></div>
        </div>

        <div class="v52-auth-shell">
          <div class="v52-auth-card">
            <div class="v52-brand-head">
              <div class="v52-crest-wrap">
                <div class="v52-crest-ring"></div>
                <div class="v52-crest-inner">
                  <img data-el-avatar="/api/avatar/bot" alt="ELISHA" onerror="this.style.display='none'" />
                </div>
              </div>
              <span class="v52-pill-badge"><span class="v52-live-dot"></span> ULTRA WEB PORTAL</span>
              <h1 class="v52-title">✨ ELISHA ACADEMY</h1>
              <div class="v52-sig">✦ by 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪</div>
              <div class="v52-sub">Fast, standalone NEET &amp; JEE portal — zero Telegram needed. Login once, stay signed in.</div>
            </div>

            <div class="v52-google-slot ${showGoogle ? "" : "hidden"}">
              <div id="v23-google-btn-slot"></div>
            </div>

            <div class="v52-tabs" data-active="${isLogin ? "login" : "signup"}">
              <div class="v52-tab-glider"></div>
              <button type="button" class="v52-tab-btn ${isLogin ? "active" : ""}" id="v52-tab-login">🔓 Login</button>
              <button type="button" class="v52-tab-btn ${!isLogin ? "active" : ""}" id="v52-tab-signup">✨ Create Account</button>
            </div>

            <div class="v52-err hidden" id="v52-err-box"></div>

            ${isLogin ? `
              <form class="v52-form" id="v52-auth-form" autocomplete="on">
                <div class="v52-field">
                  <label for="v52-ident">Username or Email</label>
                  <div class="v52-input-wrap">
                    <span class="v52-input-ico">👤</span>
                    <input id="v52-ident" class="v52-input" type="text" value="${esc(lastIdent)}" placeholder="e.g. rahul_neet27" required autocomplete="username" />
                  </div>
                </div>
                <div class="v52-field">
                  <label for="v52-lpwd">Password</label>
                  <div class="v52-input-wrap">
                    <span class="v52-input-ico">🔒</span>
                    <input id="v52-lpwd" class="v52-input" type="password" placeholder="Enter your password" required autocomplete="current-password" />
                    <button type="button" class="v52-eye-btn" data-eye="v52-lpwd" aria-label="Show password">👁️</button>
                  </div>
                </div>
                <button type="submit" class="v52-btn-ultra" id="v52-sub-btn">🚀 Sign In to Academy</button>
              </form>
            ` : `
              <form class="v52-form" id="v52-auth-form" autocomplete="on">
                <div class="v52-field">
                  <label for="v52-name">Your Name</label>
                  <div class="v52-input-wrap">
                    <span class="v52-input-ico">✨</span>
                    <input id="v52-name" class="v52-input" type="text" placeholder="e.g. Rahul Sharma" required autocomplete="name" />
                  </div>
                </div>
                <div class="v52-field">
                  <label for="v52-uname"><span>Username</span><span style="font-size:10.5px;color:#38bdf8;font-weight:600">Auto-suggested</span></label>
                  <div class="v52-input-wrap">
                    <span class="v52-input-ico">@</span>
                    <input id="v52-uname" class="v52-input" type="text" placeholder="e.g. rahul_neet27" required autocomplete="username" />
                  </div>
                </div>
                <div class="v52-field">
                  <label for="v52-pwd"><span>Create Password</span><span id="v52-pwd-tag" style="font-size:10.5px;color:#94a3b8">Min 6 chars</span></label>
                  <div class="v52-input-wrap">
                    <span class="v52-input-ico">🔑</span>
                    <input id="v52-pwd" class="v52-input" type="password" placeholder="Choose a new password" required minlength="6" autocomplete="new-password" />
                    <button type="button" class="v52-eye-btn" data-eye="v52-pwd" aria-label="Show password">👁️</button>
                  </div>
                  <div class="v52-pwd-meter"><div class="v52-pwd-meter-fill" id="v52-pwd-bar"></div></div>
                </div>
                <button type="submit" class="v52-btn-ultra" id="v52-sub-btn">🚀 Create Free Account</button>
              </form>
            `}

            <button type="button" class="v52-quick-btn" id="v52-quick-start">
              ⚡ 1-Tap Instant Start (No Sign-Up Form)
            </button>

            <div class="v52-divider">Optional Sync</div>

            <button type="button" class="v52-sync-toggle" id="v52-sync-toggle">
              <span>🔗 Already on Telegram? Sync Progress</span>
              <span style="font-size:11px;color:#38bdf8">${syncOpen ? "▲ Hide" : "▼ Open"}</span>
            </button>

            <div class="v52-sync-drawer ${syncOpen ? "" : "hidden"}" id="v52-sync-drawer">
              <div class="v52-sync-pills">
                <button type="button" class="v52-sync-pill ${syncMode === "email" ? "active" : ""}" id="v52-sm-email">📧 Linked Email</button>
                <button type="button" class="v52-sync-pill ${syncMode === "code" ? "active" : ""}" id="v52-sm-code">🔑 8-Char Sync Code</button>
              </div>
              ${syncMode === "email" ? `
                <div class="v52-sync-row">
                  <input id="v52-sync-email" class="v52-input" type="email" placeholder="Enter your linked Gmail address" autocomplete="email" />
                  <button type="button" class="v52-sync-go" id="v52-sync-email-go">Open</button>
                </div>
              ` : `
                <input id="v52-sync-code" class="v52-input" style="height:40px;padding:0 12px;text-transform:uppercase;letter-spacing:0.12em" type="text" placeholder="Paste Sync Code from Telegram Profile" />
                <div class="v52-sync-row">
                  <input id="v52-sync-code-email" class="v52-input" type="email" placeholder="Your Gmail to link" autocomplete="email" />
                  <button type="button" class="v52-sync-go" id="v52-sync-code-go">Sync</button>
                </div>
              `}
              <div style="font-size:11px;color:#94a3b8;line-height:1.4">
                100% optional — standalone web accounts work completely without Telegram.
              </div>
            </div>

            <div class="v52-trust-foot">
              <span>🛡️ 30-Day Stay Signed In</span>
              <span>•</span>
              <span>⚡ Zero Telegram Required</span>
            </div>
          </div>
        </div>
      `;

      if (showGoogle && typeof ctx.mountGoogleButton === "function") {
        ctx.mountGoogleButton();
      }

      $("v52-tab-login").onclick = () => { if (activeTab !== "login") { activeTab = "login"; paint(); } };
      $("v52-tab-signup").onclick = () => { if (activeTab !== "signup") { activeTab = "signup"; paint(); } };

      ov.querySelectorAll("[data-eye]").forEach((btn) => {
        btn.onclick = () => {
          const inp = $(btn.getAttribute("data-eye"));
          if (!inp) return;
          const isPwd = inp.type === "password";
          inp.type = isPwd ? "text" : "password";
          btn.textContent = isPwd ? "🙈" : "👁️";
        };
      });

      if (!isLogin) {
        const nameEl = $("v52-name");
        const unameEl = $("v52-uname");
        const pwdEl = $("v52-pwd");
        const barEl = $("v52-pwd-bar");
        const tagEl = $("v52-pwd-tag");

        unameTouched = false;
        unameEl?.addEventListener("input", () => { unameTouched = true; });
        nameEl?.addEventListener("input", () => {
          if (!unameTouched && unameEl) {
            unameEl.value = slugUsernameFromName(nameEl.value);
          }
        });
        pwdEl?.addEventListener("input", () => {
          const v = pwdEl.value || "";
          let score = 0;
          if (v.length >= 6) score += 35;
          if (v.length >= 9) score += 25;
          if (/[A-Z]/.test(v) || /\d/.test(v)) score += 20;
          if (/[^A-Za-z0-9]/.test(v)) score += 20;
          if (barEl) {
            barEl.style.width = `${Math.min(100, score)}%`;
            barEl.style.background = score >= 75 ? "#10b981" : (score >= 45 ? "#f59e0b" : "#f43f5e");
          }
          if (tagEl) {
            tagEl.textContent = !v ? "Min 6 chars" : (score >= 75 ? "Strong ✓" : (score >= 45 ? "Good" : "Too short"));
            tagEl.style.color = !v ? "#94a3b8" : (score >= 75 ? "#34d399" : (score >= 45 ? "#fbbf24" : "#fb7185"));
          }
        });
      }

      const form = $("v52-auth-form");
      if (form) {
        form.onsubmit = async (e) => {
          e.preventDefault();
          showErr("");
          const btn = $("v52-sub-btn");
          const origLabel = btn.textContent;
          btn.disabled = true;
          btn.textContent = isLogin ? "⏳ Signing in..." : "⏳ Creating account...";
          try {
            if (isLogin) {
              const ident = ($("v52-ident")?.value || "").trim();
              const pwd = $("v52-lpwd")?.value || "";
              const res = await apiJson("/api/web_auth/login", {
                method: "POST",
                body: { identifier: ident, password: pwd },
              });
              completeSuccess(res.user, res.token, "Welcome back! Loading your study space...");
            } else {
              const display_name = ($("v52-name")?.value || "").trim();
              const username = ($("v52-uname")?.value || "").trim();
              const password = $("v52-pwd")?.value || "";
              const res = await apiJson("/api/web_auth/register", {
                method: "POST",
                body: { display_name, username, password },
              });
              try { localStorage.removeItem(QUICK_CREDS_KEY); } catch (_) {}
              completeSuccess(res.user, res.token, "Account ready! Entering ELISHA Academy...");
            }
          } catch (err) {
            showErr(err.message || "Could not sign in. Please try again.");
            btn.disabled = false;
            btn.textContent = origLabel;
          }
        };
      }

      $("v52-quick-start").onclick = async () => {
        showErr("");
        const btn = $("v52-quick-start");
        btn.disabled = true;
        btn.textContent = "⚡ Setting up your instant account...";
        try {
          const creds = randomQuickCredentials();
          const res = await apiJson("/api/web_auth/register", {
            method: "POST",
            body: creds,
          });
          try {
            localStorage.setItem(QUICK_CREDS_KEY, JSON.stringify({
              username: creds.username,
              password: creds.password,
            }));
          } catch (_) {}
          completeSuccess(res.user, res.token, `Instant account @${creds.username} created! Saved in Profile.`);
        } catch (err) {
          showErr(err.message || "Instant start failed. Try Create Account.");
          btn.disabled = false;
          btn.textContent = "⚡ 1-Tap Instant Start (No Sign-Up Form)";
        }
      };

      $("v52-sync-toggle").onclick = () => {
        syncOpen = !syncOpen;
        paint();
      };
      $("v52-sm-email")?.addEventListener("click", () => { syncMode = "email"; paint(); });
      $("v52-sm-code")?.addEventListener("click", () => { syncMode = "code"; paint(); });

      $("v52-sync-email-go")?.addEventListener("click", async () => {
        const em = ($("v52-sync-email")?.value || "").trim();
        if (!em || !em.includes("@")) {
          showErr("Enter your linked Gmail address.");
          return;
        }
        const b = $("v52-sync-email-go");
        b.disabled = true; b.textContent = "...";
        showErr("");
        try {
          const res = await apiJson("/api/v49/gmail/login", { method: "POST", body: { gmail: em } });
          completeSuccess(res.user, res.token, "Synced account opened!");
        } catch (err) {
          showErr(err.message);
          b.disabled = false; b.textContent = "Open";
        }
      });

      $("v52-sync-code-go")?.addEventListener("click", async () => {
        const code = ($("v52-sync-code")?.value || "").replace(/[^A-Za-z0-9]/g, "").toUpperCase();
        const gmail = ($("v52-sync-code-email")?.value || "").trim();
        if (code.length < 4 || !gmail.includes("@")) {
          showErr("Enter both your Sync Code and Gmail address.");
          return;
        }
        const b = $("v52-sync-code-go");
        b.disabled = true; b.textContent = "...";
        showErr("");
        try {
          const res = await apiJson("/api/v49/gmail/complete", {
            method: "POST",
            body: { code, gmail },
          });
          completeSuccess(res.user, res.token, "Telegram progress synced & logged in!");
        } catch (err) {
          showErr(err.message);
          b.disabled = false; b.textContent = "Sync";
        }
      });
    }

    paint();
  }

  window.__ELISHA_V52_RENDER_LOGIN__ = renderUltraLoginOverlay;

  function mountWebProfileQuickCard() {
    if (authBridge.isTelegramMiniApp) return;
    const vr = $("view-root");
    if (!vr || $("v52-quick-creds-card")) return;
    const isProfile = !!vr.querySelector(".p185-hero, #v23-web-profile-card");
    if (!isProfile) return;

    let savedCreds = null;
    try {
      const raw = localStorage.getItem(QUICK_CREDS_KEY);
      if (raw) savedCreds = JSON.parse(raw);
    } catch (_) {}
    if (!savedCreds || !savedCreds.username) return;

    const stack = vr.querySelector(":scope > .stack") || vr.firstElementChild || vr;
    const card = document.createElement("div");
    card.id = "v52-quick-creds-card";
    card.className = "v52-profile-sync-card";
    card.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
        <div>
          <div style="font-size:13.5px;font-weight:800">⚡ Instant Account Backup Login</div>
          <div style="font-size:11.5px;opacity:0.75">Save these to sign in on any other device (no Telegram needed)</div>
        </div>
        <button type="button" class="btn btn-ghost btn-sm" id="v52-qc-hide">Hide</button>
      </div>
      <div class="v52-creds-chip">
        <span>@${esc(savedCreds.username)}  •  ${esc(savedCreds.password)}</span>
        <button type="button" class="btn btn-soft btn-sm" id="v52-qc-copy">📋 Copy</button>
      </div>
    `;
    stack.prepend(card);

    $("v52-qc-copy").onclick = async () => {
      const txt = `ELISHA Academy Login\nUsername: ${savedCreds.username}\nPassword: ${savedCreds.password}`;
      try {
        await navigator.clipboard.writeText(txt);
        toast("✅ Login details copied!");
      } catch (_) {
        toast(`@${savedCreds.username} / ${savedCreds.password}`);
      }
    };
    $("v52-qc-hide").onclick = () => {
      try { localStorage.removeItem(QUICK_CREDS_KEY); } catch (_) {}
      card.remove();
    };
  }

  function onUiSettled() {
    animateFreshViewCards();
    mountWebProfileQuickCard();

    const oldOv = $("v23-web-auth-overlay");
    if (oldOv && !oldOv.classList.contains("hidden") && !oldOv.querySelector(".v52-auth-shell")) {
      apiJson("/api/web_auth/config")
        .catch(() => ({ google_enabled: false, google_client_id: "" }))
        .then((cfg) => renderUltraLoginOverlay({ authConfig: cfg }));
    }
  }

  function scheduleUiTick() {
    if (_animTimer) return;
    _animTimer = setTimeout(() => {
      _animTimer = null;
      requestAnimationFrame(onUiSettled);
    }, 90);
  }

  const vr = $("view-root");
  if (vr && typeof MutationObserver !== "undefined") {
    new MutationObserver(scheduleUiTick).observe(vr, { childList: true });
  }
  if (typeof MutationObserver !== "undefined") {
    new MutationObserver((muts) => {
      for (const m of muts) {
        if (m.addedNodes && m.addedNodes.length) {
          const ov = $("v23-web-auth-overlay");
          if (ov && !ov.querySelector(".v52-auth-shell")) {
            scheduleUiTick();
            break;
          }
        }
      }
    }).observe(document.body, { childList: true });
  }

  requestAnimationFrame(onUiSettled);
})();
