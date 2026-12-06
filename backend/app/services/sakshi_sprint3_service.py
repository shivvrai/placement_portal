"""
Service layer — Alumni Network & Mentorship, Placement Prep Resources, Feedback Surveys.

Sprint 3 — Sakshi Kumari
"""

import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update
from sqlalchemy.orm import selectinload
from fastapi import HTTPException, status

from app.models.alumni import AlumniProfile, MentorshipConnection, MentorshipSession
from app.models.prep_resources import PrepResource, PrepCollection, PrepProgress
from app.models.feedback import FeedbackSurvey, SurveyQuestion, SurveyResponse as SurveyResponseModel
from app.schemas.sakshi_sprint3 import (
    AlumniProfileCreate, MentorshipRequestCreate, MentorshipSessionCreate,
    SessionFeedback, PrepResourceCreate, PrepCollectionCreate,
    PrepProgressUpdate, SurveyCreate, SurveySubmission,
)


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ═══════════════════════════════════════════════════════════════════
# ALUMNI & MENTORSHIP
# ═══════════════════════════════════════════════════════════════════

async def create_alumni_profile(db: AsyncSession, user_id: uuid.UUID, data: AlumniProfileCreate) -> AlumniProfile:
    existing = await db.execute(select(AlumniProfile).where(AlumniProfile.user_id == user_id))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Alumni profile already exists for this user")
    profile = AlumniProfile(
        user_id=user_id,
        graduation_year=data.graduation_year,
        department_code=data.department_code,
        current_company=data.current_company,
        current_designation=data.current_designation,
        linkedin_url=data.linkedin_url,
        expertise_areas=data.expertise_areas,
        bio=data.bio,
        max_mentees=data.max_mentees,
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile


async def list_alumni(
    db: AsyncSession,
    department: Optional[str] = None,
    available_only: bool = True,
    page: int = 1,
    per_page: int = 20,
    company: Optional[str] = None,
    graduation_year: Optional[int] = None,
    domain: Optional[str] = None,
) -> tuple[list[AlumniProfile], int]:
    from sqlalchemy import cast, String
    q = select(AlumniProfile)
    if department:
        q = q.where(func.lower(AlumniProfile.department_code) == department.strip().lower())
    if company:
        q = q.where(AlumniProfile.current_company.ilike(f"%{company.strip()}%"))
    if graduation_year:
        q = q.where(AlumniProfile.graduation_year == graduation_year)
    if domain:
        clean_dom = domain.strip()
        q = q.where(
            AlumniProfile.department_code.ilike(f"%{clean_dom}%")
            | cast(AlumniProfile.expertise_areas, String).ilike(f"%{clean_dom}%")
        )
    if available_only:
        q = q.where(AlumniProfile.is_available_for_mentorship == True)  # noqa: E712

    count_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    q = q.order_by(AlumniProfile.rating.desc(), AlumniProfile.created_at.desc()).offset((page - 1) * per_page).limit(per_page)
    rows = (await db.execute(q)).scalars().all()
    return list(rows), total


async def get_alumni_profile(db: AsyncSession, alumni_id: uuid.UUID) -> AlumniProfile:
    result = await db.execute(select(AlumniProfile).where(AlumniProfile.id == alumni_id))
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alumni profile not found")
    return profile


async def request_mentorship(db: AsyncSession, student_id: uuid.UUID, data: MentorshipRequestCreate) -> MentorshipConnection:
    # Check if connection already exists
    existing = await db.execute(
        select(MentorshipConnection).where(
            MentorshipConnection.alumni_id == data.alumni_id,
            MentorshipConnection.student_id == student_id,
            MentorshipConnection.status.in_(["pending", "active"]),
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Active mentorship request already exists")

    connection = MentorshipConnection(
        alumni_id=data.alumni_id,
        student_id=student_id,
        message=data.message,
        goals=data.goals,
    )
    db.add(connection)
    await db.commit()
    await db.refresh(connection)
    return connection


async def update_mentorship_status(
    db: AsyncSession,
    connection_id: uuid.UUID,
    new_status: str,
    actor_user=None,
) -> MentorshipConnection:
    result = await db.execute(
        select(MentorshipConnection)
        .options(selectinload(MentorshipConnection.alumni))
        .where(MentorshipConnection.id == connection_id)
    )
    conn = result.scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mentorship connection not found")
    if actor_user is not None:
        is_staff = getattr(actor_user, "role", None) in ("tpo", "admin")
        is_mentor = bool(conn.alumni and conn.alumni.user_id == actor_user.id)
        is_student = conn.student_id == actor_user.id
        if new_status in ("active", "rejected") and not (is_staff or is_mentor):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only mentor or TPO/Admin can accept or reject mentorship requests")
        if new_status == "completed" and not (is_staff or is_mentor or is_student):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to update this mentorship")
    conn.status = new_status
    conn.updated_at = _utcnow()
    await db.commit()
    await db.refresh(conn)
    return conn


async def list_student_mentorships(db: AsyncSession, student_id: uuid.UUID) -> list[MentorshipConnection]:
    result = await db.execute(
        select(MentorshipConnection).where(MentorshipConnection.student_id == student_id)
        .order_by(MentorshipConnection.created_at.desc())
    )
    return list(result.scalars().all())


async def create_session(db: AsyncSession, data: MentorshipSessionCreate, actor_user=None) -> MentorshipSession:
    conn_res = await db.execute(
        select(MentorshipConnection)
        .options(selectinload(MentorshipConnection.alumni))
        .where(MentorshipConnection.id == data.connection_id)
    )
    conn = conn_res.scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mentorship connection not found")
    if actor_user is not None:
        is_staff = getattr(actor_user, "role", None) in ("tpo", "admin")
        is_mentor = bool(conn.alumni and conn.alumni.user_id == actor_user.id)
        is_student = conn.student_id == actor_user.id
        if not (is_staff or is_mentor or is_student):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to schedule a session for this mentorship")

    sched_at = data.scheduled_at
    if sched_at is not None and sched_at.tzinfo is not None:
        sched_at = sched_at.astimezone(timezone.utc).replace(tzinfo=None)

    session = MentorshipSession(
        connection_id=data.connection_id,
        scheduled_at=sched_at,
        duration_minutes=data.duration_minutes,
        topic=data.topic,
        meeting_link=data.meeting_link,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


async def submit_session_feedback(
    db: AsyncSession,
    session_id: uuid.UUID,
    feedback: SessionFeedback,
    student_id: Optional[uuid.UUID] = None,
) -> MentorshipSession:
    result = await db.execute(
        select(MentorshipSession)
        .options(selectinload(MentorshipSession.connection).selectinload(MentorshipConnection.alumni))
        .where(MentorshipSession.id == session_id)
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if student_id is not None and session.connection and session.connection.student_id != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to rate this session")
    session.student_rating = feedback.rating
    session.student_feedback = feedback.feedback
    session.status = "completed"
    await db.flush()

    if session.connection and session.connection.alumni:
        alumni_id = session.connection.alumni_id
        rated_res = await db.execute(
            select(MentorshipSession.student_rating)
            .join(MentorshipConnection, MentorshipSession.connection_id == MentorshipConnection.id)
            .where(
                MentorshipConnection.alumni_id == alumni_id,
                MentorshipSession.student_rating.is_not(None),
            )
        )
        ratings = [r for r in rated_res.scalars().all() if r is not None]
        if ratings:
            session.connection.alumni.rating = round(sum(ratings) / len(ratings), 2)
        total_cnt = (await db.execute(
            select(func.count(MentorshipSession.id))
            .join(MentorshipConnection, MentorshipSession.connection_id == MentorshipConnection.id)
            .where(MentorshipConnection.alumni_id == alumni_id, MentorshipSession.status == "completed")
        )).scalar_one() or 0
        session.connection.alumni.total_sessions = total_cnt

    await db.commit()
    await db.refresh(session)
    return session


# ═══════════════════════════════════════════════════════════════════
# PLACEMENT PREP RESOURCES
# ═══════════════════════════════════════════════════════════════════

async def create_prep_resource(db: AsyncSession, data: PrepResourceCreate, user_id: uuid.UUID) -> PrepResource:
    resource = PrepResource(
        title=data.title,
        description=data.description,
        category=data.category,
        resource_type=data.resource_type,
        difficulty=data.difficulty,
        url=data.url,
        content=data.content,
        tags=data.tags,
        target_companies=data.target_companies,
        estimated_minutes=data.estimated_minutes,
        created_by=user_id,
    )
    db.add(resource)
    await db.commit()
    await db.refresh(resource)
    return resource


async def list_prep_resources(
    db: AsyncSession,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    resource_type: Optional[str] = None,
    search: Optional[str] = None,
    page: int = 1,
    per_page: int = 20,
    target_company: Optional[str] = None,
) -> tuple[list[PrepResource], int]:
    from sqlalchemy import cast, String
    q = select(PrepResource)
    if category:
        cat_lower = category.strip().lower()
        cat_map = {
            "dsa": "coding",
            "system design": "system_design",
            "system-design": "system_design",
            "system_design": "system_design",
            "behavioral": "behavioral",
            "hr": "hr",
            "aptitude": "aptitude",
            "coding": "coding",
        }
        mapped_cat = cat_map.get(cat_lower, cat_lower)
        q = q.where(func.lower(PrepResource.category) == mapped_cat)
    if difficulty:
        q = q.where(func.lower(PrepResource.difficulty) == difficulty.strip().lower())
    if resource_type:
        q = q.where(func.lower(PrepResource.resource_type) == resource_type.strip().lower())
    if search:
        q = q.where(PrepResource.title.ilike(f"%{search}%") | PrepResource.description.ilike(f"%{search}%"))
    if target_company:
        q = q.where(cast(PrepResource.target_companies, String).ilike(f"%{target_company.strip()}%"))

    count_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    q = q.order_by(PrepResource.upvotes.desc(), PrepResource.created_at.desc()).offset((page - 1) * per_page).limit(per_page)
    rows = (await db.execute(q)).scalars().all()
    return list(rows), total


async def get_prep_resource(db: AsyncSession, resource_id: uuid.UUID) -> PrepResource:
    result = await db.execute(select(PrepResource).where(PrepResource.id == resource_id))
    resource = result.scalar_one_or_none()
    if not resource:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")
    # Increment view count
    resource.view_count += 1
    await db.flush()
    return resource


async def upvote_resource(db: AsyncSession, resource_id: uuid.UUID) -> PrepResource:
    result = await db.execute(select(PrepResource).where(PrepResource.id == resource_id))
    resource = result.scalar_one_or_none()
    if not resource:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")
    resource.upvotes += 1
    await db.commit()
    await db.refresh(resource)
    return resource


async def update_prep_progress(
    db: AsyncSession, student_id: uuid.UUID, resource_id: uuid.UUID, data: PrepProgressUpdate
) -> PrepProgress:
    resource = await db.get(PrepResource, resource_id)
    if not resource:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prep resource not found")
    result = await db.execute(
        select(PrepProgress)
        .options(selectinload(PrepProgress.resource))
        .where(
            PrepProgress.student_id == student_id,
            PrepProgress.resource_id == resource_id,
        )
    )
    progress = result.scalar_one_or_none()
    if not progress:
        progress = PrepProgress(student_id=student_id, resource_id=resource_id)
        db.add(progress)
    progress.status = data.status
    progress.progress_pct = data.progress_pct
    if data.notes is not None:
        progress.notes = data.notes
    if data.status == "completed":
        progress.completed_at = _utcnow()
        progress.progress_pct = 100.0
    else:
        progress.completed_at = None
    progress.updated_at = _utcnow()
    await db.commit()
    reloaded = await db.execute(
        select(PrepProgress)
        .options(selectinload(PrepProgress.resource))
        .where(PrepProgress.id == progress.id)
    )
    return reloaded.scalar_one()


async def get_student_prep_progress(db: AsyncSession, student_id: uuid.UUID) -> list[PrepProgress]:
    result = await db.execute(
        select(PrepProgress).where(PrepProgress.student_id == student_id)
        .order_by(PrepProgress.updated_at.desc())
    )
    return list(result.scalars().all())


async def create_collection(db: AsyncSession, data: PrepCollectionCreate, user_id: uuid.UUID) -> PrepCollection:
    collection = PrepCollection(
        title=data.title,
        description=data.description,
        resource_ids=[str(rid) for rid in data.resource_ids],
        target_role=data.target_role,
        created_by=user_id,
    )
    db.add(collection)
    await db.commit()
    await db.refresh(collection)
    return collection


async def list_collections(db: AsyncSession) -> list[PrepCollection]:
    result = await db.execute(select(PrepCollection).order_by(PrepCollection.created_at.desc()))
    return list(result.scalars().all())


# ═══════════════════════════════════════════════════════════════════
# FEEDBACK SURVEYS
# ═══════════════════════════════════════════════════════════════════

async def create_survey(db: AsyncSession, data: SurveyCreate, creator_id: uuid.UUID) -> FeedbackSurvey:
    survey = FeedbackSurvey(
        title=data.title,
        description=data.description,
        survey_type=data.survey_type,
        target_audience=data.target_audience,
        drive_id=data.drive_id,
        is_anonymous=data.is_anonymous,
        created_by=creator_id,
    )
    db.add(survey)
    await db.flush()

    for i, q_data in enumerate(data.questions):
        question = SurveyQuestion(
            survey_id=survey.id,
            question_text=q_data.question_text,
            question_type=q_data.question_type,
            options=q_data.options,
            is_required=q_data.is_required,
            order_index=i,
        )
        db.add(question)
    await db.flush()
    reloaded = await db.execute(
        select(FeedbackSurvey)
        .options(selectinload(FeedbackSurvey.questions))
        .where(FeedbackSurvey.id == survey.id)
    )
    return reloaded.scalar_one()


async def list_surveys(db: AsyncSession, active_only: bool = True) -> list[FeedbackSurvey]:
    q = select(FeedbackSurvey)
    if active_only:
        q = q.where(FeedbackSurvey.is_active == True)  # noqa: E712
    q = q.order_by(FeedbackSurvey.created_at.desc())
    result = await db.execute(q)
    return list(result.scalars().all())


async def get_survey(db: AsyncSession, survey_id: uuid.UUID) -> FeedbackSurvey:
    result = await db.execute(select(FeedbackSurvey).where(FeedbackSurvey.id == survey_id))
    survey = result.scalar_one_or_none()
    if not survey:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Survey not found")
    return survey


async def submit_survey_response(
    db: AsyncSession, survey_id: uuid.UUID, student_id: Optional[uuid.UUID], data: SurveySubmission
) -> SurveyResponseModel:
    survey = await get_survey(db, survey_id)
    now = _utcnow()
    if not survey.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Survey is closed")
    if survey.starts_at and now < survey.starts_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Survey has not opened yet")
    if survey.ends_at and now > survey.ends_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Survey deadline has passed")

    # Check for duplicate submission
    if student_id:
        existing = await db.execute(
            select(SurveyResponseModel).where(
                SurveyResponseModel.survey_id == survey_id,
                SurveyResponseModel.student_id == student_id,
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Already submitted a response for this survey")

    response = SurveyResponseModel(
        survey_id=survey_id,
        student_id=student_id,
        answers=data.answers,
        overall_rating=data.overall_rating,
        additional_comments=data.additional_comments,
    )
    db.add(response)
    await db.flush()
    return response


async def get_survey_responses(db: AsyncSession, survey_id: uuid.UUID) -> list[SurveyResponseModel]:
    result = await db.execute(
        select(SurveyResponseModel).where(SurveyResponseModel.survey_id == survey_id)
        .order_by(SurveyResponseModel.submitted_at.desc())
    )
    return list(result.scalars().all())


async def get_survey_analytics(db: AsyncSession, survey_id: uuid.UUID) -> dict:
    survey = await get_survey(db, survey_id)
    responses = await get_survey_responses(db, survey_id)

    total = len(responses)
    ratings = [r.overall_rating for r in responses if r.overall_rating is not None]
    avg_rating = sum(ratings) / len(ratings) if ratings else None

    return {
        "survey_id": survey.id,
        "title": survey.title,
        "total_responses": total,
        "avg_rating": round(avg_rating, 2) if avg_rating else None,
        "question_stats": [],
        "sentiment_summary": f"{total} responses collected" if total else "No responses yet",
    }
