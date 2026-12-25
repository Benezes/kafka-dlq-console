from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('audit', '0001_initial'),
    ]

    operations = [
        migrations.RenameIndex(
            model_name='auditevent',
            new_name='audit_audit_created_e208ff_idx',
            old_name='audit_audit_created_6b0a11_idx',
        ),
        migrations.RenameIndex(
            model_name='auditevent',
            new_name='audit_audit_action_9e2202_idx',
            old_name='audit_audit_action_1c2d22_idx',
        ),
    ]
