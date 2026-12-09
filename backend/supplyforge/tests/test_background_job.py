from django.test import TestCase
from supplyforge.models import Workspace, BackgroundJob, IngestionSession
from supplyforge.tasks import _stage_finalize, run_import_pipeline


class BackgroundJobTestCase(TestCase):
    def setUp(self):
        self.workspace = Workspace.objects.create(name="Test Workspace", slug="test-workspace")
        
        self.session = IngestionSession.objects.create(
            workspace=self.workspace,
            original_filename="test_sales.csv",
            storage_path="/virtual/test_sales.csv",
            file_size_bytes=100,
            status="QUEUED"
        )
        self.job = BackgroundJob.objects.create(
            workspace=self.workspace,
            job_type="CSV_IMPORT",
            ingestion_session=self.session,
            status="PENDING",
            progress_pct=0
        )

    def test_job_creation(self):
        self.assertEqual(self.job.status, "PENDING")
        self.assertEqual(self.job.workspace, self.workspace)
        self.assertEqual(self.job.job_type, "CSV_IMPORT")

    def test_cancellation_request(self):
        self.job.status = "CANCEL_REQUESTED"
        self.job.save()

        res = run_import_pipeline(str(self.job.id))
        self.assertTrue(res.get("cancelled"))

        self.job.refresh_from_db()
        self.assertEqual(self.job.status, "CANCELLED")

    def test_finalization_persists_import_summary_for_completed_job(self):
        """The queue/status API must retain the totals after the worker exits."""
        self.session.total_rows = 12
        self.session.save(update_fields=['total_rows'])

        _stage_finalize(self.job, {
            'import_result': {'rows_valid': 10},
            'dataset_version': 'v1.0',
            'data_as_of': '2026-10-29T16:59:59+00:00',
            'lake_reconciliation': {'status': 'MATCHED'},
        })

        self.job.refresh_from_db()
        self.assertEqual(self.job.result_summary_json, {
            'rowsProcessed': 12,
            'rowsValid': 10,
            'session_id': str(self.session.id),
            'filename': 'test_sales.csv',
            'datasetVersion': 'v1.0',
            'dataAsOf': '2026-10-29T16:59:59+00:00',
            'reconciliation': {'status': 'MATCHED'},
        })
