# Generated manually for the generic proposal engine foundation.

from django.db import migrations, models
import django.db.models.deletion


def seed_proposal_templates(apps, schema_editor):
    ProposalTemplate = apps.get_model("core", "ProposalTemplate")
    templates = ProposalTemplate.objects.using(schema_editor.connection.alias)
    templates.update_or_create(
        slug="geral",
        defaults={
            "name": "Geral",
            "segment": "",
            "description": "Modelo genérico para qualquer segmento.",
            "labels": {},
            "defaults": {},
            "is_active": True,
        },
    )
    templates.update_or_create(
        slug="climatizacao",
        defaults={
            "name": "Climatização",
            "segment": "Climatização",
            "description": "Primeiro modelo vertical do BK Capta, mantido como configuração e não como regra do motor.",
            "labels": {
                "service_title": "Serviço / solução",
                "items_heading": "Equipamentos e serviços incluídos",
                "additional_service": "Instalação / serviço",
            },
            "defaults": {
                "warranty": "90 dias",
            },
            "is_active": True,
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0002_companyprofile_last_proposal_number"),
    ]

    operations = [
        migrations.CreateModel(
            name="ProposalTemplate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, verbose_name="Nome do modelo")),
                ("slug", models.SlugField(max_length=80, unique=True, verbose_name="Identificador")),
                ("segment", models.CharField(blank=True, max_length=80, verbose_name="Segmento")),
                ("description", models.TextField(blank=True, verbose_name="Descrição")),
                ("labels", models.JSONField(blank=True, default=dict, help_text="Sobrescreve rótulos padrão da proposta. Ex.: items_heading, warranty.", verbose_name="Textos e rótulos")),
                ("defaults", models.JSONField(blank=True, default=dict, help_text="Valores iniciais para campos da proposta. Ex.: warranty, deadline, payment_terms.", verbose_name="Valores padrão")),
                ("is_active", models.BooleanField(default=True, verbose_name="Ativo")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["segment", "name"],
            },
        ),
        migrations.AddField(
            model_name="companyprofile",
            name="business_segment",
            field=models.CharField(blank=True, help_text="Ex.: Climatização, energia solar, móveis planejados, gráfica, marketing.", max_length=80, verbose_name="Segmento de atuação"),
        ),
        migrations.AddField(
            model_name="companyprofile",
            name="proposal_template",
            field=models.ForeignKey(blank=True, help_text="Opcional. Personaliza textos e valores padrão sem alterar o motor do sistema.", null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="companies", to="core.proposaltemplate", verbose_name="Modelo de proposta"),
        ),
        migrations.AlterField(
            model_name="proposal",
            name="customer",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="proposals", to="core.customer", verbose_name="Cliente"),
        ),
        migrations.AlterField(
            model_name="proposal",
            name="installation_fee",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=12, verbose_name="Serviço adicional"),
        ),
        migrations.AlterField(
            model_name="proposal",
            name="service_title",
            field=models.CharField(max_length=180, verbose_name="Título da proposta"),
        ),
        migrations.AlterField(
            model_name="proposalitem",
            name="title",
            field=models.CharField(max_length=180, verbose_name="Item / serviço"),
        ),
        migrations.RunPython(seed_proposal_templates, migrations.RunPython.noop),
    ]
