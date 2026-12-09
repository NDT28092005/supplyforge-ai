from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIRequestFactory

from supplyforge.services.procurement_planning import ProcurementPlanningService
from supplyforge.views.operations_views import ProcurementPortfolioView


class ProcurementPortfolioPaginationTests(TestCase):
    @patch.object(ProcurementPlanningService, 'plan_portfolio')
    def test_portfolio_response_returns_only_requested_page(self, plan_portfolio):
        items = [{'sku': f'SKU-{index}'} for index in range(1, 54)]
        plan_portfolio.return_value = {
            'status': 'READY',
            'coverage': {},
            'items': items,
            'sections': {
                'order_review': items[:10],
                'data_needed': items[10:],
            },
        }
        request = APIRequestFactory().get('/api/v1/procurement/portfolio/?page=2&page_size=25')
        request.tenant_context_validated = True
        request.workspace_id = 7
        request.user_role = 'OWNER'

        response = ProcurementPortfolioView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['sku'] for item in response.data['items']], [f'SKU-{index}' for index in range(26, 51)])
        self.assertEqual(response.data['pagination'], {
            'page': 2,
            'pageSize': 25,
            'totalItems': 53,
            'totalPages': 3,
            'hasNext': True,
            'hasPrevious': True,
        })
        self.assertEqual(response.data['stateCounts'], {'order_review': 10, 'data_needed': 43})
        self.assertNotIn('sections', response.data)
