from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError, StatementError

from common.db import models as m
from common.db.session import sqlalchemy_url
from worker.contracts.diagnosis import FixGroup, Grade, SignalScore
from worker.contracts.dna import DnaSource, PaletteColor, StyleDna
from worker.contracts.guards import GuardKind, GuardResult
from worker.contracts.selection import Locks, RefAttr
from worker.contracts.style import Density, FontClass, RadiusGrade, ShadowGrade, StyleVector, Temperature
from worker.contracts.tokens import Cause, CauseType, TokenRole, Variant

TABLES = {
    "projects", "snapshots", "diagnoses", "style_dnas", "selections",
    "restyles", "guard_checks", "changes", "exports",
}  # fmt: skip


def test_sqlalchemy_url():
    assert sqlalchemy_url("postgresql://u:p@h/d") == "postgresql+psycopg://u:p@h/d"
    assert sqlalchemy_url("postgres://u:p@h/d") == "postgresql+psycopg://u:p@h/d"


def test_migration_creates_all_tables(db_engine):
    assert TABLES <= set(inspect(db_engine).get_table_names())


def _project(db) -> m.Project:
    p = m.Project(source_type="url", source_url="https://example.com")
    db.add(p)
    db.flush()
    return p


def _snapshot(db, p) -> m.Snapshot:
    s = m.Snapshot(project_id=p.id, viewport="desktop", dom_path="a", styles_path="b", screenshot_path="c")
    db.add(s)
    db.flush()
    return s


def test_snapshot_expires_in_24h(db):
    s = _snapshot(db, _project(db))
    left = s.expires_at - datetime.now(UTC)
    assert timedelta(hours=23, minutes=59) < left <= timedelta(hours=24)


def test_jsonb_roundtrip_returns_contract_models(db):
    p = _project(db)
    snap = _snapshot(db, p)
    sig = SignalScore(
        id="S01", name="보라·인디고 주색", area="color", grade=Grade.P0, weight=10,
        group=FixGroup.REMOVABLE, strength=0.5, score=5, selectors=["html > body > a"],
    )  # fmt: skip
    db.add(
        m.Diagnosis(
            project_id=p.id,
            snapshot_id=snap.id,
            total_score=5,
            removable_score=5,
            pattern_count=1,
            pattern_level="low",
            signals=[sig],
        )  # fmt: skip
    )
    dna = StyleDna(source=DnaSource.URL, palette=[PaletteColor(hex="#112233", role="primary", area=0.3)])
    db.add(m.StyleDnaRow(project_id=p.id, source_type="url", dna=dna))
    sel = m.Selection(
        project_id=p.id,
        locks=Locks(colors=["#ff0000"]),
        reference_attrs=[RefAttr.COLOR],
        reference_strength=60,
    )
    db.add(sel)
    db.flush()

    variant = Variant(
        label="balanced", probability=0.4,
        tokens={TokenRole.PRIMARY: "#1f6f5c"},
        causes={TokenRole.PRIMARY: [Cause(type=CauseType.SIGNAL, id="S01")]},
    )  # fmt: skip
    vec = StyleVector(
        accent_hue=160, temperature=Temperature.COOL, font_class=FontClass.SERIF,
        radius=RadiusGrade.SOFT, shadow=ShadowGrade.NONE, density=Density.NORMAL,
    )  # fmt: skip
    r = m.Restyle(
        project_id=p.id, selection_id=sel.id, variant=2, label="balanced", token_plan=variant,
        style_vector=vec, prompt_version="token_plan.v1", model_version="test-model",
    )  # fmt: skip
    r.guard_checks.append(
        m.GuardCheck(
            kind="preservation",
            passed=False,
            result=GuardResult(kind=GuardKind.PRESERVATION, passed=False, reasons=["IoU 0.7"]),
        )
    )
    r.changes.append(
        m.Change(cause_type="signal", cause_id="S01", selector="a", property="color", before="x", after="y")
    )
    db.add(r)
    db.flush()
    db.expire_all()

    got = db.scalars(select(m.Diagnosis)).one()
    assert isinstance(got.signals[0], SignalScore) and got.signals[0].selectors == ["html > body > a"]
    assert isinstance(db.scalars(select(m.StyleDnaRow)).one().dna, StyleDna)
    got_sel = db.get(m.Selection, sel.id)
    assert got_sel.locks.colors == ["#ff0000"] and got_sel.reference_attrs == [RefAttr.COLOR]
    got_r = db.get(m.Restyle, r.id)
    assert got_r.token_plan.tokens[TokenRole.PRIMARY] == "#1f6f5c"
    assert got_r.style_vector.font_class == FontClass.SERIF
    assert got_r.guard_checks[0].result.reasons == ["IoU 0.7"]
    assert got_r.changes[0].cause_id == "S01"


def test_invalid_jsonb_rejected_before_db(db):
    p = _project(db)
    with pytest.raises(
        StatementError, match="extra_forbidden"
    ):  # FR-10: DNA에 로고 같은 필드는 저장될 수 없다
        db.add(
            m.StyleDnaRow(
                project_id=p.id, source_type="url", dna={"source": "url", "palette": [], "logo": "x"}
            )
        )
        db.flush()


@pytest.mark.parametrize(
    "row",
    [
        lambda pid, sid: m.Snapshot(
            project_id=pid, viewport="tablet", dom_path="a", styles_path="b", screenshot_path="c"
        ),
        lambda pid, sid: m.Selection(project_id=pid, mood="neon"),
        lambda pid, sid: m.Selection(project_id=pid, reference_strength=50),
    ],
)
def test_check_constraints(db, row):
    p = _project(db)
    db.add(row(p.id, None))
    with pytest.raises(IntegrityError):
        db.flush()


def test_variant_range_and_uniqueness(db):
    p = _project(db)
    sel = m.Selection(project_id=p.id)
    db.add(sel)
    db.flush()
    plan = Variant(label="bold", probability=0.2, tokens={}, causes={})

    def restyle(v):
        return m.Restyle(
            project_id=p.id,
            selection_id=sel.id,
            variant=v,
            label="bold",
            token_plan=plan,
            prompt_version="v",
            model_version="m",
        )

    db.add(restyle(4))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_deleting_project_cascades(db):
    p = _project(db)
    _snapshot(db, p)
    sel = m.Selection(project_id=p.id)
    db.add(sel)
    db.flush()
    db.delete(p)
    db.flush()
    assert db.scalars(select(m.Snapshot)).all() == []
    assert db.scalars(select(m.Selection)).all() == []
