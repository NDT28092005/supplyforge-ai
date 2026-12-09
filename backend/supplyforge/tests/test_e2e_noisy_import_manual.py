"""Manual-opt-in E2E verification for the large merchant CSV fixture.

This case deliberately stays out of the ordinary test suite: parsing and
persisting 109,750 source rows is useful release evidence, but too costly for
every developer and CI run.  It is enabled only with RUN_E2E_NOISY_IMPORT=1.
"""

from __future__ import annotations

import os
from datetime import date, datetime, time
from pathlib import Path
from unittest import skipUnless

from django.test import TestCase
from django.utils import timezone

from supplyforge.models import (
    DatasetVersion,
    IngestionSession,
    InventoryRecord,
    OrderItem,
    Product,
    SlowMovingRiskAssessment,
    User,
    Workspace,
)
from supplyforge.services.ingestion import DynamicFileImportService
from supplyforge.services.slow_moving_run_service import SlowMovingRunService


FIXTURE_NAME = 'e2e_noisy_import_5000_skus.csv'


def resolve_fixture_path() -> Path:
    """Find the opt-in fixture in a checkout or a read-only Docker mount.

    The deploy image deliberately does not include a 20 MB synthetic test
    fixture.  Local Docker verification mounts ``./test-data`` at
    ``/test-data`` instead.  An explicit path also makes the test usable in CI
    without coupling it to either directory layout.
    """
    configured_path = os.environ.get('E2E_NOISY_IMPORT_FIXTURE', '').strip()
    candidates = [
        Path(configured_path) if configured_path else None,
        Path(__file__).resolve().parents[3] / 'test-data' / FIXTURE_NAME,
        Path('/test-data') / FIXTURE_NAME,
        Path('/app/test-data') / FIXTURE_NAME,
    ]
    return next((path for path in candidates if path and path.is_file()), candidates[1])


FIXTURE_PATH = resolve_fixture_path()


@skipUnless(
    os.environ.get('RUN_E2E_NOISY_IMPORT') == '1',
    'Set RUN_E2E_NOISY_IMPORT=1 to run the large CSV import verification.',
)
class NoisyImportEndToEndTests(TestCase):
    """Verify the merchant-facing CSV route with valid, realistic noise."""

    def setUp(self):
        self.owner = User.objects.create(
            email='e2e-noisy-import@example.test',
            status=User.STATUS_ACTIVE,
            is_email_verified=True,
            role=User.ROLE_OWNER,
        )
        self.workspace = Workspace.objects.create(
            name='Kiểm thử import CSV nhiễu',
            slug='e2e-noisy-import',
            owner=self.owner,
        )
        self.session = IngestionSession.objects.create(
            workspace=self.workspace,
            original_filename=FIXTURE_PATH.name,
            session_type='INITIAL',
            status='COMPLETED',
            # These are source facts, declared before the deterministic run;
            # they prevent the test from relying on worker completion time.
            date_range_start=date(2026, 5, 5),
            date_range_end=date(2026, 10, 29),
        )
        self.version = DatasetVersion.objects.create(
            workspace=self.workspace,
            ingestion_session=self.session,
            version_number=1,
            version_label='v1.0',
            import_type='INITIAL',
            status=DatasetVersion.STATUS_ACTIVE,
            data_as_of=timezone.make_aware(datetime.combine(date(2026, 10, 29), time.max)),
        )

    def test_import_then_rule_assessment_has_reconcilable_counts(self):
        self.assertTrue(
            FIXTURE_PATH.is_file(),
            'Missing noisy import fixture. In Docker, mount '
            '`./test-data:/test-data:ro` or set E2E_NOISY_IMPORT_FIXTURE.',
        )

        with FIXTURE_PATH.open('rb') as source_file:
            imported = DynamicFileImportService.process_batch_import(
                source_file,
                {},
                str(self.owner.id),
                session_id=self.session.id,
                workspace_id=self.workspace.id,
                run_post_import_hooks=False,
            )

        # 108,750 COMPLETED + 500 CANCELLED + 500 exact duplicates.
        self.assertEqual(imported['status'], 'DATA_READY')
        self.assertEqual(imported['rows_received'], 109_750)
        self.assertEqual(imported['rows_valid'], 109_250)
        self.assertEqual(imported['rows_rejected'], 0)
        self.assertEqual(imported['duplicate_rows'], 500)
        self.assertEqual(imported['new_rows'], 109_250)
        self.assertEqual(imported['products_count'], 5_000)
        self.assertEqual(imported['order_items_count'], 109_250)
        self.assertEqual(imported['inventory_snapshots_created'], 5_000)
        self.assertEqual(imported['inventory_snapshot_incomplete_skus'], 0)
        self.assertEqual(Product.objects.filter(workspace=self.workspace).count(), 5_000)
        self.assertEqual(OrderItem.objects.filter(order__workspace=self.workspace).count(), 109_250)
        self.assertEqual(InventoryRecord.objects.filter(sku__workspace=self.workspace).count(), 5_000)

        assessment_run = SlowMovingRunService.run_csv_for_dataset(self.version)
        assessments = SlowMovingRiskAssessment.objects.filter(assessment_run=assessment_run)
        self.assertEqual(assessments.count(), 5_000)
        self.assertEqual(assessment_run.summary['eligible_skus'], 5_000)
        self.assertEqual(
            assessment_run.summary['risk_class_counts'],
            {
                'CRITICAL': 1_250,
                'HIGH_RISK': 1_250,
                'LOW_RISK': 1_250,
                'MEDIUM_RISK': 1_250,
            },
        )
