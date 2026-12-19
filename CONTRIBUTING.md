# 협업 규칙

처음이면 [README](README.md)의 **로컬 실행**부터 따라 하세요. 역할과 전체 이슈 목록은 이슈 #59에 있습니다.

## 내 코드는 어디에

단계 함수는 이미 **빈 함수(stub)로 만들어져 있습니다**. 파일을 열어 `raise NotImplementedError  # TODO(#이슈)`를 채우면 됩니다.
함수 이름과 입출력 타입은 다른 단계가 쓰고 있으니, 바꿔야 하면 아래 '계약 바꾸기'를 따르세요.

| 담당 | 이슈 | 파일 |
| --- | --- | --- |
| 데이터·진단 | #10 | `services/worker/worker/signals/base.py`, `config/signals.yaml` |
| | #11 | `signals/s09_*.py` ~ `s13_*.py` |
| | #12 | `signals/s14_*.py` ~ `s17_*.py` |
| | #37 | `guards/regate.py` |
| 생성·LLM | #14 | `signals/s05_*.py` ~ `s08_*.py` |
| | #25 | `tokens/bind.py`, `tokens/patch.py` |
| | #26 | `planner/plan.py`, `prompts/` |
| | #38 | `rules/sNN_*.py` (신호당 하나), `rules/apply.py`, `config/rules.yaml` |
| 추출·가드 | #16 | `signals/s01_*.py` ~ `s04_*.py` |
| | #17 | `config/presets.yaml`, `fonts.yaml`, `cliches.yaml` |
| | #28 | `guards/preserve.py` |
| | #29·#30·#41 | `reference/from_url.py`, `from_screenshot.py`, `blend.py` |
| | #42·#43·#44 | `guards/diversity.py`, `cliche.py`, `reference.py` |
| 백엔드·수집 | #8·#22 | `collector/` |
| | #35 | `worker/pipeline.py` |
| | #6·#7 | `services/api/` |
| 프론트·기획 | #18~ | `apps/web/` |

경로는 `services/worker/worker/` 기준입니다.

## 공통으로 쓰는 것

- **스타일 트리** (모든 단계의 입력): `worker.collector.schema.StyleTree`, 설명은 [collector/README.md](services/worker/worker/collector/README.md)
- **단계 사이 데이터**: `worker.contracts` (진단, 선택, DNA, 토큰·패치·변경 내역, 스타일 벡터, 가드 결과)
- **색 계산**: `worker.utils.color` (OKLCH, WCAG 대비, CIEDE2000, 투명도 합성, hex)
- **CSS 값 해석**: `worker.utils.css` (px, box-shadow, font-family, 모서리, 카드형 요소 판별)
- **설정값**: `common.settings.get_settings()`. 임계값·배점 같은 숫자는 코드에 박지 말고 `config/*.yaml`에 둡니다

같은 계산이 필요하면 새로 만들기 전에 위 모듈을 먼저 찾아보고, 없으면 거기에 추가하세요.

## 계약 바꾸기

`worker/contracts/`의 모델이나 stub 함수의 이름·입출력을 바꾸면 그걸 쓰는 단계가 깨집니다.

1. PR 설명에 무엇을 왜 바꾸는지 적고
2. 그 모델·함수를 쓰는 단계 담당자를 리뷰어로 넣고
3. `tests/test_contracts.py`의 연결 테스트가 통과하는지 확인합니다

스타일 트리 스키마를 바꾸면 `SCHEMA_VERSION`을 올립니다.

## DB 쓰기와 스키마 바꾸기

- 모델: `common.db.models` (테이블 9개, PRD 14.3절). jsonb 컬럼은 `worker.contracts` 모델로 자동 검증됩니다
- 세션: 워커는 `with session_scope() as s:`, API는 `db: Session = Depends(get_db)`
- 스키마를 바꾸려면 `common/db/models.py`를 고친 뒤

```bash
docker compose up -d postgres
alembic upgrade head
alembic revision --autogenerate -m "무엇을 바꿨는지"
```

생성된 `common/db/migrations/versions/*.py`를 열어 확인하고 함께 커밋합니다. CI가 `alembic check`로 모델과 마이그레이션이 어긋나지 않았는지 봅니다.
DB 테스트는 `db` 픽스처를 쓰면 테스트 전용 DB에서 돌고 끝나면 롤백됩니다.

## 브랜치와 커밋

- `main`에 직접 push하지 않습니다. 항상 브랜치 → PR
- 브랜치 이름: `feat/<이슈번호>-<짧은-설명>` (예: `feat/16-color-signals`), 버그는 `fix/…`
- 커밋 메시지: `feat: 색 신호 검사기 S01~S04 (#16)`처럼 `feat`·`fix`·`chore`·`docs`·`test` 중 하나로 시작

## PR

- 설명에 이슈를 연결합니다. 이슈를 끝내면 `Closes #16`, 일부만 하면 `Refs #16`
- CI(lint·테스트·compose 헬스 체크)가 통과해야 머지합니다
- 리뷰어 1명 이상. 계약을 건드리면 관련 담당자 전원
- 작게 자주 올립니다. 검사기 17개를 한 PR에 넣지 말고 영역별로

## 테스트

```bash
ruff check . && ruff format --check . && pytest
```

- 신호 검사기는 `tests/signals/test_sNN_*.py`에 **양성(잡혀야 함)·음성(잡히면 안 됨)** HTML을 둘 다 넣습니다
- HTML 조각을 스타일 트리로 바꿀 때는 `tree_from_html` 픽스처를 씁니다 ([tests/conftest.py](tests/conftest.py))

```python
from worker.signals.base import CheckContext, load_config
from worker.signals.s02_gradient import check


def test_s02_text_gradient(tree_from_html):
    tree = tree_from_html('<h1 style="background:linear-gradient(red,blue);background-clip:text">A</h1>')
    ctx = CheckContext(tree=tree, params=load_config()["signals"]["S02"]["params"])
    assert check(ctx).strength >= 0.5
```

- **테스트 사이트 20개(`datasets/` 테스트셋)는 튜닝·임계값 조정·단위 테스트에 쓰지 않습니다** (PRD 14.9절)

## 비밀값

API 키·비밀번호는 `.env`에만 둡니다. `.env`는 git에 올라가지 않습니다. 새 설정이 필요하면 `.env.example`에 빈 값으로 추가하고 `common/settings.py`에 필드를 만드세요.
