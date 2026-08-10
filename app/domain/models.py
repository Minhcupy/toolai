from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class Artifact(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    type: str
    object_key: str = Field(alias="objectKey")
    checksum: str
    size: int = Field(ge=0)
    mime_type: str = Field(alias="mimeType")
    duration_ms: int | None = Field(default=None, alias="durationMs")
    metadata: dict[str, Any] = Field(default_factory=dict)
    producer_version: str = Field(default="toolai/0.1.0", alias="producerVersion")


class StagePayload(BaseModel):
    stage: str
    inputs: list[Artifact] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)


class StageCommand(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    event_id: UUID = Field(alias="eventId")
    event_type: str = Field(alias="eventType")
    event_version: int = Field(default=1, alias="eventVersion")
    occurred_at: datetime = Field(alias="occurredAt")
    correlation_id: UUID = Field(alias="correlationId")
    project_id: UUID = Field(alias="projectId")
    job_id: UUID = Field(alias="jobId")
    attempt: int = Field(default=1, ge=1)
    payload: StagePayload

    @property
    def idempotency_key(self) -> str:
        return f"{self.job_id}:{self.payload.stage}:{self.attempt}"


class StageEventPayload(BaseModel):
    stage: str
    progress: int | None = Field(default=None, ge=0, le=100)
    message: str | None = None
    artifacts: list[Artifact] = Field(default_factory=list)
    error_code: str | None = Field(default=None, alias="errorCode")
    retryable: bool | None = None


class StageEvent(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    event_id: UUID = Field(default_factory=uuid4, alias="eventId")
    event_type: str = Field(alias="eventType")
    event_version: int = Field(default=1, alias="eventVersion")
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC), alias="occurredAt")
    correlation_id: UUID = Field(alias="correlationId")
    causation_id: UUID = Field(alias="causationId")
    project_id: UUID = Field(alias="projectId")
    job_id: UUID = Field(alias="jobId")
    attempt: int
    payload: StageEventPayload

    @classmethod
    def from_command(
        cls,
        command: StageCommand,
        state: Literal["started", "progress", "completed", "failed", "cancelled"],
        **payload: Any,
    ) -> StageEvent:
        return cls(
            eventType=f"media.stage.{state}",
            correlationId=command.correlation_id,
            causationId=command.event_id,
            projectId=command.project_id,
            jobId=command.job_id,
            attempt=command.attempt,
            payload=StageEventPayload(stage=command.payload.stage, **payload),
        )
