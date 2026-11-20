"""S3 호환 객체 저장소. 로컬은 SeaweedFS, 배포 환경은 아무 S3 호환 저장소.

키 규칙:
- `originals/{project_id}/{viewport}/page.html|styles.json|screenshot.png`  원본. 24시간 뒤 삭제 (#21에서 수명 규칙)
- `originals/{project_id}/upload.zip`  업로드한 zip (#9)
- 결과물(패치·내보내기)은 `results/…` 아래에 둔다 (#35, #36)

수명 규칙·공유 링크용 보관은 #21에서 이 모듈에 추가한다.
"""

from __future__ import annotations

import boto3
from botocore.config import Config

from common.settings import Settings, get_settings

ORIGINALS_PREFIX = "originals"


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
            retries={"max_attempts": 2},
        ),
    )


def original_key(project_id: str, viewport: str, filename: str) -> str:
    return f"{ORIGINALS_PREFIX}/{project_id}/{viewport}/{filename}"


def upload_key(project_id: str) -> str:
    """사용자가 올린 zip 원본 (#9). originals/ 아래라 24시간 뒤 같이 지워진다."""
    return f"{ORIGINALS_PREFIX}/{project_id}/upload.zip"


def put_object(key: str, data: bytes, content_type: str) -> str:
    s = get_settings()
    s3_client(s).put_object(Bucket=s.s3_bucket, Key=key, Body=data, ContentType=content_type)
    return key


def get_object(key: str) -> bytes:
    s = get_settings()
    return s3_client(s).get_object(Bucket=s.s3_bucket, Key=key)["Body"].read()
