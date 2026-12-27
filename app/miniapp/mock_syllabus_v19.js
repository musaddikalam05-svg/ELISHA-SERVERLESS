/* ✨ELISHA ACADEMY v19.0 — Mock Test Syllabus Viewer, Pre-Launch Breakdown & Owner Editor */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  let _summaryMap = null;      // { by_id, by_title }
  let _summaryInflight = null;
  let _isOwner = false;
  let _catalogCache = null;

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
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 2600);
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
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) throw new Error(data.error || `Error (${res.status})`);
    return data;
  }

  function openModal(html) {
    const m = $("modal-root");
    if (!m) return;
    m.innerHTML = `<div class="modal-card">${html}</div>`;
    m.classList.remove("hidden");
    m.onclick = (e) => { if (e.target === m) closeModal(); };
  }

  function closeModal() {
    const m = $("modal-root");
    if (!m) return;
    m.classList.add("hidden");
    m.innerHTML = "";
  }

  async function detectOwner() {
    try {
      if (typeof window.__ELISHA_GET_BOOT__ === "function") {
        const b = await window.__ELISHA_GET_BOOT__(false);
        _isOwner = !!(b && b.user && b.user.is_owner);
      }
    } catch (_) {}
  }

  async function ensureSummaryMap(force = false) {
    if (!force && _summaryMap) return _summaryMap;
    if (!force && _summaryInflight) return _summaryInflight;
    _summaryInflight = api("/api/tests/syllabus")
      .then((d) => { _summaryMap = d; return d; })
      .catch(() => ({ by_id: {}, by_title: {} }))
      .finally(() => { _summaryInflight = null; });
    return _summaryInflight;
  }

  function formatSyllabusTypeBadge(st) {
    const t = String(st || "").toUpperCase();
    if (t === "FULL_SYLLABUS") return "📚 FULL NEET SYLLABUS";
    if (t === "CUSTOM") return "✨ CUSTOM SYLLABUS";
    if (t === "CHAPTER_TEST") return "🎯 CHAPTER TEST";
    return "📖 PART SYLLABUS";
  }

  function buildSectionsHtml(sections, activeSec = "ALL") {
    const list = (sections || []).filter((s) => activeSec === "ALL" || s.section === activeSec);
    if (!list.length) return `<div class="muted small" style="text-align:center;padding:12px">No chapters listed yet.</div>`;

    return list.map((s) => {
      const chs = s.chapters || [];
      return `
        <div class="ms-sec-card" style="border-left-color:${esc(s.color || "var(--primary)")}">
          <div class="row-between">
            <div class="bold small">${esc(s.icon || "")} ${esc(s.section)}</div>
            <span class="muted xs bold">${chs.length} chapter${chs.length === 1 ? "" : "s"} · ${s.question_quota || 45} Qs</span>
          </div>
          ${chs.length ? `
            <div class="ms-ch-list">
              ${chs.map((c, idx) => `
                <span class="ms-ch-chip">
                  <span class="ms-ch-num">${idx + 1}</span>
                  <span>${esc(c.chapter)}</span>
                  ${c.sub_branch ? `<span class="ms-ch-sub">${esc(c.sub_branch)}</span>` : ""}
                  ${c.count > 0 ? `<span class="ms-ch-qcnt">(${c.count}Q)</span>` : ""}
                </span>`).join("")}
            </div>` : `<div class="muted xs">No chapters selected in ${esc(s.section)}.</div>`}
        </div>`;
    }).join("");
  }

  // ============================================================================
  // 1) INTERACTIVE SYLLABUS VIEWER MODAL (Accessible from Tests Cards + Overview)
  // ============================================================================
  async function openSyllabusModal(testKey, triggerCardEl = null) {
    haptic("light");
    openModal(`<div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading test syllabus...</div></div>`);
    try {
      await detectOwner();
      const syl = await api(`/api/tests/syllabus/${encodeURIComponent(testKey)}`);
      let activeSec = "ALL";

      function draw() {
        const secs = syl.sections || [];
        const hrs = Math.floor((syl.duration_minutes || 180) / 60);
        const mins = (syl.duration_minutes || 180) % 60;
        const durStr = hrs ? `${hrs}h${mins ? " " + mins + "m" : ""}` : `${mins}m`;

        openModal(`
          <div class="stack" style="gap:11px">
            <div class="ms-hero">
              <div class="row-between">
                <span class="ms-type-pill">${esc(formatSyllabusTypeBadge(syl.syllabus_type))}</span>
                <button type="button" class="ck-close-btn" id="ms-m-x">✕</button>
              </div>
              <div class="bold" style="font-size:17.5px;line-height:1.25">${esc(syl.title)}</div>
              <div class="xs" style="opacity:0.84">${esc(syl.batch || "NEET NTA Pattern")} · ${syl.total_questions} Qs · ${durStr} · ${syl.max_marks} marks · <b>${syl.total_chapters} chapters</b></div>
              ${syl.summary_note ? `<div class="xs" style="color:#5eead4;font-weight:600;margin-top:2px">${esc(syl.summary_note)}</div>` : ""}
            </div>

            <div class="ms-sec-tabs">
              <button type="button" class="ms-sec-tab ${activeSec === "ALL" ? "active" : ""}" data-ms-st="ALL">All (${syl.total_chapters})</button>
              ${secs.map((s) => `<button type="button" class="ms-sec-tab ${activeSec === s.section ? "active" : ""}" data-ms-st="${esc(s.section)}">${esc(s.icon)} ${esc(s.section)} (${s.chapter_count})</button>`).join("")}
            </div>

            <div class="stack" style="gap:9px;max-height:46vh;overflow-y:auto;padding-right:2px">
              ${buildSectionsHtml(secs, activeSec)}
            </div>

            <div class="row-wrap" style="justify-content:space-between;gap:8px;margin-top:2px">
              ${_isOwner ? `<button type="button" class="btn btn-soft btn-sm" id="ms-m-edit">✏️ Edit Syllabus</button>` : `<span></span>`}
              <div class="row-wrap" style="gap:7px">
                <button type="button" class="btn btn-ghost btn-sm" id="ms-m-close">Close</button>
                ${triggerCardEl ? `<button type="button" class="btn btn-primary btn-sm" id="ms-m-open">Open Test →</button>` : ""}
              </div>
            </div>
          </div>`);

        $("ms-m-x").onclick = closeModal;
        $("ms-m-close").onclick = closeModal;
        document.querySelectorAll("[data-ms-st]").forEach((b) => {
          b.onclick = () => { activeSec = b.dataset.msSt; draw(); };
        });
        $("ms-m-edit")?.addEventListener("click", () => openOwnerSyllabusEditorModal(syl));
        $("ms-m-open")?.addEventListener("click", () => {
          closeModal();
          if (triggerCardEl) triggerCardEl.click();
        });
      }

      draw();
    } catch (err) {
      toast("❌ " + err.message);
      closeModal();
    }
  }

  // ============================================================================
  // 2) OWNER-ONLY SYLLABUS EDITOR MODAL (Live Chapter Picker + Custom Input)
  // ============================================================================
  async function openOwnerSyllabusEditorModal(syl) {
    haptic("light");
    openModal(`<div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading NEET chapter catalog...</div></div>`);
    try {
      if (!_catalogCache) {
        _catalogCache = await api("/api/owner/tests/syllabus_catalog");
      }
      const catalogSecs = (_catalogCache && _catalogCache.sections) || [];
      let editSec = "Physics";
      let searchQ = "";
      let sType = syl.syllabus_type || "CUSTOM";
      let noteVal = syl.summary_note || "";

      // Build editable selected map: { Physics: [{chapter, sub_branch}], ... }
      const picked = { Physics: [], Chemistry: [], Botany: [], Zoology: [] };
      (syl.sections || []).forEach((s) => {
        picked[s.section] = (s.chapters || []).map((c) => ({ chapter: c.chapter, sub_branch: c.sub_branch || "" }));
      });

      function isPicked(sec, chName) {
        return (picked[sec] || []).some((x) => x.chapter.toLowerCase() === chName.toLowerCase());
      }

      function toggleChapter(sec, chName, subB = "") {
        const arr = picked[sec] || [];
        const idx = arr.findIndex((x) => x.chapter.toLowerCase() === chName.toLowerCase());
        if (idx >= 0) arr.splice(idx, 1);
        else arr.push({ chapter: chName, sub_branch: subB });
      }

      function drawEditor() {
        const curCat = catalogSecs.find((x) => x.section === editSec) || { chapters: [] };
        const qLow = searchQ.trim().toLowerCase();
        const visibleChs = (curCat.chapters || []).filter((c) => !qLow || c.chapter.toLowerCase().includes(qLow) || (c.sub_branch || "").toLowerCase().includes(qLow));
        const totalSelected = Object.values(picked).reduce((a, arr) => a + arr.length, 0);

        openModal(`
          <div class="stack" style="gap:10px">
            <div class="row-between">
              <div>
                <h3 class="section-title">✏️ Edit Test Syllabus</h3>
                <div class="muted xs">${esc(syl.title)} · <b>${totalSelected} chapters selected</b></div>
              </div>
              <button type="button" class="btn btn-ghost btn-sm" id="mse-x">✕</button>
            </div>

            <div class="grid-2">
              <select class="input" id="mse-type">
                <option value="PART_SYLLABUS" ${sType === "PART_SYLLABUS" ? "selected" : ""}>Part Syllabus</option>
                <option value="FULL_SYLLABUS" ${sType === "FULL_SYLLABUS" ? "selected" : ""}>Full NEET Syllabus</option>
                <option value="CHAPTER_TEST" ${sType === "CHAPTER_TEST" ? "selected" : ""}>Chapter Test</option>
                <option value="CUSTOM" ${sType === "CUSTOM" ? "selected" : ""}>Custom Syllabus</option>
              </select>
              <button type="button" class="btn btn-soft btn-sm" id="mse-fill-full">📚 Select Full NCERT</button>
            </div>

            <input class="input" id="mse-note" value="${esc(noteVal)}" placeholder="Short syllabus note (e.g. Class 11 Units 1–4 + NCERT Exemplar)" />

            <div class="ms-sec-tabs">
              ${["Physics", "Chemistry", "Botany", "Zoology"].map((sn) => `<button type="button" class="ms-sec-tab ${editSec === sn ? "active" : ""}" data-mse-s="${sn}">${sn} (${(picked[sn] || []).length})</button>`).join("")}
            </div>

            <div class="row-wrap" style="gap:6px">
              <input class="input" id="mse-q" style="flex:1" value="${esc(searchQ)}" placeholder="Filter ${esc(editSec)} chapters..." />
              <button type="button" class="btn btn-ghost btn-sm" id="mse-clr-sec">Clear ${esc(editSec)}</button>
            </div>

            <div class="ms-ed-grid">
              ${visibleChs.map((c) => {
                const on = isPicked(editSec, c.chapter);
                return `<button type="button" class="ms-ed-chip ${on ? "picked" : ""}" data-mse-ch="${esc(c.chapter)}" data-mse-sb="${esc(c.sub_branch || "")}">${on ? "✓ " : "+ "}${esc(c.chapter)}${c.sub_branch ? ` (${esc(c.sub_branch)})` : ""}</button>`;
              }).join("") || `<div class="muted xs">No matching chapters found.</div>`}
            </div>

            <div class="row-wrap" style="gap:6px">
              <input class="input" id="mse-custom-ch" style="flex:1" placeholder="Add custom chapter to ${esc(editSec)}..." />
              <button type="button" class="btn btn-soft btn-sm" id="mse-add-custom">+ Add</button>
            </div>

            <div class="row-between" style="margin-top:4px">
              <button type="button" class="btn btn-ghost btn-sm" id="mse-reset">↩️ Auto-Detect</button>
              <button type="button" class="btn btn-primary btn-sm" id="mse-save">💾 Save Syllabus</button>
            </div>
          </div>`);

        $("mse-x").onclick = closeModal;
        $("mse-type").onchange = (e) => { sType = e.target.value; };
        $("mse-note").oninput = (e) => { noteVal = e.target.value; };
        $("mse-q").oninput = (e) => { searchQ = e.target.value; drawEditor(); $("mse-q")?.focus(); };

        document.querySelectorAll("[data-mse-s]").forEach((b) => {
          b.onclick = () => { editSec = b.dataset.mseS; searchQ = ""; drawEditor(); };
        });

        document.querySelectorAll("[data-mse-ch]").forEach((b) => {
          b.onclick = () => {
            haptic("light");
            toggleChapter(editSec, b.dataset.mseCh, b.dataset.mseSb || "");
            drawEditor();
          };
        });

        $("mse-clr-sec").onclick = () => { picked[editSec] = []; drawEditor(); };

        $("mse-fill-full").onclick = () => {
          sType = "FULL_SYLLABUS";
          if (!noteVal) noteVal = "Complete NEET UG NCERT Syllabus (Class 11 & 12).";
          catalogSecs.forEach((cs) => {
            picked[cs.section] = (cs.chapters || []).slice(0, 18).map((c) => ({ chapter: c.chapter, sub_branch: c.sub_branch || "" }));
          });
          toast("📚 Filled Full NCERT Syllabus!");
          drawEditor();
        };

        $("mse-add-custom").onclick = () => {
          const val = ($("mse-custom-ch")?.value || "").trim();
          if (!val) return;
          if (!isPicked(editSec, val)) picked[editSec].push({ chapter: val, sub_branch: "" });
          drawEditor();
        };

        $("mse-reset").onclick = async () => {
          try {
            const r = await api("/api/owner/tests/syllabus", { method: "POST", body: { test_id: syl.test_id, action: "reset" } });
            _summaryMap = null;
            toast("↩️ Reset syllabus to auto-detected!");
            closeModal();
            refreshInjectedSyllabusViews();
            if (r && r.syllabus) openSyllabusModal(r.syllabus.test_id);
          } catch (e) { toast("❌ " + e.message); }
        };

        $("mse-save").onclick = async () => {
          const btn = $("mse-save");
          btn.disabled = true; btn.textContent = "⏳ Saving...";
          try {
            const r = await api("/api/owner/tests/syllabus", {
              method: "POST",
              body: {
                test_id: syl.test_id,
                syllabus_type: sType,
                summary_note: noteVal,
                sections: picked,
              },
            });
            _summaryMap = null;
            toast("✅ Mock Test Syllabus saved live!");
            closeModal();
            refreshInjectedSyllabusViews();
            if (r && r.syllabus) openSyllabusModal(r.syllabus.test_id);
          } catch (e) {
            toast("❌ " + e.message);
            btn.disabled = false; btn.textContent = "💾 Save Syllabus";
          }
        };
      }

      drawEditor();
    } catch (err) {
      toast("❌ " + err.message);
      closeModal();
    }
  }

  // ============================================================================
  // 3) ENHANCE MOCK TESTS TAB CARDS (Adds Syllabus preview + "📋 Syllabus" button)
  // ============================================================================
  async function enhanceMockTestCards() {
    const vr = $("view-root");
    if (!vr) return;
    const h1 = vr.querySelector("h1.page-title");
    if (!h1) return;
    const titleLow = (h1.textContent || "").trim().toLowerCase();
    if (!titleLow.includes("mock") && !titleLow.includes("test")) return;

    const map = await ensureSummaryMap(false);
    const byTitle = (map && map.by_title) || {};
    const byId = (map && map.by_id) || {};

    vr.querySelectorAll(".card").forEach((card) => {
      if (card.querySelector(".ms-card-bar")) return;
      if (card.classList.contains("card-hero") || card.querySelector(".card")) return;

      const txt = card.textContent || "";
      if (!txt.includes("questions") && !txt.includes("marks")) return;

      // Match test title inside card
      let info = null;
      const tidAttr = card.dataset.testId || card.getAttribute("data-tid") || "";
      if (tidAttr && byId[tidAttr]) info = byId[tidAttr];

      if (!info) {
        const candidates = card.querySelectorAll(".bold, h3, h2");
        for (let i = 0; i < candidates.length; i++) {
          const cTxt = (candidates[i].textContent || "").trim().toLowerCase();
          if (byTitle[cTxt]) { info = byTitle[cTxt]; break; }
        }
      }
      if (!info) return;

      const prevText = (info.preview_chapters || []).length
        ? `📋 ${info.total_chapters} ch · ${info.preview_chapters.slice(0, 2).join(", ")}${info.total_chapters > 2 ? "…" : ""}`
        : `📋 ${info.total_chapters} chapters covered`;

      const bar = document.createElement("div");
      bar.className = "ms-card-bar";
      bar.innerHTML = `
        <div class="ms-card-preview">${esc(prevText)}</div>
        <button type="button" class="ms-card-btn" data-ms-open-id="${esc(info.test_id)}">📋 Syllabus</button>`;

      bar.querySelector("[data-ms-open-id]").onclick = (e) => {
        e.stopPropagation();
        e.preventDefault();
        openSyllabusModal(info.test_id, card);
      };

      card.appendChild(bar);
    });
  }

  // ============================================================================
  // 4) EMBED FULL CHAPTER-WISE SYLLABUS INSIDE PRE-LAUNCH MOCK OVERVIEW OVERLAY
  // ============================================================================
  async function enhanceMockOverviewOverlay() {
    const ov = $("overlay-root");
    if (!ov || ov.classList.contains("hidden")) return;
    const hero = ov.querySelector(".mock-hero-card");
    const secGrid = ov.querySelector(".mock-sec-grid");
    if (!hero || !secGrid) return;
    if (ov.querySelector("#ms-overview-syllabus-card")) return;

    const h1 = hero.querySelector("h1.page-title");
    const testTitle = h1 ? (h1.textContent || "").trim() : "";
    if (!testTitle) return;

    const blueprintCard = secGrid.closest(".card");
    if (!blueprintCard || !blueprintCard.parentElement) return;

    // Insert placeholder immediately so MutationObserver doesn't double-insert
    const card = document.createElement("div");
    card.id = "ms-overview-syllabus-card";
    card.className = "card stack";
    card.innerHTML = `<div class="row-between"><div class="bold">📋 TEST SYLLABUS</div><span class="muted xs">Loading chapters...</span></div>`;
    blueprintCard.parentElement.insertBefore(card, blueprintCard.nextSibling);

    try {
      await detectOwner();
      const map = await ensureSummaryMap(false);
      const entry = (map.by_title && map.by_title[testTitle.toLowerCase()]) || null;
      const lookupKey = entry ? entry.test_id : testTitle;
      const syl = await api(`/api/tests/syllabus/${encodeURIComponent(lookupKey)}`);

      let activeSec = "ALL";
      function renderEmbedded() {
        const secs = syl.sections || [];
        card.innerHTML = `
          <div class="row-between" style="flex-wrap:wrap;gap:8px">
            <div>
              <div class="bold">📋 TEST SYLLABUS <span class="badge badge-pass" style="margin-left:5px">${syl.total_chapters} Chapters</span></div>
              ${syl.summary_note ? `<div class="muted xs" style="margin-top:2px">${esc(syl.summary_note)}</div>` : ""}
            </div>
            <div class="row-wrap" style="gap:6px">
              ${_isOwner ? `<button type="button" class="btn btn-soft btn-sm" id="ms-ov-edit" style="padding:4px 9px;font-size:11.5px">✏️ Edit</button>` : ""}
              <button type="button" class="btn btn-ghost btn-sm" id="ms-ov-pop" style="padding:4px 9px;font-size:11.5px">Expand ↗</button>
            </div>
          </div>

          <div class="ms-sec-tabs">
            <button type="button" class="ms-sec-tab ${activeSec === "ALL" ? "active" : ""}" data-ms-ovt="ALL">All (${syl.total_chapters})</button>
            ${secs.map((s) => `<button type="button" class="ms-sec-tab ${activeSec === s.section ? "active" : ""}" data-ms-ovt="${esc(s.section)}">${esc(s.icon)} ${esc(s.section)} (${s.chapter_count})</button>`).join("")}
          </div>

          <div class="stack" style="gap:8px">
            ${buildSectionsHtml(secs, activeSec)}
          </div>`;

        card.querySelectorAll("[data-ms-ovt]").forEach((b) => {
          b.onclick = () => { activeSec = b.dataset.msOvt; renderEmbedded(); };
        });
        $("ms-ov-edit")?.addEventListener("click", () => openOwnerSyllabusEditorModal(syl));
        $("ms-ov-pop")?.addEventListener("click", () => openSyllabusModal(syl.test_id));
      }

      renderEmbedded();
    } catch (_) {
      card.remove();
    }
  }

  function refreshInjectedSyllabusViews() {
    document.querySelectorAll(".ms-card-bar").forEach((el) => el.remove());
    const ovCard = $("ms-overview-syllabus-card");
    if (ovCard) ovCard.remove();
    scheduleEnhance();
  }

  let rafPending = false;
  function scheduleEnhance() {
    if (rafPending) return;
    rafPending = true;
    requestAnimationFrame(() => {
      rafPending = false;
      enhanceMockTestCards();
      enhanceMockOverviewOverlay();
    });
  }

  detectOwner();
  const vr = $("view-root");
  const ov = $("overlay-root");
  if (vr) new MutationObserver(scheduleEnhance).observe(vr, { childList: true, subtree: true });
  if (ov) new MutationObserver(scheduleEnhance).observe(ov, { childList: true, subtree: true, attributes: true });
  scheduleEnhance();
})();
