from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.clusters.models import Cluster
from apps.common.exceptions import DomainError
from apps.replay.models import ReplayBatch, ReplayClaim, ReplayRecord

Coord = tuple[int, int]

_ABANDONED_CLAIM_AGE = timedelta(minutes=15)


class ReplayRepository:
    def successful_coords(self, cluster: Cluster, topic: str, coords: Iterable[Coord]) -> set[Coord]:
        wanted = set(coords)
        rows = self._successes(cluster, topic).filter(
            partition__in={partition for partition, _ in wanted},
            offset__in={offset for _, offset in wanted},
        )
        return wanted.intersection(rows.values_list("partition", "offset"))

    def latest_success_at(self, cluster: Cluster, topic: str) -> dict[Coord, datetime]:
        latest: dict[Coord, datetime] = {}
        rows = self._successes(cluster, topic).values_list("partition", "offset", "created_at")
        for partition, offset, created_at in rows:
            key = (partition, offset)
            current = latest.get(key)
            if current is None or created_at > current:
                latest[key] = created_at
        return latest

    def success_count_today(self) -> int:
        today = timezone.now().date()
        return ReplayRecord.objects.filter(
            created_at__date=today,
            status=ReplayRecord.Status.SUCCESS,
        ).count()

    def try_claim(self, cluster: Cluster, topic: str, partition: int, offset: int) -> bool:
        try:
            with transaction.atomic():
                ReplayClaim.objects.create(
                    cluster=cluster,
                    dlq_topic=topic,
                    partition=partition,
                    offset=offset,
                )
            return True
        except IntegrityError:
            return False

    def reclaim_abandoned(self, cluster: Cluster, topic: str, partition: int, offset: int) -> bool:
        now = timezone.now()
        reclaimed = ReplayClaim.objects.filter(
            cluster=cluster,
            dlq_topic=topic,
            partition=partition,
            offset=offset,
            created_at__lt=now - _ABANDONED_CLAIM_AGE,
        ).update(created_at=now)
        return reclaimed == 1

    def release_claim(self, cluster: Cluster, topic: str, partition: int, offset: int) -> None:
        ReplayClaim.objects.filter(
            cluster=cluster,
            dlq_topic=topic,
            partition=partition,
            offset=offset,
        ).delete()

    def create_batch(self, **kwargs) -> ReplayBatch:
        return ReplayBatch.objects.create(**kwargs)

    def get_batch(self, batch_id: UUID) -> ReplayBatch:
        try:
            return ReplayBatch.objects.select_related("cluster").get(pk=batch_id)
        except ReplayBatch.DoesNotExist as exc:
            raise DomainError("Replay batch not found", status_code=404, code="not_found") from exc

    def recent_batches(self, cluster: Cluster, topic: str, limit: int = 5):
        batches = ReplayBatch.objects.filter(cluster=cluster, dlq_topic=topic).annotate(
            replayed=Count("records", filter=Q(records__status=ReplayRecord.Status.SUCCESS)),
            failed=Count("records", filter=Q(records__status=ReplayRecord.Status.FAILED)),
        )
        return batches.order_by("-created_at")[:limit]

    def batch_successes(self, batch: ReplayBatch) -> list[ReplayRecord]:
        return list(batch.records.filter(status=ReplayRecord.Status.SUCCESS))

    def record(self, **kwargs) -> ReplayRecord:
        return ReplayRecord.objects.create(**kwargs)

    def history(self, limit: int = 200):
        return ReplayRecord.objects.all()[:limit]

    @staticmethod
    def _successes(cluster: Cluster, topic: str):
        return ReplayRecord.objects.filter(
            cluster=cluster,
            dlq_topic=topic,
            status=ReplayRecord.Status.SUCCESS,
        )


replay_repository = ReplayRepository()
