from pathlib import Path
from unittest.mock import patch

from app.media.ffmpeg import Ffmpeg


def test_extract_audio_uses_argument_list_and_no_shell(tmp_path: Path) -> None:
    source = tmp_path / "unsafe $(name).mp4"
    destination = tmp_path / "audio.wav"
    with patch("app.media.ffmpeg.run_process") as run:
        Ffmpeg().extract_audio(source, destination)
    arguments = run.call_args.args[0]
    assert arguments[0] == "ffmpeg"
    assert str(source) in arguments
    assert "-vn" in arguments
