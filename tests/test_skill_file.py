"""AI 도구용 스킬 파일 (#53, FR-21: 확정 토큰과 '피할 것' 목록 포함)."""

import yaml

from worker.skill_file import avoid_lists, build_design_md, build_skill_md, css_var
from worker.utils.config import load_yaml

TOKENS = {
    "color": {
        "primary": {"$type": "color", "$value": "#1f6f5c"},
        "background": {"$type": "color", "$value": "#fbfaf7"},
    },
    "font": {"heading": {"$type": "fontFamily", "$value": "'Gowun Batang', serif"}},
    "radius": {"card": {"$type": "dimension", "$value": "6px"}},
    "shadow": {"card": {"$type": "shadow", "$value": "0 1px 2px rgba(0,0,0,.08)"}},
}


def test_skill_md_has_frontmatter_tokens_and_avoid_lists():
    md = build_skill_md(TOKENS, "balanced")
    front = yaml.safe_load(md.split("---")[1])
    assert front["name"] == "site-style" and "디자인 토큰" in front["description"]
    for value in ("#1f6f5c", "#fbfaf7", "'Gowun Batang', serif", "6px", "0 1px 2px rgba(0,0,0,.08)"):
        assert value in md
    assert "`--color-primary`" in md
    # 17개 신호 전부와 새 클리셰 군집 전부
    for sid, spec in load_yaml("signals.yaml")["signals"].items():
        assert f"{sid} {spec['name']}" in md
    for cluster in load_yaml("cliches.yaml")["clusters"].values():
        assert cluster["name"] in md


def test_avoid_lists_follow_config():
    signals, clusters = avoid_lists()
    assert len(signals) == len(load_yaml("signals.yaml")["signals"]) >= 17
    assert len(clusters) == len(load_yaml("cliches.yaml")["clusters"])


def test_design_md_css_variables_and_order():
    md = build_design_md(TOKENS, "bold")
    css = md.split("```css")[1].split("```")[0]
    assert "  --color-primary: #1f6f5c;" in css and "  --radius-card: 6px;" in css
    # 색 → 글꼴 → 모서리 → 그림자 순서
    assert md.index("## 색") < md.index("## 글꼴") < md.index("## 모서리") < md.index("## 그림자")
    assert css_var("color.text-muted") == "--color-text-muted"


def test_table_cells_are_escaped_and_empty_tokens_ok():
    md = build_skill_md({"font": {"body": {"$value": "A|B"}}}, "x")
    assert r"A\|B" in md
    assert "확정된 토큰이 없습니다" in build_skill_md({}, "x")
    assert ":root {\n}" in build_design_md({}, "x")
