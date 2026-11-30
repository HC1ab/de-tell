# 데모 서버 배포 (#50)

서버 한 대(VM)에 docker compose로 전부 띄운다. 클라우드·학교 서버 어디든 같은 순서다.

```
인터넷 ──80/443──▶ proxy(Caddy) ──/api/*──▶ api ─┬─ postgres
                                  └─ 그 밖 ──▶ web   ├─ redis ◀── worker × N (Chromium)
                                                     └─ seaweedfs ◀── cleaner (24시간·30일 삭제)
```

- 밖에 열리는 포트는 **80·443 하나**(Caddy). DB·Redis·저장소·API는 서버 안에서만 접근한다
- 도메인을 주면 Caddy가 HTTPS 인증서를 자동으로 받는다. 없으면 IP로 HTTP 접속
- 업로드는 Caddy에서 25MB를 넘으면 끊는다 (앱 제한은 20MB)

## 서버 사양

| 항목 | 최소 | 권장 |
| --- | --- | --- |
| CPU·메모리 | 2 vCPU / 4GB (`WORKER_REPLICAS=1`) | **4 vCPU / 8GB** (`WORKER_REPLICAS=2`) |
| 디스크 | 30GB | 50GB |
| OS | Docker Engine 24+와 Compose v2.24+가 돌아가는 Linux (Ubuntu 24.04 등) | |
| 포트 | 80·443 인바운드 허용 | |

수집 작업 하나가 Chromium을 2개(데스크톱·모바일 동시, #113) 띄우므로 워커 하나에 1.5GB 정도를 잡는다.

## 처음 띄우기

```bash
git clone https://github.com/HC1ab/de-tell.git && cd de-tell
cp .env.production.example .env      # 비밀번호·키·SITE_ADDRESS 채우기
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
```

- 첫 빌드는 Chromium·Next.js 때문에 10분 안팎 걸린다
- 확인: `https://<SITE_ADDRESS>/api/health` → `{"status":"ok", ...}`, `https://<SITE_ADDRESS>/` → 랜딩
- 도메인을 쓰면 DNS A 레코드가 서버 IP를 가리킨 뒤에 띄워야 인증서가 바로 나온다

## 업데이트

```bash
git pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

DB 스키마는 `migrate` 서비스가 자동으로 최신으로 올린다.

## 자주 쓰는 명령

```bash
alias dc='docker compose -f docker-compose.yml -f docker-compose.prod.yml'
dc logs -f api worker           # 로그
dc up -d --scale worker=3        # 워커 늘리기
dc restart worker                # 워커만 다시 시작
dc down                          # 내리기 (데이터는 볼륨에 남음)
```

## 데이터

| 볼륨 | 내용 | 비고 |
| --- | --- | --- |
| `pgdata` | DB | 데모 전날 `dc exec postgres pg_dump -U detell detell > backup.sql` |
| `s3data` | 원본(24시간)·결과·공유(30일) | 정리 서비스가 자동으로 지운다 |
| `caddy_data` | HTTPS 인증서 | 지우면 다시 받는다 (발급 횟수 제한 주의) |

## 데모 전 점검 (6주차 리허설)

- [ ] `/api/health` ok, 랜딩·진단 화면 열림
- [ ] 데모 시나리오 사이트로 URL 수집 → 진단 → 3안 → 전후 비교 → 내보내기를 한 번 끝까지
- [ ] 같은 사이트를 한 번 더 돌려 소요 시간 확인 (3분 안, FR-12)
- [ ] 데모 사이트가 막히거나 느릴 때를 대비해 **zip으로도** 한 번 돌려 두기 (FR-02)
- [ ] LLM 키 잔액·사용량 한도 확인
- [ ] 백업 영상 (#51)
