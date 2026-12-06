"""
Department scoping for faculty and HODs.

TPO and admin users work across the whole institution. Faculty and HODs may only see
student-level data and department dashboards for their own department.
"""

import uuid
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

DEPARTMENT_SCOPED_ROLES = ("faculty", "hod")


async def get_scoped_department(db: AsyncSession, user):
    """Return the Department a faculty/HOD user is limited to, or None for unrestricted roles.

    Raises 403 for a faculty/HOD account that has no department on record.
    """
    if getattr(user, "role", None) not in DEPARTMENT_SCOPED_ROLES:
        return None
    from app.models.user import Faculty, Department

    fac = await db.get(Faculty, user.id)
    dept = await db.get(Department, fac.department_id) if fac and fac.department_id else None
    if dept is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your faculty account is not linked to a department",
        )
    return dept


async def scoped_department_code(db: AsyncSession, user, requested_code: Optional[str]) -> Optional[str]:
    """Resolve the department code a request may use.

    Faculty/HOD: their own code; asking for another department is refused (403).
    TPO/admin: the requested code unchanged (may be None = all departments).
    """
    dept = await get_scoped_department(db, user)
    if dept is None:
        return requested_code
    if requested_code and requested_code.strip().upper() != (dept.code or "").upper():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view data for your own department",
        )
    return dept.code


async def ensure_student_in_scope(db: AsyncSession, user, student_id: uuid.UUID) -> None:
    """403 unless the user may see this student's data (faculty/HOD: same department only)."""
    dept = await get_scoped_department(db, user)
    if dept is None:
        return
    from app.models.user import Student

    student_dept_id = (await db.execute(
        select(Student.department_id).where(Student.id == student_id)
    )).scalar_one_or_none()
    if student_dept_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    if student_dept_id != dept.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only access students in your own department",
        )
