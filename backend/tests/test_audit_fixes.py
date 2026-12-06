"""
Regression tests for security, PostgreSQL compatibility, runtime crash,
API contract, and business logic flaws fixed during the full-codebase audit.
"""

import uuid
from datetime import date, datetime, timezone
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.assessment import AssessmentQuestionBank, AssessmentSession
from app.models.cohort import utcnow as cohort_utcnow
from app.models.industry import Company
from app.models.placement import PlacementDrive, Application
from app.models.portfolio import Project, Certification, Internship
from app.models.roadmap import Roadmap, RoadmapTask
from app.models.user import User, Student, Faculty
from app.services.accreditation_service import AccreditationService
from app.services.benchmarking_service import benchmarking_service
from app.services.migration_service import _match_column
from app.services.notification_service import NotificationService
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio


async def _create_user_and_student(
    db: AsyncSession,
    department_id: uuid.UUID,
    *,
    role: str = "student",
    cgpa: float = 8.0,
) -> tuple[User, Student | None]:
    uid = uuid.uuid4()
    user = User(
        id=uid,
        email=f"audit_{role}_{uid.hex[:8]}@ccip.edu",
        password_hash=hash_password("Pass123!"),
        role=role,
        first_name="Audit",
        last_name=role.title(),
        is_active=True,
    )
    db.add(user)
    await db.flush()
    student = None
    if role == "student":
        student = Student(
            id=uid,
            roll_number=f"AUD{uid.hex[:6].upper()}",
            department_id=department_id,
            current_semester=6,
            admission_year=2023,
            cgpa=cgpa,
            consent_profile_visible=True,
        )
        db.add(student)
    elif role in ("faculty", "hod"):
        db.add(Faculty(id=uid, department_id=department_id, is_hod=(role == "hod")))
    await db.commit()
    return user, student


# ─── Auth, Privilege Escalation & UUID Safety ─────────────────────────────────


async def test_register_blocks_admin_and_uninvited_staff(client: AsyncClient, seed_department):
    res_admin = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"bad_admin_{uuid.uuid4().hex[:6]}@ccip.edu",
            "password": "Password123!",
            "first_name": "Evil",
            "last_name": "Admin",
            "role": "admin",
        },
    )
    assert res_admin.status_code == 403

    res_tpo = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"bad_tpo_{uuid.uuid4().hex[:6]}@ccip.edu",
            "password": "Password123!",
            "first_name": "Fake",
            "last_name": "TPO",
            "role": "tpo",
            "invite_code": "WRONG-CODE",
        },
    )
    assert res_tpo.status_code == 403


async def test_malformed_uuid_subject_returns_401_not_500(client: AsyncClient):
    bad_token = create_access_token({"sub": "not-a-valid-uuid", "role": "student"})
    res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {bad_token}"},
    )
    assert res.status_code == 401


# ─── Security & IDOR Protections ──────────────────────────────────────────────


async def test_student_blocked_from_admin_system_and_exam_endpoints(
    client: AsyncClient,
    seed_student,
):
    student_user, _ = seed_student
    headers = auth_headers(student_user)

    res_gemini = await client.post(
        "/api/v1/system/gemini-key",
        json={"api_key": "fake-key-123"},
        headers=headers,
    )
    assert res_gemini.status_code == 403

    res_exams = await client.get("/api/v1/exam-uploads", headers=headers)
    assert res_exams.status_code == 403


async def test_idor_guards_timeline_matching_code_and_recruiter(
    client: AsyncClient,
    seed_student,
    seed_department,
    seed_tpo,
    db: AsyncSession,
):
    student1_user, _ = seed_student
    student2_user, _ = await _create_user_and_student(db, seed_department.id)
    recruiter_no_company, _ = await _create_user_and_student(
        db, seed_department.id, role="recruiter"
    )

    # Create company, drive, and application for student1
    comp = Company(name=f"AuditCorp-{uuid.uuid4().hex[:6]}", industry="Tech")
    db.add(comp)
    await db.flush()
    drive = PlacementDrive(
        company_id=comp.id,
        title="Audit SWE Drive",
        status="open",
        created_by=seed_tpo.id,
    )
    db.add(drive)
    await db.flush()
    app_row = Application(student_id=student1_user.id, drive_id=drive.id, status="selected")
    db.add(app_row)
    await db.commit()

    h2 = auth_headers(student2_user)
    assert (await client.get(f"/api/v1/tracker/timeline/{app_row.id}", headers=h2)).status_code == 403
    assert (await client.get(f"/api/v1/matching/students/{student1_user.id}/gap", headers=h2)).status_code == 403
    assert (await client.get(f"/api/v1/matching/students/{student1_user.id}/jobs", headers=h2)).status_code == 403

    # Recruiter without company_id cannot view drives/applicants or download offer letters
    hr = auth_headers(recruiter_no_company)
    assert (await client.get(f"/api/v1/recruiter/drives/{drive.id}/applicants", headers=hr)).status_code == 403
    assert (await client.get(f"/api/v1/offer-letters/{app_row.id}/download", headers=hr)).status_code == 403

    # RLS protects nested student endpoints against other students
    assert (await client.get(f"/api/v1/students/{student1_user.id}/skills", headers=h2)).status_code == 403

    # Code submission blocked for non-owner of assessment session
    sess = AssessmentSession(student_id=student1_user.id, topic="Python", difficulty="easy")
    db.add(sess)
    await db.commit()
    res_code = await client.post(
        f"/api/v1/assessments/{sess.id}/submit-code",
        json={"question_id": str(uuid.uuid4()), "code": "print(1)", "language": "python"},
        headers=h2,
    )
    assert res_code.status_code == 403


# ─── Runtime Crash, Schema & Naive Datetime Fixes ─────────────────────────────


async def test_company_reviews_insights_and_shared_vault_paginated_meta(
    client: AsyncClient,
    seed_student,
    seed_tpo,
):
    student_user, _ = seed_student
    h_stu = auth_headers(student_user)
    h_tpo = auth_headers(seed_tpo)

    # Non-anonymous review previously crashed with MissingGreenlet
    res_post = await client.post(
        "/api/v1/companies/reviews",
        json={
            "company_name": "ReviewTestCo",
            "role": "SWE",
            "overall_rating": 5,
            "pros": "Great engineering mentorship and tooling",
            "cons": "Fast pace during release cycles",
            "advice_to_juniors": "Focus on fundamentals and system design",
            "is_anonymous": False,
        },
        headers=h_stu,
    )
    assert res_post.status_code == 200
    body = res_post.json()
    assert body["student_name"] == f"{student_user.first_name} {student_user.last_name}"
    assert body["advice"] == "Focus on fundamentals and system design"
    assert body["advice_to_juniors"] == "Focus on fundamentals and system design"

    # PaginatedResponse previously crashed with ValidationError missing total_pages
    assert (await client.get("/api/v1/companies/reviews", headers=h_stu)).status_code == 200
    assert (await client.get("/api/v1/companies/insights", headers=h_stu)).status_code == 200
    assert (await client.get("/api/v1/vault/shared", headers=h_tpo)).status_code == 200


async def test_portfolio_mixed_dates_and_resume_ats_with_drive(
    client: AsyncClient,
    seed_department,
    db: AsyncSession,
):
    student_user, student = await _create_user_and_student(db, seed_department.id)

    # One project has start_date (date), another has None (created_at datetime fallback)
    db.add_all([
        Project(
            student_id=student.id,
            title="Dated Project",
            technologies=["Python", "FastAPI"],
            start_date=date(2025, 1, 10),
        ),
        Project(
            student_id=student.id,
            title="Undated Project",
            technologies=["React"],
            start_date=None,
        ),
        Certification(student_id=student.id, title="Cert With Date", issuer="Audit Org", issue_date=date(2025, 2, 1)),
        Certification(student_id=student.id, title="Cert Without Date", issuer="Audit Org", issue_date=None),
        Internship(student_id=student.id, company_name="A", role="Intern", start_date=date(2025, 3, 1)),
        Internship(student_id=student.id, company_name="B", role="Intern", start_date=None),
    ])
    comp = Company(name=f"ATSCo-{uuid.uuid4().hex[:6]}")
    db.add(comp)
    await db.flush()
    drive = PlacementDrive(company_id=comp.id, title="Backend Dev", description="Need Python and SQL", status="open")
    db.add(drive)
    await db.commit()

    # Portfolio should not fail comparing datetime vs date
    res_port = await client.get(f"/api/v1/portfolio/{student.id}")
    assert res_port.status_code == 200
    pdata = res_port.json()
    assert len(pdata["projects"]) >= 2
    assert "technologies" in pdata["projects"][0]

    # Resume ATS with drive_id previously raised AttributeError: PlacementDrive.required_skills
    res_ats = await client.post(
        "/api/v1/resume/ats-score",
        json={"resume_text": "Built Python and SQL backend microservices.", "drive_id": str(drive.id)},
        headers=auth_headers(student_user),
    )
    assert res_ats.status_code == 200


async def test_admin_settings_metrics_health_search_and_notifications(
    client: AsyncClient,
    seed_department,
    seed_student,
    db: AsyncSession,
):
    admin_user, _ = await _create_user_and_student(db, seed_department.id, role="admin")
    h_adm = auth_headers(admin_user)

    # Admin metrics & health contract
    res_m = await client.get("/api/v1/admin/metrics/summary", headers=h_adm)
    assert res_m.status_code == 200
    assert "error_rate_24h_percent" in res_m.json()

    res_h = await client.get("/api/v1/health")
    assert res_h.status_code == 200
    hjson = res_h.json()
    assert "db" in hjson and "connected" in hjson["db"]
    assert "uptime_seconds" in hjson

    # Persistent admin settings
    patch_res = await client.patch(
        "/api/v1/admin/settings",
        json={"academic_year": "2027-28", "cgpa_floor": 7.25},
        headers=h_adm,
    )
    assert patch_res.status_code == 200
    get_res = await client.get("/api/v1/admin/settings", headers=h_adm)
    assert get_res.status_code == 200
    assert get_res.json()["academic_year"] == "2027-28"
    assert get_res.json()["cgpa_floor"] == 7.25

    # Admin user search param works
    res_search = await client.get(
        f"/api/v1/admin/users?search={admin_user.email}",
        headers=h_adm,
    )
    assert res_search.status_code == 200
    assert len(res_search.json()["data"]) >= 1

    # Notifications endpoint includes meta.total_pages
    student_user, _ = seed_student
    res_notif = await client.get(
        "/api/v1/notifications?is_read=false&type=DRIVE_OPEN",
        headers=auth_headers(student_user),
    )
    assert res_notif.status_code == 200
    assert "total_pages" in res_notif.json()["meta"]


# ─── Business Logic & Naive UTC Regression Checks ─────────────────────────────


async def test_business_logic_fixes(
    client: AsyncClient,
    seed_student,
    seed_department,
    seed_tpo,
    db: AsyncSession,
):
    student_user, student = seed_student

    # 1. Cohort utcnow must be naive UTC
    assert cohort_utcnow().tzinfo is None

    # 2. Migration column matching prioritizes first_name/last_name over generic name
    assert _match_column("First Name") == "first_name"
    assert _match_column("Last Name") == "last_name"
    assert _match_column("Full Name") == "name"

    # 3. Curriculum remediation rate returns 0.0 (not 100.0) when 0 remedial tasks exist
    rem = await AccreditationService(db).compute_curriculum_remediation_rate()
    assert rem["remediation_enrolled"] == 0
    assert rem["rate_pct"] == 0.0

    # 4. TPO min_skill_score filters out 0-skill students
    zero_skill_user, zero_skill_student = await _create_user_and_student(
        db, seed_department.id, cgpa=9.1
    )
    res_q = await client.post(
        "/api/v1/tpo/cohorts/query",
        json={"min_skill_score": 50.0},
        headers=auth_headers(seed_tpo),
    )
    assert res_q.status_code == 200
    returned_ids = {s["id"] for s in res_q.json()["students"]}
    assert str(zero_skill_student.id) not in returned_ids

    # 5. Benchmark handles student without crashing on shifted cgpa index
    inst = await benchmarking_service.get_institutional_benchmark(db, zero_skill_student.id)
    assert inst["department_rank"] >= 1

    # 6. Quick quiz creates exactly <= 5 questions so 5/5 scores 100%
    q_topic = f"QuickTopic_{uuid.uuid4().hex[:6]}"
    for idx in range(7):
        db.add(
            AssessmentQuestionBank(
                topic=q_topic,
                difficulty="easy",
                question_type="mcq",
                question_text=f"Q{idx}?",
                options=["A", "B", "C", "D"],
                correct_answer="A",
                is_active=True,
            )
        )
    await db.commit()
    res_quiz = await client.post(
        "/api/v1/assessments/quiz/quick",
        json={"topic": q_topic, "difficulty": "easy"},
        headers=auth_headers(student_user),
    )
    assert res_quiz.status_code == 200
    quiz_data = res_quiz.json()
    assert len(quiz_data["questions"]) == 5

    answers = [{"question_id": q["id"], "selected_option": "A"} for q in quiz_data["questions"]]
    res_sub = await client.post(
        f"/api/v1/assessments/{quiz_data['id']}/submit",
        json={"answers": answers},
        headers=auth_headers(student_user),
    )
    assert res_sub.status_code == 200
    assert res_sub.json()["score"] == 100.0

    # 7. notify_eligible_students_new_drive uses company name and eligible_departments without AttributeError
    comp = Company(name="NotifCorp", industry="Cloud")
    db.add(comp)
    await db.flush()
    ndrive = PlacementDrive(
        company_id=comp.id,
        title="Cloud Intern",
        min_cgpa=7.0,
        eligible_departments=["CS"],
        status="open",
    )
    db.add(ndrive)
    await db.commit()
    ns = NotificationService(db, redis_client=None)
    sent_count = await ns.notify_eligible_students_new_drive(ndrive, db)
    assert sent_count >= 1


async def test_deep_submission_review_fixes(
    client: AsyncClient,
    seed_student,
    seed_department,
    seed_tpo,
    db: AsyncSession,
):
    from app.models.exam_upload import ExamUpload, ExamStudentResult
    from app.models.user import Department
    from app.services import analytics_service, exam_upload_service

    # 1. Monthly trends counts ALL selected applications across multiple months when PlacementOutcome is empty
    st1_u, st1 = await _create_user_and_student(db, seed_department.id, cgpa=8.5)
    st2_u, st2 = await _create_user_and_student(db, seed_department.id, cgpa=8.7)
    comp = Company(name=f"TrendCorp-{uuid.uuid4().hex[:6]}", industry="Tech")
    db.add(comp)
    await db.flush()
    drv = PlacementDrive(
        company_id=comp.id,
        title="Trend Drive",
        academic_year="2028-29",
        status="open",
        created_by=seed_tpo.id,
    )
    db.add(drv)
    await db.flush()
    db.add_all([
        Application(
            student_id=st1.id,
            drive_id=drv.id,
            status="selected",
            applied_at=datetime(2028, 1, 10, 10, 0, 0),
            offer_recorded_at=datetime(2028, 1, 20, 10, 0, 0),
        ),
        Application(
            student_id=st2.id,
            drive_id=drv.id,
            status="selected",
            applied_at=datetime(2028, 2, 10, 10, 0, 0),
            offer_recorded_at=datetime(2028, 2, 20, 10, 0, 0),
        ),
    ])
    await db.commit()

    trends = await analytics_service.get_monthly_trends(db, academic_year="2028-29")
    by_month = {row.month: row for row in trends}
    assert by_month["Jan"].offers == 1 and by_month["Jan"].placed == 1
    assert by_month["Feb"].offers == 1 and by_month["Feb"].placed == 1

    # 2. Student dashboard enforces strict case-insensitive department eligibility (DEMO cannot bypass dept filter)
    demo_dept = Department(code="DEMO", name="Demo Dept")
    db.add(demo_dept)
    await db.flush()
    demo_u, demo_st = await _create_user_and_student(db, demo_dept.id, cgpa=9.5)
    restricted_drive = PlacementDrive(
        company_id=comp.id,
        title="Only CS Lowercase Filter",
        min_cgpa=6.0,
        eligible_departments=["cs"],
        status="open",
        created_by=seed_tpo.id,
    )
    db.add(restricted_drive)
    await db.commit()

    dash_cs = await client.get("/api/v1/students/me/dashboard", headers=auth_headers(st1_u))
    assert dash_cs.status_code == 200
    assert dash_cs.json()["placement_eligibility"]["eligible_open_drives"] >= 1

    dash_demo = await client.get("/api/v1/students/me/dashboard", headers=auth_headers(demo_u))
    assert dash_demo.status_code == 200
    assert dash_demo.json()["placement_eligibility"]["eligible_open_drives"] < dash_cs.json()["placement_eligibility"]["eligible_open_drives"]

    # 3. Exam upload stats handles whitespace, negative numbers, and None row_data gracefully
    up = ExamUpload(
        id=uuid.uuid4(),
        title="Edge Exam",
        uploaded_by=seed_tpo.id,
        original_filename="edge.csv",
        file_type="csv",
        file_path="/tmp/edge.csv",
        column_headers=["roll_number", "Math", "Total"],
        rank_column="Total",
        status="completed",
    )
    db.add(up)
    await db.flush()
    db.add_all([
        ExamStudentResult(
            exam_upload_id=up.id,
            roll_number="R1",
            row_data={"roll_number": "R1", "Math": " 80.5 ", "Total": "80.5"},
        ),
        ExamStudentResult(
            exam_upload_id=up.id,
            roll_number="R2",
            row_data={"roll_number": "R2", "Math": "-5", "Total": "40"},
        ),
        ExamStudentResult(
            exam_upload_id=up.id,
            roll_number="R3",
            row_data=None,
        ),
    ])
    await db.commit()
    stats = await exam_upload_service.get_upload_stats(db, up.id)
    assert stats["subject_averages"]["Math"] == 37.75
    assert "distribution" in stats



async def test_recruiter_registration_requires_admin_approval(client: AsyncClient, db: AsyncSession):
    import os
    email = f"hr_{uuid.uuid4().hex[:6]}@corp.com"
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "first_name": "Hiring",
            "last_name": "Manager",
            "role": "recruiter",
            "invite_code": os.environ.get("RECRUITER_INVITE_CODE", "RECRUIT2024"),
        },
    )
    assert res.status_code == 201, res.text
    assert res.json()["is_active"] is False

    login = await client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"})
    assert login.status_code == 403
    assert "pending" in login.json()["detail"].lower()

    admin = User(
        id=uuid.uuid4(), email=f"admin_{uuid.uuid4().hex[:6]}@ccip.edu",
        password_hash=hash_password("AdminPass123!"), role="admin",
        first_name="Ad", last_name="Min", is_active=True,
    )
    comp = Company(name=f"ApproveCorp-{uuid.uuid4().hex[:6]}", industry="Tech")
    db.add_all([admin, comp])
    await db.commit()

    recruiter_id = res.json()["id"]
    # Plain activation without a company is refused
    act = await client.patch(
        f"/api/v1/admin/users/{recruiter_id}/status", params={"is_active": True}, headers=auth_headers(admin)
    )
    assert act.status_code == 400

    appr = await client.post(
        f"/api/v1/admin/users/{recruiter_id}/approve-recruiter",
        json={"company_id": str(comp.id)}, headers=auth_headers(admin),
    )
    assert appr.status_code == 200, appr.text

    login2 = await client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"})
    assert login2.status_code == 200
