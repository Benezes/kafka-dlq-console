import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("replay", "0002_rename_replay_repl_cluster_7c1e0a_idx_replay_repl_cluster_980e1f_idx_and_more")]
    operations = [
        migrations.CreateModel(
            name="ReplayClaim",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("dlq_topic", models.CharField(max_length=249)),
                ("partition", models.IntegerField()),
                ("offset", models.BigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "cluster",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="replay_claims",
                        to="clusters.cluster",
                    ),
                ),
            ],
            options={"unique_together": {("cluster", "dlq_topic", "partition", "offset")}},
        )
    ]
