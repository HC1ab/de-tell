"""API 요청·응답 모델. 프론트(#18~)는 /openapi.json으로 이 모양을 받아 간다."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ErrorOut(BaseModel):
    code: str
    message: str
    hint: str | None = None


class ProjectCreate(BaseModel):
    url: str = Field(description="수집할 공개 URL (http·https)", examples=["https://example.com"])


class SnapshotFiles(BaseModel):
    screenshot: str
    dom: str
    styles: str


class SnapshotOut(BaseModel):
    id: uuid.UUID
    viewport: str
    final_url: str | None
    http_status: int | None
    created_at: datetime
    expires_at: datetime
    files: SnapshotFiles = Field(description="원본 파일 주소 (24시간 뒤 410)")


class ProjectOut(BaseModel):
    id: uuid.UUID
    source_type: str
    source_url: str | None
    created_at: datetime
    snapshots: list[SnapshotOut] = Field(default_factory=list)


class JobRef(BaseModel):
    id: str
    status: str
    url: str = Field(description="상태 조회 주소")


class ProjectCreated(BaseModel):
    project: ProjectOut
    job: JobRef


class Progress(BaseModel):
    step: str
    percent: int


class JobOut(BaseModel):
    id: str
    queue: str
    status: str = Field(description="queued·started·finished·failed·deferred·scheduled·canceled·stopped")
    progress: Progress | None = None
    result: dict | None = Field(None, description="finished일 때 작업 결과")
    error: ErrorOut | None = Field(None, description="failed일 때 사용자에게 보여 줄 오류")
    enqueued_at: datetime | None = None
    ended_at: datetime | None = None
