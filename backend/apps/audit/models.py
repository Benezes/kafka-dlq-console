from django.db import models


class AuditEvent(models.Model):
    actor = models.CharField(max_length=150)
    action = models.CharField(max_length=64)
    status = models.CharField(max_length=32)
    cluster_id = models.IntegerField(null=True, blank=True)
    dlq_topic = models.CharField(max_length=249, blank=True)
    partition = models.IntegerField(null=True, blank=True)
    offset = models.BigIntegerField(null=True, blank=True)
    target_topic = models.CharField(max_length=249, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["-created_at"]),
            models.Index(fields=["action", "-created_at"]),
        ]
