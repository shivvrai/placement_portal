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
from app.models.placement import PlacementDrive, Application, InterviewStage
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


async def list_drives(
    db: AsyncSession,
    status_filter: Optional[str] = None,
    department_code: Optional[str] = None,
    student_id: Optional[uuid.UUID] = None,  # used to compute has_applied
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
    # NOTE: department_code is accepted for API compatibility; eligible_departments is an
    # array/JSON column that cannot be filtered portably here, so filtering is done by callers.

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

    drive = PlacementDrive(
        company_id=company.id,
        title=data.title,
        description=data.description,
        drive_date=data.drive_date,
        registration_deadline=data.registration_deadline,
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
    for field, value in data.model_dump(exclude_none=True).items():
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
    student_res = await db.execute(
        select(Student).where(Student.id == student_id).options(selectinload(Student.department))
    )
    student = student_res.scalar_one_or_none()
    if student is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only students with a student profile can apply to drives",
        )

    if drive.min_cgpa is not None:
        if student.cgpa is None or float(student.cgpa) < float(drive.min_cgpa):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Not eligible: minimum CGPA for this drive is {float(drive.min_cgpa):.2f}",
            )

    eligible_depts = {str(d).strip().upper() for d in (drive.eligible_departments or []) if d}
    if eligible_depts:
        dept_code = (student.department.code if student.department else "").strip().upper()
        if dept_code not in eligible_depts:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not eligible: your department is not eligible for this drive",
            )

    if drive.max_backlogs is not None:
        from app.models.academic import AcademicRecord
        backlogs = (await db.execute(
            select(func.count(AcademicRecord.id)).where(
                AcademicRecord.student_id == student_id,
                AcademicRecord.status == "failed",
            )
        )).scalar_one() or 0
        if backlogs > drive.max_backlogs:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Not eligible: maximum {drive.max_backlogs} active backlog(s) allowed",
            )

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

    if (update.status == "selected" or app.status == "selected") and app.student:
        if hasattr(app.student, "placement_status"):
            setattr(app.student, "placement_status", "placed")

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

    if app.student and hasattr(app.student, "placement_status"):
        setattr(app.student, "placement_status", "placed")

    await db.flush()
    return app
