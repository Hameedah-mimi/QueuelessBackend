from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class DomainError(APIException):
    """A business-rule violation (double booking, invalid status change, ...).

    Raised from service functions so they stay independent of the view layer.
    """

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "The request could not be completed."
    default_code = "domain_error"

    def __init__(self, message=None, code=None, status_code=None, details=None):
        if status_code is not None:
            self.status_code = status_code
        self.details = details
        super().__init__(detail=message or self.default_detail, code=code or self.default_code)


def api_exception_handler(exc, context):
    """Return errors in one consistent shape: {"error": {"code", "message", "details"}}."""
    response = exception_handler(exc, context)
    if response is None:
        return None
    detail = response.data
    if isinstance(exc, DomainError):
        code, message, details = exc.get_codes(), str(exc.detail), exc.details
    elif isinstance(detail, dict) and set(detail.keys()) == {"detail"}:
        code = getattr(exc, "default_code", "error")
        message, details = str(detail["detail"]), None
    else:
        code, message, details = "validation_error", "Some fields are invalid.", detail
    response.data = {"error": {"code": code, "message": message, "details": details}}
    return response
