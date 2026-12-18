import io
import random
import zipfile
from datetime import datetime, timezone
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.core.database import get_db
from app.core.deps import get_current_user, require_admin, require_staff
from app.models.common import MessageOut, Page, serialize, serialize_many
from app.models.content import (
    AnswerFileIn,
    ExamIn,
    ExamStartIn,
    GradeAttemptIn,
    ManualResultIn,
    QuestionBulkIn,
    QuestionIn,
    RecordExamResultIn,
    SaveAnswerIn,
    SubmitAttemptIn,
)
from app.models.site import (
    CertificateBulkIssueIn,
    CertificateBulkIn,
    CertificateIssueIn,
    CertificateRegenerateIn,
    CertificateReportIn,
    CertificateTemplateIn,
    CertificateUpdateIn,
    StudentReportIn,
    VerifyOut,
)
from app.services.cache import get_cached, set_cached
from app.core.redis import cache_delete
from app.services.certificates import (
    PRINT_FIELD_KEYS,
    build_print_values,
    format_batch_label,
    generate_certificate_pdf,
    generate_certificate_print_pdf,
    generate_qr_image,
    issue_certificate_assets,
    merge_template,
)
from app.services.certificate_cards import generate_certificate_cards, generate_certificate_cards_docx
from app.services.grading import compute_final_grade, compute_module_grades, compute_totals, grade_question, needs_manual_grade
from app.services.transcripts import generate_transcript_pdf
from app.services.progress import (
    can_access_lesson,
    has_programme_access,
    is_locked,
    lesson_schedule,
    recompute_enrolment_progress,
    recompute_progress_from_marks,
    staff_can_view,
)

router = APIRouter(tags=["learning"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------- Course ownership (admin / creator lecturer only) ----------------

async def _require_programme_owner(db, user: dict, programme_id: str) -> dict:
    from app.routers.content import _is_owner

    programme = await db.programmes.find_one({"_id": programme_id})
    if not programme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Programme not found")
    if not _is_owner(user, programme):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the admin or the lecturer who created this course can manage it")
    return programme


async def _require_exam_owner(db, user: dict, exam_id: str) -> dict:
    exam = await db.exams.find_one({"_id": exam_id})
    if not exam:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Exam not found")
    await _require_programme_owner(db, user, exam["programme_id"])
    return exam


async def _require_attempt_owner(db, user: dict, attempt_id: str) -> dict:
    attempt = await db.exam_attempts.find_one({"_id": attempt_id})
    if not attempt:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attempt not found")
    exam = await db.exams.find_one({"_id": attempt["exam_id"]})
    if exam:
        await _require_programme_owner(db, user, exam["programme_id"])
    return attempt


async def _owned_exam_ids(db, user: dict) -> list[str] | None:
    """Lecturer: exam ids for courses they own; admin → None (everything)."""
    if user.get("role") == "admin":
        return None
    progs = await db.programmes.find({"$or": [{"created_by": None}, {"created_by": user["_id"]}]}).to_list(500)
    if not progs:
        return []
    exams = await db.exams.find({"programme_id": {"$in": [p["_id"] for p in progs]}}).to_list(2000)
    return [e["_id"] for e in exams]


# ---------------- Progress ----------------

@router.post("/progress/complete", response_model=dict)
async def mark_lesson_complete(body: dict, user: dict = Depends(get_current_user)):
    lesson_id = body.get("lesson_id")
    programme_id = body.get("programme_id")
    db = get_db()
    lesson = await db.lessons.find_one({"_id": lesson_id})
    if not lesson:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lesson not found")
    if not await can_access_lesson(db, user, lesson):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this lesson")
    if user.get("role") not in ("admin", "lecturer"):
        schedule = await lesson_schedule(db, lesson)
        if is_locked(schedule):
            opens = schedule["available_at"]
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"Lesson not yet available — opens {opens.strftime('%d %b %Y %H:%M')} UTC",
            )

    existing = await db.lesson_progress.find_one({"user_id": user["_id"], "lesson_id": lesson_id})
    doc = {
        "user_id": user["_id"],
        "lesson_id": lesson_id,
        "programme_id": programme_id or lesson.get("programme_id"),
        "status": "completed",
        "completed_at": _now(),
        "updated_at": _now(),
    }
    if existing:
        await db.lesson_progress.update_one({"_id": existing["_id"]}, {"$set": doc})
    else:
        doc["_id"] = uuid4().hex
        doc["created_at"] = _now()
        await db.lesson_progress.insert_one(doc)

    enrolment = await db.enrolments.find_one({"user_id": user["_id"], "programme_id": lesson["programme_id"]})
    if enrolment:
        await recompute_enrolment_progress(db, enrolment)
        if (enrolment.get("progress_percent") or 0) >= 100:
            await try_auto_issue_certificate(db, user["_id"], lesson["programme_id"])
        return serialize(enrolment)
    return {"status": "ok"}


@router.get("/progress/programme/{pid}")
async def programme_progress(pid: str, user: dict = Depends(get_current_user)):
    db = get_db()
    docs = await db.lesson_progress.find({"user_id": user["_id"], "programme_id": pid}).to_list(length=1000)
    done_ids = [d["lesson_id"] for d in docs if d.get("status") == "completed"]
    enrolment = await db.enrolments.find_one({"user_id": user["_id"], "programme_id": pid})
    return {
        "completed_lesson_ids": done_ids,
        "progress": serialize(enrolment),
    }


# ---------------- Exams (staff CRUD) ----------------

@router.get("/programmes/{pid}/exams")
async def list_programme_exams(pid: str, user: dict = Depends(get_current_user)):
    db = get_db()
    programme = await db.programmes.find_one({"_id": pid})
    if not programme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Programme not found")
    staff_view = staff_can_view(user, programme)
    if not staff_view and not await has_programme_access(db, user, programme):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No access")
    docs = await db.exams.find({"programme_id": pid}).sort("created_at", 1).to_list(length=100)
    out = serialize_many(docs)
    if not staff_view:
        now = _now()
        out = [
            e for e in out
            if e.get("status") == "published"
            and (not e.get("window_start") or e["window_start"] <= now)
            and (not e.get("window_end") or e["window_end"] >= now)
        ]
    for e in out:
        e["question_count"] = await db.questions.count_documents({"exam_id": e["id"]})
        if not staff_view:
            attempts = await db.exam_attempts.count_documents({"exam_id": e["id"], "user_id": user["_id"]})
            e["attempts_used"] = attempts
    return out


@router.post("/programmes/{pid}/exams", response_model=dict)
async def create_exam(pid: str, body: ExamIn, user: dict = Depends(require_staff)):
    db = get_db()
    await _require_programme_owner(db, user, pid)
    doc = body.model_dump()
    doc["_id"] = uuid4().hex
    doc["programme_id"] = pid
    doc["created_at"] = _now()
    await db.exams.insert_one(doc)
    return serialize(doc)


@router.put("/exams/{exam_id}", response_model=dict)
async def update_exam(exam_id: str, body: ExamIn, user: dict = Depends(require_staff)):
    db = get_db()
    await _require_exam_owner(db, user, exam_id)
    doc = await db.exams.find_one({"_id": exam_id})
    data = body.model_dump()
    data["updated_at"] = _now()
    await db.exams.update_one({"_id": exam_id}, {"$set": data})
    doc.update(data)
    return serialize(doc)


@router.delete("/exams/{exam_id}", response_model=MessageOut)
async def delete_exam(exam_id: str, user: dict = Depends(require_staff)):
    db = get_db()
    await _require_exam_owner(db, user, exam_id)
    await db.exams.delete_one({"_id": exam_id})
    await db.questions.delete_many({"exam_id": exam_id})
    return MessageOut(message="Exam deleted")


@router.get("/exams/{exam_id}", response_model=dict)
async def get_exam(exam_id: str, user: dict = Depends(get_current_user)):
    db = get_db()
    doc = await db.exams.find_one({"_id": exam_id})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Exam not found")
    programme = await db.programmes.find_one({"_id": doc.get("programme_id")})
    staff_view = staff_can_view(user, programme or {})
    out = serialize(doc)
    questions = await db.questions.find({"exam_id": exam_id}).sort("sort_order", 1).to_list(length=500)
    if staff_view:
        out["questions"] = serialize_many(questions)
    else:
        out["questions"] = [
            {k: v for k, v in serialize(q).items() if k not in ("correct_answer", "accepted_answers", "explanation")}
            for q in questions
        ]
        out["question_count"] = len(questions)
        if questions:
            out["total_marks"] = sum(float(q.get("marks", 1) or 1) for q in questions)
        # Paper-mode exams keep their configured total marks (no/auto questions)
    return out


@router.post("/exams/{exam_id}/questions", response_model=dict)
async def add_question(exam_id: str, body: QuestionIn, user: dict = Depends(require_staff)):
    db = get_db()
    await _require_exam_owner(db, user, exam_id)
    doc = body.model_dump()
    doc["_id"] = uuid4().hex
    doc["exam_id"] = exam_id
    doc["created_at"] = _now()
    await db.questions.insert_one(doc)
    return serialize(doc)


@router.post("/exams/{exam_id}/questions/bulk", response_model=dict)
async def add_questions_bulk(exam_id: str, body: QuestionBulkIn, user: dict = Depends(require_staff)):
    db = get_db()
    await _require_exam_owner(db, user, exam_id)
    docs = []
    for i, q in enumerate(body.questions):
        d = q.model_dump()
        d["_id"] = uuid4().hex
        d["exam_id"] = exam_id
        d.setdefault("sort_order", i)
        d["created_at"] = _now()
        docs.append(d)
    if docs:
        await db.questions.insert_many(docs)
    return {"inserted": len(docs)}


@router.put("/questions/{question_id}", response_model=dict)
async def update_question(question_id: str, body: QuestionIn, user: dict = Depends(require_staff)):
    db = get_db()
    doc = await db.questions.find_one({"_id": question_id})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found")
    await _require_exam_owner(db, user, doc["exam_id"])
    data = body.model_dump()
    await db.questions.update_one({"_id": question_id}, {"$set": data})
    doc.update(data)
    return serialize(doc)


@router.delete("/questions/{question_id}", response_model=MessageOut)
async def delete_question(question_id: str, user: dict = Depends(require_staff)):
    db = get_db()
    doc = await db.questions.find_one({"_id": question_id})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found")
    await _require_exam_owner(db, user, doc["exam_id"])
    await db.questions.delete_one({"_id": question_id})
    return MessageOut(message="Question deleted")


# ---------------- Exam attempts (student) ----------------

def _sanitize_answers_for_result(attempt: dict, questions: list[dict]) -> dict:
    out = serialize(attempt)
    qmap = {q["_id"]: q for q in questions}
    enriched = []
    for ans in out.get("answers", []):
        q = qmap.get(ans.get("question_id"))
        if q:
            ans["question"] = {k: v for k, v in serialize(q).items() if k != "_id"}
            ans["question"]["id"] = q["_id"]
        enriched.append(ans)
    out["answers"] = enriched
    return out


@router.post("/exams/{exam_id}/start", response_model=dict)
async def start_attempt(exam_id: str, body: ExamStartIn, user: dict = Depends(get_current_user)):
    db = get_db()
    exam = await db.exams.find_one({"_id": exam_id})
    if not exam:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Exam not found")
    programme = await db.programmes.find_one({"_id": exam.get("programme_id")})
    staff_view = staff_can_view(user, programme or {})
    if exam.get("status") != "published" and not staff_view:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Exam not available")
    now = _now()
    if exam.get("window_start") and now < exam["window_start"]:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Exam has not started yet")
    if exam.get("window_end") and now > exam["window_end"]:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Exam window has closed")

    used = await db.exam_attempts.count_documents({"exam_id": exam_id, "user_id": user["_id"]})
    if used >= int(exam.get("max_attempts") or 1) and not staff_view:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Max attempts reached")

    questions = await db.questions.find({"exam_id": exam_id}).to_list(length=500)
    paper_only = exam.get("submission_mode", "online") in ("file", "both")
    if not questions and not paper_only:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Exam has no questions")

    q_total = sum(float(q.get("marks", 1) or 1) for q in questions)
    attempt_total = float(exam.get("total_marks") or 0) if paper_only else q_total
    if not attempt_total:
        attempt_total = q_total

    attempt = {
        "_id": uuid4().hex,
        "exam_id": exam_id,
        "programme_id": exam.get("programme_id"),
        "user_id": user["_id"],
        "enrolment_id": body.enrolment_id,
        "attempt_no": used + 1,
        "started_at": now,
        "submitted_at": None,
        "answers": [],
        "answer_file_url": None,
        "status": "in_progress",
        "auto_score": 0,
        "essay_pending_count": 0,
        "manual_grade": paper_only,
        "total": attempt_total,
        "obtained": None,
        "percentage": None,
        "is_passed": None,
        "graded_by": None,
        "graded_at": None,
        "manual_feedback": None,
        "created_at": now,
    }
    await db.exam_attempts.insert_one(attempt)

    safe_questions = []
    for q in questions:
        s = serialize(q)
        s.pop("correct_answer", None)
        s.pop("accepted_answers", None)
        s.pop("explanation", None)
        safe_questions.append(s)
    if exam.get("shuffle"):
        random.shuffle(safe_questions)

    out = serialize(attempt)
    out["exam"] = serialize(exam)
    out["questions"] = safe_questions
    out["deadline"] = (now.timestamp() + int(exam.get("duration_min") or 30) * 60)
    return out


@router.put("/attempts/{attempt_id}/answer")
async def save_answer(attempt_id: str, body: SaveAnswerIn, user: dict = Depends(get_current_user)):
    db = get_db()
    attempt = await db.exam_attempts.find_one({"_id": attempt_id, "user_id": user["_id"]})
    if not attempt:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attempt not found")
    if attempt["status"] != "in_progress":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Attempt already submitted")
    answers = [a for a in attempt.get("answers", []) if a.get("question_id") != body.question_id]
    answers.append({"question_id": body.question_id, "answer": body.answer})
    await db.exam_attempts.update_one({"_id": attempt_id}, {"$set": {"answers": answers}})
    return {"saved": True}


@router.post("/attempts/{attempt_id}/answer-file", response_model=dict)
async def set_answer_file(attempt_id: str, body: AnswerFileIn, user: dict = Depends(get_current_user)):
    """Attach the uploaded answer paper (student first uploads via POST /upload)."""
    db = get_db()
    attempt = await db.exam_attempts.find_one({"_id": attempt_id, "user_id": user["_id"]})
    if not attempt:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attempt not found")
    if attempt["status"] != "in_progress":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Attempt already submitted")
    url = body.url.strip()
    if not url.startswith(("/media/", "http://", "https://")):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid file URL")
    await db.exam_attempts.update_one({"_id": attempt_id}, {"$set": {"answer_file_url": url}})
    return {"saved": True, "answer_file_url": url}


@router.post("/attempts/{attempt_id}/submit")
async def submit_attempt(attempt_id: str, body: SubmitAttemptIn, user: dict = Depends(get_current_user)):
    db = get_db()
    attempt = await db.exam_attempts.find_one({"_id": attempt_id, "user_id": user["_id"]})
    if not attempt:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attempt not found")
    if attempt["status"] != "in_progress":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Attempt already submitted")

    if body.answers:
        merged = {a["question_id"]: a for a in attempt.get("answers", [])}
        for a in body.answers:
            merged[a.question_id] = {"question_id": a.question_id, "answer": a.answer}
        attempt["answers"] = list(merged.values())

    exam = await db.exams.find_one({"_id": attempt["exam_id"]})
    mode = (exam or {}).get("submission_mode", "online")
    if mode in ("file", "both") and not attempt.get("answer_file_url"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload your answer paper before submitting")

    questions = await db.questions.find({"exam_id": attempt["exam_id"]}).to_list(length=500)
    qmap = {q["_id"]: q for q in questions}
    graded_answers = []
    auto_score = 0.0
    pending = 0
    for ans in attempt.get("answers", []):
        q = qmap.get(ans.get("question_id"))
        if not q:
            continue
        awarded, feedback = grade_question(q, ans.get("answer"))
        if feedback == "pending":
            pending += 1
        else:
            auto_score += awarded
        graded_answers.append({
            "question_id": ans["question_id"],
            "answer": ans.get("answer"),
            "awarded_marks": awarded,
            "feedback": feedback,
        })
    totals = compute_totals({"answers": graded_answers}, questions)
    has_manual = pending > 0 or mode in ("file", "both")
    status_ = "grading" if has_manual else "graded"
    obtained = auto_score
    total_final = totals["total"] or float((exam or {}).get("total_marks") or 0)
    percentage = round((obtained / total_final) * 100, 2) if total_final else 0
    update = {
        "answers": graded_answers,
        "submitted_at": _now(),
        "status": status_,
        "auto_score": auto_score,
        "essay_pending_count": pending,
        "manual_grade": mode in ("file", "both"),
        "total": total_final,
        "obtained": obtained,
        "percentage": percentage,
        "is_passed": (not has_manual) and exam is not None and obtained >= float(exam.get("pass_marks") or 0),
    }
    await db.exam_attempts.update_one({"_id": attempt_id}, {"$set": update})
    attempt.update(update)
    questions = await db.questions.find({"exam_id": attempt["exam_id"]}).to_list(length=500)
    if attempt.get("programme_id") and attempt.get("status") in ("graded", "published"):
        await try_auto_issue_certificate(db, attempt["user_id"], attempt["programme_id"])
    return _sanitize_answers_for_result(attempt, questions)


@router.get("/attempts/mine")
async def my_attempts(user: dict = Depends(get_current_user)):
    db = get_db()
    docs = await db.exam_attempts.find({"user_id": user["_id"]}).sort("created_at", -1).to_list(length=200)
    out = serialize_many(docs)
    for a in out:
        exam = await db.exams.find_one({"_id": a["exam_id"]})
        a["exam"] = {"id": exam["_id"], "title": exam["title"], "pass_marks": exam.get("pass_marks")} if exam else None
        if a.get("programme_id"):
            prog = await db.programmes.find_one({"_id": a["programme_id"]})
            a["programme"] = {"id": prog["_id"], "title": prog["title"]} if prog else None
    return out


@router.get("/attempts/{attempt_id}")
async def get_attempt(attempt_id: str, user: dict = Depends(get_current_user)):
    db = get_db()
    attempt = await db.exam_attempts.find_one({"_id": attempt_id})
    if not attempt:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attempt not found")
    exam_for_view = await db.exams.find_one({"_id": attempt["exam_id"]})
    programme_for_view = await db.programmes.find_one({"_id": (exam_for_view or {}).get("programme_id")})
    is_staff = staff_can_view(user, programme_for_view or {})
    if not is_staff and attempt["user_id"] != user["_id"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your attempt")
    questions = await db.questions.find({"exam_id": attempt["exam_id"]}).to_list(length=500)
    out = _sanitize_answers_for_result(attempt, questions)
    exam = exam_for_view
    out["exam"] = serialize(exam) if exam else None
    if not is_staff and out["status"] in ("in_progress",):
        for ans in out.get("answers", []):
            if ans.get("question"):
                ans["question"].pop("correct_answer", None)
                ans["question"].pop("accepted_answers", None)
    if out.get("user_id"):
        student = await db.users.find_one({"_id": out["user_id"]})
        out["student"] = {"id": student["_id"], "name": student["name"], "email": student["email"]} if student else None
    return out


@router.get("/attempts", response_model=Page[dict])
async def list_attempts_for_staff(
    user: dict = Depends(require_staff),
    exam_id: str | None = None,
    status_: str | None = None,
    page: int = 1,
    size: int = 20,
):
    db = get_db()
    query: dict = {}
    if status_:
        query["status"] = status_
    owned = await _owned_exam_ids(db, user)
    if owned is not None:
        if exam_id and exam_id not in owned:
            return Page[dict](items=[], total=0, page=page, size=size)
        query["exam_id"] = {"$in": owned}
    elif exam_id:
        query["exam_id"] = exam_id
    total = await db.exam_attempts.count_documents(query)
    cursor = db.exam_attempts.find(query).sort("created_at", -1).skip((page - 1) * size).limit(size)
    items = serialize_many(await cursor.to_list(length=size))
    for a in items:
        u = await db.users.find_one({"_id": a["user_id"]})
        e = await db.exams.find_one({"_id": a["exam_id"]})
        a["student"] = {"id": u["_id"], "name": u["name"], "email": u["email"]} if u else None
        a["exam"] = {"id": e["_id"], "title": e["title"]} if e else None
    return Page[dict](items=items, total=total, page=page, size=size)


@router.get("/programmes/{pid}/results")
async def programme_results(pid: str, staff: dict = Depends(require_staff)):
    """Roster + modules + manually recorded results for the programme."""
    db = get_db()
    programme = await _require_programme_owner(db, staff, pid)
    subjects = await db.subjects.find({"programme_id": programme["_id"]}).sort("sort_order", 1).to_list(100)
    enrols = await db.enrolments.find({"programme_id": programme["_id"], "status": "active"}).to_list(2000)
    uids = list({e["user_id"] for e in enrols if e.get("user_id")})
    users = await db.users.find({"_id": {"$in": uids}}).to_list(len(uids)) if uids else []
    manual = await db.manual_results.find({"programme_id": programme["_id"]}).to_list(5000)
    by_key = {(m["user_id"], m["subject_id"]): m.get("score") for m in manual}

    modules = [
        {"id": s["_id"], "title": s.get("title"), "hours": s.get("hours")}
        for s in subjects
    ]
    students = []
    for u in users:
        students.append(
            {
                "id": u["_id"],
                "name": u.get("name"),
                "student_number": u.get("student_number"),
                "scores": {s["_id"]: by_key.get((u["_id"], s["_id"])) for s in subjects},
            }
        )
    students.sort(key=lambda x: (x["name"] or "").lower())
    return {"programme": {"id": programme["_id"], "title": programme.get("title")}, "modules": modules, "students": students}


@router.put("/programmes/{pid}/results")
async def record_manual_result(pid: str, body: ManualResultIn, staff: dict = Depends(require_staff)):
    """Record (or correct) a student's module result without an online submission."""
    db = get_db()
    programme = await _require_programme_owner(db, staff, pid)
    student = await db.users.find_one({"_id": body.user_id})
    subject = await db.subjects.find_one({"_id": body.subject_id, "programme_id": programme["_id"]})
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    if not subject:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Module does not belong to this programme")
    enrolment = await db.enrolments.find_one({"user_id": body.user_id, "programme_id": programme["_id"]})
    if not enrolment:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Student is not enrolled in this programme")

    now = _now()
    await db.manual_results.update_one(
        {"user_id": body.user_id, "programme_id": programme["_id"], "subject_id": body.subject_id},
        {
            "$set": {
                "score": float(body.score),
                "recorded_by": staff["_id"],
                "recorded_by_name": staff.get("name"),
                "updated_at": now,
            },
            "$setOnInsert": {"_id": uuid4().hex, "created_at": now},
        },
        upsert=True,
    )
    await recompute_progress_from_marks(db, body.user_id, programme["_id"])
    try:
        await try_auto_issue_certificate(db, body.user_id, programme["_id"])
    except Exception:  # noqa: BLE001 — never block the result on certificate generation
        pass

    # If a certificate already exists, refresh its stored grade + module results
    cert = await db.certificates.find_one({"user_id": body.user_id, "programme_id": programme["_id"]})
    if cert:
        try:
            grade = await compute_final_grade(db, body.user_id, programme["_id"])
            modules = await compute_module_grades(db, body.user_id, programme["_id"])
            update_cert = {"final_grade": grade["final_grade"], "pass_percent": grade["pass_percent"]}
            if modules:
                update_cert["module_grades"] = modules
            await db.certificates.update_one({"_id": cert["_id"]}, {"$set": update_cert})
            cert.update(update_cert)
            await _refresh_verify_cache(db, cert)
        except Exception:  # noqa: BLE001
            pass

    return {"ok": True, "user_id": body.user_id, "subject_id": body.subject_id, "score": body.score}


@router.delete("/programmes/{pid}/results")
async def clear_manual_result(
    pid: str,
    user_id: str = Query(...),
    subject_id: str = Query(...),
    staff: dict = Depends(require_staff),
):
    db = get_db()
    programme = await _require_programme_owner(db, staff, pid)
    result = await db.manual_results.delete_one(
        {"user_id": user_id, "programme_id": programme["_id"], "subject_id": subject_id}
    )
    await _refresh_certificate_grades(db, user_id, programme["_id"])
    return {"ok": True, "deleted": result.deleted_count}


@router.get("/grading/queue", response_model=Page[dict])
async def grading_queue(user: dict = Depends(require_staff), page: int = 1, size: int = 20):
    db = get_db()
    query = {
        "status": {"$in": ["grading", "submitted"]},
        "$or": [{"essay_pending_count": {"$gt": 0}}, {"manual_grade": True}],
    }
    owned = await _owned_exam_ids(db, user)
    if owned is not None:
        query["exam_id"] = {"$in": owned}
    total = await db.exam_attempts.count_documents(query)
    cursor = db.exam_attempts.find(query).sort("submitted_at", 1).skip((page - 1) * size).limit(size)
    items = serialize_many(await cursor.to_list(length=size))
    for a in items:
        u = await db.users.find_one({"_id": a["user_id"]})
        e = await db.exams.find_one({"_id": a["exam_id"]})
        a["student"] = {"id": u["_id"], "name": u["name"]} if u else None
        a["exam"] = {"id": e["_id"], "title": e["title"]} if e else None
    return Page[dict](items=items, total=total, page=page, size=size)


@router.post("/attempts/{attempt_id}/grade")
async def grade_attempt(attempt_id: str, body: GradeAttemptIn, staff: dict = Depends(require_staff)):
    db = get_db()
    attempt = await _require_attempt_owner(db, staff, attempt_id)
    exam = await db.exams.find_one({"_id": attempt["exam_id"]})
    answers = attempt.get("answers", [])

    if body.total_awarded is not None:
        # Manual paper grading: overall total marks + feedback (file/both mode)
        total = float((exam or {}).get("total_marks") or attempt.get("total") or 0) or 1
        obtained = min(float(body.total_awarded), total)
        percentage = round((obtained / total) * 100, 2)
        passed = obtained >= float((exam or {}).get("pass_marks") or 0)
        new_status = "published" if body.publish else "graded"
        update = {
            "obtained": obtained,
            "total": total,
            "percentage": percentage,
            "is_passed": passed,
            "manual_feedback": body.feedback or "",
            "essay_pending_count": 0,
            "status": new_status,
            "graded_by": staff["_id"],
            "graded_at": _now(),
        }
        await db.exam_attempts.update_one({"_id": attempt_id}, {"$set": update})
        attempt.update(update)
        questions = await db.questions.find({"exam_id": attempt["exam_id"]}).to_list(length=500)
        if attempt.get("programme_id") and new_status in ("graded", "published"):
            await try_auto_issue_certificate(db, attempt["user_id"], attempt["programme_id"])
        return _sanitize_answers_for_result(attempt, questions)

    if attempt.get("manual_grade") and not answers and body.total_awarded is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Enter total marks for this paper attempt")

    grade_map = {g.question_id: g for g in body.grades}
    remaining_pending = 0
    for ans in answers:
        g = grade_map.get(ans.get("question_id"))
        if g is not None:
            ans["awarded_marks"] = float(ans.get("awarded_marks") or 0) + g.awarded_marks
            ans["feedback"] = g.feedback or "Graded"
            q = await db.questions.find_one({"_id": ans["question_id"]})
            if q:
                ans["awarded_marks"] = min(g.awarded_marks, float(q.get("marks", 1) or 1))
        elif ans.get("feedback") == "pending":
            remaining_pending += 1

    obtained = sum(float(a.get("awarded_marks") or 0) for a in answers)
    exam = await db.exams.find_one({"_id": attempt["exam_id"]})
    total = float(exam.get("total_marks") or attempt.get("total") or 1)
    if not total:
        questions = await db.questions.find({"exam_id": attempt["exam_id"]}).to_list(length=500)
        total = sum(float(q.get("marks", 1) or 1) for q in questions) or 1
    percentage = round((obtained / total) * 100, 2)
    passed = obtained >= float(exam.get("pass_marks") or 0) if exam else False

    if remaining_pending > 0:
        new_status = "grading"
    elif body.publish:
        new_status = "published"
    else:
        new_status = "graded"

    update = {
        "answers": answers,
        "essay_pending_count": remaining_pending,
        "obtained": obtained,
        "total": total,
        "percentage": percentage,
        "is_passed": passed,
        "status": new_status,
        "graded_by": staff["_id"],
        "graded_at": _now(),
    }
    await db.exam_attempts.update_one({"_id": attempt_id}, {"$set": update})
    attempt.update(update)
    questions = await db.questions.find({"exam_id": attempt["exam_id"]}).to_list(length=500)
    if attempt.get("programme_id") and new_status in ("graded", "published"):
        await try_auto_issue_certificate(db, attempt["user_id"], attempt["programme_id"])
    return _sanitize_answers_for_result(attempt, questions)


@router.post("/attempts/{attempt_id}/publish", response_model=MessageOut)
async def publish_result(attempt_id: str, user: dict = Depends(require_staff)):
    db = get_db()
    await _require_attempt_owner(db, user, attempt_id)
    result = await db.exam_attempts.update_one(
        {"_id": attempt_id, "status": {"$in": ["graded", "grading"]}},
        {"$set": {"status": "published"}},
    )
    if result.matched_count == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Attempt cannot be published")
    return MessageOut(message="Result published")


# ---------------- Certificates ----------------

def _abs_verify_url(verify_path: str) -> str:
    from app.core.config import settings

    base = (settings.public_api_url or "").rstrip("/")
    return f"{base}{verify_path}" if base else verify_path


def _verify_page_url(settings_doc: dict) -> str:
    """Full URL of the public verification page (used in QR codes)."""
    from app.core.config import settings

    root = (settings_doc.get("site_url") or settings.public_api_url or "").strip().rstrip("/")
    if root.endswith("/api/v1"):
        root = root[: -len("/api/v1")]
    return f"{root}/verify" if root else "/verify"


def _qr_verify_url(base: str, cert_no: str) -> str:
    """Verification page URL that pre-fills and submits the certificate number."""
    clean = (cert_no or "").strip()
    if not clean:
        return base
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}cert_no={quote(clean, safe='')}"


def _certificate_footer(settings_doc: dict) -> dict:
    """Contact strip printed at the bottom of certificates."""

    def clean(value) -> str:
        # Addresses are often typed on several lines — collapse to one line.
        return " ".join(str(value or "").split())

    web = clean(settings_doc.get("site_url"))
    for prefix in ("https://", "http://"):
        if web.startswith(prefix):
            web = web[len(prefix):]
    return {
        "web": web.rstrip("/"),
        "hotline": clean(settings_doc.get("hotline") or settings_doc.get("contact_phone")),
        "whatsapp": clean(settings_doc.get("whatsapp_number")),
        "address": clean(settings_doc.get("address")),
        "facebook": clean(settings_doc.get("fb_page_name")),
        "youtube": clean(settings_doc.get("youtube_channel_name")),
    }


async def _get_print_template(db) -> dict:
    stored = await db.settings.find_one({"_id": "certificate_print"})
    return merge_template(stored)


def _certificate_batch_label(doc: dict) -> str:
    return format_batch_label(
        doc.get("student_batch_name"),
        doc.get("student_batch_start_year"),
        doc.get("student_batch_start_month"),
        doc.get("student_batch_end_year"),
        doc.get("student_batch_end_month"),
    )


def _certificate_duration_hours(doc: dict) -> int | None:
    hours = sum(float(m.get("hours") or 0) for m in (doc.get("module_grades") or []))
    return int(round(hours)) if hours > 0 else None


def _registration_sort_key(row: dict):
    reg = str(row.get("registration_no") or row.get("student_number") or "").strip()
    return (0, reg) if reg else (1, "")


def _date_text(value) -> str:
    if not value:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d %B %Y")
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).strftime("%d %B %Y")
    except (TypeError, ValueError):
        return str(value)


def _datetime_text(value) -> str:
    if not value:
        return ""
    if not isinstance(value, datetime):
        try:
            value = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return str(value)
    return value.strftime("%d %B %Y, %I:%M %p")


def _user_batch_label(user: dict) -> str:
    return format_batch_label(
        user.get("batch_name"),
        user.get("batch_start_year"),
        user.get("batch_start_month"),
        user.get("batch_end_year"),
        user.get("batch_end_month"),
    )


async def _refresh_verify_cache(db, doc: dict) -> None:
    payload = serialize(doc)
    payload.pop("qr_token", None)
    valid = doc.get("status") != "revoked"
    await set_cached(
        f"verify:{doc['cert_no']}",
        {"valid": valid, "certificate": payload, "message": "Certificate is valid" if valid else "Certificate revoked"},
        ttl=600,
    )

async def _eligibility(db, user_id: str, programme_id: str) -> tuple[bool, str, dict | None]:
    enrolment = await db.enrolments.find_one({"user_id": user_id, "programme_id": programme_id})
    if not enrolment:
        return False, "Not enrolled", None
    updated = await recompute_progress_from_marks(db, user_id, programme_id)
    if updated:
        enrolment = updated
    if enrolment.get("progress_percent", 0) < 100:
        return False, "Programme not completed", enrolment
    programme = await db.programmes.find_one({"_id": programme_id})
    grade = await compute_final_grade(db, user_id, programme_id)
    if not grade["passed"]:
        return (
            False,
            f"Final grade {grade['final_grade']}% below pass mark {grade['pass_percent']}%",
            enrolment,
        )
    if programme and programme.get("final_exam_required"):
        final = await db.exams.find_one({"programme_id": programme_id, "type": "final"})
        if final:
            passed = await db.exam_attempts.find_one(
                {"exam_id": final["_id"], "user_id": user_id, "is_passed": True, "status": {"$in": ["graded", "published"]}}
            )
            if not passed:
                return False, "Final exam not passed", enrolment
    existing = await db.certificates.find_one({"user_id": user_id, "programme_id": programme_id})
    return True, "Eligible", existing or enrolment


async def _issue_certificate_for(
    db,
    user_id: str,
    programme_id: str,
    issued_by: str,
    completion_date: datetime | None = None,
) -> dict:
    """Shared issuance used by admin endpoint and auto-issue."""
    existing = await db.certificates.find_one({"user_id": user_id, "programme_id": programme_id})
    if existing:
        if completion_date is not None:
            # Explicit date supplied — apply it to the existing certificate too
            await db.certificates.update_one(
                {"_id": existing["_id"]}, {"$set": {"completion_date": completion_date}}
            )
            existing["completion_date"] = completion_date
        return serialize(existing)
    eligible, reason, enrolment = await _eligibility(db, user_id, programme_id)
    if not eligible:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, reason)

    student = await db.users.find_one({"_id": user_id})
    programme = await db.programmes.find_one({"_id": programme_id})
    if not student or not programme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student or programme not found")

    student_number = (student.get("student_number") or "").strip()
    if student_number and not student_number.upper().startswith("STU-"):
        # The student number is the source of truth — the certificate uses it.
        cert_no = student_number
    else:
        year = datetime.now().year
        prefix = f"NLPA/{year}/ENG/"
        certs = await db.certificates.find(
            {"cert_no": {"$regex": f"^{prefix}"}}, {"cert_no": 1}
        ).to_list(50000)
        users = await db.users.find(
            {"student_number": {"$regex": f"^{prefix}"}}, {"student_number": 1}
        ).to_list(50000)
        tails = []
        for item in list(certs) + list(users):
            raw = str(item.get("cert_no") or item.get("student_number") or "")
            tail = raw.rsplit("/", 1)[-1]
            if tail.isdigit():
                tails.append(tail)
        width = max((len(t) for t in tails), default=4)
        seq = (max((int(t) for t in tails), default=0) + 1)
        cert_no = f"{prefix}{seq:0{width}d}"
        await db.users.update_one(
            {"_id": user_id}, {"$set": {"student_number": cert_no, "updated_at": _now()}}
        )
        student["student_number"] = cert_no

    settings_doc = await db.settings.find_one({"_id": "institute"}) or {}
    institute_name = settings_doc.get("site_name", "Nexus Language and Pshychology Academy")
    issuer = settings_doc.get("certificate_issuer") or institute_name
    verify_url = _verify_page_url(settings_doc)
    # Date of issue = supplied date, otherwise the day the certificate is first generated.
    completion = completion_date or _now()
    grade = await compute_final_grade(db, user_id, programme_id)
    module_grades = await compute_module_grades(db, user_id, programme_id)
    certificate_title = (programme.get("certificate_title") or "").strip() or programme["title"]

    doc = {
        "_id": uuid4().hex,
        "cert_no": cert_no,
        "qr_token": uuid4().hex,
        "user_id": user_id,
        "programme_id": programme_id,
        "student_name": student["name"],
        "student_initial_name": (student.get("initial_name") or "").strip() or None,
        "student_name_mode": student.get("certificate_name_mode") or "full",
        "student_batch_name": student.get("batch_name"),
        "student_batch_start_year": student.get("batch_start_year"),
        "student_batch_start_month": student.get("batch_start_month"),
        "student_batch_end_year": student.get("batch_end_year"),
        "student_batch_end_month": student.get("batch_end_month"),
        "student_number": cert_no,
        "student_nic": student.get("nic_number"),
        "student_passport": student.get("passport_number"),
        "student_address": student.get("address"),
        "student_city": student.get("city"),
        "student_district": student.get("district"),
        "student_country": student.get("country"),
        "student_avatar_url": student.get("avatar_url"),
        "programme_name": programme["title"],
        "certificate_title": certificate_title,
        "module_grades": module_grades,
        "programme_type": programme.get("type"),
        "completion_date": completion,
        "final_grade": grade["final_grade"],
        "pass_percent": grade["pass_percent"],
        "status": "issued",
        "pdf_url": None,
        "qr_url": None,
        "verify_url": verify_url,
        "issued_by": issued_by,
        "issued_at": _now(),
    }

    doc["verify_url"] = verify_url
    doc["print_values"] = {}
    doc["print_pdf_url"] = None

    abs_verify = _abs_verify_url(verify_url) if verify_url.startswith("/") else verify_url
    try:
        values = build_print_values(doc, institute_name, issuer)
        template = await _get_print_template(db)
        qr_png = generate_qr_image(_qr_verify_url(abs_verify, cert_no))
        system_pdf = generate_certificate_pdf(
            cert_no=cert_no,
            student_name=values["student_name"],
            programme_name=values["programme_name"],
            institute_name=institute_name,
            completion_date=completion,
            verify_url=abs_verify,
            issuer=issuer,
            final_grade=grade["final_grade"],
            qr_image=qr_png,
            footer=_certificate_footer(settings_doc),
            batch_label=_certificate_batch_label(doc),
            duration_hours=_certificate_duration_hours(doc),
        )
        print_pdf = generate_certificate_print_pdf(
            values=values, template=template, qr_image=qr_png, verify_url=abs_verify
        )
        assets = await issue_certificate_assets(system_pdf, print_pdf, qr_png)
        doc["qr_url"] = assets["qr_url"] or None
        doc["pdf_url"] = assets["pdf_url"] or None
        doc["print_pdf_url"] = assets["print_pdf_url"] or None
    except Exception as exc:  # noqa: BLE001 — issuance must never fail on storage/PDF errors
        print(f"[cert] asset generation failed for {cert_no}: {exc}")

    await db.certificates.insert_one(doc)
    if enrolment and not enrolment.get("certificate_id"):
        await db.enrolments.update_one({"_id": enrolment["_id"]}, {"$set": {"certificate_id": doc["_id"]}})
    await set_cached(f"verify:{cert_no}", {"valid": True, "certificate": serialize(doc), "message": "Valid certificate"}, ttl=600)
    print(f"[cert] issued {cert_no} student={student['email']} grade={grade['final_grade']}% ({'auto' if issued_by == 'system' else 'manual'})")
    return serialize(doc)


async def try_auto_issue_certificate(db, user_id: str, programme_id: str) -> dict | None:
    """Auto-issue when eligible. Returns cert dict or None. Never raises for eligibility."""
    existing = await db.certificates.find_one({"user_id": user_id, "programme_id": programme_id})
    if existing:
        return None
    try:
        eligible, _, _ = await _eligibility(db, user_id, programme_id)
    except Exception as exc:  # noqa: BLE001
        print(f"[cert-auto] eligibility error: {exc}")
        return None
    if not eligible:
        return None
    try:
        return await _issue_certificate_for(db, user_id, programme_id, issued_by="system")
    except Exception as exc:  # noqa: BLE001
        print(f"[cert-auto] issue error: {exc}")
        return None


@router.get("/certificates/eligibility/{programme_id}")
async def check_eligibility(programme_id: str, user_id: str | None = None, user: dict = Depends(get_current_user)):
    """Check eligibility for self — staff may pass ?user_id= to check a student."""
    db = get_db()
    programme = await db.programmes.find_one({"_id": programme_id})
    is_staff = staff_can_view(user, programme or {})
    target_id = user["_id"]
    if user_id:
        if not is_staff and user_id != user["_id"]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your account")
        target_id = user_id
    eligible, reason, _ = await _eligibility(db, target_id, programme_id)
    grade = await compute_final_grade(db, target_id, programme_id)
    return {"eligible": eligible, "reason": reason, "final_grade": grade}


@router.get("/certificates/mine")
async def my_certificates(user: dict = Depends(get_current_user)):
    db = get_db()
    docs = await db.certificates.find({"user_id": user["_id"]}).sort("issued_at", -1).to_list(length=100)
    return serialize_many(docs)


@router.get("/certificates", response_model=Page[dict])
async def admin_list_certificates(
    user: dict = Depends(require_staff),
    page: int = 1,
    size: int = 20,
    q: str | None = None,
    batch_id: str | None = Query(None),
    section_id: str | None = Query(None),
    section_ids: list[str] | None = Query(None),
):
    db = get_db()
    query: dict = {}
    if user.get("role") != "admin":
        # Lecturers only see certificates from their own courses
        progs = await db.programmes.find({"$or": [{"created_by": None}, {"created_by": user["_id"]}]}).to_list(500)
        query["programme_id"] = {"$in": [p["_id"] for p in progs]}
    section_filter = [s for s in (section_ids or []) if s]
    if section_id:
        section_filter.append(section_id)
    section_filter = list(dict.fromkeys(section_filter))
    if batch_id or section_filter:
        user_query: dict = {"role": "student"}
        if batch_id:
            user_query["batch_id"] = batch_id
        if section_filter:
            user_query["section_id"] = {"$in": section_filter}
        matching = await db.users.find(user_query).to_list(5000)
        query["user_id"] = {"$in": [u["_id"] for u in matching]}
    if q:
        matching_users = await db.users.find(
            {
                "$or": [
                    {"name": {"$regex": q, "$options": "i"}},
                    {"email": {"$regex": q, "$options": "i"}},
                    {"phone": {"$regex": q, "$options": "i"}},
                    {"student_number": {"$regex": q, "$options": "i"}},
                    {"nic_number": {"$regex": q, "$options": "i"}},
                    {"passport_number": {"$regex": q, "$options": "i"}},
                    {"address": {"$regex": q, "$options": "i"}},
                    {"section": {"$regex": q, "$options": "i"}},
                ]
            }
        ).to_list(5000)
        query["$or"] = [
            {"cert_no": {"$regex": q, "$options": "i"}},
            {"student_name": {"$regex": q, "$options": "i"}},
            {"student_initial_name": {"$regex": q, "$options": "i"}},
            {"student_number": {"$regex": q, "$options": "i"}},
            {"student_nic": {"$regex": q, "$options": "i"}},
            {"student_passport": {"$regex": q, "$options": "i"}},
            {"programme_name": {"$regex": q, "$options": "i"}},
            {"user_id": {"$in": [u["_id"] for u in matching_users]}},
        ]
    total = await db.certificates.count_documents(query)
    cursor = db.certificates.find(query).sort("cert_no", 1).skip((page - 1) * size).limit(size)
    return Page[dict](items=serialize_many(await cursor.to_list(length=size)), total=total, page=page, size=size)


@router.get("/certificates/issue-options/{user_id}")
async def certificate_issue_options(user_id: str, staff: dict = Depends(require_staff)):
    """Programmes a student has completed and for which no certificate exists yet.

    Drives the "Programme" dropdown of the Issue Certificate modal.
    """
    from app.routers.content import _is_owner

    db = get_db()
    student = await db.users.find_one({"_id": user_id})
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")

    enrolments = await db.enrolments.find(
        {"user_id": user_id, "progress_percent": {"$gte": 100}}
    ).to_list(length=500)
    issued = {
        c["programme_id"]
        for c in await db.certificates.find({"user_id": user_id}).to_list(length=500)
    }
    pending_ids = [e["programme_id"] for e in enrolments if e.get("programme_id") not in issued]
    programmes = (
        await db.programmes.find({"_id": {"$in": pending_ids}}).to_list(length=500)
        if pending_ids
        else []
    )
    is_admin = staff.get("role") == "admin"
    visible = {p["_id"]: p for p in programmes if is_admin or _is_owner(staff, p)}

    items = []
    for e in enrolments:
        programme = visible.get(e.get("programme_id"))
        if not programme:
            continue
        items.append(
            {
                "id": programme["_id"],
                "title": programme.get("title"),
                "type": programme.get("type"),
                "progress_percent": e.get("progress_percent"),
                "completed_at": e.get("completed_at"),
            }
        )
    # Most recently completed first
    items.sort(key=lambda i: str(i.get("completed_at") or ""), reverse=True)
    return {
        "student": {
            "id": student["_id"],
            "name": student.get("name"),
            "email": student.get("email"),
            "student_number": student.get("student_number"),
            "nic_number": student.get("nic_number"),
            "passport_number": student.get("passport_number"),
        },
        "items": items,
    }


@router.post("/certificates", response_model=dict)
async def issue_certificate(body: CertificateIssueIn, staff: dict = Depends(require_staff)):
    db = get_db()
    await _require_programme_owner(db, staff, body.programme_id)
    return await _issue_certificate_for(
        db,
        body.user_id,
        body.programme_id,
        issued_by=staff["_id"],
        completion_date=body.completion_date,
    )


@router.post("/certificates/{cert_id}/revoke", response_model=MessageOut)
async def revoke_certificate(cert_id: str, user: dict = Depends(require_staff)):
    db = get_db()
    doc = await db.certificates.find_one({"_id": cert_id})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Certificate not found")
    if doc.get("programme_id"):
        await _require_programme_owner(db, user, doc["programme_id"])
    elif user.get("role") != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the admin can manage this certificate")
    await db.certificates.update_one({"_id": cert_id}, {"$set": {"status": "revoked"}})
    await set_cached(f"verify:{doc['cert_no']}", {"valid": False, "certificate": serialize(doc), "message": "Certificate revoked"}, ttl=600)
    return MessageOut(message="Certificate revoked")


@router.post("/certificates/{cert_id}/activate", response_model=dict)
async def activate_certificate(cert_id: str, user: dict = Depends(require_staff)):
    """Restore a revoked certificate to issued/active status."""
    db = get_db()
    doc = await db.certificates.find_one({"_id": cert_id})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Certificate not found")
    if doc.get("programme_id"):
        await _require_programme_owner(db, user, doc["programme_id"])
    elif user.get("role") != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the admin can manage this certificate")
    await db.certificates.update_one({"_id": cert_id}, {"$set": {"status": "issued"}})
    doc["status"] = "issued"
    await _refresh_verify_cache(db, doc)
    return serialize(doc)


@router.delete("/certificates/{cert_id}", response_model=MessageOut)
async def delete_certificate(cert_id: str, user: dict = Depends(require_staff)):
    """Remove a certificate that was issued by mistake (admin or the course owner)."""
    db = get_db()
    doc = await db.certificates.find_one({"_id": cert_id})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Certificate not found")
    if doc.get("programme_id"):
        await _require_programme_owner(db, user, doc["programme_id"])
    elif user.get("role") != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the admin can delete this certificate")
    await db.certificates.delete_one({"_id": cert_id})
    await cache_delete(f"verify:{doc.get('cert_no')}")
    return MessageOut(message="Certificate deleted")


# --- Print template (positions for pre-printed certificates) ---

@router.get("/certificates/template", response_model=dict)
async def get_certificate_template(_: dict = Depends(require_staff)):
    db = get_db()
    return await _get_print_template(db)


@router.put("/certificates/template", response_model=dict)
async def save_certificate_template(body: CertificateTemplateIn, _: dict = Depends(require_admin)):
    """Admin-only: positions are institute-wide (physical pre-printed paper)."""
    db = get_db()
    clean: dict = {"fields": {}}
    if body.page:
        clean["page"] = {
            "width": float(body.page.get("width") or 792),
            "height": float(body.page.get("height") or 612),
        }
    for key, f in body.fields.items():
        clean["fields"][key] = {
            k: v for k, v in {"x": f.x, "y": f.y, "size": f.size, "align": f.align, "visible": f.visible}.items()
            if v is not None
        }
    # Merge partial field updates into stored positions; empty fields map resets to defaults
    existing = await db.settings.find_one({"_id": "certificate_print"}) or {}
    if body.fields:
        merged_fields = dict(existing.get("fields") or {})
        for key, vals in clean["fields"].items():
            merged_fields[key] = {**merged_fields.get(key, {}), **vals}
        clean["fields"] = merged_fields
    else:
        clean["fields"] = {}
    await db.settings.update_one(
        {"_id": "certificate_print"},
        {"$set": clean, "$setOnInsert": {"created_at": _now()}},
        upsert=True,
    )
    return merge_template(clean)


@router.put("/certificates/{cert_id}", response_model=dict)
async def update_certificate_values(cert_id: str, body: CertificateUpdateIn, user: dict = Depends(require_staff)):
    """Edit the values printed on the pre-printed certificate (blank clears an override)."""
    db = get_db()
    doc = await db.certificates.find_one({"_id": cert_id})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Certificate not found")
    if doc.get("programme_id"):
        await _require_programme_owner(db, user, doc["programme_id"])
    elif user.get("role") != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the admin can manage this certificate")
    merged = dict(doc.get("print_values") or {})
    for key, value in (body.print_values or {}).items():
        if key not in PRINT_FIELD_KEYS:
            continue
        text = (value or "").strip()
        if text:
            merged[key] = text
        else:
            merged.pop(key, None)
    update: dict = {"print_values": merged}
    if body.completion_date is not None:
        update["completion_date"] = body.completion_date
    await db.certificates.update_one({"_id": cert_id}, {"$set": update})
    doc.update(update)
    await _refresh_verify_cache(db, doc)
    return serialize(doc)


async def _render_certificate(db, doc: dict, mode: str = "all") -> dict:
    """Recompute grades and re-render the certificate PDF(s) from current data."""
    from app.services.storage import upload_bytes

    cert_id = doc.get("_id") or doc.get("id")
    if not cert_id:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Certificate id missing")
    doc.setdefault("_id", cert_id)

    update: dict = {}
    settings_doc = await db.settings.find_one({"_id": "institute"}) or {}
    institute_name = settings_doc.get("site_name", "Nexus Language and Pshychology Academy")
    issuer = settings_doc.get("certificate_issuer") or institute_name
    verify_page = _verify_page_url(settings_doc)
    abs_verify = verify_page if verify_page.startswith("http") else _abs_verify_url(verify_page)
    update["verify_url"] = verify_page

    if doc.get("programme_id"):
        programme = await db.programmes.find_one({"_id": doc["programme_id"]})
        if programme:
            title = (programme.get("certificate_title") or "").strip()
            if title and title != doc.get("certificate_title"):
                doc["certificate_title"] = title
                update["certificate_title"] = title
        if doc.get("user_id"):
            grade = await compute_final_grade(db, doc["user_id"], doc["programme_id"])
            update["final_grade"] = grade["final_grade"]
            update["pass_percent"] = grade["pass_percent"]
            doc.update({"final_grade": grade["final_grade"], "pass_percent": grade["pass_percent"]})
            modules = await compute_module_grades(db, doc["user_id"], doc["programme_id"])
            if modules:
                doc["module_grades"] = modules
                update["module_grades"] = modules
            owner = await db.users.find_one({"_id": doc["user_id"]})
            if owner:
                owner_number = (owner.get("student_number") or "").strip()
                if owner_number and not owner_number.upper().startswith("STU-") and owner_number != doc.get("cert_no"):
                    clash = await db.certificates.find_one(
                        {"cert_no": owner_number, "_id": {"$ne": doc["_id"]}}
                    )
                    if not clash:
                        doc["cert_no"] = owner_number
                        doc["student_number"] = owner_number
                        update["cert_no"] = owner_number
                        update["student_number"] = owner_number
                initial = (owner.get("initial_name") or "").strip() or None
                if initial != doc.get("student_initial_name"):
                    doc["student_initial_name"] = initial
                    update["student_initial_name"] = initial
                name_mode = owner.get("certificate_name_mode") or "full"
                if name_mode != doc.get("student_name_mode"):
                    doc["student_name_mode"] = name_mode
                    update["student_name_mode"] = name_mode
                if owner.get("name") and owner["name"] != doc.get("student_name"):
                    doc["student_name"] = owner["name"]
                    update["student_name"] = owner["name"]
                batch_update = {
                    "student_batch_name": owner.get("batch_name"),
                    "student_batch_start_year": owner.get("batch_start_year"),
                    "student_batch_start_month": owner.get("batch_start_month"),
                    "student_batch_end_year": owner.get("batch_end_year"),
                    "student_batch_end_month": owner.get("batch_end_month"),
                    "student_address": owner.get("address"),
                    "student_city": owner.get("city"),
                    "student_district": owner.get("district"),
                    "student_country": owner.get("country"),
                }
                for key, value in batch_update.items():
                    if value != doc.get(key):
                        doc[key] = value
                        update[key] = value

    try:
        values = build_print_values(doc, institute_name, issuer)
        qr_png = generate_qr_image(_qr_verify_url(abs_verify, doc.get("cert_no") or ""))
        if mode in ("all", "system"):
            system_pdf = generate_certificate_pdf(
                cert_no=doc.get("cert_no") or "",
                student_name=values["student_name"],
                programme_name=values["programme_name"],
                institute_name=institute_name,
                completion_date=doc.get("completion_date"),
                verify_url=abs_verify,
                issuer=issuer,
                final_grade=doc.get("final_grade"),
                qr_image=qr_png,
                footer=_certificate_footer(settings_doc),
                batch_label=_certificate_batch_label(doc),
                duration_hours=_certificate_duration_hours(doc),
            )
            url = await upload_bytes(system_pdf, "certificates/pdf", "application/pdf")
            if url:
                update["pdf_url"] = url
        if mode in ("all", "print"):
            template = await _get_print_template(db)
            print_pdf = generate_certificate_print_pdf(
                values=values, template=template, qr_image=qr_png, verify_url=abs_verify
            )
            url = await upload_bytes(print_pdf, "certificates/print", "application/pdf")
            if url:
                update["print_pdf_url"] = url
        if mode == "all":
            url = await upload_bytes(qr_png, "certificates/qr", "image/png")
            if url:
                update["qr_url"] = url
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"Regeneration failed: {exc}") from exc

    await db.certificates.update_one({"_id": cert_id}, {"$set": update})
    doc.update(update)
    await _refresh_verify_cache(db, doc)
    return update


async def _selected_certificates(db, cert_ids: list[str], user: dict) -> list[dict]:
    """Load the selected certificates in the order requested, checking staff access."""
    ids = [cid for cid in cert_ids if cid]
    if not ids:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Select at least one certificate")
    docs = await db.certificates.find({"_id": {"$in": ids}}).to_list(500)
    by_id = {d["_id"]: d for d in docs}
    ordered = [by_id[cid] for cid in ids if cid in by_id]
    if not ordered:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No matching certificates")
    if user.get("role") != "admin":
        for doc in ordered:
            if doc.get("user_id") == user.get("_id"):
                continue
            if doc.get("programme_id"):
                await _require_programme_owner(db, user, doc["programme_id"])
            else:
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your certificate")
    return ordered


@router.post("/certificates/{cert_id}/regenerate", response_model=dict)
async def regenerate_certificate(
    cert_id: str,
    body: CertificateRegenerateIn,
    user: dict = Depends(get_current_user),
):
    """Re-render PDF(s) after editing values or moving template fields."""
    db = get_db()
    doc = await db.certificates.find_one({"_id": cert_id})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Certificate not found")
    if doc.get("user_id") != user["_id"]:
        # Staff can only regenerate certificates from courses they own
        if doc.get("programme_id"):
            await _require_programme_owner(db, user, doc["programme_id"])
        elif user.get("role") != "admin":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your certificate")

    await _render_certificate(db, doc, body.mode)
    return serialize(doc)


@router.post("/certificates/bulk-regenerate", response_model=dict)
async def bulk_regenerate_certificates(body: CertificateBulkIn, user: dict = Depends(require_staff)):
    """Re-render PDFs for the selected certificates only."""
    db = get_db()
    docs = await _selected_certificates(db, body.cert_ids, user)
    done = 0
    errors: list[str] = []
    for doc in docs:
        try:
            await _render_certificate(db, doc, "all")
            done += 1
        except Exception as exc:  # noqa: BLE001 — keep processing the rest
            errors.append(str(exc))
    return {"regenerated": done, "errors": errors}


@router.post("/certificates/bulk-issue-date", response_model=dict)
async def bulk_change_issue_date(body: CertificateBulkIn, user: dict = Depends(require_staff)):
    """Set one issue date on the selected certificates, then regenerate their PDFs."""
    if not body.completion_date:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose an issue date")
    db = get_db()
    docs = await _selected_certificates(db, body.cert_ids, user)
    done = 0
    errors: list[str] = []
    for doc in docs:
        try:
            await db.certificates.update_one(
                {"_id": doc["_id"]},
                {
                    "$set": {"completion_date": body.completion_date, "updated_at": _now()},
                    "$unset": {"print_values.completion_date": ""},
                },
            )
            doc["completion_date"] = body.completion_date
            doc.setdefault("print_values", {}).pop("completion_date", None)
            await _render_certificate(db, doc, "all")
            done += 1
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc))
    return {"updated": done, "errors": errors}


@router.post("/certificates/bulk-download")
async def bulk_download_certificates(body: CertificateBulkIn, user: dict = Depends(require_staff)):
    """ZIP of the selected certificate PDFs."""
    db = get_db()
    docs = await _selected_certificates(db, body.cert_ids, user)
    settings_doc = await db.settings.find_one({"_id": "institute"}) or {}
    institute_name = settings_doc.get("site_name", "Nexus Language and Pshychology Academy")
    issuer = settings_doc.get("certificate_issuer") or institute_name
    footer = _certificate_footer(settings_doc)
    verify_page = _verify_page_url(settings_doc)
    abs_verify = verify_page if verify_page.startswith("http") else _abs_verify_url(verify_page)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for cert in docs:
            values = build_print_values(cert, institute_name, issuer)
            qr_png = generate_qr_image(_qr_verify_url(abs_verify, cert.get("cert_no") or ""))
            pdf = generate_certificate_pdf(
                cert_no=cert.get("cert_no") or "",
                student_name=values["student_name"],
                programme_name=values["programme_name"],
                institute_name=institute_name,
                completion_date=cert.get("completion_date"),
                verify_url=abs_verify,
                issuer=issuer,
                final_grade=cert.get("final_grade"),
                qr_image=qr_png,
                footer=footer,
                batch_label=_certificate_batch_label(cert),
                duration_hours=_certificate_duration_hours(cert),
            )
            safe_no = (cert.get("cert_no") or "certificate").replace("/", "-")
            archive.writestr(f"certificates/{safe_no}_{values['student_name']}.pdf", pdf)
            transcript_pdf = await _transcript_bytes(db, cert)
            archive.writestr(f"transcript/{safe_no}_{values['student_name']}_transcript.pdf", transcript_pdf)

    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="selected-certificates.zip"'},
    )


_DELIVERY_LABELS = {"courier": "Courier", "bus": "Hand over to Bus"}
_PAYMENT_LABELS = {"paid": "Paid", "cash_on_delivery": "Cash on Delivery"}


def _delivery_fields(person: dict) -> dict:
    method = (person.get("certificate_delivery_method") or "").strip()
    payment = (person.get("courier_payment_option") or "").strip()
    return {
        "delivery_method": _DELIVERY_LABELS.get(method, method),
        "courier_provider": person.get("courier_provider"),
        "courier_payment_option": _PAYMENT_LABELS.get(payment, payment),
        "courier_contact_number": person.get("courier_contact_number"),
        "bus_route_number": person.get("bus_route_number"),
        "bus_route_name": person.get("bus_route_name"),
        "bus_time": person.get("bus_time"),
        "bus_contact_number": person.get("bus_contact_number"),
    }


@router.post("/certificates/report")
async def certificate_cards_report(body: CertificateReportIn, user: dict = Depends(require_staff)):
    """Name-tag PDF for the selected certificates with only the ticked fields."""
    db = get_db()
    docs = await _selected_certificates(db, body.cert_ids, user)
    rows = []
    for doc in docs:
        owner = await db.users.find_one({"_id": doc.get("user_id")}) or {}
        rows.append(
            {
                "student_number": doc.get("student_number") or owner.get("student_number"),
                "cert_no": doc.get("cert_no"),
                "registration_no": (
                    doc.get("student_number")
                    or owner.get("student_number")
                    or doc.get("cert_no")
                    or ""
                ),
                "student_name": doc.get("student_name") or owner.get("name"),
                "initial_name": owner.get("initial_name") or doc.get("student_initial_name"),
                "address": owner.get("address"),
                "city": owner.get("city"),
                "district": owner.get("district"),
                "country": owner.get("country"),
                "phone": owner.get("phone"),
                "batch": _certificate_batch_label(doc),
                "section": owner.get("section"),
                "joined_date": _date_text(owner.get("joined_date")),
                "exam_date": _datetime_text(owner.get("exam_date")),
                "certificate_name": doc.get("certificate_title") or doc.get("programme_name"),
                **_delivery_fields(owner),
            }
        )
    rows.sort(key=_registration_sort_key)
    if body.format == "docx":
        document = generate_certificate_cards_docx(rows, body.fields, body.orientation)
        return Response(
            content=document,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": 'attachment; filename="selected-certificates-report.docx"'},
        )
    pdf = generate_certificate_cards(rows, body.fields, body.orientation)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="selected-certificates-report.pdf"'},
    )


@router.post("/programmes/{pid}/report")
async def programme_students_report(
    pid: str,
    body: StudentReportIn,
    staff: dict = Depends(require_staff),
):
    """Field report (bordered cards) for the selected students in a programme."""
    db = get_db()
    programme = await _require_programme_owner(db, staff, pid)
    ids = [uid for uid in body.user_ids if uid]
    if not ids:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Select at least one student")
    docs = await db.users.find({"_id": {"$in": ids}}).to_list(2000)
    by_id = {u["_id"]: u for u in docs}
    certs = await db.certificates.find(
        {"programme_id": programme["_id"], "user_id": {"$in": ids}}
    ).to_list(2000)
    cert_by_user = {c["user_id"]: c for c in certs}
    rows = []
    for uid in ids:
        user = by_id.get(uid)
        if not user:
            continue
        cert = cert_by_user.get(uid) or {}
        rows.append(
            {
                "student_name": user.get("name"),
                "student_number": user.get("student_number") or cert.get("student_number"),
                "cert_no": cert.get("cert_no"),
                "registration_no": (
                    user.get("student_number")
                    or cert.get("student_number")
                    or cert.get("cert_no")
                    or ""
                ),
                "initial_name": user.get("initial_name"),
                "address": user.get("address"),
                "city": user.get("city"),
                "district": user.get("district"),
                "country": user.get("country"),
                "phone": user.get("phone"),
                "batch": _user_batch_label(user),
                "section": user.get("section"),
                "joined_date": _date_text(user.get("joined_date")),
                "exam_date": _datetime_text(user.get("exam_date")),
                "certificate_name": (programme.get("certificate_title") or "").strip()
                or programme.get("title")
                or cert.get("certificate_title"),
                **_delivery_fields(user),
            }
        )
    rows.sort(key=_registration_sort_key)
    if body.format == "docx":
        document = generate_certificate_cards_docx(rows, body.fields, body.orientation)
        return Response(
            content=document,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": 'attachment; filename="programme-report.docx"'},
        )
    pdf = generate_certificate_cards(rows, body.fields, body.orientation)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="programme-report.pdf"'},
    )


_VERIFY_FIELDS = (
    "cert_no",
    "student_name",
    "student_initial_name",
    "student_district",
    "student_nic",
    "student_avatar_url",
    "certificate_title",
    "programme_name",
    "final_grade",
    "status",
)


def _verify_payload(doc: dict) -> dict:
    """Only the details the public verification page is allowed to show."""
    return {key: doc.get(key) for key in _VERIFY_FIELDS if key in doc}


async def _verify_lookup(db, cert_no: str) -> VerifyOut:
    cert_no = (cert_no or "").strip().upper()
    cache_key = f"verify:{cert_no}"
    cached = await get_cached(cache_key)
    if cached:
        return cached
    doc = await db.certificates.find_one({"cert_no": cert_no})
    if not doc:
        result = VerifyOut(valid=False, certificate=None, message="Certificate not found")
    elif doc.get("status") == "revoked":
        result = VerifyOut(
            valid=False,
            certificate=_verify_payload(serialize(doc)),
            message="Certificate has been revoked",
        )
    else:
        cert = serialize(doc)
        cert.pop("qr_token", None)
        if (
            not cert.get("student_number")
            or "student_initial_name" not in cert
            or "student_city" not in cert
            or "student_district" not in cert
            or "student_avatar_url" not in cert
        ):
            # Older certificates were issued before student numbers / initials / address parts existed
            owner = await db.users.find_one({"_id": doc.get("user_id")})
            if owner:
                backfill: dict = {}
                if not cert.get("student_number"):
                    cert["student_number"] = doc.get("cert_no")
                    backfill["student_number"] = doc.get("cert_no")
                if "student_initial_name" not in cert:
                    initial = (owner.get("initial_name") or "").strip() or None
                    cert["student_initial_name"] = initial
                    backfill["student_initial_name"] = initial
                if "student_city" not in cert or "student_district" not in cert:
                    for key in ("address", "city", "district", "country"):
                        cert[f"student_{key}"] = owner.get(key)
                        backfill[f"student_{key}"] = owner.get(key)
                if "student_avatar_url" not in cert:
                    avatar = owner.get("avatar_url") or None
                    cert["student_avatar_url"] = avatar
                    backfill["student_avatar_url"] = avatar
                if backfill:
                    await db.certificates.update_one({"_id": doc["_id"]}, {"$set": backfill})
        result = VerifyOut(
            valid=True,
            certificate=_verify_payload(cert),
            message="Certificate is valid",
        )
    await set_cached(cache_key, result.model_dump(), ttl=600)
    return result


@router.post("/exams/{exam_id}/results", response_model=dict)
async def record_exam_result(exam_id: str, body: RecordExamResultIn, staff: dict = Depends(require_staff)):
    """Lecturer records a student's final-exam mark (paper/offline), with proof."""
    db = get_db()
    exam = await _require_exam_owner(db, staff, exam_id)
    programme = await db.programmes.find_one({"_id": exam.get("programme_id")})
    student = await db.users.find_one({"_id": body.user_id})
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    if programme:
        enrolment = await db.enrolments.find_one({"user_id": body.user_id, "programme_id": programme["_id"]})
        if not enrolment:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Student is not enrolled in this programme")
    total = float(exam.get("total_marks") or 100) or 100
    if body.score > total:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Score cannot exceed {total}")
    percentage = round(float(body.score) / total * 100, 2)
    passed = float(body.score) >= float(exam.get("pass_marks") or 0)
    now = _now()

    doc = {
        "exam_id": exam_id,
        "programme_id": exam.get("programme_id"),
        "user_id": body.user_id,
        "attempt_no": 1,
        "started_at": now,
        "submitted_at": now,
        "answers": [],
        "answer_file_url": body.file_url,
        "status": "published",
        "auto_score": 0,
        "essay_pending_count": 0,
        "manual_grade": True,
        "obtained": float(body.score),
        "total": total,
        "percentage": percentage,
        "is_passed": passed,
        "manual_feedback": body.feedback,
        "graded_by": staff["_id"],
        "graded_at": now,
        "updated_at": now,
    }
    existing = await db.exam_attempts.find_one({"exam_id": exam_id, "user_id": body.user_id})
    if existing:
        await db.exam_attempts.update_one({"_id": existing["_id"]}, {"$set": doc})
        doc["_id"] = existing["_id"]
    else:
        doc["_id"] = uuid4().hex
        doc["created_at"] = now
        await db.exam_attempts.insert_one(doc)

    if programme:
        await recompute_progress_from_marks(db, body.user_id, programme["_id"])
        await try_auto_issue_certificate(db, body.user_id, programme["_id"])
        await _refresh_certificate_grades(db, body.user_id, programme["_id"])
    return serialize(doc)


@router.delete("/exams/{exam_id}/results/{user_id}", response_model=MessageOut)
async def clear_exam_result(exam_id: str, user_id: str, staff: dict = Depends(require_staff)):
    db = get_db()
    exam = await _require_exam_owner(db, staff, exam_id)
    result = await db.exam_attempts.delete_many({"exam_id": exam_id, "user_id": user_id})
    if exam.get("programme_id"):
        await _refresh_certificate_grades(db, user_id, exam["programme_id"])
    return MessageOut(message=f"Removed {result.deleted_count} attempt(s)")


async def _refresh_certificate_grades(db, user_id: str, programme_id: str) -> None:
    """Keep a stored certificate's grade/module results in sync with new marks."""
    cert = await db.certificates.find_one({"user_id": user_id, "programme_id": programme_id})
    if not cert:
        return
    try:
        grade = await compute_final_grade(db, user_id, programme_id)
        modules = await compute_module_grades(db, user_id, programme_id)
        update = {"final_grade": grade["final_grade"], "pass_percent": grade["pass_percent"]}
        if modules:
            update["module_grades"] = modules
        await db.certificates.update_one({"_id": cert["_id"]}, {"$set": update})
        cert.update(update)
        await _refresh_verify_cache(db, cert)
    except Exception:  # noqa: BLE001
        pass


@router.get("/programmes/{pid}/marks")
async def programme_marks(
    pid: str,
    batch_id: str | None = Query(None),
    section_id: str | None = Query(None),
    section_ids: list[str] | None = Query(None),
    staff: dict = Depends(require_staff),
):
    """Marks sheet: per-module assignment scores, final exam, computed result, certificate."""
    db = get_db()
    programme = await _require_programme_owner(db, staff, pid)

    subjects = await db.subjects.find({"programme_id": pid}).sort("sort_order", 1).to_list(100)
    assignments = await db.assignments.find({"programme_id": pid}).sort("created_at", 1).to_list(500)
    by_subject: dict[str, dict] = {}
    for assignment in assignments:
        sid = assignment.get("subject_id")
        if sid:
            by_subject[sid] = assignment  # latest wins (sorted ascending)

    final_exams = (
        await db.exams.find({"programme_id": pid, "type": "final"}).sort("created_at", -1).to_list(1)
    )
    final_exam = final_exams[0] if final_exams else None

    enrols = await db.enrolments.find({"programme_id": pid, "status": "active"}).to_list(2000)
    uids = list({e["user_id"] for e in enrols if e.get("user_id")})
    section_filter = [s for s in (section_ids or []) if s]
    if section_id:
        section_filter.append(section_id)
    section_filter = list(dict.fromkeys(section_filter))
    users_query: dict = {"_id": {"$in": uids}}
    if batch_id:
        users_query["batch_id"] = batch_id
    if section_filter:
        users_query["section_id"] = {"$in": section_filter}
    users = await db.users.find(users_query).to_list(len(uids)) if uids else []
    if batch_id or section_filter:
        uids = [u["_id"] for u in users]
    users_by_id = {u["_id"]: u for u in users}

    submissions = await db.assignment_submissions.find({"programme_id": pid}).to_list(10000)
    sub_map = {(s.get("assignment_id"), s.get("user_id")): s for s in submissions}
    attempts = await db.exam_attempts.find({"programme_id": pid}).to_list(10000)
    attempt_map: dict[str, dict] = {}
    if final_exam:
        for attempt in attempts:
            if attempt.get("exam_id") == final_exam["_id"]:
                prev = attempt_map.get(attempt["user_id"])
                if not prev or float(attempt.get("percentage") or 0) >= float(prev.get("percentage") or 0):
                    attempt_map[attempt["user_id"]] = attempt

    certs = await db.certificates.find({"programme_id": pid}).to_list(2000)
    cert_by_user = {c["user_id"]: c for c in certs}

    students = []
    for uid in uids:
        user = users_by_id.get(uid)
        if not user:
            continue
        modules = []
        for subject in subjects:
            assignment = by_subject.get(subject["_id"])
            submission = sub_map.get((assignment["_id"], uid)) if assignment else None
            modules.append(
                {
                    "subject_id": subject["_id"],
                    "title": subject.get("title"),
                    "hours": subject.get("hours"),
                    "assignment_id": assignment["_id"] if assignment else None,
                    "max_marks": float((submission or assignment or {}).get("max_marks") or 100) or 100,
                    "score": submission.get("score") if submission else None,
                    "file_url": submission.get("file_url") if submission else None,
                }
            )
        attempt = attempt_map.get(uid)
        final = {
            "exam_id": final_exam["_id"] if final_exam else None,
            "max_marks": float(final_exam.get("total_marks") or 100) if final_exam else 100,
            "pass_marks": float(final_exam.get("pass_marks") or 0) if final_exam else 0,
            "score": attempt.get("obtained") if attempt else None,
            "file_url": attempt.get("answer_file_url") if attempt else None,
        }
        grade = await compute_final_grade(db, uid, pid)
        module_grades = await compute_module_grades(db, uid, pid)
        cert = cert_by_user.get(uid)
        students.append(
            {
                "id": uid,
                "name": user.get("name"),
                "email": user.get("email"),
                "phone": user.get("phone"),
                "student_number": user.get("student_number"),
                "nic_number": user.get("nic_number"),
                "passport_number": user.get("passport_number"),
                "address": user.get("address"),
                "batch_id": user.get("batch_id"),
                "batch_name": user.get("batch_name"),
                "section_id": user.get("section_id"),
                "section": user.get("section"),
                "modules": modules,
                "final_exam": final,
                "module_grades": module_grades,
                "final_grade": grade["final_grade"],
                "pass_percent": grade["pass_percent"],
                "passed": grade["passed"],
                "certificate": (
                    {"id": cert["_id"], "cert_no": cert.get("cert_no"), "status": cert.get("status"),
                     "pdf_url": cert.get("pdf_url")}
                    if cert
                    else None
                ),
            }
        )
    def _registration_key(s: dict):
        reg = str(s.get("student_number") or "")
        return (0, reg) if reg else (1, "")

    students.sort(key=_registration_key)

    return {
        "programme": {"id": programme["_id"], "title": programme.get("title"), "slug": programme.get("slug")},
        "modules": [{"id": s["_id"], "title": s.get("title"), "hours": s.get("hours")} for s in subjects],
        "final_exam": final_exam and {"id": final_exam["_id"], "title": final_exam.get("title"),
                                      "total_marks": final_exam.get("total_marks"),
                                      "pass_marks": final_exam.get("pass_marks")},
        "students": students,
    }


@router.post("/programmes/{pid}/certificates/issue")
async def issue_programme_certificates(
    pid: str,
    body: CertificateBulkIssueIn | None = None,
    staff: dict = Depends(require_staff),
):
    """Issue/re-render certificates for every eligible selected student in the programme."""
    db = get_db()
    programme = await _require_programme_owner(db, staff, pid)
    query: dict = {"programme_id": programme["_id"], "status": "active"}
    completion_date = body.completion_date if body else None
    if body is not None and body.user_ids is not None:
        if not body.user_ids:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Select at least one student")
        query["user_id"] = {"$in": body.user_ids}
    enrols = await db.enrolments.find(query).to_list(2000)
    issued, skipped = [], []
    for enrolment in enrols:
        uid = enrolment.get("user_id")
        if not uid:
            continue
        try:
            cert = await _issue_certificate_for(
                db,
                uid,
                programme["_id"],
                issued_by=staff["_id"],
                completion_date=completion_date,
            )
            # Always refresh the grade and re-render the PDF, even for existing certificates
            raw = await db.certificates.find_one({"_id": cert.get("id") or cert.get("_id")})
            try:
                await _render_certificate(db, raw or cert, "all")
            except Exception:  # noqa: BLE001 — keep issuing the rest
                pass
            issued.append({"user_id": uid, "cert_no": cert.get("cert_no"), "student_name": cert.get("student_name")})
        except HTTPException as exc:
            skipped.append({"user_id": uid, "reason": exc.detail})
        except Exception as exc:  # noqa: BLE001
            skipped.append({"user_id": uid, "reason": str(exc)})
    return {"issued": issued, "skipped": skipped}


@router.get("/programmes/{pid}/certificates.zip")
async def download_programme_certificates(
    pid: str,
    user_ids: list[str] | None = Query(None),
    staff: dict = Depends(require_staff),
):
    """ZIP of issued certificate PDFs for the programme (or only the selected students)."""
    db = get_db()
    programme = await _require_programme_owner(db, staff, pid)
    query: dict = {"programme_id": programme["_id"], "status": {"$ne": "revoked"}}
    if user_ids:
        query["user_id"] = {"$in": user_ids}
    certs = await db.certificates.find(query).to_list(2000)
    if not certs:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No certificates to download")

    settings_doc = await db.settings.find_one({"_id": "institute"}) or {}
    institute_name = settings_doc.get("site_name", "Nexus Language and Pshychology Academy")
    issuer = settings_doc.get("certificate_issuer") or institute_name
    footer = _certificate_footer(settings_doc)
    verify_page = _verify_page_url(settings_doc)
    abs_verify = verify_page if verify_page.startswith("http") else _abs_verify_url(verify_page)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for cert in certs:
            values = build_print_values(cert, institute_name, issuer)
            qr_png = generate_qr_image(_qr_verify_url(abs_verify, cert.get("cert_no") or ""))
            pdf = generate_certificate_pdf(
                cert_no=cert.get("cert_no") or "",
                student_name=values["student_name"],
                programme_name=values["programme_name"],
                institute_name=institute_name,
                completion_date=cert.get("completion_date"),
                verify_url=abs_verify,
                issuer=issuer,
                final_grade=cert.get("final_grade"),
                qr_image=qr_png,
                footer=footer,
                batch_label=_certificate_batch_label(cert),
                duration_hours=_certificate_duration_hours(cert),
            )
            safe_no = (cert.get("cert_no") or "certificate").replace("/", "-")
            archive.writestr(f"certificates/{safe_no}_{values['student_name']}.pdf", pdf)
            transcript_pdf = await _transcript_bytes(db, cert)
            archive.writestr(f"transcript/{safe_no}_{values['student_name']}_transcript.pdf", transcript_pdf)

    filename = f"{(programme.get('slug') or pid)}-certificates.zip"
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/verify", response_model=VerifyOut)
async def verify_certificate_query(cert_no: str = Query(..., min_length=1)):
    """Verify by query string — supports register numbers containing slashes."""
    return await _verify_lookup(get_db(), cert_no)


async def _transcript_bytes(db, doc: dict) -> bytes:
    modules = []
    if doc.get("programme_id"):
        subjects = (
            await db.subjects.find({"programme_id": doc["programme_id"]}).sort("sort_order", 1).to_list(100)
        )
        for subject in subjects:
            lessons = (
                await db.lessons.find({"subject_id": subject["_id"]}).sort("sort_order", 1).to_list(100)
            )
            modules.append(
                {
                    "module": subject.get("title"),
                    "hours": subject.get("hours"),
                    "lessons": [l.get("title") for l in lessons],
                }
            )
    return generate_transcript_pdf(cert=doc, modules=modules)


@router.get("/certificates/{cert_id}/transcript")
async def certificate_transcript(cert_id: str, user: dict = Depends(require_staff)):
    """Staff-only transcript download from the certificate page."""
    db = get_db()
    doc = await db.certificates.find_one({"_id": cert_id})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Certificate not found")
    if doc.get("programme_id"):
        await _require_programme_owner(db, user, doc["programme_id"])
    elif user.get("role") != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the admin can manage this certificate")
    pdf = await _transcript_bytes(db, doc)
    filename = f"{(doc.get('cert_no') or 'transcript').replace('/', '-')}-transcript.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/verify/{cert_no}", response_model=VerifyOut)
async def verify_certificate(cert_no: str):
    return await _verify_lookup(get_db(), cert_no)


