from __future__ import annotations

import subprocess
from collections.abc import Sequence

from app.domain.errors import StageError


def run_process(arguments: Sequence[str], timeout: int) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            list(arguments),
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
        )
    except FileNotFoundError as error:
        raise StageError("BINARY_NOT_FOUND", f"Không tìm thấy executable: {arguments[0]}") from error
    except subprocess.TimeoutExpired as error:
        raise StageError(
            "STAGE_TIMEOUT", "Media process vượt quá thời gian cho phép", retryable=True
        ) from error
    except subprocess.CalledProcessError as error:
        message = (error.stderr or "Media process failed")[-2000:]
        raise StageError("MEDIA_PROCESS_FAILED", message, retryable=False) from error
