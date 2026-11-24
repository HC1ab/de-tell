# datasets

| 세트 | 개수 | 용도 | 파일 | 이슈 |
| --- | --- | --- | --- | --- |
| 한국어 AI 사이트 | 30 (+예비 22) | 신호 출현율, 정밀도, 한국어 보정 | `korean_sites.csv` (`group=ai`) | #3 |
| 한국어 디자이너 사이트 | 30 (+예비 1) | 같은 용도의 대조군 | `korean_sites.csv` (`group=designer`) | #3 |
| 튜닝 | 10 | 프롬프트 튜닝 (AI 30개 중 선정) | — | #5 |
| 테스트 | 20 | 최종 성공 지표 측정만 | — | #5 |

**테스트 20개는 튜닝이나 임계값 조정에 쓰지 않는다** (PRD 14.9절).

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
- 튜닝 10개(#5)는 AI 30개 중에서 업종이 겹치지 않게 고른다
