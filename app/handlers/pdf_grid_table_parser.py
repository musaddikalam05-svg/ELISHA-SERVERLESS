"""app/handlers/pdf_grid_table_parser.py — Exact Geometric PDF Table Grid Parser (v5.1).

Fixes syllabus parsing across ALL batches (Yakeen 2.0, 3.0, 4.0, Abhiyaan 700+, RTS/NRTS):
1. Reads exact vector horizontal row borders (h_lines / filled row boxes) and vertical column borders (v_lines)
   directly from the PDF ContentStream using pure `pypdf`.
2. Places every text span into its exact geometric `(row_band x col_band)` cell using pure `pypdf` affine CTM*TM
   coordinates (with `pdftotext -bbox` upgrade when available).
3. Parses each subject cell (Physics, Chemistry, Botany, Zoology) strictly inside its own column & row boundary,
   eliminating row-bleeding on vertically centered PW tables.
4. Strips batch titles (`Yakeen NEET 2.0/3.0/4.0 2027`, `Abhiyaan 700+`) before matching test names so
   `NEET 2` / `NEET 3` / `NEET 4` never overwrite real test names like `AITS-3` or `Rank Booster Test-2`.
"""
from __future__ import annotations

import logging
import re
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from typing import Any

logger = logging.getLogger("elisha.pdf_grid_parser")
PARSER_VERSION = 5

BATCH_TITLE_NOISE_RE = re.compile(
    r"\b(?:Yakeen|Lakshya|Arjuna|Prayas|Abhiyaan|Dropper)\s+"
    r"(?:NEET|JEE)?\s*\d+(?:\.\d+)?(?:\s*\+)?(?:\s*20\d{2})?\b",
    re.IGNORECASE,
)

SAFE_TEST_NAME_RE = re.compile(
    r"\b("
    r"Rank\s+Booster\s+Test\s*-?\s*\d+"
    r"|Full\s+Syllabus\s+Test\s*-?\s*\d+"
    r"|Short\s+Practice\s+Test\s*-?\s*\d+"
    r"|Practice\s+Test\s*-?\s*\d+"
    r"|Milestone\s+Test\s*-?\s*\d+"
    r"|Part\s+Test\s*-?\s*\d+"
    r"|Full\s+Test\s*-?\s*\d+"
    r"|Minor\s+Test\s*-?\s*\d+"
    r"|Major\s+Test\s*-?\s*\d+"
    r"|AITS\s*-?\s*\d+"
    r"|NRTS\s*-?\s*\d+"
    r"|RTS\s*-?\s*\d+"
    r"|NEET\s*-?\s*\d+(?!\.\d)"
    r"|RBT\s*-?\s*\d+"
    r"|PT\s*-?\s*\d+"
    r"|FT\s*-?\s*\d+"
    r")\b",
    re.IGNORECASE,
)


def strip_batch_noise(text: str) -> str:
    return BATCH_TITLE_NOISE_RE.sub(" ", str(text or ""))


def extract_clean_test_name(text: str, fallback: str = "Upcoming Test") -> str:
    cleaned = strip_batch_noise(_norm_text(text))
    tm = SAFE_TEST_NAME_RE.search(cleaned)
    if tm:
        return re.sub(r"\s+", " ", tm.group(1)).strip()
    return fallback


def _norm_text(s: str) -> str:
    txt = unicodedata.normalize("NFKC", str(s or ""))
    return txt.replace("\u00a0", " ").replace("\r", "").strip()


def _mat_mul(m1: tuple[float, ...], m2: tuple[float, ...]) -> tuple[float, float, float, float, float, float]:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + b1 * c2,
        a1 * b2 + b1 * d2,
        c1 * a2 + d1 * c2,
        c1 * b2 + d1 * d2,
        e1 * a2 + f1 * c2 + e2,
        e1 * b2 + f1 * d2 + f2,
    )


def _apply_pt(m: tuple[float, ...], x: float, y: float) -> tuple[float, float]:
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def _cluster_coords(vals: list[float], tol: float = 1.6) -> list[float]:
    out: list[float] = []
    for v in sorted(vals):
        if not out or abs(v - out[-1]) > tol:
            out.append(round(v, 2))
    return out


def _extract_page_grids_and_spans_pypdf(pdf_path: Path) -> list[dict[str, Any]]:
    import pypdf
    from pypdf.generic import ContentStream

    reader = pypdf.PdfReader(str(pdf_path))
    pages_out: list[dict[str, Any]] = []

    for page in reader.pages:
        ph = float(page.mediabox.height)
        pw = float(page.mediabox.width)
        h_lines: list[float] = []
        v_lines: list[float] = []

        try:
            cs = ContentStream(page.get_contents(), reader)
            ctm_stack: list[tuple[float, float, float, float, float, float]] = [(1.0, 0.0, 0.0, 1.0, 0.0, 0.0)]
            ctm = ctm_stack[-1]
            cur_pt: tuple[float, float] | None = None
            for operands, op in cs.operations:
                if op == b"q":
                    ctm_stack.append(ctm)
                elif op == b"Q":
                    ctm = ctm_stack.pop() if len(ctm_stack) > 1 else (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
                elif op == b"cm" and len(operands) == 6:
                    ctm = _mat_mul(tuple(float(v) for v in operands), ctm)
                elif op == b"re" and len(operands) == 4:
                    rx, ry, rw, rh = [float(v) for v in operands]
                    x1, y1 = _apply_pt(ctm, rx, ry)
                    x2, y2 = _apply_pt(ctm, rx + rw, ry + rh)
                    if abs(x2 - x1) > pw * 0.42 and 3.0 < abs(y2 - y1) < ph * 0.85:
                        h_lines.append(ph - max(y1, y2))
                        h_lines.append(ph - min(y1, y2))
                elif op == b"m" and len(operands) == 2:
                    cur_pt = _apply_pt(ctm, float(operands[0]), float(operands[1]))
                elif op == b"l" and len(operands) == 2 and cur_pt is not None:
                    nx, ny = _apply_pt(ctm, float(operands[0]), float(operands[1]))
                    if abs(ny - cur_pt[1]) < 1.2 and abs(nx - cur_pt[0]) > pw * 0.38:
                        h_lines.append(ph - ny)
                    elif abs(nx - cur_pt[0]) < 1.2 and abs(ny - cur_pt[1]) > 50.0:
                        v_lines.append(nx)
                    cur_pt = (nx, ny)
        except Exception as exc:
            logger.debug("ContentStream grid scan failed: %s", exc)

        last_tm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        last_cm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        spans: list[tuple[float, float, str]] = []

        def _on_op_before(op: Any, args: Any, cm: Any, tm: Any) -> None:
            nonlocal last_tm, last_cm
            if op in (b"Tj", b"TJ", b"'", b'"'):
                last_tm = [float(v) for v in tm]
                last_cm = [float(v) for v in cm]

        def _on_text(text: str, cm: Any, tm: Any, font_dict: Any, font_size: Any) -> None:
            s = _norm_text(text)
            if not s:
                return
            use_tm = [float(v) for v in tm]
            use_cm = [float(v) for v in cm]
            if use_tm[4] == 0.0 and use_tm[5] == 0.0 and (last_tm[4] != 0.0 or last_tm[5] != 0.0):
                use_tm = last_tm
                use_cm = last_cm
            m = _mat_mul(tuple(use_tm), tuple(use_cm))
            spans.append((round(m[4], 2), round(ph - m[5], 2), s))

        try:
            page.extract_text(visitor_text=_on_text, visitor_operand_before=_on_op_before)
        except TypeError:
            page.extract_text(visitor_text=_on_text)

        pages_out.append({
            "width": pw,
            "height": ph,
            "h_lines": _cluster_coords(h_lines, tol=1.6),
            "v_lines": _cluster_coords(v_lines, tol=1.6),
            "spans": spans,
        })

    return pages_out


def _extract_spans_pdftotext_bbox(pdf_path: Path) -> list[list[tuple[float, float, str]]]:
    try:
        res = subprocess.run(["pdftotext", "-bbox", str(pdf_path), "-"], capture_output=True, text=True, timeout=25)
        if res.returncode != 0 or not res.stdout.strip():
            return []
        xml_clean = re.sub(r'\sxmlns="[^"]+"', "", res.stdout)
        root = ET.fromstring(xml_clean)
        pages_spans: list[list[tuple[float, float, str]]] = []
        for xml_page in root.findall(".//page"):
            page_spans: list[tuple[float, float, str]] = []
            for w in xml_page.findall(".//word"):
                t = _norm_text(w.text or "")
                if not t:
                    continue
                x0, y0 = float(w.attrib["xMin"]), float(w.attrib["yMin"])
                x1, y1 = float(w.attrib["xMax"]), float(w.attrib["yMax"])
                page_spans.append((round((x0 + x1) / 2.0, 2), round((y0 + y1) / 2.0, 2), t))
            pages_spans.append(page_spans)
        return pages_spans
    except Exception:
        return []


def _parse_cell_chapters(cell_text: str, expected_subject: str) -> list[str]:
    from app.handlers import batch_test_planners as btp

    txt = _norm_text(cell_text)
    if not txt:
        return []
    if re.search(r"\bfull\s+syllabus\b", txt, re.I):
        return ["Full Syllabus (As per NTA)"] if "nta" in txt.lower() else ["Full Syllabus"]

    cleaned_lines: list[str] = []
    for raw_ln in txt.splitlines():
        ln = re.sub(r"\(\s*complete\s+chapter\s*\)", "", raw_ln, flags=re.I).strip(" ,•·-–—:|")
        if ln:
            cleaned_lines.append(ln)
    cleaned_txt = "\n".join(cleaned_lines)
    if not cleaned_txt:
        return []

    canon_secs = btp._extract_canonical_sections(cleaned_txt)
    picked: list[str] = []
    if canon_secs:
        for subj, chs in canon_secs:
            for ch in chs:
                if subj == expected_subject or ch.lower().startswith(("thermodynamics", "biomolecules")):
                    if expected_subject == "PHYSICS" and ch == "Thermodynamics":
                        ch = "Thermodynamics (Physics)"
                    if ch not in picked:
                        picked.append(ch)
        if picked:
            return picked

    fallback: list[str] = []
    for ln in cleaned_lines:
        if len(ln) < 3 or re.fullmatch(r"[\d\W]+", ln):
            continue
        if ln not in fallback:
            fallback.append(ln[:110])
    return fallback[:30]


def _classify_header_columns(headers: list[str]) -> dict[str, list[int]]:
    col_map: dict[str, list[int]] = {"date": [], "test_name": [], "PHYSICS": [], "CHEMISTRY": [], "BOTANY": [], "ZOOLOGY": []}
    for idx, h in enumerate(headers):
        low = _norm_text(h).lower()
        if "date" in low:
            col_map["date"].append(idx)
        elif "test name" in low or low == "test":
            col_map["test_name"].append(idx)
        elif "physics" in low:
            col_map["PHYSICS"].append(idx)
        elif "chemistry" in low:
            col_map["CHEMISTRY"].append(idx)
        elif "botany" in low:
            col_map["BOTANY"].append(idx)
        elif "zoology" in low:
            col_map["ZOOLOGY"].append(idx)
    return col_map


def extract_tests_via_geometric_grid(pdf_path: str | Path, batch_key: str) -> list[dict[str, Any]]:
    from app.handlers import batch_test_planners as btp

    p = Path(pdf_path)
    if not p.is_file():
        return []
    try:
        pages_data = _extract_page_grids_and_spans_pypdf(p)
    except Exception as exc:
        logger.debug("pypdf geometric grid extraction unavailable: %s", exc)
        return []
    if not pages_data or not any(len(pg["h_lines"]) >= 3 and len(pg["v_lines"]) >= 5 for pg in pages_data):
        return []

    try:
        from app.handlers.yakeen4_clean_planner import is_garbled_pdf_text
        sample_txt = "\n".join(sp[2] for pg in pages_data[:1] for sp in pg["spans"][:120])
        if is_garbled_pdf_text(sample_txt):
            return []
    except Exception:
        pass

    bbox_pages = _extract_spans_pdftotext_bbox(p)
    col_map: dict[str, list[int]] | None = None
    parsed_tests: list[dict[str, Any]] = []

    for pno, pg in enumerate(pages_data):
        h_lines, v_lines = pg["h_lines"], pg["v_lines"]
        if len(h_lines) < 2 or len(v_lines) < 4:
            continue
        use_spans = (
            bbox_pages[pno]
            if (pno < len(bbox_pages) and len(bbox_pages[pno]) >= len(pg["spans"]))
            else pg["spans"]
        )
        if not use_spans:
            continue

        num_cols = len(v_lines) - 1
        for ri in range(len(h_lines) - 1):
            y_top, y_bot = h_lines[ri], h_lines[ri + 1]
            if (y_bot - y_top) < 3.0:
                continue
            row_spans = [sp for sp in use_spans if (y_top - 0.8) <= sp[1] <= (y_bot + 0.8)]
            if not row_spans:
                continue

            cells_spans: list[list[tuple[float, float, str]]] = [[] for _ in range(num_cols)]
            for sp in row_spans:
                cx = sp[0]
                assigned = -1
                for ci in range(num_cols):
                    if (v_lines[ci] - 1.5) <= cx <= (v_lines[ci + 1] + 1.5):
                        assigned = ci
                        break
                if assigned == -1:
                    assigned = min(range(num_cols), key=lambda ci: abs(cx - 0.5 * (v_lines[ci] + v_lines[ci + 1])))
                cells_spans[assigned].append(sp)

            cell_texts: list[str] = []
            for cw in cells_spans:
                cw.sort(key=lambda sp: (round(sp[1] / 2.2), sp[0]))
                lines_c: list[str] = []
                cur_y: float | None = None
                cur_parts: list[str] = []
                for x, y, txt in cw:
                    if cur_y is None or abs(y - cur_y) <= 2.2:
                        cur_parts.append(txt)
                        if cur_y is None:
                            cur_y = y
                    else:
                        lines_c.append(" ".join(cur_parts))
                        cur_parts = [txt]
                        cur_y = y
                if cur_parts:
                    lines_c.append(" ".join(cur_parts))
                cell_texts.append("\n".join(lines_c).strip())

            joined_low = " ".join(cell_texts).lower()
            if sum(1 for k in ("physics", "chemistry", "botany", "zoology") if k in joined_low) >= 3:
                cand_map = _classify_header_columns(cell_texts)
                if cand_map["PHYSICS"] or cand_map["CHEMISTRY"]:
                    col_map = cand_map
                continue
            if not col_map:
                continue

            date_cell = " ".join(cell_texts[i] for i in col_map["date"] if i < len(cell_texts))
            dm = btp.DATE_RE.search(date_cell) or btp.ANY_DATE_RE.search(date_cell)
            if not dm:
                meta_txt = " ".join(cell_texts[: min(5, len(cell_texts))])
                dm = btp.DATE_RE.search(meta_txt) or btp.ANY_DATE_RE.search(meta_txt)
            if not dm:
                continue
            td: date | None = btp._parse_any_date(dm.group(1))
            if td is None:
                continue

            tname_cell = " ".join(cell_texts[i] for i in col_map["test_name"] if i < len(cell_texts)).strip()
            tname_clean = strip_batch_noise(tname_cell).strip()
            tm = SAFE_TEST_NAME_RE.search(tname_clean)
            if tm:
                tname = re.sub(r"\s+", " ", tm.group(1)).strip()
            elif tname_clean and len(tname_clean) <= 45:
                tname = re.sub(r"\s+", " ", tname_clean).strip()
            else:
                meta_no_batch = strip_batch_noise(" ".join(cell_texts[: min(6, len(cell_texts))]))
                tm2 = SAFE_TEST_NAME_RE.search(meta_no_batch)
                tname = re.sub(r"\s+", " ", tm2.group(1)).strip() if tm2 else f"Test-{len(parsed_tests) + 1}"

            sections: list[list[Any]] = []
            for subj in ("PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY"):
                idxs = col_map.get(subj) or []
                if not idxs:
                    continue
                primary_txt = cell_texts[idxs[0]] if idxs[0] < len(cell_texts) else ""
                chs = _parse_cell_chapters(primary_txt, subj)
                if not chs and len(idxs) > 1 and idxs[1] < len(cell_texts):
                    chs = _parse_cell_chapters(cell_texts[idxs[1]], subj)
                if chs:
                    sections.append([subj, chs])

            if sections:
                parsed_tests.append({
                    "test_name": tname,
                    "test_date": td.isoformat(),
                    "sections": sections,
                })

    return parsed_tests
