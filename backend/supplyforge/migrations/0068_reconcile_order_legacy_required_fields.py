"""Restore ORM defaults for required legacy order columns.

Older SQLite and MySQL databases can retain operational-demand columns from a
previous branch. ``orders.status``, ``is_accounting`` and
``demand_eligibility_verified`` are NOT NULL in those databases. The lighter
Scale model originally omitted them, causing bulk CSV inserts to fail on
SQLite where an existing column cannot be given a default with ALTER TABLE.

The model state now owns these compatibility fields, so Django always sends
their safe defaults during inserts. Existing data is preserved; columns are
added only when a fresh database does not already contain them.
"""

from django.db import migrations, models


LEGACY_ORDER_FIELDS = {
    'status': "varchar(32) NOT NULL DEFAULT 'UNKNOWN'",
    'is_accounting': 'boolean NOT NULL DEFAULT 0',
    'demand_eligibility_verified': 'boolean NOT NULL DEFAULT 0',
}


def ensure_legacy_order_columns(apps, schema_editor):
    order_model = apps.get_model('supplyforge', 'Order')
    table_name = order_model._meta.db_table
    with schema_editor.connection.cursor() as cursor:
        existing_columns = {
            column.name
            for column in schema_editor.connection.introspection.get_table_description(
                cursor,
                table_name,
            )
        }

    table = schema_editor.quote_name(table_name)
    for column_name, definition in LEGACY_ORDER_FIELDS.items():
        if column_name not in existing_columns:
            column = schema_editor.quote_name(column_name)
            schema_editor.execute(
                f'ALTER TABLE {table} ADD COLUMN {column} {definition}'
            )


class Migration(migrations.Migration):

    # ALTER TABLE is not transactional on MySQL. Every operation is
    # idempotent, so an interrupted deployment can safely run it again.
    atomic = False

    dependencies = [
        ('supplyforge', '0067_reconcile_legacy_nonnull_defaults'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(
                    ensure_legacy_order_columns,
                    migrations.RunPython.noop,
                ),
            ],
            state_operations=[
                migrations.AddField(
                    model_name='order',
                    name='status',
                    field=models.CharField(default='UNKNOWN', max_length=32),
                ),
                migrations.AddField(
                    model_name='order',
                    name='is_accounting',
                    field=models.BooleanField(default=False),
                ),
                migrations.AddField(
                    model_name='order',
                    name='demand_eligibility_verified',
                    field=models.BooleanField(default=False),
                ),
            ],
        ),
    ]
