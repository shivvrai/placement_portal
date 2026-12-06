import csv
import io
import uuid
from typing import Optional
import secrets
from fastapi import APIRouter, Depends, Query, UploadFile, File, Request, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from jose import jwt
from datetime import datetime, timedelta, timezone

from app.core.database import get_db
from app.core.security import get_current_user, RoleChecker, hash_password
from app.core.config import get_settings
from app.core.audit import record_audit_event
from app.models.user import User, Student, Department
from app.models.system import AuditLog, SystemSetting
from app.schemas.common import PaginatedResponse, PaginationMeta
from pydantic import BaseModel

router = APIRouter(prefix="/admin", tags=["Admin Panel"])
_admin_only = RoleChecker(["admin"])
settings = get_settings()

async def _ensure_not_last_admin(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Refuse changes that would leave the platform without an active administrator."""
    other_admins = (await db.execute(
        select(func.count(User.id)).where(
            User.role == "admin", User.is_active == True, User.id != user_id  # noqa: E712
        )
    )).scalar_one() or 0
    if other_admins == 0:
        raise HTTPException(status_code=400, detail="Cannot remove or deactivate the last active admin")


@router.get("/users")
async def get_users(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    role: Optional[str] = None,
    search: Optional[str] = None,
    current_user: User = Depends(_admin_only),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(User)
    if role:
        stmt = stmt.where(User.role == role)
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                User.email.ilike(q),
                User.first_name.ilike(q),
                User.last_name.ilike(q),
            )
        )
        
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one()
    
    stmt = stmt.order_by(User.created_at.desc()).offset((page - 1) * per_page).limit(per_page)
    result = await db.execute(stmt)
    users = result.scalars().all()
    
    data = []
    for u in users:
        data.append({
            "id": u.id,
            "first_name": u.first_name,
            "last_name": u.last_name,
            "email": u.email,
            "role": u.role,
            "is_active": u.is_active,
            "company_id": u.company_id,
            "pending_approval": u.role == "recruiter" and not u.is_active and u.company_id is None,
            "created_at": u.created_at
        })
        
    return PaginatedResponse(
        data=data,
        meta=PaginationMeta(page=page, per_page=per_page, total=total, total_pages=max(1, (total + per_page - 1) // per_page))
    )

@router.patch("/users/{user_id}/role")
async def update_user_role(
    user_id: uuid.UUID,
    new_role: str = Query(...),
    request: Request = None,
    current_user: User = Depends(_admin_only),
    db: AsyncSession = Depends(get_db)
):
    valid_roles = ["student", "tpo", "faculty", "hod", "admin", "recruiter"]
    if new_role not in valid_roles:
        raise HTTPException(status_code=400, detail="Invalid role")
        
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.id == current_user.id and new_role != "admin":
        raise HTTPException(status_code=400, detail="You cannot remove your own admin role")
    if user.role == "admin" and new_role != "admin":
        await _ensure_not_last_admin(db, user.id)

    # Role-specific profile tables must exist, otherwise every student/faculty endpoint
    # breaks for the converted account.
    if new_role == "student" and not await db.get(Student, user.id):
        raise HTTPException(
            status_code=400,
            detail="This user has no student profile; create students via registration or bulk import",
        )
    if new_role in ("faculty", "hod"):
        from app.models.user import Faculty
        fac = await db.get(Faculty, user.id)
        if not fac:
            raise HTTPException(
                status_code=400,
                detail="This user has no faculty profile (department); register them as faculty instead",
            )
        fac.is_hod = new_role == "hod"

    old_role = user.role
    user.role = new_role
    
    await record_audit_event(
        db, current_user.id, "USER_ROLE_UPDATED", "User", str(user.id),
        {"old_role": old_role, "new_role": new_role},
        request.client.host if request and request.client else None
    )
    
    await db.commit()
    return {"message": "Role updated successfully"}

@router.patch("/users/{user_id}/status")
async def update_user_status(
    user_id: uuid.UUID,
    is_active: bool = Query(...),
    request: Request = None,
    current_user: User = Depends(_admin_only),
    db: AsyncSession = Depends(get_db)
):
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if is_active and user.role == "recruiter" and user.company_id is None:
        raise HTTPException(
            status_code=400,
            detail="Recruiters must be approved with a linked company (use Approve recruiter)",
        )
    if not is_active:
        if user.id == current_user.id:
            raise HTTPException(status_code=400, detail="You cannot deactivate your own account")
        if user.role == "admin":
            await _ensure_not_last_admin(db, user.id)

    old_status = user.is_active
    user.is_active = is_active
    
    await record_audit_event(
        db, current_user.id, "USER_STATUS_UPDATED", "User", str(user.id),
        {"old_active": old_status, "new_active": is_active},
        request.client.host if request and request.client else None
    )
    
    await db.commit()
    return {"message": "Status updated successfully"}

@router.get("/companies", summary="Companies available to link to recruiter accounts")
async def list_companies(
    current_user: User = Depends(_admin_only),
    db: AsyncSession = Depends(get_db),
):
    from app.models.industry import Company
    rows = (await db.execute(select(Company).order_by(Company.name))).scalars().all()
    return [{"id": c.id, "name": c.name, "industry": c.industry} for c in rows]


class ApproveRecruiterRequest(BaseModel):
    company_id: uuid.UUID


@router.post("/users/{user_id}/approve-recruiter", summary="Approve a recruiter and link their company")
async def approve_recruiter(
    user_id: uuid.UUID,
    data: ApproveRecruiterRequest,
    request: Request = None,
    current_user: User = Depends(_admin_only),
    db: AsyncSession = Depends(get_db),
):
    from app.models.industry import Company
    user = await db.get(User, user_id)
    if not user or user.role != "recruiter":
        raise HTTPException(status_code=404, detail="Recruiter not found")
    company = await db.get(Company, data.company_id)
    if not company:
        raise HTTPException(status_code=400, detail="Unknown company")

    user.company_id = company.id
    user.is_active = True
    await record_audit_event(
        db, current_user.id, "RECRUITER_APPROVED", "User", str(user.id),
        {"company_id": str(company.id), "company_name": company.name},
        request.client.host if request and request.client else None,
    )
    from app.api.v1.notifications import create_notification
    await create_notification(
        db=db, user_id=user.id,
        title="Recruiter account approved",
        message=f"Your account is now linked to {company.name}. You can sign in to the recruiter portal.",
        type="success", link="/recruiter",
    )
    await db.commit()
    return {"message": "Recruiter approved", "company_id": str(company.id), "company_name": company.name}


@router.post("/users/{user_id}/generate-reset-link")
async def generate_reset_link(
    user_id: uuid.UUID,
    request: Request = None,
    current_user: User = Depends(_admin_only),
    db: AsyncSession = Depends(get_db)
):
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    expire = datetime.now(timezone.utc) + timedelta(hours=24)
    payload = {"sub": str(user_id), "type": "reset", "exp": expire}
    reset_token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    
    await record_audit_event(
        db, current_user.id, "PASSWORD_RESET_LINK_GENERATED", "User", str(user.id),
        {}, request.client.host if request and request.client else None
    )
    await db.commit()
    
    # In a real app we might construct a fully qualified domain based on origin
    return {"reset_link": f"/reset-password?token={reset_token}"}

@router.post("/users/bulk-import")
async def bulk_import_users(
    file: UploadFile = File(...),
    request: Request = None,
    current_user: User = Depends(_admin_only),
    db: AsyncSession = Depends(get_db)
):
    content = await file.read()
    text = content.decode('utf-8-sig', errors='replace')
    csv_reader = csv.DictReader(io.StringIO(text))
    if not csv_reader.fieldnames or not {"email", "first_name", "last_name"}.issubset(set(csv_reader.fieldnames)):
        raise HTTPException(status_code=400, detail="CSV must contain email, first_name, last_name headers")
    
    results = []
    
    for row in csv_reader:
        email = (row.get('email') or '').strip().lower()
        try:
            async with db.begin_nested():
                if not email:
                    raise ValueError("Missing email")
                first_name = (row.get('first_name') or '').strip()
                last_name = (row.get('last_name') or '').strip()
                if not first_name or not last_name:
                    raise ValueError("Missing first_name or last_name")
                roll_number = (row.get('roll_number') or '').strip()
                department_code = (row.get('department') or '').strip().upper()
                
                # Check exist
                existing = await db.execute(select(User).where(func.lower(User.email) == email))
                if existing.scalar_one_or_none():
                    results.append({"email": email, "status": "failed", "reason": "Email already exists"})
                    continue
                    
                # Random securely hashed password since it's inaccessible
                raw_pass = secrets.token_urlsafe(16)
                hashed = hash_password(raw_pass)
                
                user = User(
                    email=email,
                    first_name=first_name,
                    last_name=last_name,
                    password_hash=hashed,
                    role="student"
                )
                db.add(user)
                await db.flush()
                
                if department_code:
                    dept_res = await db.execute(select(Department).where(Department.code == department_code))
                    dept = dept_res.scalar_one_or_none()
                    if not dept:
                        dept = Department(code=department_code, name=f"{department_code} Department")
                        db.add(dept)
                        await db.flush()
                else:
                    dept_res = await db.execute(select(Department).where(Department.code == "GEN"))
                    dept = dept_res.scalar_one_or_none()
                    if not dept:
                        dept = Department(code="GEN", name="General Department")
                        db.add(dept)
                        await db.flush()
                         
                student = Student(
                    id=user.id,
                    roll_number=roll_number or str(user.id)[:8],
                    department_id=dept.id,
                    current_semester=1,
                    admission_year=datetime.now(timezone.utc).year
                )
                db.add(student)
                await db.flush()
                
                # Generate reset token for export
                expire = datetime.now(timezone.utc) + timedelta(hours=24)
                payload = {"sub": str(user.id), "type": "reset", "exp": expire}
                reset_token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
                
                results.append({"email": email, "status": "success", "reset_link": f"/reset-password?token={reset_token}"})
            
        except Exception as e:
            results.append({"email": email or 'unknown', "status": "failed", "reason": str(e)})

    await record_audit_event(
        db, current_user.id, "BULK_IMPORT_EXECUTED", "System", "bulk",
        {"total_processed": len(results)}, request.client.host if request and request.client else None
    )
    
    await db.commit()
    return {"results": results}

@router.get("/metrics/summary")
async def get_metrics_summary(current_user: User = Depends(_admin_only), db: AsyncSession = Depends(get_db)):
    import statistics
    from sqlalchemy import distinct
    from app.models.assessment import AssessmentSession
    from app.models.exam_upload import ExamUpload
    from app.models.industry import Company, Job
    from app.models.placement import PlacementDrive, Application, PlacementOutcome
    from app.models.prep_resources import PrepResource

    tot_users = (await db.execute(select(func.count(User.id)))).scalar_one() or 0
    act_students = (await db.execute(select(func.count(Student.id)).join(User).where(User.is_active == True))).scalar_one() or 0
    total_students = (await db.execute(select(func.count(Student.id)))).scalar_one() or 0

    # Role breakdown
    role_rows = (await db.execute(select(User.role, func.count(User.id)).group_by(User.role))).all()
    role_breakdown = {str(r): int(c) for r, c in role_rows if r}

    # Eligible students (respecting cgpa_floor and configured academic_year)
    settings_row = await db.get(SystemSetting, 1)
    cgpa_floor = 6.0
    target_ay = "2025-26"
    if settings_row and isinstance(settings_row.config, dict):
        if settings_row.config.get("cgpa_floor") is not None:
            try:
                cgpa_floor = float(settings_row.config["cgpa_floor"])
            except (TypeError, ValueError):
                pass
        if settings_row.config.get("academic_year"):
            target_ay = str(settings_row.config["academic_year"])
    eligible_students = (
        await db.execute(select(func.count(Student.id)).where(or_(Student.cgpa.is_(None), Student.cgpa >= cgpa_floor)))
    ).scalar_one() or 0

    # Department breakdown (union of placed student IDs from current academic year outcomes & selected apps)
    depts = (await db.execute(select(Department).order_by(Department.code))).scalars().all()
    department_stats = []
    for d in depts:
        d_students = (await db.execute(select(func.count(Student.id)).where(Student.department_id == d.id))).scalar_one() or 0
        if d_students == 0:
            continue
        po_dept_ids = {
            r[0] for r in (
                await db.execute(
                    select(PlacementOutcome.student_id)
                    .join(Student, PlacementOutcome.student_id == Student.id)
                    .where(Student.department_id == d.id, PlacementOutcome.academic_year == target_ay)
                )
            ).all() if r[0]
        }
        app_dept_ids = {
            r[0] for r in (
                await db.execute(
                    select(Application.student_id)
                    .join(Student, Application.student_id == Student.id)
                    .join(PlacementDrive, Application.drive_id == PlacementDrive.id)
                    .where(
                        Student.department_id == d.id,
                        Application.status == "selected",
                        or_(PlacementDrive.academic_year == target_ay, PlacementDrive.academic_year.is_(None)),
                    )
                )
            ).all() if r[0]
        }
        d_placed = len(po_dept_ids | app_dept_ids)
        department_stats.append({
            "code": d.code,
            "name": d.name,
            "students": d_students,
            "placed": d_placed,
            "placement_pct": round((d_placed / d_students) * 100, 1) if d_students else 0.0,
        })

    # Drives & activity
    drives_open = (await db.execute(
        select(func.count(PlacementDrive.id)).where(PlacementDrive.status.in_(["open", "upcoming", "in_progress"]))
    )).scalar_one() or 0
    total_drives = (await db.execute(select(func.count(PlacementDrive.id)))).scalar_one() or 0

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    today = now_naive.replace(hour=0, minute=0, second=0, microsecond=0)
    apps_today = (await db.execute(select(func.count(Application.id)).where(Application.applied_at >= today))).scalar_one() or 0
    total_applications = (await db.execute(select(func.count(Application.id)))).scalar_one() or 0
    assessment_sessions = (await db.execute(select(func.count(AssessmentSession.id)))).scalar_one() or 0
    exam_uploads = (await db.execute(select(func.count(ExamUpload.id)))).scalar_one() or 0
    prep_resources = (await db.execute(select(func.count(PrepResource.id)))).scalar_one() or 0

    since_24h = now_naive - timedelta(hours=24)
    total_events_24h = (await db.execute(select(func.count(AuditLog.id)).where(AuditLog.created_at >= since_24h))).scalar_one() or 0
    error_events_24h = (await db.execute(
        select(func.count(AuditLog.id)).where(
            AuditLog.created_at >= since_24h,
            or_(AuditLog.action.ilike("%ERROR%"), AuditLog.action.ilike("%UNAUTH%")),
        )
    )).scalar_one() or 0
    error_rate_pct = round((error_events_24h / total_events_24h) * 100, 2) if total_events_24h > 0 else 0.0

    # Recruiter stats
    total_companies = (await db.execute(select(func.count(Company.id)))).scalar_one() or 0
    active_jobs = (await db.execute(select(func.count(Job.id)).where(Job.is_active == True))).scalar_one() or 0
    recruiter_users = role_breakdown.get("recruiter", 0)

    # Placement performance (union of active academic year outcomes and selected Applications)
    sel_rows = (
        await db.execute(
            select(Application.student_id, Application.offer_ctc_lpa, PlacementDrive.salary_ctc)
            .join(PlacementDrive, Application.drive_id == PlacementDrive.id)
            .where(
                Application.status == "selected",
                or_(PlacementDrive.academic_year == target_ay, PlacementDrive.academic_year.is_(None)),
            )
        )
    ).all()
    po_rows = (
        await db.execute(
            select(PlacementOutcome.student_id, PlacementOutcome.salary_ctc)
            .where(PlacementOutcome.academic_year == target_ay)
        )
    ).all()
    placed_ids = {r[0] for r in sel_rows if r[0]} | {r[0] for r in po_rows if r[0]}
    unique_placed = len(placed_ids)
    total_offers = len(sel_rows) if sel_rows else len(po_rows)
    ctcs = [float(r[1]) for r in po_rows if r[1] is not None] or [
        float(r[1] if r[1] is not None else r[2])
        for r in sel_rows
        if (r[1] is not None or r[2] is not None)
    ]
    denom = eligible_students if eligible_students > 0 else total_students

    return {
        "total_users": tot_users,
        "active_students": act_students,
        "total_students": total_students,
        "eligible_students": eligible_students,
        "total_departments": len(department_stats),
        "drives_open": drives_open,
        "total_drives": total_drives,
        "applications_today": apps_today,
        "error_rate_24h": error_rate_pct,
        "error_rate_24h_percent": error_rate_pct,
        "role_breakdown": role_breakdown,
        "department_stats": department_stats,
        "recruiter_stats": {
            "total_companies": total_companies,
            "active_jobs": active_jobs,
            "recruiter_users": recruiter_users,
        },
        "platform_activity": {
            "total_applications": total_applications,
            "assessment_sessions": assessment_sessions,
            "exam_uploads": exam_uploads,
            "prep_resources": prep_resources,
            "audit_events_24h": total_events_24h,
        },
        "placement_performance": {
            "unique_placed": unique_placed,
            "total_offers": total_offers,
            "placement_pct": round((unique_placed / denom) * 100, 1) if denom else 0.0,
            "avg_ctc_lpa": round(statistics.mean(ctcs), 2) if ctcs else 0.0,
            "highest_ctc_lpa": round(max(ctcs), 2) if ctcs else 0.0,
        },
    }


_DEFAULT_SYSTEM_SETTINGS = {
    "academic_year": "2026-27",
    "cgpa_floor": 6.0,
    "student_self_reg": True,
    "notification_templates": "Hello {name},\n\nThere is a new placement update on CCIP.",
    "branding_logo": "",
    "primary_color": "#1890ff",
}


@router.get("/settings")
async def get_settings_endpoint(current_user: User = Depends(_admin_only), db: AsyncSession = Depends(get_db)):
    row = await db.get(SystemSetting, 1)
    config = dict(_DEFAULT_SYSTEM_SETTINGS)
    if row and isinstance(row.config, dict):
        config.update(row.config)
    return config


@router.patch("/settings")
async def update_settings_endpoint(
    data: dict,
    request: Request = None,
    current_user: User = Depends(_admin_only),
    db: AsyncSession = Depends(get_db),
):
    allowed_keys = set(_DEFAULT_SYSTEM_SETTINGS.keys())
    filtered = {k: v for k, v in (data or {}).items() if k in allowed_keys}
    # Type/range validation — a bad value here silently broke eligibility checks
    if "cgpa_floor" in filtered:
        try:
            filtered["cgpa_floor"] = float(filtered["cgpa_floor"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="cgpa_floor must be a number")
        if not 0 <= filtered["cgpa_floor"] <= 10:
            raise HTTPException(status_code=400, detail="cgpa_floor must be between 0 and 10")
    if "student_self_reg" in filtered and not isinstance(filtered["student_self_reg"], bool):
        raise HTTPException(status_code=400, detail="student_self_reg must be true or false")
    for key in ("academic_year", "notification_templates", "branding_logo", "primary_color"):
        if key in filtered and not isinstance(filtered[key], str):
            raise HTTPException(status_code=400, detail=f"{key} must be a string")
    row = await db.get(SystemSetting, 1)
    if not row:
        merged = dict(_DEFAULT_SYSTEM_SETTINGS)
        merged.update(filtered)
        row = SystemSetting(id=1, config=merged)
        db.add(row)
    else:
        merged = dict(_DEFAULT_SYSTEM_SETTINGS)
        if isinstance(row.config, dict):
            merged.update(row.config)
        merged.update(filtered)
        row.config = merged
    await record_audit_event(
        db, current_user.id, "SYSTEM_SETTINGS_UPDATED", "SystemSetting", "1",
        {"updated_keys": list(filtered.keys())},
        request.client.host if request and request.client else None,
    )
    await db.commit()
    return {"message": "Settings updated", "settings": merged}


# ─── Institutional Data Migration & Bulk Ingestion ───────────────────────────
from fastapi.responses import Response
from app.services.migration_service import (
    STUDENT_SCHEMA_GUIDE,
    preview_student_migration,
    execute_student_migration,
    generate_sample_student_template,
)

_admin_or_tpo = RoleChecker(["admin", "tpo"])

@router.get("/migration/schema-guide", summary="Get data schema field definitions for migration")
async def get_migration_schema_guide(current_user: User = Depends(_admin_or_tpo)):
    return {"students": STUDENT_SCHEMA_GUIDE}


@router.get("/migration/template/{entity_type}", summary="Download sample Excel or CSV template")
async def download_migration_template(
    entity_type: str,
    format: str = Query("xlsx", regex="^(xlsx|csv)$"),
    current_user: User = Depends(_admin_or_tpo)
):
    if entity_type == "students":
        data = generate_sample_student_template(format)
        media_type = (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            if format == "xlsx"
            else "text/csv"
        )
        filename = f"ccip_student_roster_template.{format}"
        return Response(
            content=data,
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
    raise HTTPException(status_code=400, detail="Unknown entity type")


@router.post("/migration/students/preview", summary="Preview and validate student roster before importing")
async def preview_students(
    file: UploadFile = File(...),
    current_user: User = Depends(_admin_or_tpo),
    db: AsyncSession = Depends(get_db)
):
    content = await file.read()
    try:
        return await preview_student_migration(content, file.filename, db)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/migration/students/commit", summary="Commit student roster migration and generate credentials")
async def commit_students(
    file: UploadFile = File(...),
    default_password: Optional[str] = Query(None, description="Leave empty to generate a unique random password per student"),
    conflict_strategy: str = Query("skip", regex="^(skip|update)$"),
    current_user: User = Depends(_admin_or_tpo),
    db: AsyncSession = Depends(get_db)
):
    content = await file.read()
    try:
        return await execute_student_migration(
            content, file.filename, db, default_password=default_password, conflict_strategy=conflict_strategy
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
