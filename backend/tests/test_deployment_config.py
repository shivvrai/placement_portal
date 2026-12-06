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

        # Allowed origin (localhost dev) gets CORS headers...
        preflight = await client.options(
            "/api/v1/health",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-origin") == "http://localhost:5173"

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
