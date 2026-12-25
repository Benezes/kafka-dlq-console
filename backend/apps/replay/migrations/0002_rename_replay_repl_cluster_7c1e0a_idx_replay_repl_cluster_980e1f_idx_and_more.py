from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('replay', '0001_initial'),
    ]

    operations = [
        migrations.RenameIndex(
            model_name='replayrecord',
            new_name='replay_repl_cluster_980e1f_idx',
            old_name='replay_repl_cluster_7c1e0a_idx',
        ),
        migrations.RenameIndex(
            model_name='replayrecord',
            new_name='replay_repl_created_d8a13c_idx',
            old_name='replay_repl_created_0b2c11_idx',
        ),
    ]
