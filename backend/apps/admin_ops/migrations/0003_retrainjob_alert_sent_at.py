"""Hallazgo P2.6: marca de idempotencia de la alerta de despliegue abortado."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("admin_ops", "0002_retrainjob_unique_retrainjob_single_running"),
    ]

    operations = [
        migrations.AddField(
            model_name="retrainjob",
            name="alert_sent_at",
            field=models.DateTimeField(
                blank=True, editable=False, null=True, verbose_name="alerta enviada"
            ),
        ),
    ]
