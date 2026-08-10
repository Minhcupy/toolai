from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class Stage(ABC):
    name: str

    @abstractmethod
    def execute(self, source: Path, output_directory: Path) -> list[tuple[Path, str, str]]:
        """Return tuples of local path, artifact type and MIME type."""
