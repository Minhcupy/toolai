from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "local"
    api_port: int = 8090
    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/%2F"
    rabbitmq_command_queue: str = "worker.cpu.commands.v1"
    rabbitmq_event_exchange: str = "media.events"
    s3_endpoint: str = "http://localhost:9000"
    s3_region: str = "us-east-1"
    s3_bucket: str = "tool-media"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    temp_root: Path = Path(".toolai-tmp")
    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"
    max_stage_seconds: int = Field(default=7200, ge=30)


@lru_cache
def get_settings() -> Settings:
    return Settings()
