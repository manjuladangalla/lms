"""Simple bordered name cards for selected certificates.

Each selected student gets a card with only the ticked fields, laid out as
label on top and value underneath.
"""

import io

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

INK = HexColor("#111827")
LABEL = HexColor("#6B7280")
BORDER = HexColor("#4B5563")

FIELD_ORDER = ["student_name", "student_number", "cert_no", "initial_name", "address", "phone"]
FIELD_LABELS = {
    "student_name": "Full Name",
    "student_number": "Student No",
    "cert_no": "Certificate No",
    "initial_name": "Name with Initials",
    "address": "Address",
    "phone": "Telephone",
}

CARD_W = 270.0
CARD_H = 250.0
GAP = 15.0
MARGIN = 20.0
COLS = 2
ROWS = 3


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


def _draw_card(c: canvas.Canvas, x: float, y: float, row: dict, fields: list[str]) -> None:
    c.setStrokeColor(BORDER)
    c.setLineWidth(0.9)
    c.roundRect(x, y, CARD_W, CARD_H, 8, fill=0, stroke=1)

    body_x = x + 14
    body_w = CARD_W - 28
    cursor = y + CARD_H - 18

    for key in FIELD_ORDER:
        if key not in fields:
            continue
        value = str(row.get(key) or "").strip()
        if not value:
            continue

        c.setFillColor(LABEL)
        c.setFont("Helvetica-Bold", 6.8)
        c.drawString(body_x, cursor, FIELD_LABELS.get(key, key).upper())
        cursor -= 10.5

        size = 9.2
        font = "Helvetica"
        lines = _wrap(c, value, font, size, body_w)
        max_lines = 3 if key == "address" else 2
        c.setFillColor(INK)
        c.setFont(font, size)
        for line in lines[:max_lines]:
            c.drawString(body_x, cursor, line)
            cursor -= size + 2
        cursor -= 8


def generate_certificate_cards(rows: list[dict], fields: list[str]) -> bytes:
    selected = [f for f in FIELD_ORDER if f in fields]
    if not selected:
        selected = list(FIELD_ORDER)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)

    for idx, row in enumerate(rows):
        slot = idx % (COLS * ROWS)
        if slot == 0 and idx:
            c.showPage()
        col = slot % COLS
        row_i = slot // COLS
        x = MARGIN + col * (CARD_W + GAP)
        y = A4[1] - MARGIN - CARD_H - row_i * (CARD_H + GAP)
        _draw_card(c, x, y, row, selected)

    c.showPage()
    c.save()
    return buf.getvalue()
