"""Academic transcript / course-completion letter on the Nexus letterhead."""
import io
from datetime import date, datetime
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

ASSETS = Path(__file__).resolve().parent.parent / "assets"
LETTERHEAD = ASSETS / "letterhead.jpg"
LOGO = ASSETS / "logo.png"
SIGNATURE = ASSETS / "signature.png"

NAVY = HexColor("#13284D")
GOLD = HexColor("#B08A3E")
INK = HexColor("#1F2937")
MUTED = HexColor("#5B6577")

W, H = A4
LEFT = 62
RIGHT = W - 62
CONTENT_W = RIGHT - LEFT
# header text sits to the right of the logo so they never overlap
HEADER_X = LEFT + 52
HEADER_CX = (HEADER_X + RIGHT) / 2


def _fmt_date(value) -> str:
    if isinstance(value, datetime):
        return value.strftime("%d %B %Y")
    if isinstance(value, date):
        return value.strftime("%d %B %Y")
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%d %B %Y")
        except ValueError:
            return value
    return ""


def _wrap(c: canvas.Canvas, text: str, font: str, size: float, width: float) -> list[str]:
    words = text.split()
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
    return lines


def _paragraph(
    c: canvas.Canvas,
    text: str,
    y: float,
    *,
    font: str = "Times-Roman",
    size: float = 10.5,
    leading: float = 13.8,
    color=INK,
    width: float = CONTENT_W,
    x: float = LEFT,
    justify: bool = False,
) -> float:
    c.setFillColor(color)
    c.setFont(font, size)
    lines = _wrap(c, text, font, size, width)
    space = c.stringWidth(" ", font, size)
    for idx, line in enumerate(lines):
        y -= leading
        if justify and idx < len(lines) - 1:
            words = line.split()
            if len(words) > 1:
                natural = c.stringWidth(" ".join(words), font, size)
                # Skip justification when the line is much shorter than the column
                # (usually because the next word is very long) — avoids huge gaps.
                if natural >= width * 0.86:
                    extra = (width - natural) / (len(words) - 1)
                    cursor = x
                    for w in words:
                        c.drawString(cursor, y, w)
                        cursor += c.stringWidth(w, font, size) + space + extra
                    continue
        c.drawString(x, y, line)
    return y


def generate_transcript_pdf(*, cert: dict, modules: list[dict] | None = None) -> bytes:
    modules = modules or cert.get("module_grades") or []
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)

    # letterhead artwork
    if LETTERHEAD.exists():
        c.drawImage(str(LETTERHEAD), 0, 0, width=W, height=H)

    # ---------------- header ----------------
    if LOGO.exists():
        c.drawImage(str(LOGO), LEFT, H - 98, width=40, height=40, mask="auto")

    name_text = "NEXUS LANGUAGE AND PSYCHOLOGY ACADEMY (PVT) LTD"
    reg_text = "Registered under the Companies Act No. 07 of 2007, Sri Lanka   |   Reg. No: PV 00378862"
    addr_text = "No. 150/5/1, Sithumina Mawatha, Godagama, Homagama, Sri Lanka"
    contact_text = (
        "Hotline: 071 352 5575   |   Call & WhatsApp: 077 830 4025   |   "
        "Email: nexuslpa@gmail.com   |   web: nexusacademy.lk"
    )

    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 14.5)
    c.drawCentredString(HEADER_CX, H - 64, name_text)

    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8.3)
    c.drawCentredString(HEADER_CX, H - 79, reg_text)
    c.drawCentredString(HEADER_CX, H - 91, addr_text)
    c.drawCentredString(HEADER_CX, H - 103, contact_text)

    # Rule runs from the logo's left edge to the end of the widest header line
    widest = max(
        c.stringWidth(name_text, "Helvetica-Bold", 14.5),
        c.stringWidth(reg_text, "Helvetica", 8.3),
        c.stringWidth(addr_text, "Helvetica", 8.3),
        c.stringWidth(contact_text, "Helvetica", 8.3),
    )
    rule_end = min(RIGHT, HEADER_CX + widest / 2)
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.6)
    c.line(LEFT, H - 114, rule_end, H - 114)
    c.setStrokeColor(NAVY)
    c.setLineWidth(0.5)
    c.line(LEFT, H - 117, rule_end, H - 117)

    # ---------------- reference / date ----------------
    y = H - 135
    c.setFillColor(INK)
    c.setFont("Times-Bold", 10)
    c.drawString(LEFT, y, f"Ref. No: {cert.get('cert_no') or ''}")
    c.setFont("Times-Roman", 10)
    c.drawRightString(RIGHT, y, f"Date: {_fmt_date(cert.get('completion_date'))}")

    # ---------------- title ----------------
    y -= 34
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 11.5)
    c.drawCentredString(W / 2, y, "TO WHOM IT MAY CONCERNED")
    c.setStrokeColor(NAVY)
    c.setLineWidth(0.8)
    title_w = c.stringWidth("TO WHOM IT MAY CONCERNED", "Helvetica-Bold", 11.5)
    c.line(W / 2 - title_w / 2, y - 3, W / 2 + title_w / 2, y - 3)

    # ---------------- statement ----------------
    name = cert.get("student_name") or ""
    nic = cert.get("student_nic") or "—"
    reg_no = cert.get("cert_no") or cert.get("student_number") or ""
    course = cert.get("certificate_title") or cert.get("programme_name") or ""

    y -= 22
    text = (
        f"This is to certify that {name} bearing NIC No: {nic}, Registration No: {reg_no} has "
        f"successfully completed {course} conducted by Nexus Language and Psychology Academy (Pvt) Ltd."
    )
    y = _paragraph(c, text, y, justify=True) - 8

    y = _paragraph(c, "The course outline was as follows:", y, font="Times-Bold") - 2

    # ---------------- course outline ----------------
    for idx, module in enumerate(modules, start=1):
        title = module.get("module") or ""
        hours = module.get("hours")
        suffix = ""
        y = _paragraph(c, f"{idx}) {title}{suffix}", y, font="Times-Bold", color=NAVY, leading=13.8)
        y -= 2

        for lesson in module.get("lessons") or []:
            y = _paragraph(c, f"•  {lesson}", y, x=LEFT + 16, width=CONTENT_W - 16, leading=13.8)

        for detail in module.get("details") or []:
            y = _paragraph(c, f"•  {detail}", y, x=LEFT + 16, width=CONTENT_W - 16, leading=13.8)
        y -= 6

    total_hours = sum(float(m.get("hours") or 0) for m in modules) or 150
    y -= 4
    y = _paragraph(
        c,
        f"This programme consists of {int(total_hours)} hours of guided theory and practical sessions covering "
        f"Speaking, Listening, Reading, and Writing skills (Effective Date of Completion: "
        f"{_fmt_date(cert.get('completion_date'))}).",
        y,
        justify=True,
    ) - 6

    y = _paragraph(c, f"This statement is issued at the request of {name}.", y, justify=True) - 10

    # ---------------- signature block ----------------
    sig_y = 112
    if SIGNATURE.exists():
        try:
            img = ImageReader(str(SIGNATURE))
            iw, ih = img.getSize()
            sw = 120
            c.drawImage(img, RIGHT - sw, sig_y + 8, width=sw, height=sw * ih / iw, mask="auto")
        except Exception:
            pass

    c.setStrokeColor(INK)
    c.setLineWidth(0.7)
    c.line(RIGHT - 150, sig_y, RIGHT, sig_y)
    c.setFillColor(INK)
    c.setFont("Times-Bold", 10)
    c.drawCentredString(RIGHT - 75, sig_y - 14, "Upul Dasanayaka")
    c.setFont("Times-Roman", 9)
    c.setFillColor(MUTED)
    c.drawCentredString(RIGHT - 75, sig_y - 26, "Managing Director")

    # QR to the public verification page
    verify_url = cert.get("verify_url") or "https://nexusacademy.lk/verify"
    if verify_url.startswith("/"):
        verify_url = f"https://nexusacademy.lk{verify_url}"
    try:
        from app.services.certificates import generate_qr_image

        qr = generate_qr_image(verify_url)
        c.drawImage(ImageReader(io.BytesIO(qr)), LEFT, 54, width=52, height=52)
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 6.6)
        c.drawString(LEFT, 45, "Scan to verify")
        c.drawString(LEFT, 37, verify_url)
    except Exception:
        pass

    c.setFillColor(MUTED)
    c.setFont("Helvetica", 6.4)
    c.drawCentredString(W / 2, 20, "This transcript is computer generated and can be verified online at nexusacademy.lk/verify")

    c.showPage()
    c.save()
    return buf.getvalue()






