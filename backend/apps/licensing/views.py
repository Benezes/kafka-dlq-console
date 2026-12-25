from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.service import record_event
from apps.common.exceptions import DomainError
from apps.licensing.service import install_license, license_status


class LicenseStatusView(APIView):
    def get(self, request):
        return Response(license_status())


class LicenseInstallView(APIView):
    def post(self, request):
        raw_key = str(request.data.get("license_key") or "").strip()
        if not raw_key:
            raise DomainError("license_key is required")
        claims = install_license(raw_key)
        record_event(
            actor=request.user.username,
            action="license.install",
            status="success",
            detail={"plan": claims.plan, "customer": claims.customer},
        )
        return Response(license_status())
