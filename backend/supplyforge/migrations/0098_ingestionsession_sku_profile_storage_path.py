from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('supplyforge', '0097_temporal_shadow_uncertainty'),
    ]

    operations = [
        migrations.AddField(
            model_name='ingestionsession',
            name='sku_profile_storage_path',
            field=models.CharField(blank=True, default='', max_length=1024),
        ),
    ]
