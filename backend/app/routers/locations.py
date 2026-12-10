"""Reusable countries, districts and cities for student addresses."""

import re
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.deps import require_admin, require_staff
from app.models.common import MessageOut, serialize, serialize_many

router = APIRouter(prefix="/locations", tags=["locations"])

TYPES = ("country", "district", "city")
FIELD_BY_TYPE = {"country": "country_id", "district": "district_id", "city": "city_id"}
NAME_BY_TYPE = {"country": "country", "district": "district", "city": "city"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _name_taken(db, type_: str, name: str, exclude_id: str | None = None) -> bool:
    query: dict = {"type": type_, "name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}}
    if exclude_id:
        query["_id"] = {"$ne": exclude_id}
    return bool(await db.locations.find_one(query))


async def ensure_default_country(db) -> dict:
    """Make sure Sri Lanka exists as the default country."""
    doc = await db.locations.find_one({"type": "country", "name": {"$regex": "^Sri Lanka$", "$options": "i"}})
    if doc:
        return doc
    doc = {
        "_id": uuid4().hex,
        "type": "country",
        "name": "Sri Lanka",
        "created_at": _now(),
        "updated_at": _now(),
    }
    await db.locations.insert_one(doc)
    return doc


class LocationIn(BaseModel):
    type: str = Field(pattern="^(country|district|city)$")
    name: str = Field(min_length=1, max_length=120)


class LocationUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


@router.get("", response_model=list[dict])
async def list_locations(type: str = Query(..., pattern="^(country|district|city)$"), _: dict = Depends(require_staff)):
    db = get_db()
    if type == "country":
        await ensure_default_country(db)
    docs = await db.locations.find({"type": type}).sort("name", 1).to_list(2000)
    field = FIELD_BY_TYPE[type]
    counts: dict[str, int] = {}
    async for row in db.users.aggregate(
        [
            {"$match": {"role": "student", field: {"$ne": None}}},
            {"$group": {"_id": f"${field}", "count": {"$sum": 1}}},
        ]
    ):
        counts[row["_id"]] = row["count"]
    items = serialize_many(docs)
    for item in items:
        item["student_count"] = counts.get(item["id"], 0)
    return items


@router.post("", response_model=dict)
async def create_location(body: LocationIn, _: dict = Depends(require_admin)):
    db = get_db()
    name = body.name.strip()
    if await _name_taken(db, body.type, name):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"This {body.type} already exists")
    doc = {
        "_id": uuid4().hex,
        "type": body.type,
        "name": name,
        "created_at": _now(),
        "updated_at": _now(),
    }
    await db.locations.insert_one(doc)
    return serialize(doc)


@router.patch("/{location_id}", response_model=dict)
async def update_location(location_id: str, body: LocationUpdate, _: dict = Depends(require_admin)):
    db = get_db()
    doc = await db.locations.find_one({"_id": location_id})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Location not found")
    name = body.name.strip()
    if name.lower() != (doc.get("name") or "").lower() and await _name_taken(db, doc["type"], name, location_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"This {doc['type']} already exists")
    update = {"name": name, "updated_at": _now()}
    await db.locations.update_one({"_id": location_id}, {"$set": update})
    await db.users.update_many(
        {FIELD_BY_TYPE[doc["type"]]: location_id},
        {"$set": {NAME_BY_TYPE[doc["type"]]: name, "updated_at": _now()}},
    )
    doc.update(update)
    return serialize(doc)


@router.delete("/{location_id}", response_model=MessageOut)
async def delete_location(location_id: str, _: dict = Depends(require_admin)):
    db = get_db()
    doc = await db.locations.find_one({"_id": location_id})
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Location not found")
    if await db.users.count_documents({FIELD_BY_TYPE[doc["type"]]: location_id}):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"This {doc['type']} is still used by students")
    await db.locations.delete_one({"_id": location_id})
    return MessageOut(message=f"{doc['type'].title()} deleted")
