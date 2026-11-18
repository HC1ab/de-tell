"""환경 변수 기반 설정. 비밀값은 코드에 두지 않고 .env 또는 환경 변수로만 받는다 (PRD 14.9절)."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "local"

    # signals.yaml 등 설정 파일 위치 (기본: 저장소의 config/)
    config_dir: Path = Path(__file__).resolve().parents[3] / "config"

    database_url: str = "postgresql://detell:detell@localhost:5432/detell"
    redis_url: str = "redis://localhost:6379/0"

    s3_endpoint: str = "http://localhost:8333"
    s3_region: str = "us-east-1"
    s3_access_key: str = "detell"
    s3_secret_key: SecretStr = SecretStr("detell-secret")
    s3_bucket: str = "detell"

    # LLM은 모델명·키 모두 환경 변수로만 (PRD 15절)
    llm_provider: str = ""
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("")

    # 브라우저에서 API를 부를 수 있는 프론트 주소. 환경 변수는 JSON 배열: CORS_ORIGINS='["http://localhost:3000"]'
    cors_origins: list[str] = ["http://localhost:3000"]

    # 외부 연결 확인 제한 시간(초)
    health_timeout: float = 2.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
