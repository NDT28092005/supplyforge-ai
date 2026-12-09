"""Retain split-conformal uncertainty evidence for temporal SHADOW cohorts."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("supplyforge", "0096_odoo_slow_moving_typed_queue_projection"),
    ]

    operations = [
        migrations.AddField(
            model_name="temporalshadowprediction",
            name="uncertainty_json",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
