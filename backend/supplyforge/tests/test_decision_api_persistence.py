"""
Test suite for Task M6-10 Decision API & Persistence (Module 06).
Verifies AC-01 through AC-17 requirements:
- Persistence of M6-08 recommendations & M6-09 explanations into ORM models
- REST API Endpoints: POST /api/v1/decisions/, GET /api/v1/decisions/, GET /api/v1/decisions/{id}/
- Status Transition State Machine: PATCH /api/v1/decisions/{id}/status/
- Audit History & Explanation endpoints
- Filtering, Idempotency, and Unified Error Response contracts
"""

import json
import os
import sys
from unittest.mock import patch
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

# Ensure project root is in python path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.analytics.decision_support_architecture import DecisionContextBuilder
from src.analytics.action_eligibility_engine import ActionEligibilityEngine
from src.analytics.recovery_strategy_engine import RecoveryStrategyEngine
from src.analytics.discount_simulation_engine import DiscountSimulationEngine
from src.analytics.recovery_value_engine import RecoveryValueEstimationEngine
from src.analytics.capital_recovery_optimization_engine import CapitalRecoveryOptimizationEngine
from src.analytics.action_priority_engine import ActionPriorityScoringEngine
from src.analytics.decision_recommendation_engine import DecisionRecommendationEngine
from src.analytics.decision_explanation_engine import DecisionExplanationEngine

from supplyforge.models.decision import (
    DecisionRecord, DecisionExplanationRecord,
    DecisionEvidenceRecord, DecisionAuditEventRecord,
)
from supplyforge.models import SlowMovingAssessmentRun, User, Workspace
from supplyforge.views.auth import generate_access_token


class TestDecisionAPIPersistence(TestCase):

    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create(
            email='decision-api-owner@example.test', status=User.STATUS_ACTIVE,
            is_email_verified=True, role=User.ROLE_OWNER,
        )
        self.workspace = Workspace.objects.create(
            name='Decision API tests', slug='decision-api-tests', owner=self.owner,
        )
        self.csv_run = SlowMovingAssessmentRun.objects.create(
            workspace=self.workspace,
            source_type=SlowMovingAssessmentRun.SOURCE_CSV,
            source_key='CSV',
            analysis_as_of=timezone.now(),
            source_scope={},
            source_scope_fingerprint='decision-api-csv-scope',
            source_snapshot_fingerprint='decision-api-csv-snapshot',
            policy_version='test',
            policy_checksum='test',
            status=SlowMovingAssessmentRun.STATUS_COMPLETED,
            is_current=True,
            completed_at=timezone.now(),
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {generate_access_token(self.owner, self.workspace.id)}'
        )
        self.builder = DecisionContextBuilder()
        self.el_engine = ActionEligibilityEngine()
        self.strat_engine = RecoveryStrategyEngine()
        self.sim_engine = DiscountSimulationEngine()
        self.val_engine = RecoveryValueEstimationEngine()
        self.opt_engine = CapitalRecoveryOptimizationEngine()
        self.prio_engine = ActionPriorityScoringEngine()
        self.rec_engine = DecisionRecommendationEngine()
        self.exp_engine = DecisionExplanationEngine()

        # Build pipeline output objects for SKU_PERSIST
        self.ctx = self.builder.build_sku_decision_context(
            risk_record={
                "sku": "SKU_PERSIST",
                "slow_moving_risk_class": "CRITICAL",
                "risk_probability": 0.95,
                "unit_price": 100000.0,
                "unit_cost": 70000.0,
                "stock_on_hand": 100
            },
            capital_record={
                "capital_exposure": 7000000.0,
                "risk_weighted_exposure": 7000000.0,
                "inventory_age_days": 180,
                "aging_bucket": "SEVERELY_STALE"
            }
        )
        self.ctx.update({
            "demand_context": {"sales_velocity_30d": 1.0},
            "has_enough_demand": True,
            "has_positive_recent_demand": True,
            "observation_period_days": 30,
        })
        self.el = self.el_engine.evaluate_sku_eligibility(self.ctx)
        self.st = self.strat_engine.evaluate_sku_strategy(self.ctx, self.el)
        self.sim = self.sim_engine.simulate_sku_discount(self.ctx, self.st)
        self.val = self.val_engine.estimate_sku_recovery_value(self.ctx, self.st, self.sim)
        self.opt = self.opt_engine.optimize_sku_capital_recovery(self.ctx, self.st, self.sim, self.val)
        self.prio = self.prio_engine.calculate_sku_action_priority(self.ctx, self.el, self.st, self.opt, self.val)
        self.rec = self.rec_engine.generate_sku_recommendation(self.ctx, self.el, self.st, self.sim, self.val, self.opt, self.prio)
        self.exp = self.exp_engine.explain_sku_decision(self.ctx, self.rec, self.el, self.st, self.sim, self.val, self.opt, self.prio)

    def _decision_payload(self):
        return {
            'recommendation': self.rec,
            'explanation': self.exp,
            'assessment_run_id': str(self.csv_run.id),
        }

    def test_decision_api_requires_workspace_and_published_csv_run(self):
        anonymous = APIClient()
        self.assertEqual(
            anonymous.get(reverse('decision_list_create_v1')).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            anonymous.post(
                reverse('decision_list_create_v1'), data=json.dumps(self._decision_payload()),
                content_type='application/json',
            ).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        no_run = self.client.post(
            reverse('decision_list_create_v1'),
            data=json.dumps({'recommendation': self.rec, 'explanation': self.exp}),
            content_type='application/json',
        )
        self.assertEqual(no_run.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(no_run.json()['error']['code'], 'ASSESSMENT_RUN_REQUIRED')

    def test_post_decision_persistence(self):
        """AC-01, AC-02, AC-03, AC-11: Persists recommendation & explanation payload via POST API idempotently."""
        payload = {**self._decision_payload(), 'dataset_version': 'v1.0'}

        response = self.client.post(
            reverse('decision_list_create_v1'),
            data=json.dumps(payload),
            content_type='application/json'
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        res_data = response.json()
        self.assertEqual(res_data["sku"], "SKU_PERSIST")
        self.assertEqual(res_data["risk"]["class"], "CRITICAL")
        self.assertIn("decision_id", res_data)

        dec_id = res_data["decision_id"]

        # Verify DB Records
        dec_rec = DecisionRecord.objects.get(decision_id=dec_id)
        self.assertEqual(dec_rec.sku, "SKU_PERSIST")
        self.assertEqual(dec_rec.status, "RECOMMENDED")

        exp_rec = DecisionExplanationRecord.objects.get(decision=dec_rec)
        self.assertEqual(exp_rec.sku, "SKU_PERSIST")

        audit_events = DecisionAuditEventRecord.objects.filter(decision=dec_rec)
        self.assertGreater(audit_events.count(), 0)

        # Test Idempotency: Duplicate POST returns existing record
        dup_response = self.client.post(
            reverse('decision_list_create_v1'),
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(dup_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(dup_response.json()["decision_id"], dec_id)

    def test_get_and_list_decisions_with_filtering(self):
        """AC-04, AC-05: Retrieves single decision and lists decisions with filtering."""
        # Create decision
        response = self.client.post(
            reverse('decision_list_create_v1'), data=json.dumps(self._decision_payload()), content_type='application/json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        dec_id = response.json()['decision_id']

        # 1. GET /api/v1/decisions/{decision_id}/
        detail_res = self.client.get(reverse('decision_detail_v1', kwargs={'decision_id': dec_id}))
        self.assertEqual(detail_res.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_res.json()["decision_id"], dec_id)

        # 2. GET /api/v1/decisions/?risk_class=CRITICAL&priority=P1
        priority_tier = self.rec['priority']['tier']
        list_res = self.client.get(reverse('decision_list_create_v1') + f'?risk_class=CRITICAL&priority={priority_tier}')
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        self.assertGreater(len(list_res.json()), 0)

        paged_res = self.client.get(reverse('decision_list_create_v1') + '?page=1&page_size=1')
        self.assertEqual(paged_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(paged_res.json()['items']), 1)
        self.assertEqual(paged_res.json()['pagination']['total_items'], 1)

        DecisionRecord.objects.create(
            decision_id='DECISION-MISSING-PROJECTION',
            sku='SKU_MISSING_PROJECTION',
            workspace_id=self.workspace.id,
            assessment_run=self.csv_run,
            source_key='CSV',
            priority_tier='P2',
            status='RECOMMENDED',
            action_parameters={'projection': {'status': 'UNAVAILABLE'}},
        )
        inbox_res = self.client.get(
            reverse('decision_list_create_v1')
            + '?page=1&page_size=20&priority=P1,P2&status=GENERATED,RECOMMENDED,REVIEWED&projection_status=UNAVAILABLE'
        )
        self.assertEqual(inbox_res.status_code, status.HTTP_200_OK)
        self.assertEqual(inbox_res.json()['pagination']['total_items'], 1)
        self.assertEqual(inbox_res.json()['items'][0]['sku'], 'SKU_MISSING_PROJECTION')

    def test_detail_exposes_localized_merchant_option_snapshot(self):
        decision = DecisionRecord.objects.create(
            decision_id='DECISION-MERCHANT-OPTIONS',
            sku='SKU-OPTIONS',
            workspace_id=self.workspace.id,
            assessment_run=self.csv_run,
            source_key='CSV',
            action_parameters={
                'merchant_option_set': {
                    'version': 'MERCHANT_DECISION_OPTIONS_V1',
                    'options': [{
                        'option_key': 'CONTROLLED_DISCOUNT',
                        'label': 'Giảm giá có kiểm soát',
                        'status': 'DATA_NEEDED',
                        'status_label': 'Cần bổ sung dữ liệu',
                    }],
                },
            },
        )

        response = self.client.get(
            reverse('decision_detail_v1', kwargs={'decision_id': decision.decision_id})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        option_set = response.json()['decision']['options']
        self.assertEqual(option_set['version'], 'MERCHANT_DECISION_OPTIONS_V1')
        self.assertEqual(option_set['options'][0]['label'], 'Giảm giá có kiểm soát')
        self.assertNotIn('action', option_set['options'][0])

    def test_patch_status_transition_and_audit(self):
        """AC-06, AC-07, AC-08: Tests status lifecycle transitions and immutable audit event logging."""
        created = self.client.post(
            reverse('decision_list_create_v1'), data=json.dumps(self._decision_payload()), content_type='application/json',
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        dec_id = created.json()['decision_id']

        # Valid Transition: RECOMMENDED -> REVIEWED
        patch_res = self.client.patch(
            reverse('decision_status_update_v1', kwargs={'decision_id': dec_id}),
            data=json.dumps({"status": "REVIEWED", "actor": "merchant_user", "notes": "Merchant opened decision"}),
            content_type='application/json'
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.json()["decision"]["status"], "REVIEWED")

        # Valid Transition: REVIEWED -> ACCEPTED
        patch_res2 = self.client.patch(
            reverse('decision_status_update_v1', kwargs={'decision_id': dec_id}),
            data=json.dumps({"status": "ACCEPTED", "actor": "merchant_user"}),
            content_type='application/json'
        )
        self.assertEqual(patch_res2.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res2.json()["decision"]["status"], "ACCEPTED")

        # Invalid Transition: ACCEPTED -> GENERATED -> 400 Bad Request
        patch_err = self.client.patch(
            reverse('decision_status_update_v1', kwargs={'decision_id': dec_id}),
            data=json.dumps({"status": "GENERATED"}),
            content_type='application/json'
        )
        self.assertEqual(patch_err.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", patch_err.json())

        # Test History API Endpoint
        hist_res = self.client.get(reverse('decision_history_v1', kwargs={'decision_id': dec_id}))
        self.assertEqual(hist_res.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(hist_res.json()["total_events"], 3)

        # Test Explanation API Endpoint
        exp_res = self.client.get(reverse('decision_explanation_v1', kwargs={'decision_id': dec_id}))
        self.assertEqual(exp_res.status_code, status.HTTP_200_OK)
        self.assertIn("risk_explanation", exp_res.json())

    def test_rejection_records_plain_merchant_reason_as_structured_audit_data(self):
        decision = DecisionRecord.objects.create(
            decision_id='DECISION-FEEDBACK', workspace_id=self.workspace.id, sku='SKU-FEEDBACK',
            assessment_run=self.csv_run, source_key='CSV', status='RECOMMENDED',
        )
        response = self.client.patch(
            reverse('decision_status_update_v1', kwargs={'decision_id': decision.decision_id}),
            data=json.dumps({
                'status': 'REJECTED', 'actor': 'merchant',
                'feedback_reason': 'DATA_DOES_NOT_MATCH',
                'feedback_note': 'Tồn thực tế chưa khớp với hệ thống.',
            }),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        event = DecisionAuditEventRecord.objects.filter(
            decision=decision, event_type='DECISION_REJECTED',
        ).latest('timestamp')
        self.assertEqual(event.metadata['merchant_feedback']['reason'], 'DATA_DOES_NOT_MATCH')

    @patch('supplyforge.services.model_runtime_guard.ModelLoaderService.runtime_status')
    def test_model_backed_decision_cannot_execute_when_runtime_is_not_ready(self, runtime_status):
        runtime_status.return_value = {
            'state': 'DEGRADED',
            'model_version': 'risk-v1',
            'explainability': 'UNAVAILABLE',
            'decision_actions_allowed': False,
        }
        decision = DecisionRecord.objects.create(
            decision_id='MODEL-RUNTIME-GUARD',
            workspace_id=self.workspace.id,
            sku='SKU-MODEL-GUARD',
            assessment_run=self.csv_run,
            source_key='CSV',
            status='ACCEPTED',
            action_parameters={'model_runtime_required': True},
        )

        response = self.client.patch(
            reverse('decision_status_update_v1', kwargs={'decision_id': decision.decision_id}),
            data=json.dumps({'status': 'EXECUTED'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(response.json()['error']['code'], 'MODEL_RUNTIME_NOT_READY')
        decision.refresh_from_db()
        self.assertEqual(decision.status, 'ACCEPTED')
