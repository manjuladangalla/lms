from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.database import get_db
from app.core.deps import require_admin, require_staff
from app.core.security import hash_password
from app.models.auth import UserAdminUpdate, UserOut, clean_identity
from app.models.common import MessageOut, Page, serialize, serialize_many
from app.routers.locations import ensure_default_country
from app.services.student_numbers import next_student_number

router = APIRouter(prefix="/users", tags=["users"])


def _as_int(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_dt(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _clean_batch(body: dict) -> dict:
    return {
        "batch_name": (body.get("batch_name") or "").strip() or None,
        "batch_start_year": _as_int(body.get("batch_start_year")),
        "batch_start_month": _as_int(body.get("batch_start_month")),
        "batch_end_year": _as_int(body.get("batch_end_year")),
        "batch_end_month": _as_int(body.get("batch_end_month")),
    }


def _validate_batch(batch: dict) -> None:
    start_year = batch["batch_start_year"]
    start_month = batch["batch_start_month"]
    end_year = batch["batch_end_year"]
    end_month = batch["batch_end_month"]
    if not all((start_year, start_month, end_year, end_month)):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Batch start and end year/month are required for students",
        )
    if not (1 <= start_month <= 12 and 1 <= end_month <= 12):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Batch months must be between 1 and 12")
    if not (1990 <= start_year <= 2100 and 1990 <= end_year <= 2100):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Batch years must be between 1990 and 2100")
    if (start_year, start_month) > (end_year, end_month):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Batch start must be before the batch end")


@router.get("", response_model=Page[UserOut])
async def list_users(
    actor: dict = Depends(require_staff),
    q: str | None = None,
    role: str | None = None,
    status_: str | None = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    """List users. Admins see every role (needed by the Users page); lecturers
    only see students, so they can search for one when issuing a certificate."""
    db = get_db()
    is_admin = actor["role"] == "admin"
    query: dict = {}
    if not is_admin:
        role = "student"
    if q:
        query["$or"] = [
            {"name": {"$regex": q, "$options": "i"}},
            {"email": {"$regex": q, "$options": "i"}},
            {"phone": {"$regex": q, "$options": "i"}},
            {"student_number": {"$regex": q, "$options": "i"}},
            {"nic_number": {"$regex": q, "$options": "i"}},
            {"passport_number": {"$regex": q, "$options": "i"}},
            {"address": {"$regex": q, "$options": "i"}},
            {"batch_name": {"$regex": q, "$options": "i"}},
            {"section": {"$regex": q, "$options": "i"}},
            {"city": {"$regex": q, "$options": "i"}},
            {"district": {"$regex": q, "$options": "i"}},
            {"country": {"$regex": q, "$options": "i"}},
            {"initial_name": {"$regex": q, "$options": "i"}},
        ]
    if role:
        query["role"] = role
    if status_:
        query["status"] = status_
    total = await db.users.count_documents(query)
    cursor = db.users.find(query).sort("created_at", -1).skip((page - 1) * size).limit(size)
    return Page[UserOut](
        items=serialize_many(await cursor.to_list(length=size)),
        total=total,
        page=page,
        size=size,
    )


@router.post("", response_model=UserOut)
async def create_user(body: dict, _: dict = Depends(require_admin)):
    db = get_db()
    email = (body.get("email") or "").lower()
    if not email or not body.get("name"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "name and email required")
    if await db.users.find_one({"email": email}):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Email already exists")
    role = body.get("role") or "student"
    if role not in ("admin", "lecturer", "counselor", "student", "parent"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "role must be admin, lecturer, counselor, student or parent")
    status_val = body.get("status") or "active"
    if status_val not in ("active", "suspended"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "status must be active or suspended")
    is_student = role == "student"
    address = (body.get("address") or "").strip() or None
    initial_name = (body.get("initial_name") or "").strip() or None
    section = (body.get("section") or "").strip() or None
    section_id = (body.get("section_id") or "").strip() or None
    if section_id:
        section_doc = await db.sections.find_one({"_id": section_id})
        if not section_doc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Section not found")
        section = section_doc.get("name")
    city = (body.get("city") or "").strip() or None
    district = (body.get("district") or "").strip() or None
    country = (body.get("country") or "").strip() or None
    city_id = (body.get("city_id") or "").strip() or None
    district_id = (body.get("district_id") or "").strip() or None
    country_id = (body.get("country_id") or "").strip() or None
    for id_value, type_, setter in (
        (city_id, "city", "city"),
        (district_id, "district", "district"),
        (country_id, "country", "country"),
    ):
        if not id_value:
            continue
        loc = await db.locations.find_one({"_id": id_value})
        if not loc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"{type_.title()} not found")
        if type_ == "city":
            city = loc.get("name")
        elif type_ == "district":
            district = loc.get("name")
        else:
            country = loc.get("name")
    if is_student and not country and not country_id:
        default_country = await ensure_default_country(db)
        country = default_country.get("name")
        country_id = default_country["_id"]
    certificate_name_mode = body.get("certificate_name_mode") or "full"
    if certificate_name_mode not in ("full", "initial"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "certificate_name_mode must be full or initial")
    batch_id = (body.get("batch_id") or "").strip() or None
    batch = _clean_batch(body)
    if batch_id:
        batch_doc = await db.batches.find_one({"_id": batch_id})
        if not batch_doc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Batch not found")
        batch = {
            "batch_name": batch_doc.get("name"),
            "batch_start_year": batch_doc.get("start_year"),
            "batch_start_month": batch_doc.get("start_month"),
            "batch_end_year": batch_doc.get("end_year"),
            "batch_end_month": batch_doc.get("end_month"),
        }
    requested_number = (body.get("student_number") or "").strip() or None
    if is_student:
        if not address:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Address is required for students")
        if not initial_name:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Name with initials is required for students",
            )
        _validate_batch(batch)
        if requested_number and await db.users.find_one({"student_number": requested_number}):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Student number already exists")
    user = {
        "_id": uuid4().hex,
        "name": body["name"],
        "email": email,
        "password_hash": hash_password(body.get("password") or "changeme123"),
        "phone": body.get("phone"),
        "role": role,
        "status": status_val,
        "theme": "normal",
        "avatar_url": None,
        "specialty": (body.get("specialty") or None) if role == "counselor" else None,
        "bio": (body.get("bio") or None) if role == "counselor" else None,
        "google_id": None,
        "email_verified": True,
        # Auto-generated for students unless staff supply their own number
        "student_number": (
            requested_number
            if requested_number
            else (await next_student_number(db) if is_student else None)
        ),
        "address": address if is_student else None,
        "initial_name": initial_name if is_student else None,
        "certificate_name_mode": certificate_name_mode if is_student else None,
        "batch_id": batch_id if is_student else None,
        "batch_name": batch["batch_name"] if is_student else None,
        "batch_start_year": batch["batch_start_year"] if is_student else None,
        "batch_start_month": batch["batch_start_month"] if is_student else None,
        "batch_end_year": batch["batch_end_year"] if is_student else None,
        "batch_end_month": batch["batch_end_month"] if is_student else None,
        "section_id": section_id if is_student else None,
        "section": section if is_student else None,
        "city": city if is_student else None,
        "city_id": city_id if is_student else None,
        "district": district if is_student else None,
        "district_id": district_id if is_student else None,
        "country": country if is_student else None,
        "country_id": country_id if is_student else None,
        "nic_number": clean_identity(body.get("nic_number")),
        "passport_number": clean_identity(body.get("passport_number")),
        "joined_date": _as_dt(body.get("joined_date")) or datetime.now(timezone.utc),
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }
    await db.users.insert_one(user)
    return serialize(user)


@router.get("/{user_id}", response_model=UserOut)
async def get_user(user_id: str, _: dict = Depends(require_admin)):
    db = get_db()
    user = await db.users.find_one({"_id": user_id})
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return serialize(user)


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(user_id: str, body: UserAdminUpdate, _: dict = Depends(require_admin)):
    db = get_db()
    user = await db.users.find_one({"_id": user_id})
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    data = {k: v for k, v in body.model_dump(exclude_unset=True).items()}
    if "student_number" in data:
        number = (data.get("student_number") or "").strip() or None
        data["student_number"] = number
        if number and await db.users.find_one({"student_number": number, "_id": {"$ne": user_id}}):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Student number already exists")
    for key in ("nic_number", "passport_number", "driving_licence_number"):
        if key in data:
            data[key] = clean_identity(data[key])  # blank clears the value
    if "address" in data:
        data["address"] = (data["address"] or "").strip() or None
    if "initial_name" in data:
        data["initial_name"] = (data["initial_name"] or "").strip() or None
    if "certificate_name_mode" in data:
        data["certificate_name_mode"] = data["certificate_name_mode"] or "full"
    if "batch_name" in data:
        data["batch_name"] = (data["batch_name"] or "").strip() or None
    if "batch_id" in data:
        batch_id = (data.get("batch_id") or "").strip() or None
        data["batch_id"] = batch_id
        if batch_id:
            batch_doc = await db.batches.find_one({"_id": batch_id})
            if not batch_doc:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Batch not found")
            data["batch_name"] = batch_doc.get("name")
            data["batch_start_year"] = batch_doc.get("start_year")
            data["batch_start_month"] = batch_doc.get("start_month")
            data["batch_end_year"] = batch_doc.get("end_year")
            data["batch_end_month"] = batch_doc.get("end_month")
        else:
            data.update(
                {
                    "batch_name": None,
                    "batch_start_year": None,
                    "batch_start_month": None,
                    "batch_end_year": None,
                    "batch_end_month": None,
                }
            )
    if "section" in data:
        data["section"] = (data["section"] or "").strip() or None
    if "section_id" in data:
        section_id = (data.get("section_id") or "").strip() or None
        data["section_id"] = section_id
        if section_id:
            section_doc = await db.sections.find_one({"_id": section_id})
            if not section_doc:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Section not found")
            data["section"] = section_doc.get("name")
        else:
            data["section"] = None
    for name_key in ("city", "district", "country"):
        if name_key in data:
            data[name_key] = (data[name_key] or "").strip() or None
    for id_key, name_key, type_ in (
        ("city_id", "city", "City"),
        ("district_id", "district", "District"),
        ("country_id", "country", "Country"),
    ):
        if id_key not in data:
            continue
        loc_id = (data.get(id_key) or "").strip() or None
        data[id_key] = loc_id
        if loc_id:
            loc = await db.locations.find_one({"_id": loc_id})
            if not loc:
                raise HTTPException(status.HTTP_404_NOT_FOUND, f"{type_} not found")
            data[name_key] = loc.get("name")
        else:
            data[name_key] = None
    delivery_text_fields = (
        "courier_provider",
        "courier_payment_option",
        "courier_contact_number",
        "bus_route_number",
        "bus_route_name",
        "bus_time",
        "bus_contact_number",
    )
    for key in delivery_text_fields:
        if key in data:
            data[key] = (data[key] or "").strip() or None
    if "certificate_delivery_method" in data:
        method = data["certificate_delivery_method"] or None
        data["certificate_delivery_method"] = method
        if method == "courier":
            for key in ("bus_route_number", "bus_route_name", "bus_time", "bus_contact_number"):
                data[key] = None
        elif method == "bus":
            for key in ("courier_provider", "courier_payment_option", "courier_contact_number"):
                data[key] = None
        else:
            for key in delivery_text_fields:
                data[key] = None
    if data:
        data["updated_at"] = datetime.now(timezone.utc)
        await db.users.update_one({"_id": user_id}, {"$set": data})
        user.update(data)
    return serialize(user)


@router.delete("/{user_id}", response_model=MessageOut)
async def delete_user(user_id: str, admin: dict = Depends(require_admin)):
    if user_id == admin["_id"]:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot delete yourself")
    db = get_db()
    result = await db.users.delete_one({"_id": user_id})
    if result.deleted_count == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return MessageOut(message="User deleted")
