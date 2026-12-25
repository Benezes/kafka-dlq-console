from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from apps.clusters.models import Cluster
from apps.triage.models import MessageRepair

Coord = tuple[int, int]

_IDENTITY_FIELDS = ("cluster", "dlq_topic", "partition", "offset")
_WORKING_FIELDS = ("repaired_payload", "repaired_headers", "actor", "updated_at")
_WRITE_BATCH = 200


class RepairRepository:
    def for_coords(self, cluster: Cluster, topic: str, coords: Iterable[Coord]) -> dict[Coord, MessageRepair]:
        wanted = set(coords)
        rows = MessageRepair.objects.filter(
            cluster=cluster,
            dlq_topic=topic,
            partition__in={partition for partition, _ in wanted},
            offset__in={offset for _, offset in wanted},
        )
        return {coord: row for row in rows if (coord := (row.partition, row.offset)) in wanted}

    def updated_at(self, cluster: Cluster, topic: str) -> dict[Coord, datetime]:
        rows = MessageRepair.objects.filter(cluster=cluster, dlq_topic=topic).values_list(
            "partition", "offset", "updated_at"
        )
        return {(partition, offset): updated_at for partition, offset, updated_at in rows}

    def save_all(self, repairs: list[MessageRepair]) -> None:
        MessageRepair.objects.bulk_create(
            repairs,
            batch_size=_WRITE_BATCH,
            update_conflicts=True,
            unique_fields=_IDENTITY_FIELDS,
            update_fields=_WORKING_FIELDS,
        )


repair_repository = RepairRepository()
