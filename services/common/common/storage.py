"""S3 호환 객체 저장소 클라이언트. 로컬은 SeaweedFS, 배포 환경은 아무 S3 호환 저장소.

업로드·수명 규칙 같은 기능은 #21에서 이 모듈에 추가한다.
"""

import boto3
from botocore.config import Config

from common.settings import Settings, get_settings


def s3_client(settings: Settings | None = None, timeout: float | None = None):
    s = settings or get_settings()
    t = timeout if timeout is not None else 10.0
    return boto3.client(
        "s3",
        endpoint_url=s.s3_endpoint,
        region_name=s.s3_region,
        aws_access_key_id=s.s3_access_key,
        aws_secret_access_key=s.s3_secret_key.get_secret_value(),
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=t,
            read_timeout=t,
            retries={"max_attempts": 1},
        ),
    )
