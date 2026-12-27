/* ✨ ELISHA ACADEMY v61.0 — 2-Channel Help & Support Pro (Personal AI Assistant + Structured Owner Desk)
   - Separate tabs: ELISHA Assistant (AI) vs Contact Owner (Direct Ticket — ZERO bot spam!)
   - Bilingual: Instant EN | Hinglish toggle for ALL UI labels, greetings, form & AI replies
   - Mandatory Structured Pre-Contact Intake Form before contacting Owner (Category, Subject, Ref/UTR, Details >=20 chars)
   - Upgraded Owner Studio Support Inbox showing ONLY real structured Owner Desk tickets
*/
(() => {
  "use strict";

  if (window.__ELISHA_SUPPORT_PRO_V61__) return;
  window.__ELISHA_SUPPORT_PRO_V61__ = true;

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const LANG_KEY = "elisha_support_lang_v61";

  const ICO = {
    headset: `<svg viewBox="0 0 24 24"><path d="M3 14h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a9 9 0 0 1 18 0v7a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3"/></svg>`,
    sparkle: `<svg viewBox="0 0 24 24"><path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3L12 3Z"/></svg>`,
    shield:  `<svg viewBox="0 0 24 24"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>`,
    send:    `<svg viewBox="0 0 24 24"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>`,
    close:   `<svg viewBox="0 0 24 24"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>`,
    trash:   `<svg viewBox="0 0 24 24"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>`,
    refresh: `<svg viewBox="0 0 24 24"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>`,
    chevR:   `<svg viewBox="0 0 24 24"><path d="m9 18 6-6-6-6"/></svg>`,
    check:   `<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>`,
    info:    `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>`,
    lock:    `<svg viewBox="0 0 24 24"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>`,
  };
  const svg = (k, cls = "") => `<span class="v61-ico ${cls}">${ICO[k] || ICO.headset}</span>`;

  // Clean safe markdown formatter (NO raw `**` asterisks, ZERO tall blank spaces!)
  function formatRichText(raw) {
    let s = esc(String(raw || "").trim());
    s = s.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");
    s = s.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    s = s.replace(/\r?\n/g, "<br/>");
    return s;
  }

  function shortTime(ts) {
    const str = String(ts || "");
    const m = str.match(/(\d{2}:\d{2})/);
    return m ? m[1] : "";
  }

  const OWNER_CATS = [
    "Payment / Scholar Pass",
    "Practice / Mock Test",
    "ELISHA Prep Vault",
    "PDF / Library",
    "Account / Login",
    "Bug Report",
    "Other",
  ];
  const AI_TOPICS = ["General", "Prep Vault", "Practice", "Mock Test", "Payment / Pass", "PDF / Library", "Account"];

  // Bilingual UI copy (English & Hinglish)
  const COPY = {
    en: {
      title: "ELISHA Support Desk",
      subAi: "Personal Study Assistant · Instant Help",
      subOwn: "Direct Owner Desk · Structured Ticket",
      tabAi: "ELISHA Assistant",
      tabOwn: "Contact Owner",
      welcomeTitle: "Hi! I'm ELISHA, your personal assistant",
      welcomeBody: "Ask me anything about **Prep Vault**, **Practice Pass**, **NTA Mock Tests**, **PDF Library**, or **Account setup**. I'll guide you step-by-step right here.",
      quickQs: [
        "How do I unlock Scholar Pass subjects?",
        "How to use ELISHA Prep Vault & Flashcards?",
        "Where can I view Upcoming Test Syllabus?",
        "My payment was deducted — what should I do?",
      ],
      aiPlaceholder: "Ask ELISHA anything in English...",
      handoffTitle: "Need the Owner to check this personally?",
      handoffBtn: "Open Owner Request Form",
      intakeTitle: "Share Clear Details Before Contacting Owner",
      intakeBody: "To keep Owner support fast and spam-free, please fill in your exact issue details below. Casual greetings like 'Hi' are blocked — ELISHA Assistant handles general chats.",
      lblCat: "Select Issue Category",
      lblPrio: "Urgency Level",
      lblSubj: "Short Subject / Issue Title",
      phSubj: "e.g. Paid ₹79 via UPI but Scholar Pass still locked",
      lblRefPay: "Order ID / 12-Digit UTR & Amount",
      lblRefGen: "Chapter / Test / PDF / Screen Name",
      phRefPay: "Required — e.g. UTR 435128901234 · ₹79",
      phRefGen: "Optional — e.g. Yakeen NEET-5 or Prep Vault",
      lblDesc: "Describe Your Issue Clearly",
      phDesc: "Write what happened, what you tried, and what needs to be fixed (min 20 characters)...",
      lblContact: "Your Telegram @username or Email (Optional)",
      phContact: "@username or email@gmail.com",
      submitBtn: "Submit Request to Owner",
      submitting: "Submitting...",
      ticketBotOff: "AI bot is paused here · Only you and the Owner can message in this ticket.",
      ownPh: "Add a clear follow-up detail for the Owner...",
      waitLimit: "You have sent 3 follow-ups. Please wait for the Owner's reply.",
      resolveBtn: "Mark Resolved",
      pastTitle: "Previous Resolved Tickets",
      clearConfirm: "Chat cleared!",
    },
    hinglish: {
      title: "ELISHA Support Desk",
      subAi: "Personal Study Assistant · Instant Help",
      subOwn: "Direct Owner Desk · Verified Ticket",
      tabAi: "ELISHA Assistant",
      tabOwn: "Contact Owner",
      welcomeTitle: "Hii! Main ELISHA hoon, aapki personal assistant",
      welcomeBody: "Aap mujhse **Prep Vault**, **Practice Pass**, **NTA Mock Tests**, **PDF Library**, ya **Account** ke baare mein kuch bhi pooch sakte hain — main turant step-by-step help karungi.",
      quickQs: [
        "Scholar Pass se subjects kaise unlock karein?",
        "ELISHA Prep Vault aur Flashcards kaise use karein?",
        "Upcoming Test ka Syllabus kahan dikhega?",
        "Payment kat gaya par unlock nahi hua — kya karein?",
      ],
      aiPlaceholder: "ELISHA se apna sawal Hinglish mein poochein...",
      handoffTitle: "Kya yeh issue Owner (Musaddik) ko bhejna hai?",
      handoffBtn: "Owner Form Kholein",
      intakeTitle: "Owner se Contact karne se pehle Details dein",
      intakeBody: "Spam rokne aur fast reply ke liye seedha 'Hii/Hello' nahi bhej sakte — pehle apna exact issue details bhariye. Normal doubts ke liye ELISHA Assistant tab use karein.",
      lblCat: "Issue Category Chunein",
      lblPrio: "Priority / Urgency",
      lblSubj: "Short Subject / Issue ka Title",
      phSubj: "e.g. UPI ₹79 pay kiya par Scholar Pass lock hai",
      lblRefPay: "Order ID / 12-Digit UTR aur Amount",
      lblRefGen: "Test / Chapter / PDF / Screen ka Naam",
      phRefPay: "Zaroori — e.g. UTR 435128901234 · ₹79",
      phRefGen: "Optional — e.g. Yakeen NEET-5 ya Prep Vault",
      lblDesc: "Apna Issue Poori Detail Mein Likhein",
      phDesc: "Kya problem aayi, aapne kya try kiya aur kya fix karna hai (kam se kam 20 characters)...",
      lblContact: "Aapka Telegram @username ya Email (Optional)",
      phContact: "@username ya email@gmail.com",
      submitBtn: "Owner ko Request Bhejein",
      submitting: "Bhej rahe hain...",
      ticketBotOff: "Yahan AI bot OFF hai · Sirf aap aur Owner direct baat kar sakte hain.",
      ownPh: "Owner ke liye follow-up detail likhein...",
      waitLimit: "Aap 3 follow-ups bhej chuke hain. Please Owner ke reply ka wait karein.",
      resolveBtn: "Solved / Close",
      pastTitle: "Purane Resolved Tickets",
      clearConfirm: "Assistant chat clear ho gaya!",
    },
  };

  let _open = false;
  let _tab = "ai"; // "ai" | "owner"
  let _lang = (localStorage.getItem(LANG_KEY) === "en") ? "en" : "hinglish";
  let _aiTopic = "General";
  let _state = null;
  let _busyAi = false;
  let _busyOwn = false;
  let _ownerFilter = "all"; // Owner Studio inbox filter

  // Draft state for Owner Structured Intake Form (preserved across re-renders!)
  let _draft = {
    category: "Payment / Scholar Pass",
    priority: "NORMAL",
    subject: "",
    reference_info: "",
    description: "",
    contact_info: "",
  };

  function haptic(type = "light") {
    try {
      if (!tg || !tg.HapticFeedback) return;
      if (type === "selection") tg.HapticFeedback.selectionChanged();
      else if (type === "success" || type === "error") tg.HapticFeedback.notificationOccurred(type);
      else tg.HapticFeedback.impactOccurred(type);
    } catch (_) {}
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

  // ============================================================================
  // FLOATING HELP FAB + PROFILE CARD MOUNTING
  // ============================================================================
  function shouldHideFab() {
    const cbt = $("cbt-v21-portal");
    if (cbt && !cbt.classList.contains("hidden")) return true;
    const ov = $("overlay-root");
    if (ov && !ov.classList.contains("hidden")) return true;
    const auth = $("v23-web-auth-overlay");
    if (auth && !auth.classList.contains("hidden")) return true;
    const th = $("pv57-theater");
    if (th) return true;
    return false;
  }

  function ensureHelpFab() {
    let fab = $("v24-help-fab");
    if (!fab) {
      fab = document.createElement("button");
      fab.id = "v24-help-fab";
      fab.type = "button";
      document.body.appendChild(fab);
    }
    if (!fab.dataset.v61Bound) {
      fab.dataset.v61Bound = "1";
      fab.innerHTML = `${svg("headset")}<span>Help &amp; Support</span><span class="v61-fab-dot"></span>`;
      fab.onclick = (e) => { e.preventDefault(); e.stopPropagation(); openSupportModal("ai"); };
    }
    fab.classList.toggle("hidden", shouldHideFab());
  }

  function upgradeProfileHelpCard() {
    const card = $("v24-prof-help-card");
    if (card && !card.dataset.v61Upgraded) {
      card.dataset.v61Upgraded = "1";
      card.innerHTML = `
        <div style="display:flex;align-items:center;gap:12px;min-width:0">
          <div class="v61-av" style="width:38px;height:38px;border-radius:12px">${svg("headset")}</div>
          <div style="min-width:0">
            <div class="bold small">ELISHA Help &amp; Support Desk</div>
            <div class="muted xs">Personal AI Assistant (EN / Hinglish) &amp; Direct Owner Ticket Desk</div>
          </div>
        </div>
        <button type="button" class="btn btn-primary btn-sm" id="v61-prof-open">Open Desk</button>`;
      $("v61-prof-open").onclick = () => openSupportModal("ai");
    }
  }

  // ============================================================================
  // OPEN / CLOSE & RENDER MODAL
  // ============================================================================
  async function openSupportModal(startTab = "ai", prefillCategory = "") {
    haptic("light");
    _open = true;
    if (startTab === "ai" || startTab === "owner") _tab = startTab;
    if (prefillCategory && OWNER_CATS.includes(prefillCategory)) _draft.category = prefillCategory;
    drawModal(true);
    try {
      const data = await api("/api/v61/support/hub");
      _state = data;
      if (!_draft.contact_info && data.default_contact) _draft.contact_info = data.default_contact;
    } catch (err) {
      toast("Could not load Support Desk: " + err.message);
    }
    drawModal(false);
  }

  function closeSupportModal() {
    _open = false;
    $("v61-support-backdrop")?.classList.add("hidden");
  }

  function renderAiSection(T) {
    const msgs = (_state && _state.ai_messages) || [];
    const bodyHtml = !msgs.length ? `
      <div class="v61-welcome-card">
        <div style="display:flex;align-items:center;gap:10px">
          <div class="v61-av" style="width:34px;height:34px;border-radius:11px">${svg("sparkle")}</div>
          <div style="font-size:15px;font-weight:800;color:var(--text)">${esc(T.welcomeTitle)}</div>
        </div>
        <div style="font-size:13.5px;color:var(--muted);line-height:1.5">${formatRichText(T.welcomeBody)}</div>
        <div class="v61-quick-grid">
          ${T.quickQs.map((q, i) => `
            <button type="button" class="v61-quick-btn" data-v61-quick="${i}">
              <span>${esc(q)}</span>${svg("chevR", "v61-ico-sm")}
            </button>
          `).join("")}
        </div>
      </div>
    ` : msgs.map((m) => {
      const isUser = m.sender === "user";
      const timeTxt = shortTime(m.created_at);
      const suggestOwn = !isUser && Number(m.suggest_owner || 0) === 1;
      return `
        <div class="v61-mrow ${isUser ? "user" : "ai"}">
          <div class="v61-mmeta">
            <span>${isUser ? "You" : "ELISHA Assistant"}</span>
            ${timeTxt ? `<span>· ${esc(timeTxt)}</span>` : ""}
          </div>
          <div class="v61-mbub">${formatRichText(m.message)}</div>
          ${suggestOwn ? `
            <div class="v61-handoff-card">
              <span style="font-size:12px;font-weight:700;color:var(--text)">${esc(T.handoffTitle)}</span>
              <button type="button" class="v61-handoff-btn" data-v61-goto-own="${esc(m.category || "Other")}">
                ${svg("shield", "v61-ico-sm")}<span>${esc(T.handoffBtn)}</span>${svg("chevR", "v61-ico-sm")}
              </button>
            </div>
          ` : ""}
        </div>
      `;
    }).join("");

    const typingHtml = _busyAi ? `
      <div class="v61-mrow ai">
        <div class="v61-mmeta"><span>ELISHA Assistant</span></div>
        <div class="v61-mbub"><div class="v61-typing"><span></span><span></span><span></span></div></div>
      </div>` : "";

    return {
      topStrip: `
        <div class="v61-topics">
          ${AI_TOPICS.map((tp) => `<button type="button" class="v61-tchip ${_aiTopic === tp ? "active" : ""}" data-v61-tp="${esc(tp)}">${esc(tp)}</button>`).join("")}
        </div>`,
      body: bodyHtml + typingHtml,
      dock: `
        <form class="v61-dock" id="v61-ai-form">
          <input type="text" class="v61-dock-inp" id="v61-ai-inp" placeholder="${esc(T.aiPlaceholder)}" autocomplete="off" ${_busyAi ? "disabled" : ""} />
          <button type="submit" class="v61-send-btn" aria-label="Send" ${_busyAi ? "disabled" : ""}>${svg("send")}</button>
        </form>`,
    };
  }

  function renderOwnerSection(T) {
    const tk = _state && _state.owner_ticket ? _state.owner_ticket : null;
    const past = (_state && _state.past_tickets) || [];

    // STATE A: NO ACTIVE OWNER TICKET -> MANDATORY STRUCTURED INTAKE FORM!
    if (!tk) {
      const isPay = _draft.category === "Payment / Scholar Pass";
      const subLen = _draft.subject.trim().length;
      const descLen = _draft.description.trim().length;
      const refLen = _draft.reference_info.trim().length;
      const canSubmit = !_busyOwn && subLen >= 6 && descLen >= 20 && (!isPay || refLen >= 4);

      const pastHtml = past.length ? `
        <details style="margin-top:4px;border:1px solid var(--border);border-radius:14px;padding:10px 14px;background:var(--card)">
          <summary style="cursor:pointer;font-size:12.5px;font-weight:800;color:var(--muted)">${esc(T.pastTitle)} (${past.length})</summary>
          <div style="display:flex;flex-direction:column;gap:8px;margin-top:10px">
            ${past.map((p) => `
              <div style="padding:9px 11px;border-radius:11px;background:var(--card-2);border:1px solid var(--border);font-size:12px">
                <div style="display:flex;justify-content:space-between;gap:8px">
                  <b>#${p.id} · ${esc(p.subject || p.category)}</b>
                  <span class="v61-badge replied">Resolved</span>
                </div>
                <div class="muted" style="font-size:11px;margin-top:3px">${esc(p.category)}${p.reference_info ? ` · Ref: ${esc(p.reference_info)}` : ""} · ${esc(String(p.updated_at || "").slice(0, 10))}</div>
              </div>
            `).join("")}
          </div>
        </details>` : "";

      return {
        topStrip: "",
        body: `
          <div class="v61-intake-banner">
            <div style="color:#d97706;margin-top:1px">${svg("shield", "v61-ico-lg")}</div>
            <div>
              <div style="font-size:13.5px;font-weight:800;color:var(--text)">${esc(T.intakeTitle)}</div>
              <div style="font-size:12.2px;color:var(--muted);line-height:1.45;margin-top:3px">${esc(T.intakeBody)}</div>
            </div>
          </div>

          <form class="v61-form" id="v61-own-create-form">
            <div class="v61-field">
              <div class="v61-lbl"><span>${esc(T.lblCat)}</span></div>
              <div class="v61-pill-group">
                ${OWNER_CATS.map((c) => `<button type="button" class="v61-tchip ${_draft.category === c ? "active" : ""}" data-v61-ocat="${esc(c)}">${esc(c)}</button>`).join("")}
              </div>
            </div>

            <div class="v61-field">
              <div class="v61-lbl"><span>${esc(T.lblPrio)}</span></div>
              <div class="v61-prio-seg">
                ${["NORMAL", "HIGH", "URGENT"].map((p) => `<button type="button" class="v61-prio-btn ${p} ${_draft.priority === p ? "active" : ""}" data-v61-prio="${p}">${p[0] + p.slice(1).toLowerCase()}</button>`).join("")}
              </div>
            </div>

            <div class="v61-field">
              <div class="v61-lbl">
                <span>${esc(T.lblSubj)} *</span>
                <span class="v61-lbl-hint ${subLen >= 6 ? "ok" : ""}" id="v61-sub-cnt">${subLen} / 6 min</span>
              </div>
              <input type="text" class="v61-inp" id="v61-f-sub" maxlength="120" value="${esc(_draft.subject)}" placeholder="${esc(T.phSubj)}" />
            </div>

            <div class="v61-field">
              <div class="v61-lbl">
                <span>${esc(isPay ? T.lblRefPay : T.lblRefGen)}${isPay ? " *" : ""}</span>
                <span class="v61-lbl-hint ${isPay ? (refLen >= 4 ? "ok" : "req") : ""}" id="v61-ref-cnt">${isPay ? (refLen >= 4 ? "Verified" : "Required") : "Optional"}</span>
              </div>
              <input type="text" class="v61-inp" id="v61-f-ref" maxlength="140" value="${esc(_draft.reference_info)}" placeholder="${esc(isPay ? T.phRefPay : T.phRefGen)}" />
            </div>

            <div class="v61-field">
              <div class="v61-lbl">
                <span>${esc(T.lblDesc)} *</span>
                <span class="v61-lbl-hint ${descLen >= 20 ? "ok" : ""}" id="v61-desc-cnt">${descLen} / 20 min</span>
              </div>
              <textarea class="v61-ta" id="v61-f-desc" maxlength="1500" placeholder="${esc(T.phDesc)}">${esc(_draft.description)}</textarea>
            </div>

            <div class="v61-field">
              <div class="v61-lbl"><span>${esc(T.lblContact)}</span></div>
              <input type="text" class="v61-inp" id="v61-f-contact" maxlength="100" value="${esc(_draft.contact_info)}" placeholder="${esc(T.phContact)}" />
            </div>

            <button type="submit" class="v61-submit-btn" id="v61-f-submit" ${canSubmit ? "" : "disabled"}>
              ${svg("send", "v61-ico-sm")}<span>${esc(_busyOwn ? T.submitting : T.submitBtn)}</span>
            </button>
          </form>
          ${pastHtml}
        `,
        dock: "",
      };
    }

    // STATE B: ACTIVE OWNER TICKET OPEN -> DIRECT OWNER THREAD (ZERO AI BOT REPLIES!)
    const msgs = (_state && _state.owner_messages) || [];
    const waitCnt = Number((_state && _state.owner_waiting_count) || 0);
    const isReplied = tk.status === "owner_replied";
    const blockedFlood = waitCnt >= 3;

    const threadHtml = msgs.map((m) => {
      const cls = m.sender === "user" ? "user" : (m.sender === "owner" ? "owner" : "system");
      const who = m.sender === "user" ? "You" : (m.sender === "owner" ? "Owner (Musaddik)" : "");
      const timeTxt = shortTime(m.created_at);
      return `
        <div class="v61-mrow ${cls}">
          ${who ? `<div class="v61-mmeta"><span>${esc(who)}</span>${timeTxt ? `<span>· ${esc(timeTxt)}</span>` : ""}</div>` : ""}
          <div class="v61-mbub">${formatRichText(m.message)}</div>
        </div>
      `;
    }).join("");

    return {
      topStrip: "",
      body: `
        <div class="v61-ticket-pin">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
              <span class="v61-badge cat">Ticket #${tk.id}</span>
              <span class="v61-badge ${isReplied ? "replied" : "wait"}">${isReplied ? "Owner Replied" : "Waiting for Owner"}</span>
              ${tk.priority === "URGENT" ? `<span class="v61-badge urgent">URGENT</span>` : ""}
            </div>
            <button type="button" class="v61-tchip" id="v61-own-resolve" style="padding:4px 10px;font-size:11px">${esc(T.resolveBtn)}</button>
          </div>
          <div style="font-size:15px;font-weight:800;color:var(--text)">${esc(tk.subject || tk.category)}</div>
          <div style="font-size:12px;color:var(--muted);display:flex;gap:10px;flex-wrap:wrap">
            <span>Category: <b>${esc(tk.category)}</b></span>
            ${tk.reference_info ? `<span>Ref: <code>${esc(tk.reference_info)}</code></span>` : ""}
          </div>
          <div style="font-size:11.5px;color:#059669;font-weight:700;display:flex;align-items:center;gap:5px">
            ${svg("lock", "v61-ico-sm")}<span>${esc(T.ticketBotOff)}</span>
          </div>
        </div>
        ${threadHtml}
      `,
      dock: blockedFlood ? `
        <div class="v61-dock" style="justify-content:center;font-size:12.5px;font-weight:700;color:var(--muted)">
          ${svg("info", "v61-ico-sm")}<span>${esc(T.waitLimit)}</span>
        </div>
      ` : `
        <form class="v61-dock" id="v61-own-msg-form">
          <input type="text" class="v61-dock-inp" id="v61-own-inp" placeholder="${esc(T.ownPh)}" autocomplete="off" ${_busyOwn ? "disabled" : ""} />
          <button type="submit" class="v61-send-btn" aria-label="Send to Owner" ${_busyOwn ? "disabled" : ""}>${svg("send")}</button>
        </form>`,
    };
  }

  function drawModal(loading = false) {
    let bd = $("v61-support-backdrop");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v61-support-backdrop";
      bd.addEventListener("click", (e) => { if (e.target === bd) closeSupportModal(); });
      document.body.appendChild(bd);
    }
    bd.classList.remove("hidden");

    const T = COPY[_lang] || COPY.hinglish;
    const hasOwnTicket = !!(_state && _state.owner_ticket);
    const ownReplied = hasOwnTicket && _state.owner_ticket.status === "owner_replied";

    let sec = { topStrip: "", body: `<div class="loader-wrap"><div class="spinner"></div></div>`, dock: "" };
    if (!loading && _state) {
      sec = _tab === "ai" ? renderAiSection(T) : renderOwnerSection(T);
    }

    bd.innerHTML = `
      <div class="v61-shell">
        <div class="v61-head">
          <div class="v61-head-row">
            <div class="v61-brand">
              <div class="v61-av">
                <img data-el-avatar="/api/avatar/bot" alt="ELISHA" onerror="this.style.display='none'" />
                <span class="v61-av-online"></span>
              </div>
              <div style="min-width:0">
                <div class="v61-title">${esc(T.title)}</div>
                <div class="v61-sub">${esc(_tab === "ai" ? T.subAi : T.subOwn)}</div>
              </div>
            </div>
            <div class="v61-head-right">
              <div class="v61-lang-seg" role="group" aria-label="Language">
                <button type="button" class="v61-lang-btn ${_lang === "en" ? "active" : ""}" data-v61-lang="en">EN</button>
                <button type="button" class="v61-lang-btn ${_lang === "hinglish" ? "active" : ""}" data-v61-lang="hinglish">Hinglish</button>
              </div>
              ${_tab === "ai"
                ? `<button type="button" class="v61-icon-btn" id="v61-ai-clear" title="Clear Chat">${svg("trash", "v61-ico-sm")}</button>`
                : `<button type="button" class="v61-icon-btn" id="v61-own-ref" title="Refresh">${svg("refresh", "v61-ico-sm")}</button>`}
              <button type="button" class="v61-icon-btn" id="v61-close" aria-label="Close">${svg("close", "v61-ico-sm")}</button>
            </div>
          </div>

          <div class="v61-tabs">
            <button type="button" class="v61-tab ${_tab === "ai" ? "active" : ""}" data-v61-tab="ai">
              ${svg("sparkle", "v61-ico-sm")}<span>${esc(T.tabAi)}</span>
            </button>
            <button type="button" class="v61-tab owner-tab ${_tab === "owner" ? "active" : ""}" data-v61-tab="owner">
              ${svg("shield", "v61-ico-sm")}<span>${esc(T.tabOwn)}</span>
              ${hasOwnTicket ? `<span class="v61-tab-pill ${ownReplied ? "" : "live"}">${ownReplied ? "Reply" : "Open"}</span>` : ""}
            </button>
          </div>
        </div>

        ${sec.topStrip}
        <div class="v61-body" id="v61-body">${sec.body}</div>
        ${sec.dock}
      </div>
    `;

    bindModalEvents(bd, T);
    if (_tab === "ai" || hasOwnTicket) {
      const bodyEl = $("v61-body");
      if (bodyEl) bodyEl.scrollTop = bodyEl.scrollHeight;
    }
  }

  function updateIntakeValidationUI() {
    const isPay = _draft.category === "Payment / Scholar Pass";
    const subLen = _draft.subject.trim().length;
    const descLen = _draft.description.trim().length;
    const refLen = _draft.reference_info.trim().length;

    const sc = $("v61-sub-cnt");
    if (sc) { sc.textContent = `${subLen} / 6 min`; sc.className = `v61-lbl-hint ${subLen >= 6 ? "ok" : ""}`; }
    const rc = $("v61-ref-cnt");
    if (rc && isPay) { rc.textContent = refLen >= 4 ? "Verified" : "Required"; rc.className = `v61-lbl-hint ${refLen >= 4 ? "ok" : "req"}`; }
    const dc = $("v61-desc-cnt");
    if (dc) { dc.textContent = `${descLen} / 20 min`; dc.className = `v61-lbl-hint ${descLen >= 20 ? "ok" : ""}`; }
    const sb = $("v61-f-submit");
    if (sb) sb.disabled = _busyOwn || !(subLen >= 6 && descLen >= 20 && (!isPay || refLen >= 4));
  }

  async function sendAiText(msg) {
    const clean = String(msg || "").trim();
    if (!clean || _busyAi) return;
    haptic("light");
    if (!_state) _state = { ai_messages: [], owner_messages: [] };
    _state.ai_messages = (_state.ai_messages || []).concat([{ sender: "user", message: clean, created_at: "" }]);
    _busyAi = true;
    drawModal(false);
    try {
      const fresh = await api("/api/v61/support/ai/send", {
        method: "POST",
        body: { message: clean, category: _aiTopic, lang: _lang },
      });
      _state = fresh;
    } catch (err) {
      toast(err.message);
    } finally {
      _busyAi = false;
      drawModal(false);
      $("v61-ai-inp")?.focus();
    }
  }

  function bindModalEvents(bd, T) {
    $("v61-close")?.addEventListener("click", closeSupportModal);

    // Language toggle (EN | Hinglish)
    bd.querySelectorAll("[data-v61-lang]").forEach((b) => {
      b.onclick = () => {
        haptic("selection");
        _lang = b.getAttribute("data-v61-lang") === "en" ? "en" : "hinglish";
        try { localStorage.setItem(LANG_KEY, _lang); } catch (_) {}
        drawModal(false);
      };
    });

    // Section tabs (ELISHA Assistant vs Contact Owner)
    bd.querySelectorAll("[data-v61-tab]").forEach((b) => {
      b.onclick = () => {
        haptic("selection");
        _tab = b.getAttribute("data-v61-tab") === "owner" ? "owner" : "ai";
        drawModal(false);
      };
    });

    // AI Tab controls
    bd.querySelectorAll("[data-v61-tp]").forEach((b) => {
      b.onclick = () => { haptic("selection"); _aiTopic = b.getAttribute("data-v61-tp") || "General"; drawModal(false); };
    });
    bd.querySelectorAll("[data-v61-quick]").forEach((b) => {
      b.onclick = () => {
        const idx = Number(b.getAttribute("data-v61-quick"));
        if (T.quickQs[idx]) sendAiText(T.quickQs[idx]);
      };
    });
    bd.querySelectorAll("[data-v61-goto-own]").forEach((b) => {
      b.onclick = () => {
        haptic("light");
        const cat = b.getAttribute("data-v61-goto-own");
        if (cat && OWNER_CATS.includes(cat)) _draft.category = cat;
        _tab = "owner";
        drawModal(false);
      };
    });
    $("v61-ai-clear")?.addEventListener("click", async () => {
      haptic("light");
      try {
        _state = await api("/api/v61/support/ai/clear", { method: "POST", body: {} });
        toast(T.clearConfirm);
        drawModal(false);
      } catch (err) { toast(err.message); }
    });
    $("v61-ai-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const inp = $("v61-ai-inp");
      const val = (inp?.value || "").trim();
      if (val) sendAiText(val);
    });

    // Owner Tab: Refresh
    $("v61-own-ref")?.addEventListener("click", async () => {
      haptic("light");
      try {
        _state = await api("/api/v61/support/hub");
        drawModal(false);
      } catch (err) { toast(err.message); }
    });

    // Owner Tab: Structured Intake Form bindings
    bd.querySelectorAll("[data-v61-ocat]").forEach((b) => {
      b.onclick = () => { haptic("selection"); _draft.category = b.getAttribute("data-v61-ocat"); drawModal(false); };
    });
    bd.querySelectorAll("[data-v61-prio]").forEach((b) => {
      b.onclick = () => { haptic("selection"); _draft.priority = b.getAttribute("data-v61-prio"); drawModal(false); };
    });
    $("v61-f-sub")?.addEventListener("input", (e) => { _draft.subject = e.target.value; updateIntakeValidationUI(); });
    $("v61-f-ref")?.addEventListener("input", (e) => { _draft.reference_info = e.target.value; updateIntakeValidationUI(); });
    $("v61-f-desc")?.addEventListener("input", (e) => { _draft.description = e.target.value; updateIntakeValidationUI(); });
    $("v61-f-contact")?.addEventListener("input", (e) => { _draft.contact_info = e.target.value; });

    $("v61-own-create-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (_busyOwn) return;
      _busyOwn = true;
      updateIntakeValidationUI();
      try {
        const res = await api("/api/v61/support/owner/create", {
          method: "POST",
          body: Object.assign({ lang: _lang }, _draft),
        });
        _state = res;
        _draft.subject = ""; _draft.reference_info = ""; _draft.description = "";
        haptic("success");
        toast(_lang === "en" ? "Request submitted to Owner!" : "Request Owner ko bhej diya gaya hai!");
      } catch (err) {
        haptic("error");
        toast(err.message);
      } finally {
        _busyOwn = false;
        drawModal(false);
      }
    });

    // Owner Tab: Active Ticket Follow-up & Member Resolve
    $("v61-own-msg-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const inp = $("v61-own-inp");
      const val = (inp?.value || "").trim();
      const tk = _state && _state.owner_ticket;
      if (!val || !tk || _busyOwn) return;
      _busyOwn = true;
      drawModal(false);
      try {
        _state = await api("/api/v61/support/owner/send", {
          method: "POST",
          body: { ticket_id: tk.id, message: val, lang: _lang },
        });
        haptic("success");
      } catch (err) {
        haptic("error");
        toast(err.message);
      } finally {
        _busyOwn = false;
        drawModal(false);
        $("v61-own-inp")?.focus();
      }
    });

    $("v61-own-resolve")?.addEventListener("click", async () => {
      const tk = _state && _state.owner_ticket;
      if (!tk) return;
      haptic("light");
      try {
        _state = await api("/api/v61/support/owner/resolve", {
          method: "POST",
          body: { ticket_id: tk.id },
        });
        toast(_lang === "en" ? "Ticket closed." : "Ticket close kar diya gaya.");
        drawModal(false);
      } catch (err) { toast(err.message); }
    });
  }

  // ============================================================================
  // UPGRADED OWNER STUDIO SUPPORT INBOX (ONLY STRUCTURED OWNER DESK TICKETS!)
  // ============================================================================
  function mountOwnerSupportInbox() {
    const vr = $("view-root");
    if (!vr || !vr.textContent.includes("Owner Command Studio")) return;
    const isDash = Array.from(vr.querySelectorAll("button")).some(
      (b) => b.textContent.includes("Dashboard") && (b.classList.contains("active") || b.classList.contains("btn-primary") || b.getAttribute("aria-selected") === "true")
    );
    if (!isDash) return;

    const stack = vr.querySelector(":scope > .stack") || vr.firstElementChild;
    if (!stack) return;

    let card = $("v24-owner-support-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v24-owner-support-card";
      card.className = "v24-own-card sup";
      stack.appendChild(card);
    }
    if (card.dataset.v61OwnerInbox) return;
    card.dataset.v61OwnerInbox = "1";

    async function drawOwnerInbox() {
      try {
        const res = await api(`/api/owner/v24/support/tickets?status=${encodeURIComponent(_ownerFilter)}`);
        const tickets = (res && res.tickets) || [];
        if (!$("v24-owner-support-card")) return;

        card.innerHTML = `
          <div class="row-between" style="flex-wrap:wrap;gap:8px">
            <div>
              <div class="bold" style="font-size:15px">Owner Direct Support Inbox</div>
              <div class="muted xs">Only verified structured tickets · <b>${res.escalated_count || 0} waiting</b> for your reply</div>
            </div>
            <button type="button" class="btn btn-soft btn-sm" id="v61-own-inb-ref">Refresh</button>
          </div>
          <div class="v61-pill-group">
            ${[["all", "All"], ["escalated", "Waiting"], ["owner_replied", "Replied"], ["resolved", "Resolved"]].map(([k, lbl]) =>
              `<button type="button" class="v61-tchip ${_ownerFilter === k ? "active" : ""}" data-v61-of="${k}">${lbl}</button>`
            ).join("")}
          </div>
          ${tickets.length ? `
            <div class="stack" style="gap:10px;max-height:420px;overflow-y:auto">
              ${tickets.slice(0, 20).map((t) => {
                const msgs = (t.messages || []).slice(-5);
                return `
                  <div class="v24-own-item">
                    <div class="row-between" style="flex-wrap:wrap;gap:6px">
                      <div class="bold xs">#${t.id} · ${esc(t.user_name)}${t.username ? ` (@${esc(t.username)})` : ""} · ${esc(t.category)}</div>
                      <div style="display:flex;gap:5px;align-items:center">
                        <span class="v61-badge ${t.priority === "URGENT" ? "urgent" : "cat"}">${esc(t.priority || "NORMAL")}</span>
                        <span class="v61-badge ${t.status === "escalated" ? "wait" : "replied"}">${esc(t.status === "escalated" ? "WAITING" : (t.status === "owner_replied" ? "REPLIED" : "RESOLVED"))}</span>
                      </div>
                    </div>
                    ${t.subject ? `<div class="bold small">${esc(t.subject)}</div>` : ""}
                    ${(t.reference_info || t.contact_info) ? `
                      <div class="xs muted">
                        ${t.reference_info ? `<b>Ref/UTR:</b> <code>${esc(t.reference_info)}</code>` : ""}
                        ${t.contact_info ? ` · <b>Contact:</b> ${esc(t.contact_info)}` : ""}
                      </div>` : ""}
                    <div class="stack" style="gap:4px;font-size:12px;padding:8px 10px;border-radius:10px;background:var(--card)">
                      ${msgs.map((m) => `<div><b>${m.sender === "user" ? "Member" : (m.sender === "owner" ? "You" : "System")}:</b> ${esc(m.message.slice(0, 280))}</div>`).join("")}
                    </div>
                    <div class="row-wrap" style="gap:6px">
                      <input type="text" class="input" style="flex:1;min-width:160px;padding:7px 10px;font-size:12.5px" id="v61-rep-${t.id}" placeholder="Type direct reply to member..." />
                      <button type="button" class="btn btn-primary btn-sm" data-v61-rep="${t.id}">Reply</button>
                      ${t.status !== "resolved" ? `<button type="button" class="btn btn-soft btn-sm" data-v61-res="${t.id}">Resolve</button>` : ""}
                    </div>
                  </div>`;
              }).join("")}
            </div>` : `<div class="muted xs">No Owner Desk tickets in this filter. ELISHA Assistant handles normal chats cleanly!</div>`}`;

        $("v61-own-inb-ref").onclick = drawOwnerInbox;
        card.querySelectorAll("[data-v61-of]").forEach((b) => {
          b.onclick = () => { _ownerFilter = b.getAttribute("data-v61-of") || "all"; drawOwnerInbox(); };
        });
        card.querySelectorAll("[data-v61-rep]").forEach((b) => {
          b.onclick = async () => {
            const tid = Number(b.getAttribute("data-v61-rep"));
            const val = ($("v61-rep-" + tid)?.value || "").trim();
            if (!val) return;
            try {
              await api("/api/owner/v24/support/reply", { method: "POST", body: { ticket_id: tid, reply_text: val, mark_resolved: false } });
              toast("Reply sent to member's Owner Desk!");
              drawOwnerInbox();
            } catch (err) { toast(err.message); }
          };
        });
        card.querySelectorAll("[data-v61-res]").forEach((b) => {
          b.onclick = async () => {
            const tid = Number(b.getAttribute("data-v61-res"));
            const val = ($("v61-rep-" + tid)?.value || "").trim();
            try {
              await api("/api/owner/v24/support/reply", { method: "POST", body: { ticket_id: tid, reply_text: val, mark_resolved: true } });
              toast(`Ticket #${tid} marked resolved!`);
              drawOwnerInbox();
            } catch (err) { toast(err.message); }
          };
        });
      } catch (err) {
        if ($("v24-owner-support-card")) $("v24-owner-support-card").innerHTML = `<div class="muted xs">${esc(err.message)}</div>`;
      }
    }
    drawOwnerInbox();
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && _open) closeSupportModal();
  });

  function boot() {
    ensureHelpFab();
    upgradeProfileHelpCard();
    mountOwnerSupportInbox();
    if (typeof MutationObserver !== "undefined") {
      let t = 0;
      new MutationObserver(() => {
        if (t) return;
        t = setTimeout(() => {
          t = 0;
          ensureHelpFab();
          upgradeProfileHelpCard();
          mountOwnerSupportInbox();
        }, 160);
      }).observe(document.body, { childList: true, subtree: true });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  window.__ELISHA_OPEN_SUPPORT_V61__ = openSupportModal;
})();
