"""PostgreSQL 테이블 (PRD 14.3절).

jsonb 컬럼은 worker.contracts 모델로 검증된다 (PydanticJSONB). 표:

| 테이블 | jsonb 컬럼 → 계약 모델 |
| --- | --- |
| diagnoses | signals → list[SignalScore], verdict → Verdict |
| style_dnas | dna → StyleDna |
| selections | locks → Locks, reference_attrs → list[RefAttr] |
| restyles | token_plan → Variant, style_vector → StyleVector |
| guard_checks | result → GuardResult |

원본 데이터(snapshots)는 24시간 뒤 삭제한다 (expires_at, #21). 프로젝트를 지우면 딸린 행도 모두 지워진다.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from common.db.types import PydanticJSONB
from worker.contracts.diagnosis import PatternLevel, SignalDelta, SignalScore, Verdict
from worker.contracts.dna import StyleDna
from worker.contracts.guards import GuardKind, GuardResult
from worker.contracts.selection import Locks, Mood, Preset, RefAttr, Strength
from worker.contracts.style import StyleVector
from worker.contracts.tokens import CauseType, Variant

ORIGINAL_TTL = timedelta(hours=24)  # PRD 13절: 원본 스크린샷·HTML 24시간 후 삭제

# 제약 조건 이름을 고정해 마이그레이션이 DB마다 같은 이름을 쓰게 한다
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def _in(column: str, values) -> str:
    return f"{column} IN ({', '.join(repr(str(v)) for v in values)})"


def _expires() -> datetime:
    return datetime.now(UTC) + ORIGINAL_TTL


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class _Id:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)


class _Created:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def _fk(table: str) -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey(f"{table}.id", ondelete="CASCADE"), index=True)


SOURCE_TYPES = ("url", "zip", "screenshot")
VIEWPORTS = ("desktop", "mobile")


class Project(_Id, _Created, Base):
    __tablename__ = "projects"
    __table_args__ = (CheckConstraint(_in("source_type", SOURCE_TYPES), name="source_type"),)

    source_type: Mapped[str] = mapped_column(String(16))
    source_url: Mapped[str | None] = mapped_column(Text)
    # 원본(스냅샷 파일·업로드 zip)을 24시간 정리로 지운 시각 (#21). 지워졌으면 다시 수집해야 한다
    originals_purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    snapshots: Mapped[list[Snapshot]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )


class Snapshot(_Id, _Created, Base):
    """뷰포트 하나의 수집 결과. 파일 본문은 객체 저장소에 두고 경로만 저장한다."""

    __tablename__ = "snapshots"
    __table_args__ = (CheckConstraint(_in("viewport", VIEWPORTS), name="viewport"),)

    project_id: Mapped[uuid.UUID] = _fk("projects")
    viewport: Mapped[str] = mapped_column(String(16))
    final_url: Mapped[str | None] = mapped_column(Text)
    http_status: Mapped[int | None] = mapped_column(Integer)
    dom_path: Mapped[str] = mapped_column(Text)
    styles_path: Mapped[str] = mapped_column(Text)
    screenshot_path: Mapped[str] = mapped_column(Text)
    schema_version: Mapped[int] = mapped_column(Integer, default=1)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_expires, index=True)

    project: Mapped[Project] = relationship(back_populates="snapshots")


class Diagnosis(_Id, _Created, Base):
    __tablename__ = "diagnoses"
    __table_args__ = (CheckConstraint(_in("pattern_level", PatternLevel), name="pattern_level"),)

    project_id: Mapped[uuid.UUID] = _fk("projects")
    snapshot_id: Mapped[uuid.UUID] = _fk("snapshots")  # 판정에 쓴 데스크톱 스냅샷
    total_score: Mapped[float] = mapped_column(Float)
    removable_score: Mapped[float] = mapped_column(Float)
    pattern_count: Mapped[int] = mapped_column(Integer)
    pattern_level: Mapped[str] = mapped_column(String(8))
    signals: Mapped[list[SignalScore]] = mapped_column(PydanticJSONB(list[SignalScore]))
    verdict: Mapped[Verdict | None] = mapped_column(
        PydanticJSONB(Verdict), nullable=True
    )  # 'AI 같다' 판정 (#110)


class StyleDnaRow(_Id, _Created, Base):
    """참고 디자인 스타일 DNA. 배치·로고·이미지·문구는 StyleDna 계약에 필드가 없어 저장될 수 없다."""

    __tablename__ = "style_dnas"
    __table_args__ = (CheckConstraint(_in("source_type", ("url", "screenshot")), name="source_type"),)

    project_id: Mapped[uuid.UUID] = _fk("projects")
    source_type: Mapped[str] = mapped_column(String(16))
    source_url: Mapped[str | None] = mapped_column(Text)
    dna: Mapped[StyleDna] = mapped_column(PydanticJSONB(StyleDna))
    confirmed_by_user: Mapped[bool] = mapped_column(Boolean, default=False)


class Selection(_Id, _Created, Base):
    __tablename__ = "selections"
    __table_args__ = (
        CheckConstraint(f"mood IS NULL OR {_in('mood', Mood)}", name="mood"),
        CheckConstraint(f"preset IS NULL OR {_in('preset', Preset)}", name="preset"),
        CheckConstraint(_in("strength", Strength), name="strength"),
        CheckConstraint(
            "reference_strength IS NULL OR reference_strength IN (30, 60, 90)", name="reference_strength"
        ),
    )

    project_id: Mapped[uuid.UUID] = _fk("projects")
    locks: Mapped[Locks] = mapped_column(PydanticJSONB(Locks), default=Locks)
    mood: Mapped[str | None] = mapped_column(String(16))
    main_color: Mapped[str | None] = mapped_column(String(7))
    preset: Mapped[str | None] = mapped_column(String(32))
    reference_dna_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("style_dnas.id", ondelete="SET NULL")
    )
    reference_attrs: Mapped[list[RefAttr]] = mapped_column(PydanticJSONB(list[RefAttr]), default=list)
    reference_strength: Mapped[int | None] = mapped_column(Integer)
    strength: Mapped[str] = mapped_column(String(8), default=Strength.MEDIUM.value)


class Restyle(_Id, _Created, Base):
    """3안 중 한 안."""

    __tablename__ = "restyles"
    __table_args__ = (
        CheckConstraint("variant BETWEEN 1 AND 3", name="variant"),
        UniqueConstraint("selection_id", "variant"),
    )

    project_id: Mapped[uuid.UUID] = _fk("projects")
    selection_id: Mapped[uuid.UUID] = _fk("selections")
    variant: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(16))  # conservative·balanced·bold
    token_plan: Mapped[Variant] = mapped_column(PydanticJSONB(Variant))
    css_patch_path: Mapped[str | None] = mapped_column(Text)
    style_vector: Mapped[StyleVector | None] = mapped_column(PydanticJSONB(StyleVector))
    score_after: Mapped[float | None] = mapped_column(Float)
    # 신호별 수정 전후 (#114). 전후 모두 0인 신호는 없다
    signal_scores: Mapped[list[SignalDelta] | None] = mapped_column(PydanticJSONB(list[SignalDelta]))
    visible: Mapped[bool] = mapped_column(Boolean, default=True)  # 보존 검증·참고 가드 실패 시 False
    prompt_version: Mapped[str] = mapped_column(String(64))
    model_version: Mapped[str] = mapped_column(String(128))

    guard_checks: Mapped[list[GuardCheck]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    changes: Mapped[list[Change]] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class GuardCheck(_Id, _Created, Base):
    __tablename__ = "guard_checks"
    __table_args__ = (CheckConstraint(_in("kind", GuardKind), name="kind"),)

    restyle_id: Mapped[uuid.UUID] = _fk("restyles")
    kind: Mapped[str] = mapped_column(String(16))
    passed: Mapped[bool] = mapped_column(Boolean)
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    result: Mapped[GuardResult] = mapped_column(PydanticJSONB(GuardResult))


class Change(_Id, Base):
    """변경 내역 한 줄 (FR-14)."""

    __tablename__ = "changes"
    __table_args__ = (CheckConstraint(_in("cause_type", CauseType), name="cause_type"),)

    restyle_id: Mapped[uuid.UUID] = _fk("restyles")
    cause_type: Mapped[str] = mapped_column(String(16))
    cause_id: Mapped[str] = mapped_column(String(64))
    selector: Mapped[str] = mapped_column(Text)
    property: Mapped[str] = mapped_column(String(64))
    before: Mapped[str] = mapped_column(Text)
    after: Mapped[str] = mapped_column(Text)


class Export(_Id, _Created, Base):
    __tablename__ = "exports"

    restyle_id: Mapped[uuid.UUID] = _fk("restyles")
    html_path: Mapped[str] = mapped_column(Text)
    patch_path: Mapped[str] = mapped_column(Text)
    tokens_path: Mapped[str] = mapped_column(Text)


SHARE_TTL = timedelta(days=30)  # PRD 13절·FR-22: 공유 링크를 만들면 전후 스크린샷만 30일 보관


def _share_expires() -> datetime:
    return datetime.now(UTC) + SHARE_TTL


class Share(Base):
    """전후 비교 공유 링크 (#52). 로그인 없이 열람하므로 ID는 추측할 수 없는 무작위 토큰이다.

    스크린샷은 shared/{id}/에 복사해 두므로 원본·결과가 24시간 뒤 지워져도 30일 동안 남는다.
    """

    __tablename__ = "shares"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    restyle_id: Mapped[uuid.UUID] = _fk("restyles")
    label: Mapped[str] = mapped_column(String(16))
    viewports: Mapped[list[str]] = mapped_column(PydanticJSONB(list[str]))
    consented_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # '스크린샷 30일 보관' 동의 시각
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_share_expires, index=True)
