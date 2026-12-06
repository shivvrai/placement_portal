import uuid
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from pydantic import BaseModel
from app.middleware.rate_limit import limiter

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.assessment import AssessmentSession, AssessmentSessionQuestion

from app.schemas.assessment import (
    AssessmentStartRequest,
    AssessmentSessionResponse,
    AssessmentSubmitRequest,
    AssessmentResultResponse,
    AssessmentHistoryItemResponse
)
from app.services.assessment_engine import create_assessment_session, submit_assessment
from app.services.notification_service import NotificationService
from app.core.config import get_settings
import redis.asyncio as aioredis


router = APIRouter(prefix="/assessments", tags=["Assessments"])

ASSESSMENT_TIME_LIMIT_MINUTES = 30


@router.post("/start", response_model=AssessmentSessionResponse)
@limiter.limit("20/hour")
async def start_assessment(
    request: Request,
    data: AssessmentStartRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Start a new assessment session.
    
    SECURITY: Response NEVER includes correct_answer, is_correct, or explanation.
    These are only revealed after submission.
    """
    session = await create_assessment_session(
        db=db,
        student_id=current_user.id,
        topic=data.topic,
        difficulty=data.difficulty
    )
    
    # SECURITY: Only expose question_text, options, and id — NO correct_answer, is_correct, or explanation
    questions_response = [
        {
            "id": sq.question.id,
            "question_text": sq.question.question_text,
            "options": sq.question.options
        }
        for sq in session.session_questions
    ]
    
    return {
        "id": session.id,
        "topic": session.topic,
        "difficulty": session.difficulty,
        "status": session.status,
        "started_at": session.started_at,
        "questions": questions_response
    }


class TabSwitchReport(BaseModel):
    tab_switches: int = 0


@router.post("/{session_id}/tab-switch")
async def report_tab_switch(
    session_id: uuid.UUID,
    report: TabSwitchReport,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Report tab switches during an active assessment."""
    result = await db.execute(
        select(AssessmentSession)
        .where(
            AssessmentSession.id == session_id,
            AssessmentSession.student_id == current_user.id
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if session.status == "completed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Session already completed")
    
    # Tab switches are logged but do not auto-disqualify
    return {"acknowledged": True, "tab_switches_reported": report.tab_switches}


@router.post("/{session_id}/submit", response_model=AssessmentResultResponse)
async def submit_assessment_endpoint(
    session_id: uuid.UUID,
    request: AssessmentSubmitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Submit assessment answers and get the result.
    
    Grading happens securely on the backend.
    correct_answer and is_correct are ONLY returned AFTER submission.
    On score >= 70%, student skill confidence is updated.
    """
    session = await submit_assessment(
        db=db,
        student_id=current_user.id,
        session_id=session_id,
        data=request
    )
    
    correct = sum(1 for sq in session.session_questions if sq.is_correct)
    total = len(session.session_questions)
    
    # ONLY reveal correct answers AFTER submission (post-grading)
    questions_response = [
        {
            "id": sq.question.id,
            "question_text": sq.question.question_text,
            "options": sq.question.options,
            "selected_option": sq.selected_option,
            "correct_answer": sq.question.correct_answer,
            "is_correct": bool(sq.is_correct),
            "explanation": sq.question.explanation
        }
        for sq in session.session_questions
    ]
    
    # Snapshot response fields before post-submit notifications potentially commit the session
    result_payload = {
        "id": session.id,
        "topic": session.topic,
        "difficulty": session.difficulty,
        "score": session.score,
        "total_questions": total,
        "correct": correct,
        "incorrect": total - correct,
        "percentage": session.score,
        "accuracy": round((correct / total * 100), 2) if total > 0 else 0.0,
        "weak_subtopics": list({
            sq.question.concept or sq.question.topic
            for sq in session.session_questions
            if not sq.is_correct and sq.question and (sq.question.concept or sq.question.topic)
        }),
        "questions": questions_response,
        "completed_at": session.completed_at,
    }

    # Notify on high score (>= 70%) and update skill confidence via assessment_engine
    if session.score and session.score >= 70:
        try:
            redis_client = aioredis.from_url(get_settings().REDIS_URL, decode_responses=True)
            ns = NotificationService(db, redis_client)
            if session.score >= 85:
                title = "🎯 Top scorer! Roadmap updated"
                message = f"You scored {session.score:.0f}% on {session.topic}. Amazing job!"
            else:
                title = "✅ Assessment passed!"
                message = f"You scored {session.score:.0f}% on {session.topic}. Skill confidence updated."
            await ns.publish(
                user_id=current_user.id,
                type="ASSESSMENT_RESULT",
                title=title,
                message=message,
                priority="normal"
            )
            await redis_client.aclose()
        except Exception:
            pass  # Don't fail the submission if notification fails

    return result_payload


@router.get("/history", response_model=list[AssessmentHistoryItemResponse])
async def get_assessment_history(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get the student's assessment history."""
    result = await db.execute(
        select(AssessmentSession)
        .where(AssessmentSession.student_id == current_user.id)
        .order_by(AssessmentSession.started_at.desc())
    )
    
    sessions = result.scalars().all()
    
    return [
        {
            "id": session.id,
            "topic": session.topic,
            "difficulty": session.difficulty,
            "score": session.score,
            "percentage": session.score,
            "status": session.status,
            "started_at": session.started_at,
            "completed_at": session.completed_at
        }
        for session in sessions
    ]


# ─── Sprint 3: Code Sandbox & Analytics ──────────────────────────────

@router.post("/{session_id}/submit-code")
async def submit_code_endpoint(
    session_id: uuid.UUID,
    request: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    from app.services.assessment_engine import submit_code
    raw_qid = request.get("question_id")
    code = request.get("code")
    if not raw_qid or code is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="question_id and code are required")
    try:
        qid = uuid.UUID(str(raw_qid))
    except (ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid question_id UUID")
    return await submit_code(
        db=db,
        student_id=current_user.id,
        session_id=session_id,
        question_id=qid,
        code=str(code),
        language=str(request.get("language", "python")),
    )

@router.get("/history/detailed")
async def get_history_detailed(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    result = await db.execute(
        select(AssessmentSession)
        .where(AssessmentSession.student_id == current_user.id)
        .order_by(AssessmentSession.started_at.desc())
    )
    sessions = result.scalars().all()
    return [{"id": s.id, "topic": s.topic, "difficulty": s.difficulty, "score": s.score, "metadata": s.metadata_col} for s in sessions]

@router.get("/analytics/my")
async def get_my_analytics(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    result = await db.execute(
        select(AssessmentSession)
        .where(
            AssessmentSession.student_id == current_user.id,
            AssessmentSession.status == "completed",
        )
        .order_by(AssessmentSession.completed_at.asc(), AssessmentSession.started_at.asc())
    )
    sessions = result.scalars().all()
    if not sessions:
        return {
            "topics": [],
            "topic_breakdown": [],
            "weakest_topic": None,
            "cohort_comparison": [],
            "history": [],
            "overall_avg": 0.0,
            "total_sessions": 0,
        }

    by_topic: dict[str, list[float]] = {}
    history = []
    for s in sessions:
        sc = float(s.score or 0.0)
        by_topic.setdefault(s.topic, []).append(sc)
        dt = s.completed_at or s.started_at
        history.append({
            "session_id": str(s.id),
            "topic": s.topic,
            "score": round(sc, 1),
            "date": dt.date().isoformat() if dt else None,
        })

    topics = []
    topic_breakdown = []
    cohort_comparison = []
    from sqlalchemy import func as sqfunc
    for topic_name, scores in by_topic.items():
        avg_sc = round(sum(scores) / len(scores), 1)
        trend_delta = round(scores[-1] - scores[0], 1) if len(scores) >= 2 else 0.0
        topics.append({
            "name": topic_name,
            "avg_score": avg_sc,
            "attempts": len(scores),
            "trend": trend_delta,
        })
        topic_breakdown.append({
            "topic": topic_name,
            "avg_score": avg_sc,
            "attempts": len(scores),
            "trend": "up" if trend_delta >= 0 else "down",
        })
        cohort_res = await db.execute(
            select(sqfunc.avg(AssessmentSession.score)).where(
                sqfunc.lower(AssessmentSession.topic) == topic_name.lower(),
                AssessmentSession.status == "completed",
                AssessmentSession.score.is_not(None),
            )
        )
        cohort_avg = round(float(cohort_res.scalar_one_or_none() or avg_sc), 1)
        all_topic_res = await db.execute(
            select(AssessmentSession.score).where(
                sqfunc.lower(AssessmentSession.topic) == topic_name.lower(),
                AssessmentSession.status == "completed",
                AssessmentSession.score.is_not(None),
            )
        )
        all_scores = [float(x) for x in all_topic_res.scalars().all()]
        below_or_equal = sum(1 for x in all_scores if x >= avg_sc)
        top_pct = max(1, round((below_or_equal / max(len(all_scores), 1)) * 100))
        cohort_comparison.append({
            "topic": topic_name,
            "my_score": avg_sc,
            "avg_score": cohort_avg,
            "percentile": top_pct,
        })

    weakest = min(topics, key=lambda t: t["avg_score"])
    overall_avg = round(sum(float(s.score or 0.0) for s in sessions) / len(sessions), 1)

    return {
        "topics": topics,
        "topic_breakdown": topic_breakdown,
        "weakest_topic": {"topic": weakest["name"], "score": weakest["avg_score"]},
        "cohort_comparison": cohort_comparison,
        "history": list(reversed(history)),
        "overall_avg": overall_avg,
        "total_sessions": len(sessions),
    }


@router.get("/analytics/cohort/{skill}")
async def get_cohort_analytics(
    skill: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    from sqlalchemy import func as sqfunc
    res = await db.execute(
        select(AssessmentSession).where(
            sqfunc.lower(AssessmentSession.topic) == skill.lower(),
            AssessmentSession.status == "completed",
            AssessmentSession.score.is_not(None),
        )
    )
    all_sessions = res.scalars().all()
    all_scores = [float(s.score) for s in all_sessions]
    my_scores = [float(s.score) for s in all_sessions if s.student_id == current_user.id]
    cohort_avg = round(sum(all_scores) / len(all_scores), 1) if all_scores else 0.0
    student_score = round(sum(my_scores) / len(my_scores), 1) if my_scores else 0.0
    percentile = (
        round((sum(1 for sc in all_scores if sc < student_score) / len(all_scores)) * 100, 1)
        if all_scores and my_scores
        else 0.0
    )
    buckets = [0, 0, 0, 0, 0]
    for sc in all_scores:
        idx = min(4, max(0, int(sc // 20)))
        buckets[idx] += 1
    return {
        "skill": skill,
        "cohort_avg": cohort_avg,
        "student_score": student_score,
        "percentile": percentile,
        "distribution": buckets,
    }


# ─── V2: Quick Quiz ──────────────────────────────────────────────────

@router.post("/quiz/quick", response_model=AssessmentSessionResponse)
async def start_quick_quiz(
    request: AssessmentStartRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Start a quick 5-question quiz on a specific topic."""
    session = await create_assessment_session(
        db=db,
        student_id=current_user.id,
        topic=request.topic,
        difficulty=request.difficulty,
        max_questions=5,
    )

    questions_response = [
        {
            "id": sq.question.id,
            "question_text": sq.question.question_text,
            "options": sq.question.options
        }
        for sq in session.session_questions
    ]

    return {
        "id": session.id,
        "topic": session.topic,
        "difficulty": session.difficulty,
        "status": session.status,
        "started_at": session.started_at,
        "questions": questions_response
    }


# ─── V2: Recommended Quizzes ────────────────────────────────────────

@router.get("/quiz/recommended")
async def get_recommended_quizzes(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """AI-recommended quiz topics based on skill gaps and active drive requirements."""
    from app.services.assessment_engine import get_recommended_quizzes as _get_recommended
    return await _get_recommended(db, current_user.id)


# ─── V2: Remediation Plan ───────────────────────────────────────────

@router.post("/quiz/{session_id}/remediate")
async def generate_remediation(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """After failing a quiz (<60%), generate targeted remediation roadmap tasks."""
    from app.services.assessment_engine import generate_remediation_plan
    tasks = await generate_remediation_plan(db, session_id, current_user.id)
    if not tasks:
        return {"message": "No remediation needed — score is 60% or above.", "tasks": []}
    return {
        "message": f"Generated {len(tasks)} remediation tasks added to your roadmap.",
        "tasks": tasks,
    }


# ─── V2: Performance Trends ─────────────────────────────────────────

@router.get("/performance/trends")
async def get_trends(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Score trends per topic over time."""
    from app.services.assessment_engine import get_performance_trends
    return await get_performance_trends(db, current_user.id)


@router.get("/skills")
async def list_assessment_skills(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List distinct assessment topics available in the question bank."""
    from app.models.assessment import AssessmentQuestionBank
    res = await db.execute(
        select(AssessmentQuestionBank.topic)
        .where(AssessmentQuestionBank.is_active == True)
        .distinct()
    )
    return sorted([t for t in res.scalars().all() if t])


@router.get("/{session_id}", response_model=AssessmentSessionResponse)
async def get_assessment_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Resume an existing in-progress assessment session without leaking answers."""
    result = await db.execute(
        select(AssessmentSession)
        .where(
            AssessmentSession.id == session_id,
            AssessmentSession.student_id == current_user.id,
        )
        .options(
            selectinload(AssessmentSession.session_questions)
            .selectinload(AssessmentSessionQuestion.question)
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment session not found")
    if session.status == "completed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Assessment already completed")

    questions_response = [
        {
            "id": sq.question.id,
            "question_text": sq.question.question_text,
            "options": sq.question.options,
        }
        for sq in sorted(session.session_questions, key=lambda x: x.order_index)
        if sq.question
    ]
    return {
        "id": session.id,
        "topic": session.topic,
        "difficulty": session.difficulty,
        "status": session.status,
        "started_at": session.started_at,
        "questions": questions_response,
    }

