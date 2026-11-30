# datasets

| 세트 | 개수 | 용도 | 파일 | 이슈 |
| --- | --- | --- | --- | --- |
| 한국어 AI 사이트 | 30 (+예비 22) | 신호 출현율, 정밀도, 한국어 보정 | `korean_sites.csv` (`group=ai`) | #3 |
| 한국어 디자이너 사이트 | 30 (+예비 1) | 같은 용도의 대조군 | `korean_sites.csv` (`group=designer`) | #3 |
| 튜닝 | 10 | 프롬프트 튜닝 (AI 30개 중 선정) | `tuning_sites.csv` | #5 |
| 테스트 | 20 (+예비 1) | 최종 성공 지표 측정만. 공개 AI 사이트 10 + 팀이 AI 빌더로 만든 10 | `test_sites.csv` | #5 |
| 참고 디자인 가드 | 10 | 참고 디자인 반영 성공 지표 (13절) | `reference_cases.csv` | #5 |

**테스트 20개는 튜닝이나 임계값 조정에 쓰지 않는다** (PRD 14.9절).

## 튜닝·테스트 세트 (#5)

### 테스트셋 사용 규칙

1. **테스트 20개는 튜닝에 쓰지 않는다.** 프롬프트를 고치거나, `config/` 임계값을 조정하거나, 신호 출현율을 볼 때 열어 보지 않는다 (PRD 14.9절).
2. 프롬프트·모델 버전을 12월 9일에 동결한 뒤 **동결 버전으로 한 번만** 잰다. 결과를 보고 다시 튜닝하면 그 테스트 결과는 버린다.
3. 테스트 사이트를 `korean_sites.csv`나 `tuning_sites.csv`에 넣지 않는다. 겹치지 않는지는 `tests/test_datasets.py`가 검사한다.
4. 테스트 사이트가 죽거나 로그인 페이지로 바뀌면 같은 종류(공개·팀) 예비로 바꾸고 아래 교체 기록에 남긴다. 동결 뒤에는 바꾸지 않는다.

### 튜닝 10개 (`tuning_sites.csv`)

한국어 AI 30개에서 업종이 겹치지 않게 골랐다. 9개는 Lovable, 1개(`ai30`)는 Tailwind CDN 단일 파일이라 빌더를 하나 섞었다. `eval/restyle_eval.py run`이 이 파일을 읽는다.

### 테스트 20개 (`test_sites.csv`)

| 열 | 뜻 |
| --- | --- |
| `kind` | `public` 공개 AI 사이트 / `team` 팀이 AI 빌더로 만든 사이트 |
| `builder_evidence` | AI 제작이라고 본 근거 (공개 사이트) |
| `scenario`, `prompt` | 팀 제작 사이트의 사용자 시나리오와 빌더에 넣을 첫 프롬프트 |
| `owner` | 팀 제작 담당자 (GitHub 아이디) |
| `status` | `ready` 측정 가능 / `todo` 아직 안 만듦 |

**공개 10개:** `korean_sites.csv`에 없는 한국어 사이트를 `site:lovable.app`, `site:vercel.app`, `site:netlify.app` 검색으로 찾았다. 2026-11-27에 전부 접속(HTTP 200)과 한국어 본문을 확인했다. 개인 행사 페이지(청첩장 등)는 넣지 않았다.

**팀 제작 10개:** 3절 1차 사용자(동네 가게 사장님, 1인 브랜드)의 업종으로 빌더마다 하나씩 만든다. AI 쪽이 Lovable에 쏠린 것(27/30)을 보완하려는 것이라 빌더를 겹치지 않게 정했다.

- `prompt` 열의 문장을 **첫 프롬프트로 그대로** 넣는다. 색·글꼴·스타일은 지시하지 않는다 (빌더 기본값이 나와야 한다)
- 후속 프롬프트는 깨진 화면·오류 수정만. 디자인 수정 요청과 손으로 고치기는 하지 않는다
- 빌더 기본 도메인으로 배포하고(`*.vercel.app`, `*.bolt.host`, `*.framer.website` 등) 로그인 없이 열리는지 확인한다
- 다 만들면 `url`, `owner`를 채우고 `status`를 `ready`로 바꾼다. 쓴 프롬프트가 다르면 실제로 쓴 문장으로 고친다

### 참고 디자인 가드 10건 (`reference_cases.csv`)

13절 지표 '참고 디자인을 쓴 테스트 10건 (세 속성 모두 60% 포함)'용. 테스트 사이트(`site_id`)마다 참고 사이트 하나와 반영 속성(`attrs`, `|`로 구분)·강도를 정했다.

- 입력은 URL 7건, 스크린샷 3건. 속성 조합과 강도(30·60·90)를 골고루 넣었고, 세 속성 모두 60%가 2건이다
- 참고 사이트는 로그인 없이 열리는 공개 페이지만 썼다. 접속이 막힌 곳(403)은 뺐다
- 스크린샷은 저장소에 넣지 않는다 (`/data/`는 커밋 제외). `python eval/capture_references.py`로 `data/references/<case_id>/`에 같은 조건(1440×900, 첫 화면과 한 화면 아래)으로 찍는다

## 라벨 (#4)

[LABELING.md](LABELING.md)에 판정 기준과 분배가 있습니다. 결과는 `labels/<GitHub 아이디>.csv`.

| 파일 | 내용 |
| --- | --- |
| `labels/assignment.csv` | 사이트별 담당자, 교차 라벨 담당자 (10개) |
| `labels/_template.csv` | 라벨 파일 양식 (`_`로 시작하는 파일은 집계에서 뺀다) |

## korean_sites.csv

| 열 | 뜻 |
| --- | --- |
| `id` | `ai01`~`ai40`(그중 30개가 본 목록), `de01`~`de30`. 예비는 `air*`, `der*`와 `reserve=1`로 내린 사이트 |
| `group` | `ai` 또는 `designer` |
| `url` | 리다이렉트 뒤 최종 주소 |
| `category` | 업종·사이트 유형 |
| `source` | 어디서 찾았나 |
| `builder` | 제작 도구. AI는 `lovable`, `gamma`, `replit(추정)`, `claude-code(추정)` 등 / 디자이너는 CMS(`wordpress`, `cafe24` 등) 또는 `custom` |
| `builder_evidence` | AI 제작이라고 본 근거 |
| `reserve` | `1`이면 예비. 본 목록 사이트가 죽거나 라벨링에서 빠지면 같은 집단 예비로 바꾼다 |

## 수집 기준

**AI 사이트**: AI 빌더나 바이브 코딩으로 만들었다는 근거가 있고, 한국어 본문이 있는 공개 사이트.

- 근거 1순위: AI 빌더 기본 도메인. `*.lovable.app`(Lovable), `*.gamma.site`(Gamma가 프롬프트로 생성하는 사이트)
- 2순위: 빌더 배포 도메인이지만 손으로 만든 앱도 올라오는 곳(`*.replit.app`, Replit Agent 기본 배포), 사이트·프로젝트 이름으로 드러나는 경우(`claude-code-landing`, 바이브 코딩 강의 사이트), AI가 자주 내놓는 단일 파일 구조(Tailwind CDN). `(추정)`으로 표시
- 출처: [Lovable Community Korea 앱 갤러리](https://korea.lovable.app/apps), `site:lovable.app`·`site:gamma.site`·`site:replit.app`·`site:vercel.app` 검색
- 본 목록 30개 빌더: Lovable 16, Gamma 6, Replit 4, 바이브 코딩(Vercel·Netlify) 3, Claude Code 1
- 찾았지만 넣지 않은 곳: `*.figma.site`(Figma Sites는 손으로도 만들어 AI 근거가 안 됨), Base44·Readdy·Bolt(한국어 사이트를 못 찾음)

**디자이너 사이트**: 국내 디자인 스튜디오·에이전시가 만든 한국어 사이트.

- 스튜디오 자체 사이트: [Design Compass 국내 디자인 스튜디오 20](https://designcompass.org/2022/04/03/design-studio-korea/), 워크룸
- 에이전시가 만든 브랜드·서비스 사이트: [GDWEB 선정작](https://www.gdweb.co.kr/sub/list.asp) 최근 등록분

**공통 제외 조건**: 접속 안 됨(404), 본문 한국어 거의 없음(영문 사이트), 다른 사이트로 리다이렉트되는 경우(개인 사이트로 바뀐 스튜디오 등), 성인·도박.

확인 방법: 2026-11-18(Gamma·Replit은 11-24)에 모든 URL 접속(HTTP 200)과 한국어 본문 확인. Lovable 사이트는 curl로는 빈 셸만 와서 브라우저 렌더링으로 확인했다. 수집기(Playwright)도 렌더링 후에 읽으므로 문제없다.

## 교체 기록

| 날짜 | 뺀 사이트 | 넣은 사이트 | 이유 |
| --- | --- | --- | --- |
| 2026-11-21 | ai20 힐링 드로잉 | air2 AI 교육 & 컨설팅 퍼스널 랜딩 | 로그인 페이지로 바뀌어 수집 불가 (`LOGIN_REQUIRED`) |
| 2026-11-24 | ai10·ai12·ai13·ai15·ai16·ai21·ai22·ai24·ai25·ai27 (Lovable 10, 예비로) | ai31~ai36 (Gamma 6), ai37~ai40 (Replit 4) | 빌더가 Lovable에 몰려 있어서(27/30). 게임·도구·이벤트처럼 웹사이트가 아닌 것과 서로 겹치는 것(명함 3, 꿈해몽 2)을 내렸다. 라벨 담당은 같은 자리를 그대로 이어받는다 |
| 2026-11-24 | — | air10~air12 (Replit 3, 예비) | 빌더별 기준점 분석에 Replit 표본이 너무 적어서(5개) 추가. 본 목록은 그대로 |

## 알려진 치우침 (라벨링·해석할 때 주의)

- **업종이 다르다.** AI 쪽은 소형 앱·서비스가 여전히 많고, 디자이너 쪽은 에이전시·기업 사이트가 많다. 신호 출현율 차이가 'AI냐 사람이냐'가 아니라 '앱이냐 기업 사이트냐'에서 올 수 있다. 11/24에 AI 쪽에 음식점·학원·카페·숙박 같은 소상공인 사이트(Gamma·Replit)를 넣었고, 디자이너 쪽 소상공인 사이트 보강이 다음 순서
- **AI 쪽 빌더는 Lovable이 절반 남짓** (16/30). v0·Bolt·Framer AI·Wix ADI는 한국어 사이트를 근거와 함께 찾지 못했다. 테스트셋(#5)에서 팀이 다른 빌더로 직접 만드는 10개가 이 공백을 메운다
- **Gamma 사이트는 문서·슬라이드형 레이아웃**이라 다른 빌더와 모양이 다르다. 오히려 'AI 티'가 빌더마다 다르게 나타나는지 보는 데 쓴다
- 디자이너 사이트 중 cafe24·wix·webflow 기반은 템플릿 영향이 있을 수 있다. 라벨링에서 'AI 같다'로 판정되면 오탐 분석에 표시한다
