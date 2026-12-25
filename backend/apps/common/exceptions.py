from __future__ import annotations

import logging

from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger("apps.common")


class DomainError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 400,
        code: str = "domain_error",
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details or {}


def api_exception_handler(exc, context):
    if isinstance(exc, DomainError):
        payload = {"detail": exc.message, "code": exc.code}
        payload.update(exc.details)
        return Response(payload, status=exc.status_code)
    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled API error")
        return Response({"detail": "Internal server error", "code": "internal_error"}, status=500)
    return response
