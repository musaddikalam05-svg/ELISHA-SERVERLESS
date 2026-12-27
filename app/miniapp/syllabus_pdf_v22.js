/* ✨ELISHA ACADEMY v22.1 — Owner-Only Smart AI Syllabus PDF / Image / Text -> NTA Mock Test Builder */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  const SUBJECTS = ["Physics", "Chemistry", "Botany", "Zoology", "Mathematics"];
  const SUBJ_META = {
    Physics:   { ico: "⚡", col: "#38bdf8" },
    Chemistry: { ico: "⚗️", col: "#fbbf24" },
    Botany:    { ico: "🌿", col: "#34d399" },
    Zoology:   { ico: "🫀", col: "#f472b6" },
    Mathematics: { ico: "📐", col: "#818cf8" },
  };

  let _ownerActiveSubTab = "dashboard";
  let _inOwnerPrev = false;
  let _inputMode = "file";        // file (PDF + Image) | paste
  let _useSmartAI = true;
  let _autoCreateMode = true;
  let _strictSyllabus = false;
  let _overwriteMode = true;
  let _defaultLocked = false;
  let _defaultPriceInr = 0;
  let _aiStatus = null;
  let _pasteDraft = "";
  let _pendingPreviews = [];
  let _busy = false;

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
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 3200);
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

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const res = String(reader.result || "");
        const idx = res.indexOf(",");
        resolve(idx >= 0 ? res.slice(idx + 1) : res);
      };
      reader.onerror = () => reject(new Error("Could not read file"));
      reader.readAsDataURL(file);
    });
  }

  document.addEventListener("click", (e) => {
    const btn = e.target && e.target.closest ? e.target.closest("button, .pill, .tab-pill") : null;
    if (!btn) return;
    const vr = $("view-root");
    if (!vr || !vr.contains(btn) || !vr.textContent.includes("Owner Command Studio")) return;
    const t = (btn.textContent || "").trim();
    if (t.includes("Tests")) { _ownerActiveSubTab = "tests"; setTimeout(tick, 40); }
    else if (t.includes("Dashboard") || t.includes("Bot Center") || t.includes("PDFs") || t.includes("Payments") || t.includes("Users") || t.includes("All Activity") || t.includes("Avatars") || t.includes("QOTD")) {
      _ownerActiveSubTab = "other";
      $("v22-syllabus-pdf-studio")?.remove();
    }
  }, true);

  function isOwnerTestsTabStrictlyActive(vr) {
    if (!vr || !vr.textContent.includes("Owner Command Studio")) return false;
    const btns = Array.from(vr.querySelectorAll("button, .pill, .tab-pill"));
    const testsBtn = btns.find((b) => /\bTests\b/i.test(b.textContent || ""));
    if (!testsBtn) return false;
    if (testsBtn.classList.contains("active") || testsBtn.classList.contains("btn-primary") || testsBtn.getAttribute("aria-selected") === "true") {
      return true;
    }
    const cs = getComputedStyle(testsBtn);
    const isWhiteTxt = (cs.color || "").includes("255, 255, 255");
    const hasSolidBg = cs.backgroundColor && cs.backgroundColor !== "rgba(0, 0, 0, 0)" && !cs.backgroundColor.includes("255, 255, 255");
    if (isWhiteTxt && hasSolidBg) return true;
    return _ownerActiveSubTab === "tests";
  }

  function triggerOwnerTestsListRefresh() {
    $("cbt-own-ref")?.click();
  }

  async function mountSyllabusPdfStudio(vr) {
    const inOwner = vr && vr.textContent.includes("Owner Command Studio");
    if (!inOwner) {
      _inOwnerPrev = false;
      _ownerActiveSubTab = "dashboard";
      return;
    }
    if (!_inOwnerPrev) {
      _inOwnerPrev = true;
      _ownerActiveSubTab = "dashboard";
    }
    if (!isOwnerTestsTabStrictlyActive(vr)) {
      $("v22-syllabus-pdf-studio")?.remove();
      return;
    }
    if ($("v22-syllabus-pdf-studio")) return;

    const stack = vr.querySelector(".stack") || vr;
    const panel = document.createElement("div");
    panel.id = "v22-syllabus-pdf-studio";
    panel.className = "v22-pdf-studio";

    const anchor = $("cbt-own-access-panel") || Array.from(stack.children).find((el) => el.classList && el.classList.contains("card"));
    if (anchor) stack.insertBefore(panel, anchor);
    else stack.appendChild(panel);

    if (!_aiStatus) {
      api("/api/owner/v22/syllabus_pdf/ai_status").then((st) => { _aiStatus = st; drawPanel(); }).catch(() => {});
    }

    function drawPanel() {
      const pendingUncreated = _pendingPreviews.filter((x) => !x.created_result);
      const aiLabel = _aiStatus
        ? (_aiStatus.vision_ready
            ? "✨ VISION + SMART AI ACTIVE"
            : (_aiStatus.llm_ready ? "⚡ SMART LLM AI ACTIVE" : "⚡ LOCAL SMART PARSER"))
        : "🤖 SMART AI READY";

      panel.innerHTML = `
        <div class="v22-head">
          <div>
            <div class="v22-title">🤖 Smart AI Syllabus → Auto Mock Test</div>
            <div style="font-size:12px;color:#94a3b8;margin-top:2px">
              Reads text PDFs, scanned/image PDFs, screenshots &amp; pasted syllabus via Gemini Vision + Smart LLM, maps exact <b>quiz_bot.db</b> chapters &amp; never fakes Full Syllabus.
            </div>
          </div>
          <div class="v22-pill-group">
            <span class="v22-ai-pill ${_aiStatus && !_aiStatus.llm_ready ? "local" : ""}">${esc(aiLabel)}</span>
            <span class="v22-owner-pill">👑 OWNER ONLY</span>
          </div>
        </div>

        <div class="v22-mode-tabs">
          <button type="button" class="v22-mtab ${_inputMode === "file" ? "active" : ""}" data-v22-m="file">📄 Upload Syllabus PDF / Screenshot</button>
          <button type="button" class="v22-mtab ${_inputMode === "paste" ? "active" : ""}" data-v22-m="paste">📋 Paste Syllabus Text</button>
        </div>

        ${_inputMode === "file" ? `
          <input type="file" id="v22-pdf-input" accept=".pdf,application/pdf,image/png,image/jpeg,image/webp" multiple style="display:none" />
          <div class="v22-dropzone" id="v22-dropzone">
            <div style="font-size:30px">📄🧠🖼️</div>
            <div style="font-size:14.5px;font-weight:900;color:#ffffff">
              ${_busy ? "🧠 Smart AI Reading Syllabus &amp; Matching Question Bank..." : "Tap to Upload Syllabus PDF(s) or Screenshot(s)"}
            </div>
            <div style="font-size:12px;color:#94a3b8">
              Handles Scanned PDFs, Tables, Multi-PDF Batch &amp; Images · Auto-splits Biology into Botany/Zoology
            </div>
          </div>
        ` : `
          <div class="v22-paste-box">
            <textarea class="v22-paste-ta" id="v22-paste-ta" placeholder="Paste any syllabus message here (e.g. AITS-01 / Practice Test-05: Physics: NLM, WPE | Chemistry: Mole Concept, Thermodynamics | Biology: Cell Cycle, Frog)...">${esc(_pasteDraft)}</textarea>
            <div style="display:flex;justify-content:flex-end;gap:8px">
              <button type="button" class="v22-btn-ghost" id="v22-paste-clr">Clear</button>
              <button type="button" class="v22-btn-primary" id="v22-paste-go" ${_busy ? "disabled" : ""}>
                ${_busy ? "⏳ AI Parsing..." : (_autoCreateMode ? "⚡ AI Parse & Create Mock Test" : "🧠 AI Parse & Preview")}
              </button>
            </div>
          </div>
        `}

        <div class="v22-opts-bar">
          <label class="v22-chk-lbl" title="Use Gemini Vision / Groq / OpenAI Smart AI for deep chapter & DB mapping">
            <input type="checkbox" id="v22-opt-ai" ${_useSmartAI ? "checked" : ""} />
            <span>🧠 Smart AI Mode</span>
          </label>
          <label class="v22-chk-lbl" title="Immediately create Live Mock Test on upload">
            <input type="checkbox" id="v22-opt-auto" ${_autoCreateMode ? "checked" : ""} />
            <span>⚡ Auto-Create</span>
          </label>
          <label class="v22-chk-lbl" title="Pick ONLY chapters from syllabus (never backfill outside chapters)">
            <input type="checkbox" id="v22-opt-strict" ${_strictSyllabus ? "checked" : ""} />
            <span>🎯 Strict Syllabus Only</span>
          </label>
          <label class="v22-chk-lbl">
            <input type="checkbox" id="v22-opt-ovw" ${_overwriteMode ? "checked" : ""} />
            <span>🔄 Update Existing</span>
          </label>
          <label class="v22-chk-lbl">
            <input type="checkbox" id="v22-opt-lock" ${_defaultLocked ? "checked" : ""} />
            <span>🔒 Lock</span>
          </label>
          <div style="display:inline-flex;align-items:center;gap:5px">
            <span style="font-weight:700;color:#94a3b8">₹ Price:</span>
            <input type="number" min="0" class="v22-mini-inp" id="v22-opt-price" value="${_defaultPriceInr}" placeholder="0" />
          </div>
        </div>

        ${_pendingPreviews.length ? `
          <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px">
            <div style="font-size:12.5px;font-weight:800;color:#38bdf8">
              Processed Syllabus Queue (${_pendingPreviews.length})
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              ${pendingUncreated.length ? `<button type="button" class="v22-btn-primary" id="v22-create-all" ${_busy ? "disabled" : ""}>✨ Create All ${pendingUncreated.length} Mock Test${pendingUncreated.length > 1 ? "s" : ""}</button>` : ""}
              <button type="button" class="v22-btn-ghost" id="v22-clear-q">Clear List</button>
            </div>
          </div>

          <div class="v22-results-list">
            ${_pendingPreviews.map((item, idx) => {
              const p = item.parsed;
              const cr = item.created_result;
              const mp = cr ? cr.match_stats : item.match_preview;
              return `
                <div class="v22-parsed-card ${cr ? "done" : ""}">
                  <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px">
                    <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap">
                      <span style="font-size:14px;font-weight:900;color:#ffffff">${esc(p.title)}</span>
                      <span class="v22-badge ai">${esc(p.parser_engine || "⚡ Smart Parser")}</span>
                      ${cr
                        ? `<span class="v22-badge ok">✅ ${cr.updated_existing ? "UPDATED LIVE" : "CREATED LIVE"}</span>`
                        : `<span class="v22-badge info">📝 READY</span>`}
                      ${mp ? `<span class="v22-badge ${mp.total_matched > 0 ? "ok" : "warn"}">🎯 ${mp.total_matched} Matched / ${mp.total_selected} Qs</span>` : ""}
                    </div>
                    <div style="display:flex;align-items:center;gap:6px">
                      ${cr ? `<button type="button" class="v22-btn-danger" data-v22-del="${esc(cr.test_id)}" data-v22-idx="${idx}">🗑️ Delete</button>` : ""}
                      ${!cr ? `<button type="button" class="v22-btn-primary" style="padding:5px 11px;font-size:12px" data-v22-one="${idx}" ${_busy ? "disabled" : ""}>✨ Create</button>` : ""}
                    </div>
                  </div>

                  ${cr ? `
                    <div style="font-size:12px;color:#cbd5e1;display:flex;flex-wrap:wrap;gap:10px">
                      <span>📄 ${cr.total_questions} Qs · Score upto <b>${cr.max_marks}</b> (+4/-1/0) · ${cr.duration_minutes} Mins</span>
                      <span>· ${cr.is_locked ? `🔒 Locked (₹${cr.price_inr})` : "🔓 Free & Live"}</span>
                    </div>
                    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:6px;font-size:11.5px;color:#cbd5e1">
                      ${SUBJECTS.map((s) => {
                        const ps = (mp && mp.per_subject && mp.per_subject[s]) || {};
                        const chs = (cr.sections && cr.sections[s]) || [];
                        return `<div style="background:rgba(2,6,23,0.45);padding:7px 9px;border-radius:9px;border:1px solid rgba(148,163,184,0.16)">
                          <div style="font-weight:800;color:${SUBJ_META[s].col}">${SUBJ_META[s].ico} ${s} (${ps.selected || 0} Qs · ${ps.matched || 0} matched)</div>
                          <div style="margin-top:3px;color:#94a3b8">${esc(chs.join(", ") || "—")}</div>
                        </div>`;
                      }).join("")}
                    </div>
                  ` : `
                    <div class="v22-field-grid">
                      <label style="display:flex;flex-direction:column;gap:3px">
                        <span style="font-size:10.5px;font-weight:800;color:#94a3b8">TEST TITLE</span>
                        <input class="v22-field-inp" data-ed-f="title" data-ed-i="${idx}" value="${esc(p.title)}" />
                      </label>
                      <label style="display:flex;flex-direction:column;gap:3px">
                        <span style="font-size:10.5px;font-weight:800;color:#94a3b8">BATCH</span>
                        <input class="v22-field-inp" data-ed-f="batch" data-ed-i="${idx}" value="${esc(p.batch)}" />
                      </label>
                      <label style="display:flex;flex-direction:column;gap:3px">
                        <span style="font-size:10.5px;font-weight:800;color:#94a3b8">QUESTIONS</span>
                        <input type="number" min="4" max="300" class="v22-field-inp" data-ed-f="total_questions" data-ed-i="${idx}" value="${p.total_questions}" />
                      </label>
                      <label style="display:flex;flex-direction:column;gap:3px">
                        <span style="font-size:10.5px;font-weight:800;color:#94a3b8">DURATION (MINS)</span>
                        <input type="number" min="10" max="360" class="v22-field-inp" data-ed-f="duration_minutes" data-ed-i="${idx}" value="${p.duration_minutes}" />
                      </label>
                    </div>
                    <div class="v22-subj-grid">
                      ${SUBJECTS.map((s) => {
                        const ps = (mp && mp.per_subject && mp.per_subject[s]) || {};
                        return `<div class="v22-subj-box">
                          <div style="display:flex;justify-content:space-between;font-size:11.5px;font-weight:800;color:${SUBJ_META[s].col}">
                            <span>${SUBJ_META[s].ico} ${s}</span>
                            <span style="color:#94a3b8">${ps.available_matched || 0} Qs in bank</span>
                          </div>
                          <textarea class="v22-subj-ta" data-ed-s="${s}" data-ed-i="${idx}">${esc((p.sections[s] || []).join("\n"))}</textarea>
                        </div>`;
                      }).join("")}
                    </div>
                  `}
                </div>`;
            }).join("")}
          </div>
        ` : ""}`;

      panel.querySelectorAll("[data-v22-m]").forEach((b) => {
        b.onclick = () => { _inputMode = b.dataset.v22M; drawPanel(); };
      });

      const inp = $("v22-pdf-input");
      const dz = $("v22-dropzone");
      if (dz && inp) {
        dz.onclick = () => { if (!_busy) inp.click(); };
        dz.ondragover = (e) => { e.preventDefault(); dz.classList.add("dragover"); };
        dz.ondragleave = () => dz.classList.remove("dragover");
        dz.ondrop = (e) => {
          e.preventDefault();
          dz.classList.remove("dragover");
          if (!_busy && e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
            handleSelectedFiles(Array.from(e.dataTransfer.files));
          }
        };
        inp.onchange = () => {
          const files = Array.from(inp.files || []);
          inp.value = "";
          if (files.length) handleSelectedFiles(files);
        };
      }

      const pasteTa = $("v22-paste-ta");
      if (pasteTa) {
        pasteTa.oninput = (e) => { _pasteDraft = e.target.value || ""; };
      }
      $("v22-paste-clr")?.addEventListener("click", () => { _pasteDraft = ""; drawPanel(); });
      $("v22-paste-go")?.addEventListener("click", () => handlePastedText());

      $("v22-opt-ai").onchange = (e) => { _useSmartAI = !!e.target.checked; };
      $("v22-opt-auto").onchange = (e) => { _autoCreateMode = !!e.target.checked; drawPanel(); };
      $("v22-opt-strict").onchange = (e) => { _strictSyllabus = !!e.target.checked; };
      $("v22-opt-ovw").onchange = (e) => { _overwriteMode = !!e.target.checked; };
      $("v22-opt-lock").onchange = (e) => { _defaultLocked = !!e.target.checked; };
      $("v22-opt-price").oninput = (e) => {
        _defaultPriceInr = Math.max(0, parseInt(e.target.value || "0", 10) || 0);
        if (_defaultPriceInr > 0) { _defaultLocked = true; if ($("v22-opt-lock")) $("v22-opt-lock").checked = true; }
      };

      $("v22-clear-q")?.addEventListener("click", () => { _pendingPreviews = []; drawPanel(); });

      panel.querySelectorAll("[data-ed-f]").forEach((el) => {
        el.oninput = () => {
          const i = Number(el.dataset.edI);
          const f = el.dataset.edF;
          if (!_pendingPreviews[i]) return;
          _pendingPreviews[i].parsed[f] = (f === "total_questions" || f === "duration_minutes") ? Number(el.value || 180) : el.value;
        };
      });
      panel.querySelectorAll("[data-ed-s]").forEach((ta) => {
        ta.oninput = () => {
          const i = Number(ta.dataset.edI);
          const s = ta.dataset.edS;
          if (!_pendingPreviews[i]) return;
          _pendingPreviews[i].parsed.sections[s] = ta.value.split("\n").map((x) => x.trim()).filter(Boolean);
        };
      });

      panel.querySelectorAll("[data-v22-one]").forEach((btn) => {
        btn.onclick = () => createSinglePreview(Number(btn.dataset.v22One));
      });
      $("v22-create-all")?.addEventListener("click", async () => {
        for (let i = 0; i < _pendingPreviews.length; i++) {
          if (!_pendingPreviews[i].created_result) await createSinglePreview(i);
        }
      });
      panel.querySelectorAll("[data-v22-del]").forEach((btn) => {
        btn.onclick = async () => {
          const tid = btn.dataset.v22Del;
          const idx = Number(btn.dataset.v22Idx);
          if (!confirm(`Delete mock test "${_pendingPreviews[idx]?.parsed?.title || tid}"?`)) return;
          try {
            await api("/api/owner/v22/syllabus_pdf/delete", { method: "POST", body: { test_id: tid } });
            _pendingPreviews.splice(idx, 1);
            toast("🗑️ Mock test deleted.");
            drawPanel();
            triggerOwnerTestsListRefresh();
          } catch (err) { toast("❌ " + err.message); }
        };
      });
    }

    async function handlePastedText() {
      const txt = (_pasteDraft || "").trim();
      if (txt.length < 10) { toast("Please paste the syllabus text first."); return; }
      _busy = true;
      drawPanel();
      try {
        const endpoint = _autoCreateMode ? "/api/owner/v22/syllabus_pdf/auto_create" : "/api/owner/v22/syllabus_pdf/preview";
        const res = await api(endpoint, {
          method: "POST",
          body: {
            filename: "pasted_syllabus.txt",
            pasted_text: txt,
            use_ai: _useSmartAI,
            strict_syllabus: _strictSyllabus,
            is_locked: _defaultLocked || _defaultPriceInr > 0,
            price_inr: _defaultPriceInr,
            overwrite_existing: _overwriteMode,
          },
        });
        if (_autoCreateMode) {
          _pendingPreviews.unshift({ filename: "Pasted Syllabus", parsed: res.parsed, match_preview: res.created.match_stats, created_result: res.created });
          toast(`🚀 ${res.created.title} created via ${res.parsed.parser_engine}!`);
          triggerOwnerTestsListRefresh();
        } else {
          _pendingPreviews.unshift({ filename: "Pasted Syllabus", parsed: res.parsed, match_preview: res.match_preview, created_result: null });
          toast(`🧠 Parsed via ${res.parsed.parser_engine}! Review & tap Create.`);
        }
        _pasteDraft = "";
      } catch (err) {
        toast("❌ " + err.message);
      } finally {
        _busy = false;
        drawPanel();
      }
    }

    async function handleSelectedFiles(files) {
      const valid = files.filter((f) => /\.(pdf|png|jpe?g|webp)$/i.test(f.name) || f.type === "application/pdf" || f.type.startsWith("image/"));
      if (!valid.length) { toast("Please select PDF or Image syllabus file(s)."); return; }

      _busy = true;
      drawPanel();
      let createdCount = 0;

      for (const file of valid) {
        try {
          const b64 = await fileToBase64(file);
          const mime = file.type || (file.name.toLowerCase().endsWith(".png") ? "image/png" : (file.name.toLowerCase().endsWith(".pdf") ? "application/pdf" : "image/jpeg"));
          if (_autoCreateMode) {
            const res = await api("/api/owner/v22/syllabus_pdf/auto_create", {
              method: "POST",
              body: {
                filename: file.name,
                mime_type: mime,
                pdf_base64: b64,
                use_ai: _useSmartAI,
                strict_syllabus: _strictSyllabus,
                is_locked: _defaultLocked || _defaultPriceInr > 0,
                price_inr: _defaultPriceInr,
                price_stars: 0,
                allow_pass: false,
                overwrite_existing: _overwriteMode,
              },
            });
            _pendingPreviews.unshift({
              filename: file.name,
              parsed: res.parsed,
              match_preview: res.created.match_stats,
              created_result: res.created,
            });
            createdCount++;
          } else {
            const prev = await api("/api/owner/v22/syllabus_pdf/preview", {
              method: "POST",
              body: { filename: file.name, mime_type: mime, pdf_base64: b64, use_ai: _useSmartAI, strict_syllabus: _strictSyllabus },
            });
            _pendingPreviews.unshift({
              filename: file.name,
              parsed: prev.parsed,
              match_preview: prev.match_preview,
              created_result: null,
            });
          }
          drawPanel();
        } catch (err) {
          toast(`❌ ${file.name}: ${err.message}`);
        }
      }

      _busy = false;
      drawPanel();
      if (createdCount > 0) {
        haptic("medium");
        toast(`🚀 ${createdCount} Live Mock Test${createdCount > 1 ? "s" : ""} created automatically!`);
        triggerOwnerTestsListRefresh();
      } else if (_pendingPreviews.length) {
        toast("🧠 Syllabus parsed! Review & tap Create Mock Test.");
      }
    }

    async function createSinglePreview(idx) {
      const item = _pendingPreviews[idx];
      if (!item || item.created_result) return;
      _busy = true;
      drawPanel();
      try {
        const res = await api("/api/owner/v22/syllabus_pdf/create", {
          method: "POST",
          body: {
            parsed: item.parsed,
            strict_syllabus: _strictSyllabus,
            is_locked: _defaultLocked || _defaultPriceInr > 0,
            price_inr: _defaultPriceInr,
            price_stars: 0,
            allow_pass: false,
            overwrite_existing: _overwriteMode,
          },
        });
        item.created_result = res;
        haptic("medium");
        toast(`✅ ${res.title} is now LIVE!`);
        triggerOwnerTestsListRefresh();
      } catch (err) {
        toast("❌ " + err.message);
      } finally {
        _busy = false;
        drawPanel();
      }
    }

    drawPanel();
  }

  let rafQueued = false;
  function tick() {
    if (rafQueued) return;
    rafQueued = true;
    requestAnimationFrame(() => {
      rafQueued = false;
      const vr = $("view-root");
      if (vr) mountSyllabusPdfStudio(vr);
    });
  }

  const vr = $("view-root");
  if (vr) new MutationObserver(tick).observe(vr, { childList: true, subtree: true });
  tick();
})();
