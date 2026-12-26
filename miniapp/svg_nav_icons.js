/* ELISHA Academy Pro v9.0 — Crisp Lucide-Style SVG Navigation Icons + ✨ELISHA ACADEMY Branding */
(() => {
  "use strict";

  const ICONS = {
    home: `<svg viewBox="0 0 24 24"><path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>`,
    practice: `<svg viewBox="0 0 24 24"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>`,
    tests: `<svg viewBox="0 0 24 24"><path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"/><rect x="9" y="3" width="6" height="4" rx="1"/><path d="m9 14 2 2 4-4"/></svg>`,
    store: `<svg viewBox="0 0 24 24"><path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4Z"/><path d="M3 6h18"/><path d="M16 10a4 4 0 0 1-8 0"/></svg>`,
    library: `<svg viewBox="0 0 24 24"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>`,
    ranks: `<svg viewBox="0 0 24 24"><path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"/><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"/><path d="M4 22h16"/><path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22"/><path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22"/><path d="M18 2H6v7a6 6 0 0 0 12 0V2Z"/></svg>`,
    profile: `<svg viewBox="0 0 24 24"><path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`,
    owner: `<svg viewBox="0 0 24 24"><path d="m2 4 3 12h14l3-12-6 7-4-7-4 7-6-7zm3 16h14"/></svg>`,
    share: `<svg viewBox="0 0 24 24"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>`,
  };

  function applyCleanIcons() {
    document.querySelectorAll("#side-nav .nav-item").forEach((btn) => {
      const tab = btn.dataset.tab || (btn.id === "side-owner-link-btn" ? "share" : "");
      const icoEl = btn.querySelector(".nav-ico");
      if (icoEl && ICONS[tab] && !icoEl.dataset.svgApplied) {
        icoEl.innerHTML = ICONS[tab];
        icoEl.dataset.svgApplied = "1";
      }
    });

    document.querySelectorAll("#bottom-nav .bnav-item").forEach((btn) => {
      const tab = btn.dataset.tab || "";
      const span = btn.querySelector("span");
      if (span && ICONS[tab] && !span.dataset.svgApplied) {
        span.className = "bnav-ico";
        span.innerHTML = ICONS[tab];
        span.dataset.svgApplied = "1";
      }
    });

    const bt = document.getElementById("brand-title");
    if (bt && bt.textContent.trim() === "ELISHA Academy") {
      bt.textContent = "✨ELISHA ACADEMY";
    }
  }

  applyCleanIcons();
  const obs = new MutationObserver(applyCleanIcons);
  obs.observe(document.body, { childList: true, subtree: true });
})();
