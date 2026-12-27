/* ✨ELISHA ACADEMY v23.1 — Website Portal Experience + Manual DP Upload Studio + Zero Telegram Branding on Web */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  // Strictly detect Telegram Mini App vs Standalone Web Browser
  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const isTelegramMiniApp = !!(tg && tg.initData && String(tg.initData).length > 10);

  let _webUser = null;
  let _authConfig = { google_enabled: false, google_client_id: "" };
  let _activeTab = "signup";
  let _gsiLoaded = false;
  let _activeWebRoute = "home";
  let _pendingDpDataUrl = "";

  const WEB_NAV_ITEMS = [
    { key: "home",     label: "Home",       ico: "🏠", match: ["home"] },
    { key: "practice", label: "Practice",   ico: "📖", match: ["practice"] },
    { key: "tests",    label: "Mock Tests", ico: "📝", match: ["tests", "mock"] },
    { key: "store",    label: "Store",      ico: "🛍️", match: ["store"] },
    { key: "library",  label: "Library",    ico: "📚", match: ["library"] },
    { key: "profile",  label: "Profile",    ico: "👤", match: ["profile", "you"] },
  ];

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
      credentials: "same-origin",
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) throw new Error(data.error || `Error (${res.status})`);
    return data;
  }

  // ============================================================================
  // PART A: OWNER STUDIO GOOGLE CONFIG CARD (Runs inside Telegram Owner Studio!)
  // ============================================================================
  async function mountOwnerGoogleConfigCard() {
    const vr = $("view-root");
    if (!vr || !vr.textContent.includes("Owner Command Studio")) return;
    if ($("v23-owner-gconfig-card")) return;

    const dashBtn = Array.from(vr.querySelectorAll("button, .pill, .tab-pill")).find((b) => (b.textContent || "").includes("Dashboard"));
    const isDash = dashBtn && (dashBtn.classList.contains("active") || dashBtn.classList.contains("btn-primary") || (getComputedStyle(dashBtn).color || "").includes("255, 255, 255"));
    if (!isDash) return;

    const stack = vr.querySelector(".stack") || vr;
    const card = document.createElement("div");
    card.id = "v23-owner-gconfig-card";
    card.className = "v23-own-gcard";
    card.innerHTML = `<div class="muted xs">⏳ Checking Website &amp; Google Sign-In settings...</div>`;
    stack.appendChild(card);

    try {
      const cfg = await api("/api/web_auth/config");
      if (!$("v23-owner-gconfig-card")) return;
      card.innerHTML = `
        <div class="row-between" style="flex-wrap:wrap;gap:8px">
          <div>
            <div class="bold" style="font-size:14.5px">🌐 Website Portal &amp; Google Sign-In</div>
            <div class="muted xs">${cfg.google_enabled ? "✅ Continue with Google ACTIVE on Website" : "⚙️ Website Account Login Active (Add Google Client ID to enable 1-Tap Google)"}</div>
          </div>
          <span class="badge ${cfg.google_enabled ? "badge-pass" : ""}">${cfg.google_enabled ? "GOOGLE ON" : "WEB READY"}</span>
        </div>
        <div class="row-wrap" style="gap:8px">
          <input type="text" class="input" id="v23-own-gcid" style="flex:1;min-width:210px" value="${esc(cfg.google_client_id || "")}" placeholder="Paste Google OAuth Web Client ID (...apps.googleusercontent.com)" />
          <button type="button" class="btn btn-primary btn-sm" id="v23-own-gsave">💾 Save Client ID</button>
        </div>
        <div class="muted xs">Authorized JavaScript Origin in Google Cloud Console: <b>${esc(window.location.origin)}</b></div>`;

      $("v23-own-gsave").onclick = async () => {
        const btn = $("v23-own-gsave");
        btn.disabled = true; btn.textContent = "⏳ Saving...";
        try {
          const val = ($("v23-own-gcid")?.value || "").trim();
          const r = await api("/api/owner/v23/web_auth/google_client_id", { method: "POST", body: { google_client_id: val } });
          toast(r.google_enabled ? "✅ Continue with Google enabled live!" : "ℹ️ Google Client ID cleared.");
          $("v23-owner-gconfig-card")?.remove();
          mountOwnerGoogleConfigCard();
        } catch (err) {
          toast("❌ " + err.message);
          btn.disabled = false; btn.textContent = "💾 Save Client ID";
        }
      };
    } catch (_) {
      card.remove();
    }
  }

  // Strictly leave Telegram Mini App 100% untouched!
  if (isTelegramMiniApp) {
    const vr = $("view-root");
    if (vr) {
      let raf = false;
      new MutationObserver(() => {
        if (raf) return;
        raf = true;
        requestAnimationFrame(() => { raf = false; mountOwnerGoogleConfigCard(); });
      }).observe(vr, { childList: true, subtree: true });
      mountOwnerGoogleConfigCard();
    }
    return;
  }

  // ============================================================================
  // PART B: STANDALONE WEBSITE MODE (CHROME / SAFARI / EDGE / PC / MOBILE)
  // ============================================================================
  document.documentElement.classList.add("elisha-web-mode");
  document.title = "✨ ELISHA ACADEMY — NEET UG Learning & Mock Test Portal";

  function loadGoogleGsiScript() {
    return new Promise((resolve) => {
      if (_gsiLoaded && window.google && window.google.accounts && window.google.accounts.id) {
        resolve(true);
        return;
      }
      const existing = document.querySelector('script[src*="accounts.google.com/gsi/client"]');
      if (existing) {
        existing.addEventListener("load", () => { _gsiLoaded = true; resolve(true); });
        setTimeout(() => resolve(!!(window.google && window.google.accounts)), 2500);
        return;
      }
      const s = document.createElement("script");
      s.src = "https://accounts.google.com/gsi/client";
      s.async = true;
      s.defer = true;
      s.onload = () => { _gsiLoaded = true; resolve(true); };
      s.onerror = () => resolve(false);
      document.head.appendChild(s);
    });
  }

  function showErr(msg) {
    const el = $("v23-err-box");
    if (!el) return;
    if (!msg) { el.classList.add("hidden"); el.textContent = ""; return; }
    el.textContent = "⚠️ " + msg;
    el.classList.remove("hidden");
  }

  async function onGoogleCredential(response) {
    if (!response || !response.credential) {
      showErr("Google sign-in was cancelled. Please try again.");
      return;
    }
    showErr("");
    try {
      const res = await api("/api/web_auth/google", {
        method: "POST",
        body: { credential: response.credential },
      });
      if (res && res.ok) {
        toast(`✅ Welcome, ${res.user?.first_name || "Scholar"}!`);
        window.location.reload();
      }
    } catch (err) {
      showErr(err.message);
    }
  }

  async function mountGoogleButton() {
    const slot = $("v23-google-btn-slot");
    if (!slot || !_authConfig.google_enabled || !_authConfig.google_client_id) return;
    const ok = await loadGoogleGsiScript();
    if (!ok || !(window.google && window.google.accounts && window.google.accounts.id)) {
      slot.innerHTML = `<div class="v23-google-pending">Could not load Google Sign-In script. Use Create Account / Login below.</div>`;
      return;
    }
    slot.innerHTML = "";
    window.google.accounts.id.initialize({
      client_id: _authConfig.google_client_id,
      callback: onGoogleCredential,
      auto_select: false,
      ux_mode: "popup",
    });
    window.google.accounts.id.renderButton(slot, {
      theme: "filled_blue",
      size: "large",
      type: "standard",
      shape: "pill",
      text: "continue_with",
      width: Math.min(360, Math.max(240, slot.clientWidth || 320)),
    });
  }

  // Clean Website Login Overlay (Zero Telegram Mentions!)
  function renderWebLoginOverlay() {
    if (typeof window.__ELISHA_V52_RENDER_LOGIN__ === "function") {
      window.__ELISHA_V52_RENDER_LOGIN__({
        authConfig: _authConfig,
        api,
        toast,
        onGoogleCredential,
        mountGoogleButton,
      });
      return;
    }
    let ov = $("v23-web-auth-overlay");
    if (!ov) {
      ov = document.createElement("div");
      ov.id = "v23-web-auth-overlay";
      document.body.appendChild(ov);
    }
    ov.classList.remove("hidden");

    const isSignUp = _activeTab === "signup";
    ov.innerHTML = `
      <div class="v23-card">
        <div class="v23-brand">
          <span class="v23-brand-badge">🌐 OFFICIAL NEET UG WEB PORTAL</span>
          <h1 class="v23-brand-title">✨ ELISHA ACADEMY</h1>
          <div class="v23-login-sig">✦ by 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴</div>
          <div class="v23-brand-sub">Continue with Google in 1 tap, or create your ELISHA web account below.</div>
        </div>

        <div class="v23-google-wrap">
          ${_authConfig.google_enabled ? `
            <div id="v23-google-btn-slot"><div class="v23-google-pending">Loading Continue with Google...</div></div>
            <div class="v23-google-note">✓ Official Google Sign-In · Original Gmail password kabhi nahi maanga jata</div>
          ` : `
            <div class="v23-google-pending">
              <b>Continue with Google</b> activates as soon as Admin adds Google Client ID.<br/>
              Abhi neeche apna <b>ELISHA Web Account</b> 10 second me banayein!
            </div>
          `}
        </div>

        <div class="v23-divider">OR CONTINUE WITH ELISHA ACCOUNT</div>

        <div class="v23-tabs">
          <button type="button" class="v23-tab ${isSignUp ? "active" : ""}" id="v23-t-signup">Create Account</button>
          <button type="button" class="v23-tab ${!isSignUp ? "active" : ""}" id="v23-t-login">Login</button>
        </div>

        <div class="v23-err hidden" id="v23-err-box"></div>

        ${isSignUp ? `
          <form class="v23-form" id="v23-auth-form">
            <div class="v23-safety-hint">
              🔒 <b>Original Gmail ID/password mat daalein.</b> Sirf apna Name, Username aur ELISHA ACADEMY ke liye ek naya password choose karein.
            </div>
            <div class="v23-field">
              <label for="v23-name">Full Name</label>
              <input id="v23-name" class="v23-input" type="text" placeholder="e.g. Rahul Sharma" required autocomplete="name" />
            </div>
            <div class="v23-field">
              <label for="v23-uname">Choose Username</label>
              <input id="v23-uname" class="v23-input" type="text" placeholder="e.g. rahul_neet27" required autocomplete="username" />
            </div>
            <div class="v23-field">
              <label for="v23-pwd">Create New ELISHA Password (min 6 chars)</label>
              <input id="v23-pwd" class="v23-input" type="password" placeholder="New password only for ELISHA Academy" required minlength="6" autocomplete="new-password" />
            </div>
            <button type="submit" class="v23-submit" id="v23-sub-btn">🚀 Create ELISHA Account</button>
          </form>
        ` : `
          <form class="v23-form" id="v23-auth-form">
            <div class="v23-field">
              <label for="v23-ident">Username (or Email)</label>
              <input id="v23-ident" class="v23-input" type="text" placeholder="e.g. rahul_neet27" required autocomplete="username" />
            </div>
            <div class="v23-field">
              <label for="v23-lpwd">ELISHA Password</label>
              <input id="v23-lpwd" class="v23-input" type="password" placeholder="Enter your ELISHA password" required autocomplete="current-password" />
            </div>
            <button type="submit" class="v23-submit" id="v23-sub-btn">🔓 Login to ELISHA Academy</button>
          </form>
        `}

        <div class="v23-foot-note">
          © 2026 ✨ELISHA ACADEMY · Practice MCQs, NTA Mock Tests &amp; Study Library
        </div>
      </div>`;

    $("v23-t-signup").onclick = () => { _activeTab = "signup"; renderWebLoginOverlay(); };
    $("v23-t-login").onclick = () => { _activeTab = "login"; renderWebLoginOverlay(); };

    $("v23-auth-form").onsubmit = async (e) => {
      e.preventDefault();
      showErr("");
      const btn = $("v23-sub-btn");
      btn.disabled = true;
      const origTxt = btn.textContent;
      btn.textContent = "⏳ Please wait...";
      try {
        if (isSignUp) {
          const res = await api("/api/web_auth/register", {
            method: "POST",
            body: {
              display_name: $("v23-name").value.trim(),
              username: $("v23-uname").value.trim(),
              password: $("v23-pwd").value,
            },
          });
          if (res && res.ok) {
            toast(`🎉 Account created! Welcome ${res.user?.first_name || ""}`);
            window.location.reload();
            return;
          }
        } else {
          const res = await api("/api/web_auth/login", {
            method: "POST",
            body: {
              identifier: $("v23-ident").value.trim(),
              password: $("v23-lpwd").value,
            },
          });
          if (res && res.ok) {
            toast(`✅ Welcome back, ${res.user?.first_name || ""}!`);
            window.location.reload();
            return;
          }
        }
      } catch (err) {
        showErr(err.message);
        btn.disabled = false;
        btn.textContent = origTxt;
      }
    };

    if (_authConfig.google_enabled) mountGoogleButton();
  }

  async function doWebLogout() {
    try { await api("/api/web_auth/logout", { method: "POST" }); } catch (_) {}
    toast("👋 Logged out cleanly.");
    window.location.reload();
  }

  // ============================================================================
  // PART C: TRUE WEBSITE TOP NAVBAR & FOOTER (DELEGATES TO NATIVE APP ROUTES)
  // ============================================================================
  function clickNativeNav(routeKey) {
    const spec = WEB_NAV_ITEMS.find((x) => x.key === routeKey);
    if (!spec) return;
    _activeWebRoute = routeKey;
    const allBtns = Array.from(document.querySelectorAll("aside button, .sidebar button, .bottom-nav button, .mobile-nav button, .tabbar button, [data-tab], [data-view]"))
      .filter((el) => !el.closest("#v23-web-navbar") && !el.closest("#v23-web-footer"));

    const hit = allBtns.find((b) => {
      const dt = (b.dataset.tab || b.dataset.view || "").toLowerCase();
      const tx = (b.textContent || "").trim().toLowerCase();
      return spec.match.some((m) => dt === m || tx === m || tx.endsWith(" " + m));
    });
    if (hit) hit.click();
    syncWebNavbarActiveState();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function clickNativeTopControl(kind) {
    const topbar = document.querySelector(".topbar, #topbar, header");
    if (kind === "pass") {
      const b = $("top-pay-btn") || (topbar && Array.from(topbar.querySelectorAll("button")).find((x) => /pass|pro/i.test(x.textContent || "")));
      if (b) b.click();
    } else if (kind === "font") {
      const b = $("font-btn") || (topbar && Array.from(topbar.querySelectorAll("button")).find((x) => (x.textContent || "").trim() === "Aa"));
      if (b) b.click();
    } else if (kind === "theme") {
      const b = $("theme-btn") || document.querySelector('[id*="theme"], [data-action="theme"]') || (topbar && Array.from(topbar.querySelectorAll("button")).find((x) => /🌙|☀️|🎨|theme/i.test(x.textContent || "")));
      if (b) b.click();
      else {
        const cur = document.documentElement.getAttribute("data-theme") || "light";
        document.documentElement.setAttribute("data-theme", cur === "light" ? "dark" : "light");
      }
    }
  }

  function detectCurrentRouteFromDom() {
    const vr = $("view-root");
    if (!vr) return _activeWebRoute;
    if (vr.querySelector("#prof-av-btn") || vr.querySelector(".p185-hero")) return "profile";
    if (vr.querySelector("#v20-pro-store-root")) return "store";
    if (vr.querySelector("#v20-pro-lib-root")) return "library";
    if (vr.querySelector("#cbt-v21-dash-root")) return "tests";
    const h1 = vr.querySelector("h1, h2, .page-title");
    const t = h1 ? (h1.textContent || "").toLowerCase() : "";
    if (t.includes("practice")) return "practice";
    if (t.includes("test")) return "tests";
    if (t.includes("store")) return "store";
    if (t.includes("library")) return "library";
    return "home";
  }

  function syncWebNavbarActiveState() {
    _activeWebRoute = detectCurrentRouteFromDom();
    document.querySelectorAll("[data-v23-nav]").forEach((b) => {
      b.classList.toggle("active", b.dataset.v23Nav === _activeWebRoute);
    });
  }

  function userAvatarInnerHtml(user) {
    const purl = user && user.photo_url ? String(user.photo_url).trim() : "";
    if (purl) return `<img src="${esc(purl)}" alt="" />`;
    const letter = ((user && user.first_name) || "S").trim().charAt(0).toUpperCase() || "S";
    return `<span>${esc(letter)}</span>`;
  }

  function mountWebsiteChrome() {
    if (!_webUser) return;

    // 1) Sticky Website Top Navbar
    let nav = $("v23-web-navbar");
    if (!nav) {
      nav = document.createElement("header");
      nav.id = "v23-web-navbar";
      document.body.insertBefore(nav, document.body.firstChild);
    }

    const brandImg = document.querySelector("aside img, .sidebar img, .brand img")?.getAttribute("src") || "";

    nav.innerHTML = `
      <div class="v23-nav-inner">
        <div class="v23-nav-brand" id="v23-brand-home">
          <div class="v23-nav-logo">${brandImg ? `<img src="${esc(brandImg)}" alt="" />` : "✨"}</div>
          <div>
            <div class="v23-nav-bname">✨ ELISHA ACADEMY</div>
            <div class="v23-nav-bsub v23-by-sig">✦ by 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴</div>
          </div>
        </div>

        <nav class="v23-nav-links" aria-label="Main navigation">
          ${WEB_NAV_ITEMS.map((it) => `
            <button type="button" class="v23-nav-link ${_activeWebRoute === it.key ? "active" : ""}" data-v23-nav="${it.key}">
              <span>${it.ico}</span><span>${it.label}</span>
            </button>`).join("")}
        </nav>

        <div class="v23-nav-right">
          <button type="button" class="v23-nav-pass-btn" id="v23-nb-pass">💎 Pass</button>
          <button type="button" class="v23-nav-ico-btn" id="v23-nb-font" title="Text Size">Aa</button>
          <button type="button" class="v23-nav-ico-btn" id="v23-nb-theme" title="Toggle Theme">🌓</button>
          <button type="button" class="v23-nav-user-pill" id="v23-nb-profile" title="Profile &amp; Change DP">
            <span class="v23-nav-uav" id="v23-nb-uav">${userAvatarInnerHtml(_webUser)}</span>
            <span class="v23-nav-uname">${esc(_webUser.first_name || "Scholar")}</span>
          </button>
          <button type="button" class="v23-web-logout-btn" id="v23-nb-logout">🚪 Logout</button>
        </div>
      </div>

      <div class="v23-mob-nav-strip">
        ${WEB_NAV_ITEMS.map((it) => `
          <button type="button" class="v23-nav-link ${_activeWebRoute === it.key ? "active" : ""}" data-v23-nav="${it.key}" style="padding:6px 12px;font-size:12px">
            <span>${it.ico}</span><span>${it.label}</span>
          </button>`).join("")}
      </div>`;

    $("v23-brand-home").onclick = () => clickNativeNav("home");
    $("v23-nb-pass").onclick = () => clickNativeTopControl("pass");
    $("v23-nb-font").onclick = () => clickNativeTopControl("font");
    $("v23-nb-theme").onclick = () => clickNativeTopControl("theme");
    $("v23-nb-profile").onclick = () => clickNativeNav("profile");
    $("v23-nb-logout").onclick = doWebLogout;
    nav.querySelectorAll("[data-v23-nav]").forEach((b) => {
      b.onclick = () => clickNativeNav(b.dataset.v23Nav);
    });

    // 2) Clean Website Footer
    if (!$("v23-web-footer")) {
      const ftr = document.createElement("footer");
      ftr.id = "v23-web-footer";
      ftr.innerHTML = `
        <div class="v23-ftr-inner">
          <div>
            <div class="bold small">✨ ELISHA ACADEMY <span class="v23-by-sig" style="margin-left:5px">✦ by 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴</span></div>
            <div class="muted xs" style="margin-top:2px">NTA Computer-Based Mock Tests, Chapter Practice &amp; Digital Study Library</div>
          </div>
          <div class="v23-ftr-links">
            ${WEB_NAV_ITEMS.map((it) => `<button type="button" data-v23-fnav="${it.key}">${it.label}</button>`).join("")}
          </div>
          <div class="muted xs">© 2026 ELISHA ACADEMY · All rights reserved</div>
        </div>`;
      document.body.appendChild(ftr);
      ftr.querySelectorAll("[data-v23-fnav]").forEach((b) => {
        b.onclick = () => clickNativeNav(b.dataset.v23Fnav);
      });
    }
  }

  // ============================================================================
  // PART D: MANUAL CUSTOM DP UPLOAD STUDIO (CLIENT-SIDE 384x384 CROP + SERVER SAVE)
  // ============================================================================
  function compressAndCropSquareImage(file, size = 384) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const img = new Image();
        img.onload = () => {
          const side = Math.min(img.width, img.height);
          const sx = Math.floor((img.width - side) / 2);
          const sy = Math.floor((img.height - side) / 2);
          const canvas = document.createElement("canvas");
          canvas.width = size;
          canvas.height = size;
          const ctx = canvas.getContext("2d");
          ctx.fillStyle = "#ffffff";
          ctx.fillRect(0, 0, size, size);
          ctx.drawImage(img, sx, sy, side, side, 0, 0, size, size);
          resolve(canvas.toDataURL("image/jpeg", 0.86));
        };
        img.onerror = () => reject(new Error("Could not decode image. Please select a JPG/PNG/WebP photo."));
        img.src = String(reader.result || "");
      };
      reader.onerror = () => reject(new Error("Failed to read photo file."));
      reader.readAsDataURL(file);
    });
  }

  function applyWebUserAvatarToPage() {
    if (!_webUser || !_webUser.photo_url) return;
    const url = _webUser.photo_url;
    const nbAv = $("v23-nb-uav");
    if (nbAv) nbAv.innerHTML = `<img src="${esc(url)}" alt="" />`;

    // Sync Profile Hero Ring (v18.5) & native Profile Avatar immediately!
    document.querySelectorAll(".p185-av-ring img, #prof-av-btn img").forEach((img) => {
      if (img.getAttribute("src") !== url) {
        img.setAttribute("src", url);
      }
    });
  }

  function enhanceProfilePictureStudioModal() {
    const m = $("modal-root");
    if (!m || m.classList.contains("hidden")) return;
    if (!m.textContent.includes("Profile Picture Studio")) return;

    // 1) Replace subtitle referencing Telegram
    const modalCard = m.querySelector(".modal-card") || m;
    Array.from(modalCard.querySelectorAll("div, p, span")).forEach((el) => {
      if (el.children.length === 0 && /original telegram photo/i.test(el.textContent || "")) {
        el.textContent = "Upload your own custom profile photo for free, or unlock any of the 10 exclusive avatars!";
      }
    });

    // 2) Upgrade the "Telegram DP" tile -> "My Uploaded DP" (clickable to upload!)
    Array.from(modalCard.querySelectorAll("div, button")).forEach((el) => {
      if (el.children.length === 0 && /^telegram dp$/i.test((el.textContent || "").trim())) {
        el.textContent = _webUser && _webUser.photo_url ? "My Custom DP" : "Upload Custom DP";
        const tile = el.closest(".card, button, [class*='av'], div[style]");
        if (tile && !tile.dataset.v23DpTileHooked) {
          tile.dataset.v23DpTileHooked = "1";
          if (_webUser && _webUser.photo_url) {
            const tileImg = tile.querySelector("img");
            if (tileImg) tileImg.src = _webUser.photo_url;
          }
          tile.addEventListener("click", (e) => {
            if (!(_webUser && _webUser.photo_url)) {
              e.stopPropagation();
              e.preventDefault();
              $("v23-dp-file-inp")?.click();
            }
          }, true);
        }
      }
    });

    // 3) Inject Manual DP Uploader Banner right inside Profile Picture Studio!
    if ($("v23-dp-uploader-box")) return;
    const hdr = modalCard.querySelector("h2, h3, .section-title, .row-between");
    const box = document.createElement("div");
    box.id = "v23-dp-uploader-box";
    box.className = "v23-dp-uploader";

    function drawUploader() {
      const activeSrc = _pendingDpDataUrl || (_webUser && _webUser.photo_url) || "";
      const initial = ((_webUser && _webUser.first_name) || "S").charAt(0).toUpperCase();
      box.innerHTML = `
        <input type="file" id="v23-dp-file-inp" accept="image/jpeg,image/png,image/webp,image/*" style="display:none" />
        <div class="v23-dp-left">
          <div class="v23-dp-preview">
            <div class="v23-dp-preview-inner">
              ${activeSrc ? `<img src="${esc(activeSrc)}" alt="" />` : `<span>${esc(initial)}</span>`}
            </div>
          </div>
          <div style="min-width:0">
            <div class="bold small">📷 Upload Custom Profile Photo (DP)</div>
            <div class="muted xs" style="margin-top:2px">
              ${_pendingDpDataUrl ? "Photo cropped &amp; ready! Tap Save DP to apply." : "Choose any photo from your gallery or device (Free · Auto Square Crop)"}
            </div>
          </div>
        </div>
        <div class="v23-dp-actions">
          <button type="button" class="v23-dp-btn pick" id="v23-dp-pick">📷 Choose Photo</button>
          ${_pendingDpDataUrl ? `<button type="button" class="v23-dp-btn save" id="v23-dp-save">✅ Save DP</button>` : ""}
          ${(_webUser && _webUser.photo_url && !_pendingDpDataUrl) ? `<button type="button" class="v23-dp-btn remove" id="v23-dp-rm">🗑️ Remove</button>` : ""}
        </div>`;

      const inp = $("v23-dp-file-inp");
      $("v23-dp-pick").onclick = () => inp?.click();
      inp.onchange = async () => {
        const f = inp.files && inp.files[0];
        inp.value = "";
        if (!f) return;
        try {
          _pendingDpDataUrl = await compressAndCropSquareImage(f, 384);
          drawUploader();
        } catch (err) {
          toast("❌ " + err.message);
        }
      };

      $("v23-dp-save")?.addEventListener("click", async () => {
        const btn = $("v23-dp-save");
        btn.disabled = true; btn.textContent = "⏳ Saving...";
        try {
          const res = await api("/api/web_auth/avatar", {
            method: "POST",
            body: { image_base64: _pendingDpDataUrl },
          });
          if (res && res.ok) {
            if (_webUser) _webUser.photo_url = res.photo_url;
            _pendingDpDataUrl = "";
            applyWebUserAvatarToPage();
            toast("✅ Profile DP updated!");
            drawUploader();
          }
        } catch (err) {
          toast("❌ " + err.message);
          btn.disabled = false; btn.textContent = "✅ Save DP";
        }
      });

      $("v23-dp-rm")?.addEventListener("click", async () => {
        try {
          await api("/api/web_auth/avatar", { method: "DELETE" });
          if (_webUser) _webUser.photo_url = "";
          _pendingDpDataUrl = "";
          const nbAv = $("v23-nb-uav");
          if (nbAv) nbAv.innerHTML = userAvatarInnerHtml(_webUser);
          toast("🗑️ Custom DP removed.");
          drawUploader();
        } catch (err) {
          toast("❌ " + err.message);
        }
      });
    }

    if (hdr && hdr.parentElement) {
      // Insert right after the header block
      const insertAfter = hdr.closest(".row-between") || hdr;
      insertAfter.insertAdjacentElement("afterend", box);
    } else {
      modalCard.prepend(box);
    }
    drawUploader();
  }

  // ============================================================================
  // PART E: ZERO "TELEGRAM" TEXT SANITIZER (STRICTLY WEBSITE BROWSER MODE!)
  // ============================================================================
  const TG_REPLACEMENTS = [
    [/\bOriginal Telegram Photo\b/gi, "Custom Profile Photo"],
    [/\bTelegram DP\b/gi, "Custom Photo"],
    [/\bTelegram ID\b/gi, "Scholar ID"],
    [/\bTelegram Mini App\b/gi, "ELISHA Web Portal"],
    [/\bMini App Practice\b/gi, "Web Practice"],
    [/\bMini App\b/gi, "Web Portal"],
    [/\bTelegram Stars\b/gi, "Academy Stars"],
    [/\bTelegram\b/gi, "Academy"],
  ];

  function sanitizeTelegramMentionsInNode(rootEl) {
    if (!rootEl) return;
    const walker = document.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT, null);
    let node;
    while ((node = walker.nextNode())) {
      const pTag = node.parentElement && node.parentElement.tagName;
      if (pTag === "SCRIPT" || pTag === "STYLE" || pTag === "INPUT" || pTag === "TEXTAREA") continue;
      const orig = node.nodeValue;
      if (!orig || (!/telegram/i.test(orig) && !/mini app/i.test(orig))) continue;
      let next = orig;
      for (let i = 0; i < TG_REPLACEMENTS.length; i++) {
        next = next.replace(TG_REPLACEMENTS[i][0], TG_REPLACEMENTS[i][1]);
      }
      if (next !== orig) node.nodeValue = next;
    }
  }

  function injectWebProfileAccountCard() {
    if (!_webUser) return;
    const vr = $("view-root");
    if (!vr || !vr.textContent.includes("Subject Mastery")) return;
    if ($("v23-prof-web-card")) return;

    const stack = vr.querySelector(":scope > .stack") || vr.firstElementChild;
    if (!stack) return;

    const card = document.createElement("div");
    card.id = "v23-prof-web-card";
    card.className = "card row-between";
    card.style.flexWrap = "wrap";
    card.style.gap = "10px";
    card.innerHTML = `
      <div>
        <div class="bold small">🌐 ELISHA Web Account (${_webUser.auth_provider === "google" ? "Google Sign-In" : "Standard Web Account"})</div>
        <div class="muted xs">${esc(_webUser.first_name)} · @${esc(_webUser.username)}${_webUser.email ? ` · ${esc(_webUser.email)}` : ""}</div>
      </div>
      <div class="row-wrap" style="gap:8px">
        <button type="button" class="btn btn-soft btn-sm" id="v23-prof-chg-dp">📷 Change DP</button>
        <button type="button" class="v23-web-logout-btn" id="v23-prof-logout">🚪 Sign Out</button>
      </div>`;
    stack.appendChild(card);

    $("v23-prof-chg-dp").onclick = () => {
      ($("p185-av-btn") || $("prof-av-btn"))?.click();
    };
    $("v23-prof-logout").onclick = doWebLogout;
  }

  let _rafScheduled = false;
  function onWebsiteDomTick() {
    if (_rafScheduled) return;
    _rafScheduled = true;
    requestAnimationFrame(() => {
      _rafScheduled = false;
      if (!_webUser) return;
      syncWebNavbarActiveState();
      applyWebUserAvatarToPage();
      injectWebProfileAccountCard();
      enhanceProfilePictureStudioModal();
      sanitizeTelegramMentionsInNode($("view-root"));
      sanitizeTelegramMentionsInNode($("modal-root"));
      sanitizeTelegramMentionsInNode($("overlay-root"));
    });
  }

  async function initBrowserAuth() {
    try {
      const [me, cfg] = await Promise.all([
        api("/api/web_auth/me").catch(() => ({ authenticated: false })),
        api("/api/web_auth/config").catch(() => ({ google_enabled: false, google_client_id: "" })),
      ]);
      _authConfig = cfg || { google_enabled: false, google_client_id: "" };

      if (me && me.authenticated && me.user) {
        _webUser = me.user;
        $("v23-web-auth-overlay")?.remove();
        mountWebsiteChrome();
        onWebsiteDomTick();

        let _v52ObsT = null; const _v52DebouncedTick = () => { if (_v52ObsT) return; _v52ObsT = setTimeout(() => { _v52ObsT = null; requestAnimationFrame(onWebsiteDomTick); }, 180); }; const obs = new MutationObserver(_v52DebouncedTick);
        if ($("view-root")) obs.observe($("view-root"), { childList: true, subtree: true });
        if ($("modal-root")) obs.observe($("modal-root"), { childList: true, subtree: true, attributes: true });
        if ($("overlay-root")) obs.observe($("overlay-root"), { childList: true, subtree: true, attributes: true });
      } else {
        _webUser = null;
        renderWebLoginOverlay();
      }
    } catch (_) {
      renderWebLoginOverlay();
    }
  }

  initBrowserAuth();
})();
