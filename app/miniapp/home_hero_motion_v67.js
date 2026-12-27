/* ✨ ELISHA ACADEMY v67.0 — Big Glossy 3D Floating-Orb Hero Banner Carousel on Home */
(() => {
  "use strict";

  if (window.__ELISHA_HOME_HERO_V67__) return;
  window.__ELISHA_HOME_HERO_V67__ = true;

  const $ = (id) => document.getElementById(id);

  const SLIDES = [
    {
      kicker: "SAVE UP TO 25%",
      title: "Practice Pass",
      sub: "Every practice set, quiz card and mock test. Longer the plan, more the benefits.",
      cta: "Get the pass",
      action: "pass",
    },
    {
      kicker: "NEW",
      title: "New in the Store",
      sub: "Fresh NCERT books, high-yield notes & study bundles",
      cta: "Browse Store",
      action: "store",
    },
    {
      kicker: "1,000+ NCERT CARDS",
      title: "ELISHA Prep Vault",
      sub: "Class 11–12 formulas, high-yield notes, flashcards, named reactions & 20 reference tables.",
      cta: "Open Prep Vault",
      action: "vault",
    },
  ];

  const ARROW_SVG = `<svg viewBox="0 0 24 24"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>`;

  let _idx = 0;
  let _timer = null;
  let _paused = false;
  let _touchX = 0;

  function triggerAction(act) {
    if (act === "pass") {
      const btn = $("top-pay-btn");
      if (btn) btn.click();
      return;
    }
    if (act === "store") {
      const st = document.querySelector('#side-nav .nav-item[data-tab="store"], #bottom-nav .bnav-item[data-tab="store"]');
      if (st) st.click();
      return;
    }
    if (act === "vault") {
      const pv = document.querySelector('#side-nav .nav-item[data-tab="vault"], #side-vault-btn, [data-pv-open]');
      if (pv) { pv.click(); return; }
      if (typeof window.__ELISHA_OPEN_PREP_VAULT__ === "function") window.__ELISHA_OPEN_PREP_VAULT__("hub");
    }
  }

  function paintSlide(card) {
    if (!card) return;
    const s = SLIDES[_idx % SLIDES.length];
    card.setAttribute("data-slide", String(_idx % SLIDES.length));
    card.innerHTML = `
      <span class="h67-orb h67-orb-1" aria-hidden="true"></span>
      <span class="h67-orb h67-orb-2" aria-hidden="true"></span>
      <span class="h67-orb h67-orb-3" aria-hidden="true"></span>
      <div class="h67-content">
        <span class="h67-kicker">${s.kicker}</span>
        <div class="h67-title" role="heading" aria-level="2">${s.title}</div>
        <div class="h67-sub">${s.sub}</div>
        <button type="button" class="h67-cta" id="h67-cta-btn">
          <span>${s.cta}</span>
          <span class="h67-cta-ico">${ARROW_SVG}</span>
        </button>
      </div>
      <div class="h67-dots" role="tablist" aria-label="Featured highlights">
        ${SLIDES.map((_, i) => `<button type="button" class="h67-dot ${i === _idx ? "active" : ""}" data-h67-dot="${i}" aria-label="Slide ${i + 1}"></button>`).join("")}
      </div>
    `;

    card.querySelector("#h67-cta-btn")?.addEventListener("click", (e) => {
      e.stopPropagation();
      triggerAction(s.action);
    });
    card.querySelectorAll("[data-h67-dot]").forEach((dot) => {
      dot.onclick = (e) => {
        e.stopPropagation();
        _idx = Number(dot.getAttribute("data-h67-dot") || 0);
        paintSlide(card);
        resetTimer();
      };
    });
  }

  function resetTimer() {
    if (_timer) clearInterval(_timer);
    _timer = setInterval(() => {
      if (_paused) return;
      const card = $("h67-hero-carousel");
      if (!card || !document.body.contains(card)) return;
      _idx = (_idx + 1) % SLIDES.length;
      paintSlide(card);
    }, 5200);
  }


  const STAR_SVG = `<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2L14.4 9.6L22 12L14.4 14.4L12 22L9.6 14.4L2 12L9.6 9.6Z"/></svg>`;
  const WAVE_SVG_1 = `<svg class="h67-goal-wave w1" viewBox="0 0 600 90" preserveAspectRatio="none" aria-hidden="true"><path d="M0,45 C120,10 220,85 360,42 C460,12 540,68 600,36 L600,90 L0,90 Z" fill="#ffffff"/></svg>`;
  const WAVE_SVG_2 = `<svg class="h67-goal-wave w2" viewBox="0 0 600 90" preserveAspectRatio="none" aria-hidden="true"><path d="M0,58 C140,86 260,18 410,54 C500,76 555,28 600,48 L600,90 L0,90 Z" fill="#a5f3fc"/></svg>`;

  function enhanceGoalAndCleanHome(vr) {
    // 1. Remove redundant legacy blue Study Store card on Home (Store is already Hero Slide 2!)
    const oldStore = $("v29-home-store-hero");
    if (oldStore && oldStore.parentNode) oldStore.parentNode.removeChild(oldStore);

    // 2. Inject moving Aurora Waves + Shimmer Beam + Geometric Star Glints into Today's Goal card (NO balls!)
    const goalCard = vr.querySelector(".grid-home .card-hero");
    if (goalCard && !goalCard.querySelector(".h67-goal-fx")) {
      const fx = document.createElement("div");
      fx.className = "h67-goal-fx";
      fx.setAttribute("aria-hidden", "true");
      fx.innerHTML = `
        <div class="h67-goal-beam"></div>
        ${WAVE_SVG_1}
        ${WAVE_SVG_2}
        <span class="h67-goal-star s1">${STAR_SVG}</span>
        <span class="h67-goal-star s2">${STAR_SVG}</span>
        <span class="h67-goal-star s3">${STAR_SVG}</span>
      `;
      goalCard.insertBefore(fx, goalCard.firstChild);
    }
  }

  function mountHeroIfHome() {
    const vr = $("view-root");
    if (!vr) return;
    const grid = vr.querySelector(".grid-home");
    if (!grid || vr.querySelector("#v31-unified-practice-root")) return;
    enhanceGoalAndCleanHome(vr);
    if ($("h67-hero-carousel")) return;

    const leftCol = grid.children[0];
    if (!leftCol) return;

    const card = document.createElement("section");
    card.id = "h67-hero-carousel";
    card.className = "h67-hero";
    card.addEventListener("mouseenter", () => { _paused = true; });
    card.addEventListener("mouseleave", () => { _paused = false; });
    card.addEventListener("touchstart", (e) => {
      _paused = true;
      _touchX = (e.touches && e.touches[0]) ? e.touches[0].clientX : 0;
    }, { passive: true });
    card.addEventListener("touchend", (e) => {
      _paused = false;
      const endX = (e.changedTouches && e.changedTouches[0]) ? e.changedTouches[0].clientX : _touchX;
      const dx = endX - _touchX;
      if (Math.abs(dx) > 40) {
        _idx = dx < 0 ? (_idx + 1) % SLIDES.length : (_idx - 1 + SLIDES.length) % SLIDES.length;
        paintSlide(card);
        resetTimer();
      }
    }, { passive: true });

    leftCol.insertBefore(card, leftCol.firstChild);
    paintSlide(card);
    resetTimer();
  }

  function boot() {
    mountHeroIfHome();
    setTimeout(mountHeroIfHome, 550);
    if (typeof MutationObserver !== "undefined") {
      let t = 0;
      new MutationObserver(() => {
        if (t) return;
        t = setTimeout(() => { t = 0; mountHeroIfHome(); }, 140);
      }).observe(document.body, { childList: true, subtree: true });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
