"""Backfill student identity (NIC / passport) onto certificates issued before it was stored."""


async def backfill_certificate_identity(db) -> int:
    """Copy nic_number / passport_number from the student onto their certificates.

    Runs at startup. Only touches rows where the identity is still missing, so it is
    idempotent and cheap on subsequent boots.
    """
    cursor = db.certificates.find(
        {
            "user_id": {"$exists": True},
            "$or": [{"student_nic": {"$exists": False}}, {"student_nic": None}],
        },
        {"_id": 1, "user_id": 1},
    )
    rows = await cursor.to_list(length=20000)
    if not rows:
        return 0

    user_ids = list({r["user_id"] for r in rows if r.get("user_id")})
    if not user_ids:
        return 0
    users = await db.users.find(
        {"_id": {"$in": user_ids}}, {"_id": 1, "nic_number": 1, "passport_number": 1}
    ).to_list(length=len(user_ids))
    by_id = {u["_id"]: u for u in users}

    updated = 0
    for row in rows:
        user = by_id.get(row.get("user_id"))
        if not user:
            continue
        fields: dict = {}
        if user.get("nic_number"):
            fields["student_nic"] = user["nic_number"]
        if user.get("passport_number"):
            fields["student_passport"] = user["passport_number"]
        if not fields:
            continue
        await db.certificates.update_one({"_id": row["_id"]}, {"$set": fields})
        updated += 1
    return updated


async def backfill_certificate_titles(db) -> int:
    """Give older certificates the programme's configured certificate title."""
    docs = await db.certificates.find(
        {"$or": [{"certificate_title": {"$exists": False}}, {"certificate_title": None}]},
        {"_id": 1, "programme_id": 1, "programme_name": 1},
    ).to_list(length=20000)
    if not docs:
        return 0

    pids = list({d["programme_id"] for d in docs if d.get("programme_id")})
    programmes = await db.programmes.find(
        {"_id": {"$in": pids}}, {"_id": 1, "title": 1, "certificate_title": 1}
    ).to_list(length=len(pids)) if pids else []
    by_id = {p["_id"]: p for p in programmes}

    updated = 0
    for doc in docs:
        programme = by_id.get(doc.get("programme_id"))
        title = ((programme or {}).get("certificate_title") or "").strip() or (programme or {}).get("title") or doc.get("programme_name")
        if not title:
            continue
        await db.certificates.update_one({"_id": doc["_id"]}, {"$set": {"certificate_title": title}})
        updated += 1
    return updated


async def backfill_student_register_numbers(db) -> int:
    """Align each student's number with their certificate register number (NLPA/...).

    Only replaces auto-generated STU- numbers, so a number already set by hand or by
    an earlier certificate is left untouched.
    """
    certs = (
        await db.certificates.find(
            {"user_id": {"$exists": True}, "cert_no": {"$regex": "^NLPA/"}},
            {"user_id": 1, "cert_no": 1, "issued_at": 1},
        )
        .sort("issued_at", 1)
        .to_list(length=10000)
    )
    if not certs:
        return 0

    updated = 0
    seen: set[str] = set()
    for cert in certs:
        uid = cert.get("user_id")
        if not uid or uid in seen:
            continue
        seen.add(uid)
        user = await db.users.find_one({"_id": uid}, {"student_number": 1})
        if not user:
            continue
        number = (user.get("student_number") or "").strip()
        if not number or number.upper().startswith("STU-"):
            await db.users.update_one({"_id": uid}, {"$set": {"student_number": cert["cert_no"]}})
            updated += 1
        await db.certificates.update_many({"user_id": uid}, {"$set": {"student_number": cert["cert_no"]}})
    return updated
