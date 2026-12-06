"""
Resume API — upload and parse student resumes.

POST /api/v1/resume/upload   — student uploads their resume (PDF/DOCX/TXT)
GET  /api/v1/resume/status   — check parse status
POST /api/v1/resume/reparse  — trigger re-parse of an existing resume
"""

import asyncio
import os
import uuid
import shutil
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, UploadFile, HTTPException, status, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.config import get_settings
from app.models.user import User, Student
from app.models.skill import Skill, StudentSkill
from app.nlp.pipeline import process_resume
from app.nlp.resume_parser import parse_resume
from app.nlp.skill_extractor import extract_skills_from_sections
from app.nlp.taxonomy_matcher import match_skills_to_db
from app.schemas.common import MessageResponse
from app.schemas.portfolio import AtsScoreRequest, AtsScoreResponse
from app.services.resume_parser import analyze_ats_score, extract_text
from app.models.placement import PlacementDrive
from sqlalchemy.orm import selectinload

router = APIRouter(prefix="/resume", tags=["Resume"])
settings = get_settings()

ALLOWED_TYPES = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/msword": ".doc",
    "text/plain": ".txt",
}
MAX_SIZE_BYTES = settings.MAX_RESUME_SIZE_MB * 1024 * 1024


CONSENT_REQUIRED_DETAIL = (
    "Resume analysis requires your consent. Enable 'Allow resume analysis' in your "
    "profile's Data Privacy & Consent settings, then try again."
)


def _require_resume_consent(student: Student) -> None:
    if not student.consent_resume_analysis:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=CONSENT_REQUIRED_DETAIL)


def _get_upload_path(student_id: uuid.UUID, ext: str) -> Path:
    upload_dir = Path(settings.UPLOAD_DIR) / "resumes"
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir / f"{student_id}{ext}"


async def _run_parse_pipeline(
    student_id: uuid.UUID,
    file_path: Path,
    overwrite: bool = True,
):
    """Run in background after file is saved."""
    import logging
    logger = logging.getLogger(__name__)
    try:
        from app.main import app
        from app.core.database import get_db, AsyncSessionLocal

        async with AsyncSessionLocal() as check_db:
            st = await check_db.get(Student, student_id)
            if st is not None and not st.consent_resume_analysis:
                logger.info("Skipping resume parse for %s: consent withdrawn", student_id)
                return

        if get_db in getattr(app, "dependency_overrides", {}):
            override_gen = app.dependency_overrides[get_db]()
            db = await override_gen.__anext__()
            try:
                content = file_path.read_bytes()
                result = await process_resume(
                    db=db,
                    student_id=student_id,
                    file_content=content,
                    filename=file_path.name,
                    overwrite_existing=overwrite,
                )
                if result.errors:
                    logger.warning("Resume parse errors for %s: %s", student_id, result.errors)
            finally:
                try:
                    await override_gen.aclose()
                except Exception:
                    pass
        else:
            async with AsyncSessionLocal() as db:
                content = file_path.read_bytes()
                result = await process_resume(
                    db=db,
                    student_id=student_id,
                    file_content=content,
                    filename=file_path.name,
                    overwrite_existing=overwrite,
                )
                if result.errors:
                    logger.warning("Resume parse errors for %s: %s", student_id, result.errors)
    except Exception as exc:
        logger.warning("Background resume pipeline error for student %s: %s", student_id, exc)


@router.post(
    "/upload",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload and parse resume",
)
async def upload_resume(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a PDF, DOCX, or TXT resume.
    The file is saved immediately; NLP parsing runs as a background task.
    Returns accepted (202) — check /status for completion.
    """
    # Validate type
    content_type = file.content_type or ""
    if content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type. Allowed: PDF, DOCX, TXT",
        )

    # Read & validate size
    content = await file.read()
    if len(content) > MAX_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large. Max {settings.MAX_RESUME_SIZE_MB} MB",
        )

    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty")

    # Only students have a resume; previously any role could write files to disk here
    student_result = await db.execute(select(Student).where(Student.id == current_user.id))
    student = student_result.scalar_one_or_none()
    if not student:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only students can upload a resume",
        )
    # Uploading triggers NLP analysis, so the student's consent setting must be honoured
    _require_resume_consent(student)

    ext = ALLOWED_TYPES[content_type]
    file_path = _get_upload_path(current_user.id, ext)

    # Remove a previous resume saved under a different extension so stale files don't linger
    for old_ext in set(ALLOWED_TYPES.values()) - {ext}:
        stale = file_path.with_suffix(old_ext)
        try:
            if stale.exists():
                stale.unlink()
        except OSError:
            pass

    # Save file
    file_path.write_bytes(content)

    # Update student.resume_url immediately
    student.resume_url = str(file_path)
    student.resume_parsed = False  # mark as pending
    await db.commit()

    # Kick off NLP in background
    background_tasks.add_task(
        _run_parse_pipeline,
        student_id=current_user.id,
        file_path=file_path,
        overwrite=True,
    )

    # Extract preview skills for interactive human review
    extracted_skills = []
    try:
        raw_text = await asyncio.to_thread(parse_resume, content, file.filename or f"resume{ext}")
        if raw_text and raw_text.strip():
            extraction_result = extract_skills_from_sections(raw_text)
            raw_skills = extraction_result.get("combined", [])
            if raw_skills:
                matched = await match_skills_to_db(raw_skills, db)
                seen_names = set()
                for raw, skill_obj, conf in matched:
                    name = skill_obj.name if skill_obj else raw.strip().title()
                    if not name or name.lower() in seen_names:
                        continue
                    seen_names.add(name.lower())
                    score = round(min(conf / 100.0, 1.0), 2) if conf > 1.0 else round(conf, 2)
                    if score == 0.0 and skill_obj is None:
                        score = 0.65
                    extracted_skills.append({
                        "name": name,
                        "confidence": score,
                        "raw": raw,
                    })
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning("Error extracting preview skills: %s", e)

    return {
        "message": "Resume uploaded. Review and confirm extracted skills.",
        "filename": file.filename,
        "size_bytes": len(content),
        "status": "processing",
        "extracted_skills": extracted_skills,
    }


@router.get("/status", summary="Check resume parse status")
async def get_resume_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return current student's resume URL and parse status."""
    result = await db.execute(select(Student).where(Student.id == current_user.id))
    student = result.scalar_one_or_none()
    if not student:
        raise HTTPException(status_code=404, detail="Student profile not found")

    # Fetch any extracted resume skills
    skills_q = await db.execute(
        select(StudentSkill, Skill)
        .join(Skill, StudentSkill.skill_id == Skill.id)
        .where(
            StudentSkill.student_id == student.id,
            StudentSkill.source.in_(["resume", "resume_verified"]),
        )
    )
    extracted_skills = []
    for ss, sk in skills_q.all():
        raw_text = ss.evidence_text or ""
        if raw_text.startswith("Extracted from resume: '") and raw_text.endswith("'"):
            raw_val = raw_text[len("Extracted from resume: '"):-1]
        else:
            raw_val = raw_text
        extracted_skills.append({
            "name": sk.name,
            "confidence": ss.confidence if ss.confidence is not None else 0.85,
            "raw": raw_val,
        })

    return {
        "resume_url": student.resume_url,
        "resume_parsed": student.resume_parsed,
        "consent_resume_analysis": student.consent_resume_analysis,
        "extracted_skills": extracted_skills,
    }


@router.post("/reparse", status_code=status.HTTP_202_ACCEPTED, summary="Re-run NLP on existing resume")
async def reparse_resume(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Trigger a fresh NLP parse on the student's already-uploaded resume."""
    result = await db.execute(select(Student).where(Student.id == current_user.id))
    student = result.scalar_one_or_none()

    if not student or not student.resume_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No resume uploaded yet",
        )
    _require_resume_consent(student)

    file_path = Path(student.resume_url)
    if not file_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume file not found on server. Please re-upload.",
        )

    student.resume_parsed = False
    await db.commit()

    background_tasks.add_task(
        _run_parse_pipeline,
        student_id=current_user.id,
        file_path=file_path,
        overwrite=True,
    )

    return MessageResponse(message="Re-parse started. Check /status for completion.")


@router.post(
    "/ats-score",
    response_model=AtsScoreResponse,
    summary="Compute ATS compatibility score and diagnostic breakdown",
)
async def compute_ats_score(
    payload: Optional[AtsScoreRequest] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Computes ATS match score (0-100%):
      - Keyword density and skill coverage: 50%
      - Section structural completeness: 25%
      - Action verb usage and quantifiable metrics: 25%
    Accepts resume_text, job_description, and/or drive_id.
    If resume_text is omitted, extracts text from student's active resume.
    """
    resume_text = payload.resume_text if payload else None
    job_description = payload.job_description if payload else None
    drive_id = payload.drive_id if payload else None
    target_skills: list[str] = []

    # If drive_id is provided, fetch drive details and associated job skills
    if drive_id:
        res = await db.execute(select(PlacementDrive).where(PlacementDrive.id == drive_id))
        drive = res.scalar_one_or_none()
        if drive:
            if not job_description and drive.description:
                job_description = drive.description
            from app.models.industry import Job, JobSkill
            job_res = await db.execute(
                select(Job)
                .where(Job.company_id == drive.company_id, Job.is_active == True)
                .options(selectinload(Job.job_skills).selectinload(JobSkill.skill))
            )
            seen_skills: set[str] = set()
            for job in job_res.scalars().all():
                for js in (job.job_skills or []):
                    if js.skill and js.skill.name and js.skill.name.lower() not in seen_skills:
                        seen_skills.add(js.skill.name.lower())
                        target_skills.append(js.skill.name)

    # If resume_text not provided, try to load uploaded resume
    if not resume_text:
        student_res = await db.execute(select(Student).where(Student.id == current_user.id))
        student = student_res.scalar_one_or_none()
        # Only analyse the stored resume file if the student consented (text they paste is fine)
        if student and student.resume_url and student.consent_resume_analysis:
            p = Path(student.resume_url)
            if p.exists():
                try:
                    raw_bytes = await asyncio.to_thread(p.read_bytes)
                    resume_text = await asyncio.to_thread(extract_text, raw_bytes, p.name)
                except Exception:
                    pass

    if not resume_text:
        # Fallback to checking student's profile telemetry
        student_res = await db.execute(
            select(Student)
            .where(Student.id == current_user.id)
            .options(
                selectinload(Student.projects),
                selectinload(Student.internships),
                selectinload(Student.skills).selectinload(StudentSkill.skill),
            )
        )
        student = student_res.scalar_one_or_none()
        if student:
            parts = [f"Name: {current_user.first_name} {current_user.last_name}"]
            if student.bio:
                parts.append(f"Summary\n{student.bio}")
            sk_names = [ss.skill.name for ss in student.skills if ss.skill]
            if sk_names:
                parts.append(f"Skills\n{', '.join(sk_names)}")
            if student.projects:
                proj_strs = [f"• {p.title}: {p.description or ''} (Tech: {', '.join(p.technologies or [])})" for p in student.projects]
                parts.append("Projects\n" + "\n".join(proj_strs))
            if student.internships:
                exp_strs = [f"• {exp.role} at {exp.company_name}: {exp.description or ''}" for exp in student.internships]
                parts.append("Experience\n" + "\n".join(exp_strs))
            if student.cgpa is not None:
                parts.append(f"Education\nB.Tech in Engineering with CGPA {float(student.cgpa):.2f}")
            else:
                parts.append("Education\nB.Tech in Engineering")
            resume_text = "\n\n".join(parts)

    if not resume_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No resume text provided and no uploaded resume found. Please provide resume_text or upload a resume first.",
        )

    analysis = await asyncio.to_thread(
        analyze_ats_score,
        resume_text=resume_text,
        target_job_description=job_description,
        target_skills=target_skills,
    )
    return AtsScoreResponse(**analysis)
