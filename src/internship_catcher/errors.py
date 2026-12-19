"""Runtime errors for callers that need to distinguish login from no matches."""


class LoginRequired(RuntimeError):
    pass


class VerificationRequired(RuntimeError):
    """The platform has paused access. Stop collecting until the user resolves it."""
