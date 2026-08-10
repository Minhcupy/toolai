from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from app.config import Settings
from app.domain import Artifact, StageCommand
from app.domain.errors import StageError
from app.stages.base import Stage
from app.storage.base import ObjectStorage


class StageRunner:
    def __init__(self, settings: Settings, storage: ObjectStorage, registry: dict[str, Stage]) -> None:
        self.settings = settings
        self.storage = storage
        self.registry = registry

    def execute(self, command: StageCommand) -> list[Artifact]:
        stage = self.registry.get(command.payload.stage)
        if stage is None:
            raise StageError(
                "UNSUPPORTED_STAGE", f"Stage chưa được worker này hỗ trợ: {command.payload.stage}"
            )
        if not command.payload.inputs:
            raise StageError("MISSING_INPUT", "Stage cần ít nhất một input artifact")
        manifest_key = self._prefix(command) + "/manifest.json"
        if self.storage.exists(manifest_key):
            content = json.loads(self.storage.read_text(manifest_key))
            return [Artifact.model_validate(item) for item in content["artifacts"]]

        workspace = (
            self.settings.temp_root.resolve()
            / str(command.job_id)
            / command.payload.stage
            / str(command.attempt)
        ).resolve()
        self._ensure_within_root(workspace)
        try:
            workspace.mkdir(parents=True, exist_ok=False)
            source = workspace / "input" / "source.bin"
            self.storage.download(command.payload.inputs[0].object_key, source)
            outputs = stage.execute(source, workspace / "output")
            artifacts: list[Artifact] = []
            for path, artifact_type, mime_type in outputs:
                object_key = self._prefix(command) + "/" + path.name
                self.storage.upload(path, object_key, mime_type)
                artifacts.append(
                    Artifact(
                        type=artifact_type,
                        objectKey=object_key,
                        checksum=self._sha256(path),
                        size=path.stat().st_size,
                        mimeType=mime_type,
                    )
                )
            manifest = workspace / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "idempotencyKey": command.idempotency_key,
                        "artifacts": [a.model_dump(by_alias=True) for a in artifacts],
                    },
                    default=str,
                ),
                encoding="utf-8",
            )
            self.storage.upload(manifest, manifest_key, "application/json")
            return artifacts
        finally:
            if workspace.exists():
                shutil.rmtree(workspace)

    def _prefix(self, command: StageCommand) -> str:
        identity = f"projects/{command.project_id}/jobs/{command.job_id}/attempts/{command.attempt}"
        return f"{identity}/{command.payload.stage.lower()}"

    def _ensure_within_root(self, path: Path) -> None:
        root = self.settings.temp_root.resolve()
        if path != root and root not in path.parents:
            raise StageError("UNSAFE_TEMP_PATH", "Temporary path nằm ngoài TEMP_ROOT")

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
