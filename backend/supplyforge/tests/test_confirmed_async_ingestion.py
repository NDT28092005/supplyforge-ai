from unittest.mock import patch

from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from supplyforge.models import BackgroundJob, IngestionSession, User, Workspace, WorkspaceMember
from supplyforge.tasks import _stage_mapping
from supplyforge.views.auth import generate_access_token


class ConfirmedAsyncIngestionTests(TestCase):
    """The queued import contract starts only after a valid human mapping."""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create(
            email='confirmed-import@example.com',
            status=User.STATUS_ACTIVE,
            is_email_verified=True,
        )
        self.workspace = Workspace.objects.create(
            name='Confirmed import workspace',
            slug='confirmed-import-workspace',
            owner=self.user,
        )
        WorkspaceMember.objects.create(workspace=self.workspace, user=self.user)
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {generate_access_token(self.user, self.workspace.id)}'
        )
        self.session = IngestionSession.objects.create(
            workspace=self.workspace,
            original_filename='incremental.csv',
            storage_path='ingestion/incremental.csv',
            raw_storage_path='ingestion/incremental.csv',
            file_hash='a' * 64,
            session_type='INCREMENTAL',
            status='PROFILED',
            headers_json=['sku', 'order_date', 'quantity', 'product_name'],
        )

    @patch('supplyforge.views.ingestion.StorageBackend.exists', return_value=True)
    def test_invalid_mapping_is_rejected_without_creating_background_job(self, _exists):
        response = self.client.post('/api/v2/ingestion/process-async', {
            'sessionId': str(self.session.id),
            'mappingRule': {'itemSku': 'sku', 'stock': 'quantity'},
        }, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'INVALID_MAPPING')
        self.assertFalse(BackgroundJob.objects.filter(ingestion_session=self.session).exists())
        self.session.refresh_from_db()
        self.assertEqual(self.session.status, 'PROFILED')

    def test_rejected_upload_keeps_validation_report_for_final_wizard_screen(self):
        response = self.client.post('/api/v2/ingestion/upload', {
            'file': SimpleUploadedFile('header_only.csv', b'sku,order_date,quantity\n', content_type='text/csv'),
            'sessionType': 'INCREMENTAL',
        }, format='multipart')

        self.assertEqual(response.status_code, 400)
        payload = response.json()
        self.assertEqual(payload['status'], 'REJECT')
        rejected_session = IngestionSession.objects.get(id=payload['sessionId'])
        self.assertEqual(rejected_session.status, 'REJECTED')
        self.assertEqual(rejected_session.dataset_profile_json['validation']['status'], 'REJECT')

    @patch('supplyforge.services.ingestion_jobs.dispatch_import_job', return_value='celery-task-id')
    @patch('supplyforge.views.ingestion.StorageBackend.exists', return_value=True)
    def test_initial_import_runs_in_worker_but_stays_in_final_wizard(self, _exists, dispatch):
        self.session.session_type = 'INITIAL'
        self.session.save(update_fields=['session_type'])

        response = self.client.post('/api/v2/ingestion/process-async', {
            'sessionId': str(self.session.id),
            'sessionType': 'INITIAL',
            'mappingRule': {'itemSku': 'sku', 'orderDate': 'order_date', 'stock': 'quantity'},
        }, format='json')

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()['presentation'], 'WIZARD')
        self.assertEqual(response.json()['status'], 'PENDING')
        self.assertTrue(BackgroundJob.objects.filter(ingestion_session=self.session).exists())
        dispatch.assert_called_once()

    @patch('supplyforge.services.ingestion_jobs.dispatch_import_job', return_value='celery-task-id')
    @patch('supplyforge.views.ingestion.StorageBackend.exists', return_value=True)
    def test_confirmed_quantity_mapping_is_saved_for_worker(self, _exists, dispatch):
        self.session.headers_json = [
            'sku', 'order_date', 'quantity', 'stock_on_hand', 'product_name',
        ]
        self.session.save(update_fields=['headers_json'])

        response = self.client.post('/api/v2/ingestion/process-async', {
            'sessionId': str(self.session.id),
            'mappingRule': {
                'itemSku': 'sku',
                'orderDate': 'order_date',
                'stock': 'quantity',
                'productName': 'product_name',
            },
        }, format='json')

        self.assertEqual(response.status_code, 202)
        self.session.refresh_from_db()
        self.assertEqual(self.session.column_mapping_json['stock'], 'quantity')
        dispatch.assert_called_once()

    @patch('supplyforge.views.ingestion.StorageBackend.exists', return_value=True)
    def test_mapping_requires_a_confirmed_quantity_column(self, _exists):
        response = self.client.post('/api/v2/ingestion/process-async', {
            'sessionId': str(self.session.id),
            'mappingRule': {
                'itemSku': 'sku',
                'orderDate': 'order_date',
            },
        }, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'INVALID_MAPPING')
        self.assertIn('Số lượng', response.json()['missingFields'])
        self.assertFalse(BackgroundJob.objects.filter(ingestion_session=self.session).exists())

    @patch('supplyforge.views.ingestion.StorageBackend.exists', return_value=True)
    def test_mapping_rejects_one_column_used_for_multiple_required_facts(self, _exists):
        response = self.client.post('/api/v2/ingestion/process-async', {
            'sessionId': str(self.session.id),
            'mappingRule': {
                'itemSku': 'sku',
                'orderDate': 'order_date',
                'stock': 'sku',
            },
        }, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'INVALID_MAPPING')
        self.assertEqual(
            response.json()['duplicateRequiredHeaders'],
            {'sku': ['Mã SKU', 'Số lượng']},
        )
        self.assertFalse(BackgroundJob.objects.filter(ingestion_session=self.session).exists())

    @patch('supplyforge.services.ingestion_jobs.dispatch_import_job', return_value='celery-task-id')
    @patch('supplyforge.views.ingestion.StorageBackend.exists', return_value=True)
    def test_confirmed_mapping_creates_one_background_job_and_keeps_old_dataset_published(self, _exists, dispatch):
        mapping = {
            'itemSku': 'sku',
            'orderDate': 'order_date',
            'stock': 'quantity',
            'productName': 'product_name',
        }

        response = self.client.post('/api/v2/ingestion/process-async', {
            'sessionId': str(self.session.id),
            'sessionType': 'INCREMENTAL',
            'mappingRule': mapping,
        }, format='json')

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()['status'], 'PENDING')
        self.assertFalse(response.json()['idempotentRetry'])
        dispatch.assert_called_once()
        self.session.refresh_from_db()
        self.assertEqual(self.session.status, 'QUEUED')
        self.assertEqual(self.session.column_mapping_json, mapping)
        self.assertEqual(BackgroundJob.objects.filter(ingestion_session=self.session).count(), 1)

        repeated = self.client.post('/api/v2/ingestion/process-async', {
            'sessionId': str(self.session.id),
            'mappingRule': mapping,
        }, format='json')
        self.assertEqual(repeated.status_code, 202)
        self.assertTrue(repeated.json()['idempotentRetry'])
        self.assertEqual(BackgroundJob.objects.filter(ingestion_session=self.session).count(), 1)
        dispatch.assert_called_once()

    @patch('supplyforge.tasks.GeminiColumnMappingService.infer_column_mapping')
    def test_worker_uses_confirmed_mapping_instead_of_reinferring_it(self, infer_mapping):
        mapping = {'itemSku': 'sku', 'orderDate': 'order_date', 'stock': 'quantity'}
        self.session.column_mapping_json = mapping
        self.session.save(update_fields=['column_mapping_json'])
        job = BackgroundJob.objects.create(
            workspace=self.workspace,
            job_type='CSV_IMPORT',
            ingestion_session=self.session,
            status='RUNNING',
            stages_json={},
        )

        context = _stage_mapping(job, {
            'headers': ['sku', 'order_date', 'quantity', 'product_name'],
            'sample_rows': [['SKU-001', '2026-01-01', '3', 'Product']],
        })

        self.assertEqual(context['mapping_rule'], mapping)
        infer_mapping.assert_not_called()
