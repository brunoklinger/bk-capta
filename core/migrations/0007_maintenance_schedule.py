from django.db import migrations, models
import django.db.models.deletion


def add_climate_maintenance_default(apps, schema_editor):
    ProposalTemplate = apps.get_model("core", "ProposalTemplate")
    try:
        template = ProposalTemplate.objects.using(schema_editor.connection.alias).get(slug="climatizacao")
    except ProposalTemplate.DoesNotExist:
        return
    defaults = dict(template.defaults or {})
    defaults.setdefault("maintenance_interval_months", 6)
    template.defaults = defaults
    template.save(update_fields=["defaults"])


def remove_climate_maintenance_default(apps, schema_editor):
    ProposalTemplate = apps.get_model("core", "ProposalTemplate")
    try:
        template = ProposalTemplate.objects.using(schema_editor.connection.alias).get(slug="climatizacao")
    except ProposalTemplate.DoesNotExist:
        return
    defaults = dict(template.defaults or {})
    defaults.pop("maintenance_interval_months", None)
    template.defaults = defaults
    template.save(update_fields=["defaults"])


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0006_climate_asset_labels"),
    ]

    operations = [
        migrations.CreateModel(
            name="MaintenanceSchedule",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("due_date", models.DateField(verbose_name="Próxima manutenção")),
                ("interval_months", models.PositiveSmallIntegerField(blank=True, null=True, verbose_name="Intervalo em meses")),
                ("status", models.CharField(choices=[("PENDING", "Pendente"), ("COMPLETED", "Concluída"), ("CANCELLED", "Cancelada")], default="PENDING", max_length=12)),
                ("last_contacted_at", models.DateTimeField(blank=True, null=True, verbose_name="Último contato")),
                ("contact_count", models.PositiveIntegerField(default=0, verbose_name="Contatos")),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("cancelled_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("asset", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="maintenance_schedules", to="core.asset")),
                ("source_service_record", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="maintenance_schedule", to="core.servicerecord", verbose_name="Serviço de origem")),
            ],
            options={
                "ordering": ["due_date", "id"],
            },
        ),
        migrations.RunPython(add_climate_maintenance_default, remove_climate_maintenance_default),
    ]
