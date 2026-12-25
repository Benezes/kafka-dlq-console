from django.db import models


class Cluster(models.Model):
    class SecurityProtocol(models.TextChoices):
        PLAINTEXT = "PLAINTEXT"
        SASL_PLAINTEXT = "SASL_PLAINTEXT"
        SASL_SSL = "SASL_SSL"
        SSL = "SSL"

    class SaslMechanism(models.TextChoices):
        PLAIN = "PLAIN"
        SCRAM_SHA_256 = "SCRAM-SHA-256"
        SCRAM_SHA_512 = "SCRAM-SHA-512"

    name = models.CharField(max_length=120, unique=True)
    bootstrap_servers = models.CharField(max_length=500)
    security_protocol = models.CharField(
        max_length=32,
        choices=SecurityProtocol.choices,
        default=SecurityProtocol.PLAINTEXT,
    )
    sasl_mechanism = models.CharField(
        max_length=32,
        choices=SaslMechanism.choices,
        blank=True,
        default="",
    )
    username_encrypted = models.TextField(blank=True, default="")
    password_encrypted = models.TextField(blank=True, default="")
    ssl_ca_encrypted = models.TextField(blank=True, default="")
    strip_headers = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]


class DlqTopic(models.Model):
    cluster = models.ForeignKey(Cluster, on_delete=models.CASCADE, related_name="dlq_topics")
    name = models.CharField(max_length=249)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("cluster", "name")
        ordering = ["name"]
