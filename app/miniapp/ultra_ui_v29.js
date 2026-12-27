/* ✨ELISHA ACADEMY v29.1 — Silk Matte Studio Finishing, Pastel Subject Cards, 2-Col Mock Tests, Matte Confirm Dialogs, Font Studio & DM PDF Fix */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const isTelegramMiniApp = !!(tg && tg.initData && String(tg.initData).length > 10);
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  // Default to ultra-clean Plus Jakarta Sans (reference editorial look) unless user picks another in Font Studio
  const savedFont = localStorage.getItem("elisha_v29_font") || "jakarta";
  document.documentElement.setAttribute("data-v29-font", savedFont);

  function haptic(type = "light") {
    try { if (tg && tg.HapticFeedback) tg.HapticFeedback.impactOccurred(type); } catch (_) {}
  }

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

  function clickSidebarRoute(target) {
    const low = String(target || "").toLowerCase();
    const btns = Array.from(document.querySelectorAll("aside button, .sidebar button, #v23-web-navbar button, .nav-item, [data-tab], [data-view]"));
    const hit = btns.find((b) => {
      const t = (b.textContent || "").trim().toLowerCase();
      const dt = (b.dataset.tab || b.dataset.view || b.dataset.v23Nav || "").toLowerCase();
      return dt === low || t === low || t.endsWith(" " + low);
    });
    if (hit) hit.click();
  }

  // ============================================================================
  // 1) CLEAN MATTE CONFIRMATION DIALOG (← Back | ✕ Cancel | ✓ Yes, Confirm)
  // ============================================================================
  function openMatteConfirm(opts = {}) {
    return new Promise((resolve) => {
      haptic("light");
      $("v29-confirm-backdrop")?.remove();
      const tone = opts.tone || "confirm";
      const icon = opts.icon || (tone === "danger" ? "⚠️" : (tone === "success" ? "✅" : "✨"));
      const bd = document.createElement("div");
      bd.id = "v29-confirm-backdrop";
      bd.innerHTML = `
        <div class="v29-dialog-card" role="dialog" aria-modal="true">
          <div class="v29-dialog-orb ${esc(tone)}">${icon}</div>
          <h3 class="v29-dialog-title">${esc(opts.title || "Confirm Action")}</h3>
          <p class="v29-dialog-msg">${esc(opts.message || "Are you sure you want to continue?")}</p>
          <div class="v29-dialog-actions">
            ${opts.showBack !== false ? `<button type="button" class="v29-sph-btn back" id="v29-dlg-back">← Back</button>` : ""}
            <button type="button" class="v29-sph-btn cancel" id="v29-dlg-cancel">${esc(opts.cancelLabel || "✕ Cancel")}</button>
            <button type="button" class="v29-sph-btn ${esc(tone)}" id="v29-dlg-yes">${esc(opts.yesLabel || "✓ Yes, Confirm")}</button>
          </div>
        </div>`;

      function done(v) { bd.remove(); resolve(v); }
      bd.onclick = (e) => { if (e.target === bd) done(false); };
      document.body.appendChild(bd);
      $("v29-dlg-back")?.addEventListener("click", () => done(false));
      $("v29-dlg-cancel").onclick = () => done(false);
      $("v29-dlg-yes").onclick = () => { haptic("medium"); done(true); };
    });
  }
  window.__ELISHA_CONFIRM__ = openMatteConfirm;

  // Intercept Practice Exit, Finish & Logout with Clean Matte Dialog
  document.addEventListener("click", (e) => {
    const t = e.target && e.target.closest ? e.target.closest("button") : null;
    if (!t || t.dataset.v29BypassConfirm === "1") return;

    if (t.id === "v28-run-x") {
      e.preventDefault(); e.stopImmediatePropagation();
      openMatteConfirm({
        icon: "⏸️", tone: "danger",
        title: "Exit Practice Session?",
        message: "Aap abhi practice session me hain. Kya aap bahar nikalna chahte hain?",
        yesLabel: "✓ Yes, Exit", cancelLabel: "✕ Cancel", showBack: true,
      }).then((ok) => {
        if (ok && $("v28-practice-portal")) {
          $("v28-practice-portal").classList.add("hidden");
          $("v28-practice-portal").innerHTML = "";
        }
      });
      return;
    }

    if (t.id === "v28-run-fin") {
      e.preventDefault(); e.stopImmediatePropagation();
      openMatteConfirm({
        icon: "🏁", tone: "confirm",
        title: "Finish & Submit Practice?",
        message: "Submit karne ke baad aapko score, accuracy aur detailed PDF report mil jayegi.",
        yesLabel: "✓ Yes, Confirm", cancelLabel: "✕ Cancel", showBack: true,
      }).then((ok) => {
        if (ok) { t.dataset.v29BypassConfirm = "1"; t.click(); delete t.dataset.v29BypassConfirm; }
      });
      return;
    }

    if (t.id === "v23-nb-logout" || t.id === "v23-prof-logout") {
      e.preventDefault(); e.stopImmediatePropagation();
      openMatteConfirm({
        icon: "🚪", tone: "danger",
        title: "Sign Out?",
        message: "Aap kabhi bhi apna username ya Google Sign-In se dobara login kar sakte hain.",
        yesLabel: "✓ Yes, Logout", cancelLabel: "✕ Cancel", showBack: true,
      }).then((ok) => {
        if (ok) { t.dataset.v29BypassConfirm = "1"; t.click(); delete t.dataset.v29BypassConfirm; }
      });
    }
  }, true);

  // ============================================================================
  // 2) FONT STUDIO MODAL (Tap "Aa")
  // ============================================================================
  function openFontStudioModal() {
    haptic("light");
    $("v29-confirm-backdrop")?.remove();
    const fonts = [
      { id: "jakarta", name: "Jakarta Clean",  sample: "Crisp Studio Default", css: "'Plus Jakarta Sans', sans-serif" },
      { id: "outfit",  name: "Outfit Modern",  sample: "Geometric & Bold",     css: "'Outfit', sans-serif" },
      { id: "poppins", name: "Poppins Soft",   sample: "Friendly Rounded",     css: "'Poppins', sans-serif" },
      { id: "space",   name: "Space Tech",     sample: "Sharp & Futuristic",   css: "'Space Grotesk', sans-serif" },
    ];
    const bd = document.createElement("div");
    bd.id = "v29-confirm-backdrop";
    bd.onclick = (e) => { if (e.target === bd) bd.remove(); };
    document.body.appendChild(bd);

    function draw() {
      const selF = document.documentElement.getAttribute("data-v29-font") || "jakarta";
      const selS = Number(localStorage.getItem("elisha_v29_fscale") || "100");
      bd.innerHTML = `
        <div class="v29-dialog-card" style="max-width:430px">
          <div class="v29-dialog-orb">Aa</div>
          <h3 class="v29-dialog-title">Typography &amp; Text Size</h3>
          <p class="v29-dialog-msg">Pick your preferred clean font family across the app.</p>
          <div class="v29-font-grid">
            ${fonts.map((f) => `
              <button type="button" class="v29-font-tile ${selF === f.id ? "active" : ""}" data-v29-f="${f.id}">
                <span style="font-family:${f.css};font-size:14.5px;font-weight:800">${esc(f.name)}</span>
                <span style="font-family:${f.css};font-size:11.5px;opacity:0.72">${esc(f.sample)}</span>
              </button>`).join("")}
          </div>
          <div style="width:100%;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 12px;border-radius:14px;background:var(--card-2);border:1px solid var(--border)">
            <span class="xs bold muted">TEXT SIZE</span>
            <div style="display:flex;gap:6px">
              ${[92, 100, 108, 116].map((sz, i) => `
                <button type="button" class="v28-mpill ${selS === sz ? "active" : ""}" data-v29-sz="${sz}">${["S", "M", "L", "XL"][i]}</button>`).join("")}
            </div>
          </div>
          <div class="v29-dialog-actions">
            <button type="button" class="v29-sph-btn cancel" id="v29-fs-cancel">✕ Cancel</button>
            <button type="button" class="v29-sph-btn confirm" id="v29-fs-done">✓ Apply</button>
          </div>
        </div>`;
      bd.querySelectorAll("[data-v29-f]").forEach((b) => {
        b.onclick = () => {
          document.documentElement.setAttribute("data-v29-font", b.dataset.v29F);
          localStorage.setItem("elisha_v29_font", b.dataset.v29F);
          draw();
        };
      });
      bd.querySelectorAll("[data-v29-sz]").forEach((b) => {
        b.onclick = () => {
          const v = Number(b.dataset.v29Sz);
          localStorage.setItem("elisha_v29_fscale", String(v));
          document.documentElement.style.fontSize = `${v}%`;
          draw();
        };
      });
      $("v29-fs-cancel").onclick = () => bd.remove();
      $("v29-fs-done").onclick = () => { toast("✨ Font style saved!"); bd.remove(); };
    }
    draw();
  }

  const initScale = Number(localStorage.getItem("elisha_v29_fscale") || "100");
  if (initScale >= 88 && initScale <= 120 && initScale !== 100) {
    document.documentElement.style.fontSize = `${initScale}%`;
  }

  document.addEventListener("click", (e) => {
    const b = e.target && e.target.closest ? e.target.closest("button") : null;
    if (!b) return;
    const txt = (b.textContent || "").trim();
    if (b.id === "v23-nb-font" || b.id === "font-btn" || (txt === "Aa" && !b.closest("#v29-confirm-backdrop"))) {
      e.preventDefault(); e.stopImmediatePropagation();
      openFontStudioModal();
    }
  }, true);

  // ============================================================================
  // 3) HOME, PRACTICE & MOCK TEST REFERENCE-EXACT VISUAL FINISHING
  // ============================================================================
  function polishHomeScreen(vr) {
    if (!vr || !vr.textContent.includes("Today's goal")) return;
    // Polish Today's Goal card with subtle top-right ambient pastel wash
    const goalCard = Array.from(vr.querySelectorAll(".card")).find((c) => (c.textContent || "").includes("Today's goal"));
    if (goalCard && !goalCard.classList.contains("v29-goal-polish")) {
      goalCard.classList.add("v29-goal-polish");
    }

    // Add clean Study Store showcase card right above Today's goal (matches 54771.jpg!)
    // ELISHA_SKIP_DUPLICATE_STORE_CARD_V67_2: Store is already featured in the Hero Carousel!
    if (false && goalCard && goalCard.parentElement && !$("v29-home-store-hero")) {
      const hero = document.createElement("div");
      hero.id = "v29-home-store-hero";
      hero.className = "v29-store-hero";
      hero.innerHTML = `
        <div class="v29-store-hero-left">
          <div class="v29-store-ico-sq">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2L3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z"/><line x1="3" y1="6" x2="21" y2="6"/><path d="M16 10a4 4 0 0 1-8 0"/></svg>
          </div>
          <div>
            <span class="v29-store-pill-tag">NEW · STORE</span>
            <div style="font-size:21px;font-weight:800;line-height:1.18;margin-top:4px;letter-spacing:-0.3px">Study Store</div>
            <div style="font-size:12.5px;opacity:0.86;margin-top:2px">Books, notes &amp; bundles</div>
            <button type="button" class="v29-store-cta">
              <span>Browse the Store</span>
              <span class="v29-store-cta-dot">→</span>
            </button>
          </div>
        </div>
        <svg class="v29-store-books-svg" width="94" height="78" viewBox="0 0 94 78" fill="none" aria-hidden="true">
          <rect x="6" y="18" width="22" height="54" rx="5" fill="#ffffff" transform="rotate(-6 6 18)"/>
          <rect x="34" y="6" width="24" height="66" rx="5" fill="#ffffff"/>
          <rect x="64" y="22" width="22" height="50" rx="5" fill="#ffffff" transform="rotate(7 64 22)"/>
        </svg>`;
      hero.onclick = () => clickSidebarRoute("store");
      goalCard.parentElement.insertBefore(hero, goalCard);
    }
  }

  function polishPracticeSubjectCards(vr) {
    if (vr && vr.querySelector("#v31-unified-practice-root")) return;
    if (!vr || vr.textContent.includes("Owner Command Studio")) return;
    const h = vr.querySelector("h1, h2, .page-title");
    if (!h || !(h.textContent || "").trim().toLowerCase().startsWith("practice")) return;

    // Apply subtle top-left pastel corner washes to all subject cards (matching 54772.jpg & 54773.jpg!)
    let subjectGrid = null;
    Array.from(vr.querySelectorAll(".card, .subj-card, .subject-card, div")).forEach((el) => {
      if (el.id === "v29-custom-mix-tile" || el.querySelector(".card, .subj-card")) return;
      const t = (el.textContent || "").trim();
      if (t.length < 8 || t.length > 180) return;
      if (!/\b(question|chapter|accuracy|not started)\b/i.test(t)) return;

      let pCls = "";
      if (/\bphysics\b/i.test(t)) pCls = "p-phy";
      else if (/\bchemistry\b/i.test(t)) pCls = "p-chem";
      else if (/\bbotany\b/i.test(t)) pCls = "p-bot";
      else if (/\bzoology\b/i.test(t)) pCls = "p-zoo";
      else if (/\bmathematics\b/i.test(t)) pCls = "p-math";
      if (!pCls) return;

      el.classList.add("v29-pastel-card", pCls);
      if (el.parentElement) subjectGrid = el.parentElement;
    });

    // Place sleek "Custom mix" pastel card cleanly inside the subject grid (just like 54773.jpg!)
    if (subjectGrid && !$("v29-custom-mix-tile")) {
      const tile = document.createElement("div");
      tile.id = "v29-custom-mix-tile";
      tile.className = "v29-custom-mix-tile v29-pastel-card p-mix";
      tile.innerHTML = `
        <div class="v29-tile-ico">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>
        </div>
        <div>
          <div class="v26-math-title">Custom mix</div>
          <div class="v26-math-meta">Chapters from any subject</div>
        </div>
        <div class="xs muted" style="font-weight:700">10–200 Qs · Timer</div>`;
      tile.onclick = () => {
        if (typeof window.__ELISHA_OPEN_PRACTICE_MIX__ === "function") {
          window.__ELISHA_OPEN_PRACTICE_MIX__(null, false);
        } else {
          $("v28-build-mix-card")?.click();
        }
      };
      subjectGrid.appendChild(tile);

      // Hide bulky top banner so layout stays clean like 54773.jpg
      const oldBanner = $("v28-build-mix-card");
      if (oldBanner) oldBanner.classList.add("v29-hidden-by-tile");
    }
  }

  function polishMockTestCards(vr) {
    if (!vr) return;
    vr.querySelectorAll(".cbt-test-card").forEach((card) => {
      if (card.querySelector(".v29-mock-dots")) return;
      const metaRow = card.querySelector(".cbt-meta-row");
      if (!metaRow) return;
      const isJee = /\b(jee|math)/i.test(card.textContent || "");
      const dots = document.createElement("div");
      dots.className = "v29-mock-dots";
      dots.innerHTML = isJee
        ? `<span class="v29-mdot phy">Physics</span><span class="v29-mdot chem">Chem</span><span class="v29-mdot math">Maths</span>`
        : `<span class="v29-mdot phy">Physics</span><span class="v29-mdot chem">Chem</span><span class="v29-mdot bot">Botany</span><span class="v29-mdot zoo">Zoology</span>`;
      metaRow.insertAdjacentElement("afterend", dots);
    });
  }

  // ============================================================================
  // 4) MODAL BACK/CANCEL + PRACTICE RESULT DM PDF PANEL (ZERO BROKEN FEATURES!)
  // ============================================================================
  function injectModalBackCancelFooter() {
    const m = $("modal-root");
    if (!m || m.classList.contains("hidden")) return;
    const mc = m.querySelector(".modal-card");
    if (!mc || mc.querySelector(".v29-modal-nav-footer")) return;
    const hasCancelOrBack = Array.from(mc.querySelectorAll("button")).some((b) => /\bcancel\b|\bback\b|\bclose\b/i.test(b.textContent || ""));
    if (hasCancelOrBack) return;

    const bar = document.createElement("div");
    bar.className = "v29-modal-nav-footer";
    bar.innerHTML = `
      <button type="button" class="v29-sph-btn back" id="v29-m-back" style="padding:8px 14px;font-size:12.5px">← Back</button>
      <button type="button" class="v29-sph-btn cancel" id="v29-m-cancel" style="padding:8px 14px;font-size:12.5px">✕ Cancel</button>`;
    mc.appendChild(bar);
    const closeFn = () => { m.classList.add("hidden"); m.innerHTML = ""; };
    $("v29-m-back").onclick = closeFn;
    $("v29-m-cancel").onclick = closeFn;
  }

  function injectConfigModalBackCancel() {
    const cfg = document.querySelector("#v28-config-backdrop .v28-cfg-card");
    if (!cfg || cfg.querySelector("#v29-cfg-actions-row")) return;
    const startBtn = $("v28-cfg-start");
    if (!startBtn) return;

    const row = document.createElement("div");
    row.id = "v29-cfg-actions-row";
    row.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:-4px";
    row.innerHTML = `
      <button type="button" class="v29-sph-btn back" id="v29-cfg-back" style="flex:1">← Back</button>
      <button type="button" class="v29-sph-btn cancel" id="v29-cfg-cancel" style="flex:1">✕ Cancel</button>`;
    startBtn.insertAdjacentElement("afterend", row);
    $("v29-cfg-back").onclick = () => $("v28-config-backdrop")?.remove();
    $("v29-cfg-cancel").onclick = () => { $("v28-config-backdrop")?.remove(); $("v28-practice-portal")?.classList.add("hidden"); };
  }

  function scrapeReviewItemsFromContainer(rootEl) {
    const items = [];
    const cards = Array.from(rootEl.querySelectorAll(".v28-q-card, .rev-card, .review-card, .card")).filter((c) => {
      const t = c.textContent || "";
      return /your answer|correct answer/i.test(t) && t.length > 20 && !c.querySelector(".v28-q-card");
    });
    cards.forEach((c, idx) => {
      const lines = (c.innerText || "").split("\n").map((x) => x.trim()).filter(Boolean);
      const header = lines[0] || `Q${idx + 1}`;
      let subj = "Practice", ch = "";
      const parts = header.split("·").map((x) => x.trim());
      if (parts.length >= 2) subj = parts[1];
      if (parts.length >= 3) ch = parts[2];
      const yourLn = lines.find((l) => /^your answer:/i.test(l)) || "";
      const corLn = lines.find((l) => /^correct answer:/i.test(l)) || "";
      const expLn = lines.find((l) => /^explanation:/i.test(l)) || "";
      const statusLn = lines.find((l) => /^(right|wrong|skipped|correct|incorrect)$/i.test(l)) || "skipped";
      const qText = lines.find((l) => l !== header && l !== yourLn && l !== corLn && l !== expLn && l !== statusLn && l.length > 8) || header;
      items.push({
        subject: subj, chapter: ch, text: qText, options: [],
        selected_label: yourLn.replace(/^your answer:\s*/i, "") || "Skipped",
        correct_label: corLn.replace(/^correct answer:\s*/i, "") || "",
        explanation: expLn.replace(/^explanation:\s*/i, "") || "",
        status: statusLn.toLowerCase(),
      });
    });
    return items;
  }

  function injectPdfDmPanelIntoResult(rootEl, panelId) {
    if (!rootEl || $(panelId)) return;
    const fullTxt = rootEl.textContent || "";
    if (!/review answers/i.test(fullTxt)) return;
    const targetCard =
      rootEl.querySelector("#v28-retry-missed, #v28-prac-more")?.closest(".v28-q-card") ||
      Array.from(rootEl.querySelectorAll("button")).find((b) => /retry|practice more|back to home/i.test(b.textContent || ""))?.parentElement;
    if (!targetCard) return;

    const panel = document.createElement("div");
    panel.id = panelId;
    panel.className = "v29-pdf-dm-panel";
    panel.innerHTML = `
      <div class="row-between" style="flex-wrap:wrap;gap:6px">
        <div class="bold small">📄 Detailed Solutions PDF (DM + Download)</div>
        <span class="badge badge-pass" style="font-size:10px">READY</span>
      </div>
      <div class="v29-pdf-btn-row">
        <button type="button" class="v29-sph-btn success" id="${panelId}-dm" style="flex:1;min-width:170px">
          ${isTelegramMiniApp ? "📨 Send PDF to Telegram DM" : "📄 Generate Detailed PDF"}
        </button>
        <a id="${panelId}-dl" class="v29-sph-btn primary" style="display:none;text-decoration:none;flex:1;min-width:150px" target="_blank" download>
          ⬇️ Download PDF
        </a>
      </div>
      <div class="xs muted" id="${panelId}-st">
        ${isTelegramMiniApp ? "Clean formatted multi-page PDF directly to your Telegram DM." : "Tap to generate &amp; download your formatted A4 solutions PDF."}
      </div>`;
    targetCard.insertAdjacentElement("afterend", panel);

    const dmBtn = $(`${panelId}-dm`);
    const dlLink = $(`${panelId}-dl`);
    const stEl = $(`${panelId}-st`);

    dmBtn.onclick = async () => {
      haptic("medium");
      dmBtn.disabled = true;
      const origTxt = dmBtn.textContent;
      dmBtn.textContent = "⏳ Building PDF...";
      try {
        const items = scrapeReviewItemsFromContainer(rootEl);
        if (!items.length) throw new Error("No questions found to export.");
        const cor = items.filter((x) => x.status === "right" || x.status === "correct").length;
        const wrg = items.filter((x) => x.status === "wrong" || x.status === "incorrect").length;
        const skp = Math.max(0, items.length - cor - wrg);
        const att = cor + wrg;
        const acc = att > 0 ? Math.round((cor / att) * 1000) / 10 : 0;
        const mTime = fullTxt.match(/\b(\d{1,2}:\d{2}(?::\d{2})?)\b/);
        const titleEl = rootEl.querySelector(".v28-top-bar .bold, .overlay-header .bold, h2, h3");
        const title = (titleEl && titleEl.textContent.trim()) || "ELISHA Practice Report";

        const res = await api("/api/v29/pdf/practice_report", {
          method: "POST",
          body: {
            title, exam_track: localStorage.getItem("elisha_exam_track") || "NEET",
            score: cor * 4 - wrg, max_score: items.length * 4,
            correct: cor, wrong: wrg, skipped: skp, accuracy_pct: acc,
            time_taken_str: mTime ? mTime[1] : "00:00", items,
          },
        });
        if (res.download_url && dlLink) {
          dlLink.href = res.download_url;
          dlLink.download = res.filename || "ELISHA_Practice_Report.pdf";
          dlLink.style.display = "inline-flex";
        }
        if (res.dm_sent) {
          if (stEl) stEl.innerHTML = `<b style="color:#10b981">✅ PDF sent to your Telegram DM (${res.size_kb} KB)!</b>`;
          dmBtn.textContent = "✅ Sent to DM (Send Again)";
          toast("📄 PDF sent to your Telegram DM!");
        } else {
          if (stEl) stEl.innerHTML = `<b style="color:#d97706">ℹ️ ${esc(res.message)}</b> (${res.size_kb} KB ready)`;
          dmBtn.textContent = "🔄 Retry Send to DM";
          if (!isTelegramMiniApp && dlLink) dlLink.click();
        }
      } catch (err) {
        if (stEl) stEl.innerHTML = `<span style="color:#ef4444">❌ ${esc(err.message)}</span>`;
        dmBtn.textContent = origTxt;
        toast("❌ " + err.message);
      } finally {
        dmBtn.disabled = false;
      }
    };
  }

  let _lastQSig = "";
  function animatePracticeQuestions() {
    const activeQ = document.querySelector("#v28-practice-portal .v28-q-card, #overlay-root .q-card");
    if (!activeQ) return;
    const sig = (activeQ.textContent || "").slice(0, 75);
    if (sig && sig !== _lastQSig) {
      _lastQSig = sig;
      activeQ.classList.remove("v29-q-slide-in");
      void activeQ.offsetWidth;
      activeQ.classList.add("v29-q-slide-in");
    }
  }

  let rafQueued = false;
  function tick() {
    if (rafQueued) return;
    rafQueued = true;
    requestAnimationFrame(() => {
      rafQueued = false;
      const vr = $("view-root");
      polishHomeScreen(vr);
      polishPracticeSubjectCards(vr);
      polishMockTestCards(vr);
      injectModalBackCancelFooter();
      injectConfigModalBackCancel();
      /* v31 handles Get PDF in DM natively via bottom sheet */
      injectPdfDmPanelIntoResult($("overlay-root"), "v29-pdf-native-panel");
      animatePracticeQuestions();
    });
  }

  new MutationObserver(tick).observe(document.body, { childList: true, subtree: true });
  tick();
})();
