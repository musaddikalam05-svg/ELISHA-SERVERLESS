/* ✨ELISHA ACADEMY v32.0 — Universal Statement / Assertion-Reason Pills + Side-by-Side Column I | Column II Formatter */
(() => {
  "use strict";

  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  const CLOSING_RE = /(Choose\s+the\s+correct[\s\S]*$|Select\s+the\s+correct[\s\S]*$|Which\s+(?:of\s+the\s+above|statement|option)[\s\S]*$|How\s+many\s+(?:of\s+the\s+above|are\s+correct|statements?)[\s\S]*$|In\s+the\s+light\s+of\s+the\s+above[\s\S]*$)/i;

  function splitClosing(body) {
    const m = CLOSING_RE.exec(body || "");
    if (m && m.index > 8) {
      return [body.slice(0, m.index).trim(), m[1].trim()];
    }
    return [String(body || "").trim(), ""];
  }

  function formatInlineChemMath(raw) {
    let s = esc(raw || "");
    s = s.replace(/\^\{([^}]+)\}/g, "<sup>$1</sup>").replace(/\^([0-9n+\-])/g, "<sup>$1</sup>");
    s = s.replace(/_\{([^}]+)\}/g, "<sub>$1</sub>").replace(/_([0-9a-zA-Z]+)/g, "<sub>$1</sub>");
    return s;
  }

  // Strict sequential marker series (eliminates false splits on CO2, vitamin B, A. thaliana, etc.)
  const SERIES_DEFS = [
    ["num",    [["1.", /(?:^|[\s|;:])(\(1\)|1[.)])\s+/g], ["2.", /(?:^|[\s|;:])(\(2\)|2[.)])\s+/g], ["3.", /(?:^|[\s|;:])(\(3\)|3[.)])\s+/g], ["4.", /(?:^|[\s|;:])(\(4\)|4[.)])\s+/g], ["5.", /(?:^|[\s|;:])(\(5\)|5[.)])\s+/g]]],
    ["alpha",  [["A.", /(?:^|[\s|;:])(\(A\)|A[.)])\s+/g], ["B.", /(?:^|[\s|;:])(\(B\)|B[.)])\s+/g], ["C.", /(?:^|[\s|;:])(\(C\)|C[.)])\s+/g], ["D.", /(?:^|[\s|;:])(\(D\)|D[.)])\s+/g], ["E.", /(?:^|[\s|;:])(\(E\)|E[.)])\s+/g]]],
    ["lalpha", [["a.", /(?:^|[\s|;:])(\(a\)|a[.)])\s+/g], ["b.", /(?:^|[\s|;:])(\(b\)|b[.)])\s+/g], ["c.", /(?:^|[\s|;:])(\(c\)|c[.)])\s+/g], ["d.", /(?:^|[\s|;:])(\(d\)|d[.)])\s+/g], ["e.", /(?:^|[\s|;:])(\(e\)|e[.)])\s+/g]]],
    ["roman",  [["i.", /(?:^|[\s|;:])(\(i\)|i[.)])\s+/g], ["ii.", /(?:^|[\s|;:])(\(ii\)|ii[.)])\s+/g], ["iii.", /(?:^|[\s|;:])(\(iii\)|iii[.)])\s+/g], ["iv.", /(?:^|[\s|;:])(\(iv\)|iv[.)])\s+/g], ["v.", /(?:^|[\s|;:])(\(v\)|v[.)])\s+/g]]],
    ["Uroman", [["I.", /(?:^|[\s|;:])(\(I\)|I[.)])\s+/g], ["II.", /(?:^|[\s|;:])(\(II\)|II[.)])\s+/g], ["III.", /(?:^|[\s|;:])(\(III\)|III[.)])\s+/g], ["IV.", /(?:^|[\s|;:])(\(IV\)|IV[.)])\s+/g], ["V.", /(?:^|[\s|;:])(\(V\)|V[.)])\s+/g]]],
    ["pqrs",   [["P.", /(?:^|[\s|;:])(\(P\)|P[.)])\s+/g], ["Q.", /(?:^|[\s|;:])(\(Q\)|Q[.)])\s+/g], ["R.", /(?:^|[\s|;:])(\(R\)|R[.)])\s+/g], ["S.", /(?:^|[\s|;:])(\(S\)|S[.)])\s+/g]]],
  ];

  function findRegexFrom(text, regexProto, fromIdx) {
    const re = new RegExp(regexProto.source, regexProto.flags);
    re.lastIndex = Math.max(0, fromIdx);
    const m = re.exec(text);
    if (!m) return null;
    const tokOffset = m[0].indexOf(m[1]);
    return { start: m.index + (tokOffset >= 0 ? tokOffset : 0), end: re.lastIndex };
  }

  function findSequentialMarkers(text, patterns, startPos = 0) {
    const p0 = new RegExp(patterns[0][1].source, patterns[0][1].flags);
    p0.lastIndex = Math.max(0, startPos);
    let m0;
    while ((m0 = p0.exec(text)) !== null) {
      const off0 = m0[0].indexOf(m0[1]);
      const hits = [{ label: patterns[0][0], start: m0.index + (off0 >= 0 ? off0 : 0), end: p0.lastIndex }];
      let cursor = p0.lastIndex;
      for (let i = 1; i < patterns.length; i++) {
        const nxt = findRegexFrom(text, patterns[i][1], cursor);
        if (!nxt) break;
        hits.push({ label: patterns[i][0], start: nxt.start, end: nxt.end });
        cursor = nxt.end;
      }
      if (hits.length >= 2) return hits;
    }
    return null;
  }

  function extractSeqItems(text, hits, endLimit) {
    return hits.map((h, i) => {
      const lim = i + 1 < hits.length ? hits[i + 1].start : endLimit;
      const body = text.slice(h.end, lim).replace(/^[\s|;:]+|[\s|;:]+$/g, "").trim();
      return [h.label, body];
    }).filter((x) => x[1].length > 0);
  }

  function renderTwoColumnHtml(intro, c1Title, c2Title, pairs, closing) {
    return `
      <div class="v32-rich-q">
        ${intro ? `<div class="v32-q-intro">${formatInlineChemMath(intro)}</div>` : ""}
        <div class="v32-col-table-wrap">
          <table class="v32-col-table">
            <thead>
              <tr><th>${esc(c1Title)}</th><th>${esc(c2Title)}</th></tr>
            </thead>
            <tbody>
              ${pairs.map(([l, r]) => `
                <tr>
                  <td>${l[0] ? `<span class="v32-col-key">${esc(l[0])}</span>` : ""}${formatInlineChemMath(l[1])}</td>
                  <td>${r[0] ? `<span class="v32-col-key">${esc(r[0])}</span>` : ""}${formatInlineChemMath(r[1])}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
        ${closing ? `<div class="v32-q-closing">${formatInlineChemMath(closing)}</div>` : ""}
      </div>`;
  }

  function formatQuestionToRichHtml(rawText) {
    const text = String(rawText || "").trim();
    if (!text) return null;

    // 1) ASSERTION (A) / STATEMENT + REASON (Handles BOTH "Assertion (A): ... Reason (R): ..." AND "Statement: ... Reason: ..."!)
    const mAR = text.match(/^([\s\S]*?)\b(Assertion(?:\s*\(A\))?|Statement(?:\s*\(A\))?)\s*[:\-]\s*([\s\S]+?)\b(Reason(?:\s*\(R\))?)\s*[:\-]\s*([\s\S]+)$/i);
    if (mAR) {
      const intro = mAR[1].trim();
      const firstIsAssertion = /^assertion/i.test(mAR[2]);
      const lbl1 = firstIsAssertion ? "ASSERTION (A)" : "STATEMENT";
      const lbl2 = (firstIsAssertion || /\(r\)/i.test(mAR[4])) ? "REASON (R)" : "REASON";
      const aTxt = mAR[3].trim();
      const [rTxt, closing] = splitClosing(mAR[5].trim());
      return `
        <div class="v32-rich-q">
          ${intro ? `<div class="v32-q-intro">${formatInlineChemMath(intro)}</div>` : ""}
          <div class="v32-stmt-row">
            <span class="v32-stmt-pill p1">${esc(lbl1)}</span>
            <span class="v32-stmt-body">${formatInlineChemMath(aTxt)}</span>
          </div>
          <div class="v32-stmt-row">
            <span class="v32-stmt-pill p2">${esc(lbl2)}</span>
            <span class="v32-stmt-body">${formatInlineChemMath(rTxt)}</span>
          </div>
          ${closing ? `<div class="v32-q-closing">${formatInlineChemMath(closing)}</div>` : ""}
        </div>`;
    }

    // 2) STATEMENT I / II / III / IV -> Separate new lines + Indigo / Amber / Teal / Purple highlight pills!
    const stmtRe = /\bStatement\s*[-\s]*(IV|III|II|I|1|2|3|4)\s*[:\-]\s*/gi;
    const stMatches = [];
    let sm;
    while ((sm = stmtRe.exec(text)) !== null) {
      stMatches.push({ idx: sm.index, end: stmtRe.lastIndex, num: sm[1].toUpperCase() });
    }
    if (stMatches.length >= 2) {
      const roman = { "1": "I", "2": "II", "3": "III", "4": "IV", I: "I", II: "II", III: "III", IV: "IV" };
      const intro = text.slice(0, stMatches[0].idx).trim();
      let closing = "";
      const rowsHtml = stMatches.map((m, i) => {
        const start = m.end;
        const end = i + 1 < stMatches.length ? stMatches[i + 1].idx : text.length;
        let body = text.slice(start, end).trim();
        if (i === stMatches.length - 1) {
          const sp = splitClosing(body);
          body = sp[0];
          closing = sp[1];
        }
        const pCls = `p${(i % 4) + 1}`;
        const lbl = `STATEMENT ${roman[m.num] || m.num}`;
        return `
          <div class="v32-stmt-row">
            <span class="v32-stmt-pill ${pCls}">${esc(lbl)}</span>
            <span class="v32-stmt-body">${formatInlineChemMath(body)}</span>
          </div>`;
      }).join("");

      return `
        <div class="v32-rich-q">
          ${intro ? `<div class="v32-q-intro">${formatInlineChemMath(intro)}</div>` : ""}
          ${rowsHtml}
          ${closing ? `<div class="v32-q-closing">${formatInlineChemMath(closing)}</div>` : ""}
        </div>`;
    }

    // 3) EXPLICIT COLUMN-I / COLUMN-II (or LIST-I / LIST-II) — Checks LAST valid pair first so intro "in Column-I with ... in Column-II." NEVER fools it!
    const c1Re = /\b(Column|List)\s*[-\s]*(I|1)\b\s*[:\-]?/gi;
    const c2Re = /\b(Column|List)\s*[-\s]*(II|2)\b\s*[:\-]?/gi;
    const c1All = [];
    const c2All = [];
    let cm;
    while ((cm = c1Re.exec(text)) !== null) c1All.push({ idx: cm.index, end: c1Re.lastIndex, word: cm[1].toUpperCase() });
    while ((cm = c2Re.exec(text)) !== null) c2All.push({ idx: cm.index, end: c2Re.lastIndex, word: cm[1].toUpperCase() });

    if (c1All.length && c2All.length) {
      for (let i = c1All.length - 1; i >= 0; i--) {
        for (let j = c2All.length - 1; j >= 0; j--) {
          const m1 = c1All[i];
          const m2 = c2All[j];
          if (m2.idx <= m1.end) continue;
          const intro = text.slice(0, m1.idx).trim();
          const between = text.slice(m1.end, m2.idx).trim();
          const afterRaw = text.slice(m2.end).trim();
          const [afterBody, closing] = splitClosing(afterRaw);

          // Case A: Pipe/tab table directly below header
          if (between.length <= 4 && (afterBody.includes("|") || afterBody.includes("\t"))) {
            const pairs = [];
            afterBody.split("\n").map((x) => x.trim()).filter(Boolean).forEach((ln) => {
              const sep = ln.includes("|") ? "|" : (ln.includes("\t") ? "\t" : "");
              if (sep) {
                const parts = ln.split(sep);
                pairs.push([["", (parts[0] || "").trim()], ["", (parts.slice(1).join(" ") || "").trim()]]);
              }
            });
            if (pairs.length >= 2) {
              return renderTwoColumnHtml(intro, `${m1.word} I`, `${m1.word} II`, pairs, closing);
            }
          }

          // Case B: Sequential items inside Column-I block and Column-II block
          let leftItems = null;
          let rightItems = null;
          for (const [, sp] of SERIES_DEFS) {
            const lh = findSequentialMarkers(between, sp, 0);
            if (lh && lh.length >= 2) { leftItems = extractSeqItems(between, lh, between.length); break; }
          }
          for (const [, sp] of SERIES_DEFS) {
            const rh = findSequentialMarkers(afterBody, sp, 0);
            if (rh && rh.length >= 2) { rightItems = extractSeqItems(afterBody, rh, afterBody.length); break; }
          }
          if (leftItems && leftItems.length >= 2 && rightItems && rightItems.length >= 2) {
            const n = Math.max(leftItems.length, rightItems.length);
            const pairs = [];
            for (let k = 0; k < n; k++) pairs.push([leftItems[k] || ["", ""], rightItems[k] || ["", ""]]);
            return renderTwoColumnHtml(intro, `${m1.word} I`, `${m1.word} II`, pairs, closing);
          }
        }
      }
    }

    // 4) HEADERLESS INLINE 2-COLUMN MATCH (e.g. "Match ... 1. X 2. Y 3. Z 4. W [|] A. P B. Q C. R D. S")
    for (const [lName, lPats] of SERIES_DEFS) {
      const lHits = findSequentialMarkers(text, lPats, 0);
      if (!lHits || lHits.length < 2) continue;
      const searchAfter = lHits[lHits.length - 1].end;
      for (const [rName, rPats] of SERIES_DEFS) {
        if (rName === lName) continue;
        const rHits = findSequentialMarkers(text, rPats, searchAfter);
        if (!rHits || rHits.length < 2) continue;
        const intro = text.slice(0, lHits[0].start).trim();
        const isMatchHint = /\bmatch\b/i.test(intro) || text.slice(lHits[lHits.length - 1].end, rHits[0].start).includes("|");
        if (!isMatchHint && (lHits.length < 3 || rHits.length < 3)) continue;
        if (Math.abs(lHits.length - rHits.length) > 2) continue;

        const leftItems = extractSeqItems(text, lHits, rHits[0].start);
        const rStart = rHits[0].start;
        const [rTail, closing] = splitClosing(text.slice(rStart));
        const rHitsRel = rHits
          .filter((h) => (h.start - rStart) < rTail.length)
          .map((h) => ({ label: h.label, start: h.start - rStart, end: h.end - rStart }));
        const rightItems = extractSeqItems(rTail, rHitsRel, rTail.length);

        if (leftItems.length >= 2 && rightItems.length >= 2) {
          const n = Math.max(leftItems.length, rightItems.length);
          const pairs = [];
          for (let k = 0; k < n; k++) pairs.push([leftItems[k] || ["", ""], rightItems[k] || ["", ""]]);
          return renderTwoColumnHtml(intro, "COLUMN I", "COLUMN II", pairs, closing);
        }
      }
    }

    // 5) STANDALONE ROMAN OR NUMBERED STATEMENTS (I. ... II. ... III. ... OR 1. ... 2. ... 3. ...) -> Separate New Lines!
    for (const sName of ["Uroman", "num"]) {
      const pats = SERIES_DEFS.find((x) => x[0] === sName)[1];
      const hits = findSequentialMarkers(text, pats, 0);
      if (hits && hits.length >= 2) {
        const intro = text.slice(0, hits[0].start).trim();
        const start0 = hits[0].start;
        const [tail, closing] = splitClosing(text.slice(start0));
        const relHits = hits
          .filter((h) => (h.start - start0) < tail.length)
          .map((h) => ({ label: h.label, start: h.start - start0, end: h.end - start0 }));
        const items = extractSeqItems(tail, relHits, tail.length);
        if (items.length >= 2) {
          const rowsHtml = items.map(([lbl, body]) => `
            <div class="v36-num-row">
              <span class="v36-num-badge">${esc(lbl)}</span>
              <span class="v32-stmt-body">${formatInlineChemMath(body)}</span>
            </div>`).join("");
          return `
            <div class="v32-rich-q">
              ${intro ? `<div class="v32-q-intro">${formatInlineChemMath(intro)}</div>` : ""}
              ${rowsHtml}
              ${closing ? `<div class="v32-q-closing">${formatInlineChemMath(closing)}</div>` : ""}
            </div>`;
        }
      }
    }

    return null;
  }

  window.__ELISHA_FORMAT_QUESTION_HTML__ = formatQuestionToRichHtml;

  // ============================================================================
  // LIVE AUTO-ENHANCER ACROSS PRACTICE (v31), CBT MOCK TESTS (v21), REVIEW & NATIVE OVERLAY!
  // ============================================================================
  function enhanceQuestionElements(root) {
    if (!root) return;
    const candidates = root.querySelectorAll(
      ".v31-q-card > div, .v28-q-card > div, .cbt-q-text, .cbt-rev-q, #overlay-root .q-text, #overlay-root .question-text, #overlay-root .card > div, #view-root .qotd-q, #view-root .card > div"
    );
    candidates.forEach((el) => {
      if (el.dataset.v32Formatted === "1" || el.querySelector(".v32-rich-q, .v33-exp-wrap, button, input, table, img")) return;
      if (el.children.length > 0) return;
      const raw = (el.textContent || "").trim();
      if (raw.length < 24) return;
      // Fast pre-check covering Match, Column/List, Statement/Assertion/Reason, Roman I. & Numbered 1.
      if (!/statement\s*(?:[-\s]*(?:i|1)|[:\-])|assertion|reason\s*[:\-]|column\s*[-\s]*(?:i|1)|list\s*[-\s]*(?:i|1)|\bmatch\b|(?:^|[\s|;:])(?:\(1\)|1[.)]|I\.)\s+/i.test(raw)) return;
      const html = formatQuestionToRichHtml(raw);
      if (html) {
        el.dataset.v32Formatted = "1";
        el.innerHTML = html;
      }
    });
  }


  // ============================================================================
  // v33.0 LINE-BY-LINE STRUCTURED EXPLANATION FORMATTER (PRACTICE, REVIEW & CBT)
  // ============================================================================
  function splitCleanSentences(text) {
    const clean = String(text || "").replace(/[ \t]+/g, " ").trim();
    if (!clean) return [];
    const out = [];
    clean.split("\n").map((p) => p.trim()).filter(Boolean).forEach((para) => {
      const stepped = para.replace(/(?<!\n)\s+(?=[1-9]\.\s+[A-Z0-9Δ√(])/g, "\n");
      stepped.split("\n").map((x) => x.trim()).filter(Boolean).forEach((seg) => {
        if (seg.length <= 165) { out.push(seg); return; }
        const parts = seg.split(/(?<!\be\.g)(?<!\bi\.e)(?<!\bvs)(?<!\bDr)(?<!\bFig)(?<!\bEq)(?<!\d)(?<=[.!?])\s+(?=[A-Z0-9(•\-])/);
        parts.forEach((p) => { const t = p.trim(); if (t) out.push(t); });
      });
    });
    return out;
  }

  function parseIncorrectOptionsBlock(block) {
    const txt = String(block || "").trim();
    if (!txt) return [];
    const optRe = /(?:^|[\n\s])(?:[•●▪◦\-–\*❌✗✘]\s*)?(?:Option\s*\(?([A-D])\)?|\(([A-D])\)|([A-D])\))\s*[:\-]?\s+/gi;
    const hits = [];
    let m;
    while ((m = optRe.exec(txt)) !== null) {
      hits.push({ idx: m.index, end: optRe.lastIndex, letter: (m[1] || m[2] || m[3] || "").toUpperCase() });
    }
    if (hits.length) {
      const rows = [];
      hits.forEach((h, i) => {
        const end = i + 1 < hits.length ? hits[i + 1].idx : txt.length;
        const body = txt.slice(h.end, end).replace(/^[•●▪◦\-–\*❌✗✘\s]+/, "").replace(/[•●▪◦\s]+$/, "").trim();
        if (body) rows.push([`Option (${h.letter})`, body]);
      });
      if (rows.length) return rows;
    }
    return txt.replace(/(?<!\n)\s*[•●▪◦]\s+/g, "\n").split("\n").map((x) => x.replace(/^[•●▪◦\-–\*❌✗✘]+\s*/, "").trim()).filter(Boolean).map((ln) => ["", ln]);
  }

  function formatExplanationToRichHtml(rawText) {
    let text = String(rawText || "").trim();
    if (!text) return null;
    text = text.replace(/^Explanation\s*[:\-]\s*/i, "").trim();

    const hasMarkers = /why\s+(?:option|the\s+other|other\s+options|this\s+is)|remember\s*:|key\s*takeaway\s*:|•\s*option/i.test(text);
    if (!hasMarkers && text.length < 190) return null;

    let topicHeader = "";
    const firstNl = text.indexOf("\n");
    if (firstNl > 0 && firstNl < 75) {
      const fLn = text.slice(0, firstNl).trim();
      if ((fLn.includes("—") || fLn.includes(" - ")) && !/why\s+option|correct|remember|concept|solution/i.test(fLn)) {
        topicHeader = fLn;
        text = text.slice(firstNl + 1).trim();
      }
    }

    let remember = "";
    const mRem = text.match(/(?:^|\n|\s+)(?:📌|💡|🔑|⭐)?\s*(?:Remember|Key\s*Takeaway|Exam\s*Tip|Quick\s*Tip)\s*[:\-]\s*([\s\S]+)$/i);
    if (mRem && mRem.index > 12) {
      remember = mRem[1].trim();
      text = text.slice(0, mRem.index).trim();
    }

    let incItems = [];
    const mInc = text.match(/(?:^|\n|\s+)(?:❌|✗|✘|🚫)?\s*Why\s+(?:the\s+)?Other\s+Options?\s+(?:are|is)\s+(?:Incorrect|Wrong)\s*[:\-]?\s*([\s\S]+)$/i);
    if (mInc) {
      incItems = parseIncorrectOptionsBlock(mInc[1]);
      text = text.slice(0, mInc.index).trim();
    }

    let corHead = "Explanation";
    let corBody = text;
    const mCor = text.match(/(?:^|\n|\s+)(?:✅|✔|🟢)?\s*(Why\s+Option\s*\(?[A-D]\)?\s+is\s+Correct|Why\s+This\s+is\s+Correct|Correct\s+Explanation)\s*[:\-]\s*([\s\S]+)$/i);
    if (mCor) {
      const pre = text.slice(0, mCor.index).trim();
      if (pre && !topicHeader && pre.length < 75) topicHeader = pre;
      corHead = mCor[1].replace(/\s+/g, " ").replace(/Option\s*\(?([A-D])\)?/i, (_, l) => `Option (${l.toUpperCase()})`).trim();
      corBody = mCor[2].trim();
    }

    const corLines = splitCleanSentences(corBody);
    if (!corLines.length && !incItems.length && !remember) return null;

    return `
      <div class="v33-exp-wrap">
        ${topicHeader ? `<span class="v33-exp-topic">📚 ${formatInlineChemMath(topicHeader)}</span>` : ""}
        ${corLines.length ? `
          <div class="v33-exp-sec correct-sec">
            <div class="v33-exp-head">✅ ${esc(corHead)}</div>
            <div class="v33-exp-lines">
              ${corLines.map((ln) => `<span class="v33-exp-line">${formatInlineChemMath(ln)}</span>`).join("")}
            </div>
          </div>` : ""}
        ${incItems.length ? `
          <div class="v33-exp-sec incorrect-sec">
            <div class="v33-exp-head">❌ Why Other Options are Incorrect</div>
            <div class="v33-inc-list">
              ${incItems.map(([lbl, body]) => `
                <div class="v33-inc-row">
                  ${lbl ? `<span class="v33-opt-pill">${esc(lbl)}</span>` : ""}
                  <span class="v33-inc-body">${formatInlineChemMath(body)}</span>
                </div>`).join("")}
            </div>
          </div>` : ""}
        ${remember ? `
          <div class="v33-exp-sec remember-sec">
            <div class="v33-exp-head">📌 Remember</div>
            <div class="v33-exp-lines"><span class="v33-exp-line">${formatInlineChemMath(remember)}</span></div>
          </div>` : ""}
      </div>`;
  }

  window.__ELISHA_FORMAT_EXPLANATION_HTML__ = formatExplanationToRichHtml;

  function enhanceExplanationElements(root) {
    if (!root) return;
    const nodes = root.querySelectorAll(
      ".v31-exp-card, .v28-exp-card, .v26-exp-box, .cbt-rev-exp, .exp-box, .explanation-box, #overlay-root .card, #view-root .card"
    );
    nodes.forEach((box) => {
      if (box.dataset.v33ExpDone === "1" || box.querySelector(".v33-exp-wrap")) return;

      if (box.classList.contains("v31-exp-card") || box.classList.contains("v28-exp-card") || box.classList.contains("v26-exp-box")) {
        const innerExpDiv = Array.from(box.children).find((ch) => /explanation|why option/i.test(ch.textContent || ""));
        const target = innerExpDiv || box;
        if (target.dataset.v33ExpDone === "1") return;
        const html = formatExplanationToRichHtml(target.innerText || target.textContent || "");
        if (html) {
          target.dataset.v33ExpDone = "1";
          box.dataset.v33ExpDone = "1";
          target.innerHTML = html;
        }
        return;
      }

      const txt = (box.textContent || "").trim();
      if (!/why\s+option\s*\(?[A-D]\)?\s+is\s+correct|why\s+other\s+options?\s+are\s+incorrect/i.test(txt)) return;
      const leaf = Array.from(box.querySelectorAll("div, p")).find((el) => {
        if (el.querySelector("button, input, .v33-exp-wrap")) return false;
        const et = (el.textContent || "").trim();
        return /why\s+option\s*\(?[A-D]\)?\s+is\s+correct/i.test(et) && el.querySelectorAll("div").length <= 1;
      });
      const target = leaf || (!box.querySelector("button, input") ? box : null);
      if (!target || target.dataset.v33ExpDone === "1") return;
      const html = formatExplanationToRichHtml(target.innerText || target.textContent || "");
      if (html) {
        target.dataset.v33ExpDone = "1";
        target.innerHTML = html;
      }
    });
  }

  let rafQueued = false;
  function tick() {
    if (rafQueued) return;
    rafQueued = true;
    requestAnimationFrame(() => {
      rafQueued = false;
      const p1 = document.getElementById("v28-practice-portal");
      const p2 = document.getElementById("cbt-v21-portal");
      const p3 = document.getElementById("overlay-root");
      const p4 = document.getElementById("view-root");
      enhanceQuestionElements(p1); enhanceQuestionElements(p2); enhanceQuestionElements(p3); enhanceQuestionElements(p4);
      enhanceExplanationElements(p1); enhanceExplanationElements(p2); enhanceExplanationElements(p3); enhanceExplanationElements(p4);
    });
  }

  new MutationObserver(tick).observe(document.body, { childList: true, subtree: true });
  tick();
})();
