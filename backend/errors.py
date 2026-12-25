class AppError(Exception):
    """An error with a message that can be shown to the user."""

    def __init__(self, message: str, status: int = 400, code: str = "error"):
        super().__init__(message)
        self.message, self.status, self.code = message, status, code
