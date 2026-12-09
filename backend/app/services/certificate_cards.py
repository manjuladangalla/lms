"""Plain PDF report for selected certificates.

Only the selected labels and values are printed — no cards, borders, colours,
headers or other design elements.
"""

import io

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

FIELD_ORDER = ["student_name", "student_number", "cert_no", "initial_name", "address", "phone"]
FIELD_LABELS = {
    "student_name": "Full Name",
    "student_number": "Student No",
    "cert_no": "Certificate No",
    "initial_name": "Name with Initials",
    "address": "Address",
    "phone": "Telephone",
}

MARGIN = 50.0
LINE = 14.0
STUDENT_GAP = 16.0


def _wrap(c: canvas.Canvas, text: str, font: str, size: float, width: float) -> list[str]:
    words = str(text or "").split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if c.stringWidth(trial, font, size) <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def generate_certificate_cards(rows: list[dict], fields: list[str]) -> bytes:
    """Rows contain resolved values; fields is the ticked subset."""
    selected = [f for f in FIELD_ORDER if f in fields]
    if not selected:
        selected = list(FIELD_ORDER)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    page_w, page_h = A4
    max_value_w = page_w - 2 * MARGIN - 110

    y = page_h - MARGIN
    for row in rows:
        for key in selected:
            value = str(row.get(key) or "").strip()
            if not value:
                continue
            if y < MARGIN + LINE * 2:
                c.showPage()
                y = page_h - MARGIN
            label = f"{FIELD_LABELS.get(key, key)}:"
            c.setFont("Helvetica-Bold", 10)
            c.drawString(MARGIN, y, label)
            label_w = c.stringWidth(f"{label} ", "Helvetica-Bold", 10)
            c.setFont("Helvetica", 10)
            lines = _wrap(c, value, "Helvetica", 10, max_value_w)
            for idx, line in enumerate(lines):
                if idx:
                    y -= LINE
                    if y < MARGIN:
                        c.showPage()
                        y = page_h - MARGIN
                c.drawString(MARGIN + label_w, y, line)
            y -= LINE
        y -= STUDENT_GAP

    c.showPage()
    c.save()
    return buf.getvalue()
