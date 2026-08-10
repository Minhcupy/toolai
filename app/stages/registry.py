from app.config import Settings
from app.media import Ffmpeg, Ffprobe
from app.stages.base import Stage
from app.stages.extract_audio import ExtractAudioStage
from app.stages.probe_media import ProbeMediaStage


def build_registry(settings: Settings) -> dict[str, Stage]:
    stages: list[Stage] = [
        ProbeMediaStage(Ffprobe(settings.ffprobe_binary)),
        ExtractAudioStage(Ffmpeg(settings.ffmpeg_binary, settings.max_stage_seconds)),
    ]
    return {stage.name: stage for stage in stages}
