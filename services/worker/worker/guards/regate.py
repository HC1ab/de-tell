"""재진단 게이트 (PRD 8절 5단계, FR-17). 담당: #37

수정본에 같은 신호 검사기를 다시 돌려, '없앨 수 있음' 묶음의 P0(S01, S02, S05, S09)가 남으면
retry_signals에 담아 돌려준다. 파이프라인이 그 신호 규칙만 다시 적용한다 (최대 3회, 3분 제한은 pipeline.py).
S10은 완화 규칙 적용 여부만 본다. 잠근 요소의 신호는 대상이 아니다.

- 대상 등급·완화 기준은 config/signals.yaml의 regate 절
- '완화만' 묶음의 대상 등급 신호(S10)는 강도가 mitigated_max_strength를 넘을 때만 다시 적용
- 잠근 요소는 diagnose(locked=...)에서 이미 빠진다
- 잠근 색이 S01 범위(보라·인디고)면 S01은 다시 적용하지 않는다. 잠근 색은 면적·조합색으로 완화만 한다 (8절 S01 규칙)
"""

from worker.collector.schema import StyleTree
from worker.contracts.diagnosis import FixGroup, SignalScore
from worker.contracts.guards import GuardKind, GuardResult
from worker.contracts.selection import Selection
from worker.signals.base import diagnose, load_config
from worker.utils.color import hue_in

DIAGNOSIS_KEY = "diagnosis"


def _locked_purple(selection: Selection, s01_params: dict) -> bool:
    lo, hi, c = s01_params["hue_min"], s01_params["hue_max"], s01_params["chroma_min"]
    return any(hue_in(col, lo, hi, c) for col in selection.locks.colors)


def _needs_retry(s: SignalScore, grades: set[str], mitigated_max: float) -> bool:
    if not s.implemented or s.grade.value not in grades:
        return False
    if s.group == FixGroup.REMOVABLE:
        return s.strength > 0
    if s.group == FixGroup.MITIGATE:
        return s.strength > mitigated_max
    return False


def regate(patched: dict[str, StyleTree], selection: Selection) -> GuardResult:
    cfg = load_config()
    gate = cfg["regate"]
    d = diagnose(patched["desktop"], patched.get("mobile"), locked=selection.locks.selectors, config=cfg)
    skip = {"S01"} if _locked_purple(selection, cfg["signals"]["S01"]["params"]) else set()

    retry, reasons = [], []
    for s in d.signals:
        if not _needs_retry(s, set(gate["retry_grades"]), gate["mitigated_max_strength"]):
            continue
        if s.id in skip:
            reasons.append(f"{s.id} {s.name}: 잠근 색이라 완화만 했습니다")
            continue
        retry.append(s.id)
        detail = f" ({s.note})" if s.note else ""
        reasons.append(f"{s.id} {s.name}이(가) 남아 있습니다{detail}")

    return GuardResult(
        kind=GuardKind.REGATE,
        passed=not retry,
        reasons=reasons,
        retry_signals=retry,
        details={
            "total_score": d.total_score,
            "removable_score": d.removable_score,
            "pattern_level": d.pattern_level.value,
            "remaining": {s.id: round(s.strength, 3) for s in d.signals if s.strength > 0},
            # 수정 후 진단 전체. 파이프라인이 꺼내 VariantResult.diagnosis_after로 옮기고 저장 전에 지운다 (#92-5)
            DIAGNOSIS_KEY: d.model_dump(mode="json"),
        },
    )
