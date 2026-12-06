"""Tests for Render & Vercel deployment readiness (CORS, health probes, URL config)."""

import re
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import app


def test_cors_origins_parses_csv_json_and_frontend_url():
    s_csv = Settings(
        CORS_ORIGINS="https://a.vercel.app/, https://b.example.com",
        FRONTEND_URL="https://custom.example.com/",
    )
    assert s_csv.allowed_cors_origins == [
        "https://a.vercel.app",
        "https://b.example.com",
        "https://custom.example.com",
    ]

    s_single = Settings(CORS_ORIGINS="https://single.vercel.app")
    assert s_single.allowed_cors_origins == ["https://single.vercel.app"]

    s_json = Settings(CORS_ORIGINS='["https://one.vercel.app", "http://localhost:5173"]')
    assert s_json.allowed_cors_origins == ["https://one.vercel.app", "http://localhost:5173"]


def test_default_cors_regex_allows_localhost_but_not_arbitrary_vercel_sites():
    s = Settings()
    pattern = re.compile(s.CORS_ORIGIN_REGEX)
    # Any attacker can deploy an app on *.vercel.app, so the wildcard is not allowed
    assert not pattern.match("https://placement-portal.vercel.app")
    assert not pattern.match("https://attacker-app.vercel.app")
    assert pattern.match("http://localhost:5173")
    assert pattern.match("http://127.0.0.1:3000")
    assert not pattern.match("https://evil-site.com")


@pytest.mark.asyncio
async def test_root_and_health_endpoints_and_vercel_cors():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for method in ("GET", "HEAD"):
            resp_root = await client.request(method, "/")
            assert resp_root.status_code == 200
            resp_health = await client.request(method, "/health")
            assert resp_health.status_code == 200

        resp_ready = await client.get("/health/ready")
        assert resp_ready.status_code == 200
        assert resp_ready.json()["status"] == "ready"

        # Allowed origins (localhost dev and the deployed Vercel app) get CORS headers...
        for allowed_origin in ("http://localhost:5173", "https://placement-portal-chi-six.vercel.app"):
            preflight = await client.options(
                "/api/v1/health",
                headers={
                    "Origin": allowed_origin,
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert preflight.status_code == 200
            assert preflight.headers.get("access-control-allow-origin") == allowed_origin

        # ...an arbitrary Vercel app does not
        foreign = await client.options(
            "/api/v1/health",
            headers={
                "Origin": "https://someone-else.vercel.app",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert foreign.headers.get("access-control-allow-origin") is None


def test_render_env_skips_heavy_transformer_download(monkeypatch):
    from app.ml.embeddings import SkillEmbedder

    monkeypatch.setenv("RENDER", "true")
    monkeypatch.delenv("ENABLE_TRANSFORMER_EMBEDDINGS", raising=False)
    embedder = SkillEmbedder()
    embedder._load_model()
    assert embedder._model is None
    assert embedder.cosine_similarity("fastapi", "flask") == 0.84


@pytest.mark.asyncio
async def test_restore_demo_accounts_fallback_without_locked_ids(monkeypatch):
    import uuid
    from sqlalchemy import select
    from app import main as app_main
    from app.core.security import hash_password, verify_password
    from app.models.system import SystemSetting
    from app.models.user import User
    from tests.conftest import _TestSession

    monkeypatch.setattr(app_main, "AsyncSessionLocal", _TestSession)
    monkeypatch.setattr(app_main.settings, "ALLOW_DEMO_SEED", True)

    demo_email = f"legacy.lock.{uuid.uuid4().hex[:8]}@ccip.edu"
    prev_config = None
    async with _TestSession() as db:
        db.add(User(
            email=demo_email,
            password_hash=hash_password("locked-random-password"),
            role="tpo",
            first_name="Legacy",
            last_name="Demo",
        ))
        row = await db.get(SystemSetting, 1)
        if row is None:
            db.add(SystemSetting(id=1, config={"demo_accounts_locked": True}))
        else:
            prev_config = dict(row.config) if isinstance(row.config, dict) else {}
            cfg = dict(prev_config)
            cfg["demo_accounts_locked"] = True
            cfg.pop("demo_locked_user_ids", None)
            row.config = cfg
        await db.commit()

    try:
        await app_main._restore_demo_accounts()
        async with _TestSession() as db:
            refreshed = (await db.execute(select(User).where(User.email == demo_email))).scalar_one()
            assert verify_password("tpo123", refreshed.password_hash)
            row = await db.get(SystemSetting, 1)
            assert not (row.config or {}).get("demo_accounts_locked")
    finally:
        async with _TestSession() as db:
            refreshed = (await db.execute(select(User).where(User.email == demo_email))).scalar_one_or_none()
            if refreshed:
                await db.delete(refreshed)
            row = await db.get(SystemSetting, 1)
            if prev_config is None:
                if row:
                    await db.delete(row)
            elif row:
                row.config = prev_config
            await db.commit()
