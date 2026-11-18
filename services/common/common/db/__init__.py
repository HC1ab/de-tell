"""PostgreSQL 모델과 세션 (#6). API와 워커가 함께 쓴다.

    from common.db import models as m
    from common.db.session import session_scope

    with session_scope() as s:
        project = m.Project(source_type="url", source_url="https://example.com")
        s.add(project)

스키마를 바꾸면 마이그레이션을 만든다:  alembic revision --autogenerate -m "설명"
"""
