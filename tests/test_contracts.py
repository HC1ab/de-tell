import importlib

import pytest
from pydantic import ValidationError

from worker.contracts.dna import DnaSource, PaletteColor, StyleDna
from worker.contracts.selection import Locks, RefAttr, Selection
from worker.contracts.tokens import Token, TokenRole, TokenSet


def test_reference_strength_rules():
    Selection(reference_attrs=[RefAttr.COLOR], reference_strength=90)
    with pytest.raises(ValidationError):  # 글꼴은 60% 이상
        Selection(reference_attrs=[RefAttr.FONT], reference_strength=30)
    with pytest.raises(ValidationError):  # 세 속성 모두면 상한 60%
        Selection(reference_attrs=list(RefAttr), reference_strength=90)
    with pytest.raises(ValidationError):  # 30·60·90만
        Selection(reference_attrs=[RefAttr.SHAPE], reference_strength=50)


def test_color_fixed():
    assert not Selection().color_fixed
    assert Selection(locks=Locks(colors=["#123456"])).color_fixed
    assert Selection(main_color="#ff0000").color_fixed
    assert Selection(reference_attrs=[RefAttr.COLOR], reference_strength=30).color_fixed


def test_dna_has_no_layout_or_asset_fields():
    with pytest.raises(ValidationError):  # FR-10: 배치·로고·이미지·문구 필드는 존재하지 않는다
        StyleDna(source=DnaSource.URL, palette=[], logo="x")
    StyleDna(source=DnaSource.URL, palette=[PaletteColor(hex="#112233", role="primary", area=0.2)])


def test_tokens_to_dtcg():
    ts = TokenSet(
        tokens={
            TokenRole.PRIMARY: Token(role=TokenRole.PRIMARY, type="color", value="#1f6f5c"),
            TokenRole.RADIUS_CARD: Token(role=TokenRole.RADIUS_CARD, type="dimension", value="8px"),
        }
    )
    assert ts.to_dtcg() == {
        "color": {"primary": {"$type": "color", "$value": "#1f6f5c"}},
        "radius": {"card": {"$type": "dimension", "$value": "8px"}},
    }


def test_pipeline_wiring_imports():
    """단계 함수 이름·모듈이 바뀌면 여기서 먼저 깨진다."""
    importlib.import_module("worker.pipeline")
