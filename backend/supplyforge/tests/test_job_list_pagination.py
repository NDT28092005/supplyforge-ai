from django.test import TestCase
from rest_framework.test import APIClient

from supplyforge.models import BackgroundJob, User, Workspace, WorkspaceMember
from supplyforge.views.auth import generate_access_token


class JobListPaginationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create(
            email='job-pagination@example.com',
            status=User.STATUS_ACTIVE,
            is_email_verified=True,
        )
        self.workspace = Workspace.objects.create(
            name='Job pagination workspace',
            slug='job-pagination-workspace',
            owner=self.user,
        )
        WorkspaceMember.objects.create(workspace=self.workspace, user=self.user)
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {generate_access_token(self.user, self.workspace.id)}'
        )

    def test_history_is_paginated_without_mixing_active_jobs(self):
        for index in range(23):
            BackgroundJob.objects.create(
                workspace=self.workspace,
                job_type='CSV_IMPORT',
                status='COMPLETED',
                progress_pct=100,
            )
        for index in range(2):
            BackgroundJob.objects.create(
                workspace=self.workspace,
                job_type='CSV_IMPORT',
                status='RUNNING',
                progress_pct=index,
            )

        response = self.client.get('/api/v2/jobs/?history_only=true&page=2&pageSize=10')

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload['jobs']), 10)
        self.assertTrue(payload['historyOnly'])
        self.assertEqual(payload['pagination'], {
            'page': 2,
            'pageSize': 10,
            'totalItems': 23,
            'totalPages': 3,
            'hasNext': True,
            'hasPrevious': True,
        })
        self.assertTrue(all(job['status'] == 'COMPLETED' for job in payload['jobs']))

    def test_rejects_conflicting_active_and_history_filters(self):
        response = self.client.get('/api/v2/jobs/?active_only=true&history_only=true')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'INVALID_JOB_SCOPE')
