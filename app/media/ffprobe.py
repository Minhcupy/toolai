import json
from pathlib import Path
from typing import Any

from app.domain.errors import InvalidMediaError
from app.media.process import run_process


class Ffprobe:
    def __init__(self, binary: str = "ffprobe", timeout: int = 120) -> None:
        self.binary = binary
        self.timeout = timeout

    def probe(self, source: Path) -> dict[str, Any]:
        result = run_process(
            [self.binary, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(source)],
            self.timeout,
        )
        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError as error:
            raise InvalidMediaError("FFprobe không trả về JSON hợp lệ") from error
        if not data.get("streams"):
            raise InvalidMediaError("File không có media stream")
        return data

    @staticmethod
    def duration_ms(metadata: dict[str, Any]) -> int | None:
        value = metadata.get("format", {}).get("duration")
        return round(float(value) * 1000) if value is not None else None
