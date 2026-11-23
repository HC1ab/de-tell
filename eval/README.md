# eval

튜닝 지표(PRD 9절)와 성공 지표(13절) 계산 스크립트. #23, #31, #48 참고.

| 스크립트 | 내용 | 이슈 |
| --- | --- | --- |
| `signal_eval.py` | 신호별 출현율·정밀도·재현율, AI·사람 구분 5겹 교차검증 F1, 디자이너 '높음' 오탐률, 한글 기본 글꼴 판단, 교차 라벨 일치도 | #23 |

```bash
python eval/signal_eval.py predict          # 60개 사이트 수집·진단 → data/eval/predictions.csv (15분 안팎)
python eval/signal_eval.py score > data/eval/report.md
```

라벨(`datasets/labels/*.csv`)이 없어도 집단(AI·디자이너) 기준 지표는 나온다. 정밀도·재현율과 일치도는 라벨이 들어온 사이트만.
테스트 사이트 20개(#5)는 넣지 않는다 (PRD 14.9절).
