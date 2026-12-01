# 수집·진단·생성 워커. Chromium과 시스템 라이브러리를 함께 설치한다.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

COPY pyproject.toml ./
COPY services ./services
COPY config ./config
COPY prompts ./prompts
# playwright에 들어 있는 node가 libatomic1을 요구한다 (slim 이미지에는 없음)
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/*
RUN pip install ".[worker]" && python -m playwright install --with-deps chromium

ENV CONFIG_DIR=/app/config
# 수집 작업마다 브라우저를 띄우므로 동시 처리 수는 워커 컨테이너 수로 늘린다 (docker compose up --scale worker=N)
CMD ["sh", "-c", "rq worker --url \"$REDIS_URL\" --with-scheduler collect diagnose restyle"]
