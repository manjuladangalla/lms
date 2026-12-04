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
SIGNATURE = ASSETS / "signature.png"
SEAL = ASSETS / "seal.png"

NAVY = HexColor("#13284D")
GOLD = HexColor("#B08A3E")
INK = HexColor("#1F2937")
MUTED = HexColor("#5B6577")

W, H = A4
LEFT = 62
RIGHT = W - 62
CONTENT_W = RIGHT - LEFT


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
) -> float:
    c.setFillColor(color)
    c.setFont(font, size)
    for line in _wrap(c, text, font, size, width):
        y -= leading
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
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(W / 2, H - 62, "NEXUS LANGUAGE AND PSYCHOLOGY ACADEMY (PVT) LTD")

    c.setFillColor(MUTED)
    c.setFont("Helvetica", 7.4)
    c.drawCentredString(W / 2, H - 75, "Registered under the Companies Act No. 07 of 2007, Sri Lanka   |   Reg. No: PV 00378862")
    c.drawCentredString(W / 2, H - 86, "No. 150/5/1, Sithumina Mawatha, Godagama, Homagama, Sri Lanka")
    c.drawCentredString(
        W / 2, H - 97,
        "Hotline: 071 352 5575   |   Call & WhatsApp: 077 830 4025   |   Email: nexuslpa@gmail.com   |   web: nexusacademy.lk",
    )

    c.setStrokeColor(GOLD)
    c.setLineWidth(1.6)
    c.line(LEFT, H - 107, RIGHT, H - 107)
    c.setStrokeColor(NAVY)
    c.setLineWidth(0.5)
    c.line(LEFT, H - 110, RIGHT, H - 110)

    # ---------------- reference / date ----------------
    y = H - 128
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
    reg_no = cert.get("student_number") or cert.get("cert_no") or ""
    course = cert.get("certificate_title") or cert.get("programme_name") or ""

    y -= 22
    text = (
        f"This is to certify that {name} (bearing NIC No: {nic}, Registration No: {reg_no}) has "
        f"successfully completed {course} conducted by Nexus Language and Psychology Academy (Pvt) Ltd."
    )
    y = _paragraph(c, text, y) - 8

    y = _paragraph(c, "The course outline was as follows:", y, font="Times-Bold") - 2

    # ---------------- course outline ----------------
    for idx, module in enumerate(modules, start=1):
        title = module.get("module") or ""
        hours = module.get("hours")
        suffix = f"  ({int(hours)} hours)" if hours else ""
        y = _paragraph(c, f"{idx}) {title}{suffix}", y, font="Times-Bold", color=NAVY, leading=12.8)

        for lesson in module.get("lessons") or []:
            y = _paragraph(c, f"•  {lesson}", y, x=LEFT + 16, width=CONTENT_W - 16, leading=11.7)

        for detail in module.get("details") or []:
            y = _paragraph(c, f"•  {detail}", y, x=LEFT + 16, width=CONTENT_W - 16, leading=13)

    total_hours = sum(float(m.get("hours") or 0) for m in modules) or 150
    y -= 4
    y = _paragraph(
        c,
        f"This programme consists of {int(total_hours)} hours of guided theory and practical sessions covering "
        f"Speaking, Listening, Reading, and Writing skills (Effective Date of Completion: "
        f"{_fmt_date(cert.get('completion_date'))}).",
        y,
    ) - 6

    y = _paragraph(c, f"This statement is issued at the request of {name}.", y) - 10

    # ---------------- assessment results ----------------
    grades = {str(m.get("module")): m.get("grade") for m in (cert.get("module_grades") or [])}
    rows = [(m.get("module") or "", m.get("hours"), m.get("grade", grades.get(str(m.get("module"))))) for m in modules]
    rows = [r for r in rows if r[2] is not None]
    if rows:
        y -= 14
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 9.5)
        c.drawString(LEFT, y, "Assessment results")
        c.setStrokeColor(GOLD)
        c.setLineWidth(1)
        c.line(LEFT, y - 4, LEFT + 120, y - 4)

        row_h = 15
        y -= 10
        header_top = y
        c.setFillColor(NAVY)
        c.rect(LEFT, y - row_h, CONTENT_W, row_h, fill=1, stroke=0)
        c.setFillColor(HexColor("#FFFFFF"))
        c.setFont("Helvetica-Bold", 8.4)
        c.drawString(LEFT + 8, y - 11.5, "MODULE")
        c.drawRightString(RIGHT - 58, y - 11.5, "HOURS")
        c.drawRightString(RIGHT - 8, y - 11.5, "RESULT")
        y -= row_h

        for module_title, hours, grade in rows:
            c.setStrokeColor(HexColor("#D6DAE2"))
            c.setLineWidth(0.5)
            c.line(LEFT, y - row_h, RIGHT, y - row_h)
            c.setFillColor(INK)
            c.setFont("Times-Roman", 9.2)
            c.drawString(LEFT + 8, y - 11.5, str(module_title))
            c.setFont("Times-Roman", 9.2)
            c.drawRightString(RIGHT - 58, y - 11.5, f"{int(hours)}" if hours else "—")
            c.setFont("Times-Bold", 9.2)
            c.drawRightString(RIGHT - 8, y - 11.5, f"{grade}%")
            y -= row_h

        if cert.get("final_grade") is not None:
            c.setFillColor(HexColor("#F3F4F6"))
            c.rect(LEFT, y - row_h, CONTENT_W, row_h, fill=1, stroke=0)
            c.setFillColor(NAVY)
            c.setFont("Helvetica-Bold", 8.8)
            c.drawString(LEFT + 8, y - 11.5, "OVERALL")
            c.drawRightString(RIGHT - 8, y - 11.5, f"{cert.get('final_grade')}%")
            y -= row_h

        c.setStrokeColor(NAVY)
        c.setLineWidth(0.8)
        c.rect(LEFT, y, CONTENT_W, header_top - y, fill=0, stroke=1)

    # ---------------- signature block ----------------
    sig_y = 112
    if SEAL.exists():
        c.drawImage(str(SEAL), LEFT + 208, sig_y - 22, width=74, height=74, mask="auto")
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

