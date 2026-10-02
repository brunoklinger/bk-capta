from django.db import migrations


def add_climate_asset_labels(apps, schema_editor):
    ProposalTemplate = apps.get_model("core", "ProposalTemplate")
    try:
        template = ProposalTemplate.objects.using(schema_editor.connection.alias).get(slug="climatizacao")
    except ProposalTemplate.DoesNotExist:
        return

    labels = dict(template.labels or {})
    labels.update({
        "asset_label": "Equipamento",
        "asset_plural_label": "Equipamentos",
        "asset_location_label": "Local de instalação",
    })
    template.labels = labels
    template.save(update_fields=["labels"])


def remove_climate_asset_labels(apps, schema_editor):
    ProposalTemplate = apps.get_model("core", "ProposalTemplate")
    try:
        template = ProposalTemplate.objects.using(schema_editor.connection.alias).get(slug="climatizacao")
    except ProposalTemplate.DoesNotExist:
        return

    labels = dict(template.labels or {})
    for key in ("asset_label", "asset_plural_label", "asset_location_label"):
        labels.pop(key, None)
    template.labels = labels
    template.save(update_fields=["labels"])


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0005_asset_service_record"),
    ]

    operations = [
        migrations.RunPython(add_climate_asset_labels, remove_climate_asset_labels),
    ]
