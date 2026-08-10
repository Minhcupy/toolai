import logging

from app.config import get_settings
from app.messaging.consumer import WorkerConsumer
from app.runner import StageRunner
from app.stages.registry import build_registry
from app.storage import S3Storage


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = get_settings()
    storage = S3Storage(settings)
    WorkerConsumer(settings, StageRunner(settings, storage, build_registry(settings))).run()


if __name__ == "__main__":
    main()
