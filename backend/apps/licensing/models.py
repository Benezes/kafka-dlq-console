from django.db import models


class LicenseRecord(models.Model):
    raw_key = models.TextField()
    plan = models.CharField(max_length=32)
    customer = models.CharField(max_length=200, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    installed_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-installed_at"]
