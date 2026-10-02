import uuid

from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0004_proposal_follow_up"),
    ]

    operations = [
        migrations.CreateModel(
            name="Asset",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_token", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("name", models.CharField(max_length=180, verbose_name="Equipamento / ativo")),
                ("brand", models.CharField(blank=True, max_length=120, verbose_name="Marca")),
                ("model", models.CharField(blank=True, max_length=120, verbose_name="Modelo")),
                ("serial_number", models.CharField(blank=True, max_length=120, verbose_name="Número de série / identificação")),
                ("location", models.CharField(blank=True, max_length=255, verbose_name="Local de instalação / uso")),
                ("notes", models.TextField(blank=True, verbose_name="Observações")),
                ("is_active", models.BooleanField(default=True, verbose_name="Ativo")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("company", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="assets", to="core.companyprofile")),
                ("customer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assets", to="core.customer")),
            ],
            options={
                "ordering": ["customer__name", "name", "id"],
            },
        ),
        migrations.CreateModel(
            name="ServiceRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("certificate_token", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("service_date", models.DateField(default=django.utils.timezone.localdate, verbose_name="Data do serviço")),
                ("title", models.CharField(max_length=180, verbose_name="Serviço realizado")),
                ("description", models.TextField(blank=True, verbose_name="Descrição do serviço")),
                ("warranty_text", models.CharField(blank=True, max_length=180, verbose_name="Garantia")),
                ("warranty_until", models.DateField(blank=True, null=True, verbose_name="Garantia válida até")),
                ("notes", models.TextField(blank=True, verbose_name="Observações técnicas")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("asset", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="service_records", to="core.asset")),
                ("proposal", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="service_records", to="core.proposal", verbose_name="Proposta de origem")),
            ],
            options={
                "ordering": ["-service_date", "-created_at"],
            },
        ),
    ]
