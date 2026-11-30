"""rev 7: traza de decisión de distintividad en DistinctivenessResult.

Añade los tres campos que persisten la traza auditable producida por
``apps.ai_engine.distinctiveness_trace.build_trace`` (invocado por
``apps.exams.tasks.run_analysis`` rev 7 y escrito por
``apps.distinctiveness.services.save_distinctiveness`` rev 2):

- ``reasoning_steps``: pasos estructurados (title/detail); el último paso es
  siempre la decisión con su fundamento legal.
- ``criteria``:        criterios con evidencia concreta
                       (key/label/impact/evidence/source).
- ``model_version``:   versión del motor que produjo la evaluación.

Compatibilidad hacia atrás: opcionales/vacíos por defecto; SIN backfill —
las evaluaciones previas muestran el tab sin las secciones de razonamiento
(el frontend las oculta cuando llegan vacías).
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        # La 0002 que pegaste (crea DistinctivenessFeedback). Si tu nombre
        # real difiere (mira ls apps/distinctiveness/migrations/), ajústalo:
        ("distinctiveness", "0002_distinctivenessfeedback"),
    ]

    operations = [
        migrations.AddField(
            model_name="distinctivenessresult",
            name="reasoning_steps",
            field=models.JSONField(
                blank=True,
                default=list,
                help_text=(
                    "Traza estructurada de cómo se llegó a la decisión: lista "
                    "de dicts con title/detail. La construye el builder "
                    "determinista apps.ai_engine.distinctiveness_trace."
                    "build_trace; el último paso es siempre la decisión con "
                    "su fundamento legal."
                ),
                verbose_name="pasos de razonamiento",
            ),
        ),
        migrations.AddField(
            model_name="distinctivenessresult",
            name="criteria",
            field=models.JSONField(
                blank=True,
                default=list,
                help_text=(
                    "Criterios con evidencia concreta: lista de dicts con "
                    "key/label/impact/evidence/source (p. ej. término "
                    "genérico detectado con el término citado y su fuente)."
                ),
                verbose_name="criterios evaluados",
            ),
        ),
        migrations.AddField(
            model_name="distinctivenessresult",
            name="model_version",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Versión del motor/BETO que produjo esta evaluación.",
                max_length=64,
                verbose_name="versión del motor de IA",
            ),
        ),
    ]