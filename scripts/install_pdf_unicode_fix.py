#!/usr/bin/env python3
"""Back up and safely integrate Unicode fonts into the existing quiz PDF builder."""
from pathlib import Path
from datetime import datetime
import shutil, sys, urllib.request
ROOT = Path.cwd()
if not (ROOT / "app").is_dir():
    raise SystemExit("ERROR: Run from the ELISHA project root (the folder containing app/).")
service = ROOT / "app/services/quiz_run_pdf_report.py"
if not service.is_file():
    raise SystemExit("ERROR: app/services/quiz_run_pdf_report.py not found; no source was changed.")
font_dir = ROOT / "assets/pdf_fonts"
font_dir.mkdir(parents=True, exist_ok=True)
fonts = {
 "NotoSans-Regular.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/notosans/static/NotoSans-Regular.ttf",
 "NotoSans-Bold.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/notosans/static/NotoSans-Bold.ttf",
 "NotoSansDevanagari-Regular.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/notosansdevanagari/static/NotoSansDevanagari-Regular.ttf",
 "NotoSansDevanagari-Bold.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/notosansdevanagari/NotoSansDevanagari%5Bwght%5D.ttf",
}
# Prefer the exact static Latin font files; variable Devanagari font can be shared for both weights.
for name, url in fonts.items():
    target = font_dir / name
    if target.exists() and target.stat().st_size > 10_000:
        continue
    print("Downloading", name)
    try:
        req = urllib.request.Request(url, headers={"User-Agent":"ELISHA-PDF-Installer/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp, target.open("wb") as out:
            shutil.copyfileobj(resp, out)
        if target.stat().st_size < 10_000:
            target.unlink(missing_ok=True)
            raise RuntimeError("downloaded file is unexpectedly small")
    except Exception as e:
        print("WARNING: could not fetch", name, "-", e)
# Install helper with backup.
helper_src = Path(__file__).resolve().parents[1] / "app/services/pdf_unicode_support.py"
helper_dst = ROOT / "app/services/pdf_unicode_support.py"
helper_dst.parent.mkdir(parents=True, exist_ok=True)
if helper_dst.exists():
    backup = helper_dst.with_suffix(".py.bak_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(helper_dst, backup); print("Backup:", backup)
if helper_src.resolve() != helper_dst.resolve():
    shutil.copy2(helper_src, helper_dst)
source = service.read_text(encoding="utf-8")
marker = "# ELISHA_UNICODE_FONT_FIX_V1"
if marker in source:
    print("Quiz PDF builder already patched; helper/fonts refreshed.")
else:
    old = '''    regular = "Helvetica"\n    bold = "Helvetica-Bold"\n    font_dir = os.path.join(\n        os.environ.get("PREFIX", "/data/data/com.termux/files/usr"),\n        "share", "fonts", "TTF",\n    )\n    regular_path = os.path.join(font_dir, "DejaVuSans.ttf")\n    bold_path = os.path.join(font_dir, "DejaVuSans-Bold.ttf")\n    if os.path.isfile(regular_path) and os.path.isfile(bold_path):\n        try:\n            if "ReportSans" not in pdfmetrics.getRegisteredFontNames():\n                pdfmetrics.registerFont(TTFont("ReportSans", regular_path))\n            if "ReportSans-Bold" not in pdfmetrics.getRegisteredFontNames():\n                pdfmetrics.registerFont(TTFont("ReportSans-Bold", bold_path))\n            regular, bold = "ReportSans", "ReportSans-Bold"\n        except Exception:\n            pass\n'''
    replacement = '''    # ELISHA_UNICODE_FONT_FIX_V1 — keep Unicode; never ASCII-strip formulas.\n    from app.services.pdf_unicode_support import register_unicode_fonts\n    unicode_fonts_ready = register_unicode_fonts()\n    regular = "ElishaDevanagari" if "ElishaDevanagari" in pdfmetrics.getRegisteredFontNames() else "ElishaNoto"\n    bold = "ElishaDevanagari-Bold" if "ElishaDevanagari-Bold" in pdfmetrics.getRegisteredFontNames() else "ElishaNoto-Bold"\n    if regular not in pdfmetrics.getRegisteredFontNames():\n        regular, bold = "Helvetica", "Helvetica-Bold"\n'''
    if old not in source:
        raise SystemExit("ERROR: Expected font block did not match current source. Helper installed; PDF builder was not changed.")
    backup = service.with_suffix(".py.bak_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(service, backup); print("Backup:", backup)
    service.write_text(source.replace(old, replacement, 1), encoding="utf-8")
    print("Patched:", service)
print("Installer finished. Run scripts/test_pdf_unicode_fix.py, then generate a real quiz PDF.")
