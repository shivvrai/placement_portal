"""
Students API — profile, academic records, skills, consent.
Accessible by:
  - Students (own profile only)
  - TPO / Admin (all students)
"""

import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import joinedload

from app.core.database import get_db
from app.core.security import get_current_user, RoleChecker, get_current_student
from app.models.user import User
from app.models.placement import PlacementOutcome, Application, PlacementDrive
from app.models.skill import StudentSkill
from app.models.academic import AcademicRecord
from app.schemas.student import (
    StudentProfile, StudentSummary, StudentUpdateRequest,
    ConsentUpdateRequest, AcademicRecordResponse, AddStudentSkillRequest,
    ProjectCreate, ProjectUpdate, ProjectResponse,
    CertificationCreate, CertificationUpdate, CertificationResponse,
    WorkExperienceCreate, WorkExperienceUpdate, WorkExperienceResponse,
    InternshipCreate, InternshipUpdate, InternshipResponse,
    CareerGoalCreate, CareerGoalUpdate, CareerGoalResponse,
    BulkSkillConfirm,
    PublicProfileResponse,
)
from app.schemas.skill import StudentSkillResponse
from app.schemas.common import MessageResponse, PaginatedResponse, PaginationMeta
from app.services import student_service
from app.core.scoping import scoped_department_code, ensure_student_in_scope

router = APIRouter(prefix="/students", tags=["Students"])


_tpo_admin = RoleChecker(["tpo", "admin", "faculty", "hod"])
_student_or_tpo = RoleChecker(["student", "tpo", "faculty", "hod", "admin"])


def _build_profile(student) -> StudentProfile:
    """Merge Student + User ORM objects into a flat response."""
    return StudentProfile(
        id=student.id,
        roll_number=student.roll_number,
        first_name=student.user.first_name,
        last_name=student.user.last_name,
        email=student.user.email,
        phone=student.user.phone,
        department=student.department,
        current_semester=student.current_semester,
        admission_year=student.admission_year,
        cgpa=float(student.cgpa) if student.cgpa else None,
        github_url=student.github_url,
        portfolio_url=student.portfolio_url,
        linkedin_url=student.linkedin_url,
        bio=student.bio,
        resume_url=student.resume_url,
        resume_parsed=student.resume_parsed,
        consent_resume_analysis=student.consent_resume_analysis,
        consent_profile_visible=student.consent_profile_visible,
        created_at=student.created_at,
        updated_at=student.updated_at,
    )


@router.get("/me", response_model=StudentProfile, summary="Get my student profile")
async def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Authenticated student fetches their own profile."""
    student = await student_service.get_student_full(db, current_user.id)
    return _build_profile(student)


@router.get("/me/dashboard", summary="DB-derived student career & readiness summary")
async def get_my_dashboard(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return real database-derived KPIs for the student dashboard."""
    from sqlalchemy import or_
    from app.models.academic import Attendance
    from app.models.assessment import AssessmentSession
    from app.models.portfolio import Project, Certification, CareerGoal
    from app.models.prep_resources import PrepProgress
    from app.models.skill import Skill
    from app.models.system import SystemSetting

    student = await student_service.get_student_full(db, current_user.id)

    # 1. Profile completion (8 real criteria)
    skills_res = await db.execute(
        select(StudentSkill, Skill)
        .join(Skill, StudentSkill.skill_id == Skill.id)
        .where(StudentSkill.student_id == student.id)
        .order_by(StudentSkill.confidence.desc())
    )
    skill_pairs = skills_res.all()
    proj_cnt = (await db.execute(select(func.count(Project.id)).where(Project.student_id == student.id))).scalar_one() or 0
    cert_cnt = (await db.execute(select(func.count(Certification.id)).where(Certification.student_id == student.id))).scalar_one() or 0
    goal_cnt = (await db.execute(select(func.count(CareerGoal.id)).where(CareerGoal.student_id == student.id))).scalar_one() or 0

    checks = [
        ("Bio added", bool(student.bio and student.bio.strip())),
        ("GitHub / LinkedIn / Portfolio linked", bool(student.github_url or student.linkedin_url or student.portfolio_url)),
        ("CGPA recorded", student.cgpa is not None),
        ("Resume uploaded", bool(student.resume_url)),
        ("Resume parsed", bool(student.resume_parsed)),
        ("At least 3 skills", len(skill_pairs) >= 3),
        ("At least 1 project", proj_cnt >= 1),
        ("Certification or career goal added", (cert_cnt + goal_cnt) >= 1),
    ]
    completed_checks = sum(1 for _, ok in checks if ok)
    profile_completion_pct = round((completed_checks / len(checks)) * 100)
    missing_items = [label for label, ok in checks if not ok]

    # 2. Academic performance
    acad_rows = (await db.execute(
        select(AcademicRecord.marks, AcademicRecord.max_marks).where(AcademicRecord.student_id == student.id)
    )).all()
    pcts = [
        (float(m) / float(mx)) * 100.0
        for m, mx in acad_rows
        if m is not None and mx is not None and float(mx) > 0
    ]
    avg_marks_pct = round(sum(pcts) / len(pcts), 1) if pcts else None

    att_rows = (await db.execute(
        select(func.sum(Attendance.attended), func.sum(Attendance.total_classes))
        .where(Attendance.student_id == student.id)
    )).one()
    att_pct = (
        round((float(att_rows[0]) / float(att_rows[1])) * 100.0, 1)
        if att_rows[0] is not None and att_rows[1] and float(att_rows[1]) > 0
        else None
    )

    # 3. Skills overview
    verified_skills = sum(1 for ss, _ in skill_pairs if ss.is_verified)
    avg_conf_pct = (
        round(sum(float(ss.confidence) * 100 for ss, _ in skill_pairs) / len(skill_pairs), 1)
        if skill_pairs
        else 0.0
    )

    # 4. Assessment performance
    sess_rows = (await db.execute(
        select(AssessmentSession)
        .where(AssessmentSession.student_id == student.id)
        .order_by(AssessmentSession.started_at.desc())
    )).scalars().all()
    completed_sess = [s for s in sess_rows if s.status == "completed" and s.score is not None]
    scores = [float(s.score) for s in completed_sess]
    topic_scores: dict[str, list[float]] = {}
    for s in completed_sess:
        topic_scores.setdefault(s.topic, []).append(float(s.score))
    weak_topics = [
        {"topic": t, "avg_score": round(sum(vals) / len(vals), 1)}
        for t, vals in topic_scores.items()
        if (sum(vals) / len(vals)) < 70.0
    ]
    weak_topics.sort(key=lambda x: x["avg_score"])

    # 5. Placement eligibility across open/upcoming drives
    sys_row = await db.get(SystemSetting, 1)
    cgpa_floor = 6.0
    if sys_row and isinstance(sys_row.config, dict) and sys_row.config.get("cgpa_floor") is not None:
        try:
            cgpa_floor = float(sys_row.config["cgpa_floor"])
        except (TypeError, ValueError):
            pass

    student_cgpa = float(student.cgpa) if student.cgpa is not None else 0.0
    dept_code = student.department.code if student.department else ""
    open_drives = (await db.execute(
        select(PlacementDrive).where(PlacementDrive.status.in_(["open", "upcoming", "in_progress"]))
    )).scalars().all()
    eligible_drives = 0
    for d in open_drives:
        cg_ok = (d.min_cgpa is None) or (student_cgpa >= float(d.min_cgpa))
        depts = {str(x).strip().upper() for x in (d.eligible_departments or []) if x}
        dept_ok = (not depts) or (dept_code.upper() in depts)
        if cg_ok and dept_ok:
            eligible_drives += 1

    # 6. Application status & offers
    apps = (await db.execute(
        select(Application).where(Application.student_id == student.id)
    )).scalars().all()
    by_status: dict[str, int] = {}
    offer_ctcs: list[float] = []
    for a in apps:
        by_status[a.status] = by_status.get(a.status, 0) + 1
        if a.status == "selected" and a.offer_ctc_lpa is not None:
            offer_ctcs.append(float(a.offer_ctc_lpa))

    # 7. Prep progress & recommended prep areas
    prep_rows = (await db.execute(
        select(PrepProgress.status, func.count(PrepProgress.id))
        .where(PrepProgress.student_id == student.id)
        .group_by(PrepProgress.status)
    )).all()
    prep_summary = {str(st): int(cnt) for st, cnt in prep_rows}
    low_skills = [
        {"area": sk.name, "reason": f"Confidence {round(float(ss.confidence) * 100)}% — boost via Practice & Quiz"}
        for ss, sk in sorted(skill_pairs, key=lambda x: float(x[0].confidence))[:3]
        if float(ss.confidence) < 0.75
    ]
    recommended_prep = [
        {"area": wt["topic"], "reason": f"Assessment avg {wt['avg_score']}% — review & retake"}
        for wt in weak_topics[:3]
    ] + low_skills

    return {
        "profile_completion": {
            "percentage": profile_completion_pct,
            "completed_checks": completed_checks,
            "total_checks": len(checks),
            "missing": missing_items,
        },
        "academic_performance": {
            "cgpa": float(student.cgpa) if student.cgpa is not None else None,
            "current_semester": student.current_semester,
            "department_code": dept_code,
            "department_name": student.department.name if student.department else None,
            "avg_marks_pct": avg_marks_pct,
            "attendance_pct": att_pct,
            "records_count": len(acad_rows),
        },
        "skills_overview": {
            "total_skills": len(skill_pairs),
            "verified_skills": verified_skills,
            "avg_confidence_pct": avg_conf_pct,
            "top_skills": [
                {
                    "name": sk.name,
                    "confidence": round(float(ss.confidence) * 100, 1),
                    "verified": bool(ss.is_verified),
                    "proficiency": ss.proficiency_level,
                }
                for ss, sk in skill_pairs[:8]
            ],
        },
        "assessment_performance": {
            "total_attempts": len(sess_rows),
            "completed_attempts": len(completed_sess),
            "avg_score": round(sum(scores) / len(scores), 1) if scores else 0.0,
            "best_score": round(max(scores), 1) if scores else 0.0,
            "weak_topics": weak_topics,
            "recent_sessions": [
                {
                    "id": str(s.id),
                    "topic": s.topic,
                    "difficulty": s.difficulty,
                    "score": round(float(s.score or 0), 1),
                    "completed_at": s.completed_at.isoformat() if s.completed_at else None,
                }
                for s in completed_sess[:5]
            ],
        },
        "placement_eligibility": {
            "is_cgpa_eligible": student_cgpa >= cgpa_floor,
            "cgpa_floor": cgpa_floor,
            "eligible_open_drives": eligible_drives,
            "total_open_drives": len(open_drives),
        },
        "application_summary": {
            "total": len(apps),
            "by_status": by_status,
            "offers_count": by_status.get("selected", 0),
            "highest_offer_ctc": max(offer_ctcs) if offer_ctcs else None,
        },
        "recommended_prep": {
            "prep_progress": prep_summary,
            "items": recommended_prep[:5],
        },
    }


@router.patch("/me", response_model=StudentProfile, summary="Update my profile")
async def update_my_profile(
    data: StudentUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    student = await student_service.get_student_full(db, current_user.id)
    student = await student_service.update_student_profile(db, student, data)
    return _build_profile(student)


@router.patch("/me/consent", response_model=MessageResponse, summary="Update data consent")
async def update_consent(
    data: ConsentUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    student = await student_service.get_student_by_user_id(db, current_user.id)
    await student_service.update_consent(db, student, data)
    return MessageResponse(message="Consent preferences updated")


@router.get("/me/academic-records", response_model=list[AcademicRecordResponse])
async def get_my_academic_records(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    records = await student_service.get_academic_records(db, current_user.id)
    return records


@router.get("/me/skills", response_model=list[StudentSkillResponse])
async def get_my_skills(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    skills = await student_service.get_student_skills(db, current_user.id)
    return skills


@router.post("/me/skills", response_model=StudentSkillResponse, summary="Add a skill to my profile")
async def add_my_skill(
    data: AddStudentSkillRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Add or update a manual skill on the student's profile."""
    return await student_service.add_student_skill(db, current_user.id, data)


@router.delete("/me/skills/{skill_id}", response_model=MessageResponse, summary="Remove a skill from my profile")
async def delete_my_skill(
    skill_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Remove a skill from the student's profile."""
    await student_service.delete_student_skill(db, current_user.id, skill_id)
    return MessageResponse(message="Skill removed successfully")


# ─── Projects ─────────────────────────────────────────────────────────────────

@router.get("/me/projects", response_model=list[ProjectResponse], summary="Get my projects")
async def get_my_projects(
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Returns all projects for the current student, sorted by start_date DESC."""
    return await student_service.get_student_projects(db, current_user.id)


@router.post("/me/projects", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED, summary="Add a project")
async def add_project(
    data: ProjectCreate,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Creates a new project entry for the current student."""
    return await student_service.create_student_project(db, current_user.id, data)


@router.patch("/me/projects/{project_id}", response_model=ProjectResponse, summary="Update a project")
async def update_project(
    project_id: uuid.UUID,
    data: ProjectUpdate,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Updates project details and toggles featured flag."""
    return await student_service.update_student_project(db, current_user.id, project_id, data)


@router.delete("/me/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a project")
async def delete_project(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Deletes a project. Returns 403 if project doesn't belong to current student."""
    await student_service.delete_student_project(db, current_user.id, project_id)
    return None


# ─── Certifications ───────────────────────────────────────────────────────────

@router.get("/me/certifications", response_model=list[CertificationResponse], summary="Get my certifications")
async def get_my_certifications(
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Returns all certifications for the current student, sorted by issue_date DESC."""
    return await student_service.get_student_certifications(db, current_user.id)


@router.post("/me/certifications", response_model=CertificationResponse, status_code=status.HTTP_201_CREATED, summary="Add a certification")
async def add_certification(
    data: CertificationCreate,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Creates a new certification entry for the current student."""
    return await student_service.create_student_certification(db, current_user.id, data)


@router.patch("/me/certifications/{cert_id}", response_model=CertificationResponse, summary="Update a certification")
async def update_certification(
    cert_id: uuid.UUID,
    data: CertificationUpdate,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Updates a certification entry for the current student."""
    return await student_service.update_student_certification(db, current_user.id, cert_id, data)


@router.delete("/me/certifications/{cert_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a certification")
async def delete_certification(
    cert_id: uuid.UUID,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Deletes a certification. Returns 403 if certification doesn't belong to current student."""
    await student_service.delete_student_certification(db, current_user.id, cert_id)
    return None


# ─── Work Experience / Internships ────────────────────────────────────────────

@router.get("/me/experience", response_model=list[WorkExperienceResponse], summary="Get my work experience")
async def get_my_experience(
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Returns all work experience/internships for the current student, sorted by start_date DESC."""
    return await student_service.get_student_experience(db, current_user.id)


@router.post("/me/experience", response_model=WorkExperienceResponse, status_code=status.HTTP_201_CREATED, summary="Add work experience")
async def add_experience(
    data: WorkExperienceCreate,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Creates a new work experience entry for the current student."""
    return await student_service.create_student_experience(db, current_user.id, data)


@router.patch("/me/experience/{exp_id}", response_model=WorkExperienceResponse, summary="Update work experience")
async def update_experience(
    exp_id: uuid.UUID,
    data: WorkExperienceUpdate,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Updates a work experience entry for the current student."""
    return await student_service.update_student_experience(db, current_user.id, exp_id, data)


@router.delete("/me/experience/{exp_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete work experience")
async def delete_experience(
    exp_id: uuid.UUID,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Deletes a work experience entry. Returns 403 if work experience doesn't belong to current student."""
    await student_service.delete_student_experience(db, current_user.id, exp_id)
    return None


# Direct /internships aliases for task compliance
@router.get("/me/internships", response_model=list[InternshipResponse], summary="Get my internships")
async def get_my_internships(
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    return await student_service.get_student_experience(db, current_user.id)


@router.post("/me/internships", response_model=InternshipResponse, status_code=status.HTTP_201_CREATED, summary="Add internship")
async def add_internship(
    data: InternshipCreate,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    return await student_service.create_student_experience(db, current_user.id, data)


@router.patch("/me/internships/{internship_id}", response_model=InternshipResponse, summary="Update internship")
async def update_internship(
    internship_id: uuid.UUID,
    data: InternshipUpdate,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    return await student_service.update_student_experience(db, current_user.id, internship_id, data)


@router.delete("/me/internships/{internship_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete internship")
async def delete_internship(
    internship_id: uuid.UUID,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    await student_service.delete_student_experience(db, current_user.id, internship_id)
    return None


# ─── Career Goals ──────────────────────────────────────────────────────────────

@router.get("/me/career-goals", response_model=list[CareerGoalResponse], summary="Get career goals")
async def get_my_career_goals(
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Fetch career preferences and goals for student."""
    return await student_service.get_student_career_goals(db, current_user.id)


@router.patch("/me/career-goals", response_model=CareerGoalResponse, summary="Update career goals")
async def update_my_career_goals(
    data: CareerGoalUpdate,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Update target roles, preferred locations, and expected CTC range."""
    return await student_service.upsert_student_career_goal(db, current_user.id, data)


@router.post("/me/career-goals", response_model=CareerGoalResponse, status_code=status.HTTP_201_CREATED, summary="Create career goal")
async def create_my_career_goal(
    data: CareerGoalCreate,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Create or set career target role and preferences."""
    return await student_service.upsert_student_career_goal(db, current_user.id, data)


# ─── Bulk Skill Confirmation ───────────────────────────────────────────────────

@router.post("/me/skills/bulk", response_model=list[StudentSkillResponse], summary="Bulk confirm skills")
async def bulk_confirm_skills(
    data: BulkSkillConfirm,
    current_user: User = Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """
    Creates StudentSkill rows for all confirmed skills.
    For each skill name: find or create Skill record, then upsert StudentSkill.
    Sets source='resume_verified' and is_verified=True on each skill.
    """
    return await student_service.bulk_confirm_skills(db, current_user.id, data)


# ─── Public Recruiter Profile (No Auth Required) ──────────────────────────────

@router.get("/{student_id}/public-profile", response_model=PublicProfileResponse, summary="Get public recruiter portfolio")
async def get_public_profile(
    student_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """
    Returns a safe subset of student data for public recruiter view.
    MUST NOT include: email, phone, address, academic records, attendance.
    MUST include: name, branch, department, graduation_year,
                  verified skills (source='resume_verified' only),
                  projects, certifications, work_experience,
                  CGPA (only if student.consent_profile_visible = True).
    Returns 404 if student does not exist, 403 if student has disabled public profile.
    """
    return await student_service.get_public_profile(db, student_id)




# ─── TPO / Admin endpoints ────────────────────────────────────────────────────

@router.get("", response_model=PaginatedResponse, summary="List all students (TPO/Admin)")
async def list_students(
    department_code: Optional[str] = Query(None, description="Filter by dept code e.g. CS"),
    min_cgpa: Optional[float] = Query(None, ge=0, le=10),
    semester: Optional[int] = Query(None, ge=1, le=10),
    status: Optional[str] = Query(None, description="Filter by placement status"),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    current_user: User = Depends(_tpo_admin),
    db: AsyncSession = Depends(get_db),
):
    if not isinstance(department_code, str):
        department_code = None
    if not isinstance(min_cgpa, (int, float)):
        min_cgpa = None
    if not isinstance(semester, int):
        semester = None
    if not isinstance(status, str):
        status = None

    # Faculty/HOD only see their own department's students
    department_code = await scoped_department_code(db, current_user, department_code)

    need_status_filter = bool(status and status != "All")
    fetch_page = 1 if need_status_filter else page
    fetch_per_page = 10000 if need_status_filter else per_page

    students, total = await student_service.list_students(
        db, department_code=department_code,
        min_cgpa=min_cgpa, semester=semester,
        page=fetch_page, per_page=fetch_per_page,
    )
    data = []
    for s in students:
        # Placement status & details
        company = None
        pkg = None
        placement_status = "unregistered"

        # Check placement outcome first
        outcome_res = await db.execute(
            select(PlacementOutcome)
            .where(PlacementOutcome.student_id == s.id)
            .limit(1)
        )
        outcome = outcome_res.scalar_one_or_none()
        if outcome:
            placement_status = "selected"
            company = outcome.company_name
            pkg = float(outcome.salary_ctc) if outcome.salary_ctc else None
        else:
            app_res = await db.execute(
                select(Application)
                .options(joinedload(Application.drive).joinedload(PlacementDrive.company))
                .where(Application.student_id == s.id)
                .order_by(Application.applied_at.desc())
                .limit(1)
            )
            latest_app = app_res.scalar_one_or_none()
            if latest_app:
                placement_status = latest_app.status
                if latest_app.drive and latest_app.drive.company:
                    company = latest_app.drive.company.name
                    pkg = float(latest_app.drive.salary_ctc) if latest_app.drive.salary_ctc else None
                elif latest_app.drive:
                    company = latest_app.drive.title
                    pkg = float(latest_app.drive.salary_ctc) if latest_app.drive.salary_ctc else None

        # Backlogs
        backlogs_cnt = (await db.execute(
            select(func.count(AcademicRecord.id))
            .where(AcademicRecord.student_id == s.id, AcademicRecord.status == "failed")
        )).scalar_one() or 0

        # Skill score
        skills_cnt = (await db.execute(
            select(func.count(StudentSkill.id)).where(StudentSkill.student_id == s.id)
        )).scalar_one() or 0
        cgpa_val = float(s.cgpa) if s.cgpa else 7.5
        skill_score = min(98, max(50, int(skills_cnt * 6 + cgpa_val * 4 + 20)))

        # Year
        year = (s.current_semester + 1) // 2 if s.current_semester else 4

        # Filter by status BEFORE paginating so total and page slices remain accurate
        if need_status_filter and placement_status != status:
            continue

        data.append(
            StudentSummary(
                id=s.id,
                roll_number=s.roll_number,
                first_name=s.user.first_name,
                last_name=s.user.last_name,
                email=s.user.email,
                department_code=s.department.code,
                department_name=s.department.name,
                current_semester=s.current_semester,
                cgpa=float(s.cgpa) if s.cgpa else None,
                resume_parsed=s.resume_parsed,
                placement_status=placement_status,
                company=company,
                package=pkg,
                skill_score=skill_score,
                backlogs=backlogs_cnt,
                year=year,
            )
        )

    if need_status_filter:
        total = len(data)
        start = (page - 1) * per_page
        data = data[start:start + per_page]

    total_pages = max(1, (total + per_page - 1) // per_page)
    return PaginatedResponse(
        data=data,
        meta=PaginationMeta(page=page, per_page=per_page, total=total, total_pages=total_pages),
    )



@router.get("/{student_id}", response_model=StudentProfile, summary="Get student by ID (TPO or self)")
async def get_student(
    student_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in ("tpo", "admin", "faculty", "hod") and current_user.id != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    if current_user.id != student_id:
        await ensure_student_in_scope(db, current_user, student_id)
    student = await student_service.get_student_full(db, student_id)
    return _build_profile(student)


@router.patch("/{student_id}", response_model=StudentProfile, summary="Update student profile (TPO or self)")
async def update_student(
    student_id: uuid.UUID,
    data: StudentUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in ("tpo", "admin") and current_user.id != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    student = await student_service.get_student_full(db, student_id)
    student = await student_service.update_student_profile(db, student, data)
    return _build_profile(student)


@router.patch("/{student_id}/consent", response_model=MessageResponse, summary="Update student consent (TPO or self)")
async def update_student_consent(
    student_id: uuid.UUID,
    data: ConsentUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in ("tpo", "admin") and current_user.id != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    student = await student_service.get_student_by_user_id(db, student_id)
    await student_service.update_consent(db, student, data)
    return MessageResponse(message="Consent preferences updated")


@router.get("/{student_id}/skills", response_model=list[StudentSkillResponse], summary="Get student skills (TPO or self)")
async def get_student_skills(
    student_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in ("tpo", "admin", "faculty", "hod") and current_user.id != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    if current_user.id != student_id:
        await ensure_student_in_scope(db, current_user, student_id)
    return await student_service.get_student_skills(db, student_id)


class VerificationUpdate(BaseModel):
    is_verified: bool = True


@router.patch(
    "/{student_id}/certifications/{cert_id}/verify",
    response_model=CertificationResponse,
    summary="Verify a student's certification (TPO/Admin)",
)
async def verify_student_certification(
    student_id: uuid.UUID,
    cert_id: uuid.UUID,
    data: VerificationUpdate,
    current_user: User = Depends(RoleChecker(["tpo", "admin"])),
    db: AsyncSession = Depends(get_db),
):
    return await student_service.set_certification_verified(db, student_id, cert_id, data.is_verified)


@router.patch(
    "/{student_id}/experience/{exp_id}/verify",
    response_model=WorkExperienceResponse,
    summary="Verify a student's internship / work experience (TPO/Admin)",
)
async def verify_student_experience(
    student_id: uuid.UUID,
    exp_id: uuid.UUID,
    data: VerificationUpdate,
    current_user: User = Depends(RoleChecker(["tpo", "admin"])),
    db: AsyncSession = Depends(get_db),
):
    return await student_service.set_experience_verified(db, student_id, exp_id, data.is_verified)


@router.get("/{student_id}/certifications", response_model=list[CertificationResponse], summary="Student certifications (TPO/Admin or self)")
async def get_student_certifications_by_id(
    student_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in ("tpo", "admin") and current_user.id != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return await student_service.get_student_certifications(db, student_id)


@router.get("/{student_id}/experience", response_model=list[WorkExperienceResponse], summary="Student work experience (TPO/Admin or self)")
async def get_student_experience_by_id(
    student_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in ("tpo", "admin") and current_user.id != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return await student_service.get_student_experience(db, student_id)


@router.get("/{student_id}/academic-records", response_model=list[AcademicRecordResponse], summary="Get student academic records (TPO or self)")
async def get_student_academic_records(
    student_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in ("tpo", "admin", "faculty", "hod") and current_user.id != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    if current_user.id != student_id:
        await ensure_student_in_scope(db, current_user, student_id)
    return await student_service.get_academic_records(db, student_id)

