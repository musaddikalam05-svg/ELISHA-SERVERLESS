/* ELISHA Academy Pro v58.0 — Bulletproof Top-Right Full Screen / Half Screen Toggle (Never Clips Off-Screen!) */
(function () {
  if (window.__ELISHA_FS_V39__) return;
  window.__ELISHA_FS_V39__ = true;

  const STYLE_ID = "elisha-fs-v39-style";
  if (!document.getElementById(STYLE_ID)) {
    const st = document.createElement("style");
    st.id = STYLE_ID;
    st.textContent = `
      .topbar {
        overflow: visible !important;
      }
      .topbar-left {
        min-width: 0;
        flex: 1 1 auto;
        overflow: hidden;
      }
      .topbar-right {
        display: flex !important;
        align-items: center !important;
        justify-content: flex-end !important;
        gap: 6px !important;
        flex-shrink: 0 !important;
        flex-wrap: nowrap !important;
        max-width: calc(100vw - 92px);
      }
      .fs-toggle-btn {
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        width: 34px !important;
        min-width: 34px !important;
        height: 34px !important;
        padding: 0 !important;
        flex-shrink: 0 !important;
        order: 99 !important;
        visibility: visible !important;
        opacity: 1 !important;
        transition: transform 0.16s ease, background 0.2s ease, border-color 0.2s ease;
      }
      .fs-toggle-btn:active { transform: scale(0.92); }
      .fs-toggle-btn svg {
        width: 16px;
        height: 16px;
        stroke: currentColor;
        fill: none;
        stroke-width: 2.1;
        stroke-linecap: round;
        stroke-linejoin: round;
      }
      .fs-toggle-btn.is-full {
        background: rgba(99, 102, 241, 0.22) !important;
        border-color: rgba(129, 140, 248, 0.65) !important;
      }
      /* Keep Fullscreen + Bell ALWAYS visible on narrow / half-screen Telegram viewports! */
      @media (max-width: 640px) {
        .topbar { padding: 8px 10px !important; gap: 6px !important; }
        .topbar-left { gap: 8px !important; }
        .topbar-left .avatar-sm { width: 34px !important; height: 34px !important; font-size: 13px !important; }
        .topbar-left .greet-sub { display: none !important; }
        .topbar-left .greet-name { max-width: 82px !important; font-size: 13.5px !important; }
        .topbar-right { gap: 4px !important; max-width: calc(100vw - 88px); }
        .topbar-right .pill-btn { padding: 6px 8px !important; font-size: 11.5px !important; }
        .topbar-right .points-pill { padding: 6px 8px !important; font-size: 11.5px !important; }
        #top-zoom-btn { display: none !important; }
      }
      @media (max-width: 440px) {
        .topbar-left .greet-name { max-width: 60px !important; font-size: 12.5px !important; }
        #top-theme-btn { padding: 6px 7px !important; }
      }
      html.tg-is-fullscreen .topbar,
      html.tg-is-fullscreen .overlay-header,
      html.tg-is-fullscreen .pp-topbar {
        padding-top: calc(var(--elisha-fs-top, 0px) + 10px) !important;
      }
    `;
    document.head.appendChild(st);
  }

  const ICON_EXPAND =
    '<svg viewBox="0 0 24 24" aria-hidden="true">' +
    '<polyline points="15 3 21 3 21 9"></polyline>' +
    '<polyline points="9 21 3 21 3 15"></polyline>' +
    '<line x1="21" y1="3" x2="14" y2="10"></line>' +
    '<line x1="3" y1="21" x2="10" y2="14"></line>' +
    '</svg>';

  const ICON_COMPRESS =
    '<svg viewBox="0 0 24 24" aria-hidden="true">' +
    '<polyline points="4 14 10 14 10 20"></polyline>' +
    '<polyline points="20 10 14 10 14 4"></polyline>' +
    '<line x1="14" y1="10" x2="21" y2="3"></line>' +
    '<line x1="3" y1="21" x2="10" y2="14"></line>' +
    '</svg>';

  function getTg() {
    return window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  }

  function isDocFull() {
    return Boolean(document.fullscreenElement || document.webkitFullscreenElement);
  }

  function isFullActive() {
    const tg = getTg();
    return Boolean((tg && tg.isFullscreen) || isDocFull());
  }

  function applySafeArea() {
    const tg = getTg();
    const tgFull = Boolean(tg && tg.isFullscreen);
    document.documentElement.classList.toggle("tg-is-fullscreen", tgFull);
    if (!tgFull) {
      document.documentElement.style.setProperty("--elisha-fs-top", "0px");
      return;
    }
    const saTop = Number(tg.safeAreaInset && tg.safeAreaInset.top) || 0;
    const csaTop = Number(tg.contentSafeAreaInset && tg.contentSafeAreaInset.top) || 0;
    const platform = String(tg.platform || "").toLowerCase();
    const isMobile = platform === "android" || platform === "ios";
    const totalTop = saTop + csaTop > 0 ? saTop + csaTop : (isMobile ? 46 : 0);
    document.documentElement.style.setProperty("--elisha-fs-top", totalTop + "px");
  }

  function ensureBtn() {
    let btn = document.getElementById("top-fs-btn");
    const rightBar = document.querySelector(".topbar-right");
    if (!btn && rightBar) {
      btn = document.createElement("button");
      btn.id = "top-fs-btn";
      btn.className = "pill-btn fs-toggle-btn";
      btn.type = "button";
      rightBar.appendChild(btn);
    } else if (btn && rightBar && btn.parentNode !== rightBar) {
      rightBar.appendChild(btn);
    }
    if (btn && !btn.dataset.fsBound) {
      btn.dataset.fsBound = "1";
      btn.addEventListener("click", toggleScreenMode);
    }
    return btn;
  }

  function syncBtn() {
    applySafeArea();
    const btn = ensureBtn();
    if (!btn) return;
    btn.classList.remove("hidden");
    btn.style.display = "inline-flex";
    const full = isFullActive();
    btn.classList.toggle("is-full", full);
    btn.innerHTML = full ? ICON_COMPRESS : ICON_EXPAND;
    btn.title = full ? "Half / Normal Screen" : "Full Screen";
    btn.setAttribute("aria-label", full ? "Exit Full Screen" : "Enter Full Screen");
  }

  function toggleScreenMode() {
    const tg = getTg();
    try {
      if (tg && tg.HapticFeedback && typeof tg.HapticFeedback.impactOccurred === "function") {
        tg.HapticFeedback.impactOccurred("light");
      }
    } catch (_) {}

    if (isFullActive()) {
      if (tg && tg.isFullscreen && typeof tg.exitFullscreen === "function") {
        try { tg.exitFullscreen(); } catch (_) {}
      } else if (document.fullscreenElement && document.exitFullscreen) {
        document.exitFullscreen().catch(() => {});
      } else if (document.webkitFullscreenElement && document.webkitExitFullscreen) {
        try { document.webkitExitFullscreen(); } catch (_) {}
      }
      setTimeout(syncBtn, 120);
      setTimeout(syncBtn, 420);
      return;
    }

    if (tg && typeof tg.requestFullscreen === "function") {
      try { tg.requestFullscreen(); } catch (_) {
        try { if (typeof tg.expand === "function") tg.expand(); } catch (__) {}
      }
    } else if (tg && typeof tg.expand === "function" && !tg.isExpanded) {
      try { tg.expand(); } catch (_) {}
    } else if (document.documentElement.requestFullscreen) {
      document.documentElement.requestFullscreen().catch(() => {});
    } else if (document.documentElement.webkitRequestFullscreen) {
      try { document.documentElement.webkitRequestFullscreen(); } catch (_) {}
    }
    setTimeout(syncBtn, 120);
    setTimeout(syncBtn, 420);
  }

  function init() {
    ensureBtn();
    const tg = getTg();
    if (tg && typeof tg.onEvent === "function") {
      tg.onEvent("fullscreenChanged", syncBtn);
      tg.onEvent("safeAreaChanged", syncBtn);
      tg.onEvent("contentSafeAreaChanged", syncBtn);
      tg.onEvent("viewportChanged", syncBtn);
      tg.onEvent("fullscreenFailed", () => {
        try { if (typeof tg.expand === "function") tg.expand(); } catch (_) {}
        syncBtn();
      });
    }
    window.addEventListener("resize", syncBtn, { passive: true });
    document.addEventListener("fullscreenchange", syncBtn);
    document.addEventListener("webkitfullscreenchange", syncBtn);
    if (typeof MutationObserver !== "undefined") {
      let t = null;
      new MutationObserver(() => {
        if (t) return;
        t = setTimeout(() => { t = null; syncBtn(); }, 250);
      }).observe(document.body, { childList: true });
    }
    syncBtn();
    setTimeout(syncBtn, 700);
    setTimeout(syncBtn, 1800);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
