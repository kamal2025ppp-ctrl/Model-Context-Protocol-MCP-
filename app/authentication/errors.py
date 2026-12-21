"""Safe authentication error codes without raw credentials."""


class AuthError(Exception):
    def __init__(self, status: int, code: str, *, retry_after: int = 60):
        super().__init__(code)
        self.status = status
        self.code = code
        self.retry_after = retry_after
