import json
from pathlib import Path

from app.media.ffprobe import Ffprobe
from app.stages.base import Stage


class ProbeMediaStage(Stage):
    name = "PROBE_MEDIA"

    def __init__(self, ffprobe: Ffprobe) -> None:
        self.ffprobe = ffprobe

    def execute(self, source: Path, output_directory: Path) -> list[tuple[Path, str, str]]:
        metadata = self.ffprobe.probe(source)
        output_directory.mkdir(parents=True, exist_ok=True)
        output = output_directory / "metadata.json"
        output.write_text(json.dumps(metadata, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        return [(output, "MEDIA_METADATA", "application/json")]
