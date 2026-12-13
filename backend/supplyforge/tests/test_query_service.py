import os
import sys
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from supplyforge.models import (
    ActionPlanRecord,
    CapitalExposureAnalysisRecord,
    CapitalExposureItemRecord,
    DatasetVersion,
    DecisionRecord,
    IngestionSession,
    Order,
    OrderItem,
    SlowMovingRiskAssessment,
    User,
    Workspace,
)
from supplyforge.services.cache_policy import CachePolicy
from supplyforge.services.query_service import DashboardQueryService
from supplyforge.services.lakehouse_ingestion import LakehouseIngestionService
from supplyforge.views.auth import generate_access_token


class QueryServiceTestCase(TestCase):
    """Test suite for DashboardQueryService and Redis Cache Policy layer."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create(
            email='query-service@example.com',
            status=User.STATUS_ACTIVE,
            is_email_verified=True,
        )
        self.workspace1 = Workspace.objects.create(name="WS 1", slug="ws-1", owner=self.user)
        self.workspace2 = Workspace.objects.create(name="WS 2", slug="ws-2")
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {generate_access_token(self.user, self.workspace1.id)}'
        )

        self.session1 = IngestionSession.objects.create(
            workspace=self.workspace1,
            original_filename="orders1.csv",
            status="SUCCESS"
        )
        self.session2 = IngestionSession.objects.create(
            workspace=self.workspace2,
            original_filename="orders2.csv",
            status="SUCCESS"
        )
        version = LakehouseIngestionService.prepare_version(self.session1)
        LakehouseIngestionService.promote(version)

        # Populate 10 assessments for WS 1
        for i in range(1, 11):
            SlowMovingRiskAssessment.objects.create(
                session=self.session1,
                sku=f"SKU_{i:02d}",
                canonical_sku_id=f"CSKU_{i:02d}",
                product_name=f"Product {i}",
                risk_class="CRITICAL" if i <= 3 else ("HIGH_RISK" if i <= 6 else "LOW_RISK"),
                risk_probability=0.9 if i <= 3 else 0.7,
                risk_score=90.0 - i,
                evidence={
                    'capital_exposure_vnd': 100000.0 * i,
                    'dsls': 100 if i <= 5 else 30
                }
            )
        LakehouseIngestionService.materialize_dashboard_gold(version)

    def test_executive_summary_cache_miss_then_hit(self):
        """Verify first call results in MISS and second call results in HIT."""
        summary1, status1 = DashboardQueryService.get_executive_summary(self.workspace1.id)
        self.assertIn(status1, ['MISS_GOLD', 'HIT', 'REFRESHED'])
        self.assertTrue(summary1['hasData'])
        self.assertEqual(summary1['totalSkus'], 10)
        self.assertEqual(summary1['datasetVersion'], 'v1.0')
        self.assertFalse(summary1['isStale'])

        summary2, status2 = DashboardQueryService.get_executive_summary(self.workspace1.id)
        self.assertEqual(status2, 'HIT')
        self.assertEqual(summary2['totalSkus'], 10)

    def test_total_capital_aggregated_across_all_skus(self):
        """Verify total capital is aggregated across ALL 10 SKUs, not limited to top 5."""
        summary, _ = DashboardQueryService.get_executive_summary(self.workspace1.id)
        # Sum of 100,000 * i for i=1..10 is 100,000 * 55 = 5,500,000
        expected_total = sum(100000.0 * i for i in range(1, 11))
        self.assertEqual(summary['totalCapitalExposureVnd'], expected_total)
        self.assertEqual(len(summary['topRiskSkus']), 5)
        self.assertEqual(summary['agedSkuCount'], 5)
        self.assertEqual(summary['riskCapitalByClassVnd'], {
            'CRITICAL': 600000.0,
            'HIGH_RISK': 1500000.0,
            'MEDIUM_RISK': 0.0,
            'LOW_RISK': 3400000.0,
        })
        self.assertTrue(all(
            sku['riskClass'] in {'CRITICAL', 'HIGH_RISK'}
            for sku in summary['topRiskSkus']
        ))

    def test_workspace_cache_versioning_and_invalidation(self):
        """Verify bumping workspace cache version invalidates existing cache."""
        summary1, _ = DashboardQueryService.get_executive_summary(self.workspace1.id)
        v1 = summary1['cacheVersion']

        # Bump workspace version
        new_version = CachePolicy.bump_workspace_version(self.workspace1.id)
        self.assertNotEqual(str(v1), str(new_version))

        # Query again reads the worker-published gold aggregate under the new key.
        summary2, status2 = DashboardQueryService.get_executive_summary(self.workspace1.id)
        self.assertEqual(status2, 'MISS_GOLD')
        self.assertEqual(summary2['cacheVersion'], str(new_version))

    def test_workspace_isolation(self):
        """Verify queries for WS 1 and WS 2 maintain isolated cache entries."""
        # Create 1 assessment for WS 2
        SlowMovingRiskAssessment.objects.create(
            session=self.session2,
            sku="WS2_SKU_1",
            product_name="WS2 Product",
            risk_class="LOW_RISK",
            risk_probability=0.1,
            risk_score=10.0,
            evidence={'capital_exposure_vnd': 50000.0}
        )
        version2 = LakehouseIngestionService.prepare_version(self.session2)
        LakehouseIngestionService.promote(version2)
        LakehouseIngestionService.materialize_dashboard_gold(version2)

        sum1, _ = DashboardQueryService.get_executive_summary(self.workspace1.id)
        sum2, _ = DashboardQueryService.get_executive_summary(self.workspace2.id)

        self.assertEqual(sum1['totalSkus'], 10)
        self.assertEqual(sum2['totalSkus'], 1)

    def test_dashboard_uses_active_gold_read_model_without_orm_scan(self):
        version = self.session1.dataset_version_record
        with patch(
            'supplyforge.services.lakehouse_ingestion.StorageBackend.save_processed_bytes',
            return_value='/lake/gold/dashboard.json',
        ) as save_dashboard:
            LakehouseIngestionService.materialize_dashboard_gold(version)
            cache.clear()

            with patch(
                'supplyforge.services.query_service.SlowMovingRiskAssessment.objects.filter',
                side_effect=AssertionError('dashboard should use the gold read model'),
            ):
                summary, cache_status = DashboardQueryService.get_executive_summary(
                    self.workspace1.id,
                )

        save_dashboard.assert_called_once()
        self.assertEqual(cache_status, 'MISS_GOLD')
        self.assertTrue(summary['hasData'])
        self.assertEqual(summary['totalSkus'], 10)
        self.assertEqual(summary['datasetVersion'], 'v1.0')
        self.assertFalse(summary['isStale'])
        self.assertEqual(summary['agedSkuCount'], 5)
        self.assertEqual(summary['riskCapitalByClassVnd']['CRITICAL'], 600000.0)

    def test_redis_error_returns_gold_without_an_orm_sku_scan(self):
        """Redis failures must serve gold data, never calculate inside HTTP."""
        with patch.object(cache, 'get', side_effect=RuntimeError("Redis connection dropped")):
            summary, status = DashboardQueryService.get_executive_summary(self.workspace1.id)
            self.assertEqual(status, 'STALE_GOLD')
            self.assertTrue(summary['hasData'])
            self.assertEqual(summary['totalSkus'], 10)

    def test_dashboard_uses_persisted_active_read_models_when_gold_is_missing(self):
        """A restart/cache loss must not send a valid active portfolio to import."""
        version = self.session1.dataset_version_record
        version.manifest_json = {}
        version.save(update_fields=['manifest_json', 'updated_at'])
        cache.clear()

        analysis = CapitalExposureAnalysisRecord.objects.create(
            analysis_id='query-service-persisted-fallback',
            merchant_id=f'workspace:{self.workspace1.id}',
            dataset_version=f'session:{self.session1.id}',
            status='COMPLETED',
            total_inventory_value=5_500_000.0,
            risk_distribution=[
                {'group': 'CRITICAL', 'sku_count': 3, 'inventory_value': 600_000.0},
                {'group': 'HIGH_RISK', 'sku_count': 3, 'inventory_value': 1_500_000.0},
                {'group': 'MEDIUM_RISK', 'sku_count': 0, 'inventory_value': 0.0},
                {'group': 'LOW_RISK', 'sku_count': 4, 'inventory_value': 3_400_000.0},
            ],
            aging_distribution=[
                {'group': 'AT_RISK', 'sku_count': 1, 'inventory_value': 400_000.0},
                {'group': 'CRITICAL_AGING', 'sku_count': 2, 'inventory_value': 500_000.0},
            ],
        )
        CapitalExposureItemRecord.objects.create(
            analysis=analysis,
            sku='SKU_03',
            product_name='Product 3',
            inventory_value=300_000.0,
            capital_exposure=300_000.0,
            risk_weighted_exposure=270_000.0,
            probability_adjusted_exposure=240_000.0,
            aging_days=120,
            aging_bucket='STALE',
            aging_risk_level='AT_RISK',
            slow_moving_risk_class='CRITICAL',
            risk_probability=0.9,
            aging_priority='P1',
        )

        summary, cache_status = DashboardQueryService.get_executive_summary(
            self.workspace1.id,
        )

        self.assertEqual(cache_status, 'MISS_PERSISTED')
        self.assertTrue(summary['hasData'])
        self.assertTrue(summary['isDegraded'])
        self.assertEqual(summary['capitalStatus'], 'PERSISTED_READ_MODEL')
        self.assertEqual(summary['totalSkus'], 10)
        self.assertEqual(summary['criticalCount'], 3)
        self.assertEqual(summary['atRiskCapitalVnd'], 2_100_000.0)
        self.assertEqual(summary['agedCapitalVnd'], 900_000.0)
        self.assertEqual(summary['agedSkuCount'], 3)
        self.assertEqual(summary['topRiskSkus'][0]['sku'], 'SKU_03')

    def test_dashboard_keeps_risk_data_visible_while_capital_analysis_is_pending(self):
        """Risk evidence is usable before the worker publishes capital totals."""
        version = self.session1.dataset_version_record
        version.manifest_json = {}
        version.save(update_fields=['manifest_json', 'updated_at'])
        cache.clear()

        summary, cache_status = DashboardQueryService.get_executive_summary(
            self.workspace1.id,
        )

        self.assertEqual(cache_status, 'MISS_PERSISTED')
        self.assertTrue(summary['hasData'])
        self.assertEqual(summary['capitalStatus'], 'RISK_READ_MODEL_ONLY')
        self.assertEqual(summary['totalSkus'], 10)
        self.assertEqual(summary['criticalCount'], 3)

    def test_dashboard_uses_latest_risk_session_when_legacy_import_has_no_version(self):
        """Legacy synchronous imports persist risks before lake versioning exists."""
        self.session1.dataset_version_record.delete()
        cache.clear()

        summary, cache_status = DashboardQueryService.get_executive_summary(
            self.workspace1.id,
        )

        self.assertEqual(cache_status, 'MISS_PERSISTED')
        self.assertTrue(summary['hasData'])
        self.assertEqual(summary['totalSkus'], 10)
        self.assertEqual(summary['criticalCount'], 3)
        self.assertEqual(summary['datasetVersion'], 'v1.0')
        self.assertEqual(summary['capitalStatus'], 'RISK_READ_MODEL_ONLY')

    def test_dashboard_repairs_a_cached_empty_payload_for_an_active_portfolio(self):
        """An old negative cache entry must not block an existing workspace."""
        version = self.session1.dataset_version_record
        version.manifest_json = {}
        version.save(update_fields=['manifest_json', 'updated_at'])
        cache.clear()
        cache_key = (
            f'sf:v2:ws:{self.workspace1.id}:v'
            f'{CachePolicy.get_workspace_version(self.workspace1.id)}:dashboard:summary'
        )
        cache.set(cache_key, {'hasData': False}, CachePolicy.TTL_DASHBOARD_SUMMARY)

        summary, cache_status = DashboardQueryService.get_executive_summary(
            self.workspace1.id,
        )

        self.assertEqual(cache_status, 'HIT_REPAIRED')
        self.assertTrue(summary['hasData'])
        self.assertEqual(summary['totalSkus'], 10)

    def test_query_dashboard_summary_api(self):
        """Test GET /api/v2/query/dashboard-summary endpoint and custom response headers."""
        response = self.client.get(f'/api/v2/query/dashboard-summary?workspace_id={self.workspace1.id}')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['hasData'])
        self.assertEqual(response.data['totalSkus'], 10)

        self.assertIn('X-Cache-Status', response.headers)
        self.assertIn('X-Cache-Version', response.headers)
        self.assertIn('X-Response-Time-ms', response.headers)

    def test_dashboard_visuals_are_bounded_and_scoped_to_active_dataset(self):
        """Charts expose compact active-dataset data, never the whole SKU table."""
        analysis = CapitalExposureAnalysisRecord.objects.create(
            analysis_id='query-service-visuals',
            merchant_id=f'workspace:{self.workspace1.id}',
            dataset_version=f'session:{self.session1.id}',
            status='COMPLETED',
        )
        for index, (sku, risk_class, capital, days) in enumerate([
            ('SKU_01', 'CRITICAL', 900_000.0, 120),
            ('SKU_02', 'HIGH_RISK', 600_000.0, 82),
            ('SKU_03', 'MEDIUM_RISK', 300_000.0, 48),
        ], start=1):
            CapitalExposureItemRecord.objects.create(
                analysis=analysis,
                sku=sku,
                product_name=f'Product {index}',
                inventory_value=capital,
                capital_exposure=capital,
                risk_weighted_exposure=capital * .8,
                probability_adjusted_exposure=capital * .8,
                aging_days=days,
                aging_bucket='AT_RISK',
                aging_risk_level='AT_RISK',
                slow_moving_risk_class=risk_class,
                risk_probability=.8,
                aging_priority='P1',
            )

        for week_index, quantity in enumerate([10, 16, 13]):
            order = Order.objects.create(
                id=f'visual-order-{week_index:011d}',
                user_id=str(self.user.id),
                order_id=f'VISUAL-{week_index}',
                status='COMPLETED',
                created_at=timezone.now() - timedelta(days=(3 - week_index) * 7),
                data={'lineage': {'session_id': str(self.session1.id)}},
            )
            OrderItem.objects.create(order=order, sku='SKU_01', quantity=quantity)

        cache.clear()
        visuals, cache_status = DashboardQueryService.get_executive_visuals(self.workspace1.id)
        self.assertEqual(cache_status, 'MISS')
        self.assertTrue(visuals['pareto']['available'])
        self.assertEqual(visuals['pareto']['items'][0]['sku'], 'SKU_01')
        self.assertEqual(visuals['pareto']['items'][0]['cumulativePct'], 60.0)
        self.assertTrue(visuals['priorityMatrix']['available'])
        self.assertLessEqual(len(visuals['priorityMatrix']['items']), 24)
        self.assertTrue(visuals['salesTrend']['available'])
        self.assertEqual(len(visuals['salesTrend']['points']), 3)

        response = self.client.get('/api/v2/query/dashboard-visuals')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['pareto']['available'])
        self.assertIn('X-Cache-Status', response.headers)

    def test_risk_trend_uses_only_reconciled_completed_dataset_versions(self):
        """A visual trend is history of published imports, never interpolated data."""
        active_version = self.session1.dataset_version_record
        active_version.data_as_of = timezone.now() - timedelta(days=7)
        active_version.save(update_fields=['data_as_of', 'updated_at'])

        second_session = IngestionSession.objects.create(
            workspace=self.workspace1,
            original_filename='orders2.csv',
            status='SUCCESS',
        )
        DatasetVersion.objects.create(
            workspace=self.workspace1,
            ingestion_session=second_session,
            parent_version=active_version,
            version_number=2,
            version_label='v2.0',
            import_type='ORDERS',
            status=DatasetVersion.STATUS_ACTIVE,
            data_as_of=timezone.now(),
            activated_at=timezone.now(),
            manifest_json={
                'gold': {
                    'dashboard': {
                        'completed': True,
                        'summary': {
                            'hasData': True,
                            'totalSkus': 12,
                            'criticalCount': 2,
                            'highRiskCount': 4,
                            'mediumRiskCount': 3,
                            'lowRiskCount': 3,
                        },
                    },
                },
            },
        )
        active_version.status = DatasetVersion.STATUS_SUPERSEDED
        active_version.save(update_fields=['status', 'updated_at'])
        cache.clear()

        visuals, _ = DashboardQueryService.get_executive_visuals(self.workspace1.id)

        self.assertTrue(visuals['riskTrend']['available'])
        self.assertEqual(
            [point['version'] for point in visuals['riskTrend']['points']],
            ['v1.0', 'v2.0'],
        )
        self.assertEqual(visuals['riskTrend']['points'][1]['totalSkus'], 12)
        self.assertEqual(
            sum(visuals['riskTrend']['points'][1][field] for field in (
                'criticalCount', 'highRiskCount', 'mediumRiskCount', 'lowRiskCount',
            )),
            12,
        )

    def test_decision_recovery_flow_reconciles_active_dataset_only(self):
        """The capital bridge excludes rejected, stale, and malformed decisions."""
        version_label = self.session1.dataset_version_record.version_label
        today = timezone.localdate()
        DecisionRecord.objects.bulk_create([
            DecisionRecord(
                decision_id='recovery-valid-1', workspace_id=self.workspace1.id,
                sku='SKU_01', dataset_version=version_label, risk_class='CRITICAL',
                capital_exposure=1_000_000, expected_recovery_value=700_000,
                status='RECOMMENDED',
            ),
            DecisionRecord(
                decision_id='recovery-valid-2', workspace_id=self.workspace1.id,
                sku='SKU_02', dataset_version=version_label, risk_class='HIGH_RISK',
                capital_exposure=500_000, expected_recovery_value=350_000,
                status='ACCEPTED',
            ),
            DecisionRecord(
                decision_id='recovery-rejected', workspace_id=self.workspace1.id,
                sku='SKU_03', dataset_version=version_label, risk_class='CRITICAL',
                capital_exposure=9_000_000, expected_recovery_value=8_000_000,
                status='REJECTED',
            ),
            DecisionRecord(
                decision_id='recovery-invalid', workspace_id=self.workspace1.id,
                sku='SKU_04', dataset_version=version_label, risk_class='HIGH_RISK',
                capital_exposure=100_000, expected_recovery_value=100_001,
                status='RECOMMENDED',
            ),
            DecisionRecord(
                decision_id='recovery-missing-capital', workspace_id=self.workspace1.id,
                sku='SKU_05', dataset_version=version_label, risk_class='HIGH_RISK',
                capital_exposure=0, expected_recovery_value=0,
                status='RECOMMENDED',
            ),
            DecisionRecord(
                decision_id='recovery-old-version', workspace_id=self.workspace1.id,
                sku='SKU_06', dataset_version='v0.9', risk_class='CRITICAL',
                capital_exposure=5_000_000, expected_recovery_value=4_000_000,
                status='RECOMMENDED',
            ),
        ])
        ActionPlanRecord.objects.create(
            plan_id='recovery-completed-plan', workspace_id=self.workspace1.id,
            decision_id='recovery-valid-1', sku='SKU_01', campaign_name='Clearance SKU 01',
            strategy='CLEARANCE', owner='Merchant', start_date=today, due_date=today,
            status='COMPLETED', actual_recovery_value=640_000,
        )
        # A non-completed plan is a projection, not an observed recovery.
        ActionPlanRecord.objects.create(
            plan_id='recovery-in-progress-plan', workspace_id=self.workspace1.id,
            decision_id='recovery-valid-2', sku='SKU_02', campaign_name='Promotion SKU 02',
            strategy='PROMOTION', owner='Merchant', start_date=today, due_date=today,
            status='IN_PROGRESS', actual_recovery_value=350_000,
        )
        cache.clear()

        flow, cache_status = DashboardQueryService.get_decision_recovery_flow(self.workspace1.id)

        self.assertEqual(cache_status, 'MISS')
        self.assertTrue(flow['available'])
        self.assertEqual(flow['eligibleDecisionCount'], 2)
        self.assertEqual(flow['invalidDecisionCount'], 2)
        self.assertEqual(flow['capitalAtRiskVnd'], 1_500_000)
        self.assertEqual(flow['expectedRecoveryVnd'], 1_050_000)
        self.assertEqual(flow['residualExposureVnd'], 450_000)
        self.assertEqual(flow['actualRecoveryVnd'], 640_000)
        self.assertEqual(flow['actualRecoveryPlanCount'], 1)
        self.assertEqual(
            flow['capitalAtRiskVnd'],
            flow['expectedRecoveryVnd'] + flow['residualExposureVnd'],
        )

        response = self.client.get('/api/v2/query/decision-recovery-flow')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['capitalAtRiskVnd'], 1_500_000)
        self.assertIn('X-Cache-Status', response.headers)

    @patch('supplyforge.tasks.warm_workspace_cache.delay')
    def test_cache_refresh_api(self, warm_cache):
        """Test POST /api/v2/query/cache-refresh queues worker-side warming."""
        response = self.client.post('/api/v2/query/cache-refresh', {'workspace_id': self.workspace1.id}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'QUEUED')
        self.assertEqual(response.headers.get('X-Cache-Status'), 'QUEUED')
        warm_cache.assert_called_once_with(self.workspace1.id)
