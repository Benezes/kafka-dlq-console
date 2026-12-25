from django.urls import path

from apps.licensing.views import LicenseInstallView, LicenseStatusView

urlpatterns = [
    path("license/", LicenseStatusView.as_view(), name="license-status"),
    path("license/install/", LicenseInstallView.as_view(), name="license-install"),
]
