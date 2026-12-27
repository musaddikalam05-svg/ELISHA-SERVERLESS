/* ✨ ELISHA ACADEMY v67.0 — QOTD Pro
   - Compact 1-row QOTD Bar on Home + Separate Who Answered Icon Button (exact video_2.mp4!)
   - Smooth Spring-Scale Popup Modal on tap + Nested Who Answered Modal with % bars & avatars
   - Strict 9 PM–9 AM Time-Up Privacy Rule preserved 100% for unattempted non-owner users!
*/
(() => {
  "use strict";

  if (window.__ELISHA_QOTD_PRO_V62__) return;
  window.__ELISHA_QOTD_PRO_V62__ = true;

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;

  const ICO = {
    bulb:   `<svg viewBox="0 0 24 24"><path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/><path d="M9 18h6"/><path d="M10 22h4"/></svg>`,
    clock:  `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/></svg>`,
    users:  `<svg viewBox="0 0 24 24"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
    spark:  `<svg viewBox="0 0 24 24"><path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3L12 3Z"/></svg>`,
    check:  `<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>`,
    chevR:  `<svg viewBox="0 0 24 24"><path d="m9 18 6-6-6-6"/></svg>`,
    close:  `<svg viewBox="0 0 24 24"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>`,
  };
  const svg = (k, sm = false) => `<span class="q62-ico ${sm ? "q62-ico-sm" : ""}">${ICO[k] || ICO.bulb}</span>`;

  let _qotd = null;
  let _isOwner = false;
  let _selected = null;
  let _submitting = false;
  let _aiExp = null;
  let _aiLoading = false;
  let _bootFetched = false;
  let _modalOpen = false;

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
      credentials: "same-origin",
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) throw new Error(data.error || `Error (${res.status})`);
    return data;
  }

  function _splitMatchItems(block) {
    const clean = String(block || "").replace(/\s+/g, " ").trim();
    if (!clean) return [];
    let items = clean.split(/(?=(?:^|\s)\(?[1-6][.)]\s)/).map((s) => s.trim()).filter(Boolean);
    if (items.length >= 2) return items;
    items = clean.split(/(?=(?:^|\s)\(?[A-FP-T][.)]\s)/).map((s) => s.trim()).filter(Boolean);
    if (items.length >= 2) return items;
    items = clean.split(/(?=(?:^|\s)\(?(?:iv|v|iii|ii|i)[.)]\s)/i).map((s) => s.trim()).filter(Boolean);
    if (items.length >= 2) return items;
    return String(block || "").split(/\r?\n+/).map((s) => s.trim()).filter(Boolean);
  }

  function formatStemHtml(rawText) {
    const raw = String(rawText || "").trim();
    if (!raw) return "";

    // 1. Assertion (A) / Reason (R) with crisp colored pills (exact video_2.mp4 look!)
    const mAR = raw.match(/Assertion\s*\(?A\)?\s*:\s*([\s\S]+?)\s*Reason\s*\(?R\)?\s*:\s*([\s\S]+)/i);
    if (mAR) {
      const intro = raw.slice(0, raw.search(/Assertion/i)).trim();
      return `
        ${intro ? `<div>${esc(intro)}</div>` : ""}
        <div class="q67-ar-line"><span class="q67-ar-pill a">Assertion (A)</span>${esc(mAR[1].trim())}</div>
        <div class="q67-ar-line"><span class="q67-ar-pill r">Reason (R)</span>${esc(mAR[2].trim())}</div>
      `;
    }

    // 2. Statement I / II ...
    if (/Statement\s*I\s*:/i.test(raw)) {
      const parts = raw.split(/(?=Statement\s*(?:I|II|III|IV|V|1|2|3|4)\s*:)/i).map((s) => s.trim()).filter(Boolean);
      return parts.map((p) => {
        const ms = p.match(/^(Statement\s*(?:I|II|III|IV|V|1|2|3|4))\s*:\s*([\s\S]+)/i);
        if (ms) return `<div class="q67-ar-line"><span class="q67-ar-pill s">${esc(ms[1])}</span>${esc(ms[2].trim())}</div>`;
        return `<div>${esc(p)}</div>`;
      }).join("");
    }

    // 3. Match Column-I / List-I with Column-II / List-II
    const col1Matches = [...raw.matchAll(/(?:Column|List)[\s-]*(?:I|1)\s*:/gi)];
    const col2Matches = [...raw.matchAll(/(?:Column|List)[\s-]*(?:II|2)\s*:/gi)];
    if (col1Matches.length && col2Matches.length) {
      const m2 = col2Matches[col2Matches.length - 1];
      const m1 = [...col1Matches].reverse().find((m) => m.index < m2.index);
      if (m1) {
        const intro = raw.slice(0, m1.index).trim();
        const leftRaw = raw.slice(m1.index + m1[0].length, m2.index).trim();
        let rightAndFoot = raw.slice(m2.index + m2[0].length).trim();
        let footer = "";
        const mFoot = rightAndFoot.match(/\s*((?:Choose|Select|Find|Identify)\s+the\s+correct[\s\S]*)$/i);
        if (mFoot) {
          footer = mFoot[1].trim();
          rightAndFoot = rightAndFoot.slice(0, mFoot.index).trim();
        }
        const leftItems = _splitMatchItems(leftRaw);
        const rightItems = _splitMatchItems(rightAndFoot);
        const nRows = Math.max(leftItems.length, rightItems.length);
        if (nRows >= 2 && nRows <= 8) {
          const h1 = /List/i.test(m1[0]) ? "List I" : "Column I";
          const h2 = /List/i.test(m2[0]) ? "List II" : "Column II";
          let rows = "";
          for (let i = 0; i < nRows; i++) {
            rows += `<tr><td>${esc(leftItems[i] || "")}</td><td>${esc(rightItems[i] || "")}</td></tr>`;
          }
          return `
            ${intro ? `<div>${esc(intro)}</div>` : ""}
            <table class="q62-match-tbl"><thead><tr><th>${h1}</th><th>${h2}</th></tr></thead><tbody>${rows}</tbody></table>
            ${footer ? `<div class="q62-match-footer">${esc(footer)}</div>` : ""}
          `;
        }
      }
    }

    return `<div>${esc(raw).replace(/\r?\n/g, "<br/>")}</div>`;
  }

  function _cleanMathText(s) {
    return String(s || "")
      .replace(/i\s*\*\s*X_B/gi, "i · χ_B")
      .replace(/i\s*\*\s*Kb\s*\*\s*m/gi, "i · Kb · m")
      .replace(/i\s*\*\s*Kf\s*\*\s*m/gi, "i · Kf · m")
      .replace(/i\s*\*\s*CRT/gi, "i · C · R · T")
      .replace(/\s*\*\s*/g, " × ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function renderStructuredExplanation(q) {
    const rawWhy = _aiExp ? String(_aiExp.why_correct || "") : String(q.explanation || "");
    const rawConcept = _aiExp ? String(_aiExp.concept || "") : "";
    const rawRemember = _aiExp ? String(_aiExp.remember || "") : "";
    const rawOthers = (_aiExp && Array.isArray(_aiExp.why_others_wrong)) ? _aiExp.why_others_wrong : [];
    const text = _cleanMathText(rawWhy);

    if (!text && !rawConcept) {
      return `
        <div class="q62-exp-box">
          <div class="q62-exp-hdr">
            <span class="q62-exp-kicker">EXPLANATION</span>
            <button type="button" class="q62-foot-btn" id="q67-ai-btn" ${_aiLoading ? "disabled" : ""}>${svg("spark", true)}<span>${_aiLoading ? "Explaining..." : "AI Deep Explain"}</span></button>
          </div>
          <div class="q62-exp-row">Correct answer is <b>Option ${esc(q.correct_option || "")}</b>.</div>
        </div>
      `;
    }

    const markerRe = /(?:^|\s)(Given|Find|Concept|Formula|Step\s*\d+|Why Other Options(?:\s+are)?\s+Incorrect|Answer)\s*:/gi;
    const found = [...text.matchAll(markerRe)];
    const blocks = [];
    const parsedWrongOpts = [];

    if (found.length >= 2) {
      for (let i = 0; i < found.length; i++) {
        const lbl = found[i][1].trim();
        const start = found[i].index + found[i][0].length;
        const end = (i + 1 < found.length) ? found[i + 1].index : text.length;
        const body = text.slice(start, end).trim();
        if (!body) continue;
        if (/Why Other Options/i.test(lbl)) {
          body.split(/(?:•|\s+(?=Option\s*\(?[A-D]\)?:))/i).map((x) => x.trim()).filter((x) => x.length > 4)
            .forEach((it) => parsedWrongOpts.push(it.replace(/^•\s*/, "")));
        } else {
          blocks.push({ lbl, body });
        }
      }
    } else {
      const sents = text.split(/(?<=[.!?])\s+(?=[A-Z])/).map((s) => s.trim()).filter(Boolean);
      if (sents.length) blocks.push({ lbl: "Concept", body: sents[0] });
      sents.slice(1, 5).forEach((s, idx) => blocks.push({ lbl: `Point ${idx + 1}`, body: s }));
    }

    const cleanApiOthers = rawOthers
      .map((x) => String(x || "").trim())
      .filter((x) => x && !/does not satisfy the exact ncert principle/i.test(x));
    const finalWrongOpts = parsedWrongOpts.length ? parsedWrongOpts : cleanApiOthers;

    return `
      <div class="q62-exp-box">
        <div class="q62-exp-hdr">
          <span class="q62-exp-kicker">EXPLANATION</span>
          <button type="button" class="q62-foot-btn" id="q67-ai-btn" ${_aiLoading || _aiExp ? "disabled" : ""}>
            ${svg("spark", true)}<span>${_aiLoading ? "Explaining..." : (_aiExp ? "AI Explained ✓" : "AI Deep Explain")}</span>
          </button>
        </div>
        ${rawConcept && !blocks.some((b) => /concept/i.test(b.lbl)) ? `<div class="q62-exp-row"><span class="q62-exp-tag">Concept</span>${esc(rawConcept)}</div>` : ""}
        <div class="q62-exp-grid">
          ${blocks.map((b) => `<div class="q62-exp-row"><span class="q62-exp-tag ${/^Step|^Point/i.test(b.lbl) ? "step" : ""}">${esc(b.lbl)}</span>${esc(b.body)}</div>`).join("")}
          ${finalWrongOpts.length ? `
            <div class="q62-exp-row">
              <div style="margin-bottom:5px"><span class="q62-exp-tag wrong">Why Others Are Incorrect</span></div>
              ${finalWrongOpts.map((w) => `<div style="margin-top:3px">• ${esc(w)}</div>`).join("")}
            </div>` : ""}
        </div>
        ${rawRemember ? `<div class="q62-exp-tip"><b>Key Takeaway:</b> ${esc(rawRemember)}</div>` : ""}
      </div>
    `;
  }

  function formatCountdownShort(sec) {
    const s = Math.max(0, Number(sec || 0));
    const h = Math.floor(s / 3600);
    const m = Math.max(1, Math.floor((s % 3600) / 60));
    return h > 0 ? `${h}h ${m}m` : `${m}m`;
  }

  function _closeAnimated(el, cb) {
    if (!el || el.classList.contains("hidden")) return;
    el.classList.add("is-closing");
    setTimeout(() => {
      el.classList.remove("is-closing");
      el.classList.add("hidden");
      if (cb) cb();
    }, 175);
  }

  function closeQotdModal() {
    _modalOpen = false;
    _closeAnimated($("q67-qotd-backdrop"));
  }

  function openQotdModal() {
    if (!_qotd) return;
    const winOpen = _qotd.window_open !== false;
    const done = !!_qotd.attempted;
    if (!!_qotd.closed_hidden || (!winOpen && !done && !_isOwner)) return;
    _modalOpen = true;
    renderQotdModal();
  }

  function renderQotdModal() {
    if (!_modalOpen || !_qotd) return;
    let bd = $("q67-qotd-backdrop");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "q67-qotd-backdrop";
      bd.addEventListener("click", (e) => { if (e.target === bd) closeQotdModal(); });
      document.body.appendChild(bd);
    }
    bd.classList.remove("hidden", "is-closing");

    const q = _qotd;
    const winOpen = q.window_open !== false;
    const done = !!q.attempted;
    const showSolution = done || (!winOpen && _isOwner);
    const canSeeWho = done || _isOwner;
    const opts = [["A", q.option_a], ["B", q.option_b], ["C", q.option_c], ["D", q.option_d]];

    bd.innerHTML = `
      <div class="q67-modal" role="dialog" aria-modal="true">
        <div class="q67-m-head">
          <div style="min-width:0">
            <div class="q67-m-title">Question of the Day</div>
            <div class="q67-m-sub">${esc(q.subject || "NEET")} · ${esc(q.chapter || "Daily Pick")} · ${winOpen ? `${formatCountdownShort(q.next_event_sec)} left` : "Closed · Next 9 AM IST"}</div>
          </div>
          <button type="button" class="q67-m-x" id="q67-m-close" aria-label="Close">${svg("close", true)}</button>
        </div>

        <div class="q67-m-body">
          <div class="q62-stem">${formatStemHtml(q.question_text)}</div>

          <div class="q62-opts">
            ${opts.map(([k, txt]) => {
              let cls = "";
              let isYou = done && k === q.selected_option;
              let keyInner = k;
              if (showSolution) {
                if (k === q.correct_option) { cls = "correct"; keyInner = "✓"; }
                else if (isYou) { cls = "wrong"; keyInner = "✕"; }
              } else if (_selected === k) {
                cls = "sel";
              }
              return `
                <button type="button" class="q62-opt ${cls}" data-q67-opt="${k}" ${showSolution || _submitting ? "disabled" : ""}>
                  <span class="q62-opt-key">${keyInner}</span>
                  <span style="flex:1">${esc(txt)}</span>
                  ${isYou ? `<span class="q67-you-tag">You</span>` : ""}
                </button>`;
            }).join("")}
          </div>

          ${!showSolution ? `
            <button type="button" class="q62-lock-btn" id="q67-submit-btn" ${!_selected || _submitting ? "disabled" : ""}>
              ${_submitting ? "Checking answer..." : "Lock in Answer"}
            </button>
          ` : `
            ${canSeeWho ? `
              <button type="button" class="q67-see-who-btn" id="q67-who-btn">
                ${svg("users", true)}<span>See who answered${Number(q.who_count || 0) > 0 ? ` (${Number(q.who_count)})` : ""}</span>
              </button>
            ` : ""}
            ${renderStructuredExplanation(q)}
          `}
        </div>
      </div>
    `;

    $("q67-m-close").onclick = closeQotdModal;

    bd.querySelectorAll("[data-q67-opt]").forEach((btn) => {
      btn.onclick = () => {
        if (showSolution || _submitting) return;
        _selected = btn.getAttribute("data-q67-opt");
        renderQotdModal();
      };
    });

    $("q67-submit-btn")?.addEventListener("click", async () => {
      if (!_selected || _submitting) return;
      _submitting = true;
      renderQotdModal();
      try {
        const res = await api("/api/qotd/answer", { method: "POST", body: { option: _selected } });
        _qotd = Object.assign({}, _qotd, {
          attempted: true,
          selected_option: _selected,
          correct_option: res.correct_option || _qotd.correct_option,
          is_correct: !!res.is_correct,
          points: Number(res.points || 0),
          explanation: res.explanation || _qotd.explanation,
          who_count: Number(_qotd.who_count || 0) + 1,
        });
        toast(res.is_correct ? "Correct! +4 points" : `Incorrect (−1). Answer: Option ${res.correct_option}`);
        paintQotdBar();
      } catch (err) {
        toast(err.message);
      } finally {
        _submitting = false;
        renderQotdModal();
      }
    });

    $("q67-ai-btn")?.addEventListener("click", async () => {
      if (_aiLoading || _aiExp) return;
      _aiLoading = true;
      renderQotdModal();
      try {
        _aiExp = await api("/api/ai/explain", { method: "POST", body: { question_id: Number(_qotd.id || 0) } });
      } catch (err) {
        toast(err.message);
      } finally {
        _aiLoading = false;
        renderQotdModal();
      }
    });

    $("q67-who-btn")?.addEventListener("click", openWhoAnsweredModal);
  }

  async function openWhoAnsweredModal() {
    let bd = $("q62-who-backdrop");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "q62-who-backdrop";
      bd.addEventListener("click", (e) => { if (e.target === bd) _closeAnimated(bd); });
      document.body.appendChild(bd);
    }
    bd.classList.remove("hidden", "is-closing");
    bd.innerHTML = `
      <div class="q62-who-modal">
        <div class="q62-who-head">
          <div>
            <div class="q67-m-title">Who answered</div>
            <div class="q67-m-sub">Question of the Day</div>
          </div>
          <button type="button" class="q67-m-x" id="q62-who-x">${svg("close", true)}</button>
        </div>
        <div class="q62-who-body"><div class="loader-wrap"><div class="spinner"></div></div></div>
      </div>`;
    $("q62-who-x").onclick = () => _closeAnimated(bd);

    try {
      const data = await api("/api/qotd/who_answered");
      if (!data.can_view_answers) {
        bd.querySelector(".q62-who-body").innerHTML = `<div class="muted small" style="text-align:center;padding:24px">Attempt today's Question of the Day first to see who answered.</div>`;
        return;
      }
      const opts = data.options || [];
      const totA = Number(data.total_answered || 0);
      const totC = Number(data.total_correct || 0);
      bd.querySelector(".q62-who-body").innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;font-size:13.5px;font-weight:800;padding:0 2px">
          <span style="color:var(--text)">${totA} student${totA === 1 ? "" : "s"} answered</span>
          <span style="color:#059669">${totC} got it right</span>
        </div>
        ${opts.map((o) => {
          const pct = Number(o.percent ?? o.pct ?? 0);
          const cnt = Number(o.count || 0);
          return `
            <div class="q62-who-opt ${o.is_correct ? "is-cor" : ""}">
              <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:10px">
                <div style="display:flex;align-items:flex-start;gap:9px;min-width:0;flex:1">
                  <span class="q62-opt-key" style="${o.is_correct ? "background:#10b981;border-color:#10b981;color:#fff" : ""}">${o.is_correct ? "✓" : esc(o.key)}</span>
                  <div style="font-size:13px;font-weight:600;color:var(--text);line-height:1.4;padding-top:3px">${esc(o.text || `Option ${o.key}`)}</div>
                </div>
                <span style="font-size:12.5px;font-weight:800;color:${o.is_correct ? "#059669" : "var(--muted)"};flex-shrink:0;padding-top:3px">${pct}%</span>
              </div>
              <div class="q67-who-bar"><div class="q67-who-fill" style="width:${Math.max(0, Math.min(100, pct))}%"></div></div>
              <div style="font-size:11.5px;font-weight:700;color:${o.is_correct ? "#059669" : "var(--muted)"}">${cnt} answer${cnt === 1 ? "" : "s"}</div>
              ${(o.users || []).length ? `
                <div style="display:flex;flex-direction:column;gap:4px">
                  ${o.users.map((u) => `
                    <div class="q62-who-user">
                      <div class="q62-who-av">${u.avatar_url ? `<img data-el-avatar="${esc(u.avatar_url)}" alt="" />` : esc((u.name || "S")[0])}</div>
                      <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(u.name || "Scholar")}</span>
                      <span class="q67-tick-circ ${o.is_correct ? "ok" : "no"}">${o.is_correct ? "✓" : "✕"}</span>
                    </div>
                  `).join("")}
                </div>
              ` : ""}
            </div>
          `;
        }).join("")}
      `;
    } catch (err) {
      bd.querySelector(".q62-who-body").innerHTML = `<div class="muted small" style="padding:20px">${esc(err.message)}</div>`;
    }
  }

  function paintQotdBar() {
    const wrap = $("home-qotd-card");
    if (!wrap || !_qotd) return;

    const q = _qotd;
    const winOpen = q.window_open !== false;
    const done = !!q.attempted;
    const closedHidden = !!q.closed_hidden || (!winOpen && !done && !_isOwner);

    wrap.dataset.q62Managed = "1";

    // 1) STRICT TIME-UP 1-LINE BAR (Closed 9 PM – 9 AM & Unattempted & Non-owner)
    if (closedHidden) {
      wrap.innerHTML = `
        <div class="q62-closed-line">
          <div class="q62-closed-left">
            <div class="q62-closed-ico">${svg("clock", true)}</div>
            <div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
              <b>Question of the Day closed (9:00 PM)</b> · Next drops at 9:00 AM IST
            </div>
          </div>
          <span class="q62-closed-pill">In ${formatCountdownShort(q.next_event_sec)}</span>
        </div>
      `;
      return;
    }

    // 2) COMPACT 1-ROW HOME BAR + SEPARATE WHO ANSWERED ICON BUTTON (exact video_2.mp4!)
    const canSeeWho = done || _isOwner;
    const statusPill = done
      ? `<span class="q62-pill ${q.is_correct ? "ok" : "wrong"}">${q.is_correct ? "✓ Correct" : "✕ Wrong"}</span>`
      : (!winOpen && _isOwner
        ? `<span class="q62-pill owner">Owner · Closed</span>`
        : `<span class="q62-pill open">${formatCountdownShort(q.next_event_sec)} left</span>`);

    wrap.innerHTML = `
      <div class="q67-home-row">
        <button type="button" class="q67-bar" id="q67-open-modal-btn">
          <div class="q67-bar-left">
            <div class="q67-bar-ico">${svg("bulb")}</div>
            <div class="q67-bar-title">Question of<br/>the Day</div>
          </div>
          <div class="q67-bar-right">
            ${statusPill}
            <span class="q67-view-link"><span>${done || !winOpen ? "View" : "Solve"}</span>${svg("chevR", true)}</span>
          </div>
        </button>
        ${canSeeWho ? `
          <button type="button" class="q67-who-sq" id="q67-bar-who-btn" title="Who answered">
            ${svg("users")}
            ${Number(q.who_count || 0) > 0 ? `<span class="q67-who-cnt">${Number(q.who_count)}</span>` : ""}
          </button>
        ` : ""}
      </div>
    `;

    $("q67-open-modal-btn")?.addEventListener("click", openQotdModal);
    $("q67-bar-who-btn")?.addEventListener("click", (e) => { e.stopPropagation(); openWhoAnsweredModal(); });
  }

  async function syncAndMount() {
    const wrap = $("home-qotd-card");
    if (!wrap) return;
    if (wrap.dataset.q62Managed === "1" && _qotd) return;

    try {
      if (!_bootFetched || !_qotd) {
        _bootFetched = true;
        const boot = (typeof window.__ELISHA_GET_BOOT__ === "function")
          ? await window.__ELISHA_GET_BOOT__(false)
          : await api("/api/boot");
        if (boot && boot.qotd) {
          _qotd = boot.qotd;
          _isOwner = !!(boot.user && boot.user.is_owner);
        }
      }
    } catch (_) {}

    if (_qotd) paintQotdBar();
  }

  window.__ELISHA_REFRESH_QOTD_V62__ = async () => {
    _bootFetched = false;
    _qotd = null;
    _aiExp = null;
    _selected = null;
    const wrap = $("home-qotd-card");
    if (wrap) delete wrap.dataset.q62Managed;
    await syncAndMount();
  };

  function bootLoop() {
    syncAndMount();
    setTimeout(syncAndMount, 700);
    if (typeof MutationObserver !== "undefined") {
      let t = 0;
      new MutationObserver(() => {
        if (t) return;
        t = setTimeout(() => { t = 0; syncAndMount(); }, 160);
      }).observe(document.body, { childList: true, subtree: true });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bootLoop);
  else bootLoop();
})();
