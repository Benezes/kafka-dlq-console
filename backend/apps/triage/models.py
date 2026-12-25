from django.db import models

from apps.clusters.models import Cluster


class MessageRepair(models.Model):
    cluster = models.ForeignKey(Cluster, on_delete=models.CASCADE, related_name="repairs")
    dlq_topic = models.CharField(max_length=249)
    partition = models.IntegerField()
    offset = models.BigIntegerField()
    original_payload = models.TextField()
    original_headers = models.JSONField(default=list)
    repaired_payload = models.TextField()
    repaired_headers = models.JSONField(default=list)
    actor = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("cluster", "dlq_topic", "partition", "offset")
        ordering = ["-updated_at"]
