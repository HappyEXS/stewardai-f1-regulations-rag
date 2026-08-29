"""Generuje przykladowy PDF z wbudowanych fragmentow demo.

Po co: sciezka "prawdziwy PDF" ma byc przetestowana, a regulaminu FIA nie
commitujemy do repo (prawa autorskie). Ten skrypt tworzy zastepczy dokument
o tej samej strukturze - numerowane artykuly, wiele stron.

    pip install -r backend/requirements-dev.txt
    python scripts/make_sample_pdf.py data/sample_sporting_2026.pdf
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "ingest" / "samples" / "sporting_2026_sample.json"


def main() -> int:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "data" / "sample_sporting_2026.pdf")
    out.parent.mkdir(parents=True, exist_ok=True)

    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    width, height = A4
    pdf = canvas.Canvas(str(out), pagesize=A4)

    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(25 * mm, height - 30 * mm, "SPORTING REGULATIONS (DEMO EXCERPT)")
    pdf.setFont("Helvetica", 9)
    pdf.drawString(25 * mm, height - 38 * mm, f"Season {data['year']} - fragmenty demonstracyjne")
    pdf.showPage()

    for fragment in data["fragments"]:
        y = height - 30 * mm
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(25 * mm, y, f"{fragment['article']}  ARTICLE")
        y -= 9 * mm
        pdf.setFont("Helvetica", 10)
        # Prosty zawijacz - reportlab nie lamie linii sam.
        words, line = fragment["content"].split(), ""
        for word in words:
            if len(line) + len(word) + 1 > 95:
                pdf.drawString(25 * mm, y, line)
                y -= 5.5 * mm
                line = word
            else:
                line = f"{line} {word}".strip()
        if line:
            pdf.drawString(25 * mm, y, line)
        pdf.showPage()

    pdf.save()
    print(f"Zapisano {out} ({len(data['fragments']) + 1} stron)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
