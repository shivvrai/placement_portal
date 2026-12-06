"""Pydantic schemas — Analytics domain (TPO & Faculty)."""

import uuid
from typing import Optional
from pydantic import BaseModel


class PlacementStatsResponse(BaseModel):
    academic_year: str
    total_students: int
    eligible_students: int = 0
    registered: int
    registered_students: int = 0
    placed: int
    selected_candidates: int = 0
    placement_pct: float
    overall_placement_pct: float = 0.0
    avg_package: Optional[float] = None
    median_package: Optional[float] = None
    highest_package: Optional[float] = None
    companies_visited: int
    active_drives: int = 0
    total_applications: int = 0
    shortlisted_candidates: int = 0
    offers_released: int
    application_status_breakdown: dict[str, int] = {}


class DeptPlacementRow(BaseModel):
    department_code: str
    department_name: str
    total: int
    eligible: int = 0
    placed: int
    offers: int = 0
    placement_pct: float
    avg_package: Optional[float] = None


class MonthlyTrendRow(BaseModel):
    month: str
    placed: int
    offers: int
    applications: int = 0


class RecruiterRow(BaseModel):
    company_name: str
    company: Optional[str] = None
    sector: Optional[str] = None
    offers: int
    unique_hires: int = 0
    avg_ctc: Optional[float] = None
    max_ctc: Optional[float] = None


class PackageBandRow(BaseModel):
    band_label: str   # e.g. "4-7L"
    count: int


class SkillDemandRow(BaseModel):
    skill_name: str
    demand_pct: float
    supply_pct: float
    gap: float


class CurriculumGapRow(BaseModel):
    subject_code: str
    subject_name: str
    semester_number: int
    coverage_pct: float
    demand_score: float
    gap_score: float
    top_missing_skills: list[str] = []


class YoYPlacementRow(BaseModel):
    year: str
    placed: int
    rate: float
    avg_pkg: Optional[float] = None


class SectorPieRow(BaseModel):
    name: str
    value: int
    color: Optional[str] = None


class DeptKpis(BaseModel):
    avg_skill_score: float
    curriculum_coverage: float
    subjects_high_gap: int
    students_at_risk: int


class SkillRadarItem(BaseModel):
    skill: str
    score: float
    benchmark: float


class CoverageDonutItem(BaseModel):
    name: str
    value: float
    color: str


class SubjectGapRankItem(BaseModel):
    subject: str
    gap: float
    dept: str
    sem: int


class BatchSkillItem(BaseModel):
    batch: str
    score: float


class AtRiskStudentItem(BaseModel):
    roll: str
    name: str
    cgpa: float
    skill: float
    risk: str  # 'high' | 'medium'
    id: Optional[uuid.UUID] = None


class DepartmentOverviewResponse(BaseModel):
    department_code: str
    department_name: str
    kpis: DeptKpis
    skill_radar: list[SkillRadarItem] = []
    coverage_donut: list[CoverageDonutItem] = []
    subject_gap_rank: list[SubjectGapRankItem] = []
    batch_skill: list[BatchSkillItem] = []
    at_risk: list[AtRiskStudentItem] = []
    total_at_risk_count: int = 0

