from django.urls import path

from apps.clusters.views import (
    ClusterDetailView,
    ClusterListCreateView,
    ClusterTestView,
    ClusterTopicsView,
    DlqTopicListCreateView,
)

urlpatterns = [
    path("clusters/", ClusterListCreateView.as_view(), name="cluster-list"),
    path("clusters/<int:cluster_id>/", ClusterDetailView.as_view(), name="cluster-detail"),
    path("clusters/<int:cluster_id>/test/", ClusterTestView.as_view(), name="cluster-test"),
    path("clusters/<int:cluster_id>/topics/", ClusterTopicsView.as_view(), name="cluster-topics"),
    path("clusters/<int:cluster_id>/dlq-topics/", DlqTopicListCreateView.as_view(), name="dlq-topic-list"),
]
