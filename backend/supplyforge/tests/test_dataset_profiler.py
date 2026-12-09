import os
import tempfile
from django.test import TestCase
from django.test import override_settings
from rest_framework.test import APIRequestFactory
from supplyforge.models import IngestionSession, Workspace
from supplyforge.tests.fixture_builders import create_large_sales_orders_fixture
from supplyforge.views.dataset_profiling import get_dataset_profile
from supplyforge.services.dataset_profile_artifacts import (
    build_dataset_profile_artifacts,
    get_sku_profile_page,
)
from src.ingestion.dataset_profiler import DatasetProfiler
import pandas as pd


class DatasetProfilerTestCase(TestCase):
    """Test suite for Module 01 Data Ingestion — Task 02 Dataset Profiling."""

    def setUp(self):
        self.workspace = Workspace.objects.create(name="Test WS", slug="test-ws-profiler")
        self.fixture_dir = tempfile.TemporaryDirectory(prefix='supplyforge-profiler-')
        self.addCleanup(self.fixture_dir.cleanup)
        self.test_csv_path = create_large_sales_orders_fixture(self.fixture_dir.name)
        self.session = IngestionSession.objects.create(
            workspace=self.workspace,
            original_filename="large_sales_orders_50k.csv",
            storage_path=self.test_csv_path,
            status="PROFILED",
            total_rows=50000,
            total_columns=12,
        )

    def test_full_dataset_profiling(self):
        """Test full dataset profiling engine execution."""
        df = pd.read_csv(self.test_csv_path)
        profiler = DatasetProfiler(df=df, session_id=str(self.session.id))
        result = profiler.run_full_profile()

        # Check overview
        self.assertEqual(result['overview']['totalRecords'], 50000)
        self.assertEqual(result['overview']['uniqueSkus'], 8)
        self.assertEqual(result['overview']['observationPeriodDays'], 181)

        # Check readiness
        self.assertEqual(result['readiness']['status'], 'READY')
        self.assertEqual(result['readiness']['readinessScore'], 98.0)

        # Check sparsity metrics
        self.assertIn('avgZeroSalesRatePct', result['sparsity'])
        self.assertIn('avgSalesVelocity', result['sparsity'])

    def test_export_reports(self):
        """Test exporting all 4 report files to reports/."""
        df = pd.read_csv(self.test_csv_path)
        profiler = DatasetProfiler(df=df, session_id=str(self.session.id))
        profiler.run_full_profile()

        reports_dir = os.path.join(self.fixture_dir.name, 'reports')
        files = profiler.export_reports(output_dir=reports_dir)

        self.assertTrue(os.path.exists(files['dataset_profile']))
        self.assertTrue(os.path.exists(files['dataset_quality_report']))
        self.assertTrue(os.path.exists(files['data_quality_summary']))

    def test_profile_lookup_is_scoped_to_the_session_workspace(self):
        """A profile request must not fall back to another tenant's data."""
        other_workspace = Workspace.objects.create(name="Other WS", slug="other-ws-profiler")
        other_session = IngestionSession.objects.create(
            workspace=other_workspace,
            original_filename="other.csv",
            status="PROFILED",
        )
        request = APIRequestFactory().get(f'/api/v2/ingestion/sessions/{other_session.id}/profile/detail')
        request.tenant_context_validated = True
        request.workspace_id = self.workspace.id
        response = get_dataset_profile(request, other_session.id)

        self.assertEqual(response.status_code, 404)

    def test_worker_profile_artifact_serves_only_requested_sku_page(self):
        """The web path gets a bounded page, never a 50k-row dataframe."""
        # Local storage is intentionally redirected into the disposable test
        # directory so this test proves the artifact contract without keeping
        # report files in the repository.
        with override_settings(INGESTION_UPLOAD_DIR=self.fixture_dir.name):
            profile = build_dataset_profile_artifacts(self.session)
            self.session.refresh_from_db()
            page = get_sku_profile_page(self.session, page=1, page_size=3)

        self.assertEqual(profile['sku_profile_count'], 8)
        self.assertTrue(self.session.sku_profile_storage_path)
        self.assertEqual(page['total'], 8)
        self.assertEqual(len(page['items']), 3)
        self.assertEqual(page['totalPages'], 3)
