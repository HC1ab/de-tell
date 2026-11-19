"""참고 디자인 API (#29). DB가 없으면 건너뛴다 (tests/conftest.py db 픽스처).

API는 작업을 넣기 전에 주소를 DNS로 확인한다 (validate_url). 그래서 테스트 주소는 실제로 해석되는 example.com을 쓴다.
"""

from contextlib import contextmanager

import pytest
from fakeredis import FakeStrictRedis
from fastapi.testclient import TestClient
from rq import Queue

from api import deps
from api.main import app
from common.db import models as m
from worker import tasks
from worker.collector.snapshot import CollectError
from worker.contracts.dna import DnaSource, PaletteColor, StyleDna
from worker.contracts.style import FontClass, RadiusGrade

DNA = StyleDna(
    source=DnaSource.URL,
    palette=[PaletteColor(hex="#f6f1e7", role="background", area=0.8)],
    font_class=FontClass.SERIF,
    font_candidates=["Gowun Batang"],
    radius=RadiusGrade.ROUND,
)


class _Snap:
    final_url = "https://example.com/ref/"
    captures = {"desktop": type("C", (), {"tree": None})()}


@pytest.fixture
def client(db, monkeypatch):
    redis = FakeStrictRedis()

    @contextmanager
    def same_session():
        yield db
        db.flush()

    monkeypatch.setattr(tasks, "session_scope", same_session)
    monkeypatch.setattr(tasks, "capture_url", lambda url, **_: _Snap())
    monkeypatch.setattr(tasks, "extract_from_tree", lambda tree: DNA)
    app.dependency_overrides[deps.get_db] = lambda: db
    app.dependency_overrides[deps.get_redis] = lambda: redis
    app.dependency_overrides[deps.get_queues] = lambda: (
        lambda name: Queue(name, connection=redis, is_async=False)
    )
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def project(db):
    p = m.Project(source_type="url", source_url="https://mine.example.com")
    db.add(p)
    db.flush()
    return p


def test_reference_url_creates_dna(client, project):
    r = client.post(f"/api/projects/{project.id}/reference", json={"url": "https://example.com/ref"})
    assert r.status_code == 202, r.text
    job = client.get(r.json()["url"]).json()
    assert job["status"] == "finished"
    dna_id = job["result"]["style_dna_id"]

    got = client.get(f"/api/style-dnas/{dna_id}").json()
    assert got["source_type"] == "url" and got["source_url"] == "https://example.com/ref/"
    assert got["dna"]["font_class"] == "serif" and not got["confirmed_by_user"]


def test_patch_and_confirm(client, project, db):
    row = m.StyleDnaRow(project_id=project.id, source_type="url", dna=DNA)
    db.add(row)
    db.flush()
    r = client.patch(
        f"/api/style-dnas/{row.id}",
        json={"font_class": "sans", "font_candidates": ["Gowun Dodum"], "radius": 1, "confirmed": True},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["confirmed_by_user"] and body["dna"]["confirmed_by_user"]
    assert body["dna"]["font_class"] == "sans" and body["dna"]["radius"] == 1
    assert body["dna"]["palette"][0]["hex"] == "#f6f1e7"  # 보내지 않은 필드는 그대로


def test_patch_rejects_layout_fields_and_paid_fonts(client, project, db):
    row = m.StyleDnaRow(project_id=project.id, source_type="url", dna=DNA)
    db.add(row)
    db.flush()
    assert client.patch(f"/api/style-dnas/{row.id}", json={"logo": "x.png"}).status_code == 422
    r = client.patch(f"/api/style-dnas/{row.id}", json={"font_candidates": ["Helvetica Now"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "FONT_NOT_FREE"


def test_reference_errors(client, project, monkeypatch):
    assert client.post(f"/api/projects/{project.id}/reference", json={"url": "ftp://x"}).status_code == 400

    def login_page(url, **_):
        raise CollectError("LOGIN_REQUIRED", "로그인이 필요한 페이지는 수집하지 않습니다.")

    monkeypatch.setattr(tasks, "capture_url", login_page)
    r = client.post(f"/api/projects/{project.id}/reference", json={"url": "https://example.com/login"})
    job = client.get(r.json()["url"]).json()
    assert job["status"] == "failed" and job["error"]["code"] == "LOGIN_REQUIRED"


def test_unknown_project(client):
    r = client.post(
        "/api/projects/00000000-0000-0000-0000-000000000000/reference", json={"url": "https://example.com"}
    )
    assert r.status_code == 404


def test_reference_screenshots(client, project, monkeypatch):
    from common import storage

    store: dict[str, bytes] = {}
    monkeypatch.setattr(storage, "put_object", lambda key, data, ctype: store.setdefault(key, data) and key)
    monkeypatch.setattr(storage, "get_object", lambda key: store[key])
    monkeypatch.setattr(
        tasks,
        "extract_from_screenshots",
        lambda images: DNA.model_copy(update={"source": DnaSource.SCREENSHOT}),
    )
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 10
    files = [("files", ("a.png", png, "image/png")), ("files", ("b.png", png, "image/png"))]
    r = client.post(f"/api/projects/{project.id}/reference/screenshots", files=files)
    assert r.status_code == 202, r.text
    assert all(k.startswith(f"originals/{project.id}/reference-") for k in store)  # 24시간 수명 규칙 대상
    job = client.get(r.json()["url"]).json()
    assert job["status"] == "finished"
    got = client.get(f"/api/style-dnas/{job['result']['style_dna_id']}").json()
    assert got["source_type"] == "screenshot"

    bad = [("files", ("a.gif", b"GIF89a", "image/gif"))]
    assert client.post(f"/api/projects/{project.id}/reference/screenshots", files=bad).status_code == 400
    too_many = [("files", (f"{i}.png", png, "image/png")) for i in range(4)]
    assert client.post(f"/api/projects/{project.id}/reference/screenshots", files=too_many).status_code == 400
