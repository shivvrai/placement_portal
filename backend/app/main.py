"""
CCIP — Campus Career & Curriculum Intelligence Platform

Main FastAPI application entry point.
"""

import asyncio
import uuid
from contextlib import asynccontextmanager
import os
from pathlib import Path
import time
from fastapi import FastAPI, Depends, Response
from fastapi.middleware.cors import CORSMiddleware
from slowapi.middleware import SlowAPIMiddleware
from slowapi.errors import RateLimitExceeded
from slowapi import _rate_limit_exceeded_handler
import redis.asyncio as aioredis
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.database import (
    AsyncSessionLocal,
    Base,
    IS_SQLITE,
    engine,
    set_db_ready_event,
)
from app.core.logging_config import configure_logging, logger
from app.middleware.rls import RowLevelSecurityMiddleware
from app.middleware.timing import TimingMiddleware
from app.middleware.rate_limit import limiter

# ─── API v1 Routers ─────────────────────────────────────────────
from app.api.v1.auth import router as auth_router
from app.api.v1.students import router as students_router
from app.api.v1.drives import router as drives_router
from app.api.v1.applications import router as applications_router
from app.api.v1.matching import router as matching_router
from app.api.v1.roadmap import router as roadmap_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.skills import router as skills_router
from app.api.v1.resume import router as resume_router
from app.api.v1.assessments import router as assessments_router
from app.api.v1.ums import router as ums_router
from app.api.v1.curriculum import router as curriculum_router
from app.api.v1.tpo import router as tpo_router
from app.api.v1.system import router as system_router
from app.api.v1.experiences import router as experiences_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.admin import router as admin_router
from app.api.v1.questions import router as questions_router
from app.api.v1.calendar import router as calendar_router
from app.api.v1.offer_letters import router as offer_letters_router
from app.api.v1.recruiter import router as recruiter_router
from app.api.v1.alumni import router as alumni_router
from app.api.v1.prep_resources import router as prep_router
from app.api.v1.feedback import router as feedback_router
from app.api.v1.company_reviews import router as company_reviews_router
from app.api.v1.tracker_vault import router as tracker_vault_router
from app.api.v1.faculty import router as faculty_router
from app.api.v1.portfolio import router as portfolio_router
from app.api.v1.exam_uploads import router as exam_uploads_router

# Import all models so SQLAlchemy registers them with Base.metadata
import app.models.user  # noqa: F401
from app.models.user import User as UserModel
import app.models.academic  # noqa: F401
import app.models.skill  # noqa: F401
import app.models.portfolio  # noqa: F401
import app.models.industry  # noqa: F401
import app.models.placement  # noqa: F401
import app.models.roadmap  # noqa: F401
import app.models.system  # noqa: F401
import app.models.notification  # noqa: F401
import app.models.cohort  # noqa: F401
import app.models.experiences  # noqa: F401
import app.models.announcements  # noqa: F401
import app.models.curriculum_proposal  # noqa: F401
import app.models.alumni  # noqa: F401
import app.models.prep_resources  # noqa: F401
import app.models.feedback  # noqa: F401
import app.models.company_reviews  # noqa: F401
import app.models.document_vault  # noqa: F401
import app.models.application_timeline  # noqa: F401
import app.models.exam_upload  # noqa: F401

settings = get_settings()

APP_START_TIME = time.time()


def _migrate_sqlite_columns(sync_conn):
    from sqlalchemy import text
    # projects: is_featured, thumbnail_url, status, role, team_size, highlights
    res = sync_conn.execute(text("PRAGMA table_info(projects)")).fetchall()
    cols = [r[1] for r in res]
    if cols:
        if "is_featured" not in cols:
            sync_conn.execute(text("ALTER TABLE projects ADD COLUMN is_featured BOOLEAN DEFAULT 0"))
        if "thumbnail_url" not in cols:
            sync_conn.execute(text("ALTER TABLE projects ADD COLUMN thumbnail_url VARCHAR(500)"))
        if "status" not in cols:
            sync_conn.execute(text("ALTER TABLE projects ADD COLUMN status VARCHAR(50) DEFAULT 'completed'"))
        if "role" not in cols:
            sync_conn.execute(text("ALTER TABLE projects ADD COLUMN role VARCHAR(100)"))
        if "team_size" not in cols:
            sync_conn.execute(text("ALTER TABLE projects ADD COLUMN team_size INTEGER DEFAULT 1"))
        if "highlights" not in cols:
            sync_conn.execute(text("ALTER TABLE projects ADD COLUMN highlights JSON"))

    # certifications: credential_id, certificate_image_url, skills_covered, is_verified
    res = sync_conn.execute(text("PRAGMA table_info(certifications)")).fetchall()
    cols = [r[1] for r in res]
    if cols:
        if "credential_id" not in cols:
            sync_conn.execute(text("ALTER TABLE certifications ADD COLUMN credential_id VARCHAR(200)"))
        if "certificate_image_url" not in cols:
            sync_conn.execute(text("ALTER TABLE certifications ADD COLUMN certificate_image_url VARCHAR(500)"))
        if "skills_covered" not in cols:
            sync_conn.execute(text("ALTER TABLE certifications ADD COLUMN skills_covered JSON"))
        if "is_verified" not in cols:
            sync_conn.execute(text("ALTER TABLE certifications ADD COLUMN is_verified BOOLEAN DEFAULT 0"))

    # internships: location, employment_type, is_current, stipend_monthly, offer_letter_url, completion_certificate_url, is_verified
    res = sync_conn.execute(text("PRAGMA table_info(internships)")).fetchall()
    cols = [r[1] for r in res]
    if cols:
        if "location" not in cols:
            sync_conn.execute(text("ALTER TABLE internships ADD COLUMN location VARCHAR(200)"))
        if "employment_type" not in cols:
            sync_conn.execute(text("ALTER TABLE internships ADD COLUMN employment_type VARCHAR(50) DEFAULT 'Internship'"))
        if "is_current" not in cols:
            sync_conn.execute(text("ALTER TABLE internships ADD COLUMN is_current BOOLEAN DEFAULT 0"))
        if "stipend_monthly" not in cols:
            sync_conn.execute(text("ALTER TABLE internships ADD COLUMN stipend_monthly NUMERIC(10, 2)"))
        if "offer_letter_url" not in cols:
            sync_conn.execute(text("ALTER TABLE internships ADD COLUMN offer_letter_url VARCHAR(500)"))
        if "completion_certificate_url" not in cols:
            sync_conn.execute(text("ALTER TABLE internships ADD COLUMN completion_certificate_url VARCHAR(500)"))
        if "is_verified" not in cols:
            sync_conn.execute(text("ALTER TABLE internships ADD COLUMN is_verified BOOLEAN DEFAULT 0"))

    # students: custom_slug
    res = sync_conn.execute(text("PRAGMA table_info(students)")).fetchall()
    cols = [r[1] for r in res]
    if cols and "custom_slug" not in cols:
        sync_conn.execute(text("ALTER TABLE students ADD COLUMN custom_slug VARCHAR(100)"))

    # student_skills: is_verified
    res = sync_conn.execute(text("PRAGMA table_info(student_skills)")).fetchall()
    cols = [r[1] for r in res]
    if "is_verified" not in cols and cols:
        sync_conn.execute(text("ALTER TABLE student_skills ADD COLUMN is_verified BOOLEAN DEFAULT 0"))

    # career_goals: preferred_locations, expected_ctc_lpa, expected_ctc_range
    res = sync_conn.execute(text("PRAGMA table_info(career_goals)")).fetchall()
    cols = [r[1] for r in res]
    if cols:
        if "preferred_locations" not in cols:
            sync_conn.execute(text("ALTER TABLE career_goals ADD COLUMN preferred_locations JSON"))
        if "expected_ctc_lpa" not in cols:
            sync_conn.execute(text("ALTER TABLE career_goals ADD COLUMN expected_ctc_lpa NUMERIC(10, 2)"))
        if "expected_ctc_range" not in cols:
            sync_conn.execute(text("ALTER TABLE career_goals ADD COLUMN expected_ctc_range VARCHAR(100)"))

    # applications: offer columns
    res = sync_conn.execute(text("PRAGMA table_info(applications)")).fetchall()
    cols = [r[1] for r in res]
    if cols:
        if "offer_ctc_lpa" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_ctc_lpa NUMERIC(8, 2)"))
        if "offer_fixed_lpa" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_fixed_lpa NUMERIC(8, 2)"))
        if "offer_variable_lpa" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_variable_lpa NUMERIC(8, 2)"))
        if "offer_designation" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_designation VARCHAR(200)"))
        if "offer_joining_date" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_joining_date DATE"))
        if "offer_reference_number" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_reference_number VARCHAR(100)"))
        if "offer_recorded_at" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_recorded_at DATETIME"))
        if "metadata" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN metadata JSON"))
        if "offer_letter_url" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_letter_url VARCHAR(500)"))
        if "offer_letter_uploaded_at" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_letter_uploaded_at DATETIME"))
        if "offer_letter_status" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_letter_status VARCHAR(20) DEFAULT 'pending'"))
        if "offer_accepted_at" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_accepted_at DATETIME"))
        if "offer_declined_reason" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_declined_reason TEXT"))
        if "offer_joining_confirmed" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_joining_confirmed BOOLEAN DEFAULT 0"))
        if "offer_joining_date_confirmed" not in cols:
            sync_conn.execute(text("ALTER TABLE applications ADD COLUMN offer_joining_date_confirmed DATE"))

    # users: company_id for recruiters
    res = sync_conn.execute(text("PRAGMA table_info(users)")).fetchall()
    cols = [r[1] for r in res]
    if "company_id" not in cols and cols:
        sync_conn.execute(text("ALTER TABLE users ADD COLUMN company_id VARCHAR(36)"))

    # company_reviews: interview intelligence columns
    res = sync_conn.execute(text("PRAGMA table_info(company_reviews)")).fetchall()
    cols = [r[1] for r in res]
    if cols:
        if "difficulty_rating" not in cols:
            sync_conn.execute(text("ALTER TABLE company_reviews ADD COLUMN difficulty_rating INTEGER"))
        if "selection_outcome" not in cols:
            sync_conn.execute(text("ALTER TABLE company_reviews ADD COLUMN selection_outcome VARCHAR(50)"))
        if "academic_year" not in cols:
            sync_conn.execute(text("ALTER TABLE company_reviews ADD COLUMN academic_year VARCHAR(20)"))
        if "offered_ctc_lpa" not in cols:
            sync_conn.execute(text("ALTER TABLE company_reviews ADD COLUMN offered_ctc_lpa NUMERIC(8, 2)"))
        if "stipend_monthly" not in cols:
            sync_conn.execute(text("ALTER TABLE company_reviews ADD COLUMN stipend_monthly NUMERIC(10, 2)"))

    # company_insights: avg_difficulty
    res = sync_conn.execute(text("PRAGMA table_info(company_insights)")).fetchall()
    cols = [r[1] for r in res]
    if cols and "avg_difficulty" not in cols:
        sync_conn.execute(text("ALTER TABLE company_insights ADD COLUMN avg_difficulty NUMERIC(3, 2)"))

    # student_documents: file_checksum
    res = sync_conn.execute(text("PRAGMA table_info(student_documents)")).fetchall()
    cols = [r[1] for r in res]
    if cols and "file_checksum" not in cols:
        sync_conn.execute(text("ALTER TABLE student_documents ADD COLUMN file_checksum VARCHAR(64)"))

    # assessment_sessions: metadata
    res = sync_conn.execute(text("PRAGMA table_info(assessment_sessions)")).fetchall()
    cols = [r[1] for r in res]
    if cols and "metadata" not in cols:
        sync_conn.execute(text("ALTER TABLE assessment_sessions ADD COLUMN metadata JSON"))


# Passwords used by the seed scripts and published in the README / login page
PUBLISHED_DEMO_PASSWORDS = (
    "admin123", "tpo123", "faculty123", "student123", "recruiter123", "alumni123", "password123",
)


async def _bootstrap_admin() -> None:
    """Create the first admin from BOOTSTRAP_ADMIN_EMAIL / BOOTSTRAP_ADMIN_PASSWORD (if set)."""
    email = (settings.BOOTSTRAP_ADMIN_EMAIL or "").strip().lower()
    password = settings.BOOTSTRAP_ADMIN_PASSWORD or ""
    if not email or not password:
        return
    if len(password) < 12 or password in PUBLISHED_DEMO_PASSWORDS:
        logger.error("BOOTSTRAP_ADMIN_PASSWORD must be at least 12 characters; admin not created")
        return
    from app.core.security import hash_password
    try:
        async with AsyncSessionLocal() as db:
            existing = (await db.execute(
                select(UserModel).where(func.lower(UserModel.email) == email)
            )).scalar_one_or_none()
            if existing is not None:
                return
            db.add(UserModel(
                email=email,
                password_hash=await asyncio.to_thread(hash_password, password),
                role="admin",
                first_name="Platform",
                last_name="Admin",
                is_active=True,
            ))
            await db.commit()
            logger.info("Bootstrap admin account created", email=email)
    except Exception as exc:
        logger.warning("Bootstrap admin creation failed", error=str(exc))


async def _lock_published_demo_accounts() -> None:
    """Outside demo mode, make accounts that still use a published demo password unusable.

    Deployments that were auto-seeded earlier would otherwise keep admin@ccip.edu / admin123
    etc. working in production. Their passwords are replaced with random ones (the data is
    kept); an admin can issue reset links. Runs once, then records that it has run.
    """
    if settings.demo_mode:
        return
    from sqlalchemy import update, or_
    from app.core.security import hash_password, verify_password
    from app.models.system import SystemSetting
    try:
        async with AsyncSessionLocal() as db:
            row = await db.get(SystemSetting, 1)
            if row is not None and isinstance(row.config, dict) and row.config.get("demo_accounts_locked"):
                return

            # Seeded accounts share a hash per role or use the seed email domains, so only those
            # hashes are checked (keeps the number of bcrypt verifications small).
            shared = (await db.execute(
                select(UserModel.password_hash).group_by(UserModel.password_hash).having(func.count(UserModel.id) > 1)
            )).scalars().all()
            seeded = (await db.execute(
                select(UserModel.password_hash).where(or_(
                    UserModel.email.ilike("%@ccip.edu"), UserModel.email.ilike("%@demo.ccip"),
                )).distinct()
            )).scalars().all()

            locked = 0
            locked_ids: list[str] = []
            for pw_hash in set(shared) | set(seeded):
                if not pw_hash:
                    continue
                is_demo = False
                for demo_pw in PUBLISHED_DEMO_PASSWORDS:
                    try:
                        if await asyncio.to_thread(verify_password, demo_pw, pw_hash):
                            is_demo = True
                            break
                    except Exception:
                        break
                if not is_demo:
                    continue
                import secrets
                new_hash = await asyncio.to_thread(hash_password, secrets.token_urlsafe(24))
                ids = (await db.execute(
                    select(UserModel.id).where(UserModel.password_hash == pw_hash)
                )).scalars().all()
                locked_ids.extend(str(i) for i in ids)
                await db.execute(
                    update(UserModel).where(UserModel.password_hash == pw_hash).values(password_hash=new_hash)
                )
                locked += len(ids)

            config = dict(row.config) if row is not None and isinstance(row.config, dict) else {}
            config["demo_accounts_locked"] = True
            # Remembered so turning demo mode back on can restore exactly these accounts
            config["demo_locked_user_ids"] = locked_ids
            if row is None:
                db.add(SystemSetting(id=1, config=config))
            else:
                row.config = config
            await db.commit()
            if locked:
                logger.warning(
                    "Locked accounts that used published demo passwords; use BOOTSTRAP_ADMIN_* "
                    "and admin reset links to restore access",
                    locked_accounts=locked,
                )
    except Exception as exc:
        logger.warning("Demo account lockdown failed", error=str(exc))


# Role -> password used by scripts/seed.py (as published in the README)
DEMO_PASSWORD_BY_ROLE = {
    "admin": "admin123", "tpo": "tpo123", "faculty": "faculty123", "hod": "faculty123",
    "student": "student123", "recruiter": "recruiter123",
}


async def _restore_demo_accounts() -> None:
    """In demo mode, undo an earlier lockdown so the README demo logins work again."""
    if not settings.demo_mode:
        return
    from app.core.security import hash_password
    from app.models.system import SystemSetting
    try:
        async with AsyncSessionLocal() as db:
            row = await db.get(SystemSetting, 1)
            if row is None or not isinstance(row.config, dict) or not row.config.get("demo_accounts_locked"):
                return
            raw_ids = row.config.get("demo_locked_user_ids")
            ids = []
            if raw_ids:
                for raw in raw_ids:
                    try:
                        ids.append(uuid.UUID(str(raw)))
                    except ValueError:
                        pass
                users = (await db.execute(select(UserModel).where(UserModel.id.in_(ids)))).scalars().all() if ids else []
            elif "demo_locked_user_ids" not in row.config:
                # Locked before demo_locked_user_ids was recorded: restore seeded demo domains
                from sqlalchemy import or_
                users = (await db.execute(
                    select(UserModel).where(or_(
                        UserModel.email.ilike("%@ccip.edu"),
                        UserModel.email.ilike("%@demo.ccip"),
                    ))
                )).scalars().all()
            else:
                users = []
            hashes: dict[str, str] = {}
            for u in users:
                pw = DEMO_PASSWORD_BY_ROLE.get(u.role)
                if not pw:
                    continue
                if pw not in hashes:
                    hashes[pw] = await asyncio.to_thread(hash_password, pw)
                u.password_hash = hashes[pw]
            config = dict(row.config)
            config.pop("demo_accounts_locked", None)
            config.pop("demo_locked_user_ids", None)
            row.config = config
            await db.commit()
            logger.info("Demo mode: restored demo account passwords", restored=len(users))
    except Exception as exc:
        logger.warning("Demo account restore failed", error=str(exc))


async def _seed_if_empty():
    """Populate initial demo dataset once if the database has no users."""
    if not settings.AUTO_SEED:
        return
    if not settings.demo_mode:
        logger.info("Auto-seed skipped: demo data is disabled when DEBUG=false (set ALLOW_DEMO_SEED=true to override)")
        return
    try:
        async with AsyncSessionLocal() as db:
            user_count = (await db.execute(select(func.count(UserModel.id)))).scalar_one()
        if user_count == 0:
            from scripts.seed import seed
            await seed(create_tables=False)
    except IntegrityError:
        logger.info("Auto-seed skipped; data already exists")
    except Exception as exc:
        logger.warning("Auto-seed skipped due to error", error=str(exc))


async def _initialize_database(ready_event: asyncio.Event) -> None:
    """Initialize DB schema & optional seed in background so Uvicorn binds $PORT fast."""
    try:
        if IS_SQLITE:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
                await conn.run_sync(_migrate_sqlite_columns)
        else:
            try:
                async with engine.begin() as ext_conn:
                    await ext_conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            except Exception as exc:
                logger.warning("Could not ensure pgvector extension", error=str(exc))
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        await _seed_if_empty()
        await _restore_demo_accounts()
        await _bootstrap_admin()
    except Exception as exc:
        logger.error("Database startup initialization failed", error=str(exc))
    finally:
        ready_event.set()
    # Not needed for serving requests, so it runs after the app is marked ready
    await _lock_published_demo_accounts()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — bind port immediately while initializing DB in background."""
    configure_logging()
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    Path(settings.UPLOAD_DIR, "offer_letters").mkdir(parents=True, exist_ok=True)

    ready_event = asyncio.Event()
    set_db_ready_event(ready_event)
    init_task = asyncio.create_task(_initialize_database(ready_event))
    try:
        yield
    finally:
        if not init_task.done():
            init_task.cancel()
            try:
                await init_task
            except asyncio.CancelledError:
                pass
        set_db_ready_event(None)
        await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "AI-powered intelligence platform that connects industry skill demand "
        "to college curriculum and student readiness."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Rate limiter setup
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Middlewares (executed bottom-to-top on request, top-to-bottom on response)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(RowLevelSecurityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_cors_origins,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TimingMiddleware)


# ─── Health Checks ───────────────────────────────────────────────

_APP_START_TIME = time.monotonic()


@app.api_route("/", methods=["GET", "HEAD"], tags=["System"])
async def root():
    return {
        "status": "ok",
        "service": "ccip-backend",
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/health",
    }


@app.api_route("/health", methods=["GET", "HEAD"], tags=["System"])
async def health_check():
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "service": "ccip-backend",
    }


@app.api_route(f"{settings.API_V1_PREFIX}/health", methods=["GET", "HEAD"], tags=["System"])
async def api_health_check():
    db_connected = False
    db_latency_ms = 0
    try:
        t0 = time.perf_counter()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        db_connected = True
    except Exception:
        pass

    redis_connected = False
    redis_latency_ms = 0
    r = None
    try:
        t0 = time.perf_counter()
        r = aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1)
        await r.ping()
        redis_latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        redis_connected = True
    except Exception:
        pass
    finally:
        if r is not None:
            try:
                await r.aclose()
            except Exception:
                pass

    return {
        "status": "healthy" if db_connected else "degraded",
        "version": settings.APP_VERSION,
        "service": "ccip-backend",
        "uptime_seconds": int(time.monotonic() - _APP_START_TIME),
        "db": {"connected": db_connected, "latency_ms": db_latency_ms},
        "redis": {"connected": redis_connected, "latency_ms": redis_latency_ms},
    }


@app.get("/health/ready", tags=["System"])
async def health_ready(response: Response):
    """Readiness probe checking DB and optional Redis responsiveness."""
    db_ok = False
    redis_status = "unavailable"
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        pass

    redis_configured = bool(
        settings.REDIS_URL
        and settings.REDIS_URL != "redis://localhost:6379/0"
    )
    r = None
    try:
        r = aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1)
        await r.ping()
        redis_status = "ok"
    except Exception:
        if IS_SQLITE or not redis_configured:
            redis_status = "skipped"
    finally:
        if r is not None:
            try:
                await r.aclose()
            except Exception:
                pass

    if db_ok and redis_status in ("ok", "skipped"):
        return {"status": "ready", "database": "ok", "redis": redis_status}
    response.status_code = 503
    return {
        "status": "not ready",
        "database": "ok" if db_ok else "unavailable",
        "redis": redis_status,
    }


# ─── API v1 Routers ─────────────────────────────────────────────

app.include_router(auth_router, prefix=settings.API_V1_PREFIX)
app.include_router(students_router, prefix=settings.API_V1_PREFIX)
app.include_router(drives_router, prefix=settings.API_V1_PREFIX)
app.include_router(applications_router, prefix=settings.API_V1_PREFIX)
app.include_router(matching_router, prefix=settings.API_V1_PREFIX)
app.include_router(roadmap_router, prefix=settings.API_V1_PREFIX)
app.include_router(analytics_router, prefix=settings.API_V1_PREFIX)
app.include_router(skills_router, prefix=settings.API_V1_PREFIX)
app.include_router(resume_router, prefix=settings.API_V1_PREFIX)
app.include_router(assessments_router, prefix=settings.API_V1_PREFIX)
app.include_router(ums_router, prefix=settings.API_V1_PREFIX)
app.include_router(curriculum_router, prefix=settings.API_V1_PREFIX)
app.include_router(tpo_router, prefix=settings.API_V1_PREFIX)
app.include_router(system_router, prefix=settings.API_V1_PREFIX)
app.include_router(experiences_router, prefix=settings.API_V1_PREFIX)
app.include_router(notifications_router, prefix=settings.API_V1_PREFIX)
app.include_router(admin_router, prefix=settings.API_V1_PREFIX)
app.include_router(questions_router, prefix=settings.API_V1_PREFIX)
app.include_router(calendar_router, prefix=settings.API_V1_PREFIX)
app.include_router(offer_letters_router, prefix=settings.API_V1_PREFIX)
app.include_router(recruiter_router, prefix=settings.API_V1_PREFIX)
app.include_router(alumni_router, prefix=settings.API_V1_PREFIX)
app.include_router(prep_router, prefix=settings.API_V1_PREFIX)
app.include_router(feedback_router, prefix=settings.API_V1_PREFIX)
app.include_router(company_reviews_router, prefix=settings.API_V1_PREFIX)
app.include_router(tracker_vault_router, prefix=settings.API_V1_PREFIX)
app.include_router(faculty_router, prefix=settings.API_V1_PREFIX)
app.include_router(portfolio_router, prefix=settings.API_V1_PREFIX)
app.include_router(exam_uploads_router, prefix=settings.API_V1_PREFIX)
# Public vanity portfolio URLs (/portfolio/...) are also served without the API prefix.
# Hidden from the OpenAPI schema to avoid duplicate operation IDs.
app.include_router(portfolio_router, include_in_schema=False)



if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)

