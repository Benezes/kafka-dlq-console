from __future__ import annotations

from apps.clusters.models import Cluster, DlqTopic
from apps.common.exceptions import DomainError


class ClusterRepository:
    def list(self):
        return Cluster.objects.all()

    def count(self) -> int:
        return Cluster.objects.count()

    def get(self, cluster_id: int) -> Cluster:
        try:
            return Cluster.objects.get(pk=cluster_id)
        except Cluster.DoesNotExist as exc:
            raise DomainError("Cluster not found", status_code=404, code="not_found") from exc

    def save(self, cluster: Cluster) -> Cluster:
        cluster.save()
        return cluster

    def delete(self, cluster: Cluster) -> None:
        cluster.delete()


class DlqTopicRepository:
    def list_for_cluster(self, cluster_id: int):
        return DlqTopic.objects.filter(cluster_id=cluster_id)

    def active_count(self) -> int:
        return DlqTopic.objects.filter(is_active=True).count()

    def get_registered(self, cluster: Cluster, topic: str) -> DlqTopic:
        try:
            return DlqTopic.objects.get(cluster=cluster, name=topic)
        except DlqTopic.DoesNotExist as exc:
            raise DomainError("DLQ topic is not registered", status_code=404, code="not_found") from exc

    def create(self, cluster: Cluster, name: str, is_active: bool) -> DlqTopic:
        return DlqTopic.objects.create(cluster=cluster, name=name, is_active=is_active)


cluster_repository = ClusterRepository()
dlq_topic_repository = DlqTopicRepository()
