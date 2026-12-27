/* ✨ELISHA ACADEMY v18.5 — Premium Big-Score Profile Hero & Detailed Level Journey */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  function animateBigNumber(el, endVal, dur = 520) {
    if (!el) return;
    const target = Number(endVal) || 0;
    if (target === 0) { el.textContent = "0"; return; }
    const startTs = performance.now();
    function step(now) {
      const t = Math.min(1, (now - startTs) / dur);
      const eased = 1 - Math.pow(1 - t, 3);
      el.textContent = Math.round(target * eased).toLocaleString("en-IN");
      if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  function parseFallbackFromHero(heroCard) {
    const out = {
      score: 0, right: 0, wrong: 0, acc: 0,
      streak: "0d", bestStreak: "0d",
      questions: 0, today: "0 today",
      mocks: 0, bestMock: "Best: 0",
      lib: 0, bookmarks: "0 bookmarks",
      avSrc: "", name: "Scholar", sub: "",
    };
    if (!heroCard) return out;
    const img = heroCard.querySelector("img");
    if (img) out.avSrc = img.getAttribute("src") || "";
    const txt = heroCard.textContent || "";
    const mRW = txt.match(/(\d[\d,]*)\s*right\s*[·•\-]\s*(\d[\d,]*)\s*wrong/i);
    if (mRW) {
      out.right = Number(mRW[1].replace(/,/g, "")) || 0;
      out.wrong = Number(mRW[2].replace(/,/g, "")) || 0;
    }
    const mAcc = txt.match(/(\d+)%\s*acc/i);
    if (mAcc) out.acc = Number(mAcc[1]) || 0;

    // Extract values from the 4 original stat boxes cleanly
    const boxes = heroCard.querySelectorAll(".stat-box");
    boxes.forEach((bx) => {
      const lbl = (bx.querySelector(".stat-lbl")?.textContent || "").toUpperCase();
      const val = (bx.querySelector(".stat-val")?.textContent || "").trim();
      const sub = (bx.querySelector(".muted")?.textContent || "").trim();
      if (lbl.includes("STREAK")) { out.streak = val; out.bestStreak = sub; }
      else if (lbl.includes("QUESTION")) { out.questions = Number(val.replace(/,/g, "")) || 0; out.today = sub; }
      else if (lbl.includes("MOCK")) { out.mocks = Number(val.replace(/,/g, "")) || 0; out.bestMock = sub; }
      else if (lbl.includes("LIBRARY")) { out.lib = Number(val.replace(/,/g, "")) || 0; out.bookmarks = sub; }
    });
    return out;
  }

  async function upgradeProfileView() {
    const vr = $("view-root");
    if (!vr) return;
    // Detect Profile view reliably via unique elements rendered by renderProfile()
    if (!vr.querySelector("#prof-av-btn") || !vr.textContent.includes("Subject Mastery")) return;
    if (vr.querySelector(".p185-hero")) return; // already upgraded this render!

    const stack = vr.querySelector(":scope > .stack") || vr.firstElementChild;
    if (!stack || stack.children.length < 2) return;

    const oldHero = stack.children[0];
    const oldLevel = stack.children[1];
    if (!oldHero || !oldLevel) return;

    const fb = parseFallbackFromHero(oldHero);

    let b = null;
    try {
      if (typeof window.__ELISHA_GET_BOOT__ === "function") {
        b = await window.__ELISHA_GET_BOOT__(false);
      } else if (typeof window.__ELISHA_GET_CACHED_BOOT__ === "function") {
        b = window.__ELISHA_GET_CACHED_BOOT__();
      }
    } catch (_) {}

    // Guard against tab switch while awaiting
    if (!vr.querySelector("#prof-av-btn") || vr.querySelector(".p185-hero")) return;

    const u = (b && b.user) || {};
    const lvl = (b && b.level) || {
      icon: "⚡", name: "Aspirant", level: 1, total_levels: 12,
      next_icon: "🥉", next_name: "Bronze", progress_pct: 0, remaining_q: 50,
    };
    const appSum = (b && b.app_summary) || {};
    const isOwner = !!u.is_owner;
    const hasPass = !!(u.has_pass || isOwner);

    const dispName = u.first_name || fb.name || "Scholar";
    const handleTxt = u.username ? `@${u.username}` : `Telegram ID ${u.user_id || ""}`;
    const avUrl = fb.avSrc || u.photo_url || `/api/avatar/user/${u.user_id || 0}`;

    const totalScore = b && typeof b.total_points === "number" ? b.total_points : fb.score;
    const totalQ = b && typeof b.total_questions === "number" ? b.total_questions : fb.questions;
    const totalRight = b && typeof b.total_correct === "number" ? b.total_correct : fb.right;
    const totalWrong = b && typeof b.total_wrong === "number" ? b.total_wrong : fb.wrong;
    const accPct = Math.max(0, Math.min(100, b && typeof b.accuracy_pct === "number" ? b.accuracy_pct : fb.acc));

    const streakVal = b && typeof b.streak_days === "number" ? `${b.streak_days}d` : fb.streak;
    const bestStreakTxt = b && typeof b.best_streak === "number" ? `Best: ${b.best_streak}d` : fb.bestStreak;
    const todayTxt = b && typeof b.today_answered === "number" ? `${b.today_answered} today` : fb.today;
    const mockVal = typeof appSum.mock_count === "number" ? appSum.mock_count : fb.mocks;
    const bestMockTxt = typeof appSum.best_mock_score === "number" ? `Best: ${appSum.best_mock_score}` : fb.bestMock;
    const libVal = typeof appSum.library_count === "number" ? appSum.library_count : fb.lib;
    const savedTxt = typeof appSum.saved_count === "number" ? `${appSum.saved_count} bookmarks` : fb.bookmarks;

    // Active days calculation (from last_14_days or streak)
    const activeDays14 = Array.isArray(b && b.last_14_days)
      ? b.last_14_days.filter((d) => Number(d.count || 0) > 0).length
      : 0;
    const activeDays = Math.max(
      Number((b && b.active_days) || 0),
      activeDays14,
      Number((b && b.streak_days) || 0)
    );

    const nextTargetQ = Math.max(totalQ, totalQ + Number(lvl.remaining_q || 0));
    const qBarPct = nextTargetQ > 0 ? Math.min(100, Math.round((totalQ / nextTargetQ) * 100)) : Number(lvl.progress_pct || 0);
    const accMet = accPct >= 65 && totalQ >= 5;
    const daysMet = activeDays >= 3;
    const daysBarPct = daysMet ? 100 : Math.min(100, Math.round((activeDays / 3) * 100));

    // Accuracy Donut SVG math (r = 42 -> circumference = 263.89)
    const R = 42;
    const C = 2 * Math.PI * R;
    const offset = C - (accPct / 100) * C;

    // 1) Build New Spacious Big-Score Hero Card
    const newHero = document.createElement("div");
    newHero.className = "p185-hero";
    newHero.innerHTML = `
      <div class="p185-top-row">
        <div class="p185-identity">
          <div class="p185-av-wrap" id="p185-av-btn" title="Change Profile Picture">
            <div class="p185-av-ring"><img data-el-avatar="${esc(avUrl)}" alt="" /></div>
            <span class="p185-av-edit">✎</span>
          </div>
          <div class="p185-name-col">
            <div class="p185-name">${esc(dispName)}</div>
            <div class="p185-handle">${esc(handleTxt)}</div>
            <div class="p185-pills">
              <span class="p185-lvl-pill">${esc(lvl.icon || "⚡")} ${esc(lvl.name || "Aspirant")} · Level ${lvl.level || 1}</span>
              <button type="button" class="p185-pass-pill ${hasPass ? "active" : ""}" id="p185-pass-btn">
                ${isOwner ? "👑 Owner Access" : (hasPass ? "✨ Scholar Pass Active" : "💳 Get Practice Pass")}
              </button>
            </div>
          </div>
        </div>
        <button type="button" class="p185-coin-btn" id="p185-coin-btn" title="Scholar Pass">${isOwner ? "👑" : "✦"}</button>
      </div>

      <!-- BIG SCORE & LARGE ACCURACY DONUT RING -->
      <div class="p185-score-stage">
        <div class="p185-score-left">
          <div class="p185-score-lbl">TOTAL SCORE</div>
          <div class="p185-score-big" id="p185-big-score">${Number(totalScore).toLocaleString("en-IN")}</div>
          <div class="p185-score-split">
            <span class="p185-cor">${Number(totalRight).toLocaleString("en-IN")} correct</span>
            <span class="p185-wrg">${Number(totalWrong).toLocaleString("en-IN")} wrong</span>
          </div>
        </div>

        <div class="p185-acc-ring">
          <svg viewBox="0 0 102 102">
            <defs>
              <linearGradient id="p185AccGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stop-color="#06b6d4"/>
                <stop offset="55%" stop-color="#4f46e5"/>
                <stop offset="100%" stop-color="#10b981"/>
              </linearGradient>
            </defs>
            <circle class="p185-ring-bg" cx="51" cy="51" r="${R}"></circle>
            <circle class="p185-ring-fg" id="p185-ring-fg" cx="51" cy="51" r="${R}" stroke-dasharray="${C}" stroke-dashoffset="${C}"></circle>
          </svg>
          <div class="p185-acc-center">
            <div class="p185-acc-pct">${accPct}%</div>
            <div class="p185-acc-sub">accuracy</div>
          </div>
        </div>
      </div>

      <!-- CLEAN INSET STAT CARDS -->
      <div class="p185-kpi-grid">
        <div class="p185-kpi-box">
          <div class="p185-kpi-ico">🔥</div>
          <div style="min-width:0">
            <div class="p185-kpi-val">${esc(streakVal)}</div>
            <div class="p185-kpi-lbl">Streak</div>
            <div class="p185-kpi-sub">${esc(bestStreakTxt)}</div>
          </div>
        </div>

        <div class="p185-kpi-box">
          <div class="p185-kpi-ico">🎯</div>
          <div style="min-width:0">
            <div class="p185-kpi-val">${Number(totalQ).toLocaleString("en-IN")}</div>
            <div class="p185-kpi-lbl">Questions</div>
            <div class="p185-kpi-sub">${esc(todayTxt)}</div>
          </div>
        </div>

        ${isOwner && b && b.rank ? `
          <div class="p185-kpi-box">
            <div class="p185-kpi-ico">🏆</div>
            <div style="min-width:0">
              <div class="p185-kpi-val">#${b.rank}</div>
              <div class="p185-kpi-lbl">Group rank</div>
              <div class="p185-kpi-sub">of ${Number(b.total_ranked || 0).toLocaleString("en-IN")}</div>
            </div>
          </div>` : `
          <div class="p185-kpi-box">
            <div class="p185-kpi-ico">📝</div>
            <div style="min-width:0">
              <div class="p185-kpi-val">${mockVal}</div>
              <div class="p185-kpi-lbl">Mock Tests</div>
              <div class="p185-kpi-sub">${esc(bestMockTxt)}</div>
            </div>
          </div>`}

        <div class="p185-kpi-box">
          <div class="p185-kpi-ico">📚</div>
          <div style="min-width:0">
            <div class="p185-kpi-val">${libVal}</div>
            <div class="p185-kpi-lbl">Library</div>
            <div class="p185-kpi-sub">${esc(savedTxt)}</div>
          </div>
        </div>
      </div>`;

    // 2) Build New Detailed Level Journey Card
    const curLvl = Number(lvl.level || 1);
    const totLvls = Number(lvl.total_levels || 12);
    let segsHtml = "";
    for (let s = 1; s <= totLvls; s++) {
      const cls = s < curLvl ? "done" : (s === curLvl ? "curr" : "");
      segsHtml += `<div class="p185-seg ${cls}"></div>`;
    }

    const ljWrap = document.createElement("div");
    ljWrap.className = "stack";
    ljWrap.style.gap = "8px";
    ljWrap.innerHTML = `
      <div class="p185-lj-head-label">Level Journey</div>
      <div class="p185-lj-card">
        <div class="p185-lj-top">
          <div class="row-wrap" style="gap:13px">
            <div class="p185-lj-emblem">${esc(lvl.icon || "⚡")}</div>
            <div>
              <div class="bold" style="font-size:18px;line-height:1.2">${esc(lvl.name || "Aspirant")}</div>
              <div class="muted small" style="margin-top:2px">Next: ${esc(lvl.next_icon || "🥉")} ${esc(lvl.next_name || "Bronze")} · ${Number(lvl.remaining_q || 0).toLocaleString("en-IN")} more Qs</div>
            </div>
          </div>
          <div class="p185-lj-pct">${Number(lvl.progress_pct || 0)}%</div>
        </div>

        <div class="p185-seg-bar">${segsHtml}</div>

        <div class="p185-metrics">
          <div class="p185-metric-row">
            <div class="p185-metric-top">
              <span>Questions</span>
              <span class="p185-metric-val">${Number(totalQ).toLocaleString("en-IN")} / ${Number(nextTargetQ).toLocaleString("en-IN")}</span>
            </div>
            <div class="p185-mbar"><div class="p185-mbar-fill q" style="width:${Math.max(4, qBarPct)}%"></div></div>
          </div>

          <div class="p185-metric-row">
            <div class="p185-metric-top">
              <span>Accuracy</span>
              <span class="p185-metric-val ${accMet ? "ok" : ""}">${accMet ? "✓ " : ""}${accPct}%</span>
            </div>
            <div class="p185-mbar"><div class="p185-mbar-fill ${accMet ? "ok" : "warn"}" style="width:${Math.max(4, accPct)}%"></div></div>
          </div>

          <div class="p185-metric-row">
            <div class="p185-metric-top">
              <span>Active days</span>
              <span class="p185-metric-val ${daysMet ? "ok" : ""}">${daysMet ? "✓ " : ""}${activeDays}d</span>
            </div>
            <div class="p185-mbar"><div class="p185-mbar-fill ${daysMet ? "ok" : "q"}" style="width:${Math.max(6, daysBarPct)}%"></div></div>
          </div>
        </div>

        <div class="p185-lj-foot">Level follows accuracy &amp; consistency, not rank. Keep it up.</div>
      </div>`;

    // Swap old Hero & Level Journey cards cleanly (leaving all lower cards untouched!)
    oldHero.replaceWith(newHero);
    oldLevel.replaceWith(ljWrap);

    // Delegate clicks natively to existing app.js handlers
    $("p185-av-btn")?.addEventListener("click", () => { $("prof-av-btn")?.click(); });
    $("p185-pass-btn")?.addEventListener("click", () => { $("top-pay-btn")?.click(); });
    $("p185-coin-btn")?.addEventListener("click", () => { $("top-pay-btn")?.click(); });

    // Smooth GPU count-up on Big Score & Accuracy Ring fill!
    requestAnimationFrame(() => {
      const rfg = $("p185-ring-fg");
      if (rfg) rfg.style.strokeDashoffset = String(offset);
      animateBigNumber($("p185-big-score"), totalScore, 520);
    });
  }

  let scheduled = false;
  function onDomChange() {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(() => {
      scheduled = false;
      upgradeProfileView();
    });
  }

  const vr = $("view-root");
  if (vr) {
    new MutationObserver(onDomChange).observe(vr, { childList: true });
    onDomChange();
  }
})();
