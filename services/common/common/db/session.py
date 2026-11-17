"""DB 엔진과 세션."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from common.settings import get_settings


def sqlalchemy_url(url: str) -> str:
    """'postgresql://…' → psycopg 3 드라이버를 쓰는 'postgresql+psycopg://…'."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


@cache
def get_engine(url: str | None = None) -> Engine:
    return create_engine(sqlalchemy_url(url or get_settings().database_url), pool_pre_ping=True)


def session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    return sessionmaker(bind=engine or get_engine(), expire_on_commit=False)


@contextmanager
def session_scope(engine: Engine | None = None) -> Iterator[Session]:
    """워커용. 블록이 끝나면 커밋, 예외가 나면 롤백."""
    session = session_factory(engine)()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Iterator[Session]:
    """FastAPI 의존성: `db: Session = Depends(get_db)`."""
    with session_scope() as s:
        yield s
