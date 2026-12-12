"""Bordered student cards (4-up landscape) for reports, exported as PDF or DOCX.

Each selected student gets a card with the ticked fields laid out as label on top
and value underneath. A landscape A4 page holds four cards (2 × 2).
"""

import io
import zipfile
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

from app.services.textsafe import pdf_safe

INK = HexColor("#111827")
LABEL = HexColor("#6B7280")
BORDER = HexColor("#4B5563")

FIELD_ORDER = [
    "student_name",
    "initial_name",
    "registration_no",
    "address",
    "city",
    "district",
    "country",
    "phone",
    "certificate_name",
    "batch",
    "section",
    "joined_date",
]
FIELD_LABELS = {
    "student_name": "Full Name",
    "initial_name": "Name with Initials",
    "registration_no": "Registration No",
    "address": "Address",
    "city": "City",
    "district": "District",
    "country": "Country",
    "phone": "Telephone",
    "certificate_name": "Certificate Name",
    "batch": "Batch",
    "section": "Section",
    "joined_date": "Joined Date",
}

# Fixed two-column card layout: personal details on the left, programme details right.
LEFT_FIELDS = [
    "student_name",
    "initial_name",
    "registration_no",
    "address",
    "city",
    "district",
    "country",
    "phone",
]
RIGHT_FIELDS = ["certificate_name", "batch", "section", "joined_date"]

# Landscape A4, 2 × 2 cards per page
PAGE_W, PAGE_H = landscape(A4)
MARGIN = 24.0
GAP = 18.0
COLS = 2
ROWS = 2
CARD_W = (PAGE_W - 2 * MARGIN - GAP) / COLS
CARD_H = (PAGE_H - 2 * MARGIN - GAP) / ROWS


def _sort_rows(rows: list[dict]) -> list[dict]:
    return sorted(
        rows,
        key=lambda r: (0, str(r.get("registration_no") or "").strip())
        if str(r.get("registration_no") or "").strip()
        else (1, ""),
    )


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

    body_x = x + 16
    body_w = CARD_W - 32
    cursor = y + CARD_H - 18
    available = cursor - (y + 12)

    values = {key: pdf_safe(row.get(key)) for key in FIELD_ORDER}

    def visible(keys: list[str]) -> list[str]:
        return [k for k in keys if k in fields and values.get(k, "").strip()]

    def plan(keys: list[str], width: float, label_size: float, value_size: float):
        """Wrap every value in full (never crop) and shrink only if the card overflows."""
        items = []
        for scale in (1.0, 0.96, 0.92, 0.88, 0.84, 0.8, 0.76, 0.72, 0.68):
            label_s = label_size * scale
            value_s = value_size * scale
            items = []
            total = 0.0
            for key in keys:
                size = value_s - (0.4 if key == "address" else 0)
                if key == "student_name":
                    size = value_s + 1.2
                lines = _wrap(c, values.get(key, "").strip(), "Helvetica", size, width)
                items.append((key, label_s, size, lines))
                total += label_s + 4.5 + len(lines) * (size + 1.8) + 4.0
            if total <= available:
                break
        return items

    def draw(items, cx: float) -> None:
        cy = cursor
        for key, label_s, size, lines in items:
            c.setFillColor(LABEL)
            c.setFont("Helvetica-Bold", label_s)
            c.drawString(cx, cy, FIELD_LABELS.get(key, key).upper())
            cy -= label_s + 4.5
            c.setFillColor(INK)
            c.setFont("Helvetica", size)
            for line in lines:
                c.drawString(cx, cy, line)
                cy -= size + 1.8
            cy -= 4.0

    left = visible(LEFT_FIELDS)
    right = visible(RIGHT_FIELDS)

    if right:
        # Two fixed columns: personal details on the left, programme details on the right
        col_w = (body_w - 14) / 2
        draw(plan(left, col_w, 7.2, 9.8), body_x)
        draw(plan(right, col_w, 7.2, 9.8), body_x + col_w + 14)
    else:
        # Nothing on the right — use the full card width so long names are never cut
        draw(plan(left, body_w, 8.0, 11.0), body_x)


def generate_certificate_cards(rows: list[dict], fields: list[str]) -> bytes:
    rows = _sort_rows(rows)
    selected = [f for f in FIELD_ORDER if f in fields]
    if not selected:
        selected = list(FIELD_ORDER)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(PAGE_W, PAGE_H))

    for idx, row in enumerate(rows):
        slot = idx % (COLS * ROWS)
        if slot == 0 and idx:
            c.showPage()
        col = slot % COLS
        row_i = slot // COLS
        x = MARGIN + col * (CARD_W + GAP)
        y = PAGE_H - MARGIN - CARD_H - row_i * (CARD_H + GAP)
        _draw_card(c, x, y, row, selected)

    c.showPage()
    c.save()
    return buf.getvalue()


# ---------------------------------------------------------------- DOCX export


def _docx_paragraph(text: str, *, size: int, bold: bool = False, color: str = "111827", after: int = 30) -> str:
    props = f'<w:spacing w:before="0" w:after="{after}"/>'
    run_props = f'<w:rPr><w:sz w:val="{size}"/><w:color w:val="{color}"/>{"<w:b/>" if bold else ""}</w:rPr>'
    return f"<w:p><w:pPr>{props}</w:pPr><w:r>{run_props}<w:t xml:space=\"preserve\">{escape(text)}</w:t></w:r></w:p>"


def _docx_field(key: str, value: str, label_size: int, value_size: int, after: int) -> str:
    return (
        _docx_paragraph(FIELD_LABELS.get(key, key).upper(), size=label_size, bold=True, color="6B7280", after=10)
        + _docx_paragraph(value, size=value_size, bold=False, color="111827", after=after)
    )


def _docx_cell(row: dict | None, fields: list[str]) -> str:
    borders = (
        '<w:tcBorders>'
        '<w:top w:val="single" w:sz="6" w:color="4B5563"/>'
        '<w:left w:val="single" w:sz="6" w:color="4B5563"/>'
        '<w:bottom w:val="single" w:sz="6" w:color="4B5563"/>'
        '<w:right w:val="single" w:sz="6" w:color="4B5563"/>'
        '</w:tcBorders>'
    )
    width = (16838 - 1440) // 2
    if row is None:
        borders = (
            '<w:tcBorders>'
            '<w:top w:val="nil"/><w:left w:val="nil"/><w:bottom w:val="nil"/><w:right w:val="nil"/>'
            '</w:tcBorders>'
        )
        return f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{borders}</w:tcPr></w:tc>'

    parts = [f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{borders}</w:tcPr>']
    inner_w = (width - 120) // 2
    border_none = (
        '<w:tblBorders><w:top w:val="nil"/><w:left w:val="nil"/>'
        '<w:bottom w:val="nil"/><w:right w:val="nil"/>'
        '<w:insideH w:val="nil"/><w:insideV w:val="nil"/></w:tblBorders>'
    )

    def column_xml(keys: list[str]) -> str:
        chunks: list[str] = []
        for key in keys:
            value = str(row.get(key) or "").strip()
            if key not in fields or not value:
                continue
            if key == "student_name":
                chunks.append(_docx_field(key, value, 16, 22, 30))
            else:
                chunks.append(_docx_field(key, value, 14, 20, 30))
        return "".join(chunks)

    left_keys = [k for k in LEFT_FIELDS if k in fields and str(row.get(k) or "").strip()]
    right_keys = [k for k in RIGHT_FIELDS if k in fields and str(row.get(k) or "").strip()]

    if not right_keys:
        # Nothing on the right — print the personal details across the full card width
        parts.append(column_xml(left_keys))
    else:
        parts.append(
            '<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/>'
            f"{border_none}</w:tblPr><w:tblGrid>"
            f'<w:gridCol w:w="{inner_w}"/><w:gridCol w:w="{inner_w}"/></w:tblGrid>'
            f'<w:tr><w:tc><w:tcPr><w:tcW w:w="{inner_w}" w:type="dxa"/></w:tcPr>{column_xml(left_keys)}</w:tc>'
            f'<w:tc><w:tcPr><w:tcW w:w="{inner_w}" w:type="dxa"/></w:tcPr>{column_xml(right_keys)}</w:tc></w:tr></w:tbl>'
        )
    parts.append("</w:tc>")
    return "".join(parts)


def _docx_table(chunk: list[dict], fields: list[str]) -> str:
    total_w = 16838 - 1440
    grid = total_w // 2
    cells = [chunk[0] if len(chunk) > 0 else None, chunk[1] if len(chunk) > 1 else None,
             chunk[2] if len(chunk) > 2 else None, chunk[3] if len(chunk) > 3 else None]
    return (
        "<w:tbl><w:tblPr>"
        f'<w:tblW w:w="{total_w}" w:type="dxa"/>'
        '<w:tblLayout w:type="fixed"/>'
        "</w:tblPr>"
        f'<w:tblGrid><w:gridCol w:w="{grid}"/><w:gridCol w:w="{grid}"/></w:tblGrid>'
        f"<w:tr>{_docx_cell(cells[0], fields)}{_docx_cell(cells[1], fields)}</w:tr>"
        f"<w:tr>{_docx_cell(cells[2], fields)}{_docx_cell(cells[3], fields)}</w:tr>"
        "</w:tbl>"
    )


def generate_certificate_cards_docx(rows: list[dict], fields: list[str]) -> bytes:
    """Editable Word document, landscape A4, four bordered cards per page."""
    rows = _sort_rows(rows)
    selected = [f for f in FIELD_ORDER if f in fields]
    if not selected:
        selected = list(FIELD_ORDER)

    body_parts: list[str] = []
    for idx in range(0, len(rows), 4):
        chunk = rows[idx: idx + 4]
        if idx:
            body_parts.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        body_parts.append(_docx_table(chunk, selected))

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        + "".join(body_parts)
        + '<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
        '<w:pgMar w:top="720" w:right="720" w:bottom="720" w:left="720" '
        'w:header="360" w:footer="360" w:gutter="0"/></w:sectPr>'
        "</w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("word/document.xml", document_xml)
    return buf.getvalue()
