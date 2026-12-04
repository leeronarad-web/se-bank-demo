class PolicyDenied(Exception):
    """Raised when a policy check fails. Rendered as HTTP 403."""

    def __init__(self, action: str, reason: str, resource: str = ""):
        super().__init__(reason)
        self.action, self.reason, self.resource = action, reason, resource


class NotFound(Exception):
    def __init__(self, what: str):
        super().__init__(what)
        self.what = what


class BadRequest(Exception):
    pass
