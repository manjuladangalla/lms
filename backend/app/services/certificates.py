"""Certificate generation: QR code + system PDF + pre-printed (print-mode) PDF."""
import io
from datetime import date, datetime
from pathlib import Path

import qrcode
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4, landscape, letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.services.storage import upload_bytes

# Landscape letter (matches reportlab landscape(letter)) — coordinate space used by
# the admin template designer (frontend preview scales this same box).
PAGE_W, PAGE_H = landscape(letter)

# Cleaned sample certificate artwork (A4 portrait), used for the downloadable PDF.
SAMPLE_BG = Path(__file__).resolve().parent.parent / "assets" / "certificate-blank.jpg"
SAMPLE_PX_W, SAMPLE_PX_H = 1130, 1599

DEFAULT_PRINT_TEMPLATE: dict = {
    "page": {"width": PAGE_W, "height": PAGE_H},
    "fields": {
        "heading": {"x": 396, "y": 470, "size": 26, "align": "center", "visible": True},
        "institute_name": {"x": 396, "y": 430, "size": 14, "align": "center", "visible": True},
        "student_name": {"x": 396, "y": 330, "size": 30, "align": "center", "visible": True},
        "programme_name": {"x": 396, "y": 255, "size": 20, "align": "center", "visible": True},
        "completion_date": {"x": 396, "y": 195, "size": 13, "align": "center", "visible": True},
        "final_grade": {"x": 396, "y": 165, "size": 13, "align": "center", "visible": True},
        "cert_no": {"x": 396, "y": 60, "size": 11, "align": "center", "visible": True},
        "issuer": {"x": 640, "y": 60, "size": 11, "align": "center", "visible": True},
        "qr": {"x": 70, "y": 55, "size": 90, "align": "left", "visible": True},
    },
}

PRINT_FIELD_KEYS = [
    "heading",
    "institute_name",
    "student_name",
    "programme_name",
    "completion_date",
    "final_grade",
    "cert_no",
    "issuer",
]


def merge_template(stored: dict | None) -> dict:
    """Stored template doc merged over defaults (per-field partial updates OK)."""
    tpl = {k: {**v} for k, v in DEFAULT_PRINT_TEMPLATE.items()}
    tpl["fields"] = {k: {**v} for k, v in DEFAULT_PRINT_TEMPLATE["fields"].items()}
    if not stored:
        return tpl
    page = stored.get("page") or {}
    tpl["page"]["width"] = float(page.get("width") or PAGE_W)
    tpl["page"]["height"] = float(page.get("height") or PAGE_H)
    for key, vals in (stored.get("fields") or {}).items():
        base = tpl["fields"].get(key, {"x": 396, "y": 300, "size": 14, "align": "center", "visible": True})
        tpl["fields"][key] = {**base, **{k: v for k, v in vals.items() if v is not None}}
    return tpl


def _fmt_date(value) -> str:
    if isinstance(value, datetime):
        return value.strftime("%d %B %Y")
    if isinstance(value, date):
        return value.strftime("%d %B %Y")
    return str(value or "")


def build_print_values(doc: dict, institute_name: str, issuer: str) -> dict:
    """Resolve displayed strings for print mode — per-cert `print_values` override defaults."""
    overrides = doc.get("print_values") or {}
    final_grade = doc.get("final_grade")
    grade_str = f"{final_grade}%" if final_grade is not None else "—"
    defaults = {
        "heading": "CERTIFICATE OF COMPLETION",
        "institute_name": institute_name,
        "student_name": doc.get("student_name") or "",
        "programme_name": doc.get("certificate_title") or doc.get("programme_name") or "",
        "completion_date": _fmt_date(doc.get("completion_date")),
        "final_grade": f"Final Grade: {grade_str}",
        "cert_no": f"Registration No: {doc.get('cert_no') or ''}",
        "issuer": f"Authorized by: {issuer}" if issuer else "",
    }
    for key in PRINT_FIELD_KEYS:
        if overrides.get(key):
            defaults[key] = overrides[key]
    return defaults


def generate_qr_image(verify_url: str) -> bytes:
    qr = qrcode.QRCode(version=None, box_size=10, border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(verify_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _draw_text(c: canvas.Canvas, field: dict, text: str, default_align: str = "center") -> None:
    align = field.get("align") or default_align
    c.setFillColor(HexColor("#111827"))
    c.setFont("Helvetica-Bold" if field.get("bold") else "Helvetica", float(field.get("size") or 14))
    x, y = float(field.get("x", 0)), float(field.get("y", 0))
    if align == "center":
        c.drawCentredString(x, y, text)
    elif align == "right":
        c.drawRightString(x, y, text)
    else:
        c.drawString(x, y, text)


def generate_certificate_print_pdf(
    *,
    values: dict,
    template: dict,
    qr_image: bytes | None = None,
    verify_url: str = "",
) -> bytes:
    """White fill-in certificate positioned by the admin-configured template —
    align field positions with a physical pre-printed certificate."""
    fields = (template or DEFAULT_PRINT_TEMPLATE)["fields"]
    page = (template or DEFAULT_PRINT_TEMPLATE).get("page") or {"width": PAGE_W, "height": PAGE_H}
    w, h = float(page.get("width") or PAGE_W), float(page.get("height") or PAGE_H)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(w, h))
    # White sheet only — the pre-printed paper supplies any artwork/border.
    c.setFillColor(white)
    c.rect(0, 0, w, h, fill=1, stroke=0)

    for key in PRINT_FIELD_KEYS:
        field = fields.get(key) or {}
        if not field.get("visible", True):
            continue
        text = str(values.get(key) or "")
        if text:
            _draw_text(c, field, text)

    qr_field = fields.get("qr") or {}
    if qr_field.get("visible", True) and qr_image:
        size = float(qr_field.get("size") or 90)
        c.drawImage(ImageReader(io.BytesIO(qr_image)), float(qr_field.get("x", 40)), float(qr_field.get("y", 40)), width=size, height=size)
        if verify_url:
            c.setFillColor(HexColor("#374151"))
            c.setFont("Helvetica", 7)
            c.drawString(float(qr_field.get("x", 40)), float(qr_field.get("y", 40)) - 10, verify_url)

    c.showPage()
    c.save()
    return buf.getvalue()


INFO = HexColor("#3A4354")
NAVY = HexColor("#102C5C")
FB_BLUE = HexColor("#1877F2")
WA_GREEN = HexColor("#25D366")
YT_RED = HexColor("#FF0000")
BAND = HexColor("#13284D")
GOLD_ICON = HexColor("#E7C46B")


def _icon(
    c: canvas.Canvas,
    kind: str,
    x: float,
    y: float,
    s: float = 6.6,
    colour=None,
    glyph=None,
) -> None:
    """Small contact icons drawn with primitives.

    Without `colour` the brand colours are used. With `colour` (and optional
    `glyph`) the icon is drawn monochrome — used on the navy footer band.
    """
    main = colour or NAVY
    inner = glyph or white
    if kind == "globe":
        c.setStrokeColor(main)
        c.setLineWidth(0.6)
        c.circle(x + s / 2, y + s / 2, s / 2, stroke=1, fill=0)
        c.line(x, y + s / 2, x + s, y + s / 2)
        c.ellipse(x + s * 0.18, y, x + s * 0.82, y + s, stroke=1, fill=0)
    elif kind == "phone":
        c.setStrokeColor(main)
        c.setLineWidth(1.3)
        c.setLineCap(1)
        c.line(x + 1, y + s - 1, x + s - 1, y + 1)
        c.setFillColor(main)
        c.circle(x + 1, y + s - 1, 0.8, stroke=0, fill=1)
        c.circle(x + s - 1, y + 1, 0.8, stroke=0, fill=1)
    elif kind == "whatsapp":
        c.setStrokeColor(main)
        c.setLineWidth(0.8)
        c.circle(x + s / 2, y + s / 2, s / 2, stroke=1, fill=0)
        c.setLineWidth(1.0)
        c.setLineCap(1)
        c.line(x + s * 0.30, y + s * 0.72, x + s * 0.72, y + s * 0.30)
    elif kind == "pin":
        c.setFillColor(main)
        c.circle(x + s / 2, y + s * 0.66, s * 0.30, stroke=0, fill=1)
        path = c.beginPath()
        path.moveTo(x + s / 2, y)
        path.lineTo(x + s * 0.20, y + s * 0.50)
        path.lineTo(x + s * 0.80, y + s * 0.50)
        path.close()
        c.drawPath(path, fill=1, stroke=0)
        c.setFillColor(inner)
        c.circle(x + s / 2, y + s * 0.66, s * 0.11, stroke=0, fill=1)
    elif kind == "facebook":
        c.setFillColor(main)
        c.circle(x + s / 2, y + s / 2, s / 2, stroke=0, fill=1)
        c.setFillColor(inner)
        c.setFont("Helvetica-Bold", s * 0.8)
        c.drawCentredString(x + s / 2, y + s * 0.20, "f")
    elif kind == "youtube":
        c.setFillColor(main)
        c.roundRect(x, y + s * 0.18, s, s * 0.64, s * 0.18, stroke=0, fill=1)
        c.setFillColor(inner)
        path = c.beginPath()
        path.moveTo(x + s * 0.38, y + s * 0.28)
        path.lineTo(x + s * 0.38, y + s * 0.72)
        path.lineTo(x + s * 0.74, y + s * 0.50)
        path.close()
        c.drawPath(path, fill=1, stroke=0)


def _draw_contact_footer(c: canvas.Canvas, footer: dict, x0: float = 62, x1: float = 533) -> None:
    """Navy contact band at the bottom of the certificate with white text."""
    items = [
        ("globe", footer.get("web")),
        ("phone", footer.get("hotline")),
        ("whatsapp", footer.get("whatsapp")),
        ("pin", footer.get("address")),
        ("facebook", footer.get("facebook")),
        ("youtube", footer.get("youtube")),
    ]
    entries = [
        (kind, " ".join(str(value).split()))
        for kind, value in items
        if value and str(value).strip()
    ]
    if not entries:
        return

    # band
    c.saveState()
    c.setFillColor(BAND)
    c.setFillAlpha(0.94)
    c.roundRect(52.0, 22.0, 492.0, 24.0, 5.0, stroke=0, fill=1)
    c.restoreState()
    c.setStrokeColor(HexColor("#C9A24B"))
    c.setLineWidth(0.6)
    c.line(56.0, 46.4, 540.0, 46.4)

    icon = 8.2
    gap = 9.0
    size = 8.2
    while size > 5.0:
        total = sum(icon + 2.6 + c.stringWidth(text, "Helvetica", size) + gap for _, text in entries)
        if total <= 470:
            break
        size -= 0.1

    y = 30.5
    cursor = 62.0
    for kind, text in entries:
        _icon(c, kind, cursor, y - 1.2, icon, colour=GOLD_ICON, glyph=BAND)
        cursor += icon + 2.6
        c.setFillColor(white)
        c.setFont("Helvetica", size)
        c.drawString(cursor, y, text)
        cursor += c.stringWidth(text, "Helvetica", size) + gap


def _generate_sample_pdf(
    *,
    cert_no: str,
    student_name: str,
    programme_name: str,
    completion_date: datetime | date | None,
    qr_image: bytes | None,
    footer: dict | None = None,
) -> bytes:
    """Draw the student's details onto the sample certificate artwork (A4 portrait).

    Text positions are expressed in the artwork's pixel grid (1130×1599) and scaled
    to the A4 page, so the layout matches the printed sample exactly.
    """
    w, h = A4
    sx, sy = w / SAMPLE_PX_W, h / SAMPLE_PX_H

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawImage(str(SAMPLE_BG), 0, 0, width=w, height=h)

    # Verification QR — cover the sample QR with a white card + navy frame, then draw it
    qx, qy = 118 * sx, h - 1400 * sy
    qw, qh = 156 * sx, 159 * sy
    if qr_image:
        c.setFillColor(white)
        c.setStrokeColor(HexColor("#102C5C"))
        c.setLineWidth(3)
        c.rect(qx, qy, qw, qh, fill=1, stroke=1)
        pad = 8 * sx
        c.drawImage(
            ImageReader(io.BytesIO(qr_image)),
            qx + pad,
            qy + pad,
            width=qw - 2 * pad,
            height=qh - 2 * pad,
        )

    # Student name (bold serif, centred above the gold rule)
    name_size = 24.0
    while name_size > 13 and c.stringWidth(student_name, "Times-Bold", name_size) > w - 150:
        name_size -= 0.5
    c.setFillColor(HexColor("#141414"))
    c.setFont("Times-Bold", name_size)
    c.drawCentredString(w / 2, h - 854 * sy, student_name)

    # Programme (navy, centred)
    prog_size = 17.0
    while prog_size > 10 and c.stringWidth(programme_name, "Times-Bold", prog_size) > w - 150:
        prog_size -= 0.5
    c.setFillColor(HexColor("#102642"))
    c.setFont("Times-Bold", prog_size)
    c.drawCentredString(w / 2, h - 971 * sy, programme_name)

    # Date + certificate number (bottom-left, matching the sample)
    c.setFillColor(HexColor("#1E1E1E"))
    c.setFont("Times-Roman", 11.5)
    c.drawString(118 * sx, h - 1449 * sy, f"Date of Issue: {_fmt_date(completion_date)}")
    c.drawString(118 * sx, h - 1478 * sy, f"Registration No: {cert_no}")

    # Contact footer, to the right of the QR so nothing overlaps
    if footer:
        _draw_contact_footer(c, footer)

    c.showPage()
    c.save()
    return buf.getvalue()


def generate_certificate_pdf(
    *,
    cert_no: str,
    student_name: str,
    programme_name: str,
    institute_name: str,
    completion_date: datetime | date | None,
    verify_url: str,
    issuer: str = "",
    final_grade: float | None = None,
    qr_image: bytes | None = None,
    footer: dict | None = None,
) -> bytes:
    """Downloadable certificate. Uses the sample artwork when available, otherwise
    falls back to the plain reportlab design."""
    if SAMPLE_BG.exists():
        return _generate_sample_pdf(
            cert_no=cert_no,
            student_name=student_name,
            programme_name=programme_name,
            completion_date=completion_date,
            qr_image=qr_image,
            footer=footer,
        )

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=landscape(letter))
    w, h = landscape(letter)

    c.setFillColor(HexColor("#0f172a"))
    c.rect(0, 0, w, h, fill=1, stroke=0)
    c.setFillColor(HexColor("#1d4ed8"))
    c.rect(20, 20, w - 40, h - 40, fill=0, stroke=1)

    c.setFillColor(HexColor("#f8fafc"))
    c.setFont("Helvetica-Bold", 34)
    c.drawCentredString(w / 2, h - 90, "CERTIFICATE OF COMPLETION")

    c.setFont("Helvetica", 14)
    c.setFillColor(HexColor("#94a3b8"))
    c.drawCentredString(w / 2, h - 125, institute_name)

    c.setFont("Helvetica", 16)
    c.setFillColor(HexColor("#e2e8f0"))
    c.drawCentredString(w / 2, h - 180, "This is to certify that")

    c.setFont("Helvetica-Bold", 30)
    c.setFillColor(HexColor("#fbbf24"))
    c.drawCentredString(w / 2, h - 225, student_name)

    c.setFont("Helvetica", 16)
    c.setFillColor(HexColor("#e2e8f0"))
    c.drawCentredString(w / 2, h - 265, "has successfully completed the programme")

    c.setFont("Helvetica-Bold", 22)
    c.setFillColor(HexColor("#60a5fa"))
    c.drawCentredString(w / 2, h - 305, programme_name)

    date_str = _fmt_date(completion_date)

    c.setFont("Helvetica", 13)
    c.setFillColor(HexColor("#cbd5e1"))
    c.drawCentredString(w / 2, h - 350, f"Completion Date: {date_str}")

    if final_grade is not None:
        c.setFont("Helvetica", 13)
        c.setFillColor(HexColor("#cbd5e1"))
        c.drawCentredString(w / 2, h - 378, f"Final Grade: {final_grade}%")

    c.setFont("Helvetica-Bold", 13)
    c.setFillColor(HexColor("#f8fafc"))
    c.drawCentredString(w / 2, 70, f"Certificate No: {cert_no}")

    if issuer:
        c.setFont("Helvetica", 11)
        c.setFillColor(HexColor("#94a3b8"))
        c.drawCentredString(w / 2, 50, f"Authorized by: {issuer}")

    if qr_image:
        c.drawImage(ImageReader(io.BytesIO(qr_image)), w - 110, 38, width=64, height=64)
        c.setFont("Helvetica", 7)
        c.setFillColor(HexColor("#94a3b8"))
        c.drawCentredString(w - 78, 30, "Scan to verify")
    else:
        c.setFont("Helvetica", 8)
        c.setFillColor(HexColor("#64748b"))
        c.drawCentredString(w / 2, 35, f"Scan QR / visit to verify: {verify_url}")

    c.showPage()
    c.save()
    return buf.getvalue()


async def issue_certificate_assets(system_pdf: bytes, print_pdf: bytes, qr_png: bytes) -> dict:
    """Upload QR + both PDFs. Returns dict of URLs (values may be '' if storage down)."""
    qr_url = await upload_bytes(qr_png, "certificates/qr", "image/png")
    pdf_url = await upload_bytes(system_pdf, "certificates/pdf", "application/pdf")
    print_pdf_url = await upload_bytes(print_pdf, "certificates/print", "application/pdf")
    return {"qr_url": qr_url, "pdf_url": pdf_url, "print_pdf_url": print_pdf_url}





