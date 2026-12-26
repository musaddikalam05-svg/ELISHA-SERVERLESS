/* ✨ELISHA ACADEMY v26.0 — NEET / JEE Separation Toggle + Mathematics Subject Everywhere */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  let _track = (localStorage.getItem("elisha_exam_track") || "NEET").toUpperCase() === "JEE" ? "JEE" : "NEET";
  let _mathOverview = null;
  let _mathLoading = false;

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
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 2700);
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

  function renderMath(raw) {
    let s = esc(raw || "");
    s = s.replace(/\^\{([^}]+)\}/g, "<sup>$1</sup>").replace(/\^([0-9+\-n])/g, "<sup>$1</sup>");
    s = s.replace(/_\{([^}]+)\}/g, "<sub>$1</sub>").replace(/_([0-9a-zA-Z∞])/g, "<sub>$1</sub>");
    return s;
  }

  async function loadMathOverview(force = false) {
    if (!force && _mathOverview) return _mathOverview;
    if (_mathLoading) return _mathOverview;
    _mathLoading = true;
    try {
      const d = await api("/api/v26/math/overview");
      if (d && d.ok) {
        _mathOverview = d;
        if (!localStorage.getItem("elisha_exam_track") && (d.exam_track === "JEE" || d.exam_track === "NEET")) {
          _track = d.exam_track;
        }
      }
    } catch (_) {}
    _mathLoading = false;
    return _mathOverview;
  }

  function setExamTrack(nextTrack) {
    const clean = nextTrack === "JEE" ? "JEE" : "NEET";
    _track = clean;
    localStorage.setItem("elisha_exam_track", clean);
    haptic("light");
    api("/api/v26/track", { method: "POST", body: { exam_track: clean } }).catch(() => {});
    applyPracticeTrackView();
    toast(clean === "JEE" ? "📐 Switched to JEE Mode (Physics · Chemistry · Mathematics)" : "🩺 Switched to NEET Mode (Physics · Chemistry · Botany · Zoology)");
  }

  // ============================================================================
  // 1) PRACTICE PAGE: [ NEET | JEE ] TOGGLE + SUBJECT FILTERING + MATHEMATICS CARD
  // ============================================================================
  function isPracticePage(vr) {
    if (!vr || vr.querySelector("#v31-unified-practice-root")) return false;
    if (vr.textContent.includes("Owner Command Studio")) return false;
    const h = vr.querySelector("h1, h2, .page-title");
    if (!h) return false;
    const ht = (h.textContent || "").trim().toLowerCase();
    return ht === "practice" || ht.startsWith("practice ");
  }

  function findSubjectGridAndCards(vr) {
    // Locate cards that represent Physics / Botany / Zoology inside Practice view
    const allCards = Array.from(vr.querySelectorAll(".card, .subj-card, .subject-card, button, div")).filter((el) => {
      if (el.id === "v26-math-practice-card" || el.closest("#v26-math-practice-card")) return false;
      if (el.querySelector(".card, .subj-card, .subject-card")) return false;
      const t = (el.textContent || "").trim();
      if (t.length > 180 || t.length < 6) return false;
      return /\b(Physics|Physical Chemistry|Inorganic Chemistry|Organic Chemistry|Botany|Zoology|Mathematics)\b/i.test(t)
        && /\b(question|chapter|accuracy|not started|mcq)/i.test(t);
    });
    if (!allCards.length) return { grid: null, cards: [] };
    // Deduplicate to outermost card element inside common parent grid
    const parentCounts = new Map();
    allCards.forEach((c) => {
      const p = c.parentElement;
      if (p) parentCounts.set(p, (parentCounts.get(p) || 0) + 1);
    });
    let bestGrid = null;
    let bestCnt = 0;
    parentCounts.forEach((cnt, p) => {
      if (cnt > bestCnt) { bestCnt = cnt; bestGrid = p; }
    });
    const gridCards = bestGrid ? Array.from(bestGrid.children) : [];
    return { grid: bestGrid, cards: gridCards };
  }

  async function applyPracticeTrackView() {
    const vr = $("view-root");
    if (!vr || !isPracticePage(vr)) return;

    // A) Mount [ NEET | JEE ] Toggle Pill cleanly at top-right of Practice Header!
    const h = vr.querySelector("h1, h2, .page-title");
    if (h) {
      let toggle = $("v26-practice-track-toggle");
      if (!toggle) {
        const hdrParent = h.parentElement;
        if (hdrParent && !hdrParent.classList.contains("row-between")) {
          // Wrap header + toggle cleanly on same row
          const row = document.createElement("div");
          row.className = "row-between";
          row.style.alignItems = "flex-start";
          row.style.gap = "12px";
          row.style.flexWrap = "wrap";
          const leftBox = document.createElement("div");
          hdrParent.insertBefore(row, h);
          leftBox.appendChild(h);
          // Move immediate subtitle line if present right below h1
          const nextEl = row.nextElementSibling;
          if (nextEl && nextEl.tagName !== "DIV" && (nextEl.classList.contains("muted") || nextEl.tagName === "P")) {
            leftBox.appendChild(nextEl);
          } else if (nextEl && nextEl.classList.contains("muted") && nextEl.children.length === 0) {
            leftBox.appendChild(nextEl);
          }
          row.appendChild(leftBox);
          toggle = document.createElement("div");
          toggle.id = "v26-practice-track-toggle";
          toggle.className = "v26-track-toggle";
          row.appendChild(toggle);
        } else if (hdrParent) {
          toggle = document.createElement("div");
          toggle.id = "v26-practice-track-toggle";
          toggle.className = "v26-track-toggle";
          hdrParent.appendChild(toggle);
        }
      }
      if (toggle) {
        toggle.innerHTML = `
          <button type="button" class="v26-track-btn ${_track === "NEET" ? "active" : ""}" data-track="NEET">NEET</button>
          <button type="button" class="v26-track-btn ${_track === "JEE" ? "active" : ""}" data-track="JEE">JEE</button>`;
        toggle.querySelectorAll("[data-track]").forEach((b) => {
          b.onclick = () => { if (b.dataset.track !== _track) setExamTrack(b.dataset.track); };
        });
      }
    }

    // B) Separate NEET vs JEE subjects inside the Subject Grid!
    const { grid, cards } = findSubjectGridAndCards(vr);
    if (!grid) return;

    let hasNativeMathCard = false;
    cards.forEach((c) => {
      if (c.id === "v26-math-practice-card") return;
      const txt = (c.textContent || "").toLowerCase();
      const isBioOnly = /\b(botany|zoology|biology)\b/.test(txt);
      const isMath = /\b(mathematics|maths)\b/.test(txt);
      if (isMath) hasNativeMathCard = true;

      if (_track === "JEE") {
        if (isBioOnly) c.style.display = "none";
        else c.style.display = "";
      } else {
        if (isMath) c.style.display = "none";
        else c.style.display = "";
      }
    });

    // C) In JEE mode, show our sleek Mathematics Subject Card (if native card doesn't already exist)
    let mathCard = $("v26-math-practice-card");
    if (_track === "JEE" && !hasNativeMathCard) {
      if (!mathCard) {
        mathCard = document.createElement("div");
        mathCard.id = "v26-math-practice-card";
        mathCard.className = "v26-math-card";
        mathCard.onclick = openMathPracticeModal;
        grid.appendChild(mathCard);
      }
      mathCard.style.display = "";
      const ov = _mathOverview;
      const qCnt = ov ? Number(ov.total_questions || 0).toLocaleString("en-IN") : "…";
      const chCnt = ov ? Number(ov.total_chapters || 0) : "…";
      const acc = ov && ov.accuracy_pct !== null && ov.accuracy_pct !== undefined ? `${ov.accuracy_pct}% accuracy` : "Not started";
      const barW = ov && ov.accuracy_pct !== null && ov.accuracy_pct !== undefined ? Math.max(4, ov.accuracy_pct) : 0;

      mathCard.innerHTML = `
        <span class="v26-jee-tag">JEE</span>
        <div class="v26-math-ico">📐</div>
        <div>
          <div class="v26-math-title">Mathematics</div>
          <div class="v26-math-meta">${esc(qCnt)} questions · ${esc(chCnt)} chapters</div>
        </div>
        <div>
          <div class="xs muted" style="font-weight:700">${esc(acc)}</div>
          <div class="v26-math-prog-bg"><div class="v26-math-prog-fg" style="width:${barW}%"></div></div>
        </div>`;

      if (!_mathOverview && !_mathLoading) {
        loadMathOverview(true).then(() => applyPracticeTrackView());
      }
    } else if (mathCard) {
      mathCard.style.display = "none";
    }
  }

  // ============================================================================
  // 2) MATHEMATICS INTERACTIVE CHAPTER & MCQ PRACTICE STUDIO
  // ============================================================================
  function closeMathModal() {
    $("v26-math-modal")?.remove();
  }

  async function openMathPracticeModal() {
    haptic("light");
    let modal = $("v26-math-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v26-math-modal";
      modal.onclick = (e) => { if (e.target === modal) closeMathModal(); };
      document.body.appendChild(modal);
    }

    modal.innerHTML = `
      <div class="v26-math-box">
        <div class="v26-math-hdr">
          <div>
            <div class="bold" style="font-size:17px">📐 JEE Mathematics Practice</div>
            <div style="font-size:12px;opacity:0.82">Loading live chapters from Question Bank...</div>
          </div>
          <button type="button" id="v26-m-x" style="border:none;background:rgba(255,255,255,0.16);color:#fff;width:32px;height:32px;border-radius:9px;font-size:15px;cursor:pointer">✕</button>
        </div>
        <div class="v26-math-body"><div class="loader-wrap"><div class="spinner"></div></div></div>
      </div>`;
    $("v26-m-x").onclick = closeMathModal;

    const ov = await loadMathOverview(true);
    if (!$("v26-math-modal")) return;
    renderMathChapterList(ov);
  }

  function renderMathChapterList(ov) {
    const modal = $("v26-math-modal");
    if (!modal) return;
    const chapters = (ov && ov.chapters) || [];
    const totalQ = (ov && ov.total_questions) || 0;
    const accStr = ov && ov.accuracy_pct !== null && ov.accuracy_pct !== undefined ? `${ov.accuracy_pct}% accuracy` : "Start practicing";

    modal.innerHTML = `
      <div class="v26-math-box">
        <div class="v26-math-hdr">
          <div>
            <div class="bold" style="font-size:17px">📐 JEE Mathematics Practice</div>
            <div style="font-size:12px;opacity:0.84">${totalQ.toLocaleString("en-IN")} MCQs · ${chapters.length} Chapters · ${esc(accStr)}</div>
          </div>
          <button type="button" id="v26-m-x" style="border:none;background:rgba(255,255,255,0.16);color:#fff;width:32px;height:32px;border-radius:9px;font-size:15px;cursor:pointer">✕</button>
        </div>
        <div class="v26-math-body">
          ${totalQ > 0 ? `
            <button type="button" class="btn btn-primary" id="v26-m-mixed" style="width:100%;padding:12px;border-radius:14px;font-weight:800">
              ⚡ Start Mixed JEE Mathematics Practice (20 Qs)
            </button>
            <div class="bold small" style="margin-top:4px">Chapters (${chapters.length})</div>
            <div class="stack" style="gap:8px">
              ${chapters.map((c) => `
                <div class="v26-ch-row" data-v26-ch="${esc(c.chapter)}">
                  <div style="min-width:0">
                    <div class="bold small">${esc(c.chapter)}</div>
                    <div class="muted xs">${c.count} questions${c.accuracy !== null && c.accuracy !== undefined ? ` · ${c.accuracy}% accuracy` : ""}</div>
                  </div>
                  <span class="btn btn-soft btn-sm" style="pointer-events:none">Practice →</span>
                </div>`).join("")}
            </div>
          ` : `
            <div class="stack" style="align-items:center;text-align:center;padding:28px 14px;gap:8px">
              <div style="font-size:36px">📐</div>
              <div class="bold">Mathematics Question Bank Empty</div>
              <div class="muted small">Generate JEE Mathematics MCQs from <b>/aiquestions</b> in Telegram Bot — they will appear here automatically!</div>
            </div>
          `}
        </div>
      </div>`;

    $("v26-m-x").onclick = closeMathModal;
    $("v26-m-mixed")?.addEventListener("click", () => startMathSession("ALL"));
    modal.querySelectorAll("[data-v26-ch]").forEach((row) => {
      row.onclick = () => startMathSession(row.dataset.v26Ch);
    });
  }

  async function startMathSession(chapter) {
    haptic("light");
    const modal = $("v26-math-modal");
    if (!modal) return;
    try {
      const data = await api(`/api/v26/math/questions?chapter=${encodeURIComponent(chapter)}&limit=20`);
      const qs = (data && data.questions) || [];
      if (!qs.length) { toast("No questions found in this chapter yet."); return; }

      let idx = 0;
      let score = 0;
      let rightCnt = 0;
      let wrongCnt = 0;
      let chosen = null;

      function drawQ() {
        const q = qs[idx];
        modal.innerHTML = `
          <div class="v26-math-box">
            <div class="v26-math-hdr">
              <div style="min-width:0">
                <div class="bold" style="font-size:15px">📐 ${esc(chapter === "ALL" ? "Mixed JEE Mathematics" : chapter)}</div>
                <div style="font-size:12px;opacity:0.84">Q ${idx + 1} / ${qs.length} · Score: <b>${score}</b> (+4 / -1) · ✅ ${rightCnt} ❌ ${wrongCnt}</div>
              </div>
              <div style="display:flex;gap:6px">
                <button type="button" id="v26-m-back" style="border:none;background:rgba(255,255,255,0.16);color:#fff;padding:6px 10px;border-radius:8px;font-size:12px;font-weight:800;cursor:pointer">← Chapters</button>
                <button type="button" id="v26-m-x" style="border:none;background:rgba(255,255,255,0.16);color:#fff;width:30px;height:30px;border-radius:8px;font-size:14px;cursor:pointer">✕</button>
              </div>
            </div>
            <div class="v26-math-body">
              <div class="xs bold" style="color:var(--primary)">${esc(q.chapter)}</div>
              <div style="font-size:15.5px;line-height:1.65;font-weight:600;white-space:pre-line">${renderMath(q.text)}</div>
              ${q.image_url ? `<img src="${esc(q.image_url)}" style="max-width:100%;max-height:240px;border-radius:10px;border:1px solid var(--border);align-self:flex-start" />` : ""}

              <div class="stack" style="gap:9px;margin-top:4px">
                ${(q.options || []).map((opt, oi) => {
                  let cls = "";
                  if (chosen !== null) {
                    if (oi === q.correct_index) cls = "correct";
                    else if (oi === chosen) cls = "wrong";
                  }
                  return `
                    <button type="button" class="v26-q-opt ${cls}" data-m-opt="${oi}" ${chosen !== null ? "disabled" : ""}>
                      <span class="bold" style="opacity:0.75">(${"ABCD"[oi]})</span>
                      <span>${renderMath(opt)}</span>
                    </button>`;
                }).join("")}
              </div>

              ${chosen !== null ? `
                <div class="v26-exp-box">
                  <div class="bold small" style="margin-bottom:4px;color:${chosen === q.correct_index ? "#10b981" : "#ef4444"}">
                    ${chosen === q.correct_index ? "✅ Correct! (+4 marks)" : `❌ Incorrect (-1 mark) · Correct: (${"ABCD"[q.correct_index]})`}
                  </div>
                  ${q.explanation ? `<div><b>Explanation:</b> ${renderMath(q.explanation)}</div>` : ""}
                </div>
                <div class="row-between" style="margin-top:4px">
                  <button type="button" class="btn btn-soft btn-sm" id="v26-m-done">Finish Session</button>
                  <button type="button" class="btn btn-primary btn-sm" id="v26-m-next">${idx + 1 < qs.length ? "Next Question →" : "🏁 View Summary"}</button>
                </div>
              ` : ""}
            </div>
          </div>`;

        $("v26-m-x").onclick = closeMathModal;
        $("v26-m-back").onclick = () => loadMathOverview(true).then(renderMathChapterList);

        modal.querySelectorAll("[data-m-opt]").forEach((btn) => {
          btn.onclick = () => {
            if (chosen !== null) return;
            chosen = Number(btn.dataset.mOpt);
            const ok = chosen === q.correct_index;
            if (ok) { score += 4; rightCnt++; haptic("light"); }
            else { score -= 1; wrongCnt++; haptic("medium"); }
            api("/api/v26/math/answer", { method: "POST", body: { question_id: q.id, chapter: q.chapter, is_correct: ok } }).catch(() => {});
            drawQ();
          };
        });

        $("v26-m-done")?.addEventListener("click", () => {
          loadMathOverview(true).then((ov) => { applyPracticeTrackView(); renderMathChapterList(ov); });
        });
        $("v26-m-next")?.addEventListener("click", () => {
          if (idx + 1 < qs.length) { idx++; chosen = null; drawQ(); }
          else {
            toast(`🏁 Session complete! Score: ${score} (✅ ${rightCnt} · ❌ ${wrongCnt})`);
            loadMathOverview(true).then((ov) => { applyPracticeTrackView(); renderMathChapterList(ov); });
          }
        });
      }

      drawQ();
    } catch (err) {
      toast("❌ " + err.message);
    }
  }

  // ============================================================================
  // 3) GLOBAL MATHEMATICS INJECTION IN DROPDOWNS, MENUS, STORE & LIBRARY!
  // ============================================================================
  function ensureMathematicsInAllSubjectControls() {
    // 1) Inject "Mathematics" into EVERY <select> dropdown that lists Physics & Chemistry (PDF Upload, PDF Rename, Custom Test, etc.)
    document.querySelectorAll("select").forEach((sel) => {
      if (sel.dataset.v26MathOpt) return;
      const opts = Array.from(sel.options).map((o) => (o.value + " " + o.textContent).toLowerCase());
      const hasPhy = opts.some((t) => t.includes("physics"));
      const hasChem = opts.some((t) => t.includes("chemistry"));
      const hasMath = opts.some((t) => t.includes("math"));
      if (hasPhy && hasChem && !hasMath) {
        const opt = document.createElement("option");
        opt.value = "Mathematics";
        opt.textContent = "Mathematics";
        // Insert cleanly right after Zoology/Biology if present, else before General/Mixed
        const zIdx = Array.from(sel.options).findIndex((o) => /zoology|biology/i.test(o.textContent || ""));
        if (zIdx >= 0 && sel.options[zIdx + 1]) sel.insertBefore(opt, sel.options[zIdx + 1]);
        else sel.appendChild(opt);
        sel.dataset.v26MathOpt = "1";
      }
    });

    // 2) Ensure Mathematics filter chip exists on Store & Library if Physics/Chemistry filter bar exists
    const vr = $("view-root");
    if (!vr) return;
    vr.querySelectorAll(".v20-seg-tabs").forEach((bar) => {
      if (bar.dataset.v26MathChip) return;
      const btns = Array.from(bar.querySelectorAll("button"));
      const hasPhy = btns.some((b) => /\bphysics\b/i.test(b.textContent || ""));
      const hasMath = btns.some((b) => /\bmath/i.test(b.textContent || ""));
      const isSubjBar = btns.some((b) => b.dataset.stSubj || b.dataset.lbSubj);
      if (isSubjBar && hasPhy && !hasMath) {
        const refBtn = btns.find((b) => b.dataset.stSubj || b.dataset.lbSubj);
        const mBtn = document.createElement("button");
        mBtn.type = "button";
        mBtn.className = refBtn.className.replace(/\bactive\b/g, "").trim();
        mBtn.style.cssText = refBtn.style.cssText;
        mBtn.textContent = "Mathematics";
        if (refBtn.dataset.stSubj !== undefined) mBtn.dataset.stSubj = "Mathematics";
        if (refBtn.dataset.lbSubj !== undefined) mBtn.dataset.lbSubj = "Mathematics";
        mBtn.onclick = () => {
          toast("📐 Filtering Mathematics materials (upload Mathematics PDFs in Owner Studio → PDFs)");
        };
        bar.appendChild(mBtn);
        bar.dataset.v26MathChip = "1";
      }
    });
  }

  // ============================================================================
  // OBSERVER LOOP
  // ============================================================================
  let rafPending = false;
  function tick() {
    if (rafPending) return;
    rafPending = true;
    requestAnimationFrame(() => {
      rafPending = false;
      applyPracticeTrackView();
      ensureMathematicsInAllSubjectControls();
    });
  }

  loadMathOverview(false);
  const obs = new MutationObserver(tick);
  if ($("view-root")) obs.observe($("view-root"), { childList: true, subtree: true });
  if ($("modal-root")) obs.observe($("modal-root"), { childList: true, subtree: true });
  tick();
})();
