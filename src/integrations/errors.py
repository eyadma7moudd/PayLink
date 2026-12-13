class BillerIntegrationError(Exception):
    """Base error for failures while communicating with an external biller."""


class BillerUnavailableError(BillerIntegrationError):
    """The biller cannot be reached or returned a transport-level failure."""


class BillerProtocolError(BillerIntegrationError):
    """The biller response does not match its agreed contract."""


class BillerValidationError(BillerIntegrationError):
    """The request or biller response contains invalid business data."""


class UnsupportedBillerError(BillerIntegrationError):
    """No adapter is registered for the requested biller code."""
