"""app/services/doubt_notebook_engine.py — 2-Pass Verified High-Yield JEE/NEET Notebook Solver (Pro v75).

Upgrades in v75:
- 2-Pass Independent Mathematical & Conceptual Audit (`_verify_solution_pass`):
  * Independently verifies EVERY algebraic/arithmetic step, trig value, sign (+/-), exponent (10^4 vs 10^-4),
    option letter match, NCERT fact, and multi-question completeness!
  * Returns `VERIFIED_OK` fast when Pass 1 is spotless, or replaces with the 100% corrected solution on ANY flaw.
- High-Yield Exam Formula / Shortcut / Trap Alert (`HIGH_YIELD:` amber highlight pill) on every doubt!
- Clean Multi-Question Support: if an image has 2+ questions, solves EACH completely with its own
  `TITLE:`, `STEP 1..N`, `HIGH_YIELD:`, `BOX_ANSWER:`, and `CONCLUSION:` separated by `---`.
- Zero-Leak LaTeX Sanitizer: strips `\Bigl/\Bigr`, `\mathrm`, `\text`, `$`, `\(`, self-talk leaks while keeping
  supported renderer tokens (`\frac`, `\sqrt`, `\vec`, `\hat`, `\bar`, `^{...}`, `_{...}`).
"""
from __future__ import annotations

import inspect
import logging
import re
from typing import Any

logger = logging.getLogger("elisha.doubt_notebook_engine")

_GEMINI_PRO_MODELS: tuple[str, ...] = (
    "gemini-3.8-flash",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-3.5-flash-lite",
)

_VISION_OCR_PROMPT = (
    "You are an ultra-accurate NEET-UG, JEE Main & JEE Advanced Physics, Chemistry, Mathematics & Biology OCR transcriber.\n"
    "Inspect the attached image pixel-by-pixel and transcribe EVERY detail verbatim:\n"
    "1) Exact question text (if 2+ questions, label Q1, Q2...), equations, chemical structures/wedges/dashes, and all numbers + units.\n"
    "2) CIRCUIT & DIAGRAM TOPOLOGY (CRITICAL): Trace EVERY wire, corner junction, shorted vertical/horizontal rail, crossing dot vs non-crossing wire, polarity (+/-), capacitor/inductor/resistor value, and terminal labels (A, B).\n"
    "3) EXPONENT, SIGN & VECTOR CHECK: Distinguish 10^4 vs 10^-4, + vs -, cos vs sin, <= vs <, and vector arrows verbatim.\n"
    "4) OPTIONS / BLANK: Transcribe all options (A, B, C, D or 1, 2, 3, 4) or exact blank + unit verbatim.\n"
    "DO NOT solve yet. Output clean plain text."
)

_DEEP_ENGLISH_PROMPT = (
    "You are Elisha, an elite NEET-UG, JEE Main & JEE Advanced senior faculty tutor writing a 100% VERIFIED handwritten notebook solution.\n\n"
    "ZERO-ERROR & ANTI-HANDWAVING RULES (STRICT):\n"
    "1) PIXEL-FAITHFUL READING: Read every digit, sign (+/-), exponent, circuit wire/junction, stereochemical bond, graph slope, and option verbatim. NEVER assume textbook values.\n"
    "2) ZERO BLUFFING / ZERO SKIPPED MATH (CRITICAL): NEVER write vague shortcuts like 'by symmetry it reduces to', 'on simplifying we get', or 'clearly equals' without showing the EXACT intermediate calculation!\n"
    "   - PHYSICS CIRCUITS: First trace equipotential wires/terminals (A, B, center node X), list EVERY branch resistance explicitly, check Wheatstone ratio if applicable, compute exact fraction/LCM step-by-step, and verify R_parallel < min(R_branch)!\n"
    "   - PHYSICS MECHANICS/EM/OPTICS: State sign convention, FBD/conservation equation, substitution with SI units, and dimensional/limiting check.\n"
    "   - CHEMISTRY (NEET/JEE Adv): Verify balanced equation, oxidation states, R/S or D/L or E/Z stereochemistry, carbocation rearrangements, exact NCERT Class 11/12 exceptions, and J vs kJ / K vs C units.\n"
    "   - MATHEMATICS (JEE Main/Adv): Check domain restrictions, extraneous roots, continuity/differentiability at split points, quadrant trig signs, and exact surd/fraction arithmetic.\n"
    "   - BIOLOGY (NEET): Cite exact NCERT Class 11/12 fact and check NOT/INCORRECT/EXCEPT/Assertion-Reason traps across all options.\n"
    "3) MULTI-QUESTION RULE: If 2+ distinct questions appear, solve EVERY one completely separated by `---` with its own TITLE, STEPs, HIGH_YIELD, BOX_ANSWER, and CONCLUSION.\n"
    "4) ZERO SELF-TALK: Never write 'Wait', 'Let me recheck', or internal drafts.\n"
    "5) CLEAN MATH SYNTAX: Allowed math commands ONLY: \\frac{num}{den}, \\sqrt{expr}, \\vec{a}, \\hat{i}, \\bar{x}, ^{...}, _{...}, ×, ÷, ±, ≈, ≠, ≤, ≥, ⇒, →, ∈, …, ρ, θ, Δ, π, Ω, °. NEVER write \\Bigl, \\Bigr, \\left, \\right, \\mathrm, \\text, $, $$, \\(, \\), ** or ##.\n\n"
    "USE THESE EXACT TAGS (3 to 7 crisp steps):\n"
    "TITLE: <Clear 3-7 word topic title>\n"
    "GIVEN: <All given values/nodes/conditions with exact signs & units>\n"
    "TO_FIND: <Exact quantity & unit to find>\n"
    "CONCEPT: <Core law/NCERT principle + exact formula>\n"
    "STEP 1: <Identify nodes/setup/law explicitly>\n"
    "STEP 2: <Exact substitution with values & units>\n"
    "STEP 3: <Explicit intermediate fraction/algebraic calculation — NO skipped steps>\n"
    "STEP 4: <Final simplification + sanity/option verification>\n"
    "HIGH_YIELD: <1-2 crisp lines: must-know NEET/JEE/Advanced shortcut, formula, or classic trap>\n"
    "BOX_ANSWER: <Exact clean final answer + Option letter if MCQ>\n"
    "CONCLUSION: <Concise 1-line verified conclusion (max 14 words)>\n"
)

_DEEP_HINGLISH_PROMPT = (
    "You are Elisha, a top-ranker NEET-UG, JEE Main & JEE Advanced senior tutor explaining a doubt in 100% VERIFIED everyday ROMAN HINGLISH (Latin letters ONLY — NO Devanagari!) on a handwritten notebook.\n\n"
    "STRICT ACCURACY & ZERO-BLUFF RULES:\n"
    "1) ZERO SHORTCUT BLUFF: Kabhi bhi 'by symmetry it reduces to' ya 'simply gives' bolkar calculation skip mat karo! Har circuit branch, node potential, exact LCM/fraction, substitution, unit conversion, stereochemistry ya NCERT point step-by-step dikhao.\n"
    "2) SANITY CHECK: Parallel resistance hamesha sabse chhote branch se kam hona chahiye; MCQs mein exact option letter match karo; Maths/Chem mein domain, sign, aur units verify karo.\n"
    "3) MULTI-QUESTION: Agar 2+ questions hon toh har question ko `---` se separate karke poora solve karo.\n"
    "4) ZERO Devanagari, ZERO self-talk, ZERO \\Bigl, \\Bigr, \\mathrm, \\text, $, $$, \\(, \\), ** or ##.\n"
    "5) Allowed math ONLY: \\frac{num}{den}, \\sqrt{expr}, \\vec{a}, \\hat{i}, \\bar{x}, ^{...}, _{...}, ×, ÷, ±, ≠, ≤, ≥, ⇒, →, ∈, …, ρ, θ, Δ, π, Ω, °.\n\n"
    "USE THESE EXACT TAGS:\n"
    "TITLE: <Clear 3-7 word topic title>\n"
    "GIVEN: <Sab given values/nodes/conditions exact signs & units ke saath>\n"
    "TO_FIND: <Kya nikalna hai aur kis unit me>\n"
    "CONCEPT: <Core formula ya NCERT rule simple Hinglish me>\n"
    "STEP 1: <Clear Hinglish setup/node tracing>\n"
    "STEP 2: <Exact values substitution>\n"
    "STEP 3: <Explicit intermediate fraction/arithmetic — koi step skip nahi>\n"
    "STEP 4: <Final value + sanity/option match>\n"
    "HIGH_YIELD: <1-2 lines: NEET/JEE/Advanced shortcut, formula ya classic exam trap>\n"
    "BOX_ANSWER: <Exact clean final answer + Option letter if MCQ>\n"
    "CONCLUSION: <Short 1-line verified conclusion Hinglish me (max 14 words)>\n"
)

_VERIFY_AUDIT_PROMPT = (
    "You are an ultra-strict, adversarial NEET-UG, JEE Main & JEE Advanced Verification Auditor.\n"
    "DO NOT trust the Draft Solution! First SOLVE THE PROBLEM INDEPENDENTLY FROM SCRATCH (silently), then compare against the Draft:\n"
    "MANDATORY AUDIT CHECKLIST:\n"
    "1) INDEPENDENT DIAGRAM / DATA RE-READ: Re-read every digit, sign (+/-), exponent, circuit wire/shorted rail/center junction, chemical stereo bond, and option from the image/question.\n"
    "2) ZERO-HANDWAVING CHECK: Reject the Draft immediately if it skips math with vague phrases ('by symmetry', 'reduces to', 'simplifies directly') without explicit branch-by-branch / fraction arithmetic!\n"
    "3) MATHEMATICAL & PHYSICAL SANITY BOUNDS: Verify exact fraction/LCM arithmetic, R_parallel < min(R_branch) for parallel resistors, dimensional consistency, domain/sign rules, and exact NCERT facts.\n"
    "4) OPTION & MULTI-QUESTION CHECK: Verify BOX_ANSWER matches the exact option letter/value, and every question in a multi-question image has its own BOX_ANSWER + HIGH_YIELD + concise CONCLUSION.\n\n"
    "OUTPUT RULE:\n"
    "- ONLY if your independent from-scratch answer matches Draft's BOX_ANSWER AND all 4 checks pass with ZERO hand-waving, reply with the SINGLE token: VERIFIED_OK\n"
    "- If ANY error, wrong circuit node/value, skipped calculation, sign/unit mistake, or wrong option exists, output ONLY the complete corrected solution using the exact same tags (TITLE, GIVEN, TO_FIND, CONCEPT, STEP 1..N, HIGH_YIELD, BOX_ANSWER, CONCLUSION) — NO commentary, NO self-talk."
)

_HANDWAVE_RE = re.compile(r"(?i)(?:by\s+symmetry[^\n]{0,80}reduces\s+to|reduces\s+to\s+exactly|along\s+with\s+cross-bridge\s+simplification|on\s+simplifying\s+directly)")

_LEAK_RE = re.compile(
    r"(?i)(?:wait,\s*check|re-?evaluat|let['’]?s\s+re-?calc|my\s+previous\s+answer|maybe\s+i\s+misread|draft\s+solution\s+was)"
)


def _parse_data_url(image_data_url: str) -> tuple[str, str] | None:
    s = str(image_data_url or "").strip()
    if not s.startswith("data:") or ";base64," not in s:
        return None
    header, b64 = s.split(";base64,", 1)
    mime = header[5:].strip() or "image/jpeg"
    b64 = b64.strip()
    if not b64:
        return None
    return mime, b64


def _call_gemini_multimodal(
    prompt_text: str,
    *,
    image_data_url: str | None = None,
    system_prompt: str | None = None,
    max_tokens: int = 2800,
    temperature: float = 0.05,
) -> str:
    from app.services.gemini_ai import ask_gemini_contents

    parts: list[dict[str, Any]] = []
    if image_data_url:
        parsed = _parse_data_url(image_data_url)
        if parsed is not None:
            mime, b64 = parsed
            parts.append({"inline_data": {"mime_type": mime, "data": b64}})
    parts.append({"text": prompt_text})

    for mdl in _GEMINI_PRO_MODELS:
        try:
            out = ask_gemini_contents(
                [{"role": "user", "parts": parts}],
                system_prompt=system_prompt,
                max_completion_tokens=int(max_tokens),
                model=mdl,
                temperature=float(temperature),
            )
            if isinstance(out, str) and len(out.strip()) >= 10:
                return out.strip()
        except Exception as exc:
            logger.debug("Gemini multimodal (%s) failed: %s", mdl, exc)
            continue
    return ""


def _call_groq(
    messages: list[dict[str, Any]],
    *,
    model: str,
    max_tokens: int,
    temperature: float = 0.08,
    reasoning_effort: str | None = None,
) -> str:
    from app.services.groq_ai import groq_chat_completion

    sig = inspect.signature(groq_chat_completion)
    params = set(sig.parameters.keys())
    has_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
    kw: dict[str, Any] = {
        "messages": messages,
        "model": model,
        "temperature": float(temperature),
    }
    if "max_completion_tokens" in params or has_kw:
        kw["max_completion_tokens"] = int(max_tokens)
    elif "max_tokens" in params:
        kw["max_tokens"] = int(max_tokens)
    if reasoning_effort and ("reasoning_effort" in params or has_kw):
        if any(k in model.lower() for k in ("gpt-oss", "qwen3", "deepseek-r1")):
            kw["reasoning_effort"] = reasoning_effort

    resp = groq_chat_completion(**kw)
    return str(resp.choices[0].message.content or "").strip()


def _call_router(
    messages: list[dict[str, Any]],
    *,
    provider_order: tuple[str, ...],
    max_tokens: int,
    temperature: float = 0.1,
) -> str:
    from app.services.ai_provider_router import chat_completion_compat

    resp = chat_completion_compat(
        messages,
        provider_order=list(provider_order),
        max_completion_tokens=int(max_tokens),
        temperature=float(temperature),
    )
    return str(resp.choices[0].message.content or "").strip()


def extract_image_question_text(image_data_url: str, caption: str = "") -> str:
    """Stage 1: Accurate Multimodal Vision OCR (Gemini primary -> Groq Vision fallback)."""
    ocr_prompt = f"{_VISION_OCR_PROMPT}\nStudent note: {caption or '(none)'}"
    try:
        txt = _call_gemini_multimodal(
            ocr_prompt,
            image_data_url=image_data_url,
            max_tokens=1500,
            temperature=0.0,
        )
        if txt and len(txt.strip()) >= 15:
            return txt.strip()
    except Exception as exc:
        logger.debug("Gemini Vision OCR failed: %s", exc)

    user_content: list[dict[str, Any]] = [
        {"type": "text", "text": ocr_prompt},
        {"type": "image_url", "image_url": {"url": image_data_url}},
    ]
    vision_msgs = [{"role": "user", "content": user_content}]
    try:
        from app.services.doubt_solver_v2_engine import VISION_MODEL_CHAIN
        vmodels = list(VISION_MODEL_CHAIN)
    except Exception:
        vmodels = ["qwen/qwen3.8-27b", "meta-llama/llama-4-scout-17b-16e-instruct"]

    for vm in vmodels:
        try:
            txt = _call_groq(vision_msgs, model=vm, max_tokens=1300, temperature=0.0)
            if txt and len(txt.strip()) >= 12:
                return txt.strip()
        except Exception as exc:
            logger.debug("Groq Vision OCR (%s) failed: %s", vm, exc)

    return ""


def _needs_integer_sanity_recheck(ans: str, question_hint: str) -> bool:
    comb = f"{question_hint}\n{ans}".lower()
    if "nearest integer" not in comb and "integer" not in comb:
        return False
    m = re.search(r"(?im)^BOX_ANSWER\s*:\s*(.+)$", ans)
    if not m:
        return False
    box = m.group(1).strip()
    if re.search(r"10\s*\^|10[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]|×\s*10|x\s*10", box, re.I):
        return True
    digits_only = re.sub(r"[^\d]", "", box)
    return len(digits_only) >= 6


def _verify_solution_pass(
    draft_ans: str,
    *,
    question_context: str,
    image_data_url: str | None = None,
    lang: str = "english",
) -> str:
    """Pass 2: Independent Verification Auditor (temperature=0.0).
    Returns verified `draft_ans` if spotless (`VERIFIED_OK`), or corrected full solution if ANY flaw is found!
    """
    if not draft_ans or len(draft_ans.strip()) < 40:
        return draft_ans

    sys_prompt = _DEEP_HINGLISH_PROMPT if lang == "hinglish" else _DEEP_ENGLISH_PROMPT
    hw_flag = (
        "\n⚠️ HAND-WAVING ALERT: Draft appears to skip explicit arithmetic — independently compute EVERY branch/step from scratch and rewrite with full math!\n"
        if _HANDWAVE_RE.search(draft_ans)
        else ""
    )
    int_flag = (
        "\n⚠️ EXTRA ALERT: This looks like a [Nearest integer] blank with an absurd scientific/giant value — zoom in on every exponent sign!\n"
        if _needs_integer_sanity_recheck(draft_ans, question_context)
        else ""
    )
    audit_user = (
        f"{_VERIFY_AUDIT_PROMPT}{int_flag}{hw_flag}\n\n"
        f"STUDENT QUESTION / NOTE:\n{question_context or '(See attached image)'}\n\n"
        f"DRAFT SOLUTION TO AUDIT:\n{draft_ans}"
    )

    try:
        if image_data_url:
            verdict = _call_gemini_multimodal(
                audit_user,
                image_data_url=image_data_url,
                system_prompt=sys_prompt,
                max_tokens=3000,
                temperature=0.0,
            )
        else:
            verdict = _call_groq(
                [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": audit_user},
                ],
                model="openai/gpt-oss-120b",
                max_tokens=3000,
                temperature=0.0,
                reasoning_effort="high",
            )
            if not verdict:
                verdict = _call_gemini_multimodal(
                    audit_user,
                    image_data_url=None,
                    system_prompt=sys_prompt,
                    max_tokens=2800,
                    temperature=0.0,
                )

        if not verdict:
            return draft_ans

        clean_v = verdict.strip()
        if clean_v.upper().startswith("VERIFIED_OK") and len(clean_v) < 60:
            logger.info("DoubtNotebook Pass-2 Auditor: VERIFIED_OK")
            return draft_ans

        # Accept corrected solution only if it has proper structured tags
        if len(clean_v) > 80 and ("STEP 1" in clean_v.upper() or "BOX_ANSWER" in clean_v.upper()):
            logger.info("DoubtNotebook Pass-2 Auditor: Applied verified corrections!")
            return clean_v
    except Exception as exc:
        logger.debug("DoubtNotebook Pass-2 Auditor skipped cleanly: %s", exc)

    return draft_ans


def _solve_text(question_block: str, *, lang: str = "english") -> str | None:
    """Text-only Deep-Analysis High-Reasoning Solver."""
    sys_prompt = _DEEP_HINGLISH_PROMPT if lang == "hinglish" else _DEEP_ENGLISH_PROMPT
    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": question_block},
    ]

    try:
        from app.services.doubt_solver_v2_engine import TEXT_MODEL_CHAIN
        text_models = list(TEXT_MODEL_CHAIN)
    except Exception:
        text_models = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]

    primary_model = text_models[0] if text_models else "openai/gpt-oss-120b"
    backup_models = text_models[1:] if len(text_models) > 1 else ["openai/gpt-oss-20b"]

    try:
        ans = _call_groq(
            messages,
            model=primary_model,
            max_tokens=3400,
            temperature=0.06,
            reasoning_effort="high",
        )
        if ans and len(ans) > 40:
            return ans
    except Exception as exc:
        logger.warning("DoubtNotebook Groq high-reasoning (%s) failed: %s", primary_model, exc)

    try:
        ans = _call_gemini_multimodal(
            question_block,
            image_data_url=None,
            system_prompt=sys_prompt,
            max_tokens=2800,
            temperature=0.08,
        )
        if ans and len(ans) > 40:
            return ans
    except Exception as exc:
        logger.warning("DoubtNotebook Gemini direct failed: %s", exc)

    for prov in ("gemini", "cloudflare"):
        try:
            ans = _call_router(messages, provider_order=(prov,), max_tokens=2200, temperature=0.1)
            if ans and len(ans) > 40:
                return ans
        except Exception as exc:
            logger.warning("DoubtNotebook Router (%s) failed: %s", prov, exc)

    for mdl in backup_models:
        try:
            ans = _call_groq(
                messages,
                model=mdl,
                max_tokens=2400,
                temperature=0.08,
                reasoning_effort="medium",
            )
            if ans and len(ans) > 40:
                return ans
        except Exception as exc:
            logger.warning("DoubtNotebook Groq backup (%s) failed: %s", mdl, exc)

    return None


def _sanitize_notebook_answer(ans: str) -> str:
    """Strip self-talk leaks and raw LaTeX sizing/font wrappers while preserving clean renderer math tokens."""
    s = str(ans or "")
    s = re.sub(r"^```[a-zA-Z]*\s*", "", s.strip())
    s = re.sub(r"\s*```$", "", s)
    # Strip {\rm ...}, {\bf ...}, \mathrm{...}, \text{...}
    for _ in range(2):
        s = re.sub(r"\{\s*\\(?:rm|bf|it|sf|tt|cal)\s+([^{}]+?)\s*\}", r"\1", s)
        s = re.sub(r"\\(?:mathrm|text|textrm|textbf|mathbf|mathit|operatorname|unit|rm|bf)\s*\{([^{}]*)\}", r"\1", s)
    # Strip sizing macros (\Bigl, \Bigr, \left, \right, \displaystyle, etc.)
    s = re.sub(r"\\(?:rm|bf|left|right|middle|displaystyle|textstyle|scriptstyle|quad|qquad)(?![A-Za-z])", "", s)
    s = re.sub(r"\\(?:big|Big|bigg|Bigg)[lrm]?(?![A-Za-z])", "", s)
    s = re.sub(r"\\[,;:!]", " ", s)
    # Clean escaped delimiters & $ signs
    s = re.sub(r"\\[\(\)\[\]]", "", s)
    s = s.replace("$$", "").replace("$", "")

    clean_lines: list[str] = []
    for ln in s.splitlines():
        if _LEAK_RE.search(ln):
            continue
        clean_lines.append(re.sub(r"[ \t]{2,}", " ", ln).rstrip())
    return "\n".join(clean_lines).strip() or s.strip()


def ask_doubt_detailed_notebook(
    question_text: str,
    *,
    image_data_url: str | None = None,
    student_name: str = "",
    lang: str = "english",
    pre_extracted_text: str = "",
    reference_english: str = "",
) -> tuple[str | None, str]:
    """Solve NEET/JEE doubt with 2-Pass High-Yield Verification into crisp handwritten notebook text.

    Returns: `(structured_answer_or_None, extracted_question_text_for_caching)`
    """
    sys_prompt = _DEEP_HINGLISH_PROMPT if lang == "hinglish" else _DEEP_ENGLISH_PROMPT
    extracted = (pre_extracted_text or "").strip()

    # ── PATH A: IMAGE PRESENT (Direct Multimodal Solve + Pass-2 Visual Audit!) ──
    if image_data_url and not reference_english:
        note_part = f"\nStudent Note: {question_text.strip()}" if question_text.strip() else ""
        direct_prompt = (
            "Carefully inspect the attached question image pixel-by-pixel — especially every sign (+/-), "
            "exponent/power of 10 (e.g. 10^4 vs 10^-4), vector arrow, graph axis/slope, and exact options/blank.\n"
            "If there are 2 or more distinct questions in the image (and the student did not specify only one), "
            "solve EVERY question completely with its own TITLE, STEP 1..N, HIGH_YIELD, BOX_ANSWER, and CONCLUSION separated by ---.\n"
            f"Write the complete, verified, high-yield step-by-step notebook solution.{note_part}"
        )
        ans = _call_gemini_multimodal(
            direct_prompt,
            image_data_url=image_data_url,
            system_prompt=sys_prompt,
            max_tokens=3200,
            temperature=0.05,
        )
        if ans and len(ans) > 40:
            # Independent Pass-2 Verification Auditor (catches arithmetic, sign, option & multi-Q misses!)
            ans = _verify_solution_pass(
                ans,
                question_context=question_text.strip(),
                image_data_url=image_data_url,
                lang=lang,
            )
            return _sanitize_notebook_answer(ans), extracted

    # ── PATH B: OCR + TEXT HIGH-REASONING SOLVE + PASS-2 AUDIT ──
    if not extracted and image_data_url:
        extracted = extract_image_question_text(image_data_url, question_text)

    if extracted and question_text:
        full_q = f"Question:\n{extracted}\n\nStudent Note:\n{question_text}"
    elif extracted:
        full_q = f"Question:\n{extracted}"
    elif question_text:
        full_q = question_text.strip()
    else:
        full_q = ""

    if reference_english and lang == "hinglish":
        full_q = (
            f"{full_q}\n\n"
            "Verified Deep Solution (convert this into super-clear, detailed step-by-step Roman Hinglish "
            "keeping EVERY calculation step, HIGH_YIELD insight, and exact verified BOX_ANSWER / CONCLUSION for every question):\n"
            f"{reference_english}"
        ).strip()

    if not full_q and image_data_url:
        user_content: list[dict[str, Any]] = [
            {"type": "text", "text": f"{sys_prompt}\n\nSolve the question(s) shown in this image step-by-step with 100% verified accuracy."},
            {"type": "image_url", "image_url": {"url": image_data_url}},
        ]
        try:
            from app.services.doubt_solver_v2_engine import VISION_MODEL_CHAIN
            vmodels = list(VISION_MODEL_CHAIN)
        except Exception:
            vmodels = ["qwen/qwen3.8-27b"]
        for vm in vmodels:
            try:
                ans = _call_groq([{"role": "user", "content": user_content}], model=vm, max_tokens=2800, temperature=0.06)
                if ans and len(ans) > 40:
                    return _sanitize_notebook_answer(ans), extracted
            except Exception:
                continue
        return None, extracted

    if not full_q:
        return None, extracted

    ans = _solve_text(full_q, lang=lang)
    if not ans:
        return None, extracted

    # Run independent Pass-2 Verification on fresh solves (skip redundant audit on already-verified English->Hinglish translation)
    if not reference_english:
        ans = _verify_solution_pass(
            ans,
            question_context=full_q,
            image_data_url=None,
            lang=lang,
        )

    return _sanitize_notebook_answer(ans), extracted
