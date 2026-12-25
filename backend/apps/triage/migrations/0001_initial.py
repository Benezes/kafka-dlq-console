import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [("clusters", "0001_initial")]
    operations = [
        migrations.CreateModel(
            name="MessageRepair",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("dlq_topic", models.CharField(max_length=249)),
                ("partition", models.IntegerField()),
                ("offset", models.BigIntegerField()),
                ("original_payload", models.TextField()),
                ("original_headers", models.JSONField(default=dict)),
                ("repaired_payload", models.TextField()),
                ("repaired_headers", models.JSONField(default=dict)),
                ("actor", models.CharField(max_length=150)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("cluster", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="repairs", to="clusters.cluster")),
            ],
            options={"ordering": ["-updated_at"], "unique_together": {("cluster", "dlq_topic", "partition", "offset")}},
        )
    ]
