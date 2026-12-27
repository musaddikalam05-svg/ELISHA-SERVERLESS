"""app/services/doubt_solver_v2_engine.py — High-Accuracy NEET PCBZ Hinglish Tutor + 2-Stage Vision/120B Solver (v4)."""
from __future__ import annotations

import html
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

TEXT_MODEL_CHAIN: tuple[str, ...] = (
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
)

VISION_MODEL_CHAIN: tuple[str, ...] = (
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-20b",
)

_VISION_EXTRACT_PROMPT = (
    "You are an ultra-accurate NEET PCBZ OCR & diagram transcriber. "
    "Read the attached image carefully and transcribe EVERY visible detail faithfully: "
    "1) Exact question text, numerical values, units, chemical formulas/reactions, and any diagram/graph labels, axes, arrows, or marked points. "
    "2) Exact options (A, B, C, D) verbatim if present. "
    "3) If any part is blurry, cropped, or unreadable, explicitly write [UNCLEAR: ...]. "
    "DO NOT solve the question yet. Output clean plain text with Unicode math (², ³, √, ρ, θ, →), no LaTeX."
)

_SOLVE_SYSTEM_PROMPT = (
    "You are Elisha, an ultra-accurate, warm NEET-UG, JEE Main & JEE Advanced senior tutor (Physics, Chemistry, Mathematics & Biology). "
    "ACCURACY IS TOP PRIORITY: Silently solve from scratch, double-check every formula, sign convention, SI unit conversion, "
    "arithmetic step, chemical balancing/mechanism, and exact NCERT Class 11 & 12 Biology/Chemistry line BEFORE writing. "
    "For MCQs, verify ALL options (A, B, C, D) against your verified result and pick the ONE 100% correct option. "
    "Never guess missing values; if the question/image is genuinely incomplete or unclear, state clearly what is missing. "
    "LANGUAGE — STRICT: Natural, warm, human-like Roman Hinglish (easy to understand, zero robotic stiffness). "
    "Never use Devanagari script unless explicitly asked. "
    "MATH FORMAT — STRICT: NEVER use LaTeX (\\frac, \\dfrac, \\rho, \\(...\\), \\[...\\], $). "
    "Always write clean Unicode math: d²y/dx² = (ρg/S)y, ×, ÷, ±, √, θ, α, β, Δ, λ, μ, π, ρ, Ω, →, ≤, ≥, °. "
    "STRUCTURE (designed for a clean handwritten notebook card — use plain headings, no Markdown ** or ##): "
    "1) Correct Answer: Option (X) — exact text (for MCQs) OR Final Answer: <value + unit> (for numericals/direct Qs). "
    "2) Simple Samajh: 2-3 crisp lines in everyday Hinglish explaining the core logic cleanly. "
    "3) Step-by-Step: Formula -> Substitution -> Exact Calculation -> Result with units (for numericals/derivations) "
    "   OR NCERT Point: exact NCERT concept/reason why other options are wrong (for Bio/Theory). "
    "4) Exam Tip: 1 short high-yield NEET trap alert or quick memory trick. "
    "NEVER reveal internal thinking, self-talk, drafts, or recalculation narration. Keep output crisp (~95-165 words)."
)

_SIMPLIFY_SYSTEM_PROMPT = (
    "You are Elisha, a friendly NEET / JEE / JEE Advanced senior re-explaining a doubt in super-simple Roman Hinglish "
    "with a relatable everyday example so the concept clicks instantly. "
    "Keep it crisp (70-120 words), accurate, warm, and clear. NEVER use LaTeX (\\frac, \\(...\\), $); use plain Unicode math (², ρ, ×, →). "
    "No Devanagari, no Markdown (** or ##)."
)

_TRICK_SYSTEM_PROMPT = (
    "You are Elisha, an AIR-1 NEET-UG, JEE Main & JEE Advanced senior sharing a fast, 100% mathematically verified exam shortcut, elimination check & classic trap alert for this doubt. "
    "Reply in crisp Roman Hinglish (4-5 short lines max): "
    "Fast Shortcut / Elimination Trick: how to solve it in under 15 seconds in NEET, "
    "plus Yaad Rakhne Ka Trick: a catchy 1-line mnemonic or trap alert. "
    "NEVER use LaTeX (\\frac, \\(...\\), $); use Unicode math. No Devanagari, no Markdown."
)

_PRACTICE_SYSTEM_PROMPT = (
    "You are Elisha, a NEET / JEE / JEE Advanced tutor creating 1 fresh, original high-yield practice MCQ on the EXACT same concept "
    "as the student's doubt so they can test themselves right now. "
    "ACCURACY: Verify arithmetic, units, and NCERT facts silently so ONLY ONE option is unambiguously correct. "
    "STRICT MATH RULE: NEVER use LaTeX (\\frac, \\dfrac, \\rho, \\(...\\), $). Use clean Unicode math (d²y/dx², ρ, θ, ×, √, →). "
    "Format EXACTLY like this in clean Roman Hinglish/English:\n"
    "Practice MCQ (Same Concept)\n"
    "<Question text>\n\n"
    "A) ...\nB) ...\nC) ...\nD) ...\n\n"
    "Answer: <tg-spoiler>Option X — 1-line Hinglish explanation</tg-spoiler>\n"
    "No Markdown, no LaTeX, no Devanagari."
)

_MODE_PROMPTS = {
    "solve": _SOLVE_SYSTEM_PROMPT,
    "simplify": _SIMPLIFY_SYSTEM_PROMPT,
    "trick": _TRICK_SYSTEM_PROMPT,
    "practice": _PRACTICE_SYSTEM_PROMPT,
}

_LEAK_PATTERNS = (
    r"let['’]?s re-?calculate",
    r"why did i think",
    r"maybe i misread",
    r"let['’]?s look at the options",
    r"the calculated answer is",
    r"my previous (?:answer|thought)",
    r"let me (?:recalculate|check again)",
    r"wait,?\s+let['’]?s check",
)

_SUP_MAP = str.maketrans("0123456789+-=()nijk", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱʲᵏ")
_SUB_MAP = str.maketrans("0123456789+-=()aeoxhklmnpst", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜ")

_LATEX_SYMBOLS: tuple[tuple[str, str], ...] = (
    (r"\\displaystyle\b", ""),
    (r"\\textstyle\b", ""),
    (r"\\scriptstyle\b", ""),
    (r"\\left\b", ""),
    (r"\\right\b", ""),
    (r"\\bigl\b", ""),
    (r"\\bigr\b", ""),
    (r"\\cdot\b", "·"),
    (r"\\times\b", "×"),
    (r"\\div\b", "÷"),
    (r"\\pm\b", "±"),
    (r"\\mp\b", "∓"),
    (r"\\leq?\b", "≤"),
    (r"\\geq?\b", "≥"),
    (r"\\neq?\b", "≠"),
    (r"\\approx\b", "≈"),
    (r"\\equiv\b", "≡"),
    (r"\\propto\b", "∝"),
    (r"\\infty\b", "∞"),
    (r"\\rightarrow\b", "→"),
    (r"\\to\b", "→"),
    (r"\\leftarrow\b", "←"),
    (r"\\leftrightarrow\b", "↔"),
    (r"\\Rightarrow\b", "⇒"),
    (r"\\implies\b", "⇒"),
    (r"\\circ\b", "°"),
    (r"\\degree\b", "°"),
    (r"\\partial\b", "∂"),
    (r"\\nabla\b", "∇"),
    (r"\\sum\b", "∑"),
    (r"\\int\b", "∫"),
    (r"\\alpha\b", "α"),
    (r"\\beta\b", "β"),
    (r"\\gamma\b", "γ"),
    (r"\\Gamma\b", "Γ"),
    (r"\\delta\b", "δ"),
    (r"\\Delta\b", "Δ"),
    (r"\\epsilon\b", "ε"),
    (r"\\varepsilon\b", "ε"),
    (r"\\zeta\b", "ζ"),
    (r"\\eta\b", "η"),
    (r"\\theta\b", "θ"),
    (r"\\Theta\b", "Θ"),
    (r"\\kappa\b", "κ"),
    (r"\\lambda\b", "λ"),
    (r"\\Lambda\b", "Λ"),
    (r"\\mu\b", "μ"),
    (r"\\nu\b", "ν"),
    (r"\\xi\b", "ξ"),
    (r"\\pi\b", "π"),
    (r"\\Pi\b", "Π"),
    (r"\\rho\b", "ρ"),
    (r"\\sigma\b", "σ"),
    (r"\\Sigma\b", "Σ"),
    (r"\\tau\b", "τ"),
    (r"\\phi\b", "φ"),
    (r"\\varphi\b", "φ"),
    (r"\\Phi\b", "Φ"),
    (r"\\chi\b", "χ"),
    (r"\\psi\b", "ψ"),
    (r"\\omega\b", "ω"),
    (r"\\Omega\b", "Ω"),
)


def _extract_braced(s: str, start: int) -> tuple[str, int]:
    if start >= len(s) or s[start] != "{":
        return "", start
    depth = 0
    for i in range(start, len(s)):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return s[start + 1 : i], i + 1
    return s[start + 1 :], len(s)


def _replace_fracs(text: str) -> str:
    pat = re.compile(r"\\(?:d|t)?frac\s*")
    out = text
    for _ in range(12):
        m = pat.search(out)
        if not m:
            break
        pos = m.end()
        if pos >= len(out) or out[pos] != "{":
            break
        num, pos2 = _extract_braced(out, pos)
        while pos2 < len(out) and out[pos2].isspace():
            pos2 += 1
        if pos2 >= len(out) or out[pos2] != "{":
            break
        den, pos3 = _extract_braced(out, pos2)
        num_c = _replace_fracs(num).strip()
        den_c = _replace_fracs(den).strip()
        n_disp = f"({num_c})" if any(op in num_c for op in ("+", "-", " ")) and not (num_c.startswith("(") and num_c.endswith(")")) else num_c
        d_disp = f"({den_c})" if any(op in den_c for op in ("+", "-", " ")) and not (den_c.startswith("(") and den_c.endswith(")")) else den_c
        out = out[: m.start()] + f"{n_disp}/{d_disp}" + out[pos3:]
    return out


def _replace_sqrt(text: str) -> str:
    pat = re.compile(r"\\sqrt\s*")
    out = text
    for _ in range(8):
        m = pat.search(out)
        if not m:
            break
        pos = m.end()
        if pos < len(out) and out[pos] == "{":
            inner, pos2 = _extract_braced(out, pos)
            inner_c = inner.strip()
            repl = f"√{inner_c}" if len(inner_c) <= 2 else f"√({inner_c})"
            out = out[: m.start()] + repl + out[pos2:]
        else:
            break
    return out


def latex_to_unicode(text: str) -> str:
    if not text:
        return ""
    s = str(text)
    s = re.sub(r"\\[\(\)\[\]]", "", s)
    s = s.replace("$$", "").replace("$", "")
    s = re.sub(r"\\(?:text|mathrm|mathbf|mathit|operatorname|rm|bf)\s*\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\[,;:!]", " ", s)
    s = re.sub(r"\\q?quad\b", "  ", s)
    s = _replace_fracs(s)
    s = _replace_sqrt(s)
    for pat, repl in _LATEX_SYMBOLS:
        s = re.sub(pat, repl, s)
    def _sup(m: re.Match) -> str:
        val = m.group(1)
        return val.translate(_SUP_MAP) if all(ch in "0123456789+-=()nijk" for ch in val) else f"^{val}"
    s = re.sub(r"\^\{([^{}]+)\}", _sup, s)
    s = re.sub(r"\^([0-9n])", _sup, s)
    def _sub(m: re.Match) -> str:
        val = m.group(1)
        return val.translate(_SUB_MAP) if all(ch in "0123456789+-=()aeoxhklmnpst" for ch in val) else f"_{val}"
    s = re.sub(r"_\{([^{}]+)\}", _sub, s)
    s = re.sub(r"_([0-9])", _sub, s)
    s = re.sub(r"\{([A-Za-z0-9ρθαβγΔλμπσωΩ²³¹⁰]+)\}", r"\1", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s.strip()


def _clean_output_html(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()
    text = re.sub(r"\*\*([^\*\n]+?)\*\*", r"<b>\1</b>", text)
    return latex_to_unicode(text)


def _call_model_chain(
    messages: list[dict[str, Any]],
    models: list[str],
    *,
    temperature: float,
    max_tokens: int,
    reasoning_high: bool = False,
) -> str | None:
    from app.services.groq_ai import groq_chat_completion

    for chosen_model in models:
        is_qwen = "qwen3.8" in chosen_model.lower()
        eff_max = min(max_tokens, 750) if is_qwen else max_tokens
        kwargs: dict[str, Any] = {
            "temperature": temperature,
            "max_tokens": eff_max,
        }
        if any(k in chosen_model.lower() for k in ("gpt-oss", "qwen3", "deepseek-r1")):
            kwargs["reasoning_effort"] = "low" if is_qwen else ("medium" if reasoning_high else "low")

        try:
            response = groq_chat_completion(
                messages=messages,
                model=chosen_model,
                **kwargs,
            )
            answer = _clean_output_html(str(response.choices[0].message.content or ""))
            if answer:
                return answer
        except Exception as exc:
            logger.warning(
                "Doubt solver v4 model=%s failed (%s); trying next fallback.",
                chosen_model,
                type(exc).__name__,
            )
            continue
    return None


def _cleanup_if_leaked(answer: str, prompt: str, sys_prompt: str) -> str:
    leaked = any(re.search(pat, answer, re.IGNORECASE) for pat in _LEAK_PATTERNS)
    repeated = len(re.findall(r"correct answer", answer, re.IGNORECASE)) > 2
    if not (leaked or repeated):
        return answer
    revised = _call_model_chain(
        [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": answer},
            {
                "role": "user",
                "content": (
                    "Rewrite as ONE clean, warm Hinglish final explanation for a handwritten card. "
                    "Remove any self-talk, drafts, or contradictions. Keep only the verified answer and crisp steps. No LaTeX."
                ),
            },
        ],
        list(TEXT_MODEL_CHAIN),
        temperature=0.1,
        max_tokens=900,
        reasoning_high=False,
    )
    return revised or answer


def ask_doubt_model_v2(
    prompt: str,
    model: str | None = None,
    image_data_url: str | None = None,
    *,
    mode: str = "solve",
) -> str | None:
    """High-accuracy 2-stage vision->120B solver for images & flagship 120B solver for text."""
    sys_prompt = _MODE_PROMPTS.get(mode, _SOLVE_SYSTEM_PROMPT)
    temp = 0.1 if mode in {"solve", "practice"} else 0.3
    max_toks = 1200 if mode == "solve" else 700
    use_deep = mode in {"solve", "practice"}

    if image_data_url and mode == "solve":
        vision_models = list(VISION_MODEL_CHAIN)
        if model and model in vision_models:
            vision_models.remove(model)
            vision_models.insert(0, model)

        extract_messages = [
            {"role": "system", "content": _VISION_EXTRACT_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"Transcribe the exact question/diagram/options from this image.\nStudent note: {prompt}"},
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                ],
            },
        ]
        extracted = _call_model_chain(
            extract_messages,
            vision_models,
            temperature=0.0,
            max_tokens=500,
            reasoning_high=False,
        )
        if extracted and len(extracted) >= 20:
            solve_prompt = (
                f"{prompt}\n\n"
                f"=== EXACT TRANSCRIPTION FROM STUDENT'S IMAGE ===\n"
                f"{extracted}\n"
                f"================================================\n"
                "Now solve this with 100% NEET accuracy."
            )
            deep_ans = _call_model_chain(
                [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": solve_prompt},
                ],
                list(TEXT_MODEL_CHAIN),
                temperature=0.1,
                max_tokens=1200,
                reasoning_high=True,
            )
            if deep_ans:
                return _cleanup_if_leaked(deep_ans, solve_prompt, sys_prompt)

        direct_messages = [
            {"role": "system", "content": sys_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                ],
            },
        ]
        return _call_model_chain(
            direct_messages,
            vision_models,
            temperature=0.1,
            max_tokens=750,
            reasoning_high=False,
        )

    ordered_models: list[str] = list(TEXT_MODEL_CHAIN)
    if model and str(model).strip() and str(model).strip() not in ordered_models:
        ordered_models.append(str(model).strip())

    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": prompt},
    ]
    ans = _call_model_chain(
        messages,
        ordered_models,
        temperature=temp,
        max_tokens=max_toks,
        reasoning_high=use_deep,
    )
    if ans and mode == "solve":
        return _cleanup_if_leaked(ans, prompt, sys_prompt)
    return ans


def safe_telegram_html(text: str) -> str:
    allowed = ("b", "i", "u", "code", "blockquote", "tg-spoiler")
    placeholders: dict[str, str] = {}
    out = latex_to_unicode(text or "")
    idx = 0
    for tag in allowed:
        for pat in (rf"<{tag}>", rf"</{tag}>"):
            def _stash(m: re.Match) -> str:
                nonlocal idx
                key = f"__TG_TAG_{idx}__"
                idx += 1
                placeholders[key] = m.group(0)
                return key
            out = re.sub(pat, _stash, out, flags=re.IGNORECASE)
    out = html.escape(out)
    for key, orig in placeholders.items():
        out = out.replace(key, orig)
    return out
