import shutil
from importlib.metadata import PackageNotFoundError, version

from fastapi import FastAPI, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.config import get_settings

try:
    APP_VERSION = version("toolai")
except PackageNotFoundError:
    APP_VERSION = "dev"

app = FastAPI(title="ToolAI Worker API", version=APP_VERSION, docs_url="/docs")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "UP", "version": APP_VERSION}


@app.get("/ready")
def ready(response: Response) -> dict[str, object]:
    settings = get_settings()
    binaries = {
        "ffmpeg": shutil.which(settings.ffmpeg_binary),
        "ffprobe": shutil.which(settings.ffprobe_binary),
    }
    is_ready = all(binaries.values())
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "UP" if is_ready else "NOT_READY", "binaries": binaries}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
