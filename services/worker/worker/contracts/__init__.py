"""단계 사이에서 주고받는 데이터 계약.

구현은 각 폴더(signals, planner, tokens, rules, guards, reference)에 두고, 단계끼리는 여기 정의한 모델만 주고받는다.
필드를 바꾸면 그 모델을 쓰는 단계 담당자에게 PR 리뷰를 요청한다.

| 모듈 | 내용 | 만드는 단계 → 쓰는 단계 |
| --- | --- | --- |
| diagnosis | 신호 판정 결과, 진단 결과 | signals(#10~) → API·화면·재진단 게이트 |
| selection | 잠금·색감·프리셋·참고 디자인 선택 | 화면 → planner·rules·guards |
| dna | 참고 디자인 스타일 DNA | reference(#29·#30) → planner·guards |
| tokens | 토큰 묶음, 토큰 계획, CSS 패치, 변경 내역 | tokens·planner·rules → guards·내보내기 |
| style | 스타일 벡터 6축 | guards(#42) → 다양성·클리셰·양방향 가드 |
| guards | 가드 결과 | guards → 파이프라인(#35)·화면 |
"""
