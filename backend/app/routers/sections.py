"""Student sections (class groups).

Like batches, staff can create a section once and select it when adding or
editing a student.
"""

import re
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.deps import require_admin, require_staff
from app.models.common import MessageOut, serialize, serialize_many

router = APIRouter(prefix="/sections", tags=["sections"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _name_taken(db, name: str, exclude_id: str | None = None) -> bool:
    query: dict = {"name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}}
    if exclude_id:
        query["_id"] = {"$ne": exclude_id}
    return bool(await db.sections.find_one(query))


async def _ensure_sections_from_users(db) -> int:
    """Turn section text stored on older student records into section docs."""
    cursor = db.users.find({"role": "student", "section": {"$ne": None}})
    linked = 0
    async for user in cursor:
        if user.get("section_id"):
            continue
        name = (user.get("section") or "").strip()
        if not name:
            continue
        existing = await db.sections.find_one({"name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}})
        if not existing:
            existing = {
                "_id": uuid4().hex,
                "name": name,
                "created_at": _now(),
                "updated_at": _now(),
            }
            await db.sections.insert_one(existing)
        await db.users.update_one(
            {"_id": user["_id"]},
            {"$set": {"section_id": existing["_id"], "updated_at": _now()}},
        )
        linked += 1
    return linked


class SectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


@router.get("", response_model=list[dict])
async def list_sections(_: dict = Depends(require_staff)):
    db = get_db()
    await _ensure_sections_from_users(db)
    sections = await db.sections.find().sort("name", 1).to_list(1000)
    counts: dict[str, int] = {}
    async for row in db.users.aggregate(
        [
            {"$match": {"role": "student", "section_id": {"$ne": None}}},
            {"$group": {"_id": "$section_id", "count": {"$sum": 1}}},
        ]
    ):
        counts[row["_id"]] = row["count"]
    items = serialize_many(sections)
    for item in items:
        item["student_count"] = counts.get(item["id"], 0)
    return items


@router.post("", response_model=dict)
async def create_section(body: SectionIn, _: dict = Depends(require_admin)):
    db = get_db()
    name = body.name.strip()
    if await _name_taken(db, name):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A section with this name already exists")
    doc = {
        "_id": uuid4().hex,
        "name": name,
        "created_at": _now(),
        "updated_at": _now(),
    }
    await db.sections.insert_one(doc)
    return serialize(doc)


@router.patch("/{section_id}", response_model=dict)
async def update_section(section_id: str, body: SectionIn, _: dict = Depends(require_admin)):
    db = get_db()
    doc = await db.sections.find_one({"_id": section_id})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Section not found")
    name = body.name.strip()
    if name.lower() != (doc.get("name") or "").lower() and await _name_taken(db, name, section_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A section with this name already exists")
    update = {"name": name, "updated_at": _now()}
    await db.sections.update_one({"_id": section_id}, {"$set": update})
    await db.users.update_many(
        {"section_id": section_id},
        {"$set": {"section": name, "updated_at": _now()}},
    )
    doc.update(update)
    return serialize(doc)


@router.delete("/{section_id}", response_model=MessageOut)
async def delete_section(section_id: str, _: dict = Depends(require_admin)):
    db = get_db()
    if not await db.sections.find_one({"_id": section_id}):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Section not found")
    if await db.users.count_documents({"section_id": section_id}):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "This section still has students assigned to it",
        )
    await db.sections.delete_one({"_id": section_id})
    return MessageOut(message="Section deleted")
