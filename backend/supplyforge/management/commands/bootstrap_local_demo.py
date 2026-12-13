"""Create a safe, self-contained workspace for the downloadable Docker app.

The command is intentionally idempotent and runs only when
``SUPPLYFORGE_LOCAL_MODE=true``.  It never runs on a hosted environment and
never reads, writes, or exposes external credentials.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from supplyforge.models import (
    CapitalExposureAnalysisRecord,
    CapitalExposureItemRecord,
    DatasetVersion,
    DecisionRecord,
    IngestionSession,
    Order,
    OrderItem,
    Product,
    SlowMovingRiskAssessment,
    User,
    Workspace,
    WorkspaceMember,
)
from supplyforge.services.auto_decision_generator import AutoDecisionGeneratorService
from supplyforge.services.cache_policy import CachePolicy


DEMO_EMAIL = 'demo@supplyforge.local'
DEMO_PASSWORD = 'demo123'
DEMO_SESSION_KEY = 'LOCAL_DEMO_V1'


class Command(BaseCommand):
    help = 'Create the local demo account and a small, populated demo workspace.'

    def handle(self, *args, **options):
        if not getattr(settings, 'SUPPLYFORGE_LOCAL_MODE', False):
            self.stdout.write('Local demo mode is disabled; bootstrap skipped.')
            return

        with transaction.atomic():
            user, user_created = User.objects.get_or_create(
                email=DEMO_EMAIL,
                defaults={
                    'display_name': 'Cửa hàng Minh hoạ',
                    'password_hash': make_password(DEMO_PASSWORD),
                    'status': User.STATUS_ACTIVE,
                    'role': User.ROLE_OWNER,
                    'is_email_verified': True,
                },
            )
            # A demo user belongs to the local database only.  Resetting its
            # password to the documented value makes a partially-created
            # first install recoverable without touching real user accounts.
            if not user_created and (not user.password_hash or user.status != User.STATUS_ACTIVE):
                user.password_hash = make_password(DEMO_PASSWORD)
                user.status = User.STATUS_ACTIVE
                user.is_email_verified = True
                user.role = User.ROLE_OWNER
                user.save(update_fields=['password_hash', 'status', 'is_email_verified', 'role', 'updated_at'])

            workspace, _ = Workspace.objects.get_or_create(
                slug='local-demo',
                defaults={'name': 'Cửa hàng Minh hoạ', 'owner': user},
            )
            if workspace.owner_id != user.id:
                workspace.owner = user
                workspace.save(update_fields=['owner', 'updated_at'])
            WorkspaceMember.objects.get_or_create(
                workspace=workspace,
                user=user,
                defaults={'role': User.ROLE_OWNER},
            )

            session, created = IngestionSession.objects.get_or_create(
                workspace=workspace,
                ingestion_id=DEMO_SESSION_KEY,
                defaults={
                    'original_filename': 'du_lieu_minh_hoa_supplyforge.csv',
                    'file_size_bytes': 0,
                    'session_type': 'INITIAL',
                    'status': 'COMPLETED',
                    'total_rows': 24,
                    'total_columns': 8,
                    'unique_sku_count': 24,
                    'canonical_sku_count': 24,
                    'readiness_status': 'READY',
                    'final_readiness_status': 'READY',
                    'quality_status': 'GOOD',
                    'quality_score': 100,
                    'dataset_version': 'local-demo-v1',
                },
            )

            if created or not SlowMovingRiskAssessment.objects.filter(session=session).exists():
                self._create_demo_portfolio(session=session, user=user)
                self.stdout.write(self.style.SUCCESS('Created local demo account and dashboard data.'))
            else:
                self.stdout.write('Local demo data already exists; keeping current demo workspace.')

            self._ensure_dataset_version(session=session, workspace=workspace)
            self._ensure_capital_read_model(session=session, workspace=workspace)
            self._ensure_demo_sales_history(session=session, user=user)
            if not DecisionRecord.objects.filter(workspace_id=workspace.id).exists():
                AutoDecisionGeneratorService.generate_decisions_from_assessments(
                    workspace_id=workspace.id,
                )
            CachePolicy.bump_workspace_version(workspace.id)

        self.stdout.write(self.style.SUCCESS(
            f'Local demo is ready: {DEMO_EMAIL} / {DEMO_PASSWORD}'
        ))

    def _create_demo_portfolio(self, *, session: IngestionSession, user: User) -> None:
        """Persist a compact, mixed-risk portfolio used only in local mode."""
        risk_templates = [
            ('SKU-1001', 'Tai nghe không dây AirFlow', 'Phụ kiện điện tử', 'CRITICAL', .96, 218, 140, 420000, 690000),
            ('SKU-1002', 'Đèn bàn học Lumina', 'Nhà cửa & đời sống', 'CRITICAL', .93, 184, 95, 315000, 520000),
            ('SKU-1003', 'Bình giữ nhiệt Urban 750ml', 'Gia dụng', 'CRITICAL', .91, 163, 160, 185000, 315000),
            ('SKU-1004', 'Túi đeo chéo Canvas', 'Thời trang', 'CRITICAL', .89, 142, 120, 210000, 355000),
            ('SKU-2001', 'Chuột không dây Nova', 'Phụ kiện điện tử', 'HIGH_RISK', .82, 108, 85, 165000, 275000),
            ('SKU-2002', 'Kệ để bàn gỗ nhỏ', 'Nhà cửa & đời sống', 'HIGH_RISK', .79, 97, 72, 240000, 390000),
            ('SKU-2003', 'Áo khoác thể thao DryFit', 'Thời trang', 'HIGH_RISK', .76, 89, 110, 195000, 320000),
            ('SKU-2004', 'Hộp đựng thực phẩm 12 món', 'Gia dụng', 'HIGH_RISK', .74, 82, 65, 132000, 225000),
            ('SKU-2005', 'Sổ kế hoạch A5', 'Văn phòng phẩm', 'HIGH_RISK', .71, 74, 180, 42000, 79000),
            ('SKU-3001', 'Cáp sạc bọc dù 1m', 'Phụ kiện điện tử', 'MEDIUM_RISK', .58, 55, 240, 28000, 69000),
            ('SKU-3002', 'Bộ ga gối cotton', 'Nhà cửa & đời sống', 'MEDIUM_RISK', .55, 52, 60, 290000, 490000),
            ('SKU-3003', 'Bình nước thể thao', 'Gia dụng', 'MEDIUM_RISK', .52, 49, 140, 76000, 135000),
            ('SKU-3004', 'Áo thun basic', 'Thời trang', 'MEDIUM_RISK', .49, 43, 130, 82000, 155000),
            ('SKU-3005', 'Bút gel 10 màu', 'Văn phòng phẩm', 'MEDIUM_RISK', .46, 39, 220, 36000, 72000),
            ('SKU-3006', 'Giá đỡ điện thoại', 'Phụ kiện điện tử', 'MEDIUM_RISK', .43, 36, 150, 48000, 95000),
            ('SKU-3007', 'Khăn lau đa năng', 'Gia dụng', 'MEDIUM_RISK', .41, 32, 200, 18000, 45000),
            ('SKU-4001', 'Ổ cắm chống quá tải', 'Phụ kiện điện tử', 'LOW_RISK', .21, 18, 75, 110000, 185000),
            ('SKU-4002', 'Đèn ngủ cảm biến', 'Nhà cửa & đời sống', 'LOW_RISK', .18, 16, 90, 87000, 149000),
            ('SKU-4003', 'Cốc sứ văn phòng', 'Gia dụng', 'LOW_RISK', .16, 14, 110, 55000, 99000),
            ('SKU-4004', 'Áo polo cotton', 'Thời trang', 'LOW_RISK', .14, 12, 100, 125000, 219000),
            ('SKU-4005', 'Giấy note màu', 'Văn phòng phẩm', 'LOW_RISK', .12, 10, 300, 12000, 26000),
            ('SKU-4006', 'Bàn phím mini', 'Phụ kiện điện tử', 'LOW_RISK', .10, 9, 58, 230000, 380000),
            ('SKU-4007', 'Chăn mỏng mùa hè', 'Nhà cửa & đời sống', 'LOW_RISK', .08, 7, 70, 175000, 295000),
            ('SKU-4008', 'Bình xịt vệ sinh', 'Gia dụng', 'LOW_RISK', .06, 5, 160, 24000, 52000),
        ]

        SlowMovingRiskAssessment.objects.filter(session=session).delete()
        now = timezone.now()
        product_rows = []
        assessment_rows = []
        for index, (sku, name, category, risk_class, probability, dsls, stock, unit_cost, price) in enumerate(risk_templates, start=1):
            capital = stock * unit_cost
            sold_90d = max(0, int((100 - dsls) / 8))
            evidence = {
                'stock_quantity': stock,
                'unit_cost': unit_cost,
                'capital_exposure_vnd': capital,
                'dsls': dsls,
                'sold_90d': sold_90d,
                'sold_30d': max(0, sold_90d // 3),
                'sales_velocity_90d': round(sold_90d / 90, 3),
                'zero_rate_90d': round(min(.99, dsls / 100), 2),
                'forecast_7d': max(1, sold_90d // 12),
                'forecast_30d': max(2, sold_90d // 3),
                'forecast_trend': 'DECLINING' if risk_class in {'CRITICAL', 'HIGH_RISK'} else 'STABLE',
                'demand_pattern': 'LUMPY' if risk_class in {'CRITICAL', 'HIGH_RISK'} else 'SMOOTH',
            }
            product_rows.append(Product(
                id=f'demo-{index:019d}',
                user_id=str(user.id),
                third_party_id=sku,
                item_id=f'LOCAL-{index:04d}',
                item_sku=sku,
                product_name=name,
                platform='Local demo',
                price=price,
                stock=stock,
                cost=unit_cost,
                total_revenue=price * sold_90d,
                total_profit=max(0, (price - unit_cost) * sold_90d),
                total_orders=max(1, sold_90d // 2),
                data={'lineage': {'session_id': str(session.id), 'source': 'LOCAL_DEMO'}},
                created_at=now - timedelta(days=dsls + 30),
                updated_at=now,
            ))
            assessment_rows.append(SlowMovingRiskAssessment(
                session=session,
                sku=sku,
                canonical_sku_id=f'CANONICAL-{sku}',
                product_name=name,
                category=category,
                risk_class=risk_class,
                risk_probability=probability,
                risk_score=probability,
                primary_signals=(
                    ['NO_SALES_90D', 'HIGH_ZERO_SALES_RATE']
                    if risk_class == 'CRITICAL' else
                    (['LOW_SALES_VELOCITY', 'HIGH_ZERO_SALES_RATE'] if risk_class == 'HIGH_RISK' else ['LOW_SALES_VELOCITY'])
                ),
                supporting_signals=['HIGH_CAPITAL_EXPOSURE'] if capital >= 10_000_000 else ['DEMAND_PATTERN_REVIEW'],
                diagnostics=[],
                evidence=evidence,
                dataset_version='local-demo-v1',
                model_version='local-demo-baseline-v1',
                assessment_timestamp=now,
            ))

        Product.objects.filter(user_id=str(user.id), data__lineage__source='LOCAL_DEMO').delete()
        Product.objects.bulk_create(product_rows, batch_size=100)
        SlowMovingRiskAssessment.objects.bulk_create(assessment_rows, batch_size=100)

        session.status = 'COMPLETED'
        session.total_rows = len(risk_templates)
        session.unique_sku_count = len(risk_templates)
        session.canonical_sku_count = len(risk_templates)
        session.readiness_status = 'READY'
        session.final_readiness_status = 'READY'
        session.save(update_fields=[
            'status', 'total_rows', 'unique_sku_count', 'canonical_sku_count',
            'readiness_status', 'final_readiness_status', 'updated_at',
        ])

    def _ensure_demo_sales_history(self, *, session: IngestionSession, user: User) -> None:
        """Seed twelve weeks of real local order rows for the trend chart.

        These rows are deliberately tagged with the demo session lineage. The
        dashboard uses that tag, so the example can never mix into a real
        user's import and still exercises the exact aggregation path used in
        production.
        """
        session_id = str(session.id)
        if Order.objects.filter(data__lineage__session_id=session_id).exists():
            return

        now = timezone.now()
        product_prices = {
            'SKU-4001': 185000,
            'SKU-4002': 149000,
            'SKU-3001': 69000,
            'SKU-2001': 275000,
        }
        weekly_quantities = [22, 25, 19, 28, 31, 27, 34, 29, 38, 35, 42, 40]
        orders = []
        items = []
        for week_index, base_quantity in enumerate(weekly_quantities):
            order = Order(
                id=f'demo-week-{week_index:013d}',
                user_id=str(user.id),
                order_id=f'LOCAL-DEMO-W{week_index + 1:02d}',
                platform='Local demo',
                amount=0,
                status='COMPLETED',
                demand_eligibility_verified=True,
                created_at=now - timedelta(days=(len(weekly_quantities) - week_index) * 7 - 2),
                updated_at=now,
                data={'lineage': {'session_id': session_id, 'source': 'LOCAL_DEMO'}},
            )
            sku_quantities = [
                ('SKU-4001', base_quantity),
                ('SKU-4002', max(1, base_quantity // 2)),
                ('SKU-3001', max(1, base_quantity // 3)),
            ]
            if week_index % 3 == 0:
                sku_quantities.append(('SKU-2001', max(1, base_quantity // 5)))
            order.amount = sum(product_prices[sku] * quantity for sku, quantity in sku_quantities)
            orders.append(order)
            items.extend(OrderItem(
                order=order,
                sku=sku,
                product_name=sku,
                quantity=quantity,
                price=product_prices[sku],
                cost=product_prices[sku] * .65,
            ) for sku, quantity in sku_quantities)

        Order.objects.bulk_create(orders, batch_size=50)
        OrderItem.objects.bulk_create(items, batch_size=100)

    def _ensure_dataset_version(self, *, session: IngestionSession, workspace: Workspace) -> None:
        assessments = list(SlowMovingRiskAssessment.objects.filter(session=session))
        summary = self._dashboard_summary(assessments)
        data_as_of = timezone.now()
        DatasetVersion.objects.exclude(
            workspace=workspace,
            status=DatasetVersion.STATUS_ACTIVE,
        ).filter(ingestion_session=session).update(status=DatasetVersion.STATUS_SUPERSEDED)
        version, _ = DatasetVersion.objects.update_or_create(
            ingestion_session=session,
            defaults={
                'workspace': workspace,
                'version_number': 1,
                'version_label': 'local-demo-v1',
                'import_type': 'INITIAL',
                'status': DatasetVersion.STATUS_ACTIVE,
                'row_count': len(assessments),
                'valid_row_count': len(assessments),
                'rejected_row_count': 0,
                'data_as_of': data_as_of,
                'activated_at': data_as_of,
                'manifest_json': {
                    'gold': {
                        'dashboard': {
                            'completed': True,
                            'generatedAt': data_as_of.isoformat(),
                            'summary': summary,
                        },
                    },
                    'source': 'LOCAL_DEMO',
                },
            },
        )
        if version.status != DatasetVersion.STATUS_ACTIVE:
            version.status = DatasetVersion.STATUS_ACTIVE
            version.save(update_fields=['status', 'updated_at'])

    def _ensure_capital_read_model(self, *, session: IngestionSession, workspace: Workspace) -> None:
        assessments = list(SlowMovingRiskAssessment.objects.filter(session=session))
        analysis, _ = CapitalExposureAnalysisRecord.objects.get_or_create(
            merchant_id=f'workspace:{workspace.id}',
            dataset_version=f'session:{session.id}',
            defaults={'analysis_id': f'local-demo-analysis-{workspace.id}'},
        )

        CapitalExposureItemRecord.objects.filter(analysis=analysis).delete()
        by_risk = defaultdict(lambda: {'sku_count': 0, 'inventory_value': 0.0})
        by_aging = defaultdict(lambda: {'sku_count': 0, 'inventory_value': 0.0})
        total_inventory = 0.0
        total_risk_weighted = 0.0
        total_probability_adjusted = 0.0
        total_opportunity_cost = 0.0
        items = []
        for assessment in assessments:
            evidence = assessment.evidence or {}
            inventory_value = float(evidence.get('capital_exposure_vnd') or 0.0)
            probability = float(assessment.risk_probability or 0.0)
            dsls = int(evidence.get('dsls') or 0)
            if dsls > 90:
                aging_bucket, aging_priority = 'CRITICAL_AGING', 'P1'
            elif dsls > 60:
                aging_bucket, aging_priority = 'AT_RISK', 'P2'
            elif dsls > 30:
                aging_bucket, aging_priority = 'AGING', 'P3'
            else:
                aging_bucket, aging_priority = 'FRESH', 'P4'
            risk_weighted = inventory_value * probability
            opportunity_cost = inventory_value * .12 * min(dsls, 365) / 365
            total_inventory += inventory_value
            total_risk_weighted += risk_weighted
            total_probability_adjusted += risk_weighted
            total_opportunity_cost += opportunity_cost
            by_risk[assessment.risk_class]['sku_count'] += 1
            by_risk[assessment.risk_class]['inventory_value'] += inventory_value
            by_aging[aging_bucket]['sku_count'] += 1
            by_aging[aging_bucket]['inventory_value'] += inventory_value
            items.append(CapitalExposureItemRecord(
                analysis=analysis,
                sku=assessment.sku,
                canonical_sku_id=assessment.canonical_sku_id,
                product_name=assessment.product_name,
                category=assessment.category,
                inventory_value=inventory_value,
                capital_exposure=inventory_value,
                risk_weighted_exposure=risk_weighted,
                probability_adjusted_exposure=risk_weighted,
                aging_days=dsls,
                aging_bucket=aging_bucket,
                aging_risk_level=aging_bucket,
                slow_moving_risk_class=assessment.risk_class,
                risk_probability=probability,
                aging_priority=aging_priority,
                estimated_opportunity_cost=opportunity_cost,
                aging_flags=['LOCAL_DEMO'],
            ))
        CapitalExposureItemRecord.objects.bulk_create(items, batch_size=100)
        analysis.status = 'COMPLETED'
        analysis.total_skus = len(assessments)
        analysis.total_inventory_value = total_inventory
        analysis.total_risk_weighted_exposure = total_risk_weighted
        analysis.total_probability_adjusted_exposure = total_probability_adjusted
        analysis.total_opportunity_cost = total_opportunity_cost
        analysis.risk_distribution = [
            {'group': risk, **by_risk[risk]}
            for risk in ('CRITICAL', 'HIGH_RISK', 'MEDIUM_RISK', 'LOW_RISK')
        ]
        analysis.aging_distribution = [
            {'group': bucket, **by_aging[bucket]}
            for bucket in ('FRESH', 'AGING', 'AT_RISK', 'CRITICAL_AGING')
        ]
        analysis.summary_payload = {'source': 'LOCAL_DEMO', 'reconciled': True}
        analysis.reconciliation_status = {'status': 'RECONCILED', 'source': 'LOCAL_DEMO'}
        analysis.save()

    @staticmethod
    def _dashboard_summary(assessments: list[SlowMovingRiskAssessment]) -> dict:
        classes = ('CRITICAL', 'HIGH_RISK', 'MEDIUM_RISK', 'LOW_RISK')
        counts = {risk: 0 for risk in classes}
        capital_by_class = {risk: 0.0 for risk in classes}
        top = []
        total = 0.0
        aged = 0.0
        aged_count = 0
        for assessment in assessments:
            evidence = assessment.evidence or {}
            capital = float(evidence.get('capital_exposure_vnd') or 0.0)
            counts[assessment.risk_class] += 1
            capital_by_class[assessment.risk_class] += capital
            total += capital
            if int(evidence.get('dsls') or 0) > 90:
                aged += capital
                aged_count += 1
            if assessment.risk_class in {'CRITICAL', 'HIGH_RISK'}:
                top.append({
                    'sku': assessment.sku,
                    'name': assessment.product_name,
                    'riskClass': assessment.risk_class,
                    'riskScore': assessment.risk_score,
                    'capitalExposureVnd': capital,
                    'daysInInventory': evidence.get('dsls', 0),
                })
        top.sort(key=lambda row: row['capitalExposureVnd'], reverse=True)
        return {
            'hasData': bool(assessments),
            'totalSkus': len(assessments),
            'criticalCount': counts['CRITICAL'],
            'highRiskCount': counts['HIGH_RISK'],
            'mediumRiskCount': counts['MEDIUM_RISK'],
            'lowRiskCount': counts['LOW_RISK'],
            'totalCapitalExposureVnd': total,
            'atRiskCapitalVnd': capital_by_class['CRITICAL'] + capital_by_class['HIGH_RISK'],
            'agedCapitalVnd': aged,
            'agedSkuCount': aged_count,
            'riskCapitalByClassVnd': capital_by_class,
            'capitalStatus': 'PERSISTED_READ_MODEL',
            'topRiskSkus': top[:5],
        }
