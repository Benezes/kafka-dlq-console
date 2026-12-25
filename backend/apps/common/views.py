from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@require_GET
def health(_request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok"})


@require_GET
def ready(_request: HttpRequest) -> JsonResponse:
    try:
        connection.ensure_connection()
    except Exception:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ready"})


@api_view(["GET"])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def csrf(_request) -> Response:
    return Response({"detail": "ok"})


def csrf_failure(_request: HttpRequest, reason: str = "") -> JsonResponse:
    return JsonResponse({"detail": "CSRF verification failed"}, status=403)


@require_GET
def spa_index(_request: HttpRequest) -> HttpResponse:
    index = Path(settings.FRONTEND_DIST) / "index.html"
    if not index.exists():
        return JsonResponse({"detail": "Frontend is not built"}, status=503)
    return HttpResponse(index.read_text(encoding="utf-8"), content_type="text/html; charset=utf-8")
