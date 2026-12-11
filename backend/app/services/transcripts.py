"""Academic transcript / course-completion letter on the Nexus letterhead."""
import io
from datetime import date, datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

ASSETS = Path(__file__).resolve().parent.parent / "assets"
LETTERHEAD = ASSETS / "letterhead.jpg"
LOGO = ASSETS / "logo.png"
SIGNATURE = ASSETS / "signature.png"

NAVY = HexColor("#13284D")
GOLD = HexColor("#B08A3E")
INK = HexColor("#1F2937")
MUTED = HexColor("#5B6577")

SYLLABUS = [
    (
        "Spoken English & Interview Skills",
        [
            "Self-introduction and sharing personal or work background clearly",
            "Facing job interviews with confidence and answering common questions",
            "Polite daily communication, greetings, and explaining workplace duties",
        ],
    ),
    (
        "Listening & Understanding",
        [
            "Understanding instructions given by supervisors and managers",
            "Following workplace safety rules, warnings, and daily announcements",
            "Understanding everyday spoken English and responding appropriately",
        ],
    ),
    (
        "Grammar & Professional Communication",
        [
            "Parts of speech, sentence structures, and active/passive voice for clear communication",
            "Tenses (present, past, future) for reporting daily tasks, past experience, and work schedules",
            "Modal verbs (can, could, may, must, should) for polite requests, permission, and safety rules",
            "Question forms, prepositions, and conditional sentences for effective workplace interaction",
            "Essential business and workplace vocabulary, terminology, numbers, time, and dates",
        ],
    ),
    (
        "Practical Reading & Writing",
        [
            "Reading workplace safety signs, notices, labels, and schedules",
            "Filling out basic application forms, personal details, and checklists",
            "Writing short, clear notes, formal emails, and simple workplace messages",
        ],
    ),
]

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
    size: float = 11.0,
    leading: float = 14.5,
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


def _bold(value) -> str:
    return f"<b>{escape(str(value or ''))}</b>"


def _rich(
    c: canvas.Canvas,
    markup: str,
    y: float,
    *,
    width: float = CONTENT_W,
    x: float = LEFT,
    size: float = 11.0,
    leading: float = 14.5,
    color=INK,
    align=TA_LEFT,
) -> float:
    style = ParagraphStyle(
        "transcript-body",
        fontName="Times-Roman",
        fontSize=size,
        leading=leading,
        textColor=color,
        alignment=align,
    )
    paragraph = Paragraph(markup, style)
    _, height = paragraph.wrap(width, 1000)
    paragraph.drawOn(c, x, y - height)
    return y - height


def generate_transcript_pdf(*, cert: dict, modules: list[dict] | None = None) -> bytes:
    modules = modules or cert.get("module_grades") or []
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)

    # letterhead artwork
    if LETTERHEAD.exists():
        c.drawImage(str(LETTERHEAD), 0, 0, width=W, height=H)

    # ---------------- header ----------------
    logo_size = 70
    if LOGO.exists():
        c.drawImage(str(LOGO), LEFT, H - 166, width=logo_size, height=logo_size, mask="auto")

    name_text = "NEXUS LANGUAGE AND PSYCHOLOGY ACADEMY (PVT) LTD"
    reg_text = "Registered under the Companies Act No. 07 of 2007, Sri Lanka   |   Reg. No: PV 00378862"
    addr_text = "No. 150/5/1, Sithumina Mawatha, Godagama, Homagama, Sri Lanka"
    contact_1 = "Hotline: 071 352 5575   |   Call & WhatsApp: 077 830 4025"
    contact_2 = "Email: nexuslpa@gmail.com   |   web: nexusacademy.lk"
    head_cx = W / 2 + 28

    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 12.5)
    c.drawCentredString(head_cx, H - 95, name_text)

    c.setFillColor(MUTED)
    c.setFont("Helvetica-Bold", 9.0)
    c.drawCentredString(head_cx, H - 112, reg_text)
    c.drawCentredString(head_cx, H - 125, addr_text)
    c.drawCentredString(head_cx, H - 138, contact_1)
    c.drawCentredString(head_cx, H - 151, contact_2)

    # Rule across the standard margins, under the header text
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.5)
    c.line(LEFT, H - 164, RIGHT, H - 164)
    c.setStrokeColor(NAVY)
    c.setLineWidth(0.5)
    c.line(LEFT, H - 167, RIGHT, H - 167)

    # ---------------- reference / date ----------------
    y = H - 182
    c.setFillColor(INK)
    c.setFont("Times-Bold", 10)
    c.drawString(LEFT, y, f"Ref. No: {cert.get('cert_no') or ''}")
    c.setFont("Times-Roman", 10)
    c.drawRightString(RIGHT, y, f"Date: {_fmt_date(cert.get('completion_date'))}")

    # ---------------- title ----------------
    y -= 30
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 12.0)
    c.drawCentredString(W / 2, y, "TO WHOM IT MAY CONCERNED")
    c.setStrokeColor(NAVY)
    c.setLineWidth(0.8)
    title_w = c.stringWidth("TO WHOM IT MAY CONCERNED", "Helvetica-Bold", 12.0)
    c.line(W / 2 - title_w / 2, y - 3, W / 2 + title_w / 2, y - 3)

    # ---------------- statement ----------------
    name = cert.get("student_name") or ""
    nic = cert.get("student_nic") or "—"
    reg_no = cert.get("cert_no") or cert.get("student_number") or ""
    course = cert.get("certificate_title") or cert.get("programme_name") or ""
    institute = "Nexus Language and Psychology Academy (Pvt) Ltd"

    y -= 22
    from app.services.certificates import MONTH_NAMES, format_batch_label

    batch_label = format_batch_label(
        cert.get("student_batch_name"),
        cert.get("student_batch_start_year"),
        cert.get("student_batch_start_month"),
        cert.get("student_batch_end_year"),
        cert.get("student_batch_end_month"),
    )
    start_year = cert.get("student_batch_start_year")
    start_month = cert.get("student_batch_start_month")
    end_year = cert.get("student_batch_end_year")
    end_month = cert.get("student_batch_end_month")
    period_range = ""
    if start_year and start_month and end_year and end_month:
        period_range = (
            f"{MONTH_NAMES[int(start_month) - 1]} {int(start_year)} to "
            f"{MONTH_NAMES[int(end_month) - 1]} {int(end_year)}"
        )

    course_text = course if "english" in course.lower() else f"{course} in English"
    statement = (
        f"This is to certify that {_bold(name)} bearing NIC No: {_bold(nic)}, "
        f"Registration No: {_bold(reg_no)} has successfully completed the {_bold(course_text)} "
        f"conducted by {_bold(institute)}"
    )
    if batch_label:
        statement += f" {_bold(batch_label)}"
    statement += "."
    y = _rich(c, statement, y) - 8

    y = _rich(c, "<b>The course outline covered the following areas:</b>", y, align=TA_LEFT) - 2

    # ---------------- course outline (fixed 4-part syllabus) ----------------
    for idx, (title, bullets) in enumerate(SYLLABUS, start=1):
        y = _rich(
            c,
            _bold(f"{idx}) {title}"),
            y,
            size=11.5,
            color=NAVY,
            align=TA_LEFT,
        )
        y -= 2

        for bullet in bullets:
            y = _rich(
                c,
                f"•  {escape(bullet)}",
                y,
                x=LEFT + 16,
                width=CONTENT_W - 16,
                size=10.8,
                leading=14.0,
                align=TA_LEFT,
            )
        y -= 6

    total_hours = sum(float(m.get("hours") or 0) for m in modules)
    if total_hours:
        hours_text = f"{int(round(total_hours))} hour" + ("" if int(round(total_hours)) == 1 else "s")
        period_text = f" (Period: {_bold(period_range)})" if period_range else ""
        y = _rich(
            c,
            f"This programme consists of {_bold(hours_text)} of guided theory and practical sessions covering "
            f"Speaking, Listening, Reading, and Writing skills{period_text}.",
            y,
        ) - 6

    y = _rich(c, f"This statement is issued at the request of {_bold(name)}.", y) - 10

    # ---------------- signature block (blank space for a handwritten signature)
    sig_y = 104
    sig_x0 = LEFT
    sig_x1 = LEFT + 220
    c.setFillColor(INK)
    c.setFont("Times-Bold", 10.5)
    c.drawCentredString((sig_x0 + sig_x1) / 2, sig_y - 14, "D.L.U.I. Dasanayaka")
    c.setFont("Times-Roman", 9.2)
    c.setFillColor(MUTED)
    c.drawCentredString((sig_x0 + sig_x1) / 2, sig_y - 26, "Managing Director")
    c.drawCentredString((sig_x0 + sig_x1) / 2, sig_y - 38, "Nexus Language and Psychology Academy")
    c.drawCentredString((sig_x0 + sig_x1) / 2, sig_y - 49, "(Pvt) Ltd")

    # QR to the public verification page
    verify_url = cert.get("verify_url") or "https://nexusacademy.lk/verify"
    if verify_url.startswith("/"):
        verify_url = f"https://nexusacademy.lk{verify_url}"
    try:
        from app.services.certificates import generate_qr_image

        qr = generate_qr_image(verify_url)
        qr_x = RIGHT - 52
        c.drawImage(ImageReader(io.BytesIO(qr)), qr_x, 54, width=52, height=52)
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 6.6)
        c.drawCentredString(qr_x + 26, 45, "Scan to verify")
        c.setFont("Helvetica", 5.6)
        c.drawRightString(RIGHT, 37, verify_url)
    except Exception:
        pass

    c.setFillColor(MUTED)
    c.setFont("Helvetica", 6.4)
    c.drawCentredString(W / 2, 20, "This transcript is computer generated and can be verified online at nexusacademy.lk/verify")

    c.showPage()
    c.save()
    return buf.getvalue()











