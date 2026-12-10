"""
Unit tests for Search, Filtering, Sorting, and Report Exports (EXPORT-001)
"""

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from supplyforge.models import IngestionSession, SlowMovingRiskAssessment, User, Workspace, WorkspaceMember
from supplyforge.views.auth import generate_access_token

class SearchFilterExportTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create(
            email='export@example.test',
            status=User.STATUS_ACTIVE,
            is_email_verified=True,
            role=User.ROLE_OWNER,
        )
        self.workspace = Workspace.objects.create(name='Export Workspace', owner=self.user)
        WorkspaceMember.objects.create(
            workspace=self.workspace,
            user=self.user,
            role=User.ROLE_OWNER,
        )
        self.auth_header = {
            'HTTP_AUTHORIZATION': f'Bearer {generate_access_token(self.user, self.workspace.id)}',
        }

    def test_export_risk_report_csv(self):
        url = reverse('export_risk_report')
        session = IngestionSession.objects.create(
            workspace=self.workspace,
            original_filename='export.csv',
            status='COMPLETED',
        )
        SlowMovingRiskAssessment.objects.create(
            session=session,
            sku='RISK-SKU-001',
            product_name='Sản phẩm kiểm thử',
            risk_class='CRITICAL',
            risk_score=0.98,
        )
        SlowMovingRiskAssessment.objects.create(
            session=session,
            sku='UNASSESSED-SKU-001',
            product_name='Thiếu snapshot tồn kho',
            risk_class='UNASSESSED',
            risk_score=0,
            assessment_status='DATA_INCOMPLETE',
        )
        response = self.client.get(url, {'format': 'csv'}, **self.auth_header)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8-sig')
        self.assertIn('attachment; filename="bao_cao_rui_ro_ton_kho.csv"', response['Content-Disposition'])
        content = response.content.decode('utf-8-sig')
        self.assertIn('Mã sản phẩm', content)
        self.assertIn('Tên sản phẩm', content)
        self.assertIn('Điểm ưu tiên vận hành', content)
        self.assertIn('RISK-SKU-001', content)
        self.assertNotIn('UNASSESSED-SKU-001', content)

    def test_export_capital_report_csv(self):
        url = reverse('export_capital_report')
        response = self.client.get(url, {'format': 'csv'}, **self.auth_header)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8-sig')
        content = response.content.decode('utf-8-sig')
        self.assertIn('Tổng vốn tồn đọng (VND)', content)

    def test_export_decision_report_csv(self):
        url = reverse('export_decision_report')
        response = self.client.get(url, {'format': 'csv'}, **self.auth_header)
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8-sig')
        self.assertIn('Mã đề xuất', content)
        self.assertIn('Phương án AI đề xuất', content)

    def test_export_action_plan_report_csv(self):
        url = reverse('export_action_plan_report')
        response = self.client.get(url, {'format': 'csv'}, **self.auth_header)
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8-sig')
        self.assertIn('Mã kế hoạch', content)
        self.assertIn('Tên chiến dịch', content)
