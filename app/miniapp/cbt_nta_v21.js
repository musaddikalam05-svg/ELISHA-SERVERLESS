/* ✨ELISHA ACADEMY v21.0 — Authentic NTA NEET Computer-Based Test (CBT) Platform */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  const SUBJECTS = ["Physics", "Chemistry", "Botany", "Zoology", "Mathematics"];
  const SUBJ_COLORS = { Physics: "#2563eb", Chemistry: "#d97706", Botany: "#16a34a", Zoology: "#db2777", Mathematics: "#6366f1" };

  let _bootUser = null;
  let _dashCache = null;
  let _dashFilter = "all";
  let _nativeTestsHidden = null;

  // Live CBT Exam Session State
  let _exam = null;
  let _timerHandle = null;
  let _saveDebounce = null;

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
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const txt = await res.text();
    let data = {};
    try { data = txt ? JSON.parse(txt) : {}; } catch (_) { data = { error: txt }; }
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.payload = data;
      throw err;
    }
    return data;
  }

  async function loadUser() {
    if (_bootUser) return _bootUser;
    try {
      if (typeof window.__ELISHA_GET_BOOT__ === "function") {
        const b = await window.__ELISHA_GET_BOOT__(false);
        if (b && b.user) _bootUser = b.user;
      } else if (typeof window.__ELISHA_GET_CACHED_BOOT__ === "function") {
        const b = window.__ELISHA_GET_CACHED_BOOT__();
        if (b && b.user) _bootUser = b.user;
      }
    } catch (_) {}
    if (!_bootUser && tg && tg.initDataUnsafe && tg.initDataUnsafe.user) {
      const tu = tg.initDataUnsafe.user;
      _bootUser = {
        user_id: tu.id || 0,
        first_name: [tu.first_name, tu.last_name].filter(Boolean).join(" ") || "Candidate",
        photo_url: tu.photo_url || "",
        is_owner: false,
      };
    }
    return _bootUser || { user_id: 0, first_name: "NEET Candidate", photo_url: "", is_owner: false };
  }

  function ensurePortal() {
    let p = $("cbt-v21-portal");
    if (!p) {
      p = document.createElement("div");
      p.id = "cbt-v21-portal";
      p.className = "hidden";
      document.body.appendChild(p);
    }
    return p;
  }

  function closePortal() {
    stopTimer();
    const p = $("cbt-v21-portal");
    if (p) {
      p.classList.add("hidden");
      p.innerHTML = "";
    }
    closeCbtModal();
    _exam = null;
    // Refresh test dashboard to reflect new attempt count / Result Declared!
    _dashCache = null;
    const vr = $("view-root");
    if (vr && vr.querySelector("#cbt-v21-dash-root")) {
      vr.querySelector("#cbt-v21-dash-root").remove();
      mountTestDashboard(vr);
    }
  }

  function openCbtModal(html, wide = false) {
    closeCbtModal();
    const bd = document.createElement("div");
    bd.id = "cbt-v21-modal-bd";
    bd.className = "cbt-modal-backdrop";
    bd.innerHTML = `<div class="cbt-modal-box ${wide ? "wide" : ""}">${html}</div>`;
    bd.onclick = (e) => { if (e.target === bd) closeCbtModal(); };
    document.body.appendChild(bd);
    return bd;
  }

  function closeCbtModal() {
    $("cbt-v21-modal-bd")?.remove();
  }

  // ============================================================================
  // MATHEMATICAL EQUATION & CHEMICAL FORMULA RENDERER (Zero External CDN!)
  // ============================================================================
  function renderMathHtml(raw) {
    let s = esc(raw || "");
    // Convert common LaTeX tokens cleanly into crisp HTML/Unicode
    const greek = {
      "\\alpha": "α", "\\beta": "β", "\\gamma": "γ", "\\delta": "δ", "\\Delta": "Δ",
      "\\theta": "θ", "\\lambda": "λ", "\\mu": "μ", "\\pi": "π", "\\sigma": "σ",
      "\\omega": "ω", "\\Omega": "Ω", "\\phi": "φ", "\\Phi": "Φ", "\\epsilon": "ε",
      "\\varepsilon": "ε", "\\rho": "ρ", "\\tau": "τ", "\\eta": "η", "\\nu": "ν",
      "\\times": "×", "\\cdot": "·", "\\pm": "±", "\\mp": "∓", "\\div": "÷",
      "\\leq": "≤", "\\le": "≤", "\\geq": "≥", "\\ge": "≥", "\\neq": "≠", "\\approx": "≈",
      "\\infty": "∞", "\\rightarrow": "→", "\\to": "→", "\\leftarrow": "←", "\\rightleftharpoons": "⇌",
      "\\degree": "°", "\\circ": "°", "\\propto": "∝", "\\equiv": "≡", "\\in": "∈",
    };
    Object.keys(greek).forEach((k) => {
      s = s.split(k).join(greek[k]);
    });
    // Strip $...$ and \(...\) delimiters while italicizing simple math variables cleanly
    s = s.replace(/\$\$([\s\S]*?)\$\$/g, '<span style="font-family:Georgia,serif;font-style:italic">$1</span>');
    s = s.replace(/\$([^$]+?)\$/g, '<span style="font-family:Georgia,serif;font-style:italic">$1</span>');
    s = s.replace(/\\\(([^)]+?)\\\)/g, '<span style="font-family:Georgia,serif;font-style:italic">$1</span>');
    // \frac{a}{b} -> inline fraction
    s = s.replace(/\\frac\{([^}]+)\}\{([^}]+)\}/g, '<span style="display:inline-flex;flex-direction:column;align-items:center;vertical-align:middle;font-size:0.86em;line-height:1.1;margin:0 2px"><span style="border-bottom:1px solid currentColor;padding:0 3px">$1</span><span style="padding:0 3px">$2</span></span>');
    // \sqrt{x} -> √(x)
    s = s.replace(/\\sqrt\{([^}]+)\}/g, '√(<span style="text-decoration:overline">$1</span>)');
    // Superscripts x^{2} or x^2 and subscripts H_{2}O or v_0
    s = s.replace(/\^\{([^}]+)\}/g, "<sup>$1</sup>").replace(/\^([0-9+\-n])/g, "<sup>$1</sup>");
    s = s.replace(/_\{([^}]+)\}/g, "<sub>$1</sub>").replace(/_([0-9a-zA-Z])/g, "<sub>$1</sub>");
    return s;
  }

  function formatHHMMSS(sec) {
    const s = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    const pad = (n) => String(n).padStart(2, "0");
    return `${pad(h)}:${pad(m)}:${pad(r)}`;
  }

  function formatDurationWords(sec) {
    const s = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    if (h > 0) return `${h}h ${m}m ${r}s`;
    if (m > 0) return `${m}m ${r}s`;
    return `${r}s`;
  }

  // ============================================================================
  // 1) VIEW SYLLABUS MODAL (Matches Reference Screenshot 54614.png)
  // ============================================================================
  async function openSyllabusModal(testObj) {
    haptic("light");
    openCbtModal(`
      <div class="cbt-modal-hdr">
        <h3>Syllabus</h3>
        <button type="button" class="cbt-modal-x" id="cbt-syl-x">✕</button>
      </div>
      <div class="cbt-modal-body"><div style="text-align:center;padding:24px;color:#64748b">Loading syllabus...</div></div>`);
    $("cbt-syl-x").onclick = closeCbtModal;

    try {
      const syl = await api(`/api/v21/cbt/syllabus/${encodeURIComponent(testObj.id)}`);
      const phy = (syl.physics || []).join(", ") || "Full NCERT Physics Syllabus";
      const chem = (syl.chemistry || []).join(", ") || "Full NCERT Chemistry Syllabus";
      const bio = (syl.biology || []).join(", ") || "Full NCERT Biology Syllabus";

      openCbtModal(`
        <div class="cbt-modal-hdr">
          <h3>Syllabus</h3>
          <div style="display:flex;align-items:center;gap:10px">
            <span style="display:inline-flex;align-items:center;justify-content:center;width:28px;height:28px;border-radius:7px;background:#f1f5f9;font-size:11px;font-weight:800;color:#334155">A/अ</span>
            <button type="button" class="cbt-modal-x" id="cbt-syl-x">✕</button>
          </div>
        </div>
        <div class="cbt-modal-body" style="line-height:1.72;font-size:14.5px;color:#1e293b">
          <div style="font-size:12.5px;color:#64748b;margin-bottom:12px;font-weight:600">${esc(syl.title || testObj.title)}${syl.summary_note ? ` · ${esc(syl.summary_note)}` : ""}</div>
          <p style="margin:0 0 12px"><b>Physics:</b> ${esc(phy)}</p>
          <p style="margin:0 0 12px"><b>Chemistry:</b> ${esc(chem)}</p>
          ${(syl.mathematics && syl.mathematics.length) ? `<p style="margin:0 0 12px"><b>Mathematics:</b> ${esc(syl.mathematics.join(", "))}</p>` : ""}
          ${bio && !(syl.mathematics && syl.mathematics.length && (!syl.botany || !syl.botany.length) && (!syl.zoology || !syl.zoology.length)) ? `<p style="margin:0 0 8px"><b>Biology:</b> ${esc(bio)}</p>` : ""}
          ${(syl.botany && syl.botany.length && syl.zoology && syl.zoology.length) ? `
            <div style="margin-top:14px;padding:11px 13px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;font-size:13px;color:#475569">
              <div style="margin-bottom:4px"><b>🌿 Botany:</b> ${esc(syl.botany.join(", "))}</div>
              <div><b>🫀 Zoology:</b> ${esc(syl.zoology.join(", "))}</div>
            </div>` : ""}
        </div>`);
      $("cbt-syl-x").onclick = closeCbtModal;
    } catch (err) {
      toast("❌ " + err.message);
      closeCbtModal();
    }
  }

  // ============================================================================
  // 2) GENERAL INSTRUCTIONS PAGES (Page 1 & Page 2 — Exact 54620.jpg & 54622.jpg)
  // ============================================================================
  function buildDetailedInstructionsHtml(testObj, lang) {
    const isHi = lang === "Hindi";
    return `
      <div class="cbt-inst-sec-h">${isHi ? "परीक्षा विवरण (Test Details)" : "Test Details"}</div>
      <ul class="cbt-inst-ul">
        <li>${isHi
          ? "घड़ी सर्वर पर सेट होगी। स्क्रीन के ऊपरी भाग में काउंटडाउन टाइमर शेष समय दिखाएगा। टाइमर शून्य होने पर परीक्षा अपने आप सबमिट हो जाएगी।"
          : "The clock will be set at the server. The countdown timer in the top left corner of the screen will display the remaining time available for you to complete the examination. When the timer reaches zero, the examination will end by itself. You will not be required to end or submit your examination."}</li>
        <li>${isHi
          ? "स्क्रीन के दाईं ओर दिखाया गया प्रश्न पैलेट (Question Palette) निम्नलिखित प्रतीकों का उपयोग करके प्रत्येक प्रश्न की स्थिति दर्शाता है:"
          : "The Questions Palette displayed on the right side of screen will show the status of each question using one of the following symbols:"}</li>
      </ul>

      <div class="cbt-sym-list">
        <div class="cbt-sym-item"><span class="nta-ico nta-not-visited"></span><span>${isHi ? "आपने अभी तक प्रश्न नहीं देखा है (Not Visited)।" : "You have not visited the question yet."}</span></div>
        <div class="cbt-sym-item"><span class="nta-ico nta-not-answered"></span><span>${isHi ? "आपने प्रश्न का उत्तर नहीं दिया है (Not Answered)।" : "You have not answered the question."}</span></div>
        <div class="cbt-sym-item"><span class="nta-ico nta-answered"></span><span>${isHi ? "आपने प्रश्न का उत्तर दे दिया है (Answered)।" : "You have answered the question."}</span></div>
        <div class="cbt-sym-item"><span class="nta-ico nta-marked"></span><span>${isHi ? "आपने उत्तर नहीं दिया है, पर प्रश्न को पुनर्विचार के लिए चिह्नित किया है (Marked for Review)।" : "You have NOT answered the question, but have marked the question for review."}</span></div>
        <div class="cbt-sym-item"><span class="nta-ico nta-answered-marked"></span><span>${isHi ? "उत्तर दिया गया और पुनर्विचार के लिए चिह्नित प्रश्न मूल्यांकन के लिए माने जाएंगे।" : 'The question(s) "Answered and Marked for Review" will be considered for evaluation.'}</span></div>
      </div>

      <ul class="cbt-inst-ul">
        <li>${isHi
          ? "आप परीक्षा के दौरान प्रश्न बॉक्स के ऊपरी दाएं मेनू से भाषा बदल सकते हैं।"
          : "You can click on the language option on the top right corner of the question box to change the language during the exam for the entire question paper."}</li>
      </ul>

      <div class="cbt-inst-sec-h">${isHi ? "प्रश्न पर नेविगेट करना (Navigating to a Question):" : "Navigating to a Question:"}</div>
      <div style="font-size:13.5px;color:#334155">1. ${isHi ? "किसी प्रश्न का उत्तर देने के लिए निम्नलिखित करें:" : "To answer a question, do the following:"}</div>
      <ul class="cbt-inst-ul">
        <li>${isHi ? "सीधे उस क्रमांकित प्रश्न पर जाने के लिए दाईं ओर के Question Palette में प्रश्न संख्या पर क्लिक करें। ध्यान दें कि ऐसा करने से वर्तमान प्रश्न का उत्तर सेव नहीं होता।" : "Click on the question number in the Question Palette at the right of your screen to go to that numbered question directly. Note that using this option does NOT save your answer to the current question."}</li>
        <li>${isHi ? "अपना उत्तर सेव करने और अगले प्रश्न पर जाने के लिए <b>Save &amp; Next</b> पर क्लिक करें।" : "Click on <b>Save &amp; Next</b> to save your answer for the current question and then go to the next question."}</li>
        <li>${isHi ? "उत्तर सेव करने, पुनर्विचार के लिए चिह्नित करने और अगले प्रश्न पर जाने के लिए <b>Save &amp; Mark for Review</b> पर क्लिक करें।" : "Click on <b>Save &amp; Mark for Review</b> to save your answer for the current question, mark it for review, and then go to the next question."}</li>
        <li>${isHi ? "उत्तर सेव किए बिना पुनर्विचार के लिए चिह्नित करने हेतु <b>Mark for Review &amp; Next</b> पर क्लिक करें।" : "Click on <b>Mark for Review &amp; Next</b> to mark the question for review without saving an answer and move to the next question."}</li>
      </ul>

      <div class="cbt-inst-sec-h">${isHi ? "प्रश्न का उत्तर देना (Answering a Question):" : "Answering a Question:"}</div>
      <div style="font-size:13.5px;color:#334155">1. ${isHi ? "बहुविकल्पीय (MCQ) प्रश्न के लिए:" : "Procedure for answering a multiple choice type question:"}</div>
      <ul class="cbt-inst-ul">
        <li>${isHi ? "अपना उत्तर चुनने के लिए किसी एक विकल्प के बटन पर क्लिक करें।" : "To select your answer, click on the button of one of the options."}</li>
        <li>${isHi ? "चुना हुआ उत्तर हटाने के लिए उसी विकल्प पर फिर से क्लिक करें या <b>Clear</b> बटन दबाएं।" : "To deselect your chosen answer, click on the button of the chosen option again or click on the <b>Clear</b> button."}</li>
        <li>${isHi ? "अपना उत्तर बदलने के लिए किसी अन्य विकल्प पर क्लिक करें।" : "To change your chosen answer, click on the button of another option."}</li>
        <li>${isHi ? "अपना उत्तर सेव करने के लिए आपको <b>Save &amp; Next</b> बटन अवश्य दबाना होगा।" : "To save your answer, you MUST click on the <b>Save &amp; Next</b> button."}</li>
      </ul>
      <div style="font-size:13.5px;color:#334155">2. ${isHi ? "संख्यात्मक (Numerical / Integer) प्रश्न के लिए:" : "Procedure for answering an integer / numerical type question:"}</div>
      <ul class="cbt-inst-ul">
        <li>${isHi ? "कीबोर्ड या ऑन-स्क्रीन कीपैड का उपयोग करके सही संख्यात्मक मान दर्ज करें।" : "To enter a numerical answer, use the keyboard or on-screen keypad to enter the correct integer/decimal value in the designated box."}</li>
        <li>${isHi ? "उत्तर मिटाने के लिए <b>Clear</b> बटन का उपयोग करें।" : "Use the Clear button to clear the answer."}</li>
      </ul>

      <div class="cbt-inst-sec-h">${isHi ? "अनुभागों (Sections) के बीच नेविगेट करना:" : "Navigating through sections:"}</div>
      <ol class="cbt-inst-ul" style="list-style:decimal">
        <li>${isHi ? "प्रश्न पत्र के चारों विषय (Physics, Chemistry, Botany, Zoology) स्क्रीन के ऊपरी बार में दिखाए जाते हैं। किसी विषय पर क्लिक करके उसके प्रश्न देख सकते हैं।" : "Sections in this question paper (Physics, Chemistry, Botany, Zoology) are displayed on the top bar of the screen. Questions in a section can be viewed by clicking on the section name. The section you are currently viewing is highlighted."}</li>
        <li>${isHi ? "किसी विषय के अंतिम प्रश्न पर <b>Save &amp; Next</b> दबाने पर आप स्वतः अगले विषय के पहले प्रश्न पर चले जाएंगे।" : "After clicking the <b>Save &amp; Next</b> button on the last question for a section, you will automatically be taken to the first question of the next section."}</li>
        <li>${isHi ? "आप निर्धारित समय के दौरान अपनी सुविधा के अनुसार किसी भी विषय और प्रश्न पर जा सकते हैं।" : "You can shuffle between sections and questions anytime during the examination as per your convenience only during the time stipulated."}</li>
        <li>${isHi ? "प्रत्येक अनुभाग का सारांश प्रश्न पैलेट के ऊपर दिखाई देता है।" : "Candidates can view the corresponding section summary as part of the legend that appears in every section above the question palette."}</li>
      </ol>`;
  }

  function openGeneralInstructionsFlow(testObj, forceNew = false) {
    haptic("light");
    const portal = ensurePortal();
    portal.classList.remove("hidden");

    let step = 1;
    let viewLang = "English";
    let defaultLang = "English";
    let declared = false;

    const totQ = Number(testObj.total_questions || 180);
    const durM = Number(testObj.duration_minutes || 180);
    const maxM = Number(testObj.max_marks || totQ * 4);
    const hrsLabel = durM >= 60 ? `${(durM / 60).toFixed(durM % 60 === 0 ? 0 : 1)} hours` : `${durM} mins`;

    function drawStep() {
      const isHi = viewLang === "Hindi";
      if (step === 1) {
        portal.innerHTML = `
          <div class="cbt-inst-header">
            <button type="button" class="cbt-inst-close-btn" id="cbt-i-exit">← Tests</button>
            <h2>GENERAL INSTRUCTIONS</h2>
          </div>
          <div class="cbt-inst-body">
            <div class="cbt-inst-inner">
              <div class="cbt-lang-bar">
                <span>View instructions in:</span>
                <select class="cbt-lang-select" id="cbt-i-lang">
                  <option value="English" ${viewLang === "English" ? "selected" : ""}>English</option>
                  <option value="Hindi" ${viewLang === "Hindi" ? "selected" : ""}>Hindi (हिन्दी)</option>
                </select>
              </div>

              <div class="cbt-inst-subtitle">${isHi ? "कृपया निर्देशों को ध्यानपूर्वक पढ़ें" : "Please read the instructions carefully"}</div>

              <ol class="cbt-inst-ol">
                <li>${isHi
                  ? `<b>प्रश्न पत्र पैटर्न:</b> इस प्रश्न पत्र में कुल <b>${totQ} अनिवार्य प्रश्न</b> होंगे (Physics, Chemistry, Botany एवं Zoology)।`
                  : `<b>Question Paper Pattern:</b> The question paper will consist of ${totQ} compulsory questions.`}</li>
                <li>${isHi
                  ? `<b>परीक्षा अवधि:</b> परीक्षा की कुल अवधि <b>${durM} मिनट (${hrsLabel})</b> होगी।`
                  : `<b>Examination Duration:</b> The total duration of the examination will be ${durM} minutes (${hrsLabel}).`}</li>
                <li>${isHi
                  ? "प्रत्येक प्रश्न के लिए केवल एक ही सही उत्तर है।"
                  : "There is only one correct response for each question."}</li>
                <li>${isHi
                  ? `प्रत्येक सही उत्तर के लिए <b>+4 अंक</b> दिए जाएंगे, गलत उत्तर के लिए <b>-1 अंक</b> काटा जाएगा और अनुत्तरित प्रश्न के लिए <b>0 अंक</b> होंगे। अधिकतम अंक <b>${maxM}</b> हैं।`
                  : `Each correct answer will give <b>+4 marks</b> while <b>1 Mark (-1)</b> will be deducted for a wrong answer. Unattempted questions carry <b>0 marks</b>. The maximum marks are <b>${maxM}</b>.`}</li>
              </ol>

              <div style="margin-top:12px;padding:12px 15px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0;font-size:13.5px;color:#475569">
                <b>Selected Test:</b> ${esc(testObj.title)} · ${totQ} Questions · ${maxM} Marks · ${durM} Mins
              </div>
            </div>
          </div>
          <div class="cbt-inst-footer">
            <button type="button" class="cbt-btn-prev" id="cbt-i-back-list">← Back to Dashboard</button>
            <button type="button" class="cbt-btn-next" id="cbt-i-next">Next &gt;</button>
          </div>`;

        $("cbt-i-exit").onclick = closePortal;
        $("cbt-i-back-list").onclick = closePortal;
        $("cbt-i-lang").onchange = (e) => { viewLang = e.target.value; drawStep(); };
        $("cbt-i-next").onclick = () => { haptic("light"); step = 2; drawStep(); };
      } else {
        portal.innerHTML = `
          <div class="cbt-inst-header">
            <button type="button" class="cbt-inst-close-btn" id="cbt-i-exit">✕ Close</button>
            <h2>GENERAL INSTRUCTIONS</h2>
          </div>
          <div class="cbt-inst-body">
            <div class="cbt-inst-inner">
              <div class="cbt-lang-bar">
                <span>View instructions in:</span>
                <select class="cbt-lang-select" id="cbt-i-lang">
                  <option value="English" ${viewLang === "English" ? "selected" : ""}>English</option>
                  <option value="Hindi" ${viewLang === "Hindi" ? "selected" : ""}>Hindi (हिन्दी)</option>
                </select>
              </div>

              ${buildDetailedInstructionsHtml(testObj, viewLang)}

              <div style="display:flex;align-items:center;flex-wrap:wrap;gap:12px;margin-top:6px">
                <b style="font-size:13.5px;color:#0f172a">Choose your default language</b>
                <select class="cbt-lang-select" id="cbt-def-lang">
                  <option value="English" ${defaultLang === "English" ? "selected" : ""}>English</option>
                  <option value="Hindi" ${defaultLang === "Hindi" ? "selected" : ""}>Hindi (हिन्दी)</option>
                </select>
              </div>
              <div style="font-size:12px;color:#dc2626;font-weight:500">
                Please note all questions will appear in your default language. This language can be changed for a particular question later on.
              </div>

              <div class="cbt-decl-box">
                <div style="font-size:13.5px;font-weight:800;color:#0f172a">Declaration:</div>
                <label class="cbt-decl-label">
                  <input type="checkbox" id="cbt-decl-chk" ${declared ? "checked" : ""} />
                  <span>I have read and understood the instructions. All computer hardware allotted to me are in proper working condition. I declare that I am not in possession of / not wearing / not carrying any prohibited gadget like mobile phone, bluetooth devices etc. / any prohibited material with me into the Examination Hall. I agree that in case of not adhering to the instructions, I shall be liable to be debarred from this Test and/or to disciplinary action, which may include ban from future Tests / Examinations.</span>
                </label>
              </div>
            </div>
          </div>
          <div class="cbt-inst-footer">
            <button type="button" class="cbt-btn-prev" id="cbt-i-prev">&lt; Previous</button>
            <button type="button" class="cbt-btn-next" id="cbt-i-begin" ${declared ? "" : "disabled"}>I am ready to begin</button>
          </div>`;

        $("cbt-i-exit").onclick = closePortal;
        $("cbt-i-lang").onchange = (e) => { viewLang = e.target.value; drawStep(); };
        $("cbt-def-lang").onchange = (e) => { defaultLang = e.target.value; };
        $("cbt-i-prev").onclick = () => { haptic("light"); step = 1; drawStep(); };
        $("cbt-decl-chk").onchange = (e) => {
          declared = !!e.target.checked;
          $("cbt-i-begin").disabled = !declared;
        };
        $("cbt-i-begin").onclick = async () => {
          if (!declared) { toast("Please accept the declaration first."); return; }
          const btn = $("cbt-i-begin");
          btn.disabled = true;
          btn.textContent = "⏳ Loading Exam Paper...";
          try {
            const payload = await api("/api/v21/cbt/start", {
              method: "POST",
              body: { test_id: testObj.id, language: defaultLang, force_new: !!forceNew },
            });
            await launchCbtExamInterface(payload);
          } catch (err) {
            toast("❌ " + err.message);
            btn.disabled = false;
            btn.textContent = "I am ready to begin";
          }
        };
      }
    }

    drawStep();
  }

  // ============================================================================
  // 3) MAIN NTA CBT EXAMINATION INTERFACE (Exact Reference 54623.jpg & 54627.jpg)
  // ============================================================================
  function stopTimer() {
    if (_timerHandle) {
      clearInterval(_timerHandle);
      _timerHandle = null;
    }
    if (_saveDebounce) {
      clearTimeout(_saveDebounce);
      _saveDebounce = null;
    }
  }

  function localKeyForAttempt(attemptId) {
    return `elisha_cbt_v21_att_${attemptId}`;
  }

  function persistLocalAndServerProgress(immediate = false) {
    if (!_exam || _exam.submitting) return;
    try {
      localStorage.setItem(localKeyForAttempt(_exam.attempt_id), JSON.stringify({
        responses: _exam.responses,
        statuses: _exam.statuses,
        currentIndex: _exam.currentIndex,
        remainingSeconds: _exam.remainingSeconds,
        language: _exam.language,
        savedAt: Date.now(),
      }));
    } catch (_) {}

    const sendNow = () => {
      if (!_exam || _exam.submitting) return;
      api("/api/v21/cbt/progress", {
        method: "POST",
        body: {
          attempt_id: _exam.attempt_id,
          responses: _exam.responses,
          statuses: _exam.statuses,
          current_index: _exam.currentIndex,
          remaining_seconds: _exam.remainingSeconds,
          language: _exam.language,
        },
      }).catch(() => {});
    };

    if (immediate) {
      if (_saveDebounce) clearTimeout(_saveDebounce);
      sendNow();
    } else {
      if (_saveDebounce) clearTimeout(_saveDebounce);
      _saveDebounce = setTimeout(sendNow, 1500);
    }
  }

  function computeSummaryCounts(indicesList = null) {
    if (!_exam) return { total: 0, answered: 0, not_answered: 0, not_visited: 0, marked: 0, answered_marked: 0 };
    const idxs = indicesList || _exam.questions.map((_, i) => i);
    const out = { total: idxs.length, answered: 0, not_answered: 0, not_visited: 0, marked: 0, answered_marked: 0 };
    idxs.forEach((i) => {
      const st = _exam.statuses[String(i)] || "not_visited";
      if (out[st] !== undefined) out[st]++;
      else out.not_visited++;
    });
    return out;
  }

  async function launchCbtExamInterface(payload) {
    stopTimer();
    const user = await loadUser();

    // Check if localStorage has fresher unsynced responses for the same attempt_id
    let responses = Object.assign({}, payload.responses || {});
    let statuses = Object.assign({}, payload.statuses || {});
    let curIdx = Number(payload.current_index || 0);
    try {
      const raw = localStorage.getItem(localKeyForAttempt(payload.attempt_id));
      if (raw && payload.resumed) {
        const loc = JSON.parse(raw);
        if (loc && loc.responses) responses = Object.assign(responses, loc.responses);
        if (loc && loc.statuses) statuses = Object.assign(statuses, loc.statuses);
        if (typeof loc.currentIndex === "number") curIdx = loc.currentIndex;
      }
    } catch (_) {}

    const qs = payload.questions || [];
    if (!qs.length) {
      toast("❌ No questions loaded for this test.");
      closePortal();
      return;
    }

    // Build subject -> list of global question indices
    const secIndices = {};
    SUBJECTS.forEach((s) => { secIndices[s] = []; });
    qs.forEach((q, idx) => {
      const s = SUBJECTS.includes(q.section) ? q.section : "Physics";
      secIndices[s].push(idx);
    });
    const activeSubjects = SUBJECTS.filter((s) => secIndices[s].length > 0);

    if (curIdx < 0 || curIdx >= qs.length) curIdx = 0;
    if (!statuses[String(curIdx)] || statuses[String(curIdx)] === "not_visited") {
      statuses[String(curIdx)] = "not_answered";
    }

    _exam = {
      attempt_id: payload.attempt_id,
      test_id: payload.test_id,
      title: payload.title,
      batch: payload.batch,
      total_questions: qs.length,
      duration_minutes: Number(payload.duration_minutes || 180),
      max_marks: Number(payload.max_marks || qs.length * 4),
      remainingSeconds: Number(payload.remaining_seconds || Number(payload.duration_minutes || 180) * 60),
      totalDurationSeconds: Number(payload.duration_minutes || 180) * 60,
      language: payload.language || "English",
      questions: qs,
      secIndices,
      activeSubjects,
      responses,
      statuses,
      currentIndex: curIdx,
      draftSelection: responses[String(curIdx)] !== undefined ? responses[String(curIdx)] : null,
      fontSize: 16,
      paletteCollapsed: false,
      mobilePaletteOpen: false,
      dotsMenuOpen: false,
      submitting: false,
      candidateName: user.first_name || "NEET Candidate",
      candidatePhoto: user.photo_url || "",
    };

    const portal = ensurePortal();
    portal.classList.remove("hidden");

    function getCurrentSection() {
      const q = _exam.questions[_exam.currentIndex];
      return SUBJECTS.includes(q.section) ? q.section : _exam.activeSubjects[0];
    }

    function navigateToIndex(newIdx) {
      if (!_exam || newIdx < 0 || newIdx >= _exam.questions.length) return;
      // Leave current question cleanly: if it was still not_visited, mark not_answered
      const oldKey = String(_exam.currentIndex);
      if (!_exam.statuses[oldKey] || _exam.statuses[oldKey] === "not_visited") {
        _exam.statuses[oldKey] = "not_answered";
      }
      _exam.currentIndex = newIdx;
      const newKey = String(newIdx);
      if (!_exam.statuses[newKey] || _exam.statuses[newKey] === "not_visited") {
        _exam.statuses[newKey] = "not_answered";
      }
      // Load saved response into draftSelection
      _exam.draftSelection = _exam.responses[newKey] !== undefined ? _exam.responses[newKey] : null;
      _exam.dotsMenuOpen = false;
      _exam.mobilePaletteOpen = false;
      persistLocalAndServerProgress(false);
      renderExamWorkspace();
    }

    function hasDraftValue() {
      return _exam.draftSelection !== null && _exam.draftSelection !== undefined && String(_exam.draftSelection).trim() !== "";
    }

    function handleSaveAndNext() {
      haptic("light");
      const k = String(_exam.currentIndex);
      if (hasDraftValue()) {
        _exam.responses[k] = _exam.draftSelection;
        _exam.statuses[k] = "answered";
      } else {
        delete _exam.responses[k];
        _exam.statuses[k] = "not_answered";
      }
      persistLocalAndServerProgress(false);
      if (_exam.currentIndex + 1 < _exam.questions.length) {
        navigateToIndex(_exam.currentIndex + 1);
      } else {
        renderExamWorkspace();
        toast("✅ Last question saved! Tap SUBMIT when ready.");
      }
    }

    function handleClearResponse() {
      haptic("light");
      const k = String(_exam.currentIndex);
      _exam.draftSelection = null;
      delete _exam.responses[k];
      _exam.statuses[k] = "not_answered";
      persistLocalAndServerProgress(false);
      renderExamWorkspace();
    }

    function handleSaveAndMarkForReview() {
      haptic("light");
      const k = String(_exam.currentIndex);
      if (!hasDraftValue()) {
        toast("Select an option first, or use MARK FOR REVIEW & NEXT.");
        return;
      }
      _exam.responses[k] = _exam.draftSelection;
      _exam.statuses[k] = "answered_marked";
      persistLocalAndServerProgress(false);
      if (_exam.currentIndex + 1 < _exam.questions.length) {
        navigateToIndex(_exam.currentIndex + 1);
      } else {
        renderExamWorkspace();
        toast("🟣 Saved & Marked for Review!");
      }
    }

    function handleMarkForReviewAndNext() {
      haptic("light");
      const k = String(_exam.currentIndex);
      // Mark for review WITHOUT saving an answer (exact requirement!)
      delete _exam.responses[k];
      _exam.draftSelection = null;
      _exam.statuses[k] = "marked";
      persistLocalAndServerProgress(false);
      if (_exam.currentIndex + 1 < _exam.questions.length) {
        navigateToIndex(_exam.currentIndex + 1);
      } else {
        renderExamWorkspace();
        toast("🟣 Marked for Review!");
      }
    }

    function openInExamInstructionsModal() {
      haptic("light");
      const totQ = _exam.total_questions;
      const durM = _exam.duration_minutes;
      const maxM = _exam.max_marks;
      openCbtModal(`
        <div class="cbt-modal-hdr">
          <h3>Instructions</h3>
          <button type="button" class="cbt-modal-x" id="cbt-ei-x">✕</button>
        </div>
        <div class="cbt-modal-body" style="display:flex;flex-direction:column;gap:12px">
          <div>
            <div style="font-size:17px;font-weight:800;color:#0f172a">${esc(_exam.title)}</div>
            <div style="font-size:12.5px;color:#64748b;margin-top:3px">📄 ${totQ} Questions · ${maxM} Marks · ${durM} Mins</div>
          </div>
          <div class="cbt-inst-sec-h">Instructions</div>
          <ol class="cbt-inst-ol" style="font-size:13.5px">
            <li>Question Paper Pattern: The question paper consists of ${totQ} compulsory questions.</li>
            <li>Examination Duration: The total duration of the examination is ${durM} minutes.</li>
            <li>There is only one correct response for each question.</li>
            <li>Each correct answer gives +4 marks while 1 Mark is deducted for a wrong answer. Maximum marks: ${maxM}.</li>
          </ol>
          <div class="cbt-inst-sec-h">Other Important Instructions</div>
          ${buildDetailedInstructionsHtml(_exam, _exam.language)}
        </div>
        <div class="cbt-timer-warn-bar">NOTE : Your timer is running. Kindly close this pop up to attempt the questions.</div>
      `, true);
      $("cbt-ei-x").onclick = closeCbtModal;
    }

    function openTestSummaryModal(isAutoTimeout = false) {
      haptic("medium");
      const sum = computeSummaryCounts(null);
      let confirmStep = false;

      function drawSum() {
        openCbtModal(`
          <div class="cbt-modal-hdr">
            <h3>${isAutoTimeout ? "⏱ Time Up — Submitting Exam" : "Test Summary"}</h3>
            ${isAutoTimeout ? "" : `<button type="button" class="cbt-modal-x" id="cbt-sum-x">✕</button>`}
          </div>
          <div class="cbt-modal-body">
            <div class="cbt-sum-list">
              <div class="cbt-sum-row"><div class="cbt-sum-left"><span>Total Question</span></div><div class="cbt-sum-val">${sum.total}</div></div>
              <div class="cbt-sum-row"><div class="cbt-sum-left"><span class="nta-ico xs nta-answered"></span><span>Answered</span></div><div class="cbt-sum-val">${sum.answered}</div></div>
              <div class="cbt-sum-row"><div class="cbt-sum-left"><span class="nta-ico xs nta-not-answered"></span><span>Not Answered</span></div><div class="cbt-sum-val">${sum.not_answered}</div></div>
              <div class="cbt-sum-row"><div class="cbt-sum-left"><span class="nta-ico xs nta-not-visited"></span><span>Not Visited</span></div><div class="cbt-sum-val">${sum.not_visited}</div></div>
              <div class="cbt-sum-row"><div class="cbt-sum-left"><span class="nta-ico xs nta-marked"></span><span>Mark for review</span></div><div class="cbt-sum-val">${sum.marked}</div></div>
              <div class="cbt-sum-row"><div class="cbt-sum-left"><span class="nta-ico xs nta-answered-marked"></span><span>Answered &amp; Marked for Revision<br/><span style="font-size:12px;color:#64748b">(will be considered for evaluation)</span></span></div><div class="cbt-sum-val">${sum.answered_marked}</div></div>
            </div>

            ${confirmStep ? `
              <div style="margin-top:14px;padding:12px 14px;border-radius:10px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;font-size:13px;font-weight:700;text-align:center">
                ⚠️ Are you sure you want to submit this test? You cannot modify answers after submission.
              </div>` : ""}
          </div>
          <div class="cbt-modal-ftr">
            ${isAutoTimeout ? "" : `<button type="button" class="cbt-btn clear" id="cbt-sum-cont">Continue Test</button>`}
            <button type="button" class="cbt-btn submit" id="cbt-sum-sub">${confirmStep ? "✅ Yes, Confirm Submit" : "Submit Test"}</button>
          </div>`);

        $("cbt-sum-x")?.addEventListener("click", closeCbtModal);
        $("cbt-sum-cont")?.addEventListener("click", closeCbtModal);
        $("cbt-sum-sub").onclick = async () => {
          if (!confirmStep && !isAutoTimeout) {
            confirmStep = true;
            drawSum();
            return;
          }
          await finalizeSubmission();
        };
      }

      drawSum();
      if (isAutoTimeout) {
        setTimeout(() => finalizeSubmission(), 1200);
      }
    }

    async function finalizeSubmission() {
      if (!_exam || _exam.submitting) return;
      _exam.submitting = true;
      stopTimer();
      const subBtn = $("cbt-sum-sub");
      if (subBtn) { subBtn.disabled = true; subBtn.textContent = "⏳ Evaluating..."; }

      const timeTaken = Math.max(1, _exam.totalDurationSeconds - _exam.remainingSeconds);
      try {
        const result = await api("/api/v21/cbt/submit", {
          method: "POST",
          body: {
            attempt_id: _exam.attempt_id,
            responses: _exam.responses,
            statuses: _exam.statuses,
            time_taken_seconds: timeTaken,
          },
        });
        try { localStorage.removeItem(localKeyForAttempt(_exam.attempt_id)); } catch (_) {}
        closeCbtModal();
        const savedTestRef = { id: _exam.test_id, title: _exam.title, total_questions: _exam.total_questions, duration_minutes: _exam.duration_minutes, max_marks: _exam.max_marks };
        _exam = null;
        renderResultDashboard(result, savedTestRef);
      } catch (err) {
        _exam.submitting = false;
        toast("❌ Submit failed: " + err.message);
        if (subBtn) { subBtn.disabled = false; subBtn.textContent = "Retry Submit"; }
      }
    }

    function renderExamWorkspace() {
      if (!_exam) return;
      const q = _exam.questions[_exam.currentIndex];
      const curSec = getCurrentSection();
      const secIdxs = _exam.secIndices[curSec] || [];
      const secLegend = computeSummaryCounts(secIdxs);
      const isUrgent = _exam.remainingSeconds <= 300;
      const avatarHtml = _exam.candidatePhoto
        ? `<img src="${esc(_exam.candidatePhoto)}" alt="" />`
        : `<span>👤</span>`;

      portal.style.setProperty("--cbt-q-fs", `${_exam.fontSize}px`);

      portal.innerHTML = `
        <!-- TOP CANDIDATE & TIMER HEADER (Matching 54623.jpg) -->
        <div class="cbt-exam-header">
          <div class="cbt-cand-block">
            <div class="cbt-cand-avatar">${avatarHtml}</div>
            <div class="cbt-cand-meta">
              <span class="cbt-cm-lbl">Candidate Name</span><span class="cbt-cm-col">:</span><span class="cbt-cm-val">${esc(_exam.candidateName)}</span>
              <span class="cbt-cm-lbl">Test Name</span><span class="cbt-cm-col">:</span>
              <span class="cbt-cm-val">${esc(_exam.title)} <button type="button" class="cbt-info-ico" id="cbt-hdr-info" title="View Syllabus &amp; Info">i</button></span>
              <span class="cbt-cm-lbl">Remaining Time</span><span class="cbt-cm-col">:</span>
              <span class="cbt-timer-pill ${isUrgent ? "urgent" : ""}" id="cbt-live-timer">${formatHHMMSS(_exam.remainingSeconds)}</span>
            </div>
          </div>
          <div class="cbt-hdr-right">
            <button type="button" class="cbt-mob-pal-btn" id="cbt-mob-pal-btn">☰ Palette</button>
            <button type="button" class="cbt-view-inst-btn" id="cbt-hdr-inst">View Instructions</button>
          </div>
        </div>

        <!-- 4 SUBJECT TABS BAR -->
        <div class="cbt-subj-bar">
          <div class="cbt-subj-tabs">
            ${_exam.activeSubjects.map((s) => {
              const cnt = _exam.secIndices[s].length;
              return `<button type="button" class="cbt-subj-tab ${s === curSec ? "active" : ""}" data-cbt-sec="${esc(s)}">${esc(s)} <span style="opacity:0.6;font-size:11.5px">(${cnt})</span></button>`;
            }).join("")}
          </div>
          <span style="font-size:12px;color:#64748b;font-weight:700;white-space:nowrap">Q ${_exam.currentIndex + 1} / ${_exam.total_questions}</span>
        </div>

        <!-- MAIN WORKSPACE: LEFT QUESTION AREA + RIGHT QUESTION PALETTE -->
        <div class="cbt-workspace">
          <div class="cbt-q-pane">
            <div class="cbt-q-topbar">
              <div class="cbt-q-meta-left">
                <span class="cbt-q-num">Question ${q.qno || (_exam.currentIndex + 1)}:</span>
                <span class="cbt-q-pill">Marks: <span class="pos">+${q.marks_pos || 4}</span> <span class="neg">-${q.marks_neg || 1}</span></span>
                <span class="cbt-q-pill">Type: ${esc(q.type || "Single")}</span>
                ${q.chapter ? `<span class="cbt-q-pill" style="color:#4f46e5">${esc(q.chapter)}</span>` : ""}
              </div>
              <div class="cbt-q-menu-wrap">
                <button type="button" class="cbt-dots-btn" id="cbt-dots-btn">⋮</button>
                ${_exam.dotsMenuOpen ? `
                  <div class="cbt-dots-menu">
                    <button type="button" id="cbt-fs-up">🔍 Increase Font (A+)</button>
                    <button type="button" id="cbt-fs-dn">🔎 Decrease Font (A-)</button>
                    <button type="button" id="cbt-lang-tog">🌐 Language: ${esc(_exam.language)}</button>
                    <button type="button" id="cbt-exit-save">💾 Save &amp; Pause Exam</button>
                  </div>` : ""}
              </div>
            </div>

            <div class="cbt-q-scroll">
              <div class="cbt-q-text">${renderMathHtml(q.text)}</div>
              ${q.image_url ? `
                <div class="cbt-q-img-wrap">
                  <img src="${esc(q.image_url)}" class="cbt-q-img" id="cbt-q-zoom-img" alt="Question Diagram" />
                </div>` : ""}

              ${q.type === "Numerical" ? `
                <div class="cbt-num-box">
                  <input type="text" class="cbt-num-input" id="cbt-num-inp" value="${esc(_exam.draftSelection ?? "")}" placeholder="Enter numerical answer..." />
                  <div class="cbt-keypad">
                    ${["7","8","9","4","5","6","1","2","3","-","0",".","⌫","Clear"].map((k) => `<button type="button" class="cbt-kp-btn" data-kp="${esc(k)}">${esc(k)}</button>`).join("")}
                  </div>
                </div>
              ` : `
                <div class="cbt-opt-list">
                  ${(q.options || []).map((opt, oi) => {
                    const isSel = _exam.draftSelection !== null && _exam.draftSelection !== undefined && Number(_exam.draftSelection) === oi;
                    return `
                      <div class="cbt-opt-row ${isSel ? "selected" : ""}" data-cbt-opt="${oi}">
                        <span class="cbt-radio"></span>
                        <span class="cbt-opt-txt"><b style="color:#64748b;margin-right:6px">(${"ABCD"[oi]})</b>${renderMathHtml(opt)}</span>
                      </div>`;
                  }).join("")}
                </div>
              `}
            </div>

            <!-- 2-ROW NTA CONTROLS (Exact Button Colors from 54623.jpg) -->
            <div class="cbt-controls">
              <div class="cbt-ctrl-row1">
                <button type="button" class="cbt-btn save-next" id="cbt-btn-sn">SAVE &amp; NEXT</button>
                <button type="button" class="cbt-btn clear" id="cbt-btn-clr">CLEAR</button>
                <button type="button" class="cbt-btn save-mark" id="cbt-btn-smr">SAVE &amp; MARK FOR REVIEW</button>
                <button type="button" class="cbt-btn mark-next" id="cbt-btn-mrn">MARK FOR REVIEW &amp; NEXT</button>
              </div>
              <div class="cbt-ctrl-row2">
                <div style="display:flex;gap:8px">
                  <button type="button" class="cbt-btn nav" id="cbt-btn-back" ${_exam.currentIndex === 0 ? "disabled" : ""}>&lt; BACK</button>
                  <button type="button" class="cbt-btn nav" id="cbt-btn-next" ${_exam.currentIndex >= _exam.total_questions - 1 ? "disabled" : ""}>NEXT &gt;</button>
                </div>
                <button type="button" class="cbt-btn submit" id="cbt-btn-submit">SUBMIT</button>
              </div>
            </div>

            <button type="button" class="cbt-pal-collapse-tab" id="cbt-pal-toggle" title="Toggle Question Palette">${_exam.paletteCollapsed ? "‹" : "›"}</button>
          </div>

          <!-- RIGHT QUESTION PALETTE SIDEBAR -->
          <div class="cbt-palette-pane ${_exam.paletteCollapsed ? "collapsed" : ""} ${_exam.mobilePaletteOpen ? "mob-open" : ""}" id="cbt-pal-pane">
            <div class="cbt-pal-legend">
              <div class="cbt-leg-item"><span class="nta-ico sm nta-answered">${secLegend.answered}</span><span>Answered</span></div>
              <div class="cbt-leg-item"><span class="nta-ico sm nta-not-answered">${secLegend.not_answered}</span><span>Not Answered</span></div>
              <div class="cbt-leg-item"><span class="nta-ico sm nta-not-visited">${secLegend.not_visited}</span><span>Not Visited</span></div>
              <div class="cbt-leg-item"><span class="nta-ico sm nta-marked">${secLegend.marked}</span><span>Mark for review</span></div>
              <div class="cbt-leg-item full"><span class="nta-ico sm nta-answered-marked">${secLegend.answered_marked}</span><span>Answered &amp; Marked for Revision (will be considered for evaluation)</span></div>
            </div>

            <div class="cbt-pal-grid-wrap">
              <div class="cbt-pal-sec-lbl">
                <span>${esc(curSec)} Palette (${secIdxs.length} Qs)</span>
                ${_exam.mobilePaletteOpen ? `<button type="button" id="cbt-mob-pal-close" style="border:none;background:#e2e8f0;color:#0f172a;border-radius:6px;padding:2px 8px;font-size:11px;font-weight:800;cursor:pointer">✕ Close</button>` : ""}
              </div>
              <div class="cbt-pal-grid">
                ${secIdxs.map((gIdx, pos) => {
                  const st = _exam.statuses[String(gIdx)] || "not_visited";
                  const clsMap = {
                    answered: "nta-answered",
                    not_answered: "nta-not-answered",
                    not_visited: "nta-not-visited",
                    marked: "nta-marked",
                    answered_marked: "nta-answered-marked",
                  };
                  const isCur = gIdx === _exam.currentIndex;
                  return `<button type="button" class="cbt-pal-cell ${clsMap[st] || "nta-not-visited"} ${isCur ? "current" : ""}" data-pal-idx="${gIdx}">${pos + 1}</button>`;
                }).join("")}
              </div>
            </div>
          </div>
        </div>`;

      // Wire Header & Subject Navigation
      $("cbt-hdr-inst").onclick = openInExamInstructionsModal;
      $("cbt-hdr-info").onclick = () => openSyllabusModal({ id: _exam.test_id, title: _exam.title });
      $("cbt-mob-pal-btn").onclick = () => { _exam.mobilePaletteOpen = !_exam.mobilePaletteOpen; renderExamWorkspace(); };
      $("cbt-mob-pal-close")?.addEventListener("click", () => { _exam.mobilePaletteOpen = false; renderExamWorkspace(); });
      $("cbt-pal-toggle").onclick = () => { _exam.paletteCollapsed = !_exam.paletteCollapsed; renderExamWorkspace(); };

      portal.querySelectorAll("[data-cbt-sec]").forEach((btn) => {
        btn.onclick = () => {
          const sec = btn.dataset.cbtSec;
          const arr = _exam.secIndices[sec] || [];
          if (arr.length) {
            haptic("light");
            navigateToIndex(arr[0]);
          }
        };
      });

      // Wire 3-dots utility menu
      $("cbt-dots-btn").onclick = (e) => { e.stopPropagation(); _exam.dotsMenuOpen = !_exam.dotsMenuOpen; renderExamWorkspace(); };
      $("cbt-fs-up")?.addEventListener("click", () => { _exam.fontSize = Math.min(22, _exam.fontSize + 2); _exam.dotsMenuOpen = false; renderExamWorkspace(); });
      $("cbt-fs-dn")?.addEventListener("click", () => { _exam.fontSize = Math.max(13, _exam.fontSize - 2); _exam.dotsMenuOpen = false; renderExamWorkspace(); });
      $("cbt-lang-tog")?.addEventListener("click", () => { _exam.language = _exam.language === "English" ? "Hindi" : "English"; _exam.dotsMenuOpen = false; toast("🌐 Language: " + _exam.language); renderExamWorkspace(); });
      $("cbt-exit-save")?.addEventListener("click", () => { persistLocalAndServerProgress(true); toast("💾 Progress saved! You can resume anytime."); closePortal(); });

      // Wire Image Lightbox
      $("cbt-q-zoom-img")?.addEventListener("click", () => {
        openCbtModal(`
          <div class="cbt-modal-hdr"><h3>Question Diagram</h3><button type="button" class="cbt-modal-x" id="cbt-z-x">✕</button></div>
          <div class="cbt-modal-body" style="text-align:center"><img src="${esc(q.image_url)}" style="max-width:100%;max-height:74vh;border-radius:8px" /></div>`, true);
        $("cbt-z-x").onclick = closeCbtModal;
      });

      // Wire Option Selection (clicking already-selected option deselects per NTA Instructions!)
      portal.querySelectorAll("[data-cbt-opt]").forEach((row) => {
        row.onclick = () => {
          haptic("light");
          const oi = Number(row.dataset.cbtOpt);
          if (_exam.draftSelection !== null && _exam.draftSelection !== undefined && Number(_exam.draftSelection) === oi) {
            _exam.draftSelection = null;
          } else {
            _exam.draftSelection = oi;
          }
          renderExamWorkspace();
        };
      });

      // Wire Numerical Input + On-Screen Keypad
      const numInp = $("cbt-num-inp");
      if (numInp) {
        numInp.oninput = (e) => { _exam.draftSelection = e.target.value; };
        portal.querySelectorAll("[data-kp]").forEach((btn) => {
          btn.onclick = () => {
            const k = btn.dataset.kp;
            let cur = String(_exam.draftSelection ?? "");
            if (k === "Clear") cur = "";
            else if (k === "⌫") cur = cur.slice(0, -1);
            else cur += k;
            _exam.draftSelection = cur;
            numInp.value = cur;
          };
        });
      }

      // Wire 7 NTA Controls
      $("cbt-btn-sn").onclick = handleSaveAndNext;
      $("cbt-btn-clr").onclick = handleClearResponse;
      $("cbt-btn-smr").onclick = handleSaveAndMarkForReview;
      $("cbt-btn-mrn").onclick = handleMarkForReviewAndNext;
      $("cbt-btn-back").onclick = () => { if (_exam.currentIndex > 0) navigateToIndex(_exam.currentIndex - 1); };
      $("cbt-btn-next").onclick = () => { if (_exam.currentIndex + 1 < _exam.total_questions) navigateToIndex(_exam.currentIndex + 1); };
      $("cbt-btn-submit").onclick = () => openTestSummaryModal(false);

      // Wire Palette direct jumps
      portal.querySelectorAll("[data-pal-idx]").forEach((cell) => {
        cell.onclick = () => { haptic("light"); navigateToIndex(Number(cell.dataset.palIdx)); };
      });
    }

    renderExamWorkspace();

    // Start Real-Time Countdown Timer (Auto-submits at 00:00:00!)
    _timerHandle = setInterval(() => {
      if (!_exam || _exam.submitting) return;
      _exam.remainingSeconds = Math.max(0, _exam.remainingSeconds - 1);
      const pill = $("cbt-live-timer");
      if (pill) {
        pill.textContent = formatHHMMSS(_exam.remainingSeconds);
        pill.classList.toggle("urgent", _exam.remainingSeconds <= 300);
      }
      if (_exam.remainingSeconds % 20 === 0) {
        persistLocalAndServerProgress(true);
      }
      if (_exam.remainingSeconds <= 0) {
        stopTimer();
        openTestSummaryModal(true);
      }
    }, 1000);
  }

  // ============================================================================
  // 4) PROFESSIONAL RESULT DASHBOARD & DETAILED QUESTION ANALYSIS
  // ============================================================================
  function renderResultDashboard(result, testRef) {
    const portal = ensurePortal();
    portal.classList.remove("hidden");

    let anaSubj = "ALL";
    let anaOutcome = "ALL";

    function drawResult() {
      const analysis = (result.analysis || []).filter((item) => {
        if (anaSubj !== "ALL" && item.section !== anaSubj) return false;
        if (anaOutcome !== "ALL" && item.outcome !== anaOutcome) return false;
        return true;
      });

      portal.innerHTML = `
        <div class="cbt-inst-header">
          <button type="button" class="cbt-inst-close-btn" id="cbt-res-back">← Test Dashboard</button>
          <h2>TEST RESULT &amp; ANALYSIS</h2>
        </div>

        <div class="cbt-inst-body" style="background:#f8fafc">
          <div class="cbt-res-wrap">
            <!-- Score Hero Banner -->
            <div class="cbt-res-hero">
              <div>
                <div style="font-size:12px;font-weight:800;letter-spacing:0.8px;color:#93c5fd;text-transform:uppercase">RESULT DECLARED · NTA NEET EVALUATION</div>
                <div style="font-size:23px;font-weight:900;margin-top:3px">${esc(result.title)}</div>
                <div style="font-size:13px;opacity:0.84;margin-top:4px">
                  Percentage: <b>${result.percentage}%</b> · Accuracy: <b>${result.accuracy_pct}%</b> · Time Taken: <b>${formatDurationWords(result.time_taken_seconds)}</b> · Marking: <b>+4 / -1 / 0</b>
                </div>
                <div style="display:flex;flex-wrap:wrap;gap:9px;margin-top:14px">
                  <button type="button" class="cbt-btn save-mark" id="cbt-res-review" style="min-width:0">🔍 Review Answers</button>
                  <button type="button" class="cbt-btn mark-next" id="cbt-res-reattempt" style="min-width:0;color:#0f172a">🔄 Reattempt Test</button>
                </div>
              </div>
              <div style="text-align:right">
                <div style="font-size:12px;opacity:0.8;font-weight:700">OBTAINED SCORE</div>
                <div class="cbt-res-score-big">${result.obtained_marks} <span class="cbt-res-score-max">/ ${result.max_marks}</span></div>
              </div>
            </div>

            <!-- Overall Breakdown KPIs -->
            <div class="cbt-res-kpis">
              <div class="cbt-res-kpi"><div class="cbt-res-kpi-v" style="color:#16a34a">${result.correct}</div><div class="cbt-res-kpi-l">Correct (+${result.correct * 4})</div></div>
              <div class="cbt-res-kpi"><div class="cbt-res-kpi-v" style="color:#dc2626">${result.incorrect}</div><div class="cbt-res-kpi-l">Incorrect (-${result.incorrect})</div></div>
              <div class="cbt-res-kpi"><div class="cbt-res-kpi-v" style="color:#64748b">${result.unattempted}</div><div class="cbt-res-kpi-l">Unattempted (0)</div></div>
              <div class="cbt-res-kpi"><div class="cbt-res-kpi-v" style="color:#4f46e5">${result.accuracy_pct}%</div><div class="cbt-res-kpi-l">Accuracy</div></div>
              <div class="cbt-res-kpi"><div class="cbt-res-kpi-v" style="color:#0284c7">${formatDurationWords(result.time_taken_seconds)}</div><div class="cbt-res-kpi-l">Time Taken</div></div>
            </div>

            <!-- 4 Subject Performance Cards -->
            <div style="font-size:16px;font-weight:800;color:#0f172a;margin-top:4px">Subject-Wise Performance</div>
            <div class="cbt-res-subj-grid">
              ${(result.subjects || []).map((s) => {
                const col = SUBJ_COLORS[s.subject] || "#2563eb";
                return `
                  <div class="cbt-res-subj-card" style="border-top-color:${col}">
                    <div style="display:flex;justify-content:space-between;align-items:center">
                      <span style="font-size:15px;font-weight:800;color:#0f172a">${esc(s.subject)}</span>
                      <span style="font-size:16px;font-weight:900;color:${col}">${s.obtained} / ${s.max_marks}</span>
                    </div>
                    <div class="cbt-res-bar-bg"><div class="cbt-res-bar-fg" style="width:${Math.max(2, s.accuracy)}%;background:${col}"></div></div>
                    <div style="display:flex;justify-content:space-between;font-size:12px;color:#475569;font-weight:600">
                      <span>✅ ${s.correct} · ❌ ${s.incorrect} · ⚪ ${s.unattempted}</span>
                      <span>Acc: <b>${s.accuracy}%</b></span>
                    </div>
                  </div>`;
              }).join("")}
            </div>

            <!-- Detailed Question-by-Question Analysis -->
            <div id="cbt-res-analysis-sec" style="display:flex;flex-direction:column;gap:10px;margin-top:8px">
              <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px">
                <div style="font-size:16px;font-weight:800;color:#0f172a">Detailed Question Analysis (${analysis.length})</div>
                <div style="display:flex;flex-wrap:wrap;gap:6px">
                  ${["ALL", "correct", "incorrect", "unattempted"].map((o) => `
                    <button type="button" class="cbt-flt-pill ${anaOutcome === o ? "active" : ""}" data-ana-o="${o}">
                      ${o === "ALL" ? "All" : o[0].toUpperCase() + o.slice(1)}
                    </button>`).join("")}
                </div>
              </div>
              <div style="display:flex;flex-wrap:wrap;gap:6px">
                ${["ALL", ...SUBJECTS].map((s) => `
                  <button type="button" class="cbt-flt-pill ${anaSubj === s ? "active" : ""}" data-ana-s="${s}">
                    ${s === "ALL" ? "All Subjects" : s}
                  </button>`).join("")}
              </div>

              ${analysis.length ? analysis.map((item) => {
                const badgeBg = item.outcome === "correct" ? "#dcfce7" : (item.outcome === "incorrect" ? "#fee2e2" : "#f1f5f9");
                const badgeCol = item.outcome === "correct" ? "#15803d" : (item.outcome === "incorrect" ? "#b91c1c" : "#475569");
                const mTxt = item.marks_awarded > 0 ? `+${item.marks_awarded}` : String(item.marks_awarded);
                return `
                  <div class="cbt-ana-card ${esc(item.outcome)}">
                    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
                      <div style="font-size:13.5px;font-weight:800;color:#0f172a">
                        Q${item.qno} · <span style="color:${SUBJ_COLORS[item.section] || "#2563eb"}">${esc(item.section)}</span>${item.chapter ? ` · <span style="color:#64748b;font-weight:600">${esc(item.chapter)}</span>` : ""}
                      </div>
                      <span style="padding:3px 10px;border-radius:999px;font-size:12px;font-weight:800;background:${badgeBg};color:${badgeCol}">
                        ${item.outcome.toUpperCase()} (${mTxt})
                      </span>
                    </div>
                    <div style="font-size:14.5px;line-height:1.6;color:#1e293b">${renderMathHtml(item.text)}</div>
                    ${item.image_url ? `<img src="${esc(item.image_url)}" style="max-width:100%;max-height:220px;border-radius:8px;border:1px solid #e2e8f0;align-self:flex-start" />` : ""}
                    <div style="display:flex;flex-wrap:wrap;gap:12px;font-size:13px">
                      <span><b>Your Answer:</b> <span style="color:${item.outcome === "correct" ? "#15803d" : (item.outcome === "incorrect" ? "#dc2626" : "#64748b")};font-weight:700">${renderMathHtml(item.selected_label)}</span></span>
                      <span><b>Correct Answer:</b> <span style="color:#15803d;font-weight:700">${renderMathHtml(item.correct_label)}</span></span>
                    </div>
                    ${item.explanation ? `<div class="cbt-ana-exp"><b>Explanation:</b> ${renderMathHtml(item.explanation)}</div>` : ""}
                  </div>`;
              }).join("") : `<div style="text-align:center;padding:24px;color:#64748b;background:#ffffff;border-radius:12px;border:1px solid #e2e8f0">No questions match this filter.</div>`}
            </div>
          </div>
        </div>`;

      $("cbt-res-back").onclick = closePortal;
      $("cbt-res-review").onclick = () => { $("cbt-res-analysis-sec")?.scrollIntoView({ behavior: "smooth" }); };
      $("cbt-res-reattempt").onclick = () => {
        openGeneralInstructionsFlow(testRef || {
          id: result.test_id,
          title: result.title,
          total_questions: result.total_questions,
          duration_minutes: 180,
          max_marks: result.max_marks,
        }, true);
      };
      portal.querySelectorAll("[data-ana-o]").forEach((b) => { b.onclick = () => { anaOutcome = b.dataset.anaO; drawResult(); }; });
      portal.querySelectorAll("[data-ana-s]").forEach((b) => { b.onclick = () => { anaSubj = b.dataset.anaS; drawResult(); }; });
    }

    drawResult();
  }

  // ============================================================================
  // 5) TEST DASHBOARD MOUNTING ON TESTS TAB (All Live -> Result Declared, Score upto 720, +4/-1/0, Real Lock/Price)
  // ============================================================================
  let _ownerActiveSubTab = "dashboard";
  let _inOwnerPrev = false;

  document.addEventListener("click", (e) => {
    const btn = e.target && e.target.closest ? e.target.closest("button, .pill, .tab-pill") : null;
    if (!btn) return;
    const vr = $("view-root");
    if (!vr || !vr.contains(btn) || !vr.textContent.includes("Owner Command Studio")) return;
    const t = (btn.textContent || "").trim();
    if (t.includes("Tests")) { _ownerActiveSubTab = "tests"; setTimeout(tick, 40); }
    else if (t.includes("Dashboard") || t.includes("Bot Center") || t.includes("PDFs") || t.includes("Payments") || t.includes("Users") || t.includes("All Activity") || t.includes("Avatars") || t.includes("QOTD")) {
      _ownerActiveSubTab = "other";
      $("cbt-own-access-panel")?.remove();
    }
  }, true);

  function isTestsTabActive(vr) {
    if (!vr) return false;
    if (vr.textContent.includes("Owner Command Studio")) return false;
    const h1 = vr.querySelector("h1.page-title, h1, h2");
    if (!h1) return false;
    const txt = (h1.textContent || "").trim().toLowerCase();
    return txt.includes("mock test") || txt === "tests" || txt.includes("test series") || txt.includes("nta mock");
  }

  function findNativeCustomTestBtn(nativeWrap) {
    if (!nativeWrap) return null;
    return Array.from(nativeWrap.querySelectorAll("button")).find((b) => {
      const t = (b.textContent || "").toLowerCase();
      return t.includes("custom test") || t.includes("create test") || t.includes("build test");
    });
  }

  function triggerNativeUnlockForTest(nativeWrap, testTitle) {
    if (!nativeWrap) return false;
    const low = String(testTitle || "").trim().toLowerCase();
    const cards = Array.from(nativeWrap.querySelectorAll(".card"));
    const hit = cards.find((c) => (c.textContent || "").toLowerCase().includes(low));
    if (hit) {
      const payBtn = Array.from(hit.querySelectorAll("button")).find((b) => /unlock|buy|pay|pass|₹|⭐/i.test(b.textContent || ""));
      if (payBtn) { payBtn.click(); return true; }
      hit.click();
      return true;
    }
    return false;
  }

  function formatTestPriceLabel(t) {
    if (!t.is_locked && !t.price_inr && !t.price_stars) return "FREE";
    const parts = [];
    if (Number(t.price_inr || 0) > 0) parts.push(`₹${t.price_inr}`);
    if (Number(t.price_stars || 0) > 0) parts.push(`⭐ ${t.price_stars}`);
    if (parts.length) return parts.join(" / ");
    return t.allow_pass ? "Pass Only" : "Locked";
  }

  function openStudentLockedModal(tObj, nativeWrap) {
    haptic("medium");
    const priceStr = formatTestPriceLabel(tObj);
    openCbtModal(`
      <div class="cbt-modal-hdr">
        <h3>🔒 Unlock ${esc(tObj.title)}</h3>
        <button type="button" class="cbt-modal-x" id="cbt-lk-x">✕</button>
      </div>
      <div class="cbt-modal-body" style="display:flex;flex-direction:column;gap:12px">
        <div style="padding:14px;border-radius:12px;background:#fffbeb;border:1px solid #fde68a;color:#92400e;font-size:13.5px;line-height:1.55">
          <b>${esc(tObj.title)}</b> is currently locked by the academy.<br/>
          📄 ${tObj.total_questions} Questions · Score upto <b>${tObj.max_marks}</b> (+4 / -1 / 0) · ${tObj.duration_minutes} Mins
        </div>
        <div style="display:flex;align-items:center;justify-content:space-between;padding:12px 14px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0">
          <span style="font-size:13.5px;font-weight:700;color:#475569">Test Access Price</span>
          <span style="font-size:18px;font-weight:900;color:#0f172a">${esc(priceStr)}</span>
        </div>
        ${tObj.allow_pass ? `<div style="font-size:12.5px;color:#047857;font-weight:600">✨ Also included free with an active Practice Pass.</div>` : ""}
      </div>
      <div class="cbt-modal-ftr">
        <button type="button" class="cbt-btn clear" id="cbt-lk-cancel">Close</button>
        <button type="button" class="cbt-btn save-mark" id="cbt-lk-pay" style="min-width:0">🔓 Unlock Now (${esc(priceStr)})</button>
      </div>`);

    $("cbt-lk-x").onclick = closeCbtModal;
    $("cbt-lk-cancel").onclick = closeCbtModal;
    $("cbt-lk-pay").onclick = () => {
      closeCbtModal();
      // Trigger existing PRO / Payment modal or native unlock handler
      const proTopBtn = document.querySelector("header button, .topbar button, #btn-pro, [data-action='pro']");
      if (!triggerNativeUnlockForTest(nativeWrap, tObj.title)) {
        if (proTopBtn && /pro|pass|upgrade/i.test(proTopBtn.textContent || "")) proTopBtn.click();
        else toast("Contact Owner or complete UPI/Stars checkout to unlock " + tObj.title);
      }
    };
  }

  async function mountTestDashboard(vr) {
    if (!vr || vr.querySelector("#cbt-v21-dash-root")) return;

    let nativeWrap = vr.querySelector("#cbt-v21-native-tests-hidden");
    if (!nativeWrap) {
      nativeWrap = document.createElement("div");
      nativeWrap.id = "cbt-v21-native-tests-hidden";
      nativeWrap.style.display = "none";
      while (vr.firstChild) nativeWrap.appendChild(vr.firstChild);
      vr.appendChild(nativeWrap);
    }
    _nativeTestsHidden = nativeWrap;

    const dashRoot = document.createElement("div");
    dashRoot.id = "cbt-v21-dash-root";
    dashRoot.className = "cbt-dash-shell";
    dashRoot.innerHTML = `<div class="loader-wrap"><div class="spinner"></div><div class="muted">Loading NEET Mock Tests...</div></div>`;
    vr.appendChild(dashRoot);

    const user = await loadUser();
    try {
      _dashCache = await api("/api/v21/cbt/dashboard");
    } catch (err) {
      dashRoot.innerHTML = `<div class="card"><div class="bold">Unable to load tests</div><div class="muted small">${esc(err.message)}</div></div>`;
      return;
    }
    if (!$("cbt-v21-dash-root")) return;

    const customBtnNative = findNativeCustomTestBtn(nativeWrap);

    // ELISHA_CBT_SILK_MATTE_V63
    function renderDash() {
      const tests = (_dashCache && _dashCache.tests) || [];
      const filtered = tests.filter((t) => {
        const am = t.access_mode || (!t.is_locked ? "free" : (Number(t.price_inr || 0) > 0 ? "paid" : (t.allow_pass ? "pass_only" : "locked")));
        if (_dashFilter === "all") return true;
        if (_dashFilter === "live") return t.status === "Live";
        if (_dashFilter === "declared") return t.status === "Result Declared";
        if (_dashFilter === "free") return am === "free";
        if (_dashFilter === "pass") return am === "pass_only" || am === "paid_or_pass";
        if (_dashFilter === "paid") return am === "paid" || am === "paid_or_pass" || am === "locked";
        return true;
      });

      const svgs = {
        arrow:  `<svg viewBox="0 0 24 24"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>`,
        redo:   `<svg viewBox="0 0 24 24"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>`,
        lock:   `<svg viewBox="0 0 24 24"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>`,
        book:   `<svg viewBox="0 0 24 24"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>`,
        chart:  `<svg viewBox="0 0 24 24"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>`,
        play:   `<svg viewBox="0 0 24 24"><polygon points="6 4 20 12 6 20 6 4" fill="currentColor" stroke="none"/></svg>`,
        sliders:`<svg viewBox="0 0 24 24"><line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/></svg>`,
        trash:  `<svg viewBox="0 0 24 24"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>`,
        clock:  `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/></svg>`,
        file:   `<svg viewBox="0 0 24 24"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>`,
      };
      const ic = (k) => `<span class="cbt63-ico">${svgs[k] || svgs.arrow}</span>`;

      dashRoot.innerHTML = `
        <div class="cbt63-top">
          <div>
            <h1 class="cbt63-title">NEET Mock Tests</h1>
            <div class="cbt63-sub">Official NTA CBT Simulator · 180 Questions · 720 Marks · +4 / −1 Marking</div>
          </div>
          ${customBtnNative ? `<button type="button" class="btn btn-primary btn-sm" id="cbt-open-custom">+ Custom Test</button>` : ""}
        </div>

        <div class="cbt63-filters">
          ${[
            ["all", `All Tests (${tests.length})`],
            ["live", "Live"],
            ["declared", "Completed"],
            ["free", "Free"],
            ["pass", "Pass Only"],
            ["paid", "Paid / Locked"],
          ].map(([k, lbl]) => `<button type="button" class="cbt63-flt ${_dashFilter === k ? "active" : ""}" data-df="${k}">${esc(lbl)}</button>`).join("")}
        </div>

        <div class="cbt63-grid">
          ${filtered.length ? filtered.map((t) => {
            const isCompleted = Number(t.attempts || 0) > 0 || t.status === "Result Declared";
            const lockedForUser = !!t.is_locked_for_user;
            const am = t.access_mode || (!t.is_locked ? "free" : (Number(t.price_inr || 0) > 0 ? (t.allow_pass ? "paid_or_pass" : "paid") : (t.allow_pass ? "pass_only" : "locked")));
            const pInr = Number(t.price_inr || 0);

            let accessBadge = `<span class="cbt63-pill free">FREE</span>`;
            if (am === "pass_only") accessBadge = `<span class="cbt63-pill pass">${lockedForUser ? ic("lock") : ""}PASS ONLY</span>`;
            else if (am === "paid" || am === "paid_or_pass") accessBadge = `<span class="cbt63-pill paid">${lockedForUser ? ic("lock") : ""}₹${pInr}${am === "paid_or_pass" ? " · PASS" : ""}</span>`;
            else if (am === "locked") accessBadge = `<span class="cbt63-pill lock">${ic("lock")}LOCKED</span>`;

            let cardTone = isCompleted ? "is-done" : (am === "pass_only" || am === "paid" || am === "paid_or_pass" ? "is-paid" : (am === "locked" ? "is-locked" : ""));

            let ctaCls = isCompleted ? "reattempt" : "";
            let ctaTxt = isCompleted ? "Reattempt" : "Start Test";
            let ctaIco = isCompleted ? "redo" : "arrow";
            if (lockedForUser) {
              if (am === "pass_only") { ctaCls = "pass"; ctaTxt = "Unlock Pass"; ctaIco = "lock"; }
              else if (am === "paid" || am === "paid_or_pass") { ctaCls = "paid"; ctaTxt = pInr > 0 ? `Unlock ₹${pInr}` : "Unlock"; ctaIco = "lock"; }
              else { ctaCls = "locked"; ctaTxt = "Locked"; ctaIco = "lock"; }
            }

            return `
              <article class="cbt63-card ${cardTone}">
                <div style="display:flex;flex-direction:column;gap:11px">
                  <div class="cbt63-badges">
                    <div class="cbt63-badge-grp">
                      <span class="cbt63-pill ${isCompleted ? "done" : "live"}">
                        ${!isCompleted ? `<span class="cbt63-dot-live"></span>` : ""}${isCompleted ? "Completed" : "Live"}
                      </span>
                      ${accessBadge}
                    </div>
                    ${t.best_score !== null && t.best_score !== undefined ? `<span class="cbt63-pill score">Best ${t.best_score}/${t.max_marks}</span>` : ""}
                  </div>

                  <div>
                    <div class="cbt63-name">${esc(t.title)}</div>
                    <div class="cbt63-batch">${esc(t.batch || "NEET NTA Pattern")} · ${Number(t.attempts || 0)} attempt${Number(t.attempts || 0) === 1 ? "" : "s"}</div>
                  </div>

                  <div class="cbt63-specs">
                    <span class="cbt63-spec">${ic("file")}${t.total_questions} Qs</span>
                    <span class="cbt63-spec">${t.max_marks} Marks</span>
                    <span class="cbt63-spec">${ic("clock")}${t.duration_minutes}m</span>
                    <span class="cbt63-spec muted">+4 / −1</span>
                  </div>

                  <div class="cbt63-subjs">
                    <span class="cbt63-sdot"><i style="background:#3b82f6"></i>Physics</span>
                    <span class="cbt63-sdot"><i style="background:#f59e0b"></i>Chemistry</span>
                    <span class="cbt63-sdot"><i style="background:#10b981"></i>Botany</span>
                    <span class="cbt63-sdot"><i style="background:#f43f5e"></i>Zoology</span>
                  </div>
                </div>

                <div class="cbt63-foot">
                  <div class="cbt63-foot-left">
                    <button type="button" class="cbt63-sec-btn" data-cbt-syl="${esc(t.id)}">${ic("book")}<span>Syllabus</span></button>
                    ${t.last_attempt_id ? `<button type="button" class="cbt63-sec-btn" data-cbt-res="${t.last_attempt_id}" data-cbt-tid="${esc(t.id)}">${ic("chart")}<span>Result</span></button>` : ""}
                    ${t.has_in_progress && !lockedForUser ? `<button type="button" class="cbt63-sec-btn" data-cbt-resume="${esc(t.id)}">${ic("play")}<span>Resume</span></button>` : ""}
                    ${user.is_owner ? `<button type="button" class="cbt63-sec-btn" data-cbt-own-edit="${esc(t.id)}" title="Access & Price">${ic("sliders")}</button>` : ""}
                    ${user.is_owner ? `<button type="button" class="cbt63-sec-btn del" data-cbt-own-del="${esc(t.id)}" title="Delete Test">${ic("trash")}</button>` : ""}
                  </div>

                  <button type="button" class="cbt63-cta ${ctaCls}" data-cbt-launch="${esc(t.id)}" data-cbt-reattempt="${isCompleted ? "1" : "0"}" data-cbt-locked="${lockedForUser ? "1" : "0"}" data-cbt-am="${esc(am)}">
                    <span>${esc(ctaTxt)}</span>${ic(ctaIco)}
                  </button>
                </div>
              </article>`;
          }).join("") : `
            <div class="cbt63-card" style="grid-column:1/-1;text-align:center;padding:34px 20px;align-items:center">
              <div style="font-size:15px;font-weight:800">No tests in this filter</div>
              <div class="cbt63-batch">Switch back to All Tests to view all available NEET mock papers.</div>
            </div>`}
        </div>`;

      $("cbt-open-custom")?.addEventListener("click", () => { customBtnNative?.click(); });
      dashRoot.querySelectorAll("[data-df]").forEach((b) => { b.onclick = () => { _dashFilter = b.dataset.df; renderDash(); }; });

      dashRoot.querySelectorAll("[data-cbt-syl]").forEach((b) => {
        b.onclick = () => {
          const tObj = tests.find((x) => String(x.id) === String(b.dataset.cbtSyl));
          if (tObj) openSyllabusModal(tObj);
        };
      });

      dashRoot.querySelectorAll("[data-cbt-res]").forEach((b) => {
        b.onclick = async () => {
          haptic("light");
          const attId = Number(b.dataset.cbtRes);
          const tObj = tests.find((x) => String(x.id) === String(b.dataset.cbtTid));
          try {
            const res = await api(`/api/v21/cbt/result/${attId}`);
            renderResultDashboard(res, tObj);
          } catch (err) { toast(err.message); }
        };
      });

      dashRoot.querySelectorAll("[data-cbt-resume]").forEach((b) => {
        b.onclick = async () => {
          haptic("medium");
          const tObj = tests.find((x) => String(x.id) === String(b.dataset.cbtResume));
          if (!tObj) return;
          try {
            const payload = await api("/api/v21/cbt/start", { method: "POST", body: { test_id: tObj.id, force_new: false } });
            await launchCbtExamInterface(payload);
          } catch (err) { toast(err.message); }
        };
      });

      dashRoot.querySelectorAll("[data-cbt-own-edit]").forEach((b) => {
        b.onclick = () => {
          if (typeof window.__ELISHA_OPEN_OWNER_STUDIO_V62__ === "function") {
            window.__ELISHA_OPEN_OWNER_STUDIO_V62__("content");
            return;
          }
          const tObj = tests.find((x) => String(x.id) === String(b.dataset.cbtOwnEdit));
          if (tObj) openOwnerTestPriceModal(tObj, async () => {
            _dashCache = await api("/api/v21/cbt/dashboard");
            renderDash();
          });
        };
      });

      dashRoot.querySelectorAll("[data-cbt-own-del]").forEach((b) => {
        b.onclick = async () => {
          const tid = b.dataset.cbtOwnDel;
          if (b.dataset.armed !== "1") {
            b.dataset.armed = "1";
            b.innerHTML = `<span>Confirm?</span>`;
            setTimeout(() => { if (b && b.dataset.armed === "1") { b.dataset.armed = "0"; b.innerHTML = ic("trash"); } }, 4000);
            return;
          }
          try {
            await api("/api/owner/v22/syllabus_pdf/delete", { method: "POST", body: { test_id: tid } });
            toast("Mock test deleted!");
            _dashCache = await api("/api/v21/cbt/dashboard");
            renderDash();
          } catch (err) { toast(err.message); }
        };
      });

      dashRoot.querySelectorAll("[data-cbt-launch]").forEach((b) => {
        b.onclick = () => {
          const tObj = tests.find((x) => String(x.id) === String(b.dataset.cbtLaunch));
          if (!tObj) return;
          if (b.dataset.cbtLocked === "1") {
            const am = b.dataset.cbtAm || "";
            if (am === "locked") {
              toast("This mock test is currently locked by the Owner.");
              return;
            }
            if (am === "pass_only") {
              toast("Requires Scholar Pass to unlock this test.");
              const payBtn = $("top-pay-btn");
              if (payBtn) { payBtn.click(); return; }
            }
            openStudentLockedModal(tObj, nativeWrap);
            return;
          }
          const isRe = b.dataset.cbtReattempt === "1";
          openGeneralInstructionsFlow(tObj, isRe);
        };
      });
    }

    renderDash();
  }

  // ============================================================================
  // 6) OWNER STUDIO -> TESTS: LOCK / UNLOCK & PRICE SET STUDIO
  // ============================================================================
  function openOwnerTestPriceModal(testObj, onSaved) {
    haptic("light");
    let locked = !!testObj.is_locked;
    let pInr = Number(testObj.price_inr || 0);
    let pStars = Number(testObj.price_stars || 0);
    let allowPass = !!testObj.allow_pass;

    openCbtModal(`
      <div class="cbt-modal-hdr">
        <h3>⚙️ Lock &amp; Price — ${esc(testObj.title)}</h3>
        <button type="button" class="cbt-modal-x" id="cbt-op-x">✕</button>
      </div>
      <div class="cbt-modal-body" style="display:flex;flex-direction:column;gap:13px">
        <div style="font-size:12.5px;color:#64748b">
          Control whether students can start this test free or must unlock it at your set price.
        </div>

        <div style="display:flex;gap:8px">
          <button type="button" class="cbt-btn ${!locked ? "save-next" : "clear"}" id="cbt-op-free-mode" style="flex:1;min-width:0">🔓 Unlocked (Free)</button>
          <button type="button" class="cbt-btn ${locked ? "mark-next" : "clear"}" id="cbt-op-lock-mode" style="flex:1;min-width:0;color:${locked ? "#0f172a" : "#334155"}">🔒 Locked / Paid</button>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
          <label style="display:flex;flex-direction:column;gap:4px">
            <span style="font-size:11.5px;font-weight:800;color:#475569">PRICE ₹ INR (0 = Free)</span>
            <input type="number" min="0" class="cbt-lang-select" id="cbt-op-inr" value="${pInr}" style="width:100%" />
          </label>
          <label style="display:flex;flex-direction:column;gap:4px">
            <span style="font-size:11.5px;font-weight:800;color:#475569">PRICE ⭐ STARS (0 = None)</span>
            <input type="number" min="0" class="cbt-lang-select" id="cbt-op-stars" value="${pStars}" style="width:100%" />
          </label>
        </div>

        <div class="cbt-preset-row">
          ${[0, 19, 29, 49, 79, 99, 149].map((v) => `<button type="button" class="cbt-preset-chip" data-op-pre="${v}">${v === 0 ? "Free (₹0)" : `₹${v}`}</button>`).join("")}
        </div>

        <label class="cbt-decl-label" style="padding:10px 12px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0">
          <input type="checkbox" id="cbt-op-pass" ${allowPass ? "checked" : ""} />
          <span><b>Allow Practice Pass unlock:</b> If checked, active Practice Pass holders can also access this locked test without paying separately.</span>
        </label>
      </div>
      <div class="cbt-modal-ftr">
        <button type="button" class="cbt-btn clear" id="cbt-op-cancel">Cancel</button>
        <button type="button" class="cbt-btn save-next" id="cbt-op-save" style="min-width:0">💾 Save Lock &amp; Price</button>
      </div>`);

    function syncToggleVisuals() {
      const fb = $("cbt-op-free-mode");
      const lb = $("cbt-op-lock-mode");
      if (!fb || !lb) return;
      fb.className = `cbt-btn ${!locked ? "save-next" : "clear"}`;
      lb.className = `cbt-btn ${locked ? "mark-next" : "clear"}`;
      lb.style.color = locked ? "#0f172a" : "#334155";
    }

    $("cbt-op-x").onclick = closeCbtModal;
    $("cbt-op-cancel").onclick = closeCbtModal;
    $("cbt-op-free-mode").onclick = () => {
      locked = false;
      $("cbt-op-inr").value = "0";
      $("cbt-op-stars").value = "0";
      syncToggleVisuals();
    };
    $("cbt-op-lock-mode").onclick = () => {
      locked = true;
      syncToggleVisuals();
    };
    $("cbt-op-inr").oninput = () => {
      const v = Number($("cbt-op-inr").value || 0);
      if (v > 0) { locked = true; syncToggleVisuals(); }
    };
    $("cbt-op-stars").oninput = () => {
      const v = Number($("cbt-op-stars").value || 0);
      if (v > 0) { locked = true; syncToggleVisuals(); }
    };
    document.querySelectorAll("[data-op-pre]").forEach((b) => {
      b.onclick = () => {
        const v = Number(b.dataset.opPre || 0);
        $("cbt-op-inr").value = String(v);
        if (v === 0) { $("cbt-op-stars").value = "0"; locked = false; }
        else locked = true;
        syncToggleVisuals();
      };
    });

    $("cbt-op-save").onclick = async () => {
      const btn = $("cbt-op-save");
      btn.disabled = true; btn.textContent = "⏳ Saving...";
      try {
        const inrVal = Math.max(0, parseInt($("cbt-op-inr").value || "0", 10) || 0);
        const starsVal = Math.max(0, parseInt($("cbt-op-stars").value || "0", 10) || 0);
        const passVal = !!$("cbt-op-pass").checked;
        await api("/api/owner/v21/tests/access", {
          method: "POST",
          body: {
            test_id: testObj.id,
            is_locked: locked || inrVal > 0 || starsVal > 0,
            price_inr: inrVal,
            price_stars: starsVal,
            allow_pass: passVal,
          },
        });
        toast(`✅ Saved ${testObj.title}: ${locked || inrVal > 0 ? `🔒 Locked (${inrVal ? "₹" + inrVal : "Locked"})` : "🔓 Free"}`);
        closeCbtModal();
        if (typeof onSaved === "function") await onSaved();
      } catch (err) {
        toast("❌ " + err.message);
        btn.disabled = false; btn.textContent = "💾 Save Lock & Price";
      }
    };
  }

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

  async function mountOwnerTestsAccessPanel(vr) {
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
      $("cbt-own-access-panel")?.remove();
      return;
    }
    if ($("cbt-own-access-panel")) return;

    const stack = vr.querySelector(".stack") || vr;
    const panel = document.createElement("div");
    panel.id = "cbt-own-access-panel";
    panel.className = "cbt-own-panel";
    panel.innerHTML = `<div class="muted small">⏳ Loading Mock Tests Lock &amp; Price controls...</div>`;

    // Place cleanly right below the sub-tab bar (first .card inside stack)
    const firstCard = Array.from(stack.children).find((el) => el.classList && el.classList.contains("card"));
    if (firstCard) stack.insertBefore(panel, firstCard);
    else stack.appendChild(panel);

    async function loadAndDraw() {
      try {
        const res = await api("/api/owner/v21/tests/access");
        const list = (res && res.tests) || [];
        if (!$("cbt-own-access-panel")) return;
        panel.innerHTML = `
          <div class="row-between" style="flex-wrap:wrap;gap:8px">
            <div>
              <div class="bold" style="font-size:15px">🔐 Mock Tests Lock / Unlock &amp; Pricing Studio</div>
              <div class="muted xs">Toggle Free/Locked or set individual ₹ INR / ⭐ Stars price for every test</div>
            </div>
            <button type="button" class="cbt-own-btn" id="cbt-own-ref">🔄 Refresh</button>
          </div>
          <div class="stack" style="gap:8px">
            ${list.length ? list.map((t) => {
              const pLbl = formatTestPriceLabel(t);
              return `
                <div class="cbt-own-row">
                  <div style="min-width:0;flex:1">
                    <div class="bold small">${esc(t.title)}</div>
                    <div class="muted xs" style="margin-top:2px">
                      ${t.total_questions} Qs · Score upto ${t.max_marks} (+4/-1/0) ·
                      <span style="font-weight:800;color:${t.is_locked ? "#d97706" : "#10b981"}">${t.is_locked ? `🔒 LOCKED (${esc(pLbl)})` : "🔓 UNLOCKED (FREE)"}</span>
                      ${t.allow_pass ? " · ✨ Pass Allowed" : ""}
                    </div>
                  </div>
                  <div class="cbt-own-btns">
                    <button type="button" class="cbt-own-btn ${t.is_locked ? "unlock" : "lock"}" data-own-tog="${esc(t.id)}">
                      ${t.is_locked ? "🔓 Unlock Free" : "🔒 Lock Test"}
                    </button>
                    <button type="button" class="cbt-own-btn price" data-own-prc="${esc(t.id)}">₹ Set Price</button>
                  </div>
                </div>`;
            }).join("") : `<div class="muted small">No mock tests found yet.</div>`}
          </div>`;

        $("cbt-own-ref").onclick = loadAndDraw;

        panel.querySelectorAll("[data-own-tog]").forEach((btn) => {
          btn.onclick = async () => {
            const tObj = list.find((x) => String(x.id) === String(btn.dataset.ownTog));
            if (!tObj) return;
            haptic("medium");
            btn.disabled = true;
            const nextLocked = !tObj.is_locked;
            try {
              await api("/api/owner/v21/tests/access", {
                method: "POST",
                body: {
                  test_id: tObj.id,
                  is_locked: nextLocked,
                  price_inr: nextLocked ? (tObj.price_inr || 0) : 0,
                  price_stars: nextLocked ? (tObj.price_stars || 0) : 0,
                  allow_pass: tObj.allow_pass,
                },
              });
              toast(nextLocked ? `🔒 ${tObj.title} Locked` : `🔓 ${tObj.title} Unlocked (Free)`);
              await loadAndDraw();
            } catch (err) {
              toast("❌ " + err.message);
              btn.disabled = false;
            }
          };
        });

        panel.querySelectorAll("[data-own-prc]").forEach((btn) => {
          btn.onclick = () => {
            const tObj = list.find((x) => String(x.id) === String(btn.dataset.ownPrc));
            if (tObj) openOwnerTestPriceModal(tObj, loadAndDraw);
          };
        });
      } catch (err) {
        if ($("cbt-own-access-panel")) {
          $("cbt-own-access-panel").innerHTML = `<div class="muted small">❌ ${esc(err.message)}</div>`;
        }
      }
    }

    loadAndDraw();
  }

  // ============================================================================
  // OBSERVER HOOK FOR TESTS TAB + OWNER STUDIO -> TESTS TAB
  // ============================================================================
  let rafPending = false;
  function tick() {
    if (rafPending) return;
    rafPending = true;
    requestAnimationFrame(() => {
      rafPending = false;
      const vr = $("view-root");
      if (!vr) return;
      if (isTestsTabActive(vr)) mountTestDashboard(vr);
      mountOwnerTestsAccessPanel(vr);
    });
  }

  loadUser();
  const vr = $("view-root");
  if (vr) new MutationObserver(tick).observe(vr, { childList: true, subtree: true });
  tick();
})();
