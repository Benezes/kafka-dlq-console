from django.db import migrations, models


HEADER_FIELDS = ("original_headers", "repaired_headers")


def convert_headers_to_lists(apps, schema_editor):
    repairs = apps.get_model("triage", "MessageRepair").objects.using(schema_editor.connection.alias)
    for repair in repairs.iterator():
        for field in HEADER_FIELDS:
            headers = getattr(repair, field)
            if isinstance(headers, dict):
                entries = [{"name": name, "value": value, "encoding": "text"} for name, value in headers.items()]
                setattr(repair, field, entries)
        repair.save(update_fields=HEADER_FIELDS)


class Migration(migrations.Migration):

    dependencies = [
        ("triage", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="messagerepair",
            name="original_headers",
            field=models.JSONField(default=list),
        ),
        migrations.AlterField(
            model_name="messagerepair",
            name="repaired_headers",
            field=models.JSONField(default=list),
        ),
        migrations.RunPython(convert_headers_to_lists, migrations.RunPython.noop),
    ]
