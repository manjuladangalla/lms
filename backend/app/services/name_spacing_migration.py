"""One-time migration: put two spaces between words in every student's full name."""

from datetime import datetime, timezone

MIGRATION_ID = "student_fullname_double_space_2026"


def double_space_name(name: str | None) -> str:
    words = str(name or "").split()
    return "  ".join(words)


async def apply_double_space_names(db) -> dict:
    users = await db.users.find({"role": "student"}, {"_id": 1, "name": 1}).to_list(100000)
    updated_users = 0
    updated_certs = 0
    for user in users:
        new_name = double_space_name(user.get("name"))
        if not new_name or new_name == user.get("name"):
            continue
        await db.users.update_one(
            {"_id": user["_id"]},
            {"$set": {"name": new_name, "updated_at": datetime.now(timezone.utc)}},
        )
        certs = await db.certificates.update_many(
            {"user_id": user["_id"]},
            {"$set": {"student_name": new_name}},
        )
        updated_users += 1
        updated_certs += certs.modified_count
    return {"users_updated": updated_users, "certificates_updated": updated_certs}


async def run_double_space_names_once(db) -> dict | None:
    flag = await db.settings.find_one({"_id": MIGRATION_ID})
    if flag:
        return None
    result = await apply_double_space_names(db)
    await db.settings.insert_one(
        {
            "_id": MIGRATION_ID,
            "ran_at": datetime.now(timezone.utc),
            **result,
        }
    )
    return result
