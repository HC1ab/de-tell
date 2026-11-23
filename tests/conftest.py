"""공통 픽스처.

- tree_from_html: HTML 조각 → 실제 Chromium 스타일 트리 (신호 검사기 테스트용, 예시는 CONTRIBUTING.md)
- db_engine / db: 테스트 전용 PostgreSQL DB (마이그레이션 적용됨). DB가 없으면 건너뛴다.
  로컬에서는 `docker compose up -d postgres` 후 실행. CI는 REQUIRE_DB_TESTS=1이라 건너뛰지 않는다.
"""

from __future__ import annotations

import os
import uuid

import pytest

from worker.collector.schema import DESKTOP, MOBILE, StyleTree, Viewport


@pytest.fixture(scope="session")
def db_engine():
    import psycopg
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url

    from common.db.session import sqlalchemy_url
    from common.settings import get_settings

    base = make_url(sqlalchemy_url(get_settings().database_url))
    admin_dsn = base.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False)
    name = f"detell_test_{uuid.uuid4().hex[:8]}"
    try:
        with psycopg.connect(admin_dsn, autocommit=True, connect_timeout=3) as conn:
            conn.execute(f'CREATE DATABASE "{name}"')
    except psycopg.OperationalError as exc:
        if os.environ.get("REQUIRE_DB_TESTS"):
            raise
        pytest.skip(f"PostgreSQL 없음 (docker compose up -d postgres): {exc}")

    url = base.set(database=name).render_as_string(hide_password=False)
    cfg = Config("alembic.ini")
    cfg.attributes["url"] = url
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    try:
        yield engine
    finally:
        engine.dispose()
        with psycopg.connect(admin_dsn, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def db(db_engine):
    """테스트마다 롤백되는 세션."""
    from sqlalchemy.orm import Session

    conn = db_engine.connect()
    tx = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        tx.rollback()
        conn.close()


@pytest.fixture(scope="session")
def _browser():
    """세션 전체가 공유하는 Chromium. Playwright를 직접 시작하는 코드는 browser=_browser로 넘겨받게 한다."""
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:
            if "Executable doesn't exist" in str(exc):
                pytest.skip("Chromium 미설치: python -m playwright install chromium")
            raise
        yield browser
        browser.close()


@pytest.fixture
def tree_from_html(_browser):
    """HTML 문자열을 실제 Chromium으로 렌더해 스타일 트리를 만든다. mobile=True면 390px."""
    from worker.collector.snapshot import extract_tree

    def make(html: str, *, mobile: bool = False) -> StyleTree:
        vp: Viewport = MOBILE if mobile else DESKTOP
        ctx = _browser.new_context(
            viewport={"width": vp.width, "height": vp.height}, device_scale_factor=1, is_mobile=vp.is_mobile
        )
        try:
            page = ctx.new_page()
            if "<html" not in html.lower():
                html = f'<!doctype html><html lang="ko"><head><meta name="viewport" content="width=device-width"></head><body>{html}</body></html>'
            page.set_content(html, wait_until="load")
            return extract_tree(page, vp, "about:test")
        finally:
            ctx.close()

    return make
