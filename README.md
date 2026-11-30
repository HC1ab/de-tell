# de-tell

AI로 만든 웹사이트의 큰 틀은 그대로 두고, AI 티가 나는 스타일만 고쳐 주는 서비스입니다.

## 무엇을 하나

- **진단**: 보라 그라데이션, 기본 글꼴, 가운데 히어로 같은 17개 신호를 규칙으로 검사해 점수와 근거를 보여 줍니다.
- **선택**: 지킬 색과 요소는 잠그고, 색감·스타일·참고 디자인은 사용자가 고릅니다.
- **부분 수정**: 배치·문구·이미지는 건드리지 않고 색·글꼴·모양만 바꾼 3안을 만듭니다. 결과는 CSS 패치라서 빼면 원본으로 돌아갑니다.
- **검증**: 구조가 그대로인지, 티가 실제로 줄었는지, 3안이 서로 다른지 자동으로 확인합니다.

## 현재 상태

저장소 뼈대와 실행 환경을 세팅한 단계입니다. 최종 발표는 2026년 12월 21일입니다.

## 로컬 실행

필요한 것: Docker Desktop, Python 3.11 이상

```bash
cp .env.example .env
docker compose up -d --build
curl http://localhost:8000/api/health
```

`{"status":"ok", ...}`가 나오면 PostgreSQL·Redis·객체 저장소(S3 호환, 로컬은 SeaweedFS)까지 모두 연결된 상태입니다.

API만 로컬 Python으로 띄우려면 (DB·Redis·저장소는 compose로 띄운 상태에서):

```bash
python -m venv .venv
source .venv/Scripts/activate   # macOS·Linux: source .venv/bin/activate
pip install -e ".[dev]"
uvicorn api.main:app --reload
```

### 프론트 화면 보기

필요한 것: Node.js 20.9 이상

```bash
git switch main && git pull
cd apps/web
npm install        # git pull로 의존성이 바뀌었을 수 있으니 받을 때마다 한 번
npm run dev:mock   # 백엔드 없이 목업 데이터로 → http://localhost:3000
```

- 주소: `/` 랜딩, `/start` 진단 시작, `/pricing` 요금제. 목업에서는 `/start`에 아무 공개 URL이나 넣으면 진단 결과 화면까지 이어집니다
- 실제 백엔드로 보려면: 위의 `docker compose up -d --build`로 백엔드를 띄운 뒤 `npm run dev`. 랜딩과 요금제는 백엔드 없이도 똑같이 보입니다
- Windows(cmd·PowerShell): `apps/web/.env.local` 파일에 `NEXT_PUBLIC_MOCK=1`을 넣고 `npm run dev`
- 예전 화면이 보이면: 전에 띄운 결과가 캐시로 남은 경우입니다. 서버를 끄고 `apps/web/.next` 폴더를 지운 뒤 다시 켭니다

자세한 내용은 [apps/web/README.md](apps/web/README.md).

검사와 테스트 (CI와 같음):

```bash
ruff check . && ruff format --check . && pytest
```

## 저장소 구조

```
apps/web/            Next.js 프론트
services/api/        FastAPI (api 패키지)
services/common/     API·워커 공통 설정 (common 패키지)
services/worker/     수집·진단·생성·검증 작업 (worker 패키지)
  collector/ signals/ tokens/ planner/ rules/ guards/ reference/
config/              판정 임계값·프리셋·글꼴·클리셰 YAML
prompts/             버전 붙인 LLM 프롬프트
datasets/            데이터셋 URL 목록과 라벨
eval/                지표 계산 스크립트
```

비밀값(API 키 등)은 `.env`에만 두고 커밋하지 않습니다.

## 문서

- [PRD.md](./PRD.md): 제품 요구사항과 구현 가이드 (v1.1)
- [docs/deploy.md](./docs/deploy.md): 데모 서버 배포 (서버 한 대, HTTPS, 점검 목록)
- [CONTRIBUTING.md](./CONTRIBUTING.md): 내 코드는 어디에, 공통 모듈, 브랜치·PR·테스트 규칙
- [collector/README.md](./services/worker/worker/collector/README.md): 스타일 트리 스키마 (모든 단계의 입력)

## 예정 기술 스택

| 영역 | 선택 |
| --- | --- |
| 프론트 | Next.js, TypeScript |
| API | FastAPI (Python 3.11+) |
| 수집·렌더링 | Playwright, Chromium |
| 작업 큐 | Redis + RQ |
| DB | PostgreSQL |

자세한 구조와 주차별 작업 순서는 PRD 14절에 있습니다.
