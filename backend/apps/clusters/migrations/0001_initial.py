import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="Cluster",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, unique=True)),
                ("bootstrap_servers", models.CharField(max_length=500)),
                ("security_protocol", models.CharField(choices=[("PLAINTEXT", "Plaintext"), ("SASL_PLAINTEXT", "Sasl Plaintext"), ("SASL_SSL", "Sasl Ssl"), ("SSL", "Ssl")], default="PLAINTEXT", max_length=32)),
                ("sasl_mechanism", models.CharField(blank=True, choices=[("PLAIN", "Plain"), ("SCRAM-SHA-256", "Scram Sha 256"), ("SCRAM-SHA-512", "Scram Sha 512")], default="", max_length=32)),
                ("username_encrypted", models.TextField(blank=True, default="")),
                ("password_encrypted", models.TextField(blank=True, default="")),
                ("ssl_ca_encrypted", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="DlqTopic",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=249)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("cluster", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="dlq_topics", to="clusters.cluster")),
            ],
            options={"ordering": ["name"], "unique_together": {("cluster", "name")}},
        ),
    ]
