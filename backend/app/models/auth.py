from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

RoleLiteral = Literal["admin", "lecturer", "counselor", "student", "parent"]


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    phone: str = Field(min_length=5, max_length=32)
    # Optional identity details — students can add them later too
    nic_number: str | None = Field(default=None, max_length=32)
    passport_number: str | None = Field(default=None, max_length=32)


class VerifyOtpIn(BaseModel):
    email: EmailStr
    code: str = Field(min_length=4, max_length=12)


class ResendOtpIn(BaseModel):
    email: EmailStr


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class GoogleAuthIn(BaseModel):
    id_token: str | None = None
    code: str | None = None
    redirect_uri: str | None = None


class RefreshIn(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    id: str
    name: str
    email: str
    phone: str | None = None
    avatar_url: str | None = None
    role: str
    status: str = "active"
    theme: str = "normal"
    specialty: str | None = None
    bio: str | None = None
    google_id: str | None = None
    email_verified: bool = False
    student_number: str | None = None
    nic_number: str | None = None
    passport_number: str | None = None
    driving_licence_number: str | None = None
    initial_name: str | None = None
    certificate_name_mode: str | None = "full"
    address: str | None = None
    batch_id: str | None = None
    batch_name: str | None = None
    batch_start_year: int | None = None
    batch_start_month: int | None = None
    batch_end_year: int | None = None
    batch_end_month: int | None = None
    section: str | None = None
    section_id: str | None = None
    city: str | None = None
    city_id: str | None = None
    district: str | None = None
    district_id: str | None = None
    country: str | None = None
    country_id: str | None = None
    # Uploaded photos of the identity documents
    nic_image_url: str | None = None
    passport_image_url: str | None = None
    driving_licence_image_url: str | None = None
    # Certificate delivery
    certificate_delivery_method: str | None = None
    courier_provider: str | None = None
    courier_payment_option: str | None = None
    courier_contact_number: str | None = None
    bus_route_number: str | None = None
    bus_route_name: str | None = None
    bus_time: str | None = None
    bus_contact_number: str | None = None
    created_at: datetime | None = None
    joined_date: datetime | None = None
    exam_date: datetime | None = None


class UserAdminUpdate(BaseModel):
    name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    role: RoleLiteral | None = None
    status: str | None = None
    specialty: str | None = Field(default=None, max_length=160)
    bio: str | None = Field(default=None, max_length=1000)
    nic_number: str | None = Field(default=None, max_length=32)
    passport_number: str | None = Field(default=None, max_length=32)
    driving_licence_number: str | None = Field(default=None, max_length=32)
    # Student profile
    student_number: str | None = Field(default=None, max_length=64)
    initial_name: str | None = Field(default=None, max_length=160)
    certificate_name_mode: Literal["full", "initial"] | None = None
    address: str | None = Field(default=None, max_length=500)
    batch_id: str | None = Field(default=None, max_length=64)
    batch_name: str | None = Field(default=None, max_length=120)
    batch_start_year: int | None = Field(default=None, ge=1990, le=2100)
    batch_start_month: int | None = Field(default=None, ge=1, le=12)
    batch_end_year: int | None = Field(default=None, ge=1990, le=2100)
    batch_end_month: int | None = Field(default=None, ge=1, le=12)
    section: str | None = Field(default=None, max_length=64)
    section_id: str | None = Field(default=None, max_length=64)
    city: str | None = Field(default=None, max_length=120)
    city_id: str | None = Field(default=None, max_length=64)
    district: str | None = Field(default=None, max_length=120)
    district_id: str | None = Field(default=None, max_length=64)
    country: str | None = Field(default=None, max_length=120)
    country_id: str | None = Field(default=None, max_length=64)
    joined_date: datetime | None = None
    exam_date: datetime | None = None
    # Photos of the identity documents (uploaded via /upload)
    avatar_url: str | None = Field(default=None, max_length=2000)
    nic_image_url: str | None = Field(default=None, max_length=2000)
    passport_image_url: str | None = Field(default=None, max_length=2000)
    driving_licence_image_url: str | None = Field(default=None, max_length=2000)
    # Certificate delivery
    certificate_delivery_method: Literal["courier", "bus"] | None = None
    courier_provider: str | None = Field(default=None, max_length=160)
    courier_payment_option: Literal["paid", "cash_on_delivery"] | None = None
    courier_contact_number: str | None = Field(default=None, max_length=32)
    bus_route_number: str | None = Field(default=None, max_length=64)
    bus_route_name: str | None = Field(default=None, max_length=160)
    bus_time: str | None = Field(default=None, max_length=64)
    bus_contact_number: str | None = Field(default=None, max_length=32)

    @field_validator("certificate_delivery_method", "courier_payment_option", mode="before")
    @classmethod
    def _blank_choice_to_none(cls, value):
        if value == "":
            return None
        return value


def clean_identity(value: str | None) -> str | None:
    """Trim an optional NIC/passport value; blank becomes None."""
    text = (value or "").strip()
    return text[:32] or None


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=128)


class ThemeIn(BaseModel):
    theme: str = Field(pattern="^(light|dark|normal)$")
