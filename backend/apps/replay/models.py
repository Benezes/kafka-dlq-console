import uuid

from django.db import models

from apps.clusters.models import Cluster


class ReplayBatch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cluster = models.ForeignKey(Cluster, on_delete=models.CASCADE, related_name="replay_batches")
    dlq_topic = models.CharField(max_length=249)
    actor = models.CharField(max_length=150)
    is_canary = models.BooleanField(default=False)
    dlq_end_offsets = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["cluster", "dlq_topic", "-created_at"]),
        ]


class ReplayRecord(models.Model):
    class Status(models.TextChoices):
        SUCCESS = "success"
        FAILED = "failed"
        SKIPPED = "skipped"

    cluster = models.ForeignKey(Cluster, on_delete=models.CASCADE, related_name="replays")
    dlq_topic = models.CharField(max_length=249)
    partition = models.IntegerField()
    offset = models.BigIntegerField()
    target_topic = models.CharField(max_length=249)
    target_partition = models.IntegerField(null=True, blank=True)
    target_offset = models.BigIntegerField(null=True, blank=True)
    consumer_group = models.CharField(max_length=255, blank=True, default="")
    batch = models.ForeignKey(ReplayBatch, on_delete=models.CASCADE, null=True, blank=True, related_name="records")
    actor = models.CharField(max_length=150)
    status = models.CharField(max_length=16, choices=Status.choices)
    forced = models.BooleanField(default=False)
    force_reason = models.CharField(max_length=500, blank=True, default="")
    retry_count = models.IntegerField(default=0)
    error = models.CharField(max_length=500, blank=True, default="")
    dry_run = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["cluster", "dlq_topic", "partition", "offset"]),
            models.Index(fields=["created_at"]),
        ]


class ReplayClaim(models.Model):
    cluster = models.ForeignKey(Cluster, on_delete=models.CASCADE, related_name="replay_claims")
    dlq_topic = models.CharField(max_length=249)
    partition = models.IntegerField()
    offset = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("cluster", "dlq_topic", "partition", "offset")
