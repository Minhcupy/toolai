from pathlib import Path

from app.media.process import run_process


class Ffmpeg:
    def __init__(self, binary: str = "ffmpeg", timeout: int = 7200) -> None:
        self.binary = binary
        self.timeout = timeout

    def extract_audio(self, source: Path, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        run_process(
            [
                self.binary,
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(source),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(destination),
            ],
            self.timeout,
        )
