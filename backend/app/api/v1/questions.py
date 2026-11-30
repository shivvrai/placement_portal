import uuid
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.security import RoleChecker, get_current_user
from app.models.user import User
from app.models.assessment import AssessmentQuestionBank, AssessmentSessionQuestion

router = APIRouter(prefix="/questions", tags=["Question Bank"])

_authorized = RoleChecker(["tpo", "faculty", "admin"])
_ALLOWED_QUESTION_FIELDS = {
    "topic", "subtopic", "difficulty", "concept", "question_text",
    "options", "question_type", "code_problem_statement", "code_input_format",
    "code_output_format", "code_sample_inputs", "code_sample_outputs",
    "code_test_cases", "code_language", "correct_answer", "explanation",
    "skill_id", "source_reference", "is_active", "quality_status",
}

@router.get("")
async def list_questions(
    topic: str = None,
    difficulty: str = None,
    question_type: str = None,
    current_user: User = Depends(_authorized),
    db: AsyncSession = Depends(get_db)
):
    query = select(AssessmentQuestionBank)
    if topic:
        query = query.where(func.lower(AssessmentQuestionBank.topic) == topic.lower())
    if difficulty:
        query = query.where(AssessmentQuestionBank.difficulty == difficulty)
    if question_type:
        query = query.where(AssessmentQuestionBank.question_type == question_type)
        
    result = await db.execute(query)
    return result.scalars().all()

@router.post("")
async def create_question(
    data: dict,
    current_user: User = Depends(_authorized),
    db: AsyncSession = Depends(get_db)
):
    filtered = {k: v for k, v in (data or {}).items() if k in _ALLOWED_QUESTION_FIELDS}
    q_type = filtered.get("question_type") or "mcq"
    if not filtered.get("topic") or not filtered.get("question_text"):
        raise HTTPException(status_code=422, detail="topic and question_text are required")
    if q_type == "mcq" and not filtered.get("correct_answer"):
        raise HTTPException(status_code=422, detail="correct_answer is required for MCQ questions")
    question = AssessmentQuestionBank(**filtered)
    db.add(question)
    await db.commit()
    await db.refresh(question)
    return question

@router.patch("/{question_id}")
async def update_question(
    question_id: uuid.UUID,
    data: dict,
    current_user: User = Depends(_authorized),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(AssessmentQuestionBank).where(AssessmentQuestionBank.id == question_id))
    question = result.scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")
        
    for key, value in (data or {}).items():
        if key in _ALLOWED_QUESTION_FIELDS:
            setattr(question, key, value)
        
    await db.commit()
    await db.refresh(question)
    return question

@router.delete("/{question_id}")
async def delete_question(
    question_id: uuid.UUID,
    current_user: User = Depends(_authorized),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(AssessmentQuestionBank).where(AssessmentQuestionBank.id == question_id))
    question = result.scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")
        
    await db.delete(question)
    await db.commit()
    return {"status": "success", "message": "Question deleted successfully"}

@router.get("/{question_id}/usage-stats")
async def get_question_stats(
    question_id: uuid.UUID,
    current_user: User = Depends(_authorized),
    db: AsyncSession = Depends(get_db)
):
    rows = (await db.execute(
        select(AssessmentSessionQuestion.is_correct).where(AssessmentSessionQuestion.question_id == question_id)
    )).scalars().all()
    times_asked = len(rows)
    answered = [r for r in rows if r is not None]
    correct_cnt = sum(1 for r in answered if r)
    correct_rate = round(correct_cnt / len(answered), 3) if answered else 0.0
    return {
        "times_asked": times_asked,
        "asked_count": times_asked,
        "correct_rate": correct_rate,
        "avg_correct_rate": correct_rate,
    }
