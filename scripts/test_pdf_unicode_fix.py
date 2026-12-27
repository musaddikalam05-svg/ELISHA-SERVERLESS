#!/usr/bin/env python3
from pathlib import Path
import sys
ROOT=Path.cwd(); sys.path.insert(0,str(ROOT))
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.pdfbase import pdfmetrics
from app.services.pdf_unicode_support import register_unicode_fonts, safe_paragraph_text
ready=register_unicode_fonts()
regular = "ElishaDevanagari" if "ElishaDevanagari" in pdfmetrics.getRegisteredFontNames() else "ElishaNoto"
bold = "ElishaDevanagari-Bold" if "ElishaDevanagari-Bold" in pdfmetrics.getRegisteredFontNames() else "ElishaNoto-Bold"
if regular not in pdfmetrics.getRegisteredFontNames():
    raise SystemExit("FAIL: Unicode fonts missing. Run scripts/install_pdf_unicode_fix.py first.")
outdir=ROOT/"generated_study_pdfs"; outdir.mkdir(exist_ok=True)
out=outdir/"ELISHA_Unicode_Render_Test.pdf"
styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name="EUnicode",parent=styles["BodyText"],fontName=regular,fontSize=12,leading=18))
styles.add(ParagraphStyle(name="EUnicodeTitle",parent=styles["Title"],fontName=bold,fontSize=18,leading=24))
doc=SimpleDocTemplate(str(out),pagesize=A4,title="ELISHA Unicode QA")
examples=["ELISHA — Hindi/English: नमस्ते विज्ञान Biology Physics Chemistry",
"μₛ ≥ μₖ • v² = u² + 2as • H₂O → CO₂ • θ ≤ 90°",
"α β Δ Ω • 10⁻³ • Na⁺ • mol·L⁻¹ • × • → • ≠ • ≤ • ≥",
"Check: no blank squares, missing letters, or broken subscripts/superscripts."]
story=[Paragraph("ELISHA Unicode Render Test",styles["EUnicodeTitle"]),Spacer(1,16)]
story += [Paragraph(safe_paragraph_text(s),styles["EUnicode"]) for s in examples]
doc.build(story)
print("PASS: PDF generated:",out)
print("NOTE: Open it on Android and visually confirm Hindi glyphs and all scientific symbols.")
