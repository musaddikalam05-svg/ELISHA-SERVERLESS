/* ✨ELISHA ACADEMY v37.1 — Owner Studio 10-Type × L1–L4 Generator (Mixed/Single Subject, Chapters, Custom Count & Target, Auto-Gen) */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  function toast(msg) {
    const root = $("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 2900);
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

  // Line-by-line Given / Find / Concept / Step 1..N / Answer Formatter
  function renderStepByStepHtml(rawText) {
    const txt = String(rawText || "").replace(/^Explanation\s*[:\-]\s*/i, "").trim();
    if (!txt) return null;
    if (!/(?:^|\n)\s*(?:Given|Find|Concept|Step\s*1|Answer)\s*:/im.test(txt)) return null;

    const lines = txt.split("\n").map((x) => x.trim()).filter(Boolean);
    const mainRows = [];
    const wrongRows = [];
    let inWrong = false;

    lines.forEach((ln) => {
      if (/^Why\s+Other\s+Options\s+are\s+Incorrect\s*:/i.test(ln)) { inWrong = true; return; }
      if (/^Answer\s*:/i.test(ln)) { inWrong = false; }
      if (inWrong) {
        const cleanW = ln.replace(/^[•●\-–\*]+\s*/, "").trim();
        const mw = cleanW.match(/^(?:Option\s*)?\(?([A-D])\)?\s*[:\-]\s*(.+)$/i);
        if (mw) wrongRows.push([`Option (${mw[1].toUpperCase()})`, mw[2].trim()]);
        else wrongRows.push(["", cleanW]);
        return;
      }
      const mTag = ln.match(/^(Given|Find|Concept|Step\s*\d+|Answer)\s*:\s*(.+)$/i);
      if (mTag) {
        const rawKey = mTag[1].trim();
        const low = rawKey.toLowerCase();
        const cls = low.startsWith("given") ? "given"
          : (low.startsWith("find") ? "find"
          : (low.startsWith("concept") ? "concept"
          : (low.startsWith("answer") ? "answer" : "step")));
        mainRows.push({ tag: rawKey, cls, val: mTag[2].trim() });
      } else {
        mainRows.push({ tag: "", cls: "", val: ln });
      }
    });

    if (!mainRows.length) return null;

    return `
      <div class="v33-exp-wrap">
        <div class="v33-exp-sec correct-sec">
          <div class="v33-exp-lines">
            ${mainRows.map((r) => r.tag
              ? `<div class="v37-step-line"><span class="v37-step-tag ${r.cls}">${esc(r.tag)}</span><span>${esc(r.val)}</span></div>`
              : `<div class="v37-step-line"><span>${esc(r.val)}</span></div>`
            ).join("")}
          </div>
        </div>
        ${wrongRows.length ? `
          <div class="v33-exp-sec incorrect-sec">
            <div class="v33-exp-head">❌ Why Other Options are Incorrect</div>
            <div class="v33-inc-list">
              ${wrongRows.map(([lbl, body]) => `
                <div class="v33-inc-row">
                  ${lbl ? `<span class="v33-opt-pill">${esc(lbl)}</span>` : ""}
                  <span class="v33-inc-body">${esc(body)}</span>
                </div>`).join("")}
            </div>
          </div>` : ""}
      </div>`;
  }

  function scanStepExplanations() {
    document.querySelectorAll(".v31-exp-card, .v28-exp-card, .v26-exp-box, .cbt-rev-exp").forEach((box) => {
      if (box.dataset.v37StepDone === "1" || box.querySelector(".v33-exp-wrap")) return;
      const inner = Array.from(box.children).find((ch) => /given:|concept:|step\s*1:|explanation/i.test(ch.textContent || "")) || box;
      const html = renderStepByStepHtml(inner.innerText || inner.textContent || "");
      if (html) {
        inner.dataset.v37StepDone = "1";
        box.dataset.v37StepDone = "1";
        inner.innerHTML = html;
      }
    });
  }

  // Owner Studio -> 10-Type × L1–L4 Generator Console (with Mixed/Subject, Chapters & Custom Target/Count!)
  let _meta = null;
  let _state = {
    mixMode: "mixed",         // "mixed" | "single"
    subject: "Physics",
    chapter: "",
    typeId: "0",
    level: "AUTO",
    customCount: 5,
    dailyTarget: 100,
    autoEnabled: false,
    busy: false,
    lastResult: null,
  };

  async function mount10TypeStudio() {
    const vr = $("view-root");
    if (!vr || !vr.textContent.includes("Owner Command Studio")) return;
    if ($("v37-10type-studio")) return;

    const stack = vr.querySelector(".stack") || vr;
    const card = document.createElement("div");
    card.id = "v37-10type-studio";
    card.className = "v37-gen-card";
    card.innerHTML = `<div class="muted small">⏳ Loading 10-Type × L1–L4 Question Generator...</div>`;
    stack.prepend(card);

    if (!_meta) {
      try {
        _meta = await api("/api/owner/v37/aiquestions/meta");
        _state.mixMode = _meta.mix_mode || "mixed";
        _state.subject = _meta.focus_subject || "Physics";
        _state.dailyTarget = Number(_meta.daily_target || 100);
        _state.autoEnabled = !!_meta.enabled;
      } catch (err) {
        card.innerHTML = `<div class="small" style="color:#ef4444">❌ ${esc(err.message)}</div>`;
        return;
      }
    }

    function draw() {
      if (!$("v37-10type-studio") || !_meta) return;
      const subjsMap = _meta.subjects || {};
      const subjNames = Object.keys(subjsMap);
      const chaps = subjsMap[_state.subject] || [];
      if (_state.chapter && !chaps.includes(_state.chapter)) _state.chapter = "";
      const typesList = _meta.types || [];
      const res = _state.lastResult;

      card.innerHTML = `
        <div class="row-between" style="flex-wrap:wrap;gap:8px">
          <div>
            <div class="bold" style="font-size:16px">🧬 10-Type × L1–L4 AI Question Engine (v37.1)</div>
            <div class="muted xs">Mixed / Single Subject · Chapter Picker · Custom Target &amp; Count · NCERT + Web Grounded</div>
          </div>
          <span class="badge badge-pass">LIVE QB: ${Number(_meta.live_qb_count || 0).toLocaleString("en-IN")} Qs</span>
        </div>

        <div class="v37-grid-2">
          <div class="v37-field">
            <span class="v37-lbl">1. Generation Mode</span>
            <select class="input" id="v37-sel-mode">
              <option value="mixed" ${_state.mixMode === "mixed" ? "selected" : ""}>🔀 Mixed Mode (All Active Subjects)</option>
              <option value="single" ${_state.mixMode === "single" ? "selected" : ""}>📘 Single Subject Focus</option>
            </select>
          </div>
          <div class="v37-field">
            <span class="v37-lbl">2. Subject (All 7)</span>
            <select class="input" id="v37-sel-subj">
              ${subjNames.map((s) => `<option value="${esc(s)}" ${s === _state.subject ? "selected" : ""}>${esc(s)}</option>`).join("")}
            </select>
          </div>
          <div class="v37-field">
            <span class="v37-lbl">3. Chapter (${chaps.length} Available)</span>
            <select class="input" id="v37-sel-chap">
              <option value="">🎲 All / Random Chapters (${chaps.length})</option>
              ${chaps.map((c) => `<option value="${esc(c)}" ${c === _state.chapter ? "selected" : ""}>${esc(c)}</option>`).join("")}
            </select>
          </div>
          <div class="v37-field">
            <span class="v37-lbl">4. Question Type (1–10)</span>
            <select class="input" id="v37-sel-type">
              <option value="0" ${_state.typeId === "0" ? "selected" : ""}>✨ All 10 Types Balanced (L1–L4)</option>
              ${typesList.map((t) => `<option value="${t.id}" ${String(t.id) === _state.typeId ? "selected" : ""}>Type ${t.id}: ${esc(t.name)} (${esc(t.default_level)})</option>`).join("")}
            </select>
          </div>
          <div class="v37-field">
            <span class="v37-lbl">5. Level &amp; Custom Count (1–25)</span>
            <div style="display:flex;gap:8px">
              <select class="input" id="v37-sel-lvl" style="flex:1">
                <option value="AUTO" ${_state.level === "AUTO" ? "selected" : ""}>Auto L1–L4</option>
                <option value="L1" ${_state.level === "L1" ? "selected" : ""}>L1 · Foundation</option>
                <option value="L2" ${_state.level === "L2" ? "selected" : ""}>L2 · NTA Standard</option>
                <option value="L3" ${_state.level === "L3" ? "selected" : ""}>L3 · High-Yield</option>
                <option value="L4" ${_state.level === "L4" ? "selected" : ""}>L4 · Ranker / Adv</option>
              </select>
              <input type="number" min="1" max="25" class="input" id="v37-inp-cnt" value="${_state.customCount}" style="width:86px;text-align:center;font-weight:800" title="Custom question count (1-25)" />
            </div>
          </div>
          <div class="v37-field">
            <span class="v37-lbl">6. Custom Daily Target &amp; Auto-Gen</span>
            <div style="display:flex;gap:8px">
              <input type="number" min="5" max="10000" class="input" id="v37-inp-tgt" value="${_state.dailyTarget}" style="width:100px;text-align:center;font-weight:800" />
              <button type="button" class="btn btn-soft btn-sm" id="v37-save-cfg" style="flex:1">${_state.autoEnabled ? "⏸️ Pause Auto" : "▶️ Start Auto"}</button>
            </div>
          </div>
        </div>

        <button type="button" class="btn btn-primary" id="v37-run-gen" ${_state.busy ? "disabled" : ""}>
          ${_state.busy ? "⏳ Generating & 3-Way Verifying..." : `⚡ Generate ${_state.customCount} Verified Qs (${_state.mixMode === "mixed" ? "Mixed" : _state.subject})`}
        </button>

        ${res && res.ok ? `
          <div class="v37-preview-box">
            <div class="row-between" style="flex-wrap:wrap;gap:6px">
              <span class="bold small" style="color:#10b981">✅ Saved ${res.verified_saved ?? res.saved ?? 0} Verified Qs</span>
              <span class="xs muted">${esc((res.logs || []).join(" · ") || `${res.subject || ""} · ${res.chapter || ""}`)}</span>
            </div>
            ${(res.items || []).slice(0, 3).map((it) => `
              <div style="border-top:1px solid var(--border);padding-top:8px;display:flex;flex-direction:column;gap:4px">
                <div class="xs bold" style="color:var(--primary)">[${esc(it.level)} · ${esc(it.type_name)}]</div>
                <div style="font-weight:600;white-space:pre-line">${esc(it.question_text)}</div>
                <div class="xs bold" style="color:#10b981">Correct: (${esc(it.correct_option)}) ${esc(it.options["ABCD".indexOf(it.correct_option)] || "")}</div>
                <div class="xs muted" style="white-space:pre-line">${esc(it.explanation)}</div>
              </div>`).join("")}
          </div>` : ""}`;

      $("v37-sel-mode").onchange = (e) => { _state.mixMode = e.target.value; draw(); };
      $("v37-sel-subj").onchange = (e) => { _state.subject = e.target.value; _state.chapter = ""; draw(); };
      $("v37-sel-chap").onchange = (e) => { _state.chapter = e.target.value; };
      $("v37-sel-type").onchange = (e) => { _state.typeId = e.target.value; };
      $("v37-sel-lvl").onchange = (e) => { _state.level = e.target.value; };
      $("v37-inp-cnt").oninput = (e) => {
        const v = parseInt(e.target.value || "5", 10);
        if (!isNaN(v)) _state.customCount = Math.max(1, Math.min(25, v));
      };
      $("v37-inp-tgt").oninput = (e) => {
        const v = parseInt(e.target.value || "100", 10);
        if (!isNaN(v)) _state.dailyTarget = Math.max(5, Math.min(10000, v));
      };

      $("v37-save-cfg").onclick = async () => {
        try {
          const nextAuto = !_state.autoEnabled;
          await api("/api/owner/v37/aiquestions/config", {
            method: "POST",
            body: {
              enabled: nextAuto,
              daily_target: _state.dailyTarget,
              mix_mode: _state.mixMode,
              focus_subject: _state.subject,
            },
          });
          _state.autoEnabled = nextAuto;
          toast(nextAuto ? `🟢 Auto-Gen STARTED (Target: ${_state.dailyTarget} Qs)!` : "⏸️ Auto-Gen Paused.");
          draw();
        } catch (err) { toast("❌ " + err.message); }
      };

      $("v37-run-gen").onclick = async () => {
        _state.busy = true;
        draw();
        try {
          const out = await api("/api/owner/v37/aiquestions/generate", {
            method: "POST",
            body: {
              mix_mode: _state.mixMode,
              subject: _state.subject,
              chapter: _state.chapter,
              type_id: Number(_state.typeId || 0),
              level: _state.level,
              count: Number(_state.customCount || 5),
            },
          });
          _state.lastResult = out;
          const added = Number(out.verified_saved ?? out.saved ?? 0);
          _meta.live_qb_count = Number(_meta.live_qb_count || 0) + added;
          toast(`✅ Generated & 3-Way Verified ${added} questions!`);
        } catch (err) {
          toast("❌ " + err.message);
        } finally {
          _state.busy = false;
          draw();
        }
      };
    }

    draw();
  }

  let rafQ = false;
  function tick() {
    if (rafQ) return;
    rafQ = true;
    requestAnimationFrame(() => {
      rafQ = false;
      scanStepExplanations();
      mount10TypeStudio();
    });
  }

  new MutationObserver(tick).observe(document.body, { childList: true, subtree: true });
  tick();
})();
