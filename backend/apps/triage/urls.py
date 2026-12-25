from django.urls import path

from apps.triage.views import (
    GroupRepairPreviewView,
    GroupRepairView,
    MessageInspectView,
    MessageRepairView,
    TriageScanView,
)

urlpatterns = [
    path("triage/scan/", TriageScanView.as_view(), name="triage-scan"),
    path("triage/messages/", MessageInspectView.as_view(), name="message-inspect"),
    path("triage/repairs/", MessageRepairView.as_view(), name="message-repair"),
    path("triage/groups/preview/", GroupRepairPreviewView.as_view(), name="group-repair-preview"),
    path("triage/groups/repair/", GroupRepairView.as_view(), name="group-repair"),
]
