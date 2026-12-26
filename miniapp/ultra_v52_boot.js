/* ✨ ELISHA ACADEMY v52.0 ULTRA EDITION — Persistent Auth Token & Fast Boot Layer */
(() => {
  "use strict";

  window.__ELISHA_V52_ACTIVE__ = true;

  const TOKEN_KEY = "elisha_web_token_v52";
  const USER_CACHE_KEY = "elisha_web_user_v52";
  const LAST_IDENT_KEY = "elisha_web_last_ident_v52";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const isTelegramMiniApp = !!(tg && tg.initData && String(tg.initData).length > 10);

  function getSavedToken() {
    try {
      return String(localStorage.getItem(TOKEN_KEY) || "").trim();
    } catch (_) {
      return "";
    }
  }

  function saveToken(tok) {
    try {
      const clean = String(tok || "").trim();
      if (clean) localStorage.setItem(TOKEN_KEY, clean);
    } catch (_) {}
  }

  function clearToken() {
    try {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(USER_CACHE_KEY);
    } catch (_) {}
  }

  function saveCachedUser(user) {
    try {
      if (user && typeof user === "object") {
        localStorage.setItem(USER_CACHE_KEY, JSON.stringify(user));
        const ident = user.username || user.email || "";
        if (ident) localStorage.setItem(LAST_IDENT_KEY, String(ident));
      }
    } catch (_) {}
  }

  window.__ELISHA_V52_AUTH__ = {
    isTelegramMiniApp,
    TOKEN_KEY,
    USER_CACHE_KEY,
    LAST_IDENT_KEY,
    getToken: getSavedToken,
    setToken: saveToken,
    clearToken,
    saveUser: saveCachedUser,
  };

  if (isTelegramMiniApp) return;

  // Immediately patch window.fetch BEFORE app.js boots so EVERY /api/ call carries X-Elisha-Web-Token!
  const origFetch = window.fetch.bind(window);
  window.fetch = async function elishaUltraFetch(input, init) {
    let urlStr = "";
    try {
      urlStr = typeof input === "string" ? input : (input && input.url) || "";
    } catch (_) {}

    const isSameOriginApi =
      urlStr.startsWith("/api/") ||
      urlStr.startsWith(window.location.origin + "/api/");

    if (isSameOriginApi) {
      const nextInit = Object.assign({}, init || {});
      if (!nextInit.credentials) nextInit.credentials = "same-origin";

      const tok = getSavedToken();
      if (tok) {
        if (nextInit.headers instanceof Headers) {
          if (!nextInit.headers.has("X-Elisha-Web-Token")) {
            nextInit.headers.set("X-Elisha-Web-Token", tok);
          }
        } else {
          const hdrs = Object.assign({}, nextInit.headers || {});
          if (!hdrs["X-Elisha-Web-Token"] && !hdrs["x-elisha-web-token"]) {
            hdrs["X-Elisha-Web-Token"] = tok;
          }
          nextInit.headers = hdrs;
        }
      }

      const resp = await origFetch(input, nextInit);

      // Auto-sync token on auth endpoints (zero repeated logins!)
      if (
        urlStr.includes("/api/web_auth/") ||
        urlStr.includes("/api/v49/gmail/")
      ) {
        if (urlStr.includes("/api/web_auth/logout") && resp.ok) {
          clearToken();
        } else if (resp.ok) {
          try {
            const clone = resp.clone();
            clone.json().then((data) => {
              if (!data || typeof data !== "object") return;
              if (data.token) saveToken(data.token);
              if (data.user) saveCachedUser(data.user);
              if (urlStr.includes("/api/web_auth/me") && data.authenticated === false) {
                clearToken();
              }
            }).catch(() => {});
          } catch (_) {}
        }
      }

      return resp;
    }

    return origFetch(input, init);
  };
})();
