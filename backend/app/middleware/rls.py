import re
import uuid
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from app.core.security import decode_token
from app.core.logging_config import logger

# Paths where we enforce UUID matching for students (covers sub-resources too; public-profile is exempted)
STUDENT_BLOCKED_PATH_PATTERNS = [
    r"^/api/v1/students/(?P<uuid_segment>[0-9a-fA-F\-]{36})(?:/.*)?$",
]
PUBLIC_STUDENT_SUBPATH_RE = re.compile(r"^/api/v1/students/[0-9a-fA-F\-]{36}/public-profile/?$")

COMPILED_PATTERNS = [re.compile(p) for p in STUDENT_BLOCKED_PATH_PATTERNS]

class RowLevelSecurityMiddleware(BaseHTTPMiddleware):
    """
    Blocks students from touching /students/{id} (and sub-resources) of other users.

    The authorization decision is made first; the downstream app is invoked exactly
    once, OUTSIDE of any try/except. (Previously call_next() ran inside a broad
    `except Exception: pass`, so an error raised by an endpoint caused the request
    to be executed a second time.)
    """

    async def dispatch(self, request: Request, call_next):
        denied_uuid = self._denied_target(request)
        if denied_uuid is None:
            return await call_next(request)

        user_id, path_uuid, path = denied_uuid
        logger.warning(
            "UNAUTHORIZED_ACCESS_ATTEMPT",
            actor_id=str(user_id),
            attempted_path=path,
            path_uuid=path_uuid,
        )
        from app.core.database import async_sessionmaker_db
        from app.core.audit import record_audit_event
        try:
            async with async_sessionmaker_db() as db:
                await record_audit_event(
                    db=db,
                    actor_id=user_id,
                    event_type="UNAUTHORIZED_ACCESS_ATTEMPT",
                    resource_type="Route",
                    resource_id=path_uuid,
                    details={"path": path},
                    ip_address=request.client.host if request.client else None,
                )
                await db.commit()
        except Exception:
            pass  # audit failure must NEVER turn the intended 403 into a 500

        return JSONResponse(
            status_code=403,
            content={"detail": "Forbidden: You cannot access resources belonging to other users."},
        )

    @staticmethod
    def _denied_target(request: Request):
        """Return (token_uuid, path_uuid, path) when the request must be blocked, else None."""
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            return None
        token = auth_header.split(" ", 1)[1]
        try:
            payload = decode_token(token)
        except Exception:
            return None  # bad token: let the normal auth dependencies reject it
        if payload.get("type") != "access" or payload.get("role") != "student":
            return None
        path = request.url.path
        if PUBLIC_STUDENT_SUBPATH_RE.match(path):
            return None
        try:
            token_uuid = uuid.UUID(str(payload.get("sub")))
        except (ValueError, TypeError):
            return None
        for pattern in COMPILED_PATTERNS:
            match = pattern.match(path)
            if not match:
                continue
            path_uuid = match.group("uuid_segment")
            try:
                target_uuid = uuid.UUID(path_uuid)
            except (ValueError, TypeError):
                continue
            if target_uuid != token_uuid:
                return token_uuid, path_uuid, path
        return None
