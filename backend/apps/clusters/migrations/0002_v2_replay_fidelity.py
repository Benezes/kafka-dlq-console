from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('clusters', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='cluster',
            name='strip_headers',
            field=models.JSONField(blank=True, default=list),
        ),
    ]
