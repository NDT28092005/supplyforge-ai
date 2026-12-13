import json

from django.core.management import call_command
from django.test import TestCase, override_settings

from supplyforge.management.commands.bootstrap_local_demo import DEMO_EMAIL, DEMO_PASSWORD
from supplyforge.models import (
    CapitalExposureAnalysisRecord,
    DecisionRecord,
    SlowMovingRiskAssessment,
    User,
    Workspace,
)


@override_settings(SUPPLYFORGE_LOCAL_MODE=True)
class LocalDemoModeTestCase(TestCase):
    """The downloadable Docker flow must work without SMTP or OAuth."""

    def test_bootstrap_creates_a_loginable_populated_workspace_idempotently(self):
        call_command('bootstrap_local_demo')
        call_command('bootstrap_local_demo')

        user = User.objects.get(email=DEMO_EMAIL)
        workspace = Workspace.objects.get(slug='local-demo')
        self.assertTrue(user.is_email_verified)
        self.assertEqual(user.status, User.STATUS_ACTIVE)
        self.assertEqual(SlowMovingRiskAssessment.objects.filter(session__workspace=workspace).count(), 24)
        self.assertTrue(CapitalExposureAnalysisRecord.objects.filter(merchant_id=f'workspace:{workspace.id}').exists())
        self.assertGreater(DecisionRecord.objects.filter(workspace_id=workspace.id).count(), 0)

        login = self.client.post(
            '/api/v1/auth/login',
            data=json.dumps({'email': DEMO_EMAIL, 'password': DEMO_PASSWORD}),
            content_type='application/json',
        )
        self.assertEqual(login.status_code, 200)
        token = login.json()['access_token']
        headers = {'HTTP_AUTHORIZATION': f'Bearer {token}'}

        check = self.client.get('/api/v1/data/check', **headers)
        self.assertEqual(check.status_code, 200)
        self.assertTrue(check.json()['hasData'])

        dashboard = self.client.get('/api/v2/query/dashboard-summary', **headers)
        self.assertEqual(dashboard.status_code, 200)
        self.assertTrue(dashboard.json()['hasData'])
        self.assertEqual(dashboard.json()['totalSkus'], 24)
        self.assertGreater(dashboard.json()['criticalCount'], 0)

    def test_local_registration_skips_email_delivery_but_not_password_authentication(self):
        response = self.client.post(
            '/api/v1/auth/register',
            data=json.dumps({
                'email': 'local.owner@example.com',
                'password': 'LocalOwner123',
                'shopName': 'Kho riêng',
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.json()['email_verification_required'])
        user = User.objects.get(email='local.owner@example.com')
        self.assertEqual(user.status, User.STATUS_ACTIVE)
        self.assertTrue(user.is_email_verified)
        self.assertIsNone(user.email_verification_code)

        login = self.client.post(
            '/api/v1/auth/login',
            data=json.dumps({'email': user.email, 'password': 'LocalOwner123'}),
            content_type='application/json',
        )
        self.assertEqual(login.status_code, 200)
