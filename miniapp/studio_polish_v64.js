/* ✨ ELISHA ACADEMY v64.0 — Global Silk-Matte SVG Icon & UI Refiner
   Replaces cartoon emojis across Topbar, Sidebar Footer, Home, Recent Activity & Profile with pure monochrome Lucide SVGs.
   Removes extra Sidebar "Share Link" button while keeping Topbar Link & Owner Studio Link intact.
*/
(() => {
  "use strict";

  if (window.__ELISHA_STUDIO_POLISH_V64__) return;
  window.__ELISHA_STUDIO_POLISH_V64__ = true;

  const $ = (id) => document.getElementById(id);

  const SVG = {
    link:    `<svg viewBox="0 0 24 24"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>`,
    crown:   `<svg viewBox="0 0 24 24"><path d="m2 4 3 12h14l3-12-6 7-4-7-4 7-6-7zm3 16h14"/></svg>`,
    sparkle: `<svg viewBox="0 0 24 24"><path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3L12 3Z"/></svg>`,
    palette: `<svg viewBox="0 0 24 24"><circle cx="13.5" cy="6.5" r=".5" fill="currentColor"/><circle cx="17.5" cy="10.5" r=".5" fill="currentColor"/><circle cx="8.5" cy="7.5" r=".5" fill="currentColor"/><circle cx="6.5" cy="12.5" r=".5" fill="currentColor"/><path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.926 0 1.648-.746 1.648-1.688 0-.437-.18-.835-.437-1.125-.29-.289-.438-.652-.438-1.125a1.64 1.64 0 0 1 1.668-1.668h1.996c3.051 0 5.555-2.503 5.555-5.554C21.965 6.012 17.461 2 12 2z"/></svg>`,
    zoom:    `<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>`,
    clock:   `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/></svg>`,
    book:    `<svg viewBox="0 0 24 24"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>`,
    zap:     `<svg viewBox="0 0 24 24"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>`,
    award:   `<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="6"/><path d="M15.477 12.89 17 22l-5-3-5 3 1.523-9.11"/></svg>`,
    shield:  `<svg viewBox="0 0 24 24"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>`,
    flame:   `<svg viewBox="0 0 24 24"><path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z"/></svg>`,
    target:  `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/></svg>`,
    trophy:  `<svg viewBox="0 0 24 24"><path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"/><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"/><path d="M4 22h16"/><path d="M18 2H6v7a6 6 0 0 0 12 0V2Z"/></svg>`,
    library: `<svg viewBox="0 0 24 24"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>`,
    edit:    `<svg viewBox="0 0 24 24"><path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/></svg>`,
    type:    `<svg viewBox="0 0 24 24"><polyline points="4 7 4 4 20 4 20 7"/><line x1="9" y1="20" x2="15" y2="20"/><line x1="12" y1="4" x2="12" y2="20"/></svg>`,
    globe:   `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>`,
    check:   `<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>`,
    lock:    `<svg viewBox="0 0 24 24"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>`,
    arrowR:  `<svg viewBox="0 0 24 24"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>`,
    shuffle: `<svg viewBox="0 0 24 24"><polyline points="16 3 21 3 21 8"/><line x1="4" y1="20" x2="21" y2="3"/><polyline points="21 16 21 21 16 21"/><line x1="15" y1="15" x2="21" y2="21"/><line x1="4" y1="4" x2="9" y2="9"/></svg>`,
  };
  const ico = (k, cls = "") => `<span class="v64-ico ${cls}">${SVG[k] || SVG.sparkle}</span>`;

  function polishTopbarAndSidebar() {
    // 1. Remove extra Sidebar "Share Link" button cleanly
    const extraSideLink = $("side-owner-link-btn");
    if (extraSideLink && extraSideLink.parentNode) extraSideLink.remove();

    // 2. Topbar Link button -> crisp SVG + label
    const topLink = $("top-owner-link-btn");
    if (topLink && !topLink.dataset.v64) {
      topLink.dataset.v64 = "1";
      topLink.removeAttribute("style");
      topLink.innerHTML = `${ico("link", "v64-ico-sm")}<span>Link</span>`;
    }

    // 3. Topbar PRO / Pass button -> crisp SVG + label (preserve live text PRO vs Pass)
    const topPay = $("top-pay-btn");
    if (topPay && !topPay.querySelector(".v64-ico")) {
      const txt = (topPay.textContent || "").replace(/[^\w\s+]/g, "").trim() || "Pass";
      topPay.innerHTML = `${ico("sparkle", "v64-ico-sm")}<span>${txt}</span>`;
    }

    // 4. Topbar Owner Studio pill (mobile)
    const topOwn = $("top-owner-btn");
    if (topOwn && !topOwn.querySelector(".v64-ico")) {
      topOwn.innerHTML = `${ico("crown", "v64-ico-sm")}<span>Studio</span>`;
    }

    // 5. Topbar Theme button -> crisp Lucide Palette SVG
    const topTheme = $("top-theme-btn");
    if (topTheme && !topTheme.querySelector(".v64-ico")) {
      topTheme.innerHTML = ico("palette");
    }

    // 6. Topbar Points pill -> crisp Lucide Sparkle SVG
    const ptsPill = document.querySelector(".topbar-right .points-pill");
    if (ptsPill && !ptsPill.dataset.v64) {
      const firstSpan = ptsPill.querySelector("span:first-child");
      if (firstSpan && firstSpan.id !== "top-points") {
        ptsPill.dataset.v64 = "1";
        firstSpan.className = "v64-ico v64-ico-sm";
        firstSpan.innerHTML = SVG.sparkle;
      }
    }

    // 7. Sidebar footer Themes & Zoom -> crisp Lucide SVGs
    const sTheme = $("side-theme-btn");
    if (sTheme && !sTheme.querySelector(".v64-ico")) {
      sTheme.innerHTML = `${ico("palette", "v64-ico-sm")}<span>Themes</span>`;
    }
    const sZoom = $("side-zoom-btn");
    if (sZoom && !sZoom.querySelector(".v64-ico")) {
      sZoom.innerHTML = `${ico("zoom", "v64-ico-sm")}<span>Zoom</span>`;
    }
  }

  function polishHomeView() {
    const vr = $("view-root");
    if (!vr || !vr.querySelector(".grid-home")) return;

    // 1. Continue practice & AI Planner buttons (clean SVGs, zero emojis)
    const contBtn = $("home-continue-btn");
    if (contBtn && !contBtn.querySelector(".v64-ico")) {
      contBtn.innerHTML = `<span>Continue Practice</span>${ico("arrowR", "v64-ico-sm")}`;
    }
    const planBtn = $("home-ai-plan-btn");
    if (planBtn && !planBtn.querySelector(".v64-ico")) {
      planBtn.innerHTML = `${ico("clock", "v64-ico-sm")}<span>AI Planner &amp; Timer</span>`;
    }

    // 2. Replace medal & sparkle emojis on Level Card with clean Lucide Award / Shield SVGs
    vr.querySelectorAll(".grid-home .card").forEach((card) => {
      if (card.dataset.v64Lvl) return;
      if (card.textContent.includes("Level ") && card.querySelector(".pbar")) {
        card.dataset.v64Lvl = "1";
        const bigEmoji = card.querySelector('span[style*="24px"]');
        if (bigEmoji) {
          bigEmoji.removeAttribute("style");
          bigEmoji.className = "v64-lvl-badge";
          bigEmoji.innerHTML = ico("award", "v64-ico-lg");
        }
        card.querySelectorAll(".muted.xs, span").forEach((el) => {
          if (el.children.length === 0 && el.textContent) {
            let t = el.textContent;
            if (/[\u{1F300}-\u{1FAFF}\u2728\u26A1]/u.test(t)) {
              const cleaned = t.replace(/[\u{1F300}-\u{1FAFF}\u2728\u26A1\uFE0F]/gu, "").replace(/\s+/g, " ").trim();
              if (cleaned.includes("Scholar Pass Active")) {
                el.innerHTML = `<span style="display:inline-flex;align-items:center;gap:4px;color:#059669;font-weight:700">${ico("shield", "v64-ico-sm")}<span>${cleaned}</span></span>`;
              } else {
                el.textContent = cleaned;
              }
            }
          }
        });
      }
    });

    // 3. Replace Lock emoji on Flash Quiz jump card with crisp Lock SVG
    vr.querySelectorAll(".jump-card .lock-sq").forEach((el) => {
      if (!el.querySelector(".v64-ico")) el.innerHTML = ico("lock", "v64-ico-sm");
    });

    // 4. Polish Recent Activity Card (zero emojis, crisp SVGs!)
    const raCard = $("home-recent-activity-card");
    if (raCard) {
      const hdr = raCard.querySelector(".row-between .bold");
      if (hdr && !hdr.querySelector(".v64-ico")) {
        hdr.style.display = "inline-flex";
        hdr.style.alignItems = "center";
        hdr.style.gap = "7px";
        hdr.innerHTML = `${ico("clock")}<span>Recent Activity</span>`;
      }
      raCard.querySelectorAll(".ra-tab-btn").forEach((tb) => {
        if (tb.querySelector(".v64-ico")) return;
        const tab = tb.dataset.ratab;
        const cleanTxt = (tb.textContent || "").replace(/[\u{1F300}-\u{1FAFF}\u26A1\uFE0F]/gu, "").trim();
        tb.innerHTML = `${ico(tab === "practice" ? "book" : "zap", "v64-ico-sm")}<span>${cleanTxt}</span>`;
      });
      // Strip leading emojis from session titles (`🔥 Mixed All Hard`, `🔀 All-Subjects Mix`) & show clean SVG icon!
      raCard.querySelectorAll(".ra-sess-ch").forEach((chEl) => {
        if (chEl.dataset.v64) return;
        chEl.dataset.v64 = "1";
        const raw = chEl.textContent || "";
        const isHard = raw.includes("🔥") || /hard/i.test(raw);
        const isMix = raw.includes("🔀") || /mix/i.test(raw);
        const clean = raw.replace(/[\u{1F300}-\u{1FAFF}\u26A1\uFE0F]/gu, "").trim();
        const iconName = isHard ? "flame" : (isMix ? "shuffle" : "book");
        const iconCol = isHard ? "#ef4444" : (isMix ? "#8b5cf6" : "#2563eb");
        chEl.innerHTML = `<span style="color:${iconCol};display:inline-flex">${ico(iconName, "v64-ico-sm")}</span><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${clean}</span>`;
      });
    }
  }

  function polishProfileView() {
    const vr = $("view-root");
    if (!vr) return;
    const hero = vr.querySelector(".p185-hero");
    if (!hero) return;

    // 1. Level pill (remove medal emoji -> crisp Award SVG)
    const lvlPill = hero.querySelector(".p185-lvl-pill");
    if (lvlPill && !lvlPill.querySelector(".v64-ico")) {
      const clean = (lvlPill.textContent || "").replace(/[\u{1F300}-\u{1FAFF}\u26A1\uFE0F]/gu, "").trim();
      lvlPill.innerHTML = `${ico("award", "v64-ico-sm")}<span>${clean}</span>`;
    }

    // 2. Owner / Pass pill (remove crown/sparkle emoji -> crisp Crown/Shield SVG)
    const passPill = hero.querySelector(".p185-pass-pill");
    if (passPill && !passPill.querySelector(".v64-ico")) {
      const raw = passPill.textContent || "";
      const clean = raw.replace(/[\u{1F300}-\u{1FAFF}\u2728\uFE0F]/gu, "").trim();
      passPill.innerHTML = `${ico(raw.includes("Owner") ? "crown" : "shield", "v64-ico-sm")}<span>${clean}</span>`;
    }

    // 3. Edit Profile & 100 Fonts pills
    const editBtn = hero.querySelector(".v49-edit-pill");
    if (editBtn && !editBtn.querySelector(".v64-ico")) {
      const clean = (editBtn.textContent || "").replace(/[\u{1F300}-\u{1FAFF}\u270F\uFE0F]/gu, "").trim() || "Edit profile";
      editBtn.innerHTML = `${ico("edit", "v64-ico-sm")}<span>${clean}</span>`;
    }
    const fontBtn = hero.querySelector(".v51-font-pill");
    if (fontBtn && !fontBtn.querySelector(".v64-ico")) {
      const clean = (fontBtn.textContent || "").replace(/[\u{1F300}-\u{1FAFF}\uFE0F]/gu, "").trim() || "100 Fonts";
      fontBtn.innerHTML = `${ico("type", "v64-ico-sm")}<span>${clean}</span>`;
    }

    // 4. Right crown coin button
    const coinBtn = hero.querySelector(".p185-coin-btn");
    if (coinBtn && !coinBtn.querySelector(".v64-ico")) {
      coinBtn.innerHTML = ico((coinBtn.textContent || "").includes("👑") ? "crown" : "sparkle", "v64-ico-lg");
    }

    // 5. 4 KPI Boxes -> crisp monochrome Lucide SVGs in soft tinted rounded boxes + fix `of 0` bug!
    const kpiIcons = ["flame", "target", "trophy", "library"];
    hero.querySelectorAll(".p185-kpi-box").forEach((box, idx) => {
      const icoEl = box.querySelector(".p185-kpi-ico");
      if (icoEl && !icoEl.querySelector(".v64-ico")) {
        icoEl.classList.add(`v64-pkpi-${(idx % 4) + 1}`);
        icoEl.innerHTML = ico(kpiIcons[idx % 4], "v64-ico-lg");
      }
      const subEl = box.querySelector(".p185-kpi-sub");
      if (subEl && subEl.textContent.trim() === "of 0") {
        subEl.textContent = "Leaderboard";
      }
    });

    // 6. Website Login card (remove ✅, 🌐, 🔗 emojis -> crisp SVGs!)
    const webCard = vr.querySelector(".v49-web-card");
    if (webCard) {
      const linked = webCard.querySelector(".v49-linked-pill");
      if (linked && !linked.querySelector(".v64-ico")) {
        const clean = (linked.textContent || "").replace(/[\u{1F300}-\u{1FAFF}\u2705\uFE0F]/gu, "").trim();
        linked.innerHTML = `${ico("check", "v64-ico-sm")}<span>${clean}</span>`;
      }
      webCard.querySelectorAll("button").forEach((btn) => {
        if (btn.querySelector(".v64-ico")) return;
        const txt = btn.textContent || "";
        if (txt.includes("Open Website")) {
          btn.innerHTML = `${ico("globe", "v64-ico-sm")}<span>Open Website</span>`;
        } else if (txt.includes("Link Code")) {
          const clean = txt.replace(/[\u{1F300}-\u{1FAFF}\uFE0F]/gu, "").trim();
          btn.innerHTML = `${ico("link", "v64-ico-sm")}<span>${clean}</span>`;
        }
      });
    }
  }

  function runAll() {
    polishTopbarAndSidebar();
    polishHomeView();
    polishProfileView();
  }

  function boot() {
    runAll();
    setTimeout(runAll, 500);
    setTimeout(runAll, 1600);
    if (typeof MutationObserver !== "undefined") {
      let t = 0;
      new MutationObserver(() => {
        if (t) return;
        t = setTimeout(() => { t = 0; runAll(); }, 130);
      }).observe(document.body, { childList: true, subtree: true });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
