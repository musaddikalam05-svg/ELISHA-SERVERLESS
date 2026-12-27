/* ELISHA Academy Pro — QOTD "Who Answered" Interactive Sheet */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  let _lastCount = null;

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

  function openSheet(innerHtml) {
    const m = $("modal-root");
    if (!m) return;
    m.innerHTML = `<div class="who-sheet-card page-anim">${innerHtml}</div>`;
    m.classList.remove("hidden");
    m.onclick = (e) => { if (e.target === m) closeSheet(); };
  }

  function closeSheet() {
    const m = $("modal-root");
    if (!m) return;
    m.classList.add("hidden");
    m.innerHTML = "";
  }

  async function openWhoAnsweredSheet() {
    haptic("light");
    openSheet(`<div class="who-handle"></div><div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading who answered today...</div></div>`);
    try {
      const data = await api("/api/qotd/who_answered");
      _lastCount = Number(data.total_answered || 0);
      updateBadgeNumber();

      if (!data.can_view_answers) {
        openSheet(`
          <div class="who-handle"></div>
          <div class="row-between">
            <div>
              <h3 class="section-title">Who answered</h3>
              <div class="muted xs">Question of the Day</div>
            </div>
            <button class="btn btn-ghost btn-sm" id="who-x">✕</button>
          </div>
          <div class="card card-hero stack" style="text-align:center;padding:22px 16px">
            <div style="font-size:36px">🔒</div>
            <div class="bold">${data.total_answered} student${data.total_answered === 1 ? "" : "s"} answered so far</div>
            <div class="muted small">Lock in your answer on today's Question of the Day first to reveal who picked each option!</div>
            <button class="btn btn-primary btn-sm" id="who-go-ans">Answer Now →</button>
          </div>`);
        $("who-x").onclick = closeSheet;
        $("who-go-ans").onclick = closeSheet;
        return;
      }

      const optsHtml = (data.options || []).map((opt) => {
        const isCor = !!opt.is_correct;
        const usersHtml = (opt.users || []).length
          ? `<div class="who-user-list">
              ${opt.users.map((u) => `
                <div class="who-user-row ${u.is_me ? "me" : ""}">
                  <div class="who-user-left">
                    <div class="who-user-av"><img data-el-avatar="${esc(u.avatar_url)}" alt="" /></div>
                    <div style="min-width:0">
                      <div class="who-user-name">${esc(u.name)}${u.is_me ? " (You)" : ""}</div>
                      ${u.username ? `<div class="muted xs">@${esc(u.username)}</div>` : ""}
                    </div>
                  </div>
                  <div class="who-mark ${isCor ? "right" : "wrong"}">${isCor ? "✓" : "✕"}</div>
                </div>`).join("")}
            </div>`
          : "";

        return `
          <div class="who-opt-block">
            <div class="who-opt-head">
              <div class="who-opt-left">
                <span class="who-opt-badge ${isCor ? "correct" : ""}">${isCor ? "✓" : esc(opt.key)}</span>
                <span class="who-opt-text">${esc(opt.text)}</span>
              </div>
              <span class="who-opt-pct ${isCor ? "correct" : ""}">${opt.percent}%</span>
            </div>
            <div class="who-bar-track">
              <div class="who-bar-fill ${isCor ? "correct" : ""}" style="width:${opt.count > 0 ? Math.max(4, opt.percent) : 0}%"></div>
            </div>
            <div class="muted xs">${opt.count} ${opt.count === 1 ? "answer" : "answers"}</div>
            ${usersHtml}
          </div>`;
      }).join("");

      openSheet(`
        <div class="who-handle"></div>
        <div class="row-between">
          <div>
            <h3 class="section-title" style="font-size:19px">Who answered</h3>
            <div class="muted xs">Question of the Day · ${esc(data.subject || "")}</div>
          </div>
          <button class="btn btn-ghost btn-sm" id="who-x">✕</button>
        </div>
        <div class="who-summary-row">
          <div class="bold small">${data.total_answered} student${data.total_answered === 1 ? "" : "s"} answered</div>
          <div class="bold small" style="color:#10b981">${data.total_correct} got it right</div>
        </div>
        ${data.total_answered === 0
          ? `<div class="muted small" style="text-align:center;padding:18px 0">No one has answered today's Question of the Day yet. Be the first!</div>`
          : `<div class="stack" style="gap:12px">${optsHtml}</div>`}
      `);

      $("who-x").onclick = closeSheet;
    } catch (err) {
      toast("❌ " + err.message);
      closeSheet();
    }
  }

  function updateBadgeNumber() {
    const btn = $("hq-who-btn");
    if (!btn) return;
    btn.innerHTML = _lastCount !== null ? `👥 <span>${_lastCount}</span>` : `👥 <span>Who</span>`;
  }

  function injectWhoButton() {
    const card = $("home-qotd-card");
    if (!card) return;
    if ($("hq-who-btn")) return;

    const topRow = card.querySelector(".row-between");
    if (!topRow) return;

    const btn = document.createElement("button");
    btn.id = "hq-who-btn";
    btn.className = "qotd-who-btn";
    btn.title = "See who answered today's Question of the Day";
    btn.innerHTML = _lastCount !== null ? `👥 <span>${_lastCount}</span>` : `👥 <span>Who</span>`;
    btn.onclick = openWhoAnsweredSheet;

    const existingRight = topRow.children[1];
    if (existingRight) {
      const wrap = document.createElement("div");
      wrap.className = "row-wrap";
      wrap.style.gap = "6px";
      topRow.replaceChild(wrap, existingRight);
      wrap.appendChild(existingRight);
      wrap.appendChild(btn);
    } else {
      topRow.appendChild(btn);
    }

    if (_lastCount === null && typeof window.__ELISHA_GET_BOOT__ === "function") {
      window.__ELISHA_GET_BOOT__(false).then((b) => {
        if (b && b.qotd && typeof b.qotd.who_count === "number") {
          _lastCount = b.qotd.who_count;
          updateBadgeNumber();
        }
      }).catch(() => {});
    }
  }

  const obs = new MutationObserver(() => {
    injectWhoButton();
  });
  obs.observe(document.body, { childList: true, subtree: true });
  injectWhoButton();
})();
