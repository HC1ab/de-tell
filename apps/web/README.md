# apps/web

Next.js (App Router) + TypeScript 프론트 (#18~).

## 실행

필요한 것: Node.js 20.9 이상 (Next.js 16)

```bash
cd apps/web
npm install          # git pull 뒤에는 의존성이 바뀌었을 수 있으니 다시
npm run dev:mock     # API 없이 목업 데이터로 (http://localhost:3000)
npm run dev          # 실제 API로. 루트에서 docker compose up -d --build 먼저
```

- 주소: `/` 랜딩, `/start` 진단 시작, `/pricing` 요금제, `/projects/{id}/diagnosis` 진단 결과
- 예전 화면이 보이면: 개발 서버가 전에 만든 결과를 캐시로 내보내는 경우입니다 (라우트를 옮긴 뒤 자주 생김). 서버를 끄고 `.next` 폴더를 지운 뒤 다시 켭니다

- Windows(cmd·PowerShell)에서는 `dev:mock` 대신 `apps/web/.env.local`에 `NEXT_PUBLIC_MOCK=1`을 넣고 `npm run dev`
- 브라우저는 `/api/...`만 부르고 Next가 API 서버(`API_ORIGIN`, 기본 `http://localhost:8000`)로 넘깁니다. 서버가 주는 상대 주소(`job.url`, 스냅샷 파일)를 그대로 쓸 수 있습니다
- 목업에서 URL에 `fail`을 넣으면 수집이 실패하고 (오류·'HTML 업로드' 안내 확인용), zip 이름에 `nohtml`을 넣으면 업로드가 거부됩니다

검사 (CI와 같음):

```bash
npm run lint && npm test && npm run build && npx tsc --noEmit
```

## 구조

```
src/app/                        화면 (PRD 5절 흐름)
  (landing)/                    랜딩 톤(검은 바탕·Montserrat·관성 스크롤·우측 위 메뉴) 공통 레이아웃
  (landing)/page.tsx            랜딩 (스크롤 연출, 구간 #features·#cases·#pricing)
  (landing)/start               입력 (#19)
  (landing)/pricing             요금제
  (landing)/projects/[id]/diagnosis       AI 티 진단 (#20), 랜딩 틀 + 단계 표시줄 (projects/[id]/layout.tsx)
  (landing)/projects/[id]/direction       방향 고르기 (#32·#33·#34)
  (landing)/projects/[id]/compare         3안 비교 (#45)
  (landing)/projects/[id]/export          내보내기 (#46)
src/components/ui.tsx           Button·LinkButton·Tag·JobProgress·ErrorBox
src/components/step-nav.tsx     단계 이동 (STEPS)
src/lib/api.ts                  API 클라이언트·ApiError·pollJob
src/lib/use-job.ts              작업 폴링 훅 useJob
src/lib/mock.ts                 목업 서버 (NEXT_PUBLIC_MOCK=1). 스크린샷·스타일 트리는 public/mock/
src/lib/input.ts                URL 정리·zip 검사 (#19)
src/lib/reference.ts            참고 디자인 반영 규칙·라벨 (#34)
src/components/file-drop.tsx    파일 끌어다 놓기 (zip·참고 스크린샷)
src/components/reference-panel.tsx  참고 디자인 입력·추출 결과 확인·반영 속성/강도 (#34)
src/components/landing/         랜딩 스크롤 연출: 변신 무대·이렇게 고칩니다(7단계)·사례 캐러셀·요금제·우측 위 메뉴·페이지 뒤 고정 배경, 단계 화면 제목·구획(stage.tsx)
src/lib/landing.ts              랜딩 계산 (진행도 구간, 캐러셀 자리·멈춤)
src/lib/gl-quad.ts              화면 한 장짜리 WebGL 셰이더 실행기
src/lib/burst-gl.ts             변신 구간 셰이더 (삼각형 면이 덮고 → 삼각형이 떠나며 열리는 고리)
src/lib/silk-gl.ts              비단 주름 배경 셰이더 (검정, 흰 음화)
src/lib/use-section-frame.ts    구간 진행도를 매 프레임 관성 있게 넘기는 훅 (React 다시 그리기 없음)
src/lib/diagnosis.ts            근거 선택자 → 스타일 트리 bbox, 등급·묶음 라벨 (#20)
src/components/screenshot-view.tsx  스크린샷 위 근거 하이라이트
```

작업을 기다리는 화면은 `useJob`을 씁니다:

```tsx
const { job, error, running, run, wait } = useJob();
run(async () => {
  const { project, job } = await api.createProject(url);
  await wait(job.url);              // 진행률은 job, 실패는 error (code·message·hint)
  router.push(`/projects/${project.id}/diagnosis`);
});
```

## API 타입

`src/lib/api-types.ts`는 `openapi.json`에서 생성합니다. 손으로 고치지 않습니다.
API 스키마(`services/api/api/schemas.py`)가 바뀌면 다시 생성해 함께 커밋합니다. 새 API를 쓰면 `api.ts`와 `mock.ts`에 함께 추가합니다.

```bash
npm run api:schema   # 루트 .venv를 켠 상태에서. FastAPI 앱에서 openapi.json 덤프 (서버 실행 불필요)
npm run api:types    # openapi.json → src/lib/api-types.ts
```
