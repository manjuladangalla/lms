"""One-time registration-number renumber + certificate reset migration.

Test students entered before the first real student are left untouched. The first
real student is identified by NLPA/2026/ENG/0021 (or 00220 if already renumbered)
and becomes NLPA/2026/ENG/00220; subsequent students follow by entry time.
"""

from datetime import datetime, timezone

MIGRATION_ID = "registration_renumber_2026_00220_v2"
FIRST_NUMBER = 220
PREFIX = "NLPA/2026/ENG/"
ANCHOR_TAIL = 21


def _number_tail(value) -> int | None:
    raw = str(value or "").strip()
    tail = raw.rsplit("/", 1)[-1]
    return int(tail) if tail.isdigit() else None


async def renumber_students_and_clear_certificates(db) -> dict:
    students = (
        await db.users.find({"role": "student"})
        .sort([("created_at", 1), ("_id", 1)])
        .to_list(length=100000)
    )
    if not students:
        return {"skipped": "no students"}

    # Find the first real student: the one currently numbered .../0021
    anchor_index = None
    for idx, user in enumerate(students):
        if _number_tail(user.get("student_number")) == ANCHOR_TAIL:
            anchor_index = idx
            break
    if anchor_index is None:
        # Already renumbered? Start from .../00220 if present.
        for idx, user in enumerate(students):
            if _number_tail(user.get("student_number")) == FIRST_NUMBER:
                anchor_index = idx
                break
    if anchor_index is None:
        return {"skipped": "anchor student .../0021 not found"}

    real_students = students[anchor_index:]
    sequence = FIRST_NUMBER
    renumbered = 0
    for user in real_students:
        number = f"{PREFIX}{sequence:05d}"
        if user.get("student_number") != number:
            await db.users.update_one(
                {"_id": user["_id"]},
                {
                    "$set": {
                        "student_number": number,
                        "updated_at": datetime.now(timezone.utc),
                    }
                },
            )
            renumbered += 1
        sequence += 1

    certificates = await db.certificates.delete_many({})
    await db.enrolments.update_many(
        {"certificate_id": {"$ne": None}},
        {"$unset": {"certificate_id": ""}},
    )

    return {
        "students_renumbered": renumbered,
        "first_number": f"{PREFIX}{FIRST_NUMBER:05d}",
        "last_number": f"{PREFIX}{sequence - 1:05d}" if sequence > FIRST_NUMBER else None,
        "certificates_deleted": certificates.deleted_count,
    }


async def run_registration_renumber_once(db) -> dict | None:
    """Run the migration once, controlled by a settings flag."""
    flag = await db.settings.find_one({"_id": MIGRATION_ID})
    if flag:
        return None
    result = await renumber_students_and_clear_certificates(db)
    if result.get("skipped"):
        # Do not mark as done — allow a later boot after the anchor is corrected.
        return result
    await db.settings.insert_one(
        {
            "_id": MIGRATION_ID,
            "ran_at": datetime.now(timezone.utc),
            **result,
        }
    )
    return result

