# collector: URL 스냅샷과 계산된 스타일 트리 (#8)

페이지를 Playwright(Chromium)로 띄워 **DOM(HTML)·계산된 스타일 트리·전체 스크린샷**을 뷰포트별로 만든다.
진단·토큰 묶기·가드는 모두 여기서 만든 스타일 트리를 입력으로 쓴다.

## 쓰는 법

```python
from worker.collector.snapshot import capture_url, CollectError

snap = capture_url("https://example.com")  # 데스크톱 1440 + 모바일 390
tree = snap.captures["desktop"].tree  # StyleTree
h1 = tree.find("h1")[0]
h1.styles["font-family"], h1.bbox, h1.selector
```

이미 열린 Playwright 페이지(예: 패치를 적용한 페이지)에서 트리만 뽑을 때는 `extract_tree(page, viewport, url)`.

수동 확인:

```bash
python -m worker.collector https://example.com --out data/snapshots/example
```

`data/`는 git에 올리지 않는다.

## 스타일 트리 스키마 (v1)

정의는 [schema.py](schema.py). 필드를 바꾸면 `SCHEMA_VERSION`을 올리고 이 문서를 고친다.

```jsonc
{
  "schema_version": 1,
  "page": {
    "url": "...", "final_url": "...", "title": "...", "lang": "ko",
    "viewport": { "name": "desktop", "width": 1440, "height": 900, "is_mobile": false },
    "doc_width": 1440, "doc_height": 5230,
    "root_vars": { "--radius": "0.5rem" },          // :root·html에 선언된 CSS 변수 (S13)
    "fonts": [{ "family": "Inter", "weight": "400", "style": "normal" }],  // 실제 로드된 웹 글꼴
    "stylesheets": [{ "href": "https://...", "readable": false }]          // 교차 출처면 readable=false
  },
  "nodes": [
    {
      "id": 12, "parent": 8, "depth": 4,             // 문서 순서. 자식은 tree.children(id)
      "tag": "h1",
      "selector": "html > body > section:nth-of-type(1) > h1",  // querySelector로 이 요소 하나만 찾음
      "text": "당신의 비즈니스를",                     // 직접 속한 텍스트만 (자식 요소 제외)
      "bbox": { "x": 120, "y": 340, "w": 1200, "h": 68 },        // 문서 기준 CSS px
      "visible": true,                               // display·visibility·크기 기준 (opacity는 styles)
      "attrs": { "class": "title", "aria-label": "..." },        // id·class·role·href·src·alt·type·style·aria-*·data-aos*
      "styles": { "color": "rgb(255, 255, 255)", "font-family": "Inter, sans-serif", ... },
      "pseudo": { "before": { "content": "\"\"", "width": "3px", ... } }  // content가 있을 때만
    }
  ]
}
```

- `styles`의 키는 `STYLE_PROPS` 목록이다. 필요한 속성이 없으면 목록에 추가하면 된다 (extract.js가 같은 목록을 읽음).
- `display: none` 요소는 `styles`에 `display`만 있다.
- 색은 브라우저 계산값 그대로다 (`rgb(...)`, `rgba(...)`, 최신 CSS면 `oklch(...)`도 나올 수 있음). OKLCH 변환은 #10 공통 유틸에서 한다.
- 선택자는 원본 DOM 기준이라 CSS 패치를 적용해도 그대로 유효하다 (패치는 DOM을 바꾸지 않음).
- head·script·style 등은 트리에 넣지 않는다. 섀도 DOM 내부와 iframe은 아직 다루지 않는다.

## 수집 정책

| 항목 | 동작 |
| --- | --- |
| 뷰포트 | 데스크톱 1440×900, 모바일 390×844 (모바일 에뮬레이션, device scale factor 1) |
| 대기 | `load` → 네트워크 유휴 최대 5초 → 끝까지 스크롤해 지연 로딩·등장 효과를 띄운 뒤 맨 위로 → 글꼴·진행 중인 애니메이션 대기 (최대 약 10초) |
| 제한 시간 | 브라우저 실행부터 두 뷰포트 수집까지 합쳐 60초 (FR-01) |
| 내부 주소 | 사설·루프백·링크 로컬 주소는 입력·리다이렉트·하위 리소스 모두 차단 (SSRF 방지) |
| 로그인 페이지 | 401·407, 또는 보이는 비밀번호 입력란이 있고 주소가 로그인 경로이거나 본문이 짧으면 거부 |
| 모바일 | `<meta name="viewport">`가 없는 페이지는 실제 폰처럼 980px 레이아웃으로 렌더된다 |

## 실패 코드

`CollectError.code`로 구분하고, `hint`가 있으면 화면에 그대로 보여 준다.

| code | 뜻 | 업로드 안내 |
| --- | --- | --- |
| `INVALID_URL` | http(s) 주소가 아님 | |
| `BLOCKED_ADDRESS` | 내부망·로컬 주소 | |
| `NAVIGATION_FAILED` | 주소를 못 찾거나 페이지를 못 엶 | ✓ |
| `HTTP_ERROR` | 4xx·5xx (봇 차단 403 포함) | ✓ |
| `LOGIN_REQUIRED` | 로그인이 필요한 페이지 | ✓ |
| `TIMEOUT` | 60초 초과 | ✓ |

봇 차단으로 막히는 사이트는 우회하지 않고 zip 업로드(#9)로 받는다.

## 남은 일

- snapshots 테이블·객체 저장소 저장: #6(DB)·#21(저장소) 이후 연결. 지금은 `Snapshot.save()`로 로컬 저장만 한다.
- RQ 작업으로 감싸기: #7
