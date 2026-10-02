from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_generic_proposal_engine"),
    ]

    operations = [
        migrations.AddField(
            model_name="proposal",
            name="follow_up_at",
            field=models.DateTimeField(
                blank=True,
                help_text="Momento em que o técnico abriu a retomada da proposta pelo BK Capta.",
                null=True,
                verbose_name="Follow-up iniciado em",
            ),
        ),
        migrations.AlterField(
            model_name="proposalevent",
            name="event",
            field=models.CharField(
                choices=[
                    ("SENT", "Enviada"),
                    ("VIEWED", "Visualizada"),
                    ("ACCEPTED", "Aceita"),
                    ("DECLINED", "Recusada"),
                    ("FOLLOW_UP", "Follow-up iniciado"),
                ],
                max_length=12,
            ),
        ),
    ]
