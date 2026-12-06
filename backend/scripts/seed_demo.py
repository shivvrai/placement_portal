"""
CCIP Phase 3 — Idempotent Synthetic Demo Data Seeder
====================================================
Populates local SQLite `ccip_dev.db` with consistent, realistic synthetic data
for a complete Campus Career & Curriculum Intelligence Platform demonstration.

Safety Guarantees:
- Refuses to run against non-SQLite / production databases.
- Never truncates tables, deletes existing users, or overwrites existing records.
- Uses deterministic UUIDv5 IDs, per-entity deterministic RNG seeds, and
  natural-key checks so repeated runs are strictly idempotent (+0 rows on re-run).

Run from `backend/`:
    python -m scripts.seed_demo
"""

from __future__ import annotations

import asyncio
import os
import random
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import select, func
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, Base, engine
from app.core.security import hash_password

# Register all ORM models
import app.models  # noqa: F401
from app.models.user import User, Student, Department, Faculty
from app.models.academic import Semester, Subject, AcademicRecord, Attendance
from app.models.skill import Skill, StudentSkill, CurriculumSkill
from app.models.portfolio import Project, Certification, Internship, CareerGoal
from app.models.industry import Company, Job, JobSkill, IndustrySkillTrend
from app.models.placement import PlacementDrive, Application, InterviewStage, PlacementOutcome
from app.models.roadmap import Resource, Roadmap, RoadmapTask
from app.models.assessment import AssessmentQuestionBank, AssessmentSession, AssessmentSessionQuestion
from app.models.company_reviews import CompanyReview, CompanyInsight
from app.models.prep_resources import PrepResource, PrepCollection, PrepProgress
from app.models.alumni import AlumniProfile, MentorshipConnection, MentorshipSession
from app.models.application_timeline import ApplicationTimelineEvent
from app.models.document_vault import StudentDocument
from app.models.exam_upload import ExamUpload, ExamStudentResult
from app.models.experiences import InterviewExperience
from app.models.announcements import DriveAnnouncement
from app.models.cohort import StudentCohort
from app.models.feedback import FeedbackSurvey, SurveyQuestion, SurveyResponse
from app.models.notification import Notification
from app.models.system import AuditLog

DEMO_NS = uuid.UUID("7a4f0a2c-5c3e-4d1f-9a2e-6d8c3e1b9a01")
DEMO_TAG = "synthetic_demo_v3"


def demo_id(key: str) -> uuid.UUID:
    return uuid.uuid5(DEMO_NS, f"{DEMO_TAG}:{key}")


def det_rng(key: str) -> random.Random:
    return random.Random(f"{DEMO_TAG}:{key}")


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ─── Static Synthetic Catalogs ────────────────────────────────────────────────

DEPARTMENTS = [
    ("CS", "Computer Science & Engineering"),
    ("IT", "Information Technology"),
    ("ECE", "Electronics & Communication Engineering"),
    ("AIDS", "Artificial Intelligence & Data Science"),
    ("ME", "Mechanical Engineering"),
    ("EEE", "Electrical & Electronics Engineering"),
]

DEPT_STUDENT_COUNTS = [
    ("CS", 100),
    ("IT", 75),
    ("ECE", 65),
    ("AIDS", 50),
    ("ME", 40),
    ("EEE", 30),
]  # Total = 360 synthetic students

FIRST_NAMES = [
    "Priya", "Aarav", "Sneha", "Rohan", "Divya", "Arjun", "Kavya", "Aditya",
    "Pooja", "Karan", "Shreya", "Vishal", "Ananya", "Siddharth", "Neha", "Pranav",
    "Meera", "Varun", "Ishita", "Rahul", "Riya", "Amit", "Swati", "Deepak",
    "Komal", "Nisha", "Sahil", "Tanya", "Manish", "Aisha", "Vikram", "Ritika",
    "Gaurav", "Pallavi", "Nikhil", "Supriya", "Harshit", "Simran", "Megha", "Tushar",
    "Anjali", "Abhinav", "Nandini", "Akash", "Dev", "Tanvi", "Aditi", "Karthik",
    "Vivek", "Isha", "Chirag", "Sonal", "Yash", "Sakshi", "Anjula", "Sachin",
]

LAST_NAMES = [
    "Agarwal", "Sharma", "Reddy", "Nair", "Iyer", "Menon", "Verma", "Gupta",
    "Joshi", "Das", "Kumar", "Singh", "Patil", "Kapoor", "Rao", "Desai",
    "Choudhury", "Bose", "Kulkarni", "Patel", "Tiwari", "Mishra", "Pandey", "Yadav",
    "Pillai", "Mehta", "Saxena", "Dubey", "Khan", "Rathore", "Soni", "Thakur",
    "Jain", "Banerjee", "Ghosh", "Kaur", "Chawla", "Naik", "Garg", "Negi",
    "Srivastava", "Bhatt", "Tripathi", "Hegde", "Rawat", "Nambiar", "Malhotra", "Shetty",
]

SKILLS_CATALOG = [
    ("Python", "language", "Backend & AI"),
    ("Java", "language", "Enterprise Backend"),
    ("JavaScript", "language", "Web Frontend"),
    ("TypeScript", "language", "Web Frontend"),
    ("C++", "language", "Systems & DSA"),
    ("SQL", "language", "Databases"),
    ("Go", "language", "Cloud Backend"),
    ("C#", "language", "Enterprise Backend"),
    ("Kotlin", "language", "Mobile"),
    ("R", "language", "Analytics"),
    ("React", "framework", "Web Frontend"),
    ("Node.js", "framework", "Web Backend"),
    ("FastAPI", "framework", "Web Backend"),
    ("Django", "framework", "Web Backend"),
    ("Spring Boot", "framework", "Web Backend"),
    ("Next.js", "framework", "Web Frontend"),
    ("Angular", "framework", "Web Frontend"),
    ("Express.js", "framework", "Web Backend"),
    ("Flutter", "framework", "Mobile"),
    ("Docker", "tool", "DevOps"),
    ("Kubernetes", "tool", "DevOps"),
    ("Git", "tool", "Engineering"),
    ("Linux", "tool", "Systems"),
    ("Jenkins", "tool", "DevOps"),
    ("Tableau", "tool", "BI & Analytics"),
    ("Power BI", "tool", "BI & Analytics"),
    ("Apache Spark", "tool", "Data Engineering"),
    ("Apache Kafka", "tool", "Data Engineering"),
    ("Postman", "tool", "API Testing"),
    ("AWS", "cloud", "Cloud Infrastructure"),
    ("Azure", "cloud", "Cloud Infrastructure"),
    ("GCP", "cloud", "Cloud Infrastructure"),
    ("Terraform", "platform", "Cloud Infrastructure"),
    ("PostgreSQL", "database", "Databases"),
    ("MongoDB", "database", "Databases"),
    ("Redis", "database", "Databases"),
    ("MySQL", "database", "Databases"),
    ("Machine Learning", "concept", "AI / ML"),
    ("Deep Learning", "concept", "AI / ML"),
    ("NLP", "concept", "AI / ML"),
    ("Computer Vision", "concept", "AI / ML"),
    ("Data Structures", "concept", "CS Core"),
    ("Algorithms", "concept", "CS Core"),
    ("System Design", "concept", "Architecture"),
    ("OOP", "concept", "CS Core"),
    ("DBMS", "concept", "CS Core"),
    ("Operating Systems", "concept", "CS Core"),
    ("Computer Networks", "concept", "CS Core"),
    ("Microservices", "concept", "Architecture"),
    ("REST API", "concept", "Web Backend"),
    ("Data Analysis", "concept", "Analytics"),
    ("Statistics", "concept", "Analytics"),
    ("Embedded Systems", "domain_knowledge", "Hardware"),
    ("VLSI Design", "domain_knowledge", "Hardware"),
    ("CAD / SolidWorks", "domain_knowledge", "Mechanical"),
    ("MATLAB", "tool", "Engineering Simulation"),
    ("Power Systems", "domain_knowledge", "Electrical"),
    ("TensorFlow", "library", "AI / ML"),
    ("PyTorch", "library", "AI / ML"),
    ("scikit-learn", "library", "AI / ML"),
    ("pandas", "library", "Analytics"),
    ("CI/CD", "methodology", "DevOps"),
    ("Agile", "methodology", "Delivery"),
    ("Communication", "soft_skill", "Soft Skills"),
    ("Problem Solving", "soft_skill", "Soft Skills"),
    ("Leadership", "soft_skill", "Soft Skills"),
]

COMPANIES_CATALOG = [
    ("Google India", "google.com", "Technology", "Bangalore", "10000+", 28.0, 44.0, ["CS", "IT", "AIDS"], 8.0),
    ("Microsoft India", "microsoft.com", "Technology", "Hyderabad", "10000+", 26.0, 42.0, ["CS", "IT", "AIDS"], 7.8),
    ("Amazon India", "amazon.in", "E-Commerce", "Bangalore", "10000+", 22.0, 36.0, ["CS", "IT", "ECE"], 7.5),
    ("Atlassian Labs", "atlassian.com", "Technology", "Bangalore", "5000+", 25.0, 38.0, ["CS", "IT"], 8.0),
    ("Adobe Systems", "adobe.com", "Technology", "Noida", "5000+", 20.0, 32.0, ["CS", "IT", "AIDS"], 7.5),
    ("Goldman Sachs", "goldmansachs.com", "Finance", "Bangalore", "10000+", 20.0, 30.0, ["CS", "IT", "ECE", "AIDS"], 7.8),
    ("JPMorgan Chase", "jpmorganchase.com", "Finance", "Mumbai", "10000+", 14.0, 20.0, ["CS", "IT", "ECE"], 7.2),
    ("Razorpay", "razorpay.com", "Fintech", "Bangalore", "1000+", 16.0, 24.0, ["CS", "IT", "AIDS"], 7.2),
    ("PhonePe", "phonepe.com", "Fintech", "Bangalore", "5000+", 18.0, 28.0, ["CS", "IT"], 7.5),
    ("CRED Tech", "cred.club", "Fintech", "Bangalore", "1000+", 22.0, 32.0, ["CS", "IT"], 7.8),
    ("Flipkart", "flipkart.com", "E-Commerce", "Bangalore", "10000+", 18.0, 28.0, ["CS", "IT", "ECE"], 7.4),
    ("Swiggy", "swiggy.com", "E-Commerce", "Bangalore", "5000+", 14.0, 22.0, ["CS", "IT"], 7.0),
    ("Zomato", "zomato.com", "E-Commerce", "Gurgaon", "5000+", 14.0, 21.0, ["CS", "IT", "AIDS"], 7.0),
    ("Salesforce India", "salesforce.com", "Technology", "Hyderabad", "10000+", 18.0, 27.0, ["CS", "IT"], 7.5),
    ("Oracle India", "oracle.com", "Technology", "Bangalore", "10000+", 12.0, 18.0, ["CS", "IT", "ECE"], 7.0),
    ("Cisco Systems", "cisco.com", "Technology", "Bangalore", "10000+", 13.0, 19.0, ["CS", "IT", "ECE", "EEE"], 7.0),
    ("Qualcomm India", "qualcomm.com", "Technology", "Hyderabad", "10000+", 15.0, 22.0, ["ECE", "EEE", "CS"], 7.2),
    ("Texas Instruments", "ti.com", "Core Engineering", "Bangalore", "5000+", 14.0, 20.0, ["ECE", "EEE"], 7.3),
    ("Deloitte USI", "deloitte.com", "Consulting", "Hyderabad", "10000+", 7.6, 11.5, ["CS", "IT", "ECE", "AIDS"], 6.5),
    ("ZS Associates", "zs.com", "Consulting", "Pune", "5000+", 10.5, 14.0, ["CS", "IT", "AIDS", "ECE"], 6.8),
    ("Accenture India", "accenture.com", "Consulting", "Pune", "10000+", 6.5, 9.5, ["CS", "IT", "ECE", "ME", "EEE", "AIDS"], 6.0),
    ("Fractal Analytics", "fractal.ai", "Analytics & AI", "Mumbai", "5000+", 10.0, 15.0, ["CS", "IT", "AIDS"], 7.0),
    ("Mu Sigma", "mu-sigma.com", "Analytics & AI", "Bangalore", "5000+", 7.5, 11.0, ["CS", "IT", "AIDS", "ECE"], 6.5),
    ("Infosys", "infosys.com", "IT Services", "Pune", "10000+", 3.8, 8.0, ["CS", "IT", "ECE", "ME", "EEE", "AIDS"], 6.0),
    ("TCS Digital", "tcs.com", "IT Services", "Mumbai", "10000+", 3.6, 7.5, ["CS", "IT", "ECE", "ME", "EEE", "AIDS"], 6.0),
    ("Wipro", "wipro.com", "IT Services", "Bangalore", "10000+", 3.8, 6.5, ["CS", "IT", "ECE", "ME", "EEE"], 6.0),
    ("Cognizant", "cognizant.com", "IT Services", "Chennai", "10000+", 4.2, 7.0, ["CS", "IT", "ECE", "EEE"], 6.0),
    ("Bosch Global", "bosch.com", "Core Engineering", "Bangalore", "10000+", 6.5, 10.0, ["ECE", "EEE", "ME", "CS"], 6.5),
    ("Siemens India", "siemens.com", "Core Engineering", "Pune", "10000+", 7.0, 11.0, ["ME", "EEE", "ECE"], 6.5),
    ("Larsen & Toubro", "larsentoubro.com", "Core Engineering", "Mumbai", "10000+", 6.0, 8.5, ["ME", "EEE", "ECE"], 6.2),
]

ROLE_TEMPLATES = {
    "Technology": [
        ("SDE-1", "Software Engineering", ["Python", "Data Structures", "Algorithms", "System Design", "SQL"]),
        ("Cloud Platform Engineer", "DevOps & Cloud", ["Docker", "Kubernetes", "AWS", "Linux", "Go"]),
        ("Frontend Engineer", "Web Development", ["JavaScript", "TypeScript", "React", "Next.js", "REST API"]),
    ],
    "Fintech": [
        ("Backend Engineer", "Software Engineering", ["Java", "Spring Boot", "PostgreSQL", "Redis", "Microservices"]),
        ("Payments Systems SDE", "Software Engineering", ["Go", "Apache Kafka", "Docker", "SQL", "System Design"]),
    ],
    "E-Commerce": [
        ("Full Stack Developer", "Web Development", ["React", "Node.js", "TypeScript", "MongoDB", "Docker"]),
        ("Data Engineer", "Data Engineering", ["Python", "SQL", "Apache Spark", "AWS", "PostgreSQL"]),
    ],
    "Finance": [
        ("Technology Analyst", "Software Engineering", ["Java", "Python", "SQL", "Data Structures", "Algorithms"]),
        ("Quant & Data Analyst", "Analytics", ["Python", "Statistics", "SQL", "pandas", "Machine Learning"]),
    ],
    "Consulting": [
        ("Business Technology Analyst", "Consulting", ["SQL", "Python", "Data Analysis", "Tableau", "Communication"]),
        ("Cloud Advisory Associate", "Consulting", ["AWS", "Python", "Agile", "REST API", "Communication"]),
    ],
    "Analytics & AI": [
        ("Associate Data Scientist", "Machine Learning", ["Python", "Machine Learning", "scikit-learn", "SQL", "Statistics"]),
        ("MLOps & AI Engineer", "AI / ML", ["Python", "PyTorch", "Docker", "FastAPI", "NLP"]),
    ],
    "IT Services": [
        ("Systems Engineer", "Software Engineering", ["Java", "SQL", "DBMS", "OOP", "Problem Solving"]),
        ("Digital Specialist Engineer", "Software Engineering", ["Python", "React", "Node.js", "Git", "CI/CD"]),
    ],
    "Core Engineering": [
        ("Embedded Systems Engineer", "Core Engineering", ["C++", "Embedded Systems", "Linux", "MATLAB", "Computer Networks"]),
        ("Graduate Engineer Trainee", "Core Engineering", ["CAD / SolidWorks", "MATLAB", "Power Systems", "Problem Solving", "Communication"]),
    ],
}

PREP_RESOURCES_CATALOG = [
    ("Striver's SDE Sheet: Graphs & Trees", "coding", "problem_set", "intermediate", ["DSA", "Trees", "Graphs"], 90),
    ("System Design Primer: Caching & Sharding", "system_design", "article", "advanced", ["System Design", "Redis", "Scaling"], 50),
    ("SQL Window Functions & Query Tuning", "coding", "cheatsheet", "intermediate", ["SQL", "PostgreSQL", "DBMS"], 35),
    ("Quantitative Aptitude Speed Drills", "aptitude", "problem_set", "beginner", ["Quant", "Percentages", "Probability"], 45),
    ("Logical Reasoning & Puzzles Pack", "aptitude", "mock_test", "intermediate", ["Logical", "Puzzles", "Analytical"], 60),
    ("Verbal Ability & Reading Comprehension", "aptitude", "article", "beginner", ["Verbal", "Grammar", "RC"], 30),
    ("FAANG Behavioral & STAR Playbook", "behavioral", "article", "beginner", ["STAR", "Leadership", "Behavioral"], 25),
    ("Top 40 HR Interview Scenarios", "hr", "cheatsheet", "beginner", ["HR", "Salary", "Culture Fit"], 25),
    ("ATS-Friendly Campus Resume Checklist", "resume", "template", "beginner", ["ATS", "Resume", "Projects"], 20),
    ("Dynamic Programming 20 Essential Patterns", "coding", "roadmap", "advanced", ["DP", "Memoization", "Algorithms"], 120),
    ("React & TypeScript Frontend Interview Guide", "coding", "article", "intermediate", ["React", "TypeScript", "DOM"], 55),
    ("FastAPI & Async Python Production Patterns", "coding", "article", "intermediate", ["Python", "FastAPI", "AsyncIO"], 45),
    ("OS Concurrency, Deadlocks & Scheduling", "coding", "cheatsheet", "intermediate", ["Operating Systems", "Threads", "Locks"], 30),
    ("Computer Networks TCP/IP & HTTP Deep Dive", "coding", "article", "intermediate", ["Networking", "TCP", "REST"], 40),
    ("DBMS Normalization, ACID & Indexing", "coding", "cheatsheet", "beginner", ["DBMS", "B-Trees", "Transactions"], 30),
    ("ML Interview Prep: Bias-Variance to Transformers", "coding", "roadmap", "advanced", ["Machine Learning", "Deep Learning", "NLP"], 100),
    ("Group Discussion Frameworks & Current Topics", "gd", "article", "beginner", ["GD", "Communication", "Structure"], 25),
    ("Product Case Study & Guesstimate Workbook", "case_study", "problem_set", "intermediate", ["Case Study", "Product", "Metrics"], 65),
    ("Docker, Kubernetes & CI/CD Crash Course", "system_design", "video", "intermediate", ["Docker", "Kubernetes", "DevOps"], 70),
    ("Microservices Resilience & Message Queues", "system_design", "article", "advanced", ["Kafka", "Microservices", "Retries"], 55),
    ("Sliding Window & Two Pointers Mastery", "coding", "problem_set", "beginner", ["Arrays", "Strings", "Two Pointers"], 50),
    ("Binary Search on Answer Space Practice", "coding", "problem_set", "intermediate", ["Binary Search", "Algorithms"], 45),
    ("OOP & SOLID Design Patterns Cheatsheet", "coding", "cheatsheet", "intermediate", ["OOP", "SOLID", "Design Patterns"], 35),
    ("Core ECE: Embedded C & RTOS Interview Notes", "general", "article", "intermediate", ["Embedded", "C", "RTOS"], 50),
    ("Core Mechanical: Thermodynamics & CAD Basics", "general", "cheatsheet", "beginner", ["CAD", "Thermodynamics", "Core ME"], 40),
    ("Fintech Domain & Payment Gateways Overview", "case_study", "article", "intermediate", ["Fintech", "UPI", "Payments"], 30),
    ("Mock Online Assessment: 60-Min Timed Set", "coding", "mock_test", "intermediate", ["OA", "Timed", "Mixed"], 60),
    ("LinkedIn & GitHub Portfolio Optimization", "resume", "roadmap", "beginner", ["Portfolio", "GitHub", "Branding"], 35),
    ("Campus Placement Offer Negotiation Etiquette", "hr", "article", "beginner", ["Offers", "Negotiation", "Ethics"], 20),
    ("Java Collections & JVM Internals Notes", "coding", "cheatsheet", "intermediate", ["Java", "JVM", "Collections"], 40),
    ("Cloud Architecture on AWS: VPC, IAM & S3", "system_design", "video", "intermediate", ["AWS", "Cloud", "Security"], 55),
    ("Consulting Case Frameworks (MECE & 4Ps)", "case_study", "cheatsheet", "intermediate", ["Consulting", "MECE", "Strategy"], 30),
]


async def seed_demo() -> dict[str, int]:
    settings = get_settings()
    if not settings.DATABASE_URL.startswith("sqlite"):
        raise RuntimeError(
            f"Safety abort: seed_demo.py only targets local SQLite dev DB, got {settings.DATABASE_URL}"
        )

    base_ref_dt = datetime(2026, 12, 5, 10, 0, 0)
    base_ref_date = date(2026, 12, 5)
    added: dict[str, int] = {}

    def bump(key: str, n: int = 1) -> None:
        added[key] = added.get(key, 0) + n

    pw_student = hash_password("student123")
    pw_tpo = hash_password("tpo123")
    pw_admin = hash_password("admin123")
    pw_faculty = hash_password("faculty123")
    pw_recruiter = hash_password("recruiter123")
    pw_alumni = hash_password("alumni123")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        # ── 1. Departments ─────────────────────────────────────────────────
        dept_map: dict[str, Department] = {}
        for d in (await db.execute(select(Department))).scalars().all():
            dept_map[d.code.upper()] = d

        for code, name in DEPARTMENTS:
            if code not in dept_map:
                d = Department(id=demo_id(f"dept:{code}"), code=code, name=name)
                db.add(d)
                dept_map[code] = d
                bump("departments")
        await db.flush()

        # ── 2. Core Demo Users (LoginPage & Staff) ─────────────────────────
        async def ensure_user(
            email: str,
            role: str,
            first: str,
            last: str,
            pw_hash: str,
            key_tag: str,
            company_id: uuid.UUID | None = None,
        ) -> tuple[User, bool]:
            res = await db.execute(select(User).where(User.email == email))
            u = res.scalar_one_or_none()
            if u is not None:
                return u, False
            lrng = det_rng(key_tag)
            u = User(
                id=demo_id(key_tag),
                email=email,
                password_hash=pw_hash,
                role=role,
                first_name=first,
                last_name=last,
                phone=f"+9198{lrng.randint(10000000, 99999999)}",
                is_active=True,
                company_id=company_id,
                created_at=base_ref_dt - timedelta(days=lrng.randint(30, 180)),
            )
            db.add(u)
            bump("users")
            return u, True

        admin_user, _ = await ensure_user("admin@ccip.edu", "admin", "System", "Admin", pw_admin, "user:admin")
        tpo_user, _ = await ensure_user("tpo@ccip.edu", "tpo", "Rajesh", "Kulkarni", pw_tpo, "user:tpo_main")

        for idx, (code, name) in enumerate(DEPARTMENTS):
            email = "faculty.cs@ccip.edu" if code == "CS" else f"faculty.{code.lower()}@demo.ccip"
            fu, _ = await ensure_user(
                email, "faculty", "Dr. " + FIRST_NAMES[(idx * 7) % len(FIRST_NAMES)],
                LAST_NAMES[(idx * 5) % len(LAST_NAMES)], pw_faculty, f"user:faculty:{code}"
            )
            await db.flush()
            if (await db.execute(select(Faculty).where(Faculty.id == fu.id))).scalar_one_or_none() is None:
                db.add(Faculty(
                    id=fu.id,
                    department_id=dept_map[code].id,
                    designation="Professor & HOD" if idx % 2 == 0 else "Associate Professor",
                    is_hod=(idx % 2 == 0),
                    employee_id=f"FAC{code}0{idx + 1}",
                ))
                bump("faculty")
        await db.flush()

        # ── 3. Skills Taxonomy ─────────────────────────────────────────────
        skill_map: dict[str, Skill] = {}
        for sk in (await db.execute(select(Skill))).scalars().all():
            skill_map[sk.normalized_name.lower()] = sk

        for name, cat, domain in SKILLS_CATALOG:
            norm = name.lower()
            if norm not in skill_map:
                sk = Skill(
                    id=demo_id(f"skill:{norm}"),
                    name=name,
                    normalized_name=norm,
                    category=cat,
                    domain=domain,
                    description=f"{name} proficiency for campus placements ({domain}).",
                )
                db.add(sk)
                skill_map[norm] = sk
                bump("skills")
        await db.flush()

        # ── 4. Semesters & Subjects & Curriculum Skills ────────────────────
        sem_defs = [
            ("Sem 5 (2024-25)", 5, "2024-25", False),
            ("Sem 6 (2024-25)", 6, "2024-25", False),
            ("Sem 7 (2025-26)", 7, "2025-26", False),
            ("Sem 8 (2025-26)", 8, "2025-26", True),
        ]
        semesters: list[Semester] = []
        for s_name, s_num, ay, is_curr in sem_defs:
            existing = (await db.execute(select(Semester).where(Semester.name == s_name))).scalar_one_or_none()
            if existing is None:
                existing = Semester(
                    id=demo_id(f"sem:{s_name}"),
                    name=s_name,
                    number=s_num,
                    academic_year=ay,
                    is_current=is_curr,
                )
                db.add(existing)
                bump("semesters")
            semesters.append(existing)
        await db.flush()

        subject_templates = {
            "CS": [("CS501", "Data Structures & Algorithms", 5, ["Data Structures", "Algorithms", "C++", "Python"]),
                   ("CS502", "Database Management Systems", 5, ["DBMS", "SQL", "PostgreSQL"]),
                   ("CS601", "Operating Systems & Concurrency", 6, ["Operating Systems", "Linux", "C++"]),
                   ("CS602", "Software Engineering & Web Systems", 6, ["React", "Node.js", "REST API", "Git"]),
                   ("CS701", "Distributed Systems & Cloud", 7, ["System Design", "Docker", "AWS", "Microservices"])],
            "IT": [("IT501", "Full Stack Web Engineering", 5, ["JavaScript", "TypeScript", "React", "Node.js"]),
                   ("IT502", "Database Systems & SQL", 5, ["SQL", "MySQL", "DBMS"]),
                   ("IT601", "Cloud & DevOps Practices", 6, ["Docker", "Kubernetes", "CI/CD", "AWS"]),
                   ("IT701", "Enterprise Java & Microservices", 7, ["Java", "Spring Boot", "REST API", "Microservices"])],
            "ECE": [("EC501", "Embedded Systems & Microcontrollers", 5, ["Embedded Systems", "C++", "Linux"]),
                    ("EC502", "Digital Signal & VLSI Design", 5, ["VLSI Design", "MATLAB"]),
                    ("EC601", "Computer Networks & IoT", 6, ["Computer Networks", "Python", "REST API"]),
                    ("EC701", "Data Structures for ECE", 7, ["Data Structures", "Algorithms", "Python"])],
            "AIDS": [("AI501", "Machine Learning Foundations", 5, ["Python", "Machine Learning", "scikit-learn", "Statistics"]),
                     ("AI502", "Data Engineering & Big Data", 5, ["SQL", "Apache Spark", "pandas", "PostgreSQL"]),
                     ("AI601", "Deep Learning & Neural Nets", 6, ["Deep Learning", "PyTorch", "TensorFlow"]),
                     ("AI701", "NLP & Applied AI Systems", 7, ["NLP", "FastAPI", "Docker", "Machine Learning"])],
            "ME": [("ME501", "CAD & Product Design", 5, ["CAD / SolidWorks", "MATLAB"]),
                   ("ME601", "Industrial Automation & Python", 6, ["Python", "Data Analysis", "Problem Solving"]),
                   ("ME701", "Operations & Quality Systems", 7, ["Agile", "Communication", "Leadership"])],
            "EEE": [("EE501", "Power Systems & Smart Grids", 5, ["Power Systems", "MATLAB"]),
                    ("EE601", "Embedded Control Systems", 6, ["Embedded Systems", "C++", "Linux"]),
                    ("EE701", "Analytics for Energy Systems", 7, ["Python", "SQL", "Data Analysis"])],
        }

        subjects_by_dept: dict[str, list[Subject]] = {c: [] for c, _ in DEPARTMENTS}
        for code, subj_list in subject_templates.items():
            for scode, sname, snum, sk_names in subj_list:
                subj = (await db.execute(select(Subject).where(Subject.code == scode))).scalar_one_or_none()
                if subj is None:
                    subj = Subject(
                        id=demo_id(f"subj:{scode}"),
                        code=scode,
                        name=sname,
                        department_id=dept_map[code].id,
                        semester_number=snum,
                        credits=4,
                        subject_type="core",
                        syllabus_text=f"Core curriculum syllabus for {sname}.",
                    )
                    db.add(subj)
                    bump("subjects")
                await db.flush()
                subjects_by_dept[code].append(subj)
                for sk_n in sk_names:
                    sk = skill_map.get(sk_n.lower())
                    if sk:
                        exists_cs = (await db.execute(
                            select(CurriculumSkill).where(
                                CurriculumSkill.subject_id == subj.id,
                                CurriculumSkill.skill_id == sk.id,
                            )
                        )).scalar_one_or_none()
                        if exists_cs is None:
                            db.add(CurriculumSkill(
                                id=demo_id(f"cur_sk:{scode}:{sk.normalized_name}"),
                                subject_id=subj.id,
                                skill_id=sk.id,
                                coverage_level="practiced",
                                mapping_source="faculty_confirmed",
                            ))
                            bump("curriculum_skills")
        await db.flush()

        # ── 5. Companies, Recruiters & Jobs ────────────────────────────────
        companies: list[Company] = []
        company_by_name: dict[str, Company] = {}
        for comp in (await db.execute(select(Company))).scalars().all():
            company_by_name[comp.name.lower()] = comp

        for cname, domain, industry, loc, size, min_p, max_p, depts_ok, cgpa_req in COMPANIES_CATALOG:
            comp = company_by_name.get(cname.lower())
            if comp is None:
                comp = Company(
                    id=demo_id(f"company:{cname}"),
                    name=cname,
                    domain=domain,
                    industry=industry,
                    website=f"https://www.{domain}",
                    description=f"{cname} is a leading {industry} employer hiring campus graduates.",
                    location=loc,
                    company_size=size,
                    data_source="synthetic",
                )
                db.add(comp)
                company_by_name[cname.lower()] = comp
                bump("companies")
            companies.append(comp)
        await db.flush()

        for idx, comp in enumerate(companies[:15]):
            slug = comp.name.lower().replace(" ", ".").replace("&", "")
            await ensure_user(
                f"recruiter.{slug}@demo.ccip", "recruiter", "HR", comp.name.split()[0],
                pw_recruiter, f"user:recruiter:{idx}", company_id=comp.id
            )
        await db.flush()

        for c_idx, (cname, domain, industry, loc, size, min_p, max_p, depts_ok, cgpa_req) in enumerate(COMPANIES_CATALOG):
            comp = companies[c_idx]
            templates = ROLE_TEMPLATES.get(industry, ROLE_TEMPLATES["Technology"])
            num_roles = 2 if c_idx < 15 else 1
            for r_idx in range(num_roles):
                role_title, role_cat, req_skills = templates[r_idx % len(templates)]
                j_id = demo_id(f"job:{cname}:{role_title}")
                job = await db.get(Job, j_id)
                if job is None:
                    job = Job(
                        id=j_id,
                        company_id=comp.id,
                        title=f"{role_title} ({cname.split()[0]})",
                        description=f"Campus hiring role for {role_title} at {cname} in {loc}.",
                        role_category=role_cat,
                        min_cgpa=Decimal(str(cgpa_req)),
                        min_experience_years=0,
                        location=loc,
                        job_type="full_time",
                        salary_min=Decimal(str(round(min_p * 100000, 2))),
                        salary_max=Decimal(str(round(max_p * 100000, 2))),
                        eligible_departments=depts_ok,
                        data_source="synthetic",
                        is_active=True,
                    )
                    db.add(job)
                    bump("jobs")
                await db.flush()
                for s_i, s_name in enumerate(req_skills):
                    sk = skill_map.get(s_name.lower())
                    if sk:
                        exists_js = (await db.execute(
                            select(JobSkill).where(JobSkill.job_id == job.id, JobSkill.skill_id == sk.id)
                        )).scalar_one_or_none()
                        if exists_js is None:
                            db.add(JobSkill(
                                id=demo_id(f"job_sk:{cname}:{role_title}:{sk.normalized_name}"),
                                job_id=job.id,
                                skill_id=sk.id,
                                importance="required" if s_i < 3 else "preferred",
                                confidence=Decimal("0.85") if s_i < 3 else Decimal("0.65"),
                            ))
                            bump("job_skills")
        await db.flush()

        # ── 6. Synthetic Students (360) ────────────────────────────────────
        dept_skill_pools = {
            "CS": ["Python", "Java", "C++", "Data Structures", "Algorithms", "SQL", "React", "Node.js", "Docker", "System Design", "Git", "DBMS", "Operating Systems"],
            "IT": ["JavaScript", "TypeScript", "React", "Node.js", "Java", "Spring Boot", "SQL", "PostgreSQL", "Docker", "AWS", "REST API", "Git"],
            "ECE": ["C++", "Python", "Embedded Systems", "VLSI Design", "Computer Networks", "Linux", "MATLAB", "SQL", "Data Structures", "OOP"],
            "AIDS": ["Python", "Machine Learning", "Deep Learning", "PyTorch", "scikit-learn", "pandas", "SQL", "Statistics", "NLP", "Data Analysis", "FastAPI"],
            "ME": ["CAD / SolidWorks", "MATLAB", "Python", "Data Analysis", "Agile", "Problem Solving", "Communication", "Leadership"],
            "EEE": ["Power Systems", "Embedded Systems", "MATLAB", "C++", "Python", "Linux", "SQL", "Problem Solving", "Communication"],
        }

        students_meta: list[tuple[Student, str, float]] = []
        student_counter = 0
        for dept_code, count in DEPT_STUDENT_COUNTS:
            dept = dept_map[dept_code]
            for j in range(count):
                if student_counter == 0:
                    first, last = "Priya", "Agarwal"
                    email = "priya.agarwal0@ccip.edu"
                    adm_year, sem = 2022, 8
                    cgpa_val = 8.9
                else:
                    first = FIRST_NAMES[(student_counter * 3 + j) % len(FIRST_NAMES)]
                    last = LAST_NAMES[(student_counter * 5 + j * 2) % len(LAST_NAMES)]
                    email = f"{first.lower()}.{last.lower()}.{dept_code.lower()}{student_counter}@demo.ccip"
                    if j < int(count * 0.62):
                        adm_year, sem = 2022, 8
                    elif j < int(count * 0.86):
                        adm_year, sem = 2023, 6
                    else:
                        adm_year, sem = 2024, 4

                    lrng = det_rng(f"cgpa:{dept_code}:{j}")
                    bucket = lrng.random()
                    if bucket < 0.16:
                        cgpa_val = round(lrng.uniform(5.35, 5.98), 2)
                    elif bucket < 0.55:
                        cgpa_val = round(lrng.uniform(6.05, 7.65), 2)
                    elif bucket < 0.88:
                        cgpa_val = round(lrng.uniform(7.66, 8.85), 2)
                    else:
                        cgpa_val = round(lrng.uniform(8.86, 9.72), 2)

                roll = f"{dept_code}{adm_year}{j + 1:03d}"
                u, _ = await ensure_user(
                    email, "student", first, last, pw_student, f"user:student:{roll}"
                )
                await db.flush()

                st = (await db.execute(select(Student).where(Student.id == u.id))).scalar_one_or_none()
                if st is None:
                    st_by_roll = (await db.execute(select(Student).where(Student.roll_number == roll))).scalar_one_or_none()
                    if st_by_roll is not None:
                        st = st_by_roll
                    else:
                        srng = det_rng(f"st:{roll}")
                        slug = f"{first.lower()}-{last.lower()}-{roll.lower()}"
                        st = Student(
                            id=u.id,
                            roll_number=roll,
                            department_id=dept.id,
                            current_semester=sem,
                            admission_year=adm_year,
                            cgpa=Decimal(str(cgpa_val)),
                            ums_student_id=f"UMS-{roll}",
                            github_url=f"https://github.com/{first.lower()}-{roll.lower()}",
                            linkedin_url=f"https://linkedin.com/in/{first.lower()}-{last.lower()}-{roll.lower()}",
                            portfolio_url=f"https://portfolio.demo.ccip/{slug}",
                            bio=f"{dept.name} undergraduate (Batch {adm_year}) focused on applied engineering and campus placements.",
                            resume_url=f"/uploads/resumes/{roll}.pdf" if srng.random() < 0.78 else None,
                            resume_parsed=srng.random() < 0.72,
                            consent_resume_analysis=True,
                            consent_profile_visible=True,
                            custom_slug=slug,
                        )
                        db.add(st)
                        bump("students")

                students_meta.append((st, dept_code, float(st.cgpa or cgpa_val)))
                student_counter += 1
        await db.flush()

        # Enrich existing DEMO1234 only if it has 0 skills
        demo_student = (await db.execute(select(Student).where(Student.roll_number == "DEMO1234"))).scalar_one_or_none()
        if demo_student is not None:
            demo_skill_cnt = (await db.execute(
                select(func.count(StudentSkill.id)).where(StudentSkill.student_id == demo_student.id)
            )).scalar_one()
            if demo_skill_cnt == 0:
                for sk_name, conf in [("Python", 0.88), ("SQL", 0.82), ("React", 0.76), ("Data Structures", 0.80), ("Docker", 0.68)]:
                    sk = skill_map.get(sk_name.lower())
                    if sk:
                        db.add(StudentSkill(
                            id=demo_id(f"demo1234:sk:{sk.normalized_name}"),
                            student_id=demo_student.id,
                            skill_id=sk.id,
                            confidence=Decimal(str(conf)),
                            source="manual",
                            proficiency_level="intermediate" if conf < 0.8 else "advanced",
                            is_verified=conf >= 0.8,
                        ))
                        bump("student_skills")
            students_meta.append((demo_student, "CS", float(demo_student.cgpa or 8.5)))

        existing_ss_stud_skill = set(
            (r[0], r[1])
            for r in (await db.execute(select(StudentSkill.student_id, StudentSkill.skill_id))).all()
        )
        soft_skills = ["Communication", "Problem Solving", "Leadership"]
        for st, dcode, cgpa_val in students_meta:
            lrng = det_rng(f"ss:{st.roll_number}")
            pool = dept_skill_pools.get(dcode, dept_skill_pools["CS"])
            chosen = lrng.sample(pool, min(lrng.randint(4, 7), len(pool))) + [lrng.choice(soft_skills)]
            for s_name in chosen:
                sk = skill_map.get(s_name.lower())
                if not sk or (st.id, sk.id) in existing_ss_stud_skill:
                    continue
                src = lrng.choice(["manual", "resume_verified", "assessment", "project"])
                base_conf = 0.50 + max(0.0, (cgpa_val - 5.5) / 4.2) * 0.35 + lrng.uniform(-0.08, 0.12)
                conf = round(min(0.97, max(0.35, base_conf)), 2)
                prof = "advanced" if conf >= 0.80 else ("intermediate" if conf >= 0.60 else "beginner")
                db.add(StudentSkill(
                    id=demo_id(f"ss:{st.roll_number}:{sk.normalized_name}:{src}"),
                    student_id=st.id,
                    skill_id=sk.id,
                    confidence=Decimal(str(conf)),
                    source=src,
                    proficiency_level=prof,
                    is_verified=(src in ("resume_verified", "assessment") or conf >= 0.78),
                ))
                existing_ss_stud_skill.add((st.id, sk.id))
                bump("student_skills")
        await db.flush()

        # Academic records & attendance
        existing_ar = set(
            (r[0], r[1], r[2])
            for r in (await db.execute(select(AcademicRecord.student_id, AcademicRecord.subject_id, AcademicRecord.semester_id))).all()
        )
        existing_att = set(
            (r[0], r[1], r[2])
            for r in (await db.execute(select(Attendance.student_id, Attendance.subject_id, Attendance.semester_id))).all()
        )
        target_sem = semesters[2]
        for st, dcode, cgpa_val in students_meta[:180] + ([students_meta[-1]] if demo_student else []):
            subjs = subjects_by_dept.get(dcode, subjects_by_dept["CS"])
            for subj in subjs[:3]:
                lrng = det_rng(f"ar:{st.roll_number}:{subj.code}")
                if (st.id, subj.id, target_sem.id) not in existing_ar:
                    marks = round(min(98.0, max(42.0, cgpa_val * 9.6 + lrng.uniform(-7.0, 6.0))), 2)
                    grade = "O" if marks >= 90 else ("A+" if marks >= 80 else ("A" if marks >= 70 else ("B+" if marks >= 60 else "B")))
                    gp = round(min(10.0, marks / 10.0), 1)
                    db.add(AcademicRecord(
                        id=demo_id(f"ar:{st.roll_number}:{subj.code}:{target_sem.name}"),
                        student_id=st.id,
                        subject_id=subj.id,
                        semester_id=target_sem.id,
                        grade=grade,
                        grade_points=Decimal(str(gp)),
                        marks=Decimal(str(marks)),
                        max_marks=Decimal("100.00"),
                        status="passed" if marks >= 40 else "failed",
                    ))
                    existing_ar.add((st.id, subj.id, target_sem.id))
                    bump("academic_records")
                if (st.id, subj.id, target_sem.id) not in existing_att:
                    tot_cls = 42
                    att_cls = lrng.randint(29, 42)
                    db.add(Attendance(
                        id=demo_id(f"att:{st.roll_number}:{subj.code}:{target_sem.name}"),
                        student_id=st.id,
                        subject_id=subj.id,
                        semester_id=target_sem.id,
                        total_classes=tot_cls,
                        attended=att_cls,
                    ))
                    existing_att.add((st.id, subj.id, target_sem.id))
                    bump("attendance")
        await db.flush()

        # Projects, Certifications, Internships, Career Goals, Documents
        proj_titles = [
            ("Campus Placement Analytics Engine", "Web & Analytics", ["Python", "FastAPI", "React", "PostgreSQL"]),
            ("Real-Time Fraud Detection Pipeline", "AI / ML", ["Python", "scikit-learn", "Kafka", "Docker"]),
            ("Distributed Task Queue Scheduler", "Cloud & Systems", ["Go", "Redis", "Docker", "Kubernetes"]),
            ("Smart IoT Energy Monitor", "Embedded & IoT", ["C++", "Embedded Systems", "Python", "MQTT"]),
            ("E-Commerce Microservices Platform", "Full Stack", ["Java", "Spring Boot", "React", "MySQL"]),
            ("Automated Resume ATS Scorer", "NLP & AI", ["Python", "NLP", "FastAPI", "TypeScript"]),
        ]
        for idx, (st, dcode, cgpa_val) in enumerate(students_meta[:240] + ([students_meta[-1]] if demo_student else [])):
            lrng = det_rng(f"port:{st.roll_number}")
            pt_title, pt_dom, pt_tech = proj_titles[idx % len(proj_titles)]
            p_id = demo_id(f"proj:{st.roll_number}:0")
            if await db.get(Project, p_id) is None:
                db.add(Project(
                    id=p_id,
                    student_id=st.id,
                    title=pt_title,
                    description=f"Capstone engineering project demonstrating {pt_dom} architecture and measurable impact.",
                    technologies=pt_tech,
                    github_url=f"https://github.com/demo/{st.roll_number.lower()}-project",
                    domain=pt_dom,
                    status="completed",
                    role="Lead Developer",
                    team_size=lrng.randint(2, 4),
                    is_featured=True,
                ))
                bump("projects")

            if idx < 150:
                c_id = demo_id(f"cert:{st.roll_number}:0")
                if await db.get(Certification, c_id) is None:
                    issuer, ctitle = lrng.choice([
                        ("AWS", "AWS Certified Cloud Practitioner"),
                        ("Coursera", "Machine Learning Specialization"),
                        ("Oracle", "Oracle Certified Java Associate"),
                        ("Microsoft", "Azure Fundamentals AZ-900"),
                        ("HackerRank", "Problem Solving (Intermediate)"),
                    ])
                    db.add(Certification(
                        id=c_id,
                        student_id=st.id,
                        title=ctitle,
                        issuer=issuer,
                        credential_id=f"DEMO-{st.roll_number}-{idx}",
                        skills_covered=pt_tech[:3],
                        is_verified=True,
                        issue_date=base_ref_date - timedelta(days=lrng.randint(60, 400)),
                    ))
                    bump("certifications")

            if idx < 95:
                i_id = demo_id(f"intern:{st.roll_number}:0")
                if await db.get(Internship, i_id) is None:
                    comp_n = companies[idx % len(companies)].name
                    db.add(Internship(
                        id=i_id,
                        student_id=st.id,
                        company_name=comp_n,
                        role="Software Engineering Intern" if dcode in ("CS", "IT", "AIDS") else "Engineering Intern",
                        location=lrng.choice(["Bangalore", "Hyderabad", "Pune", "Remote"]),
                        employment_type="Internship",
                        stipend_monthly=float(lrng.choice([15000, 25000, 35000, 50000])),
                        technologies=pt_tech[:3],
                        is_verified=True,
                        start_date=base_ref_date - timedelta(days=240),
                        end_date=base_ref_date - timedelta(days=150),
                    ))
                    bump("internships")

            if idx < 220:
                cg_id = demo_id(f"goal:{st.roll_number}")
                if await db.get(CareerGoal, cg_id) is None:
                    db.add(CareerGoal(
                        id=cg_id,
                        student_id=st.id,
                        target_role=lrng.choice(["Software Engineer", "Data Scientist", "Cloud Engineer", "Full Stack Developer", "Technology Analyst"]),
                        target_domain=dcode,
                        target_companies=[c.name for c in lrng.sample(companies, 3)],
                        preferred_locations=["Bangalore", "Hyderabad", "Pune"],
                        expected_ctc_lpa=float(lrng.choice([8.0, 12.0, 16.0, 22.0])),
                        is_active=True,
                    ))
                    bump("career_goals")

            if idx < 160:
                doc_id = demo_id(f"doc:{st.roll_number}:resume")
                if await db.get(StudentDocument, doc_id) is None:
                    db.add(StudentDocument(
                        id=doc_id,
                        student_id=st.id,
                        document_type="resume_pdf",
                        title=f"{st.roll_number} Verified Campus Resume",
                        file_url=f"/uploads/vault/{st.roll_number}_resume.pdf",
                        file_name=f"{st.roll_number}_resume.pdf",
                        file_size_bytes=lrng.randint(120_000, 480_000),
                        mime_type="application/pdf",
                        file_checksum=demo_id(f"chk:{st.roll_number}").hex * 2,
                        is_verified=True,
                        verified_by=tpo_user.id,
                        verified_at=base_ref_dt - timedelta(days=lrng.randint(5, 60)),
                        is_shared_with_tpo=True,
                    ))
                    bump("student_documents")
        await db.flush()

        # Learning resources + roadmaps
        learn_res_ids: list[uuid.UUID] = []
        for idx, (rtitle, rcat, rtype, rdiff, rtags, rmins) in enumerate(PREP_RESOURCES_CATALOG[:12]):
            rid = demo_id(f"learn_res:{idx}")
            learn_res_ids.append(rid)
            if await db.get(Resource, rid) is None:
                db.add(Resource(
                    id=rid,
                    title=rtitle,
                    url=f"https://learn.ccip.demo/resources/{idx}",
                    resource_type="article" if rtype in ("cheatsheet", "roadmap", "template") else ("practice" if rtype in ("problem_set", "mock_test") else rtype),
                    platform="CCIP Curated",
                    difficulty=rdiff,
                    estimated_hours=Decimal(str(round(rmins / 60, 1))),
                    description=f"Curated preparation resource for {rcat}.",
                    is_free=True,
                ))
                bump("resources")
        await db.flush()

        for idx, (st, dcode, cgpa_val) in enumerate(students_meta[:65]):
            rm_id = demo_id(f"roadmap:{st.roll_number}")
            if await db.get(Roadmap, rm_id) is None:
                lrng = det_rng(f"rm:{st.roll_number}")
                prog = round(lrng.uniform(25.0, 90.0), 2)
                db.add(Roadmap(
                    id=rm_id,
                    student_id=st.id,
                    target_role="Software Engineer" if dcode in ("CS", "IT") else "Domain Specialist",
                    total_weeks=8,
                    status="active",
                    progress_pct=Decimal(str(prog)),
                ))
                bump("roadmaps")
                for t_i in range(4):
                    t_status = "completed" if t_i < 2 else ("in_progress" if t_i == 2 else "pending")
                    db.add(RoadmapTask(
                        id=demo_id(f"rm_task:{st.roll_number}:{t_i}"),
                        roadmap_id=rm_id,
                        resource_id=learn_res_ids[(idx + t_i) % len(learn_res_ids)],
                        title=f"Week {t_i + 1}: Core Skill Milestone {t_i + 1}",
                        description="Complete practice set and verify readiness in assessment center.",
                        week_number=t_i + 1,
                        order_in_week=1,
                        estimated_hours=Decimal("4.5"),
                        status=t_status,
                        completed_at=(base_ref_dt - timedelta(days=lrng.randint(2, 30))) if t_status == "completed" else None,
                    ))
                    bump("roadmap_tasks")
        await db.flush()

        # ── 7. Placement Drives (48 Drives) ────────────────────────────────
        drives_info: list[tuple[PlacementDrive, list[str], float, float]] = []
        for idx in range(48):
            lrng = det_rng(f"drive:{idx}")
            comp_idx = idx % len(COMPANIES_CATALOG)
            cname, _, industry, loc, _, min_p, max_p, depts_ok, cgpa_req = COMPANIES_CATALOG[comp_idx]
            templates = ROLE_TEMPLATES.get(industry, ROLE_TEMPLATES["Technology"])
            role_title, _, _ = templates[(idx // len(COMPANIES_CATALOG)) % len(templates)]
            if idx < 36:
                ay = "2025-26"
                if idx < 24:
                    d_status = "completed"
                    d_date = date(2025, 8, 1) + timedelta(days=(idx * 9) % 210)
                elif idx < 31:
                    d_status = "in_progress"
                    d_date = base_ref_date - timedelta(days=lrng.randint(2, 20))
                else:
                    d_status = "open"
                    d_date = base_ref_date + timedelta(days=lrng.randint(5, 25))
            else:
                ay = "2026-27"
                d_status = "open" if idx < 42 else "upcoming"
                d_date = base_ref_date + timedelta(days=lrng.randint(10, 65))

            ctc = round(lrng.uniform(min_p, max_p), 2)
            drv_id = demo_id(f"drive:{idx}:{cname}:{role_title}")
            drv = await db.get(PlacementDrive, drv_id)
            if drv is None:
                drv = PlacementDrive(
                    id=drv_id,
                    company_id=companies[comp_idx].id,
                    title=f"{cname} — {role_title} Campus Drive ({ay})",
                    description=f"Official campus placement drive by {cname} for {role_title} ({ay}).",
                    drive_date=d_date,
                    registration_deadline=datetime.combine(d_date - timedelta(days=3), datetime.min.time()),
                    min_cgpa=Decimal(str(cgpa_req)),
                    eligible_departments=depts_ok,
                    max_backlogs=0,
                    roles_offered=[role_title],
                    salary_ctc=Decimal(str(ctc)),
                    status=d_status,
                    academic_year=ay,
                    created_by=tpo_user.id,
                )
                db.add(drv)
                bump("placement_drives")
            drives_info.append((drv, depts_ok, cgpa_req, ctc))
        await db.flush()

        # ── 8. Applications (~780), Offers (~155), PlacementOutcomes ───────
        existing_app_pairs = set(
            (r[0], r[1])
            for r in (await db.execute(select(Application.student_id, Application.drive_id))).all()
        )
        graduating_students = sorted(
            [m for m in students_meta if m[0].current_semester >= 6],
            key=lambda m: m[0].roll_number,
        )

        selected_count_by_student: dict[uuid.UUID, int] = {}
        total_selected_created = 0
        offer_ref_seq = 1001

        for drv_idx, (drv, depts_ok, cgpa_req, ctc) in enumerate(drives_info):
            lrng = det_rng(f"apps:{drv_idx}")
            eligible_pool = [
                (st, dcode, cg) for st, dcode, cg in graduating_students
                if dcode in depts_ok and cg >= cgpa_req
            ]
            if not eligible_pool:
                continue
            target_apps = 18 if drv.status == "completed" else (16 if drv.status in ("in_progress", "open") else 10)
            chosen_applicants = lrng.sample(eligible_pool, min(target_apps, len(eligible_pool)))

            for a_idx, (st, dcode, cg) in enumerate(chosen_applicants):
                app_id = demo_id(f"app:{st.roll_number}:{drv.id}")
                if (st.id, drv.id) in existing_app_pairs or (await db.get(Application, app_id)) is not None:
                    continue

                if drv.status == "completed":
                    already_sel = selected_count_by_student.get(st.id, 0)
                    roll_p = lrng.random()
                    if roll_p < 0.36 and (already_sel == 0 or (already_sel == 1 and total_selected_created % 9 == 0)) and total_selected_created < 162:
                        app_status = "selected"
                        selected_count_by_student[st.id] = already_sel + 1
                        total_selected_created += 1
                    elif roll_p < 0.72:
                        app_status = "rejected"
                    elif roll_p < 0.90:
                        app_status = "shortlisted"
                    else:
                        app_status = "withdrawn"
                elif drv.status == "in_progress":
                    app_status = lrng.choices(["shortlisted", "in_progress", "applied", "rejected"], weights=[0.35, 0.30, 0.20, 0.15])[0]
                elif drv.status == "open":
                    app_status = lrng.choices(["applied", "shortlisted"], weights=[0.75, 0.25])[0]
                else:
                    app_status = "applied"

                applied_dt = datetime.combine(drv.drive_date or base_ref_date, datetime.min.time()) - timedelta(days=lrng.randint(4, 18))

                offer_kwargs = {}
                if app_status == "selected":
                    offer_ctc = round(ctc * lrng.uniform(0.95, 1.08), 2)
                    fixed_ctc = round(offer_ctc * 0.82, 2)
                    var_ctc = round(offer_ctc - fixed_ctc, 2)
                    ol_status = lrng.choices(["accepted", "uploaded", "pending", "declined"], weights=[0.68, 0.18, 0.10, 0.04])[0]
                    rec_dt = (drv.drive_date or base_ref_date) + timedelta(days=lrng.randint(2, 10))
                    rec_dt_dt = datetime.combine(rec_dt, datetime.min.time())
                    offer_kwargs = {
                        "offer_ctc_lpa": Decimal(str(offer_ctc)),
                        "offer_fixed_lpa": Decimal(str(fixed_ctc)),
                        "offer_variable_lpa": Decimal(str(var_ctc)),
                        "offer_designation": (drv.roles_offered or ["Software Engineer"])[0],
                        "offer_joining_date": date(2026, 7, lrng.randint(1, 28)),
                        "offer_reference_number": f"CCIP-OFF-2026-{offer_ref_seq}",
                        "offer_recorded_at": rec_dt_dt,
                        "offer_letter_url": f"/uploads/offers/OFF-{offer_ref_seq}.pdf" if ol_status != "pending" else None,
                        "offer_letter_uploaded_at": rec_dt_dt if ol_status != "pending" else None,
                        "offer_letter_status": ol_status,
                        "offer_accepted_at": (rec_dt_dt + timedelta(days=3)) if ol_status == "accepted" else None,
                        "offer_joining_confirmed": (ol_status == "accepted"),
                    }
                    offer_ref_seq += 1

                    comp_obj = next((c for c in companies if c.id == drv.company_id), None)
                    po_id = demo_id(f"outcome:{st.roll_number}:{drv.id}")
                    if await db.get(PlacementOutcome, po_id) is None:
                        db.add(PlacementOutcome(
                            id=po_id,
                            student_id=st.id,
                            company_name=comp_obj.name if comp_obj else "Partner Recruiter",
                            role=offer_kwargs["offer_designation"],
                            salary_ctc=Decimal(str(offer_ctc)),
                            placement_type="on_campus",
                            academic_year=drv.academic_year or "2025-26",
                            data_type="synthetic",
                            recorded_at=rec_dt_dt,
                        ))
                        bump("placement_outcomes")

                db.add(Application(
                    id=app_id,
                    student_id=st.id,
                    drive_id=drv.id,
                    status=app_status,
                    current_stage=(
                        "Offer Released" if app_status == "selected"
                        else ("Technical Interview" if app_status == "in_progress"
                              else ("Shortlisted" if app_status == "shortlisted"
                                    else ("Screening" if app_status == "applied" else app_status.title())))
                    ),
                    applied_at=applied_dt,
                    updated_at=applied_dt + timedelta(days=lrng.randint(1, 7)),
                    **offer_kwargs,
                ))
                existing_app_pairs.add((st.id, drv.id))
                bump("applications")

                if app_status in ("shortlisted", "in_progress", "selected", "rejected"):
                    tl_id = demo_id(f"tl:{app_id}:0")
                    if await db.get(ApplicationTimelineEvent, tl_id) is None:
                        db.add(ApplicationTimelineEvent(
                            id=tl_id,
                            application_id=app_id,
                            student_id=st.id,
                            event_type="STATUS_CHANGE",
                            from_status="applied",
                            to_status=app_status,
                            description=f"Application progressed to {app_status}.",
                            actor_id=tpo_user.id,
                            created_at=applied_dt + timedelta(days=2),
                        ))
                        bump("application_timeline_events")
                    stg_id = demo_id(f"stage:{app_id}:1")
                    if await db.get(InterviewStage, stg_id) is None:
                        db.add(InterviewStage(
                            id=stg_id,
                            application_id=app_id,
                            stage_name="Online Assessment & Technical Round",
                            stage_order=1,
                            status="passed" if app_status in ("in_progress", "selected") else ("failed" if app_status == "rejected" else "scheduled"),
                            scheduled_at=applied_dt + timedelta(days=3),
                            completed_at=(applied_dt + timedelta(days=4)) if app_status in ("selected", "rejected") else None,
                        ))
                        bump("interview_stages")
        await db.flush()

        # Historical YoY synthetic outcomes (2023-24 & 2024-25)
        for ay_label, cnt, avg_base, max_cap in [("2023-24", 35, 9.8, 28.0), ("2024-25", 50, 11.4, 34.0)]:
            yr_start = int(ay_label.split("-")[0])
            for k in range(cnt):
                po_id = demo_id(f"hist_outcome:{ay_label}:{k}")
                if await db.get(PlacementOutcome, po_id) is None:
                    lrng = det_rng(f"hist:{ay_label}:{k}")
                    st, _, _ = students_meta[(k * 5 + yr_start) % len(students_meta)]
                    comp = companies[k % len(companies)]
                    ctc_val = round(min(max_cap, max(3.6, lrng.gauss(avg_base, 4.5))), 2)
                    rec_dt = datetime(yr_start + (0 if k % 2 == 0 else 1), ((k % 10) + 1), lrng.randint(5, 25))
                    db.add(PlacementOutcome(
                        id=po_id,
                        student_id=st.id,
                        company_name=comp.name,
                        role="Software Engineer" if k % 3 != 0 else "Systems Analyst",
                        salary_ctc=Decimal(str(ctc_val)),
                        placement_type="on_campus",
                        academic_year=ay_label,
                        data_type="synthetic",
                        recorded_at=rec_dt,
                    ))
                    bump("placement_outcomes")
        await db.flush()

        # ── 9. Assessment Attempts (260 sessions) ──────────────────────────
        qb_rows = (await db.execute(select(AssessmentQuestionBank).where(AssessmentQuestionBank.is_active == True))).scalars().all()
        qb_by_topic: dict[str, list[AssessmentQuestionBank]] = {}
        for q in qb_rows:
            qb_by_topic.setdefault(q.topic, []).append(q)

        topics_avail = sorted([t for t, qs in qb_by_topic.items() if len(qs) >= 5])
        for s_idx in range(260):
            if not topics_avail:
                break
            sess_id = demo_id(f"assess_sess:{s_idx}")
            if await db.get(AssessmentSession, sess_id) is not None:
                continue
            lrng = det_rng(f"assess:{s_idx}")
            st, _, cg = students_meta[s_idx % len(students_meta)]
            topic = topics_avail[s_idx % len(topics_avail)]
            diff = lrng.choice(["beginner", "intermediate", "advanced", "easy", "medium", "hard"])
            chosen_qs = lrng.sample(qb_by_topic[topic], 5)
            correct_target = min(5, max(1, int(round((cg / 10.0) * 5 + lrng.uniform(-1.2, 1.0)))))
            started_dt = base_ref_dt - timedelta(days=lrng.randint(1, 120), hours=lrng.randint(1, 12))
            score_val = round((correct_target / 5.0) * 100.0, 1)

            db.add(AssessmentSession(
                id=sess_id,
                student_id=st.id,
                topic=topic,
                difficulty=diff,
                score=score_val,
                status="completed",
                started_at=started_dt,
                completed_at=started_dt + timedelta(minutes=lrng.randint(8, 22)),
                metadata_col={"synthetic": True, "weak_subtopics": [topic] if score_val < 70 else []},
            ))
            bump("assessment_sessions")
            for o_i, q in enumerate(chosen_qs):
                is_corr = o_i < correct_target
                opts = q.options if isinstance(q.options, list) and q.options else ["A", "B", "C", "D"]
                wrong_opts = [str(o) for o in opts if str(o) != str(q.correct_answer)]
                sel_opt = str(q.correct_answer) if is_corr else (wrong_opts[0] if wrong_opts else "Skipped")
                db.add(AssessmentSessionQuestion(
                    id=demo_id(f"assess_sq:{s_idx}:{o_i}"),
                    session_id=sess_id,
                    question_id=q.id,
                    order_index=o_i,
                    selected_option=sel_opt,
                    is_correct=is_corr,
                ))
                bump("assessment_session_questions")
        await db.flush()

        # ── 10. Exam Uploads (6 batches) + Exam Results (300 rows) ─────────
        exam_batches = [
            ("Campus Aptitude Diagnostic — Batch 2026", "Aptitude", "CS", 7, ["Quant", "Logical", "Verbal", "Total"]),
            ("DSA & Coding Assessment Round 1", "Technical", "CS", 7, ["Arrays_Strings", "Trees_Graphs", "DP", "Total"]),
            ("IT Full-Stack & SQL Readiness Exam", "Technical", "IT", 7, ["JavaScript", "SQL", "System_Basics", "Total"]),
            ("AI/ML Core Competency Midterm", "Core", "AIDS", 6, ["Python", "Statistics", "ML_Theory", "Total"]),
            ("ECE Embedded & Networks Screening", "Core", "ECE", 6, ["Digital_Logic", "Networks", "C_Programming", "Total"]),
            ("All-Branch Placement Readiness Mock", "Mock Placement", "ALL", 8, ["Quant", "Coding", "Core_CS", "Total"]),
        ]
        for b_idx, (etitle, etype, edept, esem, cols) in enumerate(exam_batches):
            up_id = demo_id(f"exam_upload:{b_idx}")
            if await db.get(ExamUpload, up_id) is None:
                lrng = det_rng(f"exam:{b_idx}")
                pool = [m for m in students_meta if edept == "ALL" or m[1] == edept][:50]
                headers = ["roll_number", "student_name", "department"] + cols
                db.add(ExamUpload(
                    id=up_id,
                    title=etitle,
                    description=f"Synthetic campus assessment upload for {edept}.",
                    uploaded_by=tpo_user.id,
                    original_filename=f"exam_batch_{b_idx + 1}.xlsx",
                    file_type="xlsx",
                    file_path=f"./uploads/exams/exam_batch_{b_idx + 1}.xlsx",
                    column_headers=headers,
                    total_rows=len(pool),
                    total_columns=len(headers),
                    department=edept,
                    semester=esem,
                    exam_type=etype,
                    academic_year="2025-26",
                    status="completed",
                    rank_column="Total",
                ))
                bump("exam_uploads")
                scored_rows = []
                for st, dcode, cg in pool:
                    s1 = round(min(100, max(28, cg * 9.5 + lrng.uniform(-14, 10))), 1)
                    s2 = round(min(100, max(28, cg * 9.3 + lrng.uniform(-14, 10))), 1)
                    s3 = round(min(100, max(28, cg * 9.4 + lrng.uniform(-14, 10))), 1)
                    tot = round((s1 + s2 + s3) / 3.0, 1)
                    scored_rows.append((st, dcode, s1, s2, s3, tot))
                scored_rows.sort(key=lambda x: x[5], reverse=True)
                for rnk, (st, dcode, s1, s2, s3, tot) in enumerate(scored_rows, start=1):
                    full_n = f"Student {st.roll_number}"
                    row_dict = {
                        "roll_number": st.roll_number,
                        "student_name": full_n,
                        "department": dcode,
                        cols[0]: s1,
                        cols[1]: s2,
                        cols[2]: s3,
                        "Total": tot,
                    }
                    db.add(ExamStudentResult(
                        id=demo_id(f"exam_res:{b_idx}:{st.roll_number}"),
                        exam_upload_id=up_id,
                        roll_number=st.roll_number,
                        student_name=full_n,
                        student_id=st.id,
                        row_data=row_dict,
                        rank=rnk,
                        section="A" if rnk % 2 == 1 else "B",
                        department=dcode,
                    ))
                    bump("exam_student_results")
        await db.flush()

        # ── 11. Company Reviews (54) & Insights (30) ───────────────────────
        existing_insights_names = {
            r[0].lower() for r in (await db.execute(select(CompanyInsight.company_name))).all()
        }
        reviews_by_company: dict[str, list[tuple[int, int, float, str]]] = {}
        for r_idx in range(54):
            lrng = det_rng(f"rev:{r_idx}")
            rev_id = demo_id(f"comp_review:{r_idx}")
            comp = companies[r_idx % len(companies)]
            st, _, _ = students_meta[(r_idx * 3) % len(students_meta)]
            rating = lrng.choices([3, 4, 5, 2], weights=[0.20, 0.45, 0.28, 0.07])[0]
            diff = lrng.randint(2, 5)
            ctc_lpa = round(lrng.uniform(5.0, 32.0), 1)
            role_n = ROLE_TEMPLATES.get(comp.industry, ROLE_TEMPLATES["Technology"])[0][0]
            reviews_by_company.setdefault(comp.name, []).append((rating, diff, ctc_lpa, role_n))

            if await db.get(CompanyReview, rev_id) is None:
                db.add(CompanyReview(
                    id=rev_id,
                    student_id=st.id,
                    company_name=comp.name,
                    company_id=comp.id,
                    role=role_n,
                    review_type=lrng.choice(["placement", "internship", "ppo"]),
                    overall_rating=rating,
                    work_culture_rating=min(5, rating + lrng.choice([-1, 0, 1])),
                    growth_rating=min(5, rating + lrng.choice([0, 1])),
                    compensation_rating=rating,
                    interview_rating=rating,
                    difficulty_rating=diff,
                    selection_outcome=lrng.choice(["Selected", "Shortlisted", "Rejected"]),
                    academic_year="2025-26",
                    offered_ctc_lpa=ctc_lpa,
                    round_breakdown={"rounds": ["Online Assessment", "Technical Round 1", "System/Design + HR"]},
                    question_tags=["DSA", "SQL", "System Design", "Behavioral"],
                    pros="Structured interview loop, transparent communication, and strong engineering mentorship.",
                    cons="Tight coding time limits during the online screening round.",
                    advice="Focus on time-complexity analysis, SQL joins, and explaining trade-offs clearly.",
                    interview_process="1 OA (90 mins) + 2 Technical Interviews + 1 Managerial/HR round.",
                    salary_range=f"{round(ctc_lpa * 0.9, 1)}–{round(ctc_lpa * 1.1, 1)} LPA",
                    is_anonymous=(r_idx % 4 != 0),
                    is_verified=True,
                    is_approved=True,
                    upvotes=lrng.randint(2, 48),
                ))
                bump("company_reviews")

        for comp in companies:
            if comp.name.lower() in existing_insights_names:
                continue
            lrng = det_rng(f"ci:{comp.name}")
            revs = reviews_by_company.get(comp.name, [(4, 3, 12.0, "Software Engineer")])
            avg_r = round(sum(x[0] for x in revs) / len(revs), 2)
            avg_d = round(sum(x[1] for x in revs) / len(revs), 2)
            ctcs = [x[2] for x in revs]
            db.add(CompanyInsight(
                id=demo_id(f"comp_insight:{comp.name}"),
                company_name=comp.name,
                company_id=comp.id,
                avg_rating=avg_r,
                avg_difficulty=avg_d,
                total_reviews=len(revs),
                total_hires_from_college=lrng.randint(2, 14),
                avg_package_lpa=round(sum(ctcs) / len(ctcs), 2),
                max_package_lpa=max(ctcs),
                min_package_lpa=min(ctcs),
                hiring_frequency="Annual",
                common_roles=list({x[3] for x in revs}),
                required_skills=["Python", "SQL", "Data Structures", "Communication"],
                topic_tags_cloud=["DSA", "SQL", "Projects", "Problem Solving"],
                selection_ratio=round(lrng.uniform(0.12, 0.35), 2),
                last_visited_at=base_ref_dt - timedelta(days=lrng.randint(10, 120)),
            ))
            bump("company_insights")
        await db.flush()

        # ── 12. Prep Resources (32), Collections (4), Progress (140) ───────
        prep_ids: list[uuid.UUID] = []
        existing_prep_titles = {
            r[0].lower() for r in (await db.execute(select(PrepResource.title))).all()
        }
        for idx, (ptitle, pcat, ptype, pdiff, ptags, pmins) in enumerate(PREP_RESOURCES_CATALOG):
            pid = demo_id(f"prep_res:{idx}")
            prep_ids.append(pid)
            if ptitle.lower() in existing_prep_titles or (await db.get(PrepResource, pid)) is not None:
                continue
            lrng = det_rng(f"prep:{idx}")
            db.add(PrepResource(
                id=pid,
                title=ptitle,
                description=f"Structured placement prep guide covering {', '.join(ptags)}.",
                category=pcat,
                resource_type=ptype,
                difficulty=pdiff,
                url=f"https://prep.demo.ccip/{idx}",
                tags=ptags,
                target_companies=[c.name for c in lrng.sample(companies, 3)],
                estimated_minutes=pmins,
                author_name=lrng.choice(["TPO Cell", "Alumni Network", "Career Center", "Faculty Mentors"]),
                is_premium=False,
                upvotes=lrng.randint(25, 420),
                view_count=lrng.randint(180, 2400),
                created_by=tpo_user.id,
            ))
            bump("prep_resources")
        await db.flush()

        collections_data = [
            ("FAANG & Product SDE Track", "Complete DSA + System Design + Behavioral bundle", "SDE-1"),
            ("Data Science & AI Placement Track", "ML, Statistics, Python & SQL essentials", "Data Scientist"),
            ("Campus Aptitude & Screening Pack", "Quant, Logical Reasoning & Verbal drills", "All Roles"),
            ("Core Engineering & Analytics Pack", "Embedded, CAD, Power Systems & Analytics", "Core Engineer"),
        ]
        for idx, (ctitle, cdesc, crole) in enumerate(collections_data):
            cid = demo_id(f"prep_col:{idx}")
            if await db.get(PrepCollection, cid) is None:
                db.add(PrepCollection(
                    id=cid,
                    title=ctitle,
                    description=cdesc,
                    resource_ids=[str(x) for x in prep_ids[idx * 6:(idx + 1) * 6]],
                    target_role=crole,
                    is_official=True,
                    created_by=tpo_user.id,
                ))
                bump("prep_collections")

        existing_pp = set(
            (r[0], r[1]) for r in (await db.execute(select(PrepProgress.student_id, PrepProgress.resource_id))).all()
        )
        for idx in range(140):
            if not prep_ids:
                break
            st, _, _ = students_meta[idx % 45]
            pr_id = prep_ids[idx % len(prep_ids)]
            if (st.id, pr_id) in existing_pp or (await db.get(PrepProgress, demo_id(f"prep_prog:{idx}"))) is not None:
                continue
            lrng = det_rng(f"pp:{idx}")
            status_v = lrng.choice(["completed", "in_progress", "bookmarked"])
            db.add(PrepProgress(
                id=demo_id(f"prep_prog:{idx}"),
                student_id=st.id,
                resource_id=pr_id,
                status=status_v,
                progress_pct=100.0 if status_v == "completed" else (50.0 if status_v == "in_progress" else 0.0),
                time_spent_minutes=lrng.randint(15, 90),
                completed_at=base_ref_dt - timedelta(days=lrng.randint(1, 30)) if status_v == "completed" else None,
            ))
            existing_pp.add((st.id, pr_id))
            bump("prep_progress")
        await db.flush()

        # ── 13. Alumni, Mentorship, Experiences, Announcements, Cohorts, Surveys, Logs, Notifications
        alumni_profiles: list[AlumniProfile] = []
        for idx in range(12):
            a_user, _ = await ensure_user(
                f"alumni.{idx}@demo.ccip", "student",
                FIRST_NAMES[(idx * 4) % len(FIRST_NAMES)],
                LAST_NAMES[(idx * 3) % len(LAST_NAMES)],
                pw_alumni, f"user:alumni:{idx}"
            )
            await db.flush()
            ap = (await db.execute(select(AlumniProfile).where(AlumniProfile.user_id == a_user.id))).scalar_one_or_none()
            if ap is None:
                lrng = det_rng(f"alum:{idx}")
                comp = companies[idx % len(companies)]
                ap = AlumniProfile(
                    id=demo_id(f"alumni_prof:{idx}"),
                    user_id=a_user.id,
                    graduation_year=2021 + (idx % 4),
                    department_code=DEPARTMENTS[idx % len(DEPARTMENTS)][0],
                    current_company=comp.name,
                    current_designation=lrng.choice(["SDE-2", "Senior Data Scientist", "Cloud Architect", "Product Analyst"]),
                    expertise_areas=["DSA", "System Design", "Resume Review", "Mock Interviews"],
                    bio="Happy to mentor graduating students for campus placements.",
                    is_available_for_mentorship=True,
                    max_mentees=5,
                    rating=round(lrng.uniform(4.4, 5.0), 2),
                    total_sessions=lrng.randint(3, 18),
                )
                db.add(ap)
                bump("alumni_profiles")
            alumni_profiles.append(ap)
        await db.flush()

        for idx in range(15):
            mc_id = demo_id(f"mentor_conn:{idx}")
            if await db.get(MentorshipConnection, mc_id) is None:
                ap = alumni_profiles[idx % len(alumni_profiles)]
                st, _, _ = students_meta[idx]
                db.add(MentorshipConnection(
                    id=mc_id,
                    alumni_id=ap.id,
                    student_id=st.id,
                    status="active" if idx < 10 else "completed",
                    message="Looking for guidance on technical interviews and resume structure.",
                    goals=["Mock Interview", "Resume Feedback"],
                ))
                bump("mentorship_connections")
                ms_id = demo_id(f"mentor_sess:{idx}")
                if await db.get(MentorshipSession, ms_id) is None:
                    db.add(MentorshipSession(
                        id=ms_id,
                        connection_id=mc_id,
                        scheduled_at=base_ref_dt - timedelta(days=idx + 1),
                        duration_minutes=45,
                        topic="System Design & Resume Walkthrough",
                        status="completed" if idx < 10 else "scheduled",
                        student_rating=5 if idx < 10 else None,
                    ))
                    bump("mentorship_sessions")

        for idx in range(24):
            exp_id = demo_id(f"exp:{idx}")
            if await db.get(InterviewExperience, exp_id) is None:
                lrng = det_rng(f"exp:{idx}")
                st, _, _ = students_meta[(idx * 7) % len(students_meta)]
                drv, _, _, _ = drives_info[idx % len(drives_info)]
                comp = companies[idx % len(companies)]
                db.add(InterviewExperience(
                    id=exp_id,
                    student_id=st.id,
                    company_name=comp.name,
                    role=(drv.roles_offered or ["Software Engineer"])[0],
                    placement_drive_id=drv.id,
                    difficulty=lrng.choice(["Easy", "Medium", "Hard"]),
                    verdict=lrng.choice(["Selected", "Selected", "Rejected"]),
                    overall_experience="Smooth 3-round process covering DSA coding, CS fundamentals, and project deep-dive.",
                    questions_asked=["Design a rate limiter", "Binary tree lowest common ancestor", "SQL window functions"],
                    tips_for_juniors="Revise core DBMS & OS concepts alongside LeetCode mediums.",
                    upvotes=lrng.randint(5, 45),
                ))
                bump("interview_experiences")

        for idx in range(16):
            ann_id = demo_id(f"ann:{idx}")
            if await db.get(DriveAnnouncement, ann_id) is None:
                lrng = det_rng(f"ann:{idx}")
                drv, _, _, _ = drives_info[idx]
                db.add(DriveAnnouncement(
                    id=ann_id,
                    drive_id=drv.id,
                    author_id=tpo_user.id,
                    title=f"Pre-Placement Talk & Shortlist Update — {drv.title.split('—')[0].strip()}",
                    message="Please carry two copies of your verified resume and college ID to Seminar Hall A.",
                    urgency=lrng.choice(["normal", "important", "urgent"]),
                ))
                bump("drive_announcements")

        cohort_specs = [
            ("Top CS/IT Achievers (CGPA >= 8.0)", {"min_cgpa": 8.0, "departments": ["CS", "IT"]}),
            ("All Eligible Graduating Batch 2026", {"min_cgpa": 6.0, "semester": 8}),
            ("AI & Data Science Talent Pool", {"departments": ["AIDS", "CS"], "min_cgpa": 7.0}),
            ("Core Engineering Cohort (ECE/EEE/ME)", {"departments": ["ECE", "EEE", "ME"], "min_cgpa": 6.2}),
        ]
        for idx, (cname, criteria) in enumerate(cohort_specs):
            coh_id = demo_id(f"cohort:{idx}")
            if await db.get(StudentCohort, coh_id) is None:
                matched = [
                    str(st.id) for st, dcode, cg in students_meta
                    if cg >= criteria.get("min_cgpa", 0)
                    and (not criteria.get("departments") or dcode in criteria["departments"])
                ]
                db.add(StudentCohort(
                    id=coh_id,
                    name=cname,
                    description=f"Auto-curated synthetic placement cohort ({len(matched)} students).",
                    created_by=tpo_user.id,
                    criteria=criteria,
                    student_ids=matched[:120],
                    student_count=len(matched),
                ))
                bump("student_cohorts")

        survey_specs = [
            ("Campus Placement Experience Survey 2026", "placement_experience", "placed_students"),
            ("Pre-Placement Training & Prep Hub Feedback", "training_feedback", "all_students"),
            ("Mock Assessment & Quiz Center Satisfaction", "general_satisfaction", "all_students"),
        ]
        for s_i, (stitle, stype, saud) in enumerate(survey_specs):
            sid = demo_id(f"survey:{s_i}")
            if await db.get(FeedbackSurvey, sid) is None:
                db.add(FeedbackSurvey(
                    id=sid,
                    title=stitle,
                    description="Institutional placement cell feedback survey.",
                    survey_type=stype,
                    target_audience=saud,
                    is_anonymous=True,
                    is_active=True,
                    created_by=tpo_user.id,
                ))
                bump("feedback_surveys")
                for q_i in range(3):
                    db.add(SurveyQuestion(
                        id=demo_id(f"survey_q:{s_i}:{q_i}"),
                        survey_id=sid,
                        question_text=f"Rate satisfaction with placement process dimension #{q_i + 1}",
                        question_type="rating",
                        order_index=q_i,
                    ))
                    bump("survey_questions")
                for r_i in range(15):
                    lrng = det_rng(f"surv:{s_i}:{r_i}")
                    st, _, _ = students_meta[(s_i * 20 + r_i) % len(students_meta)]
                    db.add(SurveyResponse(
                        id=demo_id(f"survey_r:{s_i}:{r_i}"),
                        survey_id=sid,
                        student_id=st.id,
                        answers={"q0": lrng.randint(4, 5), "q1": lrng.randint(3, 5), "q2": lrng.randint(4, 5)},
                        overall_rating=lrng.randint(4, 5),
                        additional_comments="Helpful mock drives and prompt TPO updates.",
                    ))
                    bump("survey_responses")

        trend_skills = ["Python", "SQL", "React", "AWS", "Docker", "Kubernetes", "Machine Learning",
                        "Data Structures", "System Design", "FastAPI", "TypeScript", "Java",
                        "Spring Boot", "PyTorch", "NLP", "PostgreSQL", "Git", "REST API",
                        "Microservices", "Tableau", "Apache Spark", "CI/CD", "Go", "Linux"]
        existing_trends = set(
            (r[0], r[1]) for r in (await db.execute(select(IndustrySkillTrend.skill_id, IndustrySkillTrend.period))).all()
        )
        for sk_n in trend_skills:
            sk = skill_map.get(sk_n.lower())
            if not sk or (sk.id, "2026-Q1") in existing_trends:
                continue
            lrng = det_rng(f"trend:{sk.normalized_name}")
            db.add(IndustrySkillTrend(
                id=demo_id(f"trend:{sk.normalized_name}:2026-Q1"),
                skill_id=sk.id,
                period="2026-Q1",
                demand_count=lrng.randint(14, 42),
                demand_percentage=Decimal(str(round(lrng.uniform(28.0, 84.0), 2))),
                growth_rate=Decimal(str(round(lrng.uniform(-4.0, 29.5), 2))),
            ))
            bump("industry_skill_trends")

        audit_actions = [
            ("DRIVE_CREATE", "PlacementDrive"),
            ("SHORTLIST_GENERATED", "PlacementDrive"),
            ("OFFER_RECORDED", "Application"),
            ("EXAM_UPLOAD_PROCESSED", "ExamUpload"),
            ("STUDENT_BULK_MIGRATION", "Student"),
            ("ACCREDITATION_REPORT_EXPORTED", "AccreditationReport"),
        ]
        for a_i in range(40):
            aid = demo_id(f"audit:{a_i}")
            if await db.get(AuditLog, aid) is None:
                act, ent = audit_actions[a_i % len(audit_actions)]
                db.add(AuditLog(
                    id=aid,
                    user_id=tpo_user.id if a_i % 3 != 0 else admin_user.id,
                    action=act,
                    entity_type=ent,
                    entity_id=f"demo-{a_i}",
                    details={"synthetic": True, "batch": "phase3_demo"},
                    ip_address="127.0.0.1",
                    created_at=base_ref_dt - timedelta(hours=a_i * 2),
                ))
                bump("audit_logs")

        for n_i in range(30):
            nid = demo_id(f"notif:{n_i}")
            if await db.get(Notification, nid) is None:
                lrng = det_rng(f"notif:{n_i}")
                st, _, _ = students_meta[n_i % 10]
                db.add(Notification(
                    id=nid,
                    user_id=st.id,
                    type=lrng.choice(["DRIVE_OPEN", "SHORTLIST_UPDATE", "ASSESSMENT_RESULT"]),
                    title=lrng.choice(["New Campus Drive Open", "Shortlist Published", "Assessment Readiness Updated"]),
                    message="Check your placement portal for updated eligibility and schedule details.",
                    link="/student/drives",
                    priority="normal",
                    is_read=(n_i % 3 == 0),
                    created_at=base_ref_dt - timedelta(hours=n_i * 4),
                ))
                bump("notifications")

        await db.commit()

    return added


def main() -> None:
    counts = asyncio.run(seed_demo())
    total = sum(counts.values())
    print(f"Phase 3 synthetic seed complete. Total new rows inserted: {total}")
    for k in sorted(counts):
        print(f"  {k}: +{counts[k]}")


if __name__ == "__main__":
    main()
