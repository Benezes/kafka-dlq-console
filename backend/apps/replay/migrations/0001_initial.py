import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [("clusters", "0001_initial")]
    operations = [
        migrations.CreateModel(
            name="ReplayRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("dlq_topic", models.CharField(max_length=249)),
                ("partition", models.IntegerField()),
                ("offset", models.BigIntegerField()),
                ("target_topic", models.CharField(max_length=249)),
                ("actor", models.CharField(max_length=150)),
                ("status", models.CharField(choices=[("success", "Success"), ("failed", "Failed"), ("skipped", "Skipped")], max_length=16)),
                ("forced", models.BooleanField(default=False)),
                ("force_reason", models.CharField(blank=True, default="", max_length=500)),
                ("retry_count", models.IntegerField(default=0)),
                ("error", models.CharField(blank=True, default="", max_length=500)),
                ("dry_run", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("cluster", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="replays", to="clusters.cluster")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddIndex(
            model_name="replayrecord",
            index=models.Index(fields=["cluster", "dlq_topic", "partition", "offset"], name="replay_repl_cluster_7c1e0a_idx"),
        ),
        migrations.AddIndex(
            model_name="replayrecord",
            index=models.Index(fields=["created_at"], name="replay_repl_created_0b2c11_idx"),
        ),
    ]
