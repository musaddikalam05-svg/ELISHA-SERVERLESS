/* ✨ELISHA ACADEMY v27.0 — Global Clean Math/LaTeX Renderer + Dual-AI Smart Guard & Quarantine Console */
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

  // ============================================================================
  // PART 1: GLOBAL LIVE LATEX -> CRISP UNICODE MATH RENDERER
  // Fixes raw `$A = \{1, 2, \{3, 4\}, 5\}$`, `\subset`, `\in`, `\cup`, `\cap`, `2^n` anywhere in DOM!
  // ============================================================================
  const SUP_CH = { "0":"⁰","1":"¹","2":"²","3":"³","4":"⁴","5":"⁵","6":"⁶","7":"⁷","8":"⁸","9":"⁹","+":"⁺","-":"⁻","=":"⁼","(":"⁽",")":"⁾","n":"ⁿ","i":"ⁱ" };
  const SUB_CH = { "0":"₀","1":"₁","2":"₂","3":"₃","4":"₄","5":"₅","6":"₆","7":"₇","8":"₈","9":"₉","+":"₊","-":"₋","=":"₌","(":"₍",")":"₎" };

  const LATEX_MAP = [
    [/\\subseteq/g, "⊆"], [/\\supseteq/g, "⊇"], [/\\subset/g, "⊂"], [/\\supset/g, "⊃"],
    [/\\notin/g, "∉"], [/\\in\b/g, "∈"], [/\\cup\b/g, "∪"], [/\\cap\b/g, "∩"],
    [/\\emptyset\b/g, "∅"], [/\\varnothing\b/g, "∅"], [/\\implies\b/g, "⇒"],
    [/\\iff\b/g, "⇔"], [/\\rightarrow\b/g, "→"], [/\\to\b/g, "→"], [/\\leftarrow\b/g, "←"],
    [/\\rightleftharpoons\b/g, "⇌"], [/\\neq\b/g, "≠"], [/\\ne\b/g, "≠"],
    [/\\leq\b/g, "≤"], [/\\le\b/g, "≤"], [/\\geq\b/g, "≥"], [/\\ge\b/g, "≥"],
    [/\\approx\b/g, "≈"], [/\\equiv\b/g, "≡"], [/\\propto\b/g, "∝"],
    [/\\pm\b/g, "±"], [/\\mp\b/g, "∓"], [/\\times\b/g, "×"], [/\\cdot\b/g, "·"], [/\\div\b/g, "÷"],
    [/\\infty\b/g, "∞"], [/\\degree\b/g, "°"], [/\\circ\b/g, "°"],
    [/\\forall\b/g, "∀"], [/\\exists\b/g, "∃"], [/\\sum\b/g, "∑"], [/\\int\b/g, "∫"],
    [/\\alpha\b/g, "α"], [/\\beta\b/g, "β"], [/\\gamma\b/g, "γ"], [/\\delta\b/g, "δ"], [/\\Delta\b/g, "Δ"],
    [/\\theta\b/g, "θ"], [/\\lambda\b/g, "λ"], [/\\mu\b/g, "μ"], [/\\pi\b/g, "π"],
    [/\\sigma\b/g, "σ"], [/\\omega\b/g, "ω"], [/\\Omega\b/g, "Ω"], [/\\phi\b/g, "φ"], [/\\Phi\b/g, "Φ"],
    [/\\epsilon\b/g, "ε"], [/\\rho\b/g, "ρ"], [/\\tau\b/g, "τ"], [/\\eta\b/g, "η"],
    [/\\mathbb\{R\}/g, "ℝ"], [/\\mathbb\{N\}/g, "ℕ"], [/\\mathbb\{Z\}/g, "ℤ"], [/\\mathbb\{Q\}/g, "ℚ"],
    [/\\left/g, ""], [/\\right/g, ""], [/\\\{/g, "{"], [/\\\}/g, "}"], [/\\,/g, " "], [/\\;/g, " "],
  ];

  function prettifyMathText(raw) {
    if (!raw || (!raw.includes("\\") && !raw.includes("$") && !raw.includes("^") && !raw.includes("_{"))) {
      return raw;
    }
    let s = raw;
    s = s.replace(/\$\$([\s\S]*?)\$\$/g, "$1");
    s = s.replace(/\$([^$\n]+?)\$/g, "$1");
    s = s.replace(/\\\(([^)]+?)\\\)/g, "$1");
    s = s.replace(/\\\[([^\]]+?)\\\]/g, "$1");
    s = s.replace(/\\d?frac\{([^{}]+)\}\{([^{}]+)\}/g, "($1)/($2)");
    s = s.replace(/\\sqrt\{([^{}]+)\}/g, (_, a) => (a.length <= 2 ? `√${a}` : `√(${a})`));
    s = s.replace(/\\(?:text|mathrm|mathbf)\{([^{}]+)\}/g, "$1");
    for (let i = 0; i < LATEX_MAP.length; i++) {
      s = s.replace(LATEX_MAP[i][0], LATEX_MAP[i][1]);
    }
    s = s.replace(/\^\{([^{}]+)\}/g, (m, inner) => {
      const chars = Array.from(inner);
      return chars.every((c) => SUP_CH[c]) ? chars.map((c) => SUP_CH[c]).join("") : m;
    });
    s = s.replace(/\^([0-9n])(?![0-9a-zA-Z])/g, (_, ch) => SUP_CH[ch] || ("^" + ch));
    s = s.replace(/_\{([^{}]+)\}/g, (m, inner) => {
      const chars = Array.from(inner);
      return chars.every((c) => SUB_CH[c]) ? chars.map((c) => SUB_CH[c]).join("") : m;
    });
    return s;
  }

  function cleanLatexInTree(rootEl) {
    if (!rootEl) return;
    const walker = document.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT, null);
    let node;
    while ((node = walker.nextNode())) {
      const pTag = node.parentElement && node.parentElement.tagName;
      if (pTag === "SCRIPT" || pTag === "STYLE" || pTag === "INPUT" || pTag === "TEXTAREA" || pTag === "CODE") continue;
      const orig = node.nodeValue;
      if (!orig) continue;
      if (orig.includes("\\") || orig.includes("$") || /\^[0-9n\{]/.test(orig) || /_\{/.test(orig)) {
        const pretty = prettifyMathText(orig);
        if (pretty !== orig) node.nodeValue = pretty;
      }
    }
  }

  // ============================================================================
  // PART 2: OWNER STUDIO -> BOT CENTER DUAL-AI SMART GUARD & QUARANTINE CONSOLE
  // ============================================================================
  async function mountSmartGuardConsole() {
    const deck = $("v20-digital-bot-deck");
    if (!deck || !deck.parentElement) return;
    if ($("v27-smart-guard-card")) return;

    const card = document.createElement("div");
    card.id = "v27-smart-guard-card";
    card.className = "v27-guard-card";
    card.innerHTML = `<div class="muted small" style="color:#94a3b8">⏳ Loading Dual-AI Smart Guard &amp; Quarantine Bank...</div>`;
    deck.insertAdjacentElement("afterend", card);

    async function loadAndDraw() {
      try {
        const d = await api("/api/owner/v27/guard/status");
        if (!$("v27-smart-guard-card")) return;
        const c = d.counts || {};
        const subjs = d.subjects || [];
        const recent = d.quarantine_recent || [];
        const autoOn = !!d.auto_loop_enabled;

        card.innerHTML = `
          <div class="row-between" style="flex-wrap:wrap;gap:8px">
            <div>
              <div style="font-size:16px;font-weight:900;color:#ffffff">🛡️ DUAL-AI SMART GUARD &amp; QUARANTINE BANK</div>
              <div style="font-size:11.5px;color:#94a3b8;margin-top:2px">
                Stage 1 Generate → Stage 2 Independent Filter → Wrong to Quarantine Bank → Stage 3 Auto-Edit → Re-Filter → Main Bank (All 7 Subjects)
              </div>
            </div>
            <span class="v20-live-chip" style="${autoOn ? "" : "background:rgba(244,63,94,0.16);border-color:rgba(244,63,94,0.4);color:#fda4af"}">
              <span class="v20-led ${autoOn ? "" : "warn"}"></span>${autoOn ? "AUTO-GUARD ON" : "PAUSED"}
            </span>
          </div>

          <div class="v27-kpis">
            <div class="v27-kpi"><div class="v27-kpi-l">MAIN VERIFIED</div><div class="v27-kpi-v emerald">${Number(c.verified_main || 0).toLocaleString("en-IN")}</div><div class="xs" style="color:#94a3b8">of ${Number(c.total_main || 0).toLocaleString("en-IN")} total</div></div>
            <div class="v27-kpi"><div class="v27-kpi-l">QUARANTINE BANK</div><div class="v27-kpi-v amber">${Number(c.quarantined || 0).toLocaleString("en-IN")}</div><div class="xs" style="color:#94a3b8">waiting auto-edit</div></div>
            <div class="v27-kpi"><div class="v27-kpi-l">HEALED &amp; PROMOTED</div><div class="v27-kpi-v cyan">${Number(c.promoted || 0).toLocaleString("en-IN")}</div><div class="xs" style="color:#94a3b8">fixed → main bank</div></div>
            <div class="v27-kpi"><div class="v27-kpi-l">REJECTED</div><div class="v27-kpi-v rose">${Number(c.rejected || 0).toLocaleString("en-IN")}</div><div class="xs" style="color:#94a3b8">unfixable blocked</div></div>
          </div>

          <div class="v27-btn-row">
            <button type="button" class="v27-btn" id="v27-run-filter">🛡️ Filter New Batch (All Subjects)</button>
            <button type="button" class="v27-btn heal" id="v27-run-heal">🔧 Auto-Edit &amp; Re-Filter Quarantine</button>
            <button type="button" class="v27-btn clean" id="v27-run-latex">✨ Clean Raw LaTeX (All Bank)</button>
            <button type="button" class="v27-btn ${autoOn ? "toggle-off" : ""}" id="v27-toggle-auto">${autoOn ? "⏸ Pause Auto-Guard" : "▶ Resume Auto-Guard"}</button>
          </div>

          ${subjs.length ? `
            <div class="v27-subj-pills">
              ${subjs.map((s) => `
                <div class="v27-sp">
                  <div style="font-weight:800;color:#e2e8f0">${esc(s.subject)}</div>
                  <div style="color:#94a3b8;font-size:11px">Main: <b style="color:#38bdf8">${s.total}</b> · Verified: <b style="color:#34d399">${s.verified}</b> · Quar: <b style="color:#fbbf24">${s.quarantined}</b></div>
                </div>`).join("")}
            </div>` : ""}

          ${recent.length ? `
            <div style="display:flex;flex-direction:column;gap:6px">
              <div style="font-family:ui-monospace,monospace;font-size:10.5px;font-weight:800;color:#94a3b8;letter-spacing:0.6px">RECENT QUARANTINE &amp; AUTO-HEAL LOG</div>
              <div class="v27-qlist">
                ${recent.map((r) => `
                  <div class="v27-qitem">
                    <div class="row-between" style="gap:6px;flex-wrap:wrap">
                      <span style="font-weight:800;color:#e2e8f0">#${r.id} · ${esc(r.subject)} · ${esc(r.chapter || "General")}</span>
                      <span class="v27-st-badge ${esc(r.status)}">${esc(r.status)} (try ${r.heal_attempts || 0})</span>
                    </div>
                    <div style="color:#cbd5e1;font-size:11.5px">${esc((r.question_text || "").slice(0, 120))}</div>
                    <div style="color:#fbbf24;font-size:11px">Reason: ${esc(r.failure_reason || "")}</div>
                  </div>`).join("")}
              </div>
            </div>` : `<div style="font-size:11.5px;color:#64748b">Quarantine Bank is clean — any flawed question across all 7 subjects will automatically land here, get AI-edited, re-filtered, and promoted back to Main Bank.</div>`}`;

        $("v27-run-filter").onclick = async () => {
          const b = $("v27-run-filter");
          b.disabled = true; b.textContent = "⏳ Filtering (AI Verifier)...";
          try {
            const res = await api("/api/owner/v27/guard/filter_batch", { method: "POST", body: { subject: "ALL", limit: 8 } });
            toast(`🛡️ Filtered ${res.checked}: ✅ ${res.verified} verified, 🚧 ${res.quarantined} quarantined`);
            await loadAndDraw();
          } catch (err) { toast("❌ " + err.message); b.disabled = false; b.textContent = "🛡️ Filter New Batch (All Subjects)"; }
        };

        $("v27-run-heal").onclick = async () => {
          const b = $("v27-run-heal");
          b.disabled = true; b.textContent = "⏳ Auto-Editing & Re-Filtering...";
          try {
            const res = await api("/api/owner/v27/guard/heal_batch", { method: "POST", body: { limit: 5 } });
            toast(`🔧 Healed ${res.processed}: 🚀 ${res.promoted} promoted to Main Bank, 🚫 ${res.rejected} rejected`);
            await loadAndDraw();
          } catch (err) { toast("❌ " + err.message); b.disabled = false; b.textContent = "🔧 Auto-Edit & Re-Filter Quarantine"; }
        };

        $("v27-run-latex").onclick = async () => {
          const b = $("v27-run-latex");
          b.disabled = true; b.textContent = "⏳ Cleaning LaTeX...";
          try {
            const res = await api("/api/owner/v27/guard/clean_latex", { method: "POST" });
            toast(`✨ Cleaned raw LaTeX in ${res.cleaned || 0} questions across all subjects!`);
            await loadAndDraw();
          } catch (err) { toast("❌ " + err.message); b.disabled = false; b.textContent = "✨ Clean Raw LaTeX (All Bank)"; }
        };

        $("v27-toggle-auto").onclick = async () => {
          try {
            await api("/api/owner/v27/guard/toggle", { method: "POST", body: { enabled: !autoOn } });
            toast(!autoOn ? "🛡️ Dual-AI Auto-Guard Loop RESUMED!" : "⏸ Dual-AI Auto-Guard Loop paused.");
            await loadAndDraw();
          } catch (err) { toast("❌ " + err.message); }
        };
      } catch (err) {
        if ($("v27-smart-guard-card")) {
          $("v27-smart-guard-card").innerHTML = `<div style="color:#fb7185;font-size:12px">❌ ${esc(err.message)}</div>`;
        }
      }
    }

    loadAndDraw();
  }

  let rafQueued = false;
  function tick() {
    if (rafQueued) return;
    rafQueued = true;
    requestAnimationFrame(() => {
      rafQueued = false;
      cleanLatexInTree($("overlay-root"));
      cleanLatexInTree($("view-root"));
      cleanLatexInTree($("v26-math-modal"));
      mountSmartGuardConsole();
    });
  }

  const obs = new MutationObserver(tick);
  if ($("overlay-root")) obs.observe($("overlay-root"), { childList: true, subtree: true });
  if ($("view-root")) obs.observe($("view-root"), { childList: true, subtree: true });
  obs.observe(document.body, { childList: true });
  tick();
})();
