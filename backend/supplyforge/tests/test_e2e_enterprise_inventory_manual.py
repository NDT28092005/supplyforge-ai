"""Manual E2E regression for the merchant's 500-SKU enterprise CSV.

The fixture intentionally contains sales and a current-stock column, but not
the immutable inventory snapshot or transaction-completeness contract.  The
correct conclusion is therefore *not assessed*, never ``LOW_RISK``.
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
    SlowMovingRiskAssessment,
    User,
    Workspace,
)
from supplyforge.services.ingestion import DynamicFileImportService
from supplyforge.services.slow_moving_run_service import SlowMovingRunService


FIXTURE_NAME = 'enterprise_inventory_500_skus.csv'


def resolve_fixture_path() -> Path:
    configured = os.environ.get('E2E_ENTERPRISE_INVENTORY_FIXTURE', '').strip()
    candidates = [
        Path(configured) if configured else None,
        Path(__file__).resolve().parents[3] / 'test-data' / FIXTURE_NAME,
        Path('/test-data') / FIXTURE_NAME,
        Path('/app/test-data') / FIXTURE_NAME,
    ]
    return next((path for path in candidates if path and path.is_file()), candidates[1])


FIXTURE_PATH = resolve_fixture_path()


@skipUnless(
    os.environ.get('RUN_E2E_ENTERPRISE_INVENTORY') == '1',
    'Set RUN_E2E_ENTERPRISE_INVENTORY=1 to run the enterprise CSV regression.',
)
class EnterpriseInventoryEndToEndTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create(
            email='enterprise-inventory-e2e@example.test',
            status=User.STATUS_ACTIVE,
            is_email_verified=True,
            role=User.ROLE_OWNER,
        )
        self.workspace = Workspace.objects.create(
            name='Enterprise inventory E2E',
            slug='enterprise-inventory-e2e',
            owner=self.owner,
        )
        self.session = IngestionSession.objects.create(
            workspace=self.workspace,
            original_filename=FIXTURE_NAME,
            session_type='INITIAL',
            status='COMPLETED',
            date_range_start=date(2026, 2, 7),
            date_range_end=date(2026, 9, 30),
        )
        self.version = DatasetVersion.objects.create(
            workspace=self.workspace,
            ingestion_session=self.session,
            version_number=1,
            version_label='enterprise-v1',
            import_type='INITIAL',
            status=DatasetVersion.STATUS_ACTIVE,
            data_as_of=timezone.make_aware(datetime.combine(date(2026, 9, 30), time.max)),
        )

    def test_incomplete_enterprise_inventory_is_unassessed_not_low_risk(self):
        self.assertTrue(FIXTURE_PATH.is_file(), f'Missing fixture: {FIXTURE_PATH}')
        with FIXTURE_PATH.open('rb') as source_file:
            imported = DynamicFileImportService.process_batch_import(
                source_file,
                {
                    'itemSku': 'sku',
                    'orderDate': 'order_date',
                    'orderId': 'order_id',
                    'salesQuantity': 'quantity',
                    'stockOnHand': 'stock_on_hand',
                    'productName': 'product_name',
                    'price': 'unit_price',
                    'cost': 'cost_price',
                    'orderStatus': 'order_status',
                },
                str(self.owner.id),
                session_id=self.session.id,
                workspace_id=self.workspace.id,
                run_post_import_hooks=False,
            )

        self.assertEqual(imported['status'], 'DATA_READY')
        self.assertEqual(imported['rows_received'], 4_200)
        self.assertEqual(imported['rows_valid'], 4_200)
        self.assertEqual(imported['rows_rejected'], 0)
        self.assertEqual(imported['products_count'], 500)
        self.assertEqual(imported['inventory_snapshots_created'], 0)
        self.assertEqual(imported['inventory_snapshot_incomplete_skus'], 500)
        self.assertEqual(
            imported['inventory_snapshot_contract']['missing_source_fields'],
            [
                'INVENTORY_AS_OF_DATE_MISSING',
                'INVENTORY_SNAPSHOT_ID_MISSING',
                'LIFECYCLE_STATUS_MISSING',
                'WAREHOUSE_CODE_MISSING',
            ],
        )

        run = SlowMovingRunService.run_csv_for_dataset(self.version)
        assessments = SlowMovingRiskAssessment.objects.filter(assessment_run=run)
        self.assertEqual(assessments.count(), 500)
        self.assertEqual(assessments.filter(assessment_status='DATA_INCOMPLETE').count(), 500)
        self.assertEqual(assessments.filter(risk_class='UNASSESSED').count(), 500)
        self.assertEqual(assessments.filter(risk_class='LOW_RISK').count(), 0)
        self.assertEqual(run.summary['eligible_skus'], 0)
        self.assertEqual(run.summary['risk_class_counts'], {'UNASSESSED': 500})
        self.assertEqual(
            run.summary['eligibility_reason_counts'],
            {'NO_VERIFIED_INVENTORY_SNAPSHOT': 500},
        )
