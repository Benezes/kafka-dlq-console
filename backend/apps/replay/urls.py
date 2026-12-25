from django.urls import path

from apps.replay.views import (
    ReplayBatchListView,
    ReplayExecuteView,
    ReplayHistoryView,
    ReplayPreviewView,
    ReplayVerifyView,
)

urlpatterns = [
    path("replay/preview/", ReplayPreviewView.as_view(), name="replay-preview"),
    path("replay/execute/", ReplayExecuteView.as_view(), name="replay-execute"),
    path("replay/history/", ReplayHistoryView.as_view(), name="replay-history"),
    path("replay/batches/", ReplayBatchListView.as_view(), name="replay-batches"),
    path("replay/batches/<uuid:batch_id>/verify/", ReplayVerifyView.as_view(), name="replay-verify"),
]
