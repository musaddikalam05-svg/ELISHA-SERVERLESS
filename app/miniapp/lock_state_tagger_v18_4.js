/* ✨ELISHA ACADEMY v18.4 — Universal Unlocked/Locked Card Tagger (Practice, Mock Tests, Home, Store, Library, Avatars) */
(() => {
  "use strict";

  const LOCK_EMOJI = "🔒";

  function isExcludedContainer(el) {
    if (!el || !el.classList) return true;
    return (
      el.classList.contains("elisha-pass-banner") ||
      el.classList.contains("card-hero") ||
      el.classList.contains("ps-card") ||
      el.classList.contains("mistake-card") ||
      el.classList.contains("ra-card") ||
      el.classList.contains("q-card-big") ||
      el.id === "home-qotd-card" ||
      el.id === "prof-applock-card" ||
      el.id === "ov-bot-shortcuts-card"
    );
  }

  function hasLockSignal(el) {
    if (!el) return false;
    if (el.dataset.subLocked === "1" || el.dataset.chLocked === "1" || el.dataset.locked === "1") return true;
    if (el.querySelector(".elisha-lock-pill, .badge-lock, .lock-sq")) return true;
    // Check compact lock badges / action labels inside Mock Tests, Store, Library & Avatars
    const badges = el.querySelectorAll(".badge, .btn, .muted, .bold, span, div");
    for (let i = 0; i < badges.length; i++) {
      const node = badges[i];
      if (node.children.length > 1) continue;
      const t = (node.textContent || "").trim();
      if (!t || t.length > 48) continue;
      if (t.includes(LOCK_EMOJI) || /^Unlock to Start/i.test(t) || /^🔒\s*Practice Pass/i.test(t)) {
        return true;
      }
    }
    return false;
  }

  function tagViewLockStates() {
    const vr = document.getElementById("view-root");
    if (!vr) return;

    // Never touch Owner Studio or Ranks or Profile main cards
    const h1 = vr.querySelector("h1.page-title");
    const pageTitle = h1 ? (h1.textContent || "").trim().toLowerCase() : "";
    if (pageTitle.includes("owner") || pageTitle.includes("leaderboard") || pageTitle.includes("profile")) {
      return;
    }

    // 1) Practice Subject Cards
    vr.querySelectorAll(".elisha-sub-card").forEach((el) => {
      el.dataset.elishaLock = el.dataset.subLocked === "1" ? "locked" : "unlocked";
    });

    // 2) Practice Mode Cards (Mixed Subject, Hard High-Yield, Saved Bookmarks)
    vr.querySelectorAll(".mode-card").forEach((el) => {
      el.dataset.elishaLock = hasLockSignal(el) ? "locked" : "unlocked";
    });

    // 3) Home Jump-In Cards (Practice, Mock tests, Flash quiz, Mistakes, Library, AI Timetable)
    vr.querySelectorAll(".jump-card").forEach((el) => {
      el.dataset.elishaLock = hasLockSignal(el) ? "locked" : "unlocked";
    });

    // 4) Mock Tests Cards (All cards inside Mock tests view — e.g. Yakeen NEET 2.0, NRTS, RTS, Custom)
    if (pageTitle.includes("mock") || pageTitle.includes("test")) {
      vr.querySelectorAll(".card").forEach((el) => {
        if (isExcludedContainer(el)) return;
        // Skip wrapper/empty cards without test details
        const txt = el.textContent || "";
        if (!txt.includes("questions") && !txt.includes("marks") && !txt.includes("FREE") && !txt.includes(LOCK_EMOJI)) return;
        el.dataset.elishaLock = hasLockSignal(el) ? "locked" : "unlocked";
      });
    }

    // 5) Store & Library PDF Cards
    if (pageTitle.includes("store") || pageTitle.includes("library") || pageTitle.includes("book")) {
      vr.querySelectorAll(".card, .store-card, .lib-card").forEach((el) => {
        if (isExcludedContainer(el)) return;
        if (el.querySelector(".card")) return; // skip outer container cards
        const locked = hasLockSignal(el) || /Unlock\s*\(₹/i.test(el.textContent || "");
        el.dataset.elishaLock = locked ? "locked" : "unlocked";
      });
    }

    // 6) Overlay & Modal Items (Subject Chapters & Avatar Gallery)
    const ov = document.getElementById("overlay-root");
    if (ov && !ov.classList.contains("hidden")) {
      ov.querySelectorAll(".ch-row, .switch-row").forEach((el) => {
        if (el.dataset.chLocked === "1" || hasLockSignal(el)) {
          el.dataset.elishaLock = "locked";
        }
      });
    }
    const md = document.getElementById("modal-root");
    if (md && !md.classList.contains("hidden")) {
      md.querySelectorAll(".avatar-card, [data-av-id]").forEach((el) => {
        el.dataset.elishaLock = hasLockSignal(el) ? "locked" : "unlocked";
      });
    }
  }

  let rafPending = false;
  function scheduleTag() {
    if (rafPending) return;
    rafPending = true;
    requestAnimationFrame(() => {
      rafPending = false;
      tagViewLockStates();
    });
  }

  const obs = new MutationObserver(scheduleTag);
  const vr = document.getElementById("view-root");
  const ov = document.getElementById("overlay-root");
  const md = document.getElementById("modal-root");
  if (vr) obs.observe(vr, { childList: true, subtree: true });
  if (ov) obs.observe(ov, { childList: true, subtree: true, attributes: true });
  if (md) obs.observe(md, { childList: true, subtree: true, attributes: true });
  scheduleTag();
})();
