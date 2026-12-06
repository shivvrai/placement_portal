"""
Drive service — business logic for placement drives and applications.
"""

import uuid
from typing import Optional
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload, joinedload
from fastapi import HTTPException, status

from app.models.industry import Company
from app.models.placement import PlacementDrive, Application, InterviewStage, PlacementOutcome
from app.models.user import Student, Department
from app.schemas.drive import DriveCreateRequest, DriveUpdateRequest, ApplicationStageUpdate, OfferCreate


# ─── Drives ────────────────────────────────────────────────────────────────────

async def get_drive(db: AsyncSession, drive_id: uuid.UUID) -> PlacementDrive:
    result = await db.execute(
        select(PlacementDrive)
        .where(PlacementDrive.id == drive_id)
        .options(selectinload(PlacementDrive.company))
    )
    drive = result.scalar_one_or_none()
    if not drive:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")
    return drive


# ─── Eligibility ───────────────────────────────────────────────────────────────

async def get_student_eligibility_profile(db: AsyncSession, student_id: uuid.UUID) -> Optional[dict]:
    """CGPA, department code and active backlog count used for drive eligibility. None if no student."""
    from app.models.academic import AcademicRecord

    res = await db.execute(
        select(Student).where(Student.id == student_id).options(selectinload(Student.department))
    )
    student = res.scalar_one_or_none()
    if student is None:
        return None
    backlogs = (await db.execute(
        select(func.count(AcademicRecord.id)).where(
            AcademicRecord.student_id == student_id,
            AcademicRecord.status == "failed",
        )
    )).scalar_one() or 0
    return {
        "cgpa": float(student.cgpa) if student.cgpa is not None else None,
        "dept": (student.department.code if student.department else "").strip().upper(),
        "backlogs": int(backlogs),
    }


def check_drive_eligibility(drive: PlacementDrive, profile: Optional[dict]) -> tuple[bool, Optional[str]]:
    """Return (eligible, reason_if_not) for a student profile from get_student_eligibility_profile()."""
    if profile is None:
        return False, "Only students with a student profile can apply to drives"
    if drive.min_cgpa is not None:
        if profile["cgpa"] is None or profile["cgpa"] < float(drive.min_cgpa):
            return False, f"Not eligible: minimum CGPA for this drive is {float(drive.min_cgpa):.2f}"
    eligible_depts = {str(d).strip().upper() for d in (drive.eligible_departments or []) if d}
    if eligible_depts and profile["dept"] not in eligible_depts:
        return False, "Not eligible: your department is not eligible for this drive"
    if drive.max_backlogs is not None and profile["backlogs"] > drive.max_backlogs:
        return False, f"Not eligible: maximum {drive.max_backlogs} active backlog(s) allowed"
    return True, None


async def filter_drives_for_student(
    db: AsyncSession, drives: list[PlacementDrive], student_id: uuid.UUID
) -> list[PlacementDrive]:
    """Keep only drives the student is eligible for, plus any they have already applied to."""
    profile = await get_student_eligibility_profile(db, student_id)
    applied_ids = set((await db.execute(
        select(Application.drive_id).where(Application.student_id == student_id)
    )).scalars().all())
    return [
        d for d in drives
        if d.id in applied_ids or check_drive_eligibility(d, profile)[0]
    ]


async def list_drives(
    db: AsyncSession,
    status_filter: Optional[str] = None,
    department_code: Optional[str] = None,
    student_id: Optional[uuid.UUID] = None,  # when set, only drives this student is eligible for
    page: int = 1,
    per_page: int = 20,
) -> tuple[list[PlacementDrive], int]:
    query = (
        select(PlacementDrive)
        .options(selectinload(PlacementDrive.company))
        .order_by(PlacementDrive.registration_deadline.asc())
    )

    if status_filter:
        query = query.where(PlacementDrive.status == status_filter)

    if student_id is not None:
        # Eligibility rules (CGPA, department list, backlogs) can't be expressed portably in SQL
        # across SQLite/Postgres array columns, so filter in Python, then paginate.
        all_rows = list((await db.execute(query)).scalars().all())
        visible = await filter_drives_for_student(db, all_rows, student_id)
        start = (page - 1) * per_page
        return visible[start:start + per_page], len(visible)

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar_one()

    query = query.offset((page - 1) * per_page).limit(per_page)
    rows = (await db.execute(query)).scalars().all()
    return list(rows), total


async def create_drive(
    db: AsyncSession,
    data: DriveCreateRequest,
    created_by: uuid.UUID,
) -> PlacementDrive:
    # Upsert company by name
    result = await db.execute(select(Company).where(Company.name == data.company_name))
    company = result.scalar_one_or_none()
    if not company:
        company = Company(
            name=data.company_name,
            industry=data.company_industry,
            location=data.company_location,
        )
        db.add(company)
        await db.flush()

    deadline = data.registration_deadline
    if deadline is not None and deadline.tzinfo is not None:
        # Column is a naive UTC DateTime; storing an aware value breaks comparisons on Postgres
        deadline = deadline.astimezone(timezone.utc).replace(tzinfo=None)

    drive = PlacementDrive(
        company_id=company.id,
        title=data.title,
        description=data.description,
        drive_date=data.drive_date,
        registration_deadline=deadline,
        min_cgpa=data.min_cgpa,
        eligible_departments=data.eligible_departments,
        max_backlogs=data.max_backlogs,
        roles_offered=data.roles_offered,
        salary_ctc=data.salary_ctc,
        academic_year=data.academic_year,
        status="upcoming",
        created_by=created_by,
    )
    db.add(drive)
    await db.commit()
    return await get_drive(db, drive.id)


async def update_drive(
    db: AsyncSession,
    drive: PlacementDrive,
    data: DriveUpdateRequest,
) -> PlacementDrive:
    updates = data.model_dump(exclude_none=True)
    new_date = updates.get("drive_date", drive.drive_date)
    new_deadline = updates.get("registration_deadline", drive.registration_deadline)
    if new_date and new_deadline and new_deadline.date() > new_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="registration_deadline must be on or before drive_date",
        )
    if "registration_deadline" in updates and updates["registration_deadline"].tzinfo is not None:
        updates["registration_deadline"] = (
            updates["registration_deadline"].astimezone(timezone.utc).replace(tzinfo=None)
        )
    for field, value in updates.items():
        setattr(drive, field, value)
    await db.commit()
    return await get_drive(db, drive.id)


# ─── Applications ──────────────────────────────────────────────────────────────

async def get_application_count(db: AsyncSession, drive_id: uuid.UUID) -> dict:
    """Return counts: registered, shortlisted, selected."""
    rows = await db.execute(
        select(Application.status, func.count(Application.id).label("cnt"))
        .where(Application.drive_id == drive_id)
        .group_by(Application.status)
    )
    counts = {r.status: r.cnt for r in rows}
    return {
        "registered_count": sum(counts.values()),
        "shortlisted_count": counts.get("shortlisted", 0),
        "selected_count": counts.get("selected", 0),
    }


async def check_applied(db: AsyncSession, student_id: uuid.UUID, drive_id: uuid.UUID) -> bool:
    result = await db.execute(
        select(Application.id)
        .where(Application.student_id == student_id, Application.drive_id == drive_id)
    )
    return result.scalar_one_or_none() is not None


async def apply_to_drive(
    db: AsyncSession,
    student_id: uuid.UUID,
    drive_id: uuid.UUID,
) -> Application:
    # Check duplicate
    exists = await check_applied(db, student_id, drive_id)
    if exists:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Already applied to this drive",
        )

    drive = await get_drive(db, drive_id)
    if drive.status not in ("open", "upcoming"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Drive is not open for applications",
        )

    # Registration deadline (stored as naive UTC)
    if drive.registration_deadline is not None:
        deadline = drive.registration_deadline
        if deadline.tzinfo is not None:
            deadline = deadline.astimezone(timezone.utc).replace(tzinfo=None)
        if datetime.now(timezone.utc).replace(tzinfo=None) > deadline:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Registration deadline for this drive has passed",
            )

    # Eligibility: CGPA floor, department, backlogs
    profile = await get_student_eligibility_profile(db, student_id)
    eligible, reason = check_drive_eligibility(drive, profile)
    if not eligible:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=reason)

    app = Application(student_id=student_id, drive_id=drive_id)
    db.add(app)
    await db.flush()

    try:
        from app.models.company_reviews import ApplicationTimelineEvent
        timeline_event = ApplicationTimelineEvent(
            application_id=app.id,
            student_id=student_id,
            event_type="applied",
            from_status=None,
            to_status="applied",
            description=f"Applied for {drive.title}",
            actor_id=student_id,
            metadata_payload={"drive_title": drive.title},
        )
        db.add(timeline_event)
    except Exception:
        pass

    await db.commit()
    await db.refresh(app)
    return app


async def get_my_applications(
    db: AsyncSession,
    student_id: uuid.UUID,
) -> list[Application]:
    result = await db.execute(
        select(Application)
        .where(Application.student_id == student_id)
        .options(
            selectinload(Application.drive).selectinload(PlacementDrive.company),
            selectinload(Application.stages),
        )
        .order_by(Application.applied_at.desc())
    )
    return result.scalars().all()


async def get_shortlisted_students(
    db: AsyncSession,
    drive_id: uuid.UUID,
) -> list[Application]:
    result = await db.execute(
        select(Application)
        .where(
            Application.drive_id == drive_id,
            Application.status.in_(["shortlisted", "in_progress", "selected"]),
        )
        .options(
            selectinload(Application.student).selectinload(Student.user),
            selectinload(Application.student).selectinload(Student.department),
            selectinload(Application.stages),
        )
        .order_by(Application.applied_at.asc())
    )
    return result.scalars().all()


async def get_all_applicants(
    db: AsyncSession,
    drive_id: uuid.UUID,
) -> list[Application]:
    result = await db.execute(
        select(Application)
        .where(Application.drive_id == drive_id)
        .options(
            selectinload(Application.student).selectinload(Student.user),
            selectinload(Application.student).selectinload(Student.department),
            selectinload(Application.stages),
            selectinload(Application.drive).selectinload(PlacementDrive.company),
        )
        .order_by(Application.applied_at.desc())
    )
    return result.scalars().all()


async def update_application_stage(
    drive_id: uuid.UUID,
    application_id: uuid.UUID,
    update: ApplicationStageUpdate,
    actor_id: uuid.UUID,
    db: AsyncSession,
) -> tuple[Application, str]:
    """
    1. Fetch the Application by (drive_id, application_id) — raise 404 if not found.
    2. Record the previous status for audit log.
    3. Apply all non-None fields from update to the Application ORM object.
    4. If update.status == 'selected': set student.placement_status = 'placed' on the related Student.
    5. Flush and return the updated Application and old_status.
    IMPORTANT: Do NOT commit here — the router handles the commit.
    """
    result = await db.execute(
        select(Application)
        .where(Application.id == application_id, Application.drive_id == drive_id)
        .options(
            selectinload(Application.student).selectinload(Student.user),
            selectinload(Application.student).selectinload(Student.department),
            selectinload(Application.stages),
            selectinload(Application.drive).selectinload(PlacementDrive.company),
        )
    )
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found for this drive")

    old_status = app.status

    if update.status is not None:
        app.status = update.status

    if update.current_stage is not None:
        app.current_stage = update.current_stage

    # Handle interview stage record
    if update.current_stage or update.stage_status or update.scheduled_at or update.meeting_link or update.venue:
        stage_name = update.current_stage or app.current_stage or "Interview"

        # Check existing stage with this name
        existing_stage = None
        for s in (app.stages or []):
            if s.stage_name.lower() == stage_name.lower():
                existing_stage = s
                break

        stage_notes = []
        if update.meeting_link:
            stage_notes.append(f"Meeting: {update.meeting_link}")
        if update.venue:
            stage_notes.append(f"Venue: {update.venue}")
        if update.feedback:
            stage_notes.append(f"Notes: {update.feedback}")
        combined_feedback = " | ".join(stage_notes) if stage_notes else update.feedback

        scheduled_naive = update.scheduled_at
        if scheduled_naive is not None and scheduled_naive.tzinfo is not None:
            scheduled_naive = scheduled_naive.astimezone(timezone.utc).replace(tzinfo=None)

        if existing_stage:
            if update.stage_status:
                existing_stage.status = update.stage_status
            if scheduled_naive:
                existing_stage.scheduled_at = scheduled_naive
            if combined_feedback:
                existing_stage.feedback = combined_feedback
            if update.stage_status in ("passed", "failed", "completed"):
                existing_stage.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
        else:
            new_order = len(app.stages) + 1 if app.stages else 1
            new_stage = InterviewStage(
                id=uuid.uuid4(),
                application_id=app.id,
                stage_name=stage_name,
                stage_order=new_order,
                status=update.stage_status or "scheduled",
                scheduled_at=scheduled_naive,
                feedback=combined_feedback,
                completed_at=datetime.now(timezone.utc).replace(tzinfo=None) if update.stage_status in ("passed", "failed", "completed") else None,
            )
            db.add(new_stage)
            if app.stages is None:
                app.stages = []
            app.stages.append(new_stage)

    if old_status != app.status and "selected" in (old_status, app.status):
        await sync_placement_outcome(db, app)

    if old_status != app.status or update.current_stage:
        try:
            from app.models.company_reviews import ApplicationTimelineEvent
            timeline_event = ApplicationTimelineEvent(
                application_id=app.id,
                student_id=app.student_id,
                event_type=app.status,
                from_status=old_status,
                to_status=app.status,
                description=f"Status updated to '{app.status}'" + (f" - Stage: {app.current_stage}" if app.current_stage else ""),
                actor_id=actor_id,
                metadata_payload={
                    "stage": app.current_stage,
                    "scheduled_at": str(update.scheduled_at) if update.scheduled_at else None,
                    "meeting_link": update.meeting_link,
                    "venue": update.venue,
                },
            )
            db.add(timeline_event)
        except Exception:
            pass

    await db.flush()
    return app, old_status


async def record_offer(
    drive_id: uuid.UUID,
    application_id: uuid.UUID,
    offer: OfferCreate,
    actor_id: uuid.UUID,
    db: AsyncSession,
) -> Application:
    """
    Records an official offer for a selected candidate.
    1. Validates applicant exists and status is 'selected'.
    2. Updates Application with offer fields.
    3. Updates Student.placement_status = 'placed' if field exists.
    4. Flushes and returns updated Application.
    """
    result = await db.execute(
        select(Application)
        .where(Application.id == application_id, Application.drive_id == drive_id)
        .options(
            selectinload(Application.student).selectinload(Student.user),
            selectinload(Application.student).selectinload(Student.department),
            selectinload(Application.drive).selectinload(PlacementDrive.company),
            selectinload(Application.stages),
        )
    )
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found for this drive")
    if app.status in ("rejected", "withdrawn"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot record offer for application with status '{app.status}'",
        )

    app.status = "selected"
    app.offer_ctc_lpa = offer.offer_ctc_lpa
    app.offer_fixed_lpa = offer.offer_fixed_lpa
    app.offer_variable_lpa = offer.offer_variable_lpa
    app.offer_designation = offer.offer_designation
    app.offer_joining_date = offer.offer_joining_date
    app.offer_reference_number = offer.offer_reference_number
    app.offer_recorded_at = datetime.now(timezone.utc).replace(tzinfo=None)

    await sync_placement_outcome(db, app, ctc_lpa=offer.offer_ctc_lpa, role=offer.offer_designation)

    await db.flush()
    return app


async def sync_placement_outcome(
    db: AsyncSession,
    app: Application,
    ctc_lpa: Optional[float] = None,
    role: Optional[str] = None,
) -> None:
    """Keep PlacementOutcome in step with an application's 'selected' status.

    Analytics (packages, top recruiters, TPO "placed" filters) read PlacementOutcome, but
    offers recorded on the platform never created one, so on-platform placements were
    invisible there. Upserts when selected; removes the outcome if the selection is reversed.
    Requires app.drive (and drive.company) to be loaded.
    """
    drive = app.drive
    company_name = (
        drive.company.name if drive is not None and drive.company is not None
        else (drive.title if drive is not None else "Unknown")
    )
    existing = (await db.execute(
        select(PlacementOutcome).where(
            PlacementOutcome.student_id == app.student_id,
            PlacementOutcome.company_name == company_name,
        )
    )).scalars().all()

    if app.status != "selected":
        for row in existing:
            await db.delete(row)
        return

    salary = ctc_lpa
    if salary is None and app.offer_ctc_lpa is not None:
        salary = float(app.offer_ctc_lpa)
    if salary is None and drive is not None and drive.salary_ctc is not None:
        salary = float(drive.salary_ctc)
    role_name = (
        role
        or app.offer_designation
        or ((drive.roles_offered or [None])[0] if drive is not None else None)
        or (drive.title if drive is not None else None)
        or "Not specified"
    )

    if existing:
        outcome = existing[0]
        for extra in existing[1:]:
            await db.delete(extra)
    else:
        outcome = PlacementOutcome(student_id=app.student_id, company_name=company_name, role=role_name)
        db.add(outcome)
    outcome.role = role_name[:200]
    outcome.salary_ctc = salary
    outcome.placement_type = "on_campus"
    outcome.data_type = "real"
    if drive is not None and drive.academic_year:
        outcome.academic_year = drive.academic_year
