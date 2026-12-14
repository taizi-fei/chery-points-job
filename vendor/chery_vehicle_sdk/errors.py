class CheryError(Exception):
    """Errors contain status codes, never request headers or account tokens."""

class ProtocolError(CheryError):
    pass

class TransportError(CheryError):
    pass

class AuthenticationError(CheryError):
    pass

class UnsupportedFeature(CheryError):
    pass

class BusinessError(CheryError):
    def __init__(self, code, operation, *, server_message=None):
        self.code = str(code)
        self.operation = operation
        self.server_message = str(server_message) if server_message is not None else ""
        super().__init__(f"{operation}: business code {self.code}")

class CommandUncertain(CheryError):
    def __init__(self, ticket):
        self.ticket = ticket
        if ticket.platform == 1 and not ticket.seq:
            message = "Command delivery is uncertain and server sequence is unavailable; verify physical state. Do not resubmit automatically."
        else:
            message = "Command delivery is uncertain; query this ticket. Do not resubmit automatically."
        super().__init__(message)

class CommandTimeout(CheryError):
    def __init__(self, ticket):
        self.ticket = ticket
        super().__init__("No matching final receipt before timeout; physical state is unknown.")
