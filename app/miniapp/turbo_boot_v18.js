/* ✨ELISHA ACADEMY v18.0 — Single-Flight Bootstrap Deduplicator + Instant Cache + Lazy PDF.js */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const CACHE_KEY = "elisha_boot_swr_v18";
  let _inflightBoot = null;
  let _lastBoot = null;
  let _lastBootTs = 0;

  function _authHeaders() {
    const h = { "Content-Type": "application/json" };
    if (tg && tg.initData) {
      h["X-Telegram-Init-Data"] = tg.initData;
    } else {
      const qs = new URLSearchParams(window.location.search);
      if (qs.get("dev_uid")) h["X-Dev-User-Id"] = qs.get("dev_uid");
      if (qs.get("owner_key")) h["X-Owner-Key"] = qs.get("owner_key");
    }
    return h;
  }

  // Deduplicates concurrent /api/bootstrap calls from app.js, owner_link.js, applock_v15.js into 1 SINGLE request!
  window.__ELISHA_GET_BOOT__ = function (force = false) {
    const now = Date.now();
    if (!force && _lastBoot && (now - _lastBootTs) < 4000) {
      return Promise.resolve(_lastBoot);
    }
    if (!force && _inflightBoot) {
      return _inflightBoot;
    }
    _inflightBoot = fetch("/api/bootstrap", { method: "GET", headers: _authHeaders() })
      .then(async (res) => {
        const txt = await res.text();
        let data = {};
        try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
        if (!res.ok) throw new Error(data.error || `Error (${res.status})`);
        _lastBoot = data;
        _lastBootTs = Date.now();
        try {
          // Persist lightweight snapshot for instant SWR startup next time!
          localStorage.setItem(CACHE_KEY, JSON.stringify({ ts: _lastBootTs, data }));
        } catch (_) {}
        return data;
      })
      .finally(() => {
        _inflightBoot = null;
      });
    return _inflightBoot;
  };

  window.__ELISHA_GET_CACHED_BOOT__ = function () {
    try {
      const raw = localStorage.getItem(CACHE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!parsed || !parsed.data || !parsed.data.user) return null;
      // Expire local snapshot after 12 hours or if user switched Telegram account
      if (Date.now() - (parsed.ts || 0) > 12 * 3600 * 1000) return null;
      const tgUid = tg && tg.initDataUnsafe && tg.initDataUnsafe.user ? tg.initDataUnsafe.user.id : null;
      if (tgUid && Number(parsed.data.user.user_id) !== Number(tgUid)) return null;
      return parsed.data;
    } catch (_) {
      return null;
    }
  };

  // Start fetching /api/bootstrap IMMEDIATELY in parallel while the rest of bundle.js parses!
  window.__ELISHA_GET_BOOT__(false).catch(() => {});

  // Lazy-load pdf.min.js ONLY when the user opens a PDF in Library (saves ~350KB on startup!)
  let _pdfPromise = null;
  window.__ELISHA_ENSURE_PDFJS__ = function () {
    if (window.pdfjsLib) return Promise.resolve(window.pdfjsLib);
    if (_pdfPromise) return _pdfPromise;
    const sources = [
      {
        lib: "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js",
        worker: "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js",
      },
      {
        lib: "https://cdn.jsdelivr.net/npm/pdfjs-dist@3.11.174/build/pdf.min.js",
        worker: "https://cdn.jsdelivr.net/npm/pdfjs-dist@3.11.174/build/pdf.worker.min.js",
      },
    ];
    _pdfPromise = new Promise((resolve, reject) => {
      let idx = 0;
      function tryNext() {
        if (idx >= sources.length) {
          _pdfPromise = null;
          reject(new Error("Could not load PDF engine. Check internet."));
          return;
        }
        const cur = sources[idx++];
        const sc = document.createElement("script");
        sc.src = cur.lib;
        sc.async = true;
        sc.onload = () => {
          if (window.pdfjsLib) {
            window.__ELISHA_PDF_WORKER__ = cur.worker;
            window.pdfjsLib.GlobalWorkerOptions.workerSrc = cur.worker;
            resolve(window.pdfjsLib);
          } else {
            tryNext();
          }
        };
        sc.onerror = () => tryNext();
        document.head.appendChild(sc);
      }
      tryNext();
    });
    return _pdfPromise;
  };
})();
