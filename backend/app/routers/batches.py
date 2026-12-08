"""Student batches (intakes).

Staff define a batch once (name + start/end month) and then pick it from a
dropdown when creating or editing a student. The student record keeps a copy of
the batch name and dates so certificates/verify pages do not depend on extra
lookups.
"""

import re
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.deps import require_admin, require_staff
from app.models.common import MessageOut, serialize, serialize_many

router = APIRouter(prefix="/batches", tags=["batches"])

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


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt_month(year: int, month: int) -> str:
    return f"{MONTH_NAMES[month - 1]} {year}"


def _default_name(start_year: int, start_month: int, end_year: int, end_month: int) -> str:
    return f"{_fmt_month(start_year, start_month)} – {_fmt_month(end_year, end_month)}"


def _check_order(start_year: int, start_month: int, end_year: int, end_month: int) -> None:
    if (start_year, start_month) > (end_year, end_month):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Batch start must be before the batch end")


async def _name_taken(db, name: str, exclude_id: str | None = None) -> bool:
    query: dict = {"name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}}
    if exclude_id:
        query["_id"] = {"$ne": exclude_id}
    return bool(await db.batches.find_one(query))


async def _ensure_batches_from_users(db) -> int:
    """Turn batch data already stored on older student records into batch docs."""
    cursor = db.users.find(
        {
            "role": "student",
            "batch_start_year": {"$ne": None},
            "batch_end_year": {"$ne": None},
        }
    )
    linked = 0
    async for user in cursor:
        if user.get("batch_id"):
            continue
        start_year = user.get("batch_start_year")
        start_month = user.get("batch_start_month")
        end_year = user.get("batch_end_year")
        end_month = user.get("batch_end_month")
        if not all((start_year, start_month, end_year, end_month)):
            continue
        existing = await db.batches.find_one(
            {
                "start_year": start_year,
                "start_month": start_month,
                "end_year": end_year,
                "end_month": end_month,
            }
        )
        if not existing:
            name = (user.get("batch_name") or "").strip() or _default_name(
                start_year, start_month, end_year, end_month
            )
            if await _name_taken(db, name):
                name = f"{name} ({_fmt_month(start_year, start_month)})"
            existing = {
                "_id": uuid4().hex,
                "name": name,
                "start_year": start_year,
                "start_month": start_month,
                "end_year": end_year,
                "end_month": end_month,
                "created_at": _now(),
                "updated_at": _now(),
            }
            await db.batches.insert_one(existing)
        await db.users.update_one(
            {"_id": user["_id"]},
            {"$set": {"batch_id": existing["_id"], "updated_at": _now()}},
        )
        linked += 1
    return linked


def _check_batch(batch: dict) -> dict:
    if not batch.get("_id"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Batch not found")
    return batch


class BatchIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    start_year: int = Field(ge=1990, le=2100)
    start_month: int = Field(ge=1, le=12)
    end_year: int = Field(ge=1990, le=2100)
    end_month: int = Field(ge=1, le=12)


class BatchUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    start_year: int | None = Field(default=None, ge=1990, le=2100)
    start_month: int | None = Field(default=None, ge=1, le=12)
    end_year: int | None = Field(default=None, ge=1990, le=2100)
    end_month: int | None = Field(default=None, ge=1, le=12)


@router.get("", response_model=list[dict])
async def list_batches(_: dict = Depends(require_staff)):
    db = get_db()
    await _ensure_batches_from_users(db)
    batches = await db.batches.find().to_list(1000)
    counts: dict[str, int] = {}
    async for row in db.users.aggregate(
        [
            {"$match": {"role": "student", "batch_id": {"$ne": None}}},
            {"$group": {"_id": "$batch_id", "count": {"$sum": 1}}},
        ]
    ):
        counts[row["_id"]] = row["count"]
    items = serialize_many(batches)
    for item in items:
        item["student_count"] = counts.get(item["id"], 0)
    items.sort(key=lambda b: (b.get("start_year") or 0, b.get("start_month") or 0), reverse=True)
    return items


@router.post("", response_model=dict)
async def create_batch(body: BatchIn, _: dict = Depends(require_admin)):
    db = get_db()
    _check_order(body.start_year, body.start_month, body.end_year, body.end_month)
    name = (body.name or "").strip() or _default_name(
        body.start_year, body.start_month, body.end_year, body.end_month
    )
    if await _name_taken(db, name):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A batch with this name already exists")
    doc = {
        "_id": uuid4().hex,
        "name": name,
        "start_year": body.start_year,
        "start_month": body.start_month,
        "end_year": body.end_year,
        "end_month": body.end_month,
        "created_at": _now(),
        "updated_at": _now(),
    }
    await db.batches.insert_one(doc)
    return serialize(doc)


@router.patch("/{batch_id}", response_model=dict)
async def update_batch(batch_id: str, body: BatchUpdate, _: dict = Depends(require_admin)):
    db = get_db()
    batch = _check_batch(await db.batches.find_one({"_id": batch_id}) or {})
    data = body.model_dump(exclude_unset=True)
    start_year = data.get("start_year", batch["start_year"])
    start_month = data.get("start_month", batch["start_month"])
    end_year = data.get("end_year", batch["end_year"])
    end_month = data.get("end_month", batch["end_month"])
    _check_order(start_year, start_month, end_year, end_month)
    name = (data.get("name", batch["name"]) or "").strip() or _default_name(
        start_year, start_month, end_year, end_month
    )
    if name.lower() != (batch.get("name") or "").lower() and await _name_taken(db, name, batch_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A batch with this name already exists")
    update = {
        "name": name,
        "start_year": start_year,
        "start_month": start_month,
        "end_year": end_year,
        "end_month": end_month,
        "updated_at": _now(),
    }
    await db.batches.update_one({"_id": batch_id}, {"$set": update})
    # Keep the copy stored on each student in sync
    await db.users.update_many(
        {"batch_id": batch_id},
        {
            "$set": {
                "batch_name": name,
                "batch_start_year": start_year,
                "batch_start_month": start_month,
                "batch_end_year": end_year,
                "batch_end_month": end_month,
                "updated_at": _now(),
            }
        },
    )
    batch.update(update)
    return serialize(batch)


@router.delete("/{batch_id}", response_model=MessageOut)
async def delete_batch(batch_id: str, _: dict = Depends(require_admin)):
    db = get_db()
    _check_batch(await db.batches.find_one({"_id": batch_id}) or {})
    if await db.users.count_documents({"batch_id": batch_id}):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "This batch still has students assigned to it",
        )
    await db.batches.delete_one({"_id": batch_id})
    return MessageOut(message="Batch deleted")
