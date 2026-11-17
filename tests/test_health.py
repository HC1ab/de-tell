from fastapi.testclient import TestClient

from api.main import app
from api.routes import health


def _ok() -> None:
    return None


def _fail() -> None:
    raise ConnectionError("down")


def test_health_all_ok(monkeypatch):
    monkeypatch.setattr(health, "CHECKS", {"db": _ok, "redis": _ok, "storage": _ok})
    r = TestClient(app).get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "checks": {"db": "ok", "redis": "ok", "storage": "ok"}}


def test_health_degraded(monkeypatch):
    monkeypatch.setattr(health, "CHECKS", {"db": _ok, "redis": _fail, "storage": _ok})
    r = TestClient(app).get("/api/health")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "degraded"
    assert body["checks"]["redis"] == "error: ConnectionError"
