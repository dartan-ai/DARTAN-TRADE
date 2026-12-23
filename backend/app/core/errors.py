class DartanError(Exception):
    """Error de dominio que la API traduce a una respuesta con código y mensaje legible."""

    status = 400
    code = "error"

    def __init__(self, message: str, *, details: object = None):
        super().__init__(message)
        self.message = message
        self.details = details


class NotFound(DartanError):
    status, code = 404, "not_found"


class Conflict(DartanError):
    status, code = 409, "conflict"


class Unauthorized(DartanError):
    status, code = 401, "unauthorized"


class CodeRequired(Unauthorized):
    code = "code_required"


class Forbidden(DartanError):
    status, code = 403, "forbidden"


class TooManyRequests(DartanError):
    status, code = 429, "rate_limited"


class MarketDataUnavailable(DartanError):
    status, code = 503, "market_data_unavailable"


class RiskRejected(DartanError):
    status, code = 422, "risk_rejected"
