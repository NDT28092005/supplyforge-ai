"""Reconcile a legacy ingestion-session column without losing data.

Some existing MySQL databases contain ``sku_profile_storage_path`` from an
older profiling prototype, although the field was removed from Django's model
state. Because that database column is NOT NULL and has no server default,
creating a new IngestionSession fails before CSV profiling can start.

The state operation restores the compatibility field in Django. The database
operation preserves an existing column, normalises its server-side default,
and adds it with the same safe default only where it is absent.
"""

from django.db import migrations, models


def ensure_legacy_profile_storage_column(apps, schema_editor):
    session_model = apps.get_model('supplyforge', 'IngestionSession')
    table_name = session_model._meta.db_table
    existing_columns = {
        column.name
        for column in schema_editor.connection.introspection.get_table_description(
            schema_editor.connection.cursor(),
            table_name,
        )
    }
    table = schema_editor.quote_name(table_name)
    column = schema_editor.quote_name('sku_profile_storage_path')
    if 'sku_profile_storage_path' not in existing_columns:
        # SQLite and MySQL both accept this portable ADD COLUMN form. It is
        # needed for fresh SQLite development databases because the field is
        # restored through SeparateDatabaseAndState below.
        schema_editor.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} varchar(1024) NOT NULL DEFAULT ''"
        )
    elif schema_editor.connection.vendor == 'mysql':
        # A previous prototype left this column NOT NULL without a database
        # default. MySQL supports MODIFY COLUMN, allowing direct SQL inserts
        # and ORM inserts to use the same safe empty-string default.
        schema_editor.execute(
            f"ALTER TABLE {table} MODIFY COLUMN {column} varchar(1024) NOT NULL DEFAULT ''"
        )
    # SQLite cannot alter an existing column's default with ALTER TABLE. The
    # Django model default is sent on every ORM insert, so keeping the legacy
    # column unchanged is safe and avoids a destructive table rebuild.


class Migration(migrations.Migration):

    dependencies = [
        ('supplyforge', '0065_action_plan_assignment_and_sales_outcomes'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(
                    ensure_legacy_profile_storage_column,
                    migrations.RunPython.noop,
                ),
            ],
            state_operations=[
                migrations.AddField(
                    model_name='ingestionsession',
                    name='sku_profile_storage_path',
                    field=models.CharField(blank=True, default='', max_length=1024),
                ),
            ],
        ),
    ]
