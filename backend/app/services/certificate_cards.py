"""Name-tag style PDF report for selected certificates.

Each selected student gets a badge card showing only the fields the admin ticks
(student number, certificate number, full name, initials, address, telephone).
"""

import io

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

NAVY = HexColor("#102C5C")
GOLD = HexColor("#B08A3E")
INK = HexColor("#1F2937")
MUTED = HexColor("#6B7280")
PAPER = HexColor("#FFFDF6")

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


def _text(c: canvas.Canvas, x: float, y: float, text: str, font: str, size: float, colour=INK, align: str = "left") -> None:
    c.setFillColor(colour)
    c.setFont(font, size)
    if align == "center":
        c.drawCentredString(x, y, text)
    elif align == "right":
        c.drawRightString(x, y, text)
    else:
        c.drawString(x, y, text)


def _draw_card(c: canvas.Canvas, x: float, y: float, row: dict, fields: list[str]) -> None:
    # card body
    c.setFillColor(PAPER)
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.0)
    c.roundRect(x, y, CARD_W, CARD_H, 10, fill=1, stroke=1)

    # navy header with rounded top corners
    c.setFillColor(NAVY)
    c.roundRect(x, y + CARD_H - 44, CARD_W, 44, 10, fill=1, stroke=0)
    c.rect(x, y + CARD_H - 44, CARD_W, 12, fill=1, stroke=0)
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.2)
    c.line(x + 10, y + CARD_H - 46, x + CARD_W - 10, y + CARD_H - 46)

    _text(c, x + CARD_W / 2, y + CARD_H - 20, "NEXUS ACADEMY", "Helvetica-Bold", 10.5, white, "center")
    _text(c, x + CARD_W / 2, y + CARD_H - 34, "STUDENT DETAILS", "Helvetica", 7.2, HexColor("#D8E3F4"), "center")

    cursor = y + CARD_H - 62
    body_x = x + 14
    body_w = CARD_W - 28

    # Full name is the headline of the badge
    if "student_name" in fields:
        name = str(row.get("student_name") or "").strip() or "—"
        size = 13.0
        lines = _wrap(c, name, "Helvetica-Bold", size, body_w)
        if len(lines) > 2:
            size = 11.0
            lines = _wrap(c, name, "Helvetica-Bold", size, body_w)[:2]
        for line in lines:
            _text(c, x + CARD_W / 2, cursor, line, "Helvetica-Bold", size, INK, "center")
            cursor -= size + 2
        cursor -= 4

    for key in FIELD_ORDER:
        if key == "student_name" or key not in fields:
            continue
        value = str(row.get(key) or "").strip()
        if not value:
            continue
        _text(c, body_x, cursor, FIELD_LABELS.get(key, key).upper(), "Helvetica-Bold", 6.6, MUTED)
        cursor -= 10.5
        font = "Helvetica"
        size = 9.0 if key != "address" else 8.4
        lines = _wrap(c, value, font, size, body_w)
        max_lines = 2 if key == "address" else 1
        for line in lines[:max_lines]:
            _text(c, body_x, cursor, line, font, size, INK)
            cursor -= size + 2
        if len(lines) > max_lines:
            _text(c, body_x, cursor, "…", font, size, MUTED)
            cursor -= size
        cursor -= 5

    _text(c, x + CARD_W / 2, y + 9, "nexusacademy.lk", "Helvetica", 6.4, MUTED, "center")


def generate_certificate_cards(rows: list[dict], fields: list[str]) -> bytes:
    """Rows contain the resolved field values; fields is the ticked subset."""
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
