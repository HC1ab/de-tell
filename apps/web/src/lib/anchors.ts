// 기준점 레퍼런스 (datasets/references.csv와 같은 목록, anchors.test.ts가 맞는지 확인한다).
// 방향 고르기의 참고 디자인에서 한 번에 고를 수 있게 한다. 핸드메이드는 후보가 없어 비어 있다.
export type Anchor = { id: string; style: string; name: string; url: string; hero: string };

/** 프리셋(config/presets.yaml)의 한글 이름 */
export const ANCHOR_STYLES: Record<string, string> = {
  editorial: "에디토리얼",
  local_shop: "동네 가게",
  tech_minimal: "테크 미니멀",
  retro_poster: "레트로 포스터",
  brutalism: "브루탈리즘",
};

export const ANCHORS: Anchor[] = [
  { id: "rf01", style: "editorial", name: "문학동네", url: "https://munhak.com/", hero: "풀폭 캐러셀 아래 책 표지 가로 나열" },
  { id: "rf02", style: "editorial", name: "안그라픽스", url: "https://www.agbook.co.kr/", hero: "가운데 책 표지 하나만 크게" },
  { id: "rf03", style: "local_shop", name: "빈브라더스", url: "https://www.beanbrothers.co.kr/", hero: "화면을 좌우로 나눈 두 개의 큰 면" },
  { id: "rf04", style: "local_shop", name: "성심당", url: "https://www.sungsimdang.co.kr/", hero: "큰 카드 2장이 나란한 캐러셀" },
  { id: "rf05", style: "tech_minimal", name: "채널톡", url: "https://channel.io/kr", hero: "좌 제목·버튼, 우 인물 사진 배경" },
  { id: "rf06", style: "tech_minimal", name: "센드버드", url: "https://sendbird.com/ko", hero: "가운데 제목, 큰 카드 2장" },
  { id: "rf07", style: "retro_poster", name: "서울재즈페스티벌", url: "https://www.seouljazz.co.kr/", hero: "풀폭 포스터 한 장" },
  { id: "rf08", style: "retro_poster", name: "인천펜타포트", url: "https://www.pentaport.co.kr/", hero: "라인업 포스터와 큰 제목" },
  { id: "rf09", style: "brutalism", name: "워크룸프레스", url: "https://workroompress.kr/", hero: "가는 선 격자의 표지 4열" },
  { id: "rf10", style: "brutalism", name: "슬기와민", url: "https://sulki-min.com/", hero: "회색 바탕에 텍스트만" },
];
