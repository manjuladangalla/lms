from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.database import close_db, connect_db, get_db
from app.core.redis import close_redis, connect_redis
from app.events import router as events_router, start_events, stop_events
from app.routers import assignments, attendance, auth, batches, commerce, content, counselling, dashboard, learning, live, locations, notes, parents, sections, site, system, upload, users
from app.services.storage import ensure_bucket


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()
    try:
        await connect_redis()
    except Exception as exc:
        print(f"[warn] Redis unavailable: {exc}")
    # Idempotent role migration: legacy "instructor" → "lecturer"
    try:
        result = await get_db().users.update_many({"role": "instructor"}, {"$set": {"role": "lecturer"}})
        if result.modified_count:
            print(f"[migrate] renamed {result.modified_count} user(s): role instructor -> lecturer")
    except Exception as exc:
        print(f"[warn] role migration skipped: {exc}")
    # Give every existing student a student number (STU-00001 …)
    try:
        from app.services.student_numbers import backfill_student_numbers

        filled = await backfill_student_numbers(get_db())
        if filled:
            print(f"[migrate] generated student numbers for {filled} student(s)")
    except Exception as exc:
        print(f"[warn] student number backfill skipped: {exc}")
    # Auto-seed demo content (settings, users, English programmes, plans, banners…)
    # Idempotent: replaces old demo programmes with the three English ones on first start only.
    try:
        from app.seed import seed_db

        await seed_db(get_db())
    except Exception as exc:
        print(f"[warn] seed skipped: {exc}")
    # Copy NIC / passport onto certificates issued before identity was stored
    try:
        from app.services.certificate_identity import (
            backfill_certificate_identity,
            backfill_certificate_titles,
            backfill_student_register_numbers,
        )

        filled = await backfill_certificate_identity(get_db())
        if filled:
            print(f"[migrate] added student identity to {filled} certificate(s)")
        titled = await backfill_certificate_titles(get_db())
        if titled:
            print(f"[migrate] set certificate title on {titled} certificate(s)")
        numbered = await backfill_student_register_numbers(get_db())
        if numbered:
            print(f"[migrate] aligned {numbered} student number(s) with their certificate register number")
        from app.services.progress import repair_overfull_progress, repair_progress_from_marks

        repaired = await repair_overfull_progress(get_db())
        if repaired:
            print(f"[migrate] recalculated {repaired} enrolment(s) with progress over 100%")
        marked = await repair_progress_from_marks(get_db())
        if marked:
            print(f"[migrate] set progress from entered marks for {marked} enrolment(s)")
        from app.services.registration_migration import run_registration_renumber_once

        renumbered = await run_registration_renumber_once(get_db())
        if renumbered and not renumbered.get("skipped"):
            print(f"[migrate] renumbered students from {renumbered['first_number']} to {renumbered['last_number']} and removed {renumbered['certificates_deleted']} certificate(s)")
        elif renumbered:
            print(f"[migrate] registration renumber skipped: {renumbered['skipped']}")
        from app.services.name_spacing_migration import run_double_space_names_once

        spaced = await run_double_space_names_once(get_db())
        if spaced:
            print(f"[migrate] double-spaced names for {spaced['users_updated']} student(s), {spaced['certificates_updated']} certificate(s)")
    except Exception as exc:
        print(f"[warn] certificate identity backfill skipped: {exc}")
    await ensure_bucket()
    await start_events()
    yield
    await stop_events()
    await close_redis()
    await close_db()


app = FastAPI(title=settings.app_name, lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": str(exc) if settings.debug else "Internal server error"})


@app.get("/health")
async def health():
    return {"status": "ok"}


api = settings.api_prefix
app.include_router(auth.router, prefix=api)
app.include_router(users.router, prefix=api)
app.include_router(batches.router, prefix=api)
app.include_router(sections.router, prefix=api)
app.include_router(locations.router, prefix=api)
app.include_router(site.router, prefix=api)
app.include_router(system.router, prefix=api)
app.include_router(upload.router, prefix=api)
app.include_router(content.router, prefix=api)
app.include_router(commerce.router, prefix=api)
app.include_router(learning.router, prefix=api)
app.include_router(live.router, prefix=api)
app.include_router(attendance.router, prefix=api)
app.include_router(assignments.router, prefix=api)
app.include_router(counselling.router, prefix=api)
app.include_router(parents.router, prefix=api)
app.include_router(notes.router, prefix=api)
app.include_router(dashboard.router, prefix=api)
app.include_router(events_router, prefix=api)


@app.get("/media/{key:path}")
async def serve_local_media(key: str):
    """Serve locally stored files (storage backend = local)."""
    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    from app.core.system_config import get_system_config

    cfg = (await get_system_config())["storage"]
    root = Path(cfg.get("local_dir") or settings.upload_dir).resolve()
    path = (root / key).resolve()
    if not str(path).startswith(str(root)) or not path.is_file():
        raise HTTPException(status_code=404, detail="Not found")

    with path.open("rb") as f:
        head = f.read(16)
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        media_type = "image/png"
    elif head.startswith(b"%PDF"):
        media_type = "application/pdf"
    elif head.startswith(b"\xff\xd8\xff"):
        media_type = "image/jpeg"
    elif head.startswith((b"GIF87a", b"GIF89a")):
        media_type = "image/gif"
    elif head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        media_type = "image/webp"
    else:
        import mimetypes

        media_type = mimetypes.guess_type(key)[0] or "application/octet-stream"

    # Uploaded files get a unique key (uuid), so they never change: cache them hard.
    if media_type.startswith("image/"):
        cache_control = "public, max-age=31536000, immutable"
    else:
        cache_control = "public, max-age=86400"
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": cache_control})
