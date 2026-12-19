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

| `e2e_restyle.py` | 실제 사이트 수집 → 3안 생성이 3분(FR-12) 안에 끝나는지, 단계별 시간·가드 결과 | #35, #50 |

```bash
python eval/e2e_restyle.py --sites ai01 ai30             # LLM 설정(.env) 필요. 사이트당 2~3분
python eval/e2e_restyle.py --sites ai01 --fake-plan 15   # LLM 없이 시간만: 고정 계획 + 15초 지연 (다시 뽑기를 끝까지 도는 최악 쪽)
```
