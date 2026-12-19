"""S3 호환 객체 저장소. 로컬은 SeaweedFS, 배포 환경은 아무 S3 호환 저장소.

키 규칙 (보관 기간은 prefix로 정한다):

| prefix | 내용 | 보관 |
| --- | --- | --- |
| `originals/{project_id}/{viewport}/page.html·styles.json·screenshot.png` | 수집 원본 | 24시간 (PRD 13절) |
| `originals/{project_id}/upload.zip` | 업로드한 zip (#9) | 24시간 |
| `shared/{share_id}/before-desktop.png·after-desktop.png·…` | 공유 링크용 전후 스크린샷 (#52, 동의받은 것만) | 30일 |
| `results/{project_id}/{restyle_id}/patch.css·inline.json·suggestions.json·tokens.json·desktop.png·mobile.png·export.zip` | 생성한 안·내보내기 (#35, #36). inline.json은 인라인 값이 있을 때만 (#25), suggestions.json은 제안이 있을 때만 (#38) | 24시간 (원본 복사본이 들어 있어 원본과 함께) |

24시간 삭제는 worker.cleanup이 하고(정확한 시각), 버킷 수명 규칙은 놓친 파일을 잡는 안전망이다 (일 단위).
"""

from __future__ import annotations

import boto3
from botocore.config import Config

from common.settings import Settings, get_settings

ORIGINALS_PREFIX = "originals"
SHARED_PREFIX = "shared"  # 공유 링크 전후 스크린샷 (#52). 30일 보관
RESULTS_PREFIX = "results"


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


def shared_key(share_id: str, filename: str) -> str:
    """공유 링크용 전후 스크린샷 (#52): before-desktop.png, after-mobile.png 등. 30일 보관."""
    return f"{SHARED_PREFIX}/{share_id}/{filename}"


def copy_object(src: str, dst: str) -> str:
    s = get_settings()
    s3_client(s).copy_object(Bucket=s.s3_bucket, Key=dst, CopySource={"Bucket": s.s3_bucket, "Key": src})
    return dst


def result_key(project_id: str, restyle_id: str, filename: str) -> str:
    """생성 결과 (#35): patch.css, desktop.png, mobile.png."""
    return f"{RESULTS_PREFIX}/{project_id}/{restyle_id}/{filename}"


def put_object(key: str, data: bytes, content_type: str) -> str:
    s = get_settings()
    s3_client(s).put_object(Bucket=s.s3_bucket, Key=key, Body=data, ContentType=content_type)
    return key


def get_object(key: str) -> bytes:
    s = get_settings()
    return s3_client(s).get_object(Bucket=s.s3_bucket, Key=key)["Body"].read()


def delete_keys(keys: list[str]) -> int:
    """여러 키를 지운다. 없는 키는 무시. 지운 요청 수를 돌려준다."""
    s = get_settings()
    client = s3_client(s)
    n = 0
    for i in range(0, len(keys), 1000):  # S3 DeleteObjects는 한 번에 1000개까지
        chunk = keys[i : i + 1000]
        if chunk:
            client.delete_objects(
                Bucket=s.s3_bucket, Delete={"Objects": [{"Key": k} for k in chunk], "Quiet": True}
            )
            n += len(chunk)
    return n


def delete_prefix(prefix: str) -> int:
    """prefix 아래 파일을 모두 지운다. 지운 수를 돌려준다."""
    s = get_settings()
    client = s3_client(s)
    keys: list[str] = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=s.s3_bucket, Prefix=prefix):
        keys += [o["Key"] for o in page.get("Contents", [])]
    return delete_keys(keys)


def ensure_lifecycle(days: int = 2) -> bool:
    """안전망: originals/를 days일 뒤 지우는 버킷 수명 규칙. 저장소가 지원하지 않으면 False (정리 작업만으로 동작)."""
    from botocore.exceptions import BotoCoreError, ClientError

    s = get_settings()
    rules = [
        {
            "ID": "originals-ttl",
            "Filter": {"Prefix": f"{ORIGINALS_PREFIX}/"},
            "Status": "Enabled",
            "Expiration": {"Days": days},
        },
        {
            "ID": "shared-ttl",
            "Filter": {"Prefix": f"{SHARED_PREFIX}/"},
            "Status": "Enabled",
            "Expiration": {"Days": 31},
        },
    ]
    try:
        s3_client(s).put_bucket_lifecycle_configuration(
            Bucket=s.s3_bucket, LifecycleConfiguration={"Rules": rules}
        )
        return True
    except (ClientError, BotoCoreError):
        return False
