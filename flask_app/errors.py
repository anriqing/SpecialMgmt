"""Application-level validation errors."""


class ValidationError(Exception):
    def __init__(self, message):
        self.message = message
        super().__init__(message)

    @property
    def messages(self):
        return [self.message]
