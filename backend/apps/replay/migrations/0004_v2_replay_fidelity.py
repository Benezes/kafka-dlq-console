import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('clusters', '0002_v2_replay_fidelity'),
        ('replay', '0003_replayclaim'),
    ]

    operations = [
        migrations.AddField(
            model_name='replayrecord',
            name='consumer_group',
            field=models.CharField(blank=True, default='', max_length=255),
        ),
        migrations.AddField(
            model_name='replayrecord',
            name='target_offset',
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='replayrecord',
            name='target_partition',
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name='ReplayBatch',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('dlq_topic', models.CharField(max_length=249)),
                ('actor', models.CharField(max_length=150)),
                ('is_canary', models.BooleanField(default=False)),
                ('dlq_end_offsets', models.JSONField(default=dict)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('cluster', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='replay_batches', to='clusters.cluster')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.AddField(
            model_name='replayrecord',
            name='batch',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='records', to='replay.replaybatch'),
        ),
        migrations.AddIndex(
            model_name='replaybatch',
            index=models.Index(fields=['cluster', 'dlq_topic', '-created_at'], name='replay_repl_cluster_519f2a_idx'),
        ),
    ]
