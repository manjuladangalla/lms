"""Live-class attendance: roll call per session, per-course reports, rates.

A session is "marked" once attendance has been taken for it. A student's
attendance rate is (present + late) / (present + late + absent) over the
sessions that were marked while they were enrolled — excused absences are
counted separately and do not affect the rate.
"""

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.deps import get_current_user, require_staff
from app.events import emit
from app.routers.content import _is_owner
from app.services.progress import active_enrolment

router = APIRouter(tags=["attendance"])

STATUSES = ("present", "absent", "late", "excused")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _empty_counts() -> dict:
    return {"present": 0, "late": 0, "absent": 0, "excused": 0, "marked": 0, "total": 0}


def _tally(counts: dict, status_: str) -> None:
    if status_ in STATUSES:
        counts[status_] += 1
    counts["total"] += 1
    if status_ in ("present", "late", "absent"):
        counts["marked"] += 1


def _rate(counts: dict) -> float | None:
    """Attendance % — excused absences are excluded from the denominator."""
    if not counts.get("marked"):
        return None
    attended = counts["present"] + counts["late"]
    return round(attended / counts["marked"] * 100, 1)


class AttendanceRecordIn(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    status: str = Field(pattern="^(present|absent|late|excused)$")
    note: str | None = Field(default=None, max_length=300)


class AttendanceMarkIn(BaseModel):
    records: list[AttendanceRecordIn] = Field(default_factory=list)
    # Everyone not named explicitly is recorded as absent (normal roll call).
    fill_absent: bool = True


async def _session_or_404(db, sid: str) -> dict:
    doc = await db.live_sessions.find_one({"_id": sid})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Live session not found")
    return doc


async def _manageable_session(db, user: dict, sid: str) -> dict:
    doc = await _session_or_404(db, sid)
    programme = await db.programmes.find_one({"_id": doc["programme_id"]})
    if not programme or not _is_owner(user, programme):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only the admin or the lecturer who created this course can mark attendance",
        )
    return doc


async def _enrolled_user_ids(db, programme_id: str) -> list[str]:
    enrols = await db.enrolments.find({"programme_id": programme_id}).to_list(2000)
    seen: list[str] = []
    for e in enrols:
        uid = e.get("user_id")
        if uid and uid not in seen:
            seen.append(uid)
    return seen


async def _user_cache(db, ids: set[str]) -> dict[str, dict]:
    if not ids:
        return {}
    users = await db.users.find({"_id": {"$in": list(ids)}}).to_list(len(ids))
    return {u["_id"]: u for u in users}


# --------------------------------------------------------------------------
# Roll call — mark attendance for one live class
# --------------------------------------------------------------------------


@router.put("/live-sessions/{sid}/attendance", response_model=dict)
async def mark_attendance(sid: str, body: AttendanceMarkIn, user: dict = Depends(require_staff)):
    """Record who attended this live class.

    Every enrolled student gets a record: the ones supplied here keep their
    status, anyone else is recorded as `absent` when `fill_absent` is true.
    """
    db = get_db()
    doc = await _manageable_session(db, user, sid)
    now = _now()

    supplied: dict[str, AttendanceRecordIn] = {}
    for rec in body.records:
        supplied.setdefault(rec.user_id, rec)

    if supplied:
        unknown = await db.users.find({"_id": {"$in": list(supplied)}}).to_list(len(supplied))
        missing = set(supplied) - {u["_id"] for u in unknown}
        if missing:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown student in attendance list")

    for uid, rec in supplied.items():
        await db.session_attendance.update_one(
            {"session_id": sid, "user_id": uid},
            {
                "$set": {
                    "programme_id": doc["programme_id"],
                    "status": rec.status,
                    "note": rec.note,
                    "marked_by": user["_id"],
                    "marked_by_name": user.get("name"),
                    "marked_at": now,
                    "updated_at": now,
                },
                "$setOnInsert": {"_id": uuid4().hex, "created_at": now},
            },
            upsert=True,
        )

    if body.fill_absent:
        existing = {
            a["user_id"]
            for a in await db.session_attendance.find({"session_id": sid}).to_list(2000)
        }
        for uid in await _enrolled_user_ids(db, doc["programme_id"]):
            if uid in existing or uid in supplied:
                continue
            await db.session_attendance.update_one(
                {"session_id": sid, "user_id": uid},
                {
                    "$set": {
                        "programme_id": doc["programme_id"],
                        "status": "absent",
                        "note": None,
                        "marked_by": user["_id"],
                        "marked_by_name": user.get("name"),
                        "marked_at": now,
                        "updated_at": now,
                    },
                    "$setOnInsert": {"_id": uuid4().hex, "created_at": now},
                },
                upsert=True,
            )

    await db.live_sessions.update_one(
        {"_id": sid},
        {
            "$set": {
                "attendance_taken": True,
                "attendance_marked_at": now,
                "attendance_marked_by": user["_id"],
                "attendance_marked_by_name": user.get("name"),
                "updated_at": now,
            }
        },
    )

    counts = _empty_counts()
    for a in await db.session_attendance.find({"session_id": sid}).to_list(2000):
        _tally(counts, a.get("status"))

    await emit(
        "staff",
        "attendance.changed",
        {"programme_id": doc["programme_id"], "session_id": sid, "action": "marked"},
    )
    await emit(
        "public",
        "attendance.changed",
        {"programme_id": doc["programme_id"], "session_id": sid, "action": "marked"},
    )
    return {"ok": True, "session_id": sid, "counts": counts, "marked_at": now}


@router.delete("/live-sessions/{sid}/attendance", response_model=dict)
async def clear_attendance(sid: str, user: dict = Depends(require_staff)):
    """Undo a roll call for one session."""
    db = get_db()
    doc = await _manageable_session(db, user, sid)
    result = await db.session_attendance.delete_many({"session_id": sid})
    await db.live_sessions.update_one(
        {"_id": sid},
        {"$unset": {"attendance_taken": "", "attendance_marked_at": "", "attendance_marked_by": "",
                    "attendance_marked_by_name": ""}},
    )
    await emit(
        "staff",
        "attendance.changed",
        {"programme_id": doc["programme_id"], "session_id": sid, "action": "cleared"},
    )
    await emit(
        "public",
        "attendance.changed",
        {"programme_id": doc["programme_id"], "session_id": sid, "action": "cleared"},
    )
    return {"ok": True, "session_id": sid, "deleted": result.deleted_count}


# --------------------------------------------------------------------------
# Per-course report — every class + each student's attendance rate
# --------------------------------------------------------------------------


async def _build_report(db, programme: dict, viewer: dict, full: bool) -> dict:
    pid = programme["_id"]
    now = _now()
    sessions = (
        await db.live_sessions.find({"programme_id": pid}).sort("start_time", -1).to_list(400)
    )
    records = await db.session_attendance.find({"programme_id": pid}).to_list(5000)

    by_session: dict[str, list[dict]] = {}
    for r in records:
        by_session.setdefault(r["session_id"], []).append(r)

    users = await _user_cache(db, {r["user_id"] for r in records})

    marked_sessions = 0
    session_rows = []
    for s in sessions:
        recs = by_session.get(s["_id"], [])
        taken = bool(s.get("attendance_taken")) or bool(recs)
        if taken:
            marked_sessions += 1
        counts = _empty_counts()
        for r in recs:
            _tally(counts, r.get("status"))
        shown = recs if full else [r for r in recs if r["user_id"] == viewer["_id"]]
        out_rows = []
        for r in sorted(shown, key=lambda x: (users.get(x["user_id"], {}).get("name") or "").lower()):
            u = users.get(r["user_id"]) or {}
            out_rows.append(
                {
                    "user_id": r["user_id"],
                    "name": u.get("name"),
                    "email": u.get("email"),
                    "student_number": u.get("student_number"),
                    "status": r.get("status"),
                    "note": r.get("note"),
                    "marked_at": r.get("marked_at"),
                }
            )
        start = _aware(s.get("start_time"))
        session_rows.append(
            {
                "id": s["_id"],
                "title": s.get("title"),
                "start_time": s.get("start_time"),
                "duration_min": s.get("duration_min"),
                "status": s.get("status"),
                "lesson_id": s.get("lesson_id"),
                "attendance_taken": taken,
                "attendance_marked_at": s.get("attendance_marked_at"),
                "attendance_marked_by_name": s.get("attendance_marked_by_name"),
                "is_past": bool(start and start.timestamp() + (s.get("duration_min") or 60) * 60 <= now.timestamp()),
                "counts": counts,
                "rate": _rate(counts),
                "records": out_rows,
            }
        )

    held_or_marked = sum(1 for r in session_rows if r["is_past"] or r["attendance_taken"])

    summary = None
    students = None
    if full:
        roster: dict[str, dict] = {}
        for uid in await _enrolled_user_ids(db, pid):
            roster[uid] = {}
        per_user: dict[str, dict] = {uid: _empty_counts() for uid in roster}
        for r in records:
            per_user.setdefault(r["user_id"], _empty_counts())
            _tally(per_user[r["user_id"]], r.get("status"))
        users.update(await _user_cache(db, set(per_user)))
        students = []
        for uid, counts in per_user.items():
            u = users.get(uid) or {}
            students.append(
                {
                    "user_id": uid,
                    "name": u.get("name"),
                    "email": u.get("email"),
                    "student_number": u.get("student_number"),
                    "counts": counts,
                    "rate": _rate(counts),
                }
            )
        students.sort(
            key=lambda s: (s["rate"] is None, -(s["rate"] or 0), (s["name"] or "").lower())
        )
    else:
        counts = _empty_counts()
        for r in records:
            if r["user_id"] == viewer["_id"]:
                _tally(counts, r.get("status"))
        summary = {"counts": counts, "rate": _rate(counts)}

    return {
        "programme": {"id": pid, "title": programme.get("title"), "slug": programme.get("slug")},
        "sessions": session_rows,
        "sessions_marked": marked_sessions,
        "sessions_held_or_marked": held_or_marked,
        "students": students,
        "my_summary": summary,
        "viewer": "staff" if full else "student",
    }


@router.get("/programmes/{pid}/attendance", response_model=dict)
async def programme_attendance(pid: str, user: dict = Depends(get_current_user)):
    """Attendance for one course: every class, plus each student's rate.

    Staff (admin / owning lecturer) see the whole roster; enrolled students
    only see their own records.
    """
    db = get_db()
    programme = await db.programmes.find_one({"_id": pid})
    if not programme:
        programme = await db.programmes.find_one({"slug": pid})
    if not programme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Programme not found")

    full = user.get("role") in ("admin", "lecturer") and _is_owner(user, programme)
    if not full and not await active_enrolment(db, user["_id"], programme["_id"]):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only enrolled students can view attendance for this programme",
        )
    return await _build_report(db, programme, user, full)


# --------------------------------------------------------------------------
# Cross-course overview (admin menu page)
# --------------------------------------------------------------------------


@router.get("/attendance/overview", response_model=dict)
async def attendance_overview(user: dict = Depends(require_staff)):
    """Attendance rate per programme for every course the staff member owns."""
    db = get_db()
    query: dict = {}
    if user.get("role") != "admin":
        query["$or"] = [{"created_by": None}, {"created_by": user["_id"]}]
    programmes = await db.programmes.find(query).sort("title", 1).to_list(500)
    pids = [p["_id"] for p in programmes]
    if not pids:
        return {"items": []}

    sessions = await db.live_sessions.find({"programme_id": {"$in": pids}}).to_list(5000)
    records = await db.session_attendance.find({"programme_id": {"$in": pids}}).to_list(20000)
    enrols = await db.enrolments.find({"programme_id": {"$in": pids}}).to_list(5000)

    by_programme_sessions: dict[str, list[dict]] = {}
    for s in sessions:
        by_programme_sessions.setdefault(s["programme_id"], []).append(s)
    by_programme_records: dict[str, list[dict]] = {}
    for r in records:
        by_programme_records.setdefault(r["programme_id"], []).append(r)
    roster: dict[str, set[str]] = {}
    for e in enrols:
        roster.setdefault(e["programme_id"], set()).add(e["user_id"])

    items = []
    now = _now()
    for p in programmes:
        pid = p["_id"]
        p_sessions = by_programme_sessions.get(pid, [])
        rows = by_programme_records.get(pid, [])
        marked_session_ids = {r["session_id"] for r in rows}
        marked_sessions = sum(
            1 for s in p_sessions if s.get("attendance_taken") or s["_id"] in marked_session_ids
        )
        held_sessions = 0
        for s in p_sessions:
            start = _aware(s.get("start_time"))
            if start and start.timestamp() + (s.get("duration_min") or 60) * 60 <= now.timestamp():
                held_sessions += 1
        per_user: dict[str, dict] = {uid: _empty_counts() for uid in roster.get(pid, set())}
        for r in rows:
            per_user.setdefault(r["user_id"], _empty_counts())
            _tally(per_user[r["user_id"]], r.get("status"))
        rates = [r for r in (_rate(c) for c in per_user.values()) if r is not None]
        avg = round(sum(rates) / len(rates), 1) if rates else None
        items.append(
            {
                "programme_id": pid,
                "title": p.get("title"),
                "slug": p.get("slug"),
                "students": len(per_user),
                "sessions_held": held_sessions,
                "sessions_marked": marked_sessions,
                "students_with_attendance": len(rates),
                "average_rate": avg,
            }
        )
    return {"items": items}


# --------------------------------------------------------------------------
# The logged-in student's own rates across their programmes
# --------------------------------------------------------------------------


@router.get("/attendance/mine", response_model=dict)
async def my_attendance(user: dict = Depends(get_current_user)):
    """Attendance rate for each programme the student is enrolled in."""
    db = get_db()
    records = await db.session_attendance.find({"user_id": user["_id"]}).to_list(5000)
    if not records:
        return {"items": []}

    pids = list({r["programme_id"] for r in records if r.get("programme_id")})
    programmes = await db.programmes.find({"_id": {"$in": pids}}).to_list(500)
    by_pid = {p["_id"]: p for p in programmes}
    sessions = await db.live_sessions.find({"programme_id": {"$in": pids}}).to_list(5000)
    own_session_ids = {r["session_id"] for r in records}
    marked_by_pid: dict[str, int] = {}
    for s in sessions:
        if s.get("attendance_taken") or s["_id"] in own_session_ids:
            marked_by_pid[s["programme_id"]] = marked_by_pid.get(s["programme_id"], 0) + 1

    by_pid_records: dict[str, list[dict]] = {}
    for r in records:
        by_pid_records.setdefault(r.get("programme_id"), []).append(r)

    items = []
    for pid, rows in by_pid_records.items():
        counts = _empty_counts()
        for r in rows:
            _tally(counts, r.get("status"))
        p = by_pid.get(pid) or {}
        items.append(
            {
                "programme_id": pid,
                "title": p.get("title"),
                "slug": p.get("slug"),
                "counts": counts,
                "sessions_marked": marked_by_pid.get(pid, 0),
                "rate": _rate(counts),
            }
        )
    items.sort(key=lambda i: (i["rate"] is None, -(i["rate"] or 0), (i["title"] or "").lower()))
    return {"items": items}
