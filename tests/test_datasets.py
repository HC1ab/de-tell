"""튜닝·테스트 세트 목록 규칙 (#5, PRD 9·13·14.9절)."""

import csv
from pathlib import Path

from worker.contracts.selection import RefAttr, Selection

DATASETS = Path(__file__).resolve().parents[1] / "datasets"


def _rows(name: str) -> list[dict]:
    return list(csv.DictReader((DATASETS / name).open(encoding="utf-8")))


def _norm(url: str) -> str:
    return url.split("?")[0].rstrip("/").lower()


def test_tuning_sites_come_from_korean_ai_30():
    tuning = _rows("tuning_sites.csv")
    ai = {r["id"]: r for r in _rows("korean_sites.csv") if r["group"] == "ai" and r["reserve"] == "0"}
    assert len(tuning) == 10
    for t in tuning:
        assert t["id"] in ai and _norm(t["url"]) == _norm(ai[t["id"]]["url"]), t["id"]
    assert len({t["category"] for t in tuning}) == 10  # 업종이 겹치지 않게 (README '알려진 치우침')


def test_test_sites_are_twenty_and_separate():
    rows = _rows("test_sites.csv")
    main = [r for r in rows if r["reserve"] == "0"]
    assert sum(r["kind"] == "public" for r in main) == 10
    assert sum(r["kind"] == "team" for r in main) == 10
    assert len({r["id"] for r in rows}) == len(rows)

    # 테스트 세트는 튜닝·신호 측정 데이터와 겹치지 않는다 (14.9절)
    known = {_norm(r["url"]) for r in _rows("korean_sites.csv")} | {
        _norm(r["url"]) for r in _rows("tuning_sites.csv")
    }
    urls = [_norm(r["url"]) for r in rows if r["url"]]
    assert not set(urls) & known
    assert len(urls) == len(set(urls))
    for r in rows:
        if r["kind"] == "team":
            assert r["builder"] and r["prompt"], r["id"]
        else:
            assert r["url"].startswith("https://") and r["builder_evidence"], r["id"]


def test_team_sites_spread_across_builders():
    team = [r for r in _rows("test_sites.csv") if r["kind"] == "team"]
    assert len({r["builder"] for r in team}) == len(team)  # 빌더마다 하나 (Lovable 쏠림 보완)


def test_reference_cases_are_valid_selections():
    cases = _rows("reference_cases.csv")
    sites = {r["id"] for r in _rows("test_sites.csv")}
    assert len(cases) == 10
    assert {c["input"] for c in cases} == {"url", "screenshot"}
    all_three_at_60 = 0
    for c in cases:
        assert c["site_id"] in sites, c["case_id"]
        attrs = [RefAttr(a) for a in c["attrs"].split("|")]
        sel = Selection(reference_attrs=attrs, reference_strength=int(c["strength"]))  # 10.2절 규칙 검증
        if len(set(sel.reference_attrs)) == 3 and sel.reference_strength == 60:
            all_three_at_60 += 1
    assert all_three_at_60 >= 1  # 13절: 세 속성 모두 60% 포함
    # 참고 사이트는 테스트 대상 사이트와 겹치지 않는다
    assert not {_norm(c["reference"]) for c in cases} & {
        _norm(r["url"]) for r in _rows("test_sites.csv") if r["url"]
    }
