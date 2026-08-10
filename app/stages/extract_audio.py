from pathlib import Path

from app.media.ffmpeg import Ffmpeg
from app.stages.base import Stage


class ExtractAudioStage(Stage):
    name = "EXTRACT_AUDIO"

    def __init__(self, ffmpeg: Ffmpeg) -> None:
        self.ffmpeg = ffmpeg

    def execute(self, source: Path, output_directory: Path) -> list[tuple[Path, str, str]]:
        output = output_directory / "source.wav"
        self.ffmpeg.extract_audio(source, output)
        return [(output, "SOURCE_AUDIO", "audio/wav")]
