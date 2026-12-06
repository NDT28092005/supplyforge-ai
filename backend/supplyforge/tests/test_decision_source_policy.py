from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from supplyforge.models import (
    ActionPlanRecord, DecisionPortfolioRun, DecisionRecord,
    SlowMovingAssessmentRun, User, Workspace,
)
from supplyforge.services.decision_portfolio_service import DecisionPortfolioService
from supplyforge.services.decision_source_policy import csv_bound_decisions, decision_is_csv_bound
from supplyforge.views.action_plan_views import ActionPlanListCreateView, ActionPlanStatusUpdateView


class DecisionSourcePolicyTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            email='decision-source@example.test', status=User.STATUS_ACTIVE,
            is_email_verified=True, role=User.ROLE_OWNER,
        )
        self.workspace = Workspace.objects.create(
            name='Decision source policy', slug='decision-source-policy', owner=self.user,
        )
        base = {
            'workspace': self.workspace,
            'analysis_as_of': timezone.now(),
            'source_scope': {},
            'source_scope_fingerprint': 'scope',
            'source_snapshot_fingerprint': 'snapshot',
            'policy_version': 'test',
            'policy_checksum': 'test',
            'status': 'COMPLETED',
            'is_current': True,
            'completed_at': timezone.now(),
        }
        self.csv_run = SlowMovingAssessmentRun.objects.create(
            **base, source_type='CSV', source_key='CSV',
        )
        self.odoo_run = SlowMovingAssessmentRun.objects.create(
            **base, source_type='ODOO', source_key='ODOO:pending-approval',
        )

    def _decision(self, decision_id, run, *, source_key=''):
        return DecisionRecord.objects.create(
            decision_id=decision_id, workspace_id=self.workspace.id, sku=decision_id,
            assessment_run=run, source_key=source_key, status='ACCEPTED',
        )

    def test_csv_scope_keeps_legacy_csv_key_but_excludes_odoo(self):
        legacy_csv = self._decision('CSV-LEGACY', self.csv_run)
        current_csv = self._decision('CSV-CURRENT', self.csv_run, source_key='CSV')
        odoo = self._decision('ODOO-DECISION', self.odoo_run, source_key=self.odoo_run.source_key)

        self.assertEqual(
            set(csv_bound_decisions(DecisionRecord.objects.all()).values_list('decision_id', flat=True)),
            {legacy_csv.decision_id, current_csv.decision_id},
        )
        self.assertTrue(decision_is_csv_bound(legacy_csv))
        self.assertFalse(decision_is_csv_bound(odoo))

    def test_action_plan_creation_rejects_odoo_linked_decision(self):
        odoo = self._decision('ODOO-ACTION', self.odoo_run, source_key=self.odoo_run.source_key)
        request = APIRequestFactory().post(
            '/api/v1/action-plans/', {'decision_id': odoo.decision_id}, format='json',
        )
        request.tenant_context_validated = True
        request.workspace_id = self.workspace.id
        request.user_role = User.ROLE_OWNER

        response = ActionPlanListCreateView.as_view()(request)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['error']['code'], 'DECISION_SOURCE_NOT_APPROVED')

    def test_historical_odoo_plan_cannot_be_confirmed_or_started(self):
        odoo = self._decision('ODOO-HISTORICAL', self.odoo_run, source_key=self.odoo_run.source_key)
        plan = ActionPlanRecord.objects.create(
            workspace_id=self.workspace.id, campaign_name='Legacy Odoo plan', sku=odoo.sku,
            strategy='DISCOUNT', owner='Merchant', start_date=timezone.localdate(),
            status='DRAFT', decision_id=odoo.decision_id,
        )
        request = APIRequestFactory().patch(
            f'/api/v1/action-plans/{plan.plan_id}/status/', {'status': 'CONFIRMED'}, format='json',
        )
        request.tenant_context_validated = True
        request.workspace_id = self.workspace.id
        request.user_role = User.ROLE_OWNER

        response = ActionPlanStatusUpdateView.as_view()(request, plan_id=plan.plan_id)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['error']['code'], 'DECISION_SOURCE_NOT_APPROVED')

    def test_unlabelled_portfolio_snapshot_is_not_reused(self):
        DecisionPortfolioRun.objects.create(
            workspace_id=self.workspace.id, policy_version='legacy', policy_checksum='legacy',
            result_snapshot_json={'items': [{'decision_id': 'ODOO-UNKNOWN'}]},
        )

        self.assertIsNone(DecisionPortfolioService.latest(workspace_id=self.workspace.id))
