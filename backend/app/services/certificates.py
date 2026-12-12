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
from app.services.textsafe import pdf_safe

# Landscape letter (matches reportlab landscape(letter)) — coordinate space used by
# the admin template designer (frontend preview scales this same box).
PAGE_W, PAGE_H = landscape(letter)

# Cleaned sample certificate artwork (A4 portrait), used for the downloadable PDF.
SAMPLE_BG = Path(__file__).resolve().parent.parent / "assets" / "certificate-blank.jpg"
SEAL = Path(__file__).resolve().parent.parent / "assets" / "certificate-seal.png"
WATERMARK = Path(__file__).resolve().parent.parent / "assets" / "certificate-watermark.png"
LOGO = Path(__file__).resolve().parent.parent / "assets" / "logo.png"
WORDMARK = Path(__file__).resolve().parent.parent / "assets" / "certificate-wordmark.png"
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


MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def format_batch_label(
    name: str | None,
    start_year: int | None,
    start_month: int | None,
    end_year: int | None,
    end_month: int | None,
) -> str:
    """`From January 2026 to December 2026` for the certificate (no "Batch:" prefix)."""
    if not (start_year and start_month and end_year and end_month):
        return ""
    start = f"{MONTH_NAMES[int(start_month) - 1]} {int(start_year)}"
    end = f"{MONTH_NAMES[int(end_month) - 1]} {int(end_year)}"
    return f"from {start} to {end}"


def build_print_values(doc: dict, institute_name: str, issuer: str) -> dict:
    """Resolve displayed strings for print mode — per-cert `print_values` override defaults."""
    overrides = doc.get("print_values") or {}
    final_grade = doc.get("final_grade")
    grade_str = f"{int(final_grade)}%" if final_grade is not None else "—"
    full_name = doc.get("student_name") or ""
    initial_name = (doc.get("student_initial_name") or "").strip()
    cert_name = initial_name if (doc.get("student_name_mode") or "full") == "initial" and initial_name else full_name
    defaults = {
        "heading": "CERTIFICATE OF COMPLETION",
        "institute_name": institute_name,
        "student_name": cert_name,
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
GOLD_ICON = HexColor("#E7C46B")
FOOTER_TEXT = HexColor("#243478")  # dark blue footer text

ASSETS = Path(__file__).resolve().parent.parent / "assets"
_FA_BRANDS = ASSETS / "fonts" / "fa-brands-400.ttf"
_FA_SOLID = ASSETS / "fonts" / "fa-solid-900.ttf"
_CARLITO_BOLD = ASSETS / "fonts" / "Carlito-Bold.ttf"

try:  # icon fonts (bundled, Font Awesome Free)
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if _FA_BRANDS.exists():
        pdfmetrics.registerFont(TTFont("FA-Brands", str(_FA_BRANDS)))
    if _FA_SOLID.exists():
        pdfmetrics.registerFont(TTFont("FA-Solid", str(_FA_SOLID)))
except Exception:  # noqa: BLE001
    pass

FOOTER_FONT = "Helvetica-Bold"
if _CARLITO_BOLD.exists():
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        pdfmetrics.registerFont(TTFont("Carlito-Bold", str(_CARLITO_BOLD)))
        FOOTER_FONT = "Carlito-Bold"  # Calibri-compatible look
    except Exception:  # noqa: BLE001
        FOOTER_FONT = "Helvetica-Bold"

ICON_GLYPHS = {
    "globe": ("FA-Solid", "\uf0ac"),
    "phone": ("FA-Solid", "\uf095"),
    "whatsapp": ("FA-Brands", "\uf232"),
    "pin": ("FA-Solid", "\uf3c5"),
    "facebook": ("FA-Brands", "\uf39e"),
    "youtube": ("FA-Brands", "\uf167"),
}


def _icon(c: canvas.Canvas, kind: str, x: float, y: float, s: float = 8.0, colour=None) -> float:
    """Draw a Font Awesome icon glyph; returns its advance width."""
    spec = ICON_GLYPHS.get(kind)
    if not spec:
        return 0.0
    font, char = spec
    try:
        c.setFillColor(colour or GOLD_ICON)
        c.setFont(font, s)
        c.drawString(x, y, char)
        from reportlab.pdfbase import pdfmetrics

        return pdfmetrics.stringWidth(char, font, s)
    except Exception:  # noqa: BLE001
        return s * 0.8


def _footer_text(c: canvas.Canvas, x: float, y: float, text: str, size: float, scale: float) -> None:
    """Flat dark-blue footer text with letter spacing (no outline)."""
    obj = c.beginText(x, y)
    obj.setHorizScale(scale)
    obj.setFont(FOOTER_FONT, size)
    obj.setCharSpace(0.45)
    obj.setFillColor(FOOTER_TEXT)
    obj.textOut(text)
    c.drawText(obj)


def _footer_icon(c: canvas.Canvas, kind: str, x: float, y: float, size: float) -> float:
    return _icon(c, kind, x, y, size, FOOTER_TEXT)


def _draw_contact_footer(c: canvas.Canvas, footer: dict, x0: float = 62, x1: float = 533) -> None:
    """Two-line contact footer: contact details, then address underneath."""
    line1 = [
        ("globe", footer.get("web")),
        ("phone", footer.get("hotline")),
        ("whatsapp", footer.get("whatsapp")),
    ]
    line2 = [("pin", footer.get("address"))]

    def clean(items):
        return [
            (kind, pdf_safe(" ".join(str(value).split())))
            for kind, value in items
            if value and str(value).strip()
        ]

    entries1 = clean(line1)
    entries2 = clean(line2)
    if not entries1 and not entries2:
        return

    from reportlab.pdfbase import pdfmetrics

    icon_size = 11.5
    gap = 8.0
    size = 11.5
    char_space = 0.45
    span = (x1 - x0) + 8.0

    def draw_line(entries, y: float, font_size: float = size, icon_px: float = icon_size) -> None:
        if not entries:
            return
        icon_width = sum(
            pdfmetrics.stringWidth(ICON_GLYPHS[k][1], ICON_GLYPHS[k][0], icon_px)
            for k, _ in entries
            if k in ICON_GLYPHS
        )
        text_width = sum(c.stringWidth(text, FOOTER_FONT, font_size) for _, text in entries)
        extra_space = char_space * sum(max(0, len(t) - 1) for _, t in entries)
        fixed = icon_width + len(entries) * (3.2 + gap) + extra_space
        scale = max(60.0, min(100.0, ((span - fixed) / text_width) * 100.0)) if text_width else 100.0
        cursor = x0
        for kind, text in entries:
            width = _footer_icon(c, kind, cursor, y, icon_px)
            cursor += width + 3.2
            _footer_text(c, cursor, y, text, font_size, scale)
            cursor += (
                c.stringWidth(text, FOOTER_FONT, font_size) * (scale / 100.0)
                + char_space * max(0, len(text) - 1) * (scale / 100.0)
                + gap
            )

    draw_line(entries1, 38.0)
    draw_line(entries2, 24.0, font_size=10.5, icon_px=10.5)


def _generate_sample_pdf(
    *,
    cert_no: str,
    student_name: str,
    programme_name: str,
    completion_date: datetime | date | None,
    qr_image: bytes | None,
    footer: dict | None = None,
    batch_label: str = "",
    duration_hours: int | None = None,
) -> bytes:
    """Draw the student's details onto the sample certificate artwork (A4 portrait).

    Text positions are expressed in the artwork's pixel grid (1130×1599) and scaled
    to the A4 page, so the layout matches the printed sample exactly.
    """
    w, h = A4
    sx, sy = w / SAMPLE_PX_W, h / SAMPLE_PX_H

    cert_no = pdf_safe(cert_no)
    student_name = pdf_safe(student_name)
    programme_name = pdf_safe(programme_name)
    batch_label = pdf_safe(batch_label)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawImage(str(SAMPLE_BG), 0, 0, width=w, height=h)
    if WATERMARK.exists():
        wm = 470
        c.drawImage(
            str(WATERMARK),
            (565 - wm / 2) * sx,
            h - (860 + wm / 2) * sy,
            width=wm * sx,
            height=wm * sy,
            mask="auto",
        )

    # Branding header: logo + NEXUS wordmark (drawn on the clean background plate)
    if LOGO.exists():
        logo_px = 228
        c.drawImage(
            str(LOGO),
            (565 - logo_px / 2) * sx,
            h - (63 + logo_px) * sy,
            width=logo_px * sx,
            height=logo_px * sy,
            mask="auto",
        )
    if WORDMARK.exists():
        word_w, word_h = 246, 64
        c.drawImage(
            str(WORDMARK),
            (565 - word_w / 2) * sx,
            h - (318 + word_h) * sy,
            width=word_w * sx,
            height=word_h * sy,
            mask="auto",
        )

    # Verification QR — on the right, below the batch dates
    qx, qy = 890 * sx, 1.2 * 28.3464567 + (140 - 159 / 2) * sy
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

    # Institute header lines (drawn dynamically so the width stays balanced)
    c.setFillColor(HexColor("#141414"))
    lang_size = 30.0
    while lang_size > 18 and c.stringWidth("LANGUAGE AND PSYCHOLOGY", "Times-Bold", lang_size) > w - 140:
        lang_size -= 0.5
    c.setFont("Times-Bold", lang_size)
    c.drawCentredString(w / 2, h - 430 * sy, "LANGUAGE AND PSYCHOLOGY")
    c.drawCentredString(w / 2, h - 487 * sy, "ACADEMY")

    # Certificate heading
    c.setFillColor(HexColor("#B08A3E"))
    c.setFont("Times-Bold", 27)
    c.drawCentredString(w / 2, h - 600 * sy, "CERTIFICATE OF COMPLETION")
    c.setFillColor(HexColor("#1E1E1E"))
    c.setFont("Times-Roman", 12.5)
    c.drawCentredString(w / 2, h - 680 * sy, "This is to certify that")

    # Student name (moved up, with its own underline)
    name_size = 21.0
    while name_size > 12 and c.stringWidth(student_name, "Times-Bold", name_size) > w - 150:
        name_size -= 0.5
    c.setFillColor(HexColor("#141414"))
    c.setFont("Times-Bold", name_size)
    c.drawCentredString(w / 2, h - 755 * sy, student_name)
    c.setStrokeColor(HexColor("#B08A3E"))
    c.setLineWidth(1.2)
    c.line(w / 2 - 375 * sx, h - 771 * sy, w / 2 + 375 * sx, h - 771 * sy)

    # Completion wording
    c.setFillColor(HexColor("#1E1E1E"))
    c.setFont("Times-Roman", 12.5)
    c.drawCentredString(w / 2, h - 835 * sy, "has successfully completed the")

    # Programme (navy, centred)
    prog_size = 15.0
    while prog_size > 10 and c.stringWidth(programme_name, "Times-Bold", prog_size) > w - 150:
        prog_size -= 0.5
    c.setFillColor(HexColor("#102642"))
    c.setFont("Times-Bold", prog_size)
    c.drawCentredString(w / 2, h - 885 * sy, programme_name)

    # Skills line
    covering = "Covering the skills of reading, writing, listening, and speaking"
    cover_size = 13.0
    while cover_size > 9 and c.stringWidth(covering, "Times-Italic", cover_size) > w - 120:
        cover_size -= 0.5
    c.setFillColor(HexColor("#333333"))
    c.setFont("Times-Italic", cover_size)
    c.drawCentredString(w / 2, h - 945 * sy, covering)

    # Conducted by + institute
    c.setFillColor(HexColor("#333333"))
    c.setFont("Times-Italic", 12.0)
    c.drawCentredString(w / 2, h - 990 * sy, "conducted by")

    company = "NEXUS LANGUAGE AND PSYCHOLOGY ACADEMY (PRIVATE) LIMITED"
    company_size = 13.0
    while company_size > 8 and c.stringWidth(company, "Times-BoldItalic", company_size) > w - 120:
        company_size -= 0.5
    c.setFillColor(HexColor("#102642"))
    c.setFont("Times-BoldItalic", company_size)
    c.drawCentredString(w / 2, h - 1021 * sy, company)

    # Batch start → end, after the institute name
    if batch_label:
        batch_size = 11.5
        while batch_size > 8 and c.stringWidth(batch_label, "Times-Bold", batch_size) > w - 170:
            batch_size -= 0.25
        c.setFillColor(HexColor("#102642"))
        c.setFont("Times-Bold", batch_size)
        c.drawCentredString(w / 2, h - 1057 * sy, batch_label)

    # Red seal moved to the bottom-left (where the QR used to be)
    if SEAL.exists():
        seal_px = 280
        from reportlab.lib.units import cm

        c.drawImage(
            ImageReader(str(SEAL)),
            (208 - seal_px / 2) * sx,
            1.2 * cm,
            width=seal_px * sx,
            height=seal_px * sy,
            mask="auto",
        )

    # Signatures side-by-side in the centre-bottom area
    def signature(center_px: float, name: str, role: str) -> None:
        x = center_px * sx
        line_y = h - 1368 * sy
        c.setStrokeColor(HexColor("#333333"))
        c.setLineWidth(0.7)
        c.setDash(1, 2.2)
        c.line(x - 85 * sx, line_y, x + 85 * sx, line_y)
        c.setDash()
        c.setFillColor(HexColor("#111111"))
        c.setFont("Times-Bold", 10.6)
        c.drawCentredString(x, line_y - 14, name)
        c.setFillColor(HexColor("#333333"))
        c.setFont("Times-Roman", 9.4)
        c.drawCentredString(x, line_y - 27, role)

    signature(440, "D.L.U.I. Dasanayaka", "Managing Director")
    signature(740, "B.D.J.B. Amarathunge", "Director & Company Secretary")

    # Date + certificate number (bottom-left, matching the sample)
    c.setFillColor(HexColor("#1E1E1E"))
    c.setFont("Times-Roman", 11.5)
    c.drawCentredString(w / 2, h - 1105 * sy, f"Date of Issue: {_fmt_date(completion_date)}")
    c.drawCentredString(w / 2, h - 1133 * sy, f"Registration No: {cert_no}")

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
    batch_label: str = "",
    duration_hours: int | None = None,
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
            batch_label=batch_label,
            duration_hours=duration_hours,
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























