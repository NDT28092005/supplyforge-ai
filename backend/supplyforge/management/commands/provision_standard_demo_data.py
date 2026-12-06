"""Provision governed local facts for the deterministic CSV E2E fixture.

The command intentionally accepts only the checked-in ``e2e_balanced_risk``
fixture.  It is a recovery tool for local demos where an older importer has
created catalogue/order projections but did not promote a DatasetVersion or
the operational facts required by procurement and slow-moving assessments.
"""

from __future__ import annotations

import csv
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from supplyforge.models import (
    ChannelCostProfile,
    DatasetVersion,
    IngestionSession,
    InventoryRecord,
    Order,
    PaymentSchedule,
    ProcurementBudget,
    Product,
    PurchaseOrder,
    PurchaseOrderLine,
    Sku,
    Supplier,
    SupplierSkuTerm,
    Workspace,
)
from supplyforge.services.slow_moving_run_service import SlowMovingRunService


class Command(BaseCommand):
    help = (
        'Provision local operational facts for the deterministic '
        'e2e_balanced_risk CSV fixture. Refuses deployed environments.'
    )

    FIXTURE_PREFIX = 'e2e_balanced_risk_'
    FIXTURE_KEY = 'standard-csv-demo-v1'
    SUPPLIER_CODE = 'LOCAL-CSV-DEMO'
    WAREHOUSE_CODE = 'WH-HCM'
    CHANNEL = 'Kênh bán trực tiếp'

    def add_arguments(self, parser):
        parser.add_argument('--workspace-id', type=int, required=True)
        parser.add_argument(
            '--session-id',
            help='Optional explicit ingestion session. Defaults to the newest E2E fixture session.',
        )

    def handle(self, *args, **options):
        if settings.IS_DEPLOYED:
            raise CommandError('Lệnh fixture này chỉ được phép chạy ở môi trường development cục bộ.')

        workspace_id = options['workspace_id']
        workspace = Workspace.objects.filter(id=workspace_id).first()
        if not workspace:
            raise CommandError(f'Không tìm thấy workspace {workspace_id}.')

        session = self._resolve_session(workspace_id, options.get('session_id'))
        rows = self._read_fixture(session)
        facts = self._facts_by_sku(rows)
        if not facts:
            raise CommandError('CSV fixture không có SKU hợp lệ để provision.')

        with transaction.atomic():
            self._promote_order_facts(workspace_id, rows)
            self._provision_inventory(workspace_id, session, facts)
            supplier = self._provision_supplier_terms(workspace_id, facts)
            self._provision_budget(workspace_id)
            self._provision_purchase_order(workspace_id, supplier, facts)
            self._provision_channel_costs(workspace_id)
            version = self._provision_dataset_version(workspace, session)
            self._mark_session_complete(session, version)

        run = SlowMovingRunService.run_csv_for_dataset(version)
        self.stdout.write(self.style.SUCCESS(
            'Standard local fixture is ready: '
            f'{len(facts):,} SKU, dataset={version.version_label}, run={run.id}.'
        ))

    def _resolve_session(self, workspace_id: int, session_id: str | None) -> IngestionSession:
        sessions = IngestionSession.objects.filter(workspace_id=workspace_id)
        if session_id:
            session = sessions.filter(id=session_id).first()
        else:
            session = sessions.filter(original_filename__istartswith=self.FIXTURE_PREFIX).first()
        if not session:
            raise CommandError('Không tìm thấy session CSV E2E cho workspace này.')
        if not session.original_filename.lower().startswith(self.FIXTURE_PREFIX):
            raise CommandError('Lệnh này chỉ xử lý fixture e2e_balanced_risk cục bộ, không xử lý dữ liệu merchant.')
        return session

    def _read_fixture(self, session: IngestionSession) -> list[dict[str, str]]:
        raw_path = Path(session.raw_storage_path or session.storage_path)
        if not raw_path.is_file():
            raise CommandError('Không tìm thấy tệp CSV gốc của session E2E.')
        with raw_path.open('r', encoding='utf-8-sig', newline='') as source:
            rows = list(csv.DictReader(source))
        required = {'order_id', 'item_sku', 'quantity', 'price', 'cost', 'stock', 'order_date'}
        available = set(rows[0]) if rows else set()
        missing = sorted(required - available)
        if missing:
            raise CommandError(f'CSV E2E thiếu cột bắt buộc: {", ".join(missing)}.')
        return rows

    @staticmethod
    def _facts_by_sku(rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
        facts: dict[str, dict[str, str]] = {}
        for row in rows:
            sku = str(row.get('item_sku') or '').strip().upper()
            if sku:
                facts[sku] = row
        return facts

    def _promote_order_facts(self, workspace_id: int, rows: list[dict[str, str]]) -> None:
        dates_by_order = {
            str(row['order_id']).strip(): datetime.combine(
                datetime.strptime(row['order_date'], '%Y-%m-%d').date(), time(hour=12)
            )
            for row in rows
        }
        orders = list(Order.objects.filter(workspace_id=workspace_id, order_id__in=dates_by_order))
        if len(orders) != len(dates_by_order):
            raise CommandError(
                'Projection đơn hàng không khớp với CSV E2E; không cập nhật một phần dữ liệu fixture.'
            )
        updates: list[Order] = []
        for order in orders:
            event_at = timezone.make_aware(dates_by_order[order.order_id], timezone.get_current_timezone())
            desired = {
                'status': 'COMPLETED',
                'is_accounting': True,
                'demand_eligibility_verified': True,
                'platform': 'sales_import',
                'warehouse_code': self.WAREHOUSE_CODE,
                'source_event_at': event_at,
            }
            if any(getattr(order, key) != value for key, value in desired.items()):
                for key, value in desired.items():
                    setattr(order, key, value)
                updates.append(order)
        if updates:
            Order.objects.bulk_update(
                updates,
                ['status', 'is_accounting', 'demand_eligibility_verified', 'platform', 'warehouse_code', 'source_event_at'],
                batch_size=1_000,
            )

    def _provision_inventory(
        self, workspace_id: int, session: IngestionSession, facts: dict[str, dict[str, str]]
    ) -> None:
        products = {
            str(product.canonical_sku or product.item_sku).strip().upper(): product
            for product in Product.objects.filter(workspace_id=workspace_id)
            if str(product.canonical_sku or product.item_sku or '').strip()
        }
        missing_products = sorted(set(facts) - set(products))
        if missing_products:
            raise CommandError(f'Catalogue E2E thiếu {len(missing_products)} SKU; không thể tạo snapshot kho.')

        sku_rows = {
            row.normalized_name: row
            for row in Sku.objects.filter(workspace_id=workspace_id, normalized_name__in=facts)
        }
        Sku.objects.bulk_create([
            Sku(workspace_id=workspace_id, original_name=canonical_sku, normalized_name=canonical_sku)
            for canonical_sku in facts if canonical_sku not in sku_rows
        ], batch_size=1_000)
        sku_rows = {
            row.normalized_name: row
            for row in Sku.objects.filter(workspace_id=workspace_id, normalized_name__in=facts)
        }
        if len(sku_rows) != len(facts):
            raise CommandError('Không thể khởi tạo đầy đủ định danh SKU cho fixture.')

        record_date = session.date_range_end
        if not record_date:
            raise CommandError('Session E2E thiếu ngày dữ liệu kết thúc để lập snapshot kho.')
        observed_at = timezone.make_aware(
            datetime.combine(record_date, time(hour=23, minute=59)), timezone.get_current_timezone()
        )
        existing = {
            row.canonical_sku: row
            for row in InventoryRecord.objects.filter(
                sku__workspace_id=workspace_id,
                canonical_sku__in=facts,
                warehouse_code=self.WAREHOUSE_CODE,
                record_date=record_date,
            ).order_by('-id')
        }
        create_records: list[InventoryRecord] = []
        update_records: list[InventoryRecord] = []
        for canonical_sku, fact in facts.items():
            record = existing.get(canonical_sku)
            if record and (record.source_lineage_json or {}).get('fixture') != self.FIXTURE_KEY:
                raise CommandError(
                    f'Đã có snapshot kho không phải fixture cho {canonical_sku}; lệnh không ghi đè dữ liệu merchant.'
                )
            values = {
                'quantity': Decimal(fact['stock']),
                'cost_price': Decimal(fact['cost']),
                'selling_price': Decimal(fact['price']),
                'available_quantity': Decimal(fact['stock']),
                'reserved_quantity': Decimal('0'),
                'lifecycle_status': 'ACTIVE',
                'as_of_verified': True,
                'source_snapshot_id': f'E2E-{session.id}-{canonical_sku}',
                'source_observed_at': observed_at,
                'source_checksum': session.file_hash or '',
                'source_lineage_json': {
                    'fixture': self.FIXTURE_KEY,
                    'session_id': str(session.id),
                    'source_file': session.original_filename,
                    'warehouse_scope': self.WAREHOUSE_CODE,
                },
                'markdown_rate': Decimal('0'),
            }
            if record:
                for key, value in values.items():
                    setattr(record, key, value)
                update_records.append(record)
            else:
                create_records.append(InventoryRecord(
                    sku=sku_rows[canonical_sku], canonical_sku=canonical_sku,
                    warehouse_code=self.WAREHOUSE_CODE, record_date=record_date, **values,
                ))
        InventoryRecord.objects.bulk_create(create_records, batch_size=1_000)
        InventoryRecord.objects.bulk_update(
            update_records,
            ['quantity', 'cost_price', 'selling_price', 'available_quantity', 'reserved_quantity',
             'lifecycle_status', 'as_of_verified', 'source_snapshot_id', 'source_observed_at',
             'source_checksum', 'source_lineage_json', 'markdown_rate'],
            batch_size=1_000,
        )

    def _provision_supplier_terms(self, workspace_id: int, facts: dict[str, dict[str, str]]) -> Supplier:
        supplier = Supplier.objects.filter(workspace_id=workspace_id, code=self.SUPPLIER_CODE).first()
        if supplier and supplier.source != 'LOCAL_DEMO':
            raise CommandError('Mã nhà cung cấp fixture đã được dữ liệu khác sử dụng; không ghi đè.')
        if not supplier:
            supplier = Supplier.objects.create(
                workspace_id=workspace_id,
                name='Nhà cung cấp mẫu CSV', code=self.SUPPLIER_CODE,
                email='demo-supplier@supplyforge.local', phone='028 7300 2026',
                is_active=True, source='LOCAL_DEMO', external_id=self.FIXTURE_KEY,
            )
        elif not supplier.is_active:
            supplier.is_active = True
            supplier.save(update_fields=['is_active', 'updated_at'])

        effective_from = timezone.localdate() - timedelta(days=30)
        existing = {
            term.canonical_sku: term
            for term in SupplierSkuTerm.objects.filter(
                supplier=supplier, canonical_sku__in=facts, effective_to__isnull=True,
            )
        }
        to_create: list[SupplierSkuTerm] = []
        to_update: list[SupplierSkuTerm] = []
        for canonical_sku, fact in facts.items():
            term = existing.get(canonical_sku)
            values = {
                'lead_time_days': 14,
                'moq': Decimal('24'),
                'order_multiple': Decimal('12'),
                'unit_cost': Decimal(fact['cost']),
                'payment_term_days': 14,
                'effective_from': effective_from,
                'effective_to': None,
                'source': 'LOCAL_DEMO',
            }
            if term:
                for key, value in values.items():
                    setattr(term, key, value)
                to_update.append(term)
            else:
                to_create.append(SupplierSkuTerm(supplier=supplier, canonical_sku=canonical_sku, **values))
        SupplierSkuTerm.objects.bulk_create(to_create, batch_size=1_000)
        SupplierSkuTerm.objects.bulk_update(
            to_update,
            ['lead_time_days', 'moq', 'order_multiple', 'unit_cost', 'payment_term_days',
             'effective_from', 'effective_to', 'source'],
            batch_size=1_000,
        )
        return supplier

    def _provision_budget(self, workspace_id: int) -> None:
        today = timezone.localdate()
        active = list(ProcurementBudget.objects.filter(
            workspace_id=workspace_id, period_start__lte=today, period_end__gte=today,
        ).order_by('id'))
        if len(active) > 1:
            raise CommandError('Workspace đã có nhiều ngân sách hiệu lực; fixture không tự quyết định ngân sách nào được dùng.')
        if active:
            if active[0].currency != 'VND':
                raise CommandError('Ngân sách hiệu lực không dùng VND; fixture không tự quy đổi tiền tệ.')
            return
        month_start = today.replace(day=1)
        next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        ProcurementBudget.objects.create(
            workspace_id=workspace_id,
            period_start=month_start,
            period_end=next_month - timedelta(days=1),
            amount=Decimal('1500000000'),
            currency='VND',
        )

    def _provision_purchase_order(
        self, workspace_id: int, supplier: Supplier, facts: dict[str, dict[str, str]]
    ) -> None:
        canonical_sku = 'E2E-LOW-0001'
        if canonical_sku not in facts:
            return
        today = timezone.localdate()
        po_defaults = {
            'supplier': supplier,
            'status': PurchaseOrder.STATUS_OPEN,
            'ordered_at': today - timedelta(days=2),
            'expected_receipt_date': today + timedelta(days=7),
            'payment_due_date': today + timedelta(days=14),
            'currency': 'VND',
            'source': 'LOCAL_DEMO',
            'external_id': self.FIXTURE_KEY,
        }
        purchase_order = PurchaseOrder.objects.filter(
            workspace_id=workspace_id, po_number='DEMO-CSV-PO-001',
        ).first()
        if purchase_order and purchase_order.source != 'LOCAL_DEMO':
            raise CommandError('Số PO fixture đã được dữ liệu khác sử dụng; không ghi đè.')
        if purchase_order:
            for key, value in po_defaults.items():
                setattr(purchase_order, key, value)
            purchase_order.save(update_fields=[*po_defaults, 'updated_at'])
        else:
            purchase_order = PurchaseOrder.objects.create(
                workspace_id=workspace_id, po_number='DEMO-CSV-PO-001', **po_defaults,
            )
        amount = Decimal('24') * Decimal(facts[canonical_sku]['cost'])
        PurchaseOrderLine.objects.update_or_create(
            purchase_order=purchase_order, canonical_sku=canonical_sku,
            defaults={'ordered_quantity': Decimal('24'), 'received_quantity': Decimal('0'), 'unit_cost': Decimal(facts[canonical_sku]['cost'])},
        )
        PaymentSchedule.objects.update_or_create(
            purchase_order=purchase_order, due_date=today + timedelta(days=14),
            defaults={'amount': amount, 'status': 'PLANNED'},
        )

    def _provision_channel_costs(self, workspace_id: int) -> None:
        today = timezone.localdate()
        profile = ChannelCostProfile.objects.filter(
            workspace_id=workspace_id, channel=self.CHANNEL,
            effective_from__lte=today,
        ).filter(effective_to__isnull=True).first()
        if profile and profile.approved_by != self.FIXTURE_KEY:
            return
        values = {
            'effective_from': today - timedelta(days=30),
            'effective_to': None,
            'platform_fee_rate': Decimal('0.080000'),
            'payment_fee_rate': Decimal('0.020000'),
            'tax_rate': Decimal('0.010000'),
            'shipping_subsidy_per_unit': Decimal('12000'),
            'voucher_cost_per_unit': Decimal('5000'),
            'advertising_cost_per_unit': Decimal('8000'),
            'target_margin_rate': Decimal('0.180000'),
            'minimum_margin_rate': Decimal('0.080000'),
            'is_approved': True,
            'approved_by': self.FIXTURE_KEY,
            'approved_at': timezone.now(),
        }
        if profile:
            for key, value in values.items():
                setattr(profile, key, value)
            profile.save(update_fields=[*values, 'updated_at'])
        else:
            ChannelCostProfile.objects.create(workspace_id=workspace_id, channel=self.CHANNEL, **values)

    def _provision_dataset_version(self, workspace: Workspace, session: IngestionSession) -> DatasetVersion:
        existing = DatasetVersion.objects.filter(ingestion_session=session).first()
        active_others = DatasetVersion.objects.filter(
            workspace=workspace, status=DatasetVersion.STATUS_ACTIVE,
        ).exclude(id=existing.id if existing else None)
        if active_others.exists():
            raise CommandError('Workspace đã có dataset version đang hoạt động; fixture không thay thế nguồn dữ liệu khác.')

        label = 'CSV E2E chuẩn 2026-10-29'
        values = {
            'workspace': workspace,
            'version_number': existing.version_number if existing else (DatasetVersion.objects.filter(workspace=workspace).count() + 1),
            'version_label': label,
            'import_type': 'CSV',
            'status': DatasetVersion.STATUS_ACTIVE,
            'raw_storage_path': session.raw_storage_path or session.storage_path,
            'source_checksum': session.file_hash or '',
            'manifest_json': {
                'fixture': self.FIXTURE_KEY,
                'source_file': session.original_filename,
                'session_id': str(session.id),
                'semantics': 'completed_sales_with_verified_stock_fixture',
            },
            'row_count': session.total_rows or 0,
            'valid_row_count': session.total_rows or 0,
            'rejected_row_count': 0,
            'data_as_of': timezone.make_aware(
                datetime.combine(session.date_range_end, time(hour=23, minute=59)), timezone.get_current_timezone()
            ),
            'activated_at': timezone.now(),
            'superseded_at': None,
        }
        if existing:
            for key, value in values.items():
                setattr(existing, key, value)
            existing.save(update_fields=[*values, 'updated_at'])
            return existing
        return DatasetVersion.objects.create(ingestion_session=session, **values)

    def _mark_session_complete(self, session: IngestionSession, version: DatasetVersion) -> None:
        session.status = 'COMPLETED'
        session.readiness_status = 'READY'
        session.final_readiness_status = 'READY'
        session.dataset_version = version.version_label
        session.quality_status = 'GOOD'
        session.quality_score = Decimal('100')
        session.data_readiness_json = {
            'fixture': self.FIXTURE_KEY,
            'status': 'READY',
            'message': 'Local deterministic fixture provisioned with completed sales and verified inventory facts.',
        }
        session.save(update_fields=[
            'status', 'readiness_status', 'final_readiness_status', 'dataset_version',
            'quality_status', 'quality_score', 'data_readiness_json', 'updated_at',
        ])
