class StageError(RuntimeError):
    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class InvalidMediaError(StageError):
    def __init__(self, message: str) -> None:
        super().__init__("INVALID_MEDIA", message, retryable=False)
