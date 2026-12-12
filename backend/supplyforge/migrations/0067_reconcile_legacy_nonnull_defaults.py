"""Make legacy, no-longer-modelled columns safe for the current application.

Some databases were previously migrated from the richer Integrate branch and
therefore retain columns that do not exist in the Scale Django models. A few
of those columns are ``NOT NULL`` without a database default. Django correctly
omits unknown columns during inserts, but MySQL then rejects otherwise-valid
imports. This migration preserves every legacy column and every existing value;
it only supplies a conservative default for an omitted value.
"""

from django.db import migrations


# Definitions are deliberately static rather than derived from request data.
# They retain the existing MySQL types and only add safe defaults for the
# current Scale data contract.
LEGACY_REQUIRED_DEFAULTS = {
    'inventory_records': {
        'canonical_sku': "varchar(255) NOT NULL DEFAULT ''",
        'warehouse_code': "varchar(128) NOT NULL DEFAULT ''",
        'lifecycle_status': "varchar(32) NOT NULL DEFAULT 'UNKNOWN'",
        'as_of_verified': 'tinyint(1) NOT NULL DEFAULT 0',
        'source_checksum': "varchar(64) NOT NULL DEFAULT ''",
        'source_snapshot_id': "varchar(128) NOT NULL DEFAULT ''",
    },
    'orders': {
        # The lightweight Scale import does not claim an unprovided source
        # order state. UNKNOWN is truthful and avoids silently marking an
        # order as fulfilled or cancelled.
        'status': "varchar(32) NOT NULL DEFAULT 'UNKNOWN'",
        'is_accounting': 'tinyint(1) NOT NULL DEFAULT 0',
        'demand_eligibility_verified': 'tinyint(1) NOT NULL DEFAULT 0',
    },
    'supplyforge_slowmovingriskassessment': {
        'eligibility_status': "varchar(32) NOT NULL DEFAULT 'UNVERIFIED'",
    },
    'decision_records': {
        'source_key': "varchar(128) NOT NULL DEFAULT ''",
        'source_scope_fingerprint': "varchar(64) NOT NULL DEFAULT ''",
        'source_snapshot_fingerprint': "varchar(64) NOT NULL DEFAULT ''",
        'projection_status': "varchar(32) NOT NULL DEFAULT 'PENDING'",
        'evidence_state': "varchar(32) NOT NULL DEFAULT 'PENDING'",
    },
    'action_plans': {
        'strategy_override_reason_code': "varchar(48) NOT NULL DEFAULT ''",
    },
}


def reconcile_legacy_nonnull_defaults(apps, schema_editor):
    # The deployed stack uses MySQL. Fresh databases and SQLite test databases
    # do not contain these legacy-only columns, so they require no operation.
    if schema_editor.connection.vendor != 'mysql':
        return

    with schema_editor.connection.cursor() as cursor:
        for table_name, columns in LEGACY_REQUIRED_DEFAULTS.items():
            quoted_table = schema_editor.quote_name(table_name)
            try:
                cursor.execute(f'SHOW COLUMNS FROM {quoted_table}')
            except Exception:
                # A table absent from an intentionally minimal installation is
                # outside the compatibility scope of this migration.
                continue

            existing = {row[0]: row for row in cursor.fetchall()}
            for column_name, definition in columns.items():
                column = existing.get(column_name)
                # SHOW COLUMNS returns (field, type, null, key, default, extra).
                # Only repair the unsafe shape; never overwrite an existing
                # database default selected by a previous deployment.
                if column and column[2] == 'NO' and column[4] is None:
                    quoted_column = schema_editor.quote_name(column_name)
                    schema_editor.execute(
                        f'ALTER TABLE {quoted_table} MODIFY COLUMN {quoted_column} {definition}'
                    )


class Migration(migrations.Migration):

    # MySQL cannot roll back ALTER TABLE statements. This compatibility repair
    # is intentionally idempotent, so each safe column adjustment may commit
    # independently.
    atomic = False

    dependencies = [
        ('supplyforge', '0066_reconcile_ingestion_session_profile_storage'),
    ]

    operations = [
        migrations.RunPython(
            reconcile_legacy_nonnull_defaults,
            migrations.RunPython.noop,
        ),
    ]
