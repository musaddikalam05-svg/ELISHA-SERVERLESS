/* ✨ ELISHA ACADEMY v60.1 — Refined Selective Dual-FX Engine
   - Diagonal Glass Shimmer Sweep: ONLY on Highlight / Hero / Featured Cards & Primary CTA Buttons!
   - 60fps Cursor-Tracking Luminous Spotlight + Rim: Hover/tap on important interactive cards & key buttons ONLY!
   - Zero clutter on Owner Studio panels, tiny utility pills, sidebar items, or regular white content panels.
*/
(() => {
  "use strict";

  if (window.__ELISHA_UNIVERSAL_FX_V60__) return;
  window.__ELISHA_UNIVERSAL_FX_V60__ = true;

  // 1. HIGHLIGHT / FEATURED CARDS -> Get BOTH Diagonal Glass Shimmer Sweep + Cursor Spotlight!
  const SHIMMER_CARD_SEL = [
    ".pv56-home-launch",
    ".v29-store-hero",
    ".v53-spotlight",
    ".v53-pv-promo",
    ".v31-row-card.resume",
    "#pv57-continue-go",
    ".pass-hero-banner",
    ".plans-hero",
    ".elisha-pass-banner",
    ".ck-hero",
    ".res-hero",
    ".cbt-res-hero",
    ".v31-res-hero",
    ".v20-shelf-hero",
    ".ms-hero",
    ".mock-hero-card",
  ].join(",");

  // 2. PRIMARY / IMPORTANT CTA BUTTONS -> Get BOTH Diagonal Glass Shimmer Sweep + Cursor Specular Glow!
  const SHIMMER_BTN_SEL = [
    ".btn-primary",
    ".pv57-present-bar",
    ".v31-continue-btn",
    ".v28-start-btn",
    ".v28-continue-btn",
    ".v49-btn-primary",
    ".v52-btn-ultra",
    ".ck-stars-btn",
    ".elisha-pass-cta",
    ".elisha-plan-cta",
    ".plan-cta-btn",
    ".v58-pv-open-btn",
    ".v29-store-cta",
    ".v20-hero-btn",
    ".v22-btn-primary",
    ".v23-submit",
    ".laptop-go-btn",
    ".v31-sheet-btn-pri",
    "#pv57-fc-start",
    "#pv59-fc-flipbtn",
  ].join(",");

  // 3. IMPORTANT INTERACTIVE CARDS -> Hover-only Cursor Spotlight + Gentle Lift (100% CALM at rest, NO moving stripe!)
  const HOVER_CARD_SEL = [
    ".pv56-home-launch", ".v29-store-hero", ".v53-spotlight", ".v53-pv-promo",
    ".jump-card", ".v29-pastel-card", ".v29-custom-mix-tile", ".v26-math-card",
    ".v31-row-card", ".v31-subj-card", ".v31-rec-card", ".v31-ch-row",
    ".cbt-test-card", ".cbt-res-kpi", ".mock-kpi-glass",
    ".v20-book-card", ".book-card", ".store-card", ".test-card", ".plan-card", ".mode-card", ".prac-row-card",
    ".p185-hero", ".p185-kpi-box", ".p185-lj-card", ".v49-web-card",
    ".stat-box", ".sub-card", ".avatar-tile", ".theme-swatch", ".elisha-plan-tile",
    ".v53-test-card", ".v53-news-card", ".v53-syl-sub",
    ".pv57-bento-card", ".pv57-row-card", ".pv57-ch-row", ".pv57-kpi", ".pv57-fcard", ".pv59-trend-card",
    ".v51-font-card",
  ].join(",");

  // 4. KEY ACTION BUTTONS -> Hover-only Cursor Specular Highlight (NO idle shimmer!)
  const HOVER_BTN_SEL = [
    ".btn-primary", ".btn-soft", ".btn-accent",
    ".pv57-present-bar", ".pv57-util-btn", ".pv57-srs-btn", ".pv57-learn-btn", ".pv59-deck-play",
    ".v53-syl-btn", ".v58-syl-back", ".v58-pv-open-btn", ".v29-store-cta",
    ".v31-continue-btn", ".v31-back-pill", ".v31-opt-btn", ".opt-btn", ".nta-opt-row",
    ".v49-btn-primary", ".v49-btn-soft", ".v49-edit-pill",
    ".v28-start-btn", ".v28-continue-btn", ".v52-btn-ultra",
    ".ck-stars-btn", ".elisha-pass-cta", ".elisha-plan-cta", ".plan-cta-btn",
    ".nta-btn-green", ".nta-btn-blue", ".nta-btn-amber",
    ".v20-hero-btn", ".v22-btn-primary", ".v23-submit", ".laptop-go-btn",
  ].join(",");

  // Filled / colored gradient items (get crisp white glass sheen instead of blue tint)
  const FILL_SEL = [
    ".btn-primary", ".btn-accent", ".btn-danger",
    ".v29-store-hero", ".v53-spotlight", ".v53-pv-promo",
    ".pv57-present-bar", ".v31-continue-btn", ".v28-start-btn", ".v28-continue-btn",
    ".v49-btn-primary", ".v52-btn-ultra", ".v22-btn-primary",
    ".ck-stars-btn", ".elisha-pass-cta", ".elisha-plan-cta", ".plan-cta-btn",
    ".nta-btn-green", ".nta-btn-blue", ".nta-btn-amber", ".v31-sheet-btn-pri",
    ".v20-hero-btn", ".v23-submit", ".laptop-go-btn", ".pass-hero-banner", ".plans-hero", ".ck-hero", ".res-hero", ".cbt-res-hero", ".v31-res-hero", ".v20-shelf-hero",
  ].join(",");

  // Never touch these elements
  const EXCLUDE_SEL = [
    ".pv57-fc-face", ".pv57-fc-card", ".pv57-el",
    ".v28-switch", ".nta-pbtn", ".cbt-radio", ".v29-mdot",
    ".pv57-th-circle", ".pv57-th-edge", ".pv59-th-spd",
    ".nav-item", ".bnav-item", ".pill-btn", ".v53-bell-btn", ".fs-toggle-btn",
  ].join(",");

  let _shimmerIdx = 0;

  function isExcluded(el) {
    if (!el || el.nodeType !== 1) return true;
    if (el.matches(EXCLUDE_SEL)) return true;
    if (el.closest && el.closest("#pv57-theater")) return true;
    return false;
  }

  function tagShimmer(el, dur) {
    el.classList.add("fx60-shimmer");
    if (!el.dataset.fx60Shim) {
      el.dataset.fx60Shim = "1";
      const d = (_shimmerIdx++ % 4) * 1.15;
      el.style.setProperty("--fx-delay", `${d.toFixed(2)}s`);
      el.style.setProperty("--fx-dur", dur);
    }
  }

  function tagElements(root) {
    const scope = (root && root.querySelectorAll) ? root : document;

    // 1. Tag Highlight/Featured Cards (Shimmer + Hover Spotlight + Lift)
    scope.querySelectorAll(SHIMMER_CARD_SEL).forEach((el) => {
      if (isExcluded(el) || el.tagName === "BUTTON") return;
      el.classList.add("fx60-card", "fx60-lift");
      if (el.matches(FILL_SEL)) el.classList.add("fx60-fill");
      tagShimmer(el, "5.6s");
    });

    // 2. Tag Important Interactive Cards (Hover Spotlight + Lift ONLY — ZERO idle stripe!)
    scope.querySelectorAll(HOVER_CARD_SEL).forEach((el) => {
      if (isExcluded(el) || el.tagName === "BUTTON" || el.classList.contains("fx60-card")) return;
      el.classList.add("fx60-card");
      if (!el.matches(".pv57-fcard, .p185-hero")) el.classList.add("fx60-lift");
      if (el.matches(FILL_SEL)) el.classList.add("fx60-fill");
    });

    // 3. Tag Primary CTA Buttons (Shimmer + Hover Specular Glow)
    scope.querySelectorAll(SHIMMER_BTN_SEL).forEach((el) => {
      if (isExcluded(el)) return;
      el.classList.add("fx60-btn");
      if (el.matches(FILL_SEL)) el.classList.add("fx60-fill");
      // Skip shimmer on tiny owner-studio inline action buttons inside admin tables/rows
      const r = el.getBoundingClientRect ? el.getBoundingClientRect() : null;
      if (!r || r.width === 0 || r.width >= 96) {
        tagShimmer(el, "4.8s");
      }
    });

    // 4. Tag Key Action Buttons (Hover Specular Glow ONLY — ZERO idle stripe!)
    scope.querySelectorAll(HOVER_BTN_SEL).forEach((el) => {
      if (isExcluded(el) || el.classList.contains("fx60-btn")) return;
      el.classList.add("fx60-btn");
      if (el.matches(FILL_SEL)) el.classList.add("fx60-fill");
    });
  }

  // ============================================================================
  // 60FPS DUAL-TARGET CURSOR-TRACKING SPOTLIGHT ENGINE (Hover & Touch Only!)
  // ============================================================================
  let _litCard = null;
  let _litBtn = null;
  let _raf = 0;
  let _pt = null;
  let _touchTimer = 0;

  function setCoords(el, cx, cy) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) return;
    const x = `${(cx - r.left).toFixed(1)}px`;
    const y = `${(cy - r.top).toFixed(1)}px`;
    el.style.setProperty("--fx-x", x);
    el.style.setProperty("--fx-y", y);
    el.style.setProperty("--mx", x);
    el.style.setProperty("--my", y);
  }

  function clearLit() {
    if (_litCard) { _litCard.classList.remove("fx60-lit"); _litCard = null; }
    if (_litBtn) { _litBtn.classList.remove("fx60-lit"); _litBtn = null; }
  }

  function applyPointer() {
    _raf = 0;
    const pt = _pt;
    if (!pt || !pt.target || typeof pt.target.closest !== "function") return;

    const btn = pt.target.closest(".fx60-btn");
    const card = pt.target.closest(".fx60-card");

    if (_litBtn && _litBtn !== btn) _litBtn.classList.remove("fx60-lit");
    if (_litCard && _litCard !== card) _litCard.classList.remove("fx60-lit");

    _litBtn = btn;
    _litCard = card;

    if (btn && !btn.disabled) {
      setCoords(btn, pt.clientX, pt.clientY);
      btn.classList.add("fx60-lit");
    }
    if (card) {
      setCoords(card, pt.clientX, pt.clientY);
      card.classList.add("fx60-lit");
    }
  }

  document.addEventListener("pointermove", (ev) => {
    _pt = { target: ev.target, clientX: ev.clientX, clientY: ev.clientY };
    if (!_raf) _raf = requestAnimationFrame(applyPointer);
  }, { passive: true });

  document.addEventListener("pointerdown", (ev) => {
    _pt = { target: ev.target, clientX: ev.clientX, clientY: ev.clientY };
    applyPointer();
    if (ev.pointerType === "touch") {
      clearTimeout(_touchTimer);
      _touchTimer = setTimeout(clearLit, 380);
    }
  }, { passive: true });

  document.addEventListener("pointerleave", clearLit);
  window.addEventListener("blur", clearLit);

  function boot() {
    tagElements(document);
    setTimeout(() => tagElements(document), 450);
    setTimeout(() => tagElements(document), 1500);
    if (typeof MutationObserver !== "undefined") {
      let timer = 0;
      new MutationObserver(() => {
        if (timer) return;
        timer = setTimeout(() => { timer = 0; tagElements(document); }, 140);
      }).observe(document.body, { childList: true, subtree: true });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
