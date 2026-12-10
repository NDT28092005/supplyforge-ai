import os
import re
import json
import uuid
import hashlib
import logging
import csv
import io
from decimal import Decimal
from datetime import date, datetime, timedelta
from django.conf import settings
from django.db import transaction
from django.db.models import Min, Max
from django.utils import timezone
from supplyforge.models import (
    ArchivedDataSet,
    DemandReturnEvent,
    IngestionSession,
    InventoryRecord,
    Order,
    OrderItem,
    Product,
    Sku,
)
from supplyforge.metrics import record_ingestion
from supplyforge.services.column_mapping_rules import unique_header_index
from supplyforge.services.storage_backend import StorageBackend

logger = logging.getLogger(__name__)


class GeminiColumnMappingService:
    """Compatibility facade for legacy workers.

    Column recognition is intentionally deterministic for the import flow. A
    remote model may be unavailable, slow, or return a plausible-but-wrong
    answer; a merchant always confirms the final mapping in the wizard.
    """

    @staticmethod
    def infer_column_mapping(headers, sample_rows):
        del sample_rows  # Kept for the legacy call signature.
        return GeminiColumnMappingService.heuristic_mapping(headers)

    @staticmethod
    def heuristic_mapping(headers):
        sku_idx = unique_header_index(headers, 'itemSku')
        name_idx = unique_header_index(headers, 'productName')
        price_idx = unique_header_index(headers, 'price')
        cost_idx = unique_header_index(headers, 'cost')
        sales_quantity_idx = unique_header_index(headers, 'salesQuantity')
        stock_on_hand_idx = unique_header_index(headers, 'stockOnHand')
        date_idx = unique_header_index(headers, 'orderDate')
        expiry_idx = unique_header_index(headers, 'expirationDate')

        def header_at(index):
            return headers[index] if index is not None and index < len(headers) else None

        return {
            "sku_column_index": sku_idx,
            "quantity_column_index": sales_quantity_idx,
            "selling_price_column_index": price_idx,
            "cost_price_column_index": cost_idx,
            "record_date_column_index": date_idx,
            "expiration_date_column_index": expiry_idx,
            "price_is_cost": False,
            "confidence": "deterministic",
            "notes": "Nhận diện theo từ điển cột xác định; cột mơ hồ cần người dùng xác nhận.",
            "source": "deterministic_rules",
            "product_name": header_at(name_idx),
            "item_sku": header_at(sku_idx),
            "price": header_at(price_idx),
            "cost": header_at(cost_idx),
            "salesQuantity": header_at(sales_quantity_idx),
            "stockOnHand": header_at(stock_on_hand_idx),
            # Compatibility payload for older callers that still read
            # ``stock`` as their transaction-quantity column.
            "stock": header_at(sales_quantity_idx),
            "date": header_at(date_idx),
        }


from supplyforge.services.csv_validator import CSVFormatValidator, ValidationStatus


class DynamicFileImportService:
    @staticmethod
    def parse_csv_line(line):
        tokens = re.split(r',(?=(?:[^\"]*\"[^\"]*\")*[^\"]*$)', line)
        result = []
        for token in tokens:
            cleaned = re.sub(r'^"|"$', '', token).strip()
            result.append(cleaned)
        return result

    @staticmethod
    def peek_sample_data(file_obj):
        headers = []
        sample_rows = []
        count = 0
        
        if hasattr(file_obj, 'seek'):
            file_obj.seek(0)
            
        for line_raw in file_obj:
            line = line_raw.decode('utf-8', errors='ignore') if isinstance(line_raw, bytes) else line_raw
            if not headers:
                headers = DynamicFileImportService.parse_csv_line(line)
            else:
                sample_rows.append(DynamicFileImportService.parse_csv_line(line))
                count += 1
                if count >= 5:
                    break
        return headers, sample_rows

    @staticmethod
    @transaction.atomic
    def process_batch_import(
        file_obj,
        mapping_rule,
        user_id,
        session_type='INITIAL',
        force_reset=False,
        session_id=None,
        workspace_id=None,
        run_post_import_hooks=True,
        source_line_offset=0,
    ):
        """Execute IR-003, IR-004, IR-007 & IR-008 Import pipeline with Prometheus Telemetry instrumentation."""
        import time
        start_time = time.monotonic()
        try:
            res = DynamicFileImportService._process_batch_import_impl(
                file_obj=file_obj,
                mapping_rule=mapping_rule,
                user_id=user_id,
                session_type=session_type,
                force_reset=force_reset,
                session_id=session_id,
                workspace_id=workspace_id,
                run_post_import_hooks=run_post_import_hooks,
                source_line_offset=source_line_offset,
            )
            duration = time.monotonic() - start_time
            record_ingestion(
                pipeline="medallion",
                source_type="csv",
                status="success",
                duration=duration,
                rows=res.get("rows_received", 0) if isinstance(res, dict) else 0
            )
            return res
        except Exception as exc:
            duration = time.monotonic() - start_time
            record_ingestion(
                pipeline="medallion",
                source_type="csv",
                status="failed",
                duration=duration
            )
            raise exc

    @staticmethod
    def _process_batch_import_impl(
        file_obj,
        mapping_rule,
        user_id,
        session_type='INITIAL',
        force_reset=False,
        session_id=None,
        workspace_id=None,
        run_post_import_hooks=True,
        source_line_offset=0,
    ):
        """Execute IR-003, IR-004, IR-007 & IR-008 Import pipeline:
        Upload → Validate → Schema Mapping → Data Cleaning → Deduplication / Data Correction Upsert → Persist → DATA_READY
        """
        # --- Stage 1 & 2: Upload & Validate ---
        val_res = CSVFormatValidator.validate_file(file_obj)
        if val_res.status == ValidationStatus.REJECT:
            raise ValueError(f"CSV Validation Rejected: {'; '.join(val_res.errors)}")

        if session_type not in {'INITIAL', 'INCREMENTAL'}:
            raise ValueError('session_type must be INITIAL or INCREMENTAL.')

        if force_reset and session_type != 'INITIAL':
            raise ValueError('Chỉ Import mới mới được thay thế bộ dữ liệu hiện tại.')

        # The immutable ingestion session is the authority for the tenant
        # boundary. Never accept a caller-supplied workspace that disagrees
        # with it; otherwise a worker could write one session's facts into a
        # different merchant's operational projection.
        session_obj = None
        if session_id:
            session_obj = IngestionSession.objects.select_related('workspace').filter(id=session_id).first()
            if not session_obj:
                raise ValueError('Không tìm thấy phiên import.')
            if workspace_id is not None and int(workspace_id) != session_obj.workspace_id:
                raise ValueError('Phiên import không thuộc workspace hiện tại.')
            workspace_id = session_obj.workspace_id
        elif workspace_id is not None:
            workspace_id = int(workspace_id)

        # INITIAL replaces the operational dataset. INCREMENTAL is the only mode
        # permitted to merge with it, so user intent is never inferred from DB state.
        existing_orders = Order.objects.filter(user_id=user_id, workspace_id=workspace_id)
        existing_products = Product.objects.filter(user_id=user_id, workspace_id=workspace_id)
        existing_orders_count = existing_orders.count()
        existing_products_count = existing_products.count()
        should_replace_dataset = session_type == 'INITIAL'
        is_incremental = session_type == 'INCREMENTAL'
        
        e_start = None
        e_end = None
        existing_items_map = {}
        existing_orders_map = {}
        before_sku_count = existing_products_count if is_incremental else 0

        if is_incremental:
            e_start = existing_orders.aggregate(Min('created_at'))['created_at__min']
            e_end = existing_orders.aggregate(Max('created_at'))['created_at__max']
        if hasattr(file_obj, 'seek'):
            file_obj.seek(0)

        # A CSV record is not necessarily one physical text line: RFC4180
        # permits a newline inside a quoted field.  The historical splitter
        # read the upload line-by-line and used a regex, which changed valid
        # records before validation, mapping and persistence.  Parse the
        # source once with the format already accepted by CSVFormatValidator.
        wrapped_stream = None
        try:
            if isinstance(file_obj, io.TextIOBase):
                text_stream = file_obj
            else:
                wrapped_stream = io.TextIOWrapper(
                    file_obj,
                    encoding=val_res.encoding,
                    errors='strict',
                    newline='',
                )
                text_stream = wrapped_stream
            reader = csv.reader(
                text_stream,
                delimiter=val_res.delimiter,
                strict=True,
            )
            headers = next(reader, None)
            # Preserve the physical end-line from csv.reader for safe error
            # reporting while keeping each logical record intact.
            records = [(reader.line_num, row) for row in reader]
        except (csv.Error, UnicodeError) as exc:
            raise ValueError(f"CSV Validation Rejected: Không thể đọc bản ghi CSV hợp lệ: {exc}") from exc
        finally:
            if wrapped_stream is not None:
                wrapped_stream.detach()
            if hasattr(file_obj, 'seek'):
                file_obj.seek(0)

        if not headers:
            return {
                "status": "DATA_READY",
                "import_type": "INCREMENTAL" if is_incremental else "INITIAL",
                "rows_received": 0,
                "new_rows": 0,
                "rows_valid": 0,
                "rows_rejected": 0,
                "duplicate_rows": 0,
                "updated_rows": 0,
                "data_corrections": [],
                "overlap_detected": False,
                "warnings": 0,
                "products_count": Product.objects.filter(user_id=user_id, workspace_id=workspace_id).count(),
                "orders_count": Order.objects.filter(user_id=user_id, workspace_id=workspace_id).count()
            }

        rows_received = len(records)
        corrupted_line_numbers = {cr['line_number'] for cr in val_res.corrupted_rows}
        warnings_count = len(val_res.warnings)

        # --- Stage 3: Schema Mapping ---
        headers = [str(header).strip() for header in headers]
        def find_index(db_field, keywords, exclude_words=None):
            if mapping_rule and db_field in mapping_rule:
                mapped = mapping_rule[db_field]
                if mapped in headers:
                    return headers.index(mapped)
            # Legacy/API imports with no merchant-confirmed mapping still use
            # the same conservative rules as the browser.  No arbitrary
            # column position is used as a fallback.
            del keywords, exclude_words
            return unique_header_index(headers, db_field)

        sku_idx = find_index('itemSku', [])
        name_idx = find_index('productName', ['tên sản phẩm', 'tên sp', 'product name', 'name', 'tên', 'title'])
        price_idx = find_index('price', ['giá bán', 'unit price', 'selling price', 'price', 'giá'])
        cost_idx = find_index('cost', ['giá vốn', 'cost price', 'cost', 'vốn'])

        # New mapping contracts keep sales quantity and current stock apart.
        # ``stock`` remains a read-only compatibility key for mapping payloads
        # emitted by older web clients; it means sales quantity, never stock
        # on hand.  This prevents an inventory export from inflating demand or
        # a sales export from being presented as an inventory snapshot.
        qty_idx = find_index('salesQuantity', [])
        if qty_idx is None:
            qty_idx = find_index('stock', [])
        stock_idx = find_index('stockOnHand', [])
        # Never hydrate both facts from the same physical column.  A legacy
        # payload that only supplies ``stock`` continues to import sales, but
        # it cannot silently manufacture an inventory snapshot as well.
        if stock_idx == qty_idx:
            stock_idx = None
        date_idx = find_index('orderDate', ['ngày tạo đơn', 'order date', 'ngày tạo', 'created at', 'date', 'ngày'])
        order_id_idx = find_index('orderId', ['mã đơn hàng', 'mã đơn', 'order id', 'order no', 'order'])
        buyer_idx = find_index('buyerUsername', ['buyer username', 'khách hàng', 'buyer'])
        expiry_idx = find_index('expirationDate', ['expiration date', 'hạn sử dụng', 'expiry', 'hsd'])
        status_idx = find_index('orderStatus', ['order status', 'trạng thái đơn', 'trạng thái', 'status'])
        return_idx = find_index('returnId', ['return id', 'return code', 'mã hoàn', 'mã trả hàng'])
        return_qty_idx = find_index(
            'returnQuantity',
            ['return quantity', 'returned quantity', 'return qty', 'số lượng hoàn', 'số lượng trả', 'sl hoàn'],
        )
        accounting_idx = find_index('notCalculateMoney', ['not calculate money', 'notcaculatemoney', 'không tính tiền'])
        warehouse_idx = find_index('warehouse', ['warehouse', 'kho'])
        # A stock field in a sales row is not automatically an auditable
        # inventory fact. These columns opt a CSV into the explicit inventory
        # snapshot contract used for capital scenarios.
        inventory_as_of_idx = find_index(
            'inventoryAsOfDate',
            ['inventory as of date', 'stock as of date', 'inventory snapshot date', 'ngày chốt tồn'],
        )
        inventory_snapshot_id_idx = find_index(
            'inventorySnapshotId',
            ['inventory snapshot id', 'stock snapshot id', 'snapshot id', 'mã phiên tồn'],
        )
        lifecycle_idx = find_index(
            'lifecycleStatus',
            ['lifecycle status', 'sku lifecycle', 'trạng thái vòng đời'],
        )
        # A stock observation becomes verified inventory evidence only when
        # this complete source contract is supplied.  The import itself still
        # succeeds without it, but the operational risk run must surface a
        # data-blocked state rather than infer safety/capital from sales rows.
        inventory_contract_columns = {
            'STOCK_ON_HAND_MISSING': stock_idx,
            'SOURCE_COST_MISSING': cost_idx,
            'INVENTORY_AS_OF_DATE_MISSING': inventory_as_of_idx,
            'INVENTORY_SNAPSHOT_ID_MISSING': inventory_snapshot_id_idx,
            'WAREHOUSE_CODE_MISSING': warehouse_idx,
            'LIFECYCLE_STATUS_MISSING': lifecycle_idx,
        }
        missing_inventory_contract_fields = sorted(
            reason for reason, index in inventory_contract_columns.items()
            if index is None
        )
        inventory_contract_headers_complete = not missing_inventory_contract_fields

        # Only hydrate existing facts that can collide with this bounded batch.
        # Loading every historical order/item turns an incremental import into
        # unbounded memory as a merchant's history grows.
        if is_incremental and order_id_idx is not None:
            candidate_order_ids = {
                row[order_id_idx].strip()
                for _line_number, row in records
                if any(str(cell).strip() for cell in row)
                if order_id_idx < len(row) and row[order_id_idx].strip()
            }
            if candidate_order_ids:
                matching_orders = Order.objects.filter(
                    user_id=user_id,
                    workspace_id=workspace_id,
                    order_id__in=candidate_order_ids,
                )
                existing_orders_map = {order.order_id: order for order in matching_orders}
                for item in (
                    OrderItem.objects.filter(
                        order__user_id=user_id,
                        order__workspace_id=workspace_id,
                        order__order_id__in=candidate_order_ids,
                    ).select_related('order')
                ):
                    existing_items_map[(item.order.order_id, item.sku)] = item

        # --- Stage 4: Data Cleaning Helpers ---
        from django.utils import timezone

        def parse_decimal(s):
            if not s: return Decimal('0.00')
            s_clean = str(s).strip()
            try:
                return Decimal(s_clean)
            except Exception:
                pass
            s_clean = re.sub(r'[^\d.,]', '', s_clean)
            if not s_clean: return Decimal('0.00')
            if '.' in s_clean and ',' in s_clean:
                if s_clean.rfind('.') > s_clean.rfind(','):
                    s_clean = s_clean.replace(',', '')
                else:
                    s_clean = s_clean.replace('.', '').replace(',', '.')
            elif ',' in s_clean:
                parts = s_clean.split(',')
                if len(parts) == 2 and len(parts[1]) == 3:
                    s_clean = s_clean.replace(',', '')
                else:
                    s_clean = s_clean.replace(',', '.')
            elif '.' in s_clean:
                parts = s_clean.split('.')
                if len(parts) == 2 and len(parts[1]) == 3:
                    s_clean = s_clean.replace('.', '')
                elif len(parts) > 2:
                    s_clean = s_clean.replace('.', '')
            try:
                return Decimal(s_clean)
            except Exception:
                return Decimal('0.00')

        def parse_int(s):
            if not s: return 0
            try:
                return int(s)
            except Exception:
                pass
            try:
                return int(re.sub(r'[^0-9]', '', str(s)))
            except Exception:
                return 0

        cached_date_fmt = None
        def parse_date(date_str):
            nonlocal cached_date_fmt
            if not date_str: return None
            d_clean = date_str.strip()
            if cached_date_fmt:
                try:
                    dt = datetime.strptime(d_clean, cached_date_fmt)
                    if timezone.is_naive(dt):
                        dt = timezone.make_aware(dt)
                    return dt
                except Exception:
                    pass
            for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y", "%m/%d/%Y"]:
                try:
                    dt = datetime.strptime(d_clean, fmt)
                    cached_date_fmt = fmt
                    if timezone.is_naive(dt):
                        dt = timezone.make_aware(dt)
                    return dt
                except Exception:
                    pass
            return None

        # --- Stage 5 & 6: Deduplication, Null Data Validation & Canonicalization (IR-005 - IR-010) ---
        sku_catalog = {}
        order_rows = []
        return_rows = []
        seen_row_signatures = set()
        duplicate_rows_count = 0
        updated_rows_count = 0
        data_corrections_log = []
        rejected_rows_log = []
        inventory_evidence_incomplete_skus = set()
        inventory_evidence_conflict_skus = set()

        # Include structural CSV corrupted rows from Stage 1 validation
        for cr in val_res.corrupted_rows:
            rejected_rows_log.append({
                "line_number": cr.get("line_number"),
                "raw_content": cr.get("raw_content", "")[:150],
                "reason": f"Lỗi cấu trúc CSV: {cr.get('reason', 'Malformed CSV line')}"
            })

        rows_rejected_count = len(rejected_rows_log)
        import_time = int(datetime.now().timestamp() * 1000)

        incoming_dates = []

        def validate_strict_qty(s):
            if not s: return None
            s_clean = s.strip()
            if not re.match(r'^-?\d+$', s_clean):
                return None
            try:
                value = int(s_clean)
            except ValueError:
                return None
            return value if value > 0 else None

        def parse_bool(s):
            if s is None:
                return None
            return str(s).strip().lower() in {'1', 'true', 'yes', 'y', 'có'}

        for idx, row in records:
            if idx in corrupted_line_numbers:
                continue

            line = val_res.delimiter.join(str(cell) for cell in row)
            if not any(str(cell).strip() for cell in row):
                continue

            if not row:
                rows_rejected_count += 1
                rejected_rows_log.append({
                    "line_number": idx,
                    "raw_content": line[:150],
                    "reason": "Dòng dữ liệu rỗng (Empty row)"
                })
                continue

            def get_col(c_idx):
                return row[c_idx].strip() if (c_idx is not None and c_idx < len(row)) else None

            raw_sku = get_col(sku_idx)
            raw_date = get_col(date_idx)
            raw_qty = get_col(qty_idx)
            raw_return_qty = get_col(return_qty_idx)
            raw_price = get_col(price_idx)
            raw_cost = get_col(cost_idx)
            raw_inventory_as_of = get_col(inventory_as_of_idx)
            raw_inventory_snapshot_id = get_col(inventory_snapshot_id_idx)
            raw_lifecycle_status = get_col(lifecycle_idx)

            # --- IR-010 Rule 1: SKU must NOT be NULL / empty ---
            if not raw_sku or raw_sku.upper() in ["NULL", "NONE", "NAN", "UNDEFINED", ""]:
                rows_rejected_count += 1
                rejected_rows_log.append({
                    "line_number": idx,
                    "raw_content": line[:150],
                    "reason": "Thiếu mã SKU (SKU rỗng hoặc NULL)"
                })
                continue

            # --- IR-010 Rule 2: Date must be valid & parseable ---
            date_val = parse_date(raw_date) if raw_date else None
            if not date_val:
                rows_rejected_count += 1
                rejected_rows_log.append({
                    "line_number": idx,
                    "raw_content": line[:150],
                    "reason": f"Thiếu hoặc sai định dạng ngày tạo đơn ('{raw_date or 'NULL'}')"
                })
                continue

            return_identifier = get_col(return_idx) or None
            is_return_event = bool(return_identifier)
            if raw_return_qty and not is_return_event:
                rows_rejected_count += 1
                rejected_rows_log.append({
                    "line_number": idx,
                    "raw_content": line[:150],
                    "reason": "Dòng hoàn trả thiếu mã hoàn/mã trả hàng để đối soát",
                })
                continue
            # A return can have a partial quantity distinct from the original
            # sale. It is a negative demand event, not a rejected order row.
            quantity_input = raw_return_qty or raw_qty
            qty_val = validate_strict_qty(quantity_input) if quantity_input else (
                1 if qty_idx is None and not is_return_event else None
            )
            if qty_val is None:
                rows_rejected_count += 1
                rejected_rows_log.append({
                    "line_number": idx,
                    "raw_content": line[:150],
                    "reason": f"Số lượng không hợp lệ hoặc <= 0 ('{quantity_input or 'NULL'}')"
                })
                continue

            # --- IR-010 Rule 4: Revenue / Price & Cost check ---
            price_val = parse_decimal(raw_price)
            cost_val = parse_decimal(raw_cost)
            # Preserve whether the merchant actually supplied cost. A later
            # display-only estimate must never satisfy the verified-inventory
            # contract for capital/risk decisions.
            source_cost_is_present = cost_val > 0
            if not is_return_event and price_val <= 0 and cost_val <= 0:
                rows_rejected_count += 1
                rejected_rows_log.append({
                    "line_number": idx,
                    "raw_content": line[:150],
                    "reason": "Thiếu cả giá bán và giá vốn (không thể xác định doanh thu)"
                })
                continue

            sku_val = raw_sku.upper()
            name_val = get_col(name_idx) or sku_val
            stock_val = parse_int(get_col(stock_idx)) if stock_idx is not None else None
            # ``idx`` is local to one bounded CSV batch. Include the source
            # offset so fallback keys remain stable and unique across batches.
            source_line_number = source_line_offset + idx
            order_id_val = get_col(order_id_idx) or f"AUTO-{session_id or import_time}-{source_line_number}"
            buyer_val = get_col(buyer_idx) or "sales_buyer"
            exp_date_val = parse_date(get_col(expiry_idx))
            status_val = (get_col(status_idx) or 'UNKNOWN').upper().strip()
            not_accounting = parse_bool(get_col(accounting_idx))
            warehouse_code = get_col(warehouse_idx) or None
            # Generic CSV imports cannot prove order fulfillment semantics.
            # Only a source explicitly carrying every required field is
            # eligible for the temporal demand-model contract.
            demand_eligibility_verified = all(
                index is not None for index in (status_idx, return_idx, accounting_idx)
            )

            incoming_dates.append(date_val)

            if is_return_event:
                event_key = hashlib.sha256(
                    '|'.join([
                        'csv-return-v1', str(workspace_id or ''), str(session_id or 'UNVERSIONED'),
                        str(source_line_number), order_id_val, sku_val, return_identifier,
                        date_val.isoformat(), str(qty_val),
                    ]).encode('utf-8')
                ).hexdigest()
                return_rows.append({
                    'canonical_sku': sku_val,
                    'platform': 'sales_import',
                    'warehouse_code': warehouse_code or '',
                    'original_order_id': order_id_val,
                    'external_return_id': return_identifier,
                    'quantity': Decimal(qty_val),
                    'occurred_at': date_val,
                    'source_event_key': event_key,
                    'source_line_number': source_line_number,
                })
                # Return facts must not change the product stock or turn into
                # a sale line. Verified inventory snapshots remain separate.
                continue

            # Business Natural Key for Order line item: (order_id, sku)
            natural_key = (order_id_val, sku_val)
            row_sig = (sku_val, order_id_val, date_val.strftime("%Y-%m-%d %H:%M"), str(price_val), qty_val)

            # --- IR-007 & IR-008: Check against DB existing natural key ---
            if is_incremental and natural_key in existing_items_map:
                existing_item = existing_items_map[natural_key]
                is_same_price = (existing_item.price == price_val)
                is_same_qty = (existing_item.quantity == qty_val)
                is_same_cost = (cost_val == Decimal('0.00') or existing_item.cost == cost_val)

                if is_same_price and is_same_qty and is_same_cost:
                    # IR-007: Exact Duplicate Re-import
                    duplicate_rows_count += 1
                    continue
                else:
                    # IR-008: Data Correction / Upsert (Option B Canonical Upsert + Option C Versioned Audit Trail)
                    old_price = existing_item.price
                    old_cost = existing_item.cost
                    old_qty = existing_item.quantity
                    old_line_total = old_price * Decimal(old_qty)
                    new_line_total = price_val * Decimal(qty_val)

                    # Update OrderItem in DB
                    existing_item.price = price_val
                    if cost_val > 0:
                        existing_item.cost = cost_val
                    existing_item.quantity = qty_val
                    existing_item.save()

                    # Recalculate parent Order amount
                    o_obj = existing_orders_map.get(order_id_val) or getattr(existing_item, 'order', None)
                    if o_obj:
                        o_obj.amount = (o_obj.amount or Decimal('0')) - old_line_total + new_line_total
                        o_obj.updated_at = datetime.now()
                        o_obj.save()

                    # Record versioned audit log entry
                    audit_entry = {
                        "order_id": order_id_val,
                        "sku": sku_val,
                        "action": "CANONICAL_UPSERT",
                        "timestamp": datetime.now().isoformat(),
                        "old_values": {
                            "price": float(old_price),
                            "cost": float(old_cost),
                            "quantity": old_qty,
                            "revenue": float(old_line_total)
                        },
                        "new_values": {
                            "price": float(price_val),
                            "cost": float(cost_val if cost_val > 0 else old_cost),
                            "quantity": qty_val,
                            "revenue": float(new_line_total)
                        }
                    }
                    data_corrections_log.append(audit_entry)
                    updated_rows_count += 1

                    # Sync product catalog price/cost if updated
                    existing_p = Product.objects.filter(
                        user_id=user_id,
                        workspace_id=workspace_id,
                        item_sku=sku_val,
                    ).first()
                    if existing_p:
                        if price_val > 0: existing_p.price = price_val
                        if cost_val > 0: existing_p.cost = cost_val
                        existing_p.updated_at = datetime.now()
                        existing_p.save()

                    continue

            # Batch deduplication check within current CSV file
            if row_sig in seen_row_signatures or natural_key in seen_row_signatures:
                duplicate_rows_count += 1
                continue

            seen_row_signatures.add(row_sig)
            seen_row_signatures.add(natural_key)

            # Price / Cost fallback estimations
            if price_val == 0 and cost_val > 0:
                price_val = cost_val * Decimal('1.35')
                warnings_count += 1
            elif cost_val == 0 and price_val > 0:
                cost_val = price_val * Decimal('0.65')
                warnings_count += 1

            if sku_val not in sku_catalog:
                sku_catalog[sku_val] = {
                    'product_name': name_val,
                    'price': price_val,
                    'cost': cost_val,
                    'stock': stock_val,
                    'total_qty': 0,
                    'order_count': 0,
                    'min_date': date_val,
                    'max_date': date_val,
                    'expiration_date': exp_date_val.date() if exp_date_val else None,
                    'inventory_evidence': None,
                }
            cat = sku_catalog[sku_val]
            cat['total_qty'] += qty_val
            cat['order_count'] += 1
            if stock_val is not None and stock_val > 0:
                cat['stock'] = stock_val
            if date_val < cat['min_date']: cat['min_date'] = date_val
            if date_val > cat['max_date']: cat['max_date'] = date_val
            if price_val > 0: cat['price'] = price_val
            if cost_val > 0: cat['cost'] = cost_val

            if not inventory_contract_headers_complete:
                if sku_val not in inventory_evidence_incomplete_skus:
                    inventory_evidence_incomplete_skus.add(sku_val)
                    warnings_count += 1
            else:
                inventory_as_of = parse_date(raw_inventory_as_of)
                lifecycle_status = str(raw_lifecycle_status or '').strip().upper()
                warehouse_for_snapshot = str(warehouse_code or '').strip()
                snapshot_is_complete = (
                    inventory_as_of is not None
                    and bool(raw_inventory_snapshot_id)
                    and bool(warehouse_for_snapshot)
                    and lifecycle_status in {'ACTIVE', 'DISCONTINUED', 'ARCHIVED', 'INACTIVE'}
                    and stock_val is not None
                    and stock_val >= 0
                    and source_cost_is_present
                )
                if not snapshot_is_complete:
                    # Sales remain usable; only the optional capital claim is
                    # withheld. Count an incomplete SKU once, not per row.
                    if sku_val not in inventory_evidence_incomplete_skus:
                        inventory_evidence_incomplete_skus.add(sku_val)
                        warnings_count += 1
                elif sku_val not in inventory_evidence_conflict_skus:
                    candidate_evidence = {
                        'record_date': inventory_as_of.date(),
                        'snapshot_id': str(raw_inventory_snapshot_id).strip()[:128],
                        'warehouse_code': warehouse_for_snapshot[:128],
                        'lifecycle_status': lifecycle_status,
                        'available_quantity': Decimal(stock_val),
                        'cost_price': cost_val,
                        'selling_price': price_val,
                    }
                    existing_evidence = cat.get('inventory_evidence')
                    if (
                        existing_evidence
                        and existing_evidence['record_date'] == candidate_evidence['record_date']
                        and existing_evidence['snapshot_id'] == candidate_evidence['snapshot_id']
                        and (
                            existing_evidence['warehouse_code'] != candidate_evidence['warehouse_code']
                            or existing_evidence['available_quantity'] != candidate_evidence['available_quantity']
                            or existing_evidence['cost_price'] != candidate_evidence['cost_price']
                        )
                    ):
                        # Do not choose arbitrarily between contradictory rows
                        # that claim to describe one source snapshot.
                        cat['inventory_evidence'] = None
                        inventory_evidence_conflict_skus.add(sku_val)
                        warnings_count += 1
                    elif (
                        not existing_evidence
                        or candidate_evidence['record_date'] >= existing_evidence['record_date']
                    ):
                        cat['inventory_evidence'] = candidate_evidence

            order_rows.append({
                'order_id': order_id_val,
                'sku': sku_val,
                'product_name': name_val,
                'quantity': qty_val,
                'price': price_val,
                'cost': cost_val,
                'date': date_val,
                'buyer': buyer_val,
                'status': status_val,
                'return_identifier': return_identifier,
                'is_accounting': not bool(not_accounting),
                'warehouse_code': warehouse_code,
                'demand_eligibility_verified': demand_eligibility_verified,
            })

        # A replacement must never erase a usable operational dataset for an
        # invalid or header-only file. Archive and reset only after strict row
        # validation has produced at least one canonical order item.
        if should_replace_dataset:
            if not order_rows and not return_rows:
                raise ValueError('Không có dòng dữ liệu hợp lệ để thay thế bộ dữ liệu hiện tại.')
            if existing_orders_count or existing_products_count:
                DynamicFileImportService.clear_data(
                    user_id,
                    workspace_id=workspace_id,
                    current_session_id=session_id,
                )

        # IR-006: Partial Temporal Overlap Detection
        inc_start = min(incoming_dates) if incoming_dates else None
        inc_end = max(incoming_dates) if incoming_dates else None
        overlap_detected = False
        overlap_start = None
        overlap_end = None

        def to_date(dt):
            if dt is None: return None
            if getattr(dt, 'tzinfo', None) is not None:
                try:
                    from django.utils import timezone
                    return timezone.localtime(dt).date()
                except Exception:
                    return dt.date()
            if isinstance(dt, datetime):
                return dt.date()
            return dt

        e_start_d = to_date(e_start)
        e_end_d = to_date(e_end)
        inc_start_d = to_date(inc_start)
        inc_end_d = to_date(inc_end)

        if is_incremental and e_start_d and e_end_d and inc_start_d and inc_end_d:
            if inc_start_d <= e_end_d and inc_end_d >= e_start_d:
                overlap_detected = True
                overlap_start = max(inc_start_d, e_start_d)
                overlap_end = min(inc_end_d, e_end_d)

        # --- Stage 7: Persist (Atomic Append or Merge + Lineage Metadata IR-017) ---
        import_id_str = (
            session_obj.ingestion_id if (session_obj and session_obj.ingestion_id)
            else (f"IMP-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}")
        )
        file_name_str = session_obj.original_filename if session_obj else "uploaded_file.csv"
        uploaded_at_str = (
            session_obj.created_at.strftime("%Y-%m-%d %H:%M") if (session_obj and session_obj.created_at)
            else datetime.now().strftime("%Y-%m-%d %H:%M")
        )

        base_lineage_meta = {
            "import_id": import_id_str,
            "session_id": str(session_id) if session_id else None,
            "workspace_id": workspace_id,
            "file": file_name_str,
            "merchant": str(user_id),
            "uploaded": uploaded_at_str,
            "timestamp": datetime.now().isoformat()
        }

        existing_products_dict = {
            p.item_sku: p
            for p in Product.objects.filter(
                user_id=user_id,
                workspace_id=workspace_id,
                item_sku__in=list(sku_catalog),
            )
        }
        products_to_create = []
        products_to_update = []

        for sku_val, cat in sku_catalog.items():
            existing_p = existing_products_dict.get(sku_val)
            # ``Product.stock`` is convenience metadata only; it is never
            # proof for a risk/capital decision (that requires an explicit
            # ``InventoryRecord`` snapshot below).  Do not invent stock from
            # historical sales and do not add the same on-hand observation on
            # every re-import.  When the source gives on-hand stock, retain
            # its most recent stated value, including a legitimate zero.
            observed_stock = cat['stock'] if cat.get('stock') is not None else None

            prod_lineage = {**base_lineage_meta, "record_id": sku_val, "record_type": "product"}

            if existing_p:
                # Update existing product price, cost, stock, and lineage history
                if cat['price'] > 0: existing_p.price = cat['price']
                if cat['cost'] > 0: existing_p.cost = cat['cost']
                if observed_stock is not None:
                    existing_p.stock = observed_stock
                existing_p.updated_at = timezone.now()
                if not existing_p.canonical_sku:
                    existing_p.canonical_sku = sku_val

                p_data = existing_p.data or {}
                hist = p_data.get("import_history", [])
                hist.append({**prod_lineage, "action": "UPDATE"})
                p_data["lineage"] = prod_lineage
                p_data["import_history"] = hist
                existing_p.data = p_data
                products_to_update.append(existing_p)
            else:
                prod_id = uuid.uuid4().hex[:24]
                p_data = {
                    "lineage": prod_lineage,
                    "import_history": [prod_lineage]
                }
                p = Product(
                    id=prod_id,
                    user_id=user_id,
                    workspace_id=workspace_id,
                    product_name=cat['product_name'],
                    item_sku=sku_val,
                    canonical_sku=sku_val,
                    price=cat['price'],
                    cost=cat['cost'],
                    stock=observed_stock or 0,
                    third_party_id=f"csv_import_{import_time}",
                    created_at=cat['min_date'],
                    updated_at=timezone.now(),
                    expiration_date=cat['expiration_date'],
                    active_on_web=True,
                    data=p_data
                )
                products_to_create.append(p)

        if products_to_create:
            Product.objects.bulk_create(products_to_create, batch_size=2000)
        if products_to_update:
            Product.objects.bulk_update(products_to_update, ['price', 'cost', 'stock', 'canonical_sku', 'updated_at', 'data'], batch_size=2000)

        # A CSV can support capital decisions only when it provides an
        # explicit as-of snapshot. Persist it before the assessment hook so
        # the decision generator never infers stock from sales transactions.
        inventory_snapshots_created = 0
        snapshot_workspace_id = session_obj.workspace_id if session_obj else workspace_id
        inventory_evidence_by_sku = {
            sku: cat['inventory_evidence']
            for sku, cat in sku_catalog.items()
            if cat.get('inventory_evidence')
        }
        if snapshot_workspace_id and inventory_evidence_by_sku:
            sku_objects = {
                item.normalized_name: item
                for item in Sku.objects.filter(
                    workspace_id=snapshot_workspace_id,
                    normalized_name__in=list(inventory_evidence_by_sku),
                )
            }
            missing_sku_objects = [
                Sku(
                    workspace_id=snapshot_workspace_id,
                    original_name=sku_catalog[sku]['product_name'][:2000],
                    normalized_name=sku,
                )
                for sku in inventory_evidence_by_sku
                if sku not in sku_objects
            ]
            if missing_sku_objects:
                Sku.objects.bulk_create(missing_sku_objects, batch_size=2_000)
                sku_objects = {
                    item.normalized_name: item
                    for item in Sku.objects.filter(
                        workspace_id=snapshot_workspace_id,
                        normalized_name__in=list(inventory_evidence_by_sku),
                    )
                }

            for sku, evidence in inventory_evidence_by_sku.items():
                sku_object = sku_objects[sku]
                observed_at = timezone.make_aware(
                    datetime.combine(evidence['record_date'], datetime.min.time())
                )
                source_lineage = {
                    'source_type': 'CSV_EXPLICIT_INVENTORY_SNAPSHOT',
                    'import_id': import_id_str,
                    'session_id': str(session_id) if session_id else None,
                    'file': file_name_str,
                    'merchant': str(user_id),
                    'source_snapshot_id': evidence['snapshot_id'],
                    'as_of_date': evidence['record_date'].isoformat(),
                    'warehouse_code': evidence['warehouse_code'],
                }
                source_checksum = hashlib.sha256(
                    json.dumps(
                        {
                            **source_lineage,
                            'sku': sku,
                            'available_quantity': str(evidence['available_quantity']),
                            'cost_price': str(evidence['cost_price']),
                            'selling_price': str(evidence['selling_price']),
                            'lifecycle_status': evidence['lifecycle_status'],
                        },
                        sort_keys=True,
                        separators=(',', ':'),
                    ).encode('utf-8')
                ).hexdigest()
                values = {
                    'quantity': evidence['available_quantity'],
                    'cost_price': evidence['cost_price'],
                    'selling_price': evidence['selling_price'],
                    'available_quantity': evidence['available_quantity'],
                    'reserved_quantity': Decimal('0'),
                    'lifecycle_status': evidence['lifecycle_status'],
                    'as_of_verified': True,
                    'source_snapshot_id': evidence['snapshot_id'],
                    'source_observed_at': observed_at,
                    'source_checksum': source_checksum,
                    'source_lineage_json': source_lineage,
                }
                record = InventoryRecord.objects.filter(
                    sku=sku_object,
                    canonical_sku=sku,
                    warehouse_code=evidence['warehouse_code'],
                    record_date=evidence['record_date'],
                ).order_by('-updated_at', '-id').first()
                if record:
                    for field, value in values.items():
                        setattr(record, field, value)
                    record.save(update_fields=[*values, 'updated_at'])
                else:
                    InventoryRecord.objects.create(
                        sku=sku_object,
                        canonical_sku=sku,
                        warehouse_code=evidence['warehouse_code'],
                        record_date=evidence['record_date'],
                        **values,
                    )
                    inventory_snapshots_created += 1

        orders_to_create = []
        orders_to_update = []
        items_to_create = []

        order_groups = {}
        for r in order_rows:
            oid = r['order_id']
            if oid not in order_groups:
                order_groups[oid] = []
            order_groups[oid].append(r)

        for oid, items in order_groups.items():
            first_item = items[0]
            total_amount = sum(it['price'] * Decimal(it['quantity']) for it in items)
            ord_lineage = {**base_lineage_meta, "record_id": oid, "record_type": "order"}

            if oid in existing_orders_map:
                o = existing_orders_map[oid]
                o.amount = (o.amount or Decimal('0')) + total_amount
                o.updated_at = timezone.now()
                o_data = o.data or {}
                o_hist = o_data.get("import_history", [])
                o_hist.append({**ord_lineage, "action": "UPDATE"})
                o_data["lineage"] = ord_lineage
                o_data["import_history"] = o_hist
                o.data = o_data
                orders_to_update.append(o)
            else:
                o_pk = uuid.uuid4().hex[:24]
                o_data = {
                    "lineage": ord_lineage,
                    "import_history": [ord_lineage]
                }
                o = Order(
                    id=o_pk,
                    user_id=user_id,
                    workspace_id=workspace_id,
                    order_id=oid,
                    platform='sales_import',
                    amount=total_amount,
                    buyer_user_name=first_item['buyer'],
                    cancelled_after_packaged=False,
                    status=first_item['status'],
                    return_identifier=first_item['return_identifier'],
                    is_accounting=first_item['is_accounting'],
                    warehouse_code=first_item['warehouse_code'],
                    source_event_at=first_item['date'],
                    demand_eligibility_verified=first_item['demand_eligibility_verified'],
                    created_at=first_item['date'],
                    updated_at=timezone.now(),
                    data=o_data
                )
                orders_to_create.append(o)
                existing_orders_map[oid] = o

            for it in items:
                item_obj = OrderItem(
                    order=o,
                    sku=it['sku'],
                    canonical_sku=it['sku'],
                    product_name=it['product_name'],
                    price=it['price'],
                    cost=it['cost'],
                    quantity=it['quantity']
                )
                items_to_create.append(item_obj)

        if orders_to_create:
            Order.objects.bulk_create(orders_to_create, batch_size=2000)
        if orders_to_update:
            Order.objects.bulk_update(orders_to_update, ['amount', 'updated_at', 'data'], batch_size=2000)
        if items_to_create:
            OrderItem.objects.bulk_create(items_to_create, batch_size=2000)
        if return_rows:
            DemandReturnEvent.objects.bulk_create([
                DemandReturnEvent(
                    workspace_id=workspace_id,
                    ingestion_session=session_obj,
                    canonical_sku=row['canonical_sku'],
                    platform=row['platform'],
                    warehouse_code=row['warehouse_code'],
                    original_order_id=row['original_order_id'],
                    external_return_id=row['external_return_id'],
                    quantity=row['quantity'],
                    occurred_at=row['occurred_at'],
                    source_event_key=row['source_event_key'],
                    source_lineage_json={
                        **base_lineage_meta,
                        'record_type': 'demand_return',
                        'record_id': row['external_return_id'],
                        'source_line_number': row['source_line_number'],
                    },
                )
                for row in return_rows
            ], batch_size=2_000, ignore_conflicts=True)

        # Derived artifacts and expensive analytics run once after the final
        # bounded batch, not once per chunk.
        if run_post_import_hooks:
            try:
                processed_filename = f"{session_id or uuid.uuid4().hex}_processed.json"

                processed_payload = {
                    "import_id": import_id_str,
                    "session_id": str(session_id) if session_id else None,
                    "original_filename": file_name_str,
                    "processed_at": datetime.now().isoformat(),
                    "summary": {
                        "total_products_created": len(products_to_create),
                        "total_orders_created": len(orders_to_create),
                        "total_order_items": len(items_to_create),
                        "total_return_events_received": len(return_rows),
                        "duplicate_rows": duplicate_rows_count,
                        "updated_rows": updated_rows_count,
                        "rejected_rows": rows_rejected_count
                    },
                    "canonical_skus": list(sku_catalog.keys()),
                    "data_corrections": data_corrections_log
                }

                processed_workspace_id = session_obj.workspace_id if session_obj else workspace_id
                processed_filepath = StorageBackend.save_processed_bytes(
                    json.dumps(
                        processed_payload,
                        ensure_ascii=False,
                        indent=2,
                    ).encode('utf-8'),
                    f"gold/workspace-{processed_workspace_id}/sessions/{session_id or 'legacy'}/{processed_filename}",
                )

                if session_obj:
                    session_obj.processed_storage_path = processed_filepath
            except Exception:
                logger.exception('[Import Pipeline] Processed storage dump failed')

        # Update IngestionSession history if session_id is provided or session exists
        if session_obj and run_post_import_hooks:
            try:
                session_obj.incremental_merge_json = {
                    "duplicate_rows": duplicate_rows_count,
                    "updated_rows": updated_rows_count,
                    "new_rows": len(items_to_create),
                    "return_events_received": len(return_rows),
                    "data_corrections": data_corrections_log,
                    "rejected_rows": rejected_rows_log
                }
                hist = session_obj.ingestion_history_json or {}
                hist['audit_trail'] = hist.get('audit_trail', []) + data_corrections_log
                hist['rejected_rows'] = hist.get('rejected_rows', []) + rejected_rows_log
                session_obj.ingestion_history_json = hist
                session_obj.save()
            except Exception as exc:
                print(f"[Import Pipeline] IngestionSession audit update warning: {exc}")

        # IR-019: Perform Post-Import Dataset Consistency Validation
        new_rows_count = len(items_to_create)
        rows_valid_count = new_rows_count

        consistency_report = None
        if run_post_import_hooks:
            from supplyforge.services.dataset_consistency import DatasetConsistencyValidator
            import_stats = {
                'total_rows': rows_received,
                'processed_rows': new_rows_count,
                'new_sku_count': len(products_to_create),
                'updated_sku_count': updated_rows_count,
                'duplicate_rows': duplicate_rows_count,
                'rejected_rows': rows_rejected_count,
                'min_date': inc_start_d,
                'max_date': inc_end_d
            }
            consistency_report = DatasetConsistencyValidator.validate_post_import(
                user_id, session_obj, before_sku_count, import_stats
            )

        # IR-018: Dequeue next session if available for workspace
        if run_post_import_hooks and session_obj and session_obj.workspace:
            try:
                from supplyforge.services.concurrency_manager import ImportConcurrencyManager
                ImportConcurrencyManager.dequeue_next_session(session_obj.workspace.id)
            except Exception as dq_err:
                print(f"[Import Pipeline] Dequeue warning: {dq_err}")

        # Trigger Analytics Pre-computations (Module 03-06)
        if run_post_import_hooks:
            try:
                from supplyforge.services.financial import InventoryFinancialEngineService
                from supplyforge.views.risk_assessment_api import _auto_populate_assessments_from_products

                InventoryFinancialEngineService.calculate_aging_and_hidden_costs(user_id)
                if session_obj:
                    _auto_populate_assessments_from_products(str(session_obj.id))
                    # Capital exposure is a persisted read model. Queue it only
                    # after this import transaction commits, so workers never
                    # calculate against a partial operational dataset.
                    from supplyforge.tasks import run_capital_exposure_analysis

                    transaction.on_commit(
                        lambda workspace_id=session_obj.workspace_id:
                        run_capital_exposure_analysis.delay(workspace_id)
                    )
            except Exception as exc:
                print(f"[Import Pipeline] Auto-run analytics warning: {exc}")

        temporal_range = {
            "existing_start": e_start_d.strftime("%Y-%m-%d") if (is_incremental and e_start_d) else None,
            "existing_end": e_end_d.strftime("%Y-%m-%d") if (is_incremental and e_end_d) else None,
            "incoming_start": inc_start_d.strftime("%Y-%m-%d") if inc_start_d else None,
            "incoming_end": inc_end_d.strftime("%Y-%m-%d") if inc_end_d else None,
            "overlap_detected": overlap_detected,
            "overlap_start": overlap_start.strftime("%Y-%m-%d") if overlap_start else None,
            "overlap_end": overlap_end.strftime("%Y-%m-%d") if overlap_end else None,
        }

        record_ingestion(
            pipeline="medallion",
            source_type="csv",
            status="success",
            rows=rows_received
        )

        return {
            "status": "DATA_READY",
            "import_type": "INCREMENTAL" if is_incremental else "INITIAL",
            "schema_matched": True,
            "overlap_detected": overlap_detected,
            "temporal_range": temporal_range,
            "rows_received": rows_received,
            "new_rows": new_rows_count,
            "return_events_received": len(return_rows),
            "rows_valid": rows_valid_count,
            "rows_rejected": rows_rejected_count,
            "rejected_rows": rejected_rows_log,
            "rows_appended": new_rows_count,
            "duplicate_rows": duplicate_rows_count,
            "updated_rows": updated_rows_count,
            "data_corrections": data_corrections_log,
            "dataset_consistency": consistency_report,
            "warnings": warnings_count,
            "inventory_snapshots_created": inventory_snapshots_created,
            "inventory_snapshot_incomplete_skus": len(
                inventory_evidence_incomplete_skus | inventory_evidence_conflict_skus
            ),
            "inventory_snapshot_contract": {
                "status": (
                    "COMPLETE"
                    if not (inventory_evidence_incomplete_skus | inventory_evidence_conflict_skus)
                    else "INCOMPLETE"
                ),
                "missing_source_fields": missing_inventory_contract_fields,
                "source_sku_count": len(sku_catalog),
                "verified_snapshot_sku_count": len(inventory_evidence_by_sku),
                "data_blocked_sku_count": len(
                    inventory_evidence_incomplete_skus | inventory_evidence_conflict_skus
                ),
            },
            "products_count": Product.objects.filter(user_id=user_id, workspace_id=workspace_id).count(),
            "orders_count": Order.objects.filter(user_id=user_id, workspace_id=workspace_id).count(),
            "order_items_count": OrderItem.objects.filter(
                order__user_id=user_id,
                order__workspace_id=workspace_id,
            ).count()
        }

    @staticmethod
    def _delete_queryset_in_batches(queryset, batch_size=None):
        """Delete a scoped queryset in bounded SQL statements.

        A merchant can have hundreds of thousands of ``OrderItem`` rows.
        Asking MySQL to collect/delete all of them in one ORM call can exceed
        the driver read timeout.  IDs are read from the already scoped queryset
        and each delete is bounded; callers keep the outer transaction so a
        failure still rolls the replacement back atomically.
        """
        batch_size = batch_size or settings.INGESTION_DELETE_BATCH_SIZE
        model = queryset.model
        while True:
            batch_ids = list(
                queryset.order_by('pk').values_list('pk', flat=True)[:batch_size]
            )
            if not batch_ids:
                return
            model._default_manager.filter(pk__in=batch_ids).delete()

    @staticmethod
    @transaction.atomic
    def clear_data(user_id, workspace_id=None, current_session_id=None):
        """Archive a tenant's active operational dataset, then reset only that view.

        Training history is append-only in ``ArchivedDataSet``. The destructive
        tenant-erasure service is intentionally not used here because an import
        replacement must never remove prior training snapshots or other tenants.
        """
        user_key = str(user_id)
        product_filters = {'user_id': user_key}
        order_filters = {'user_id': user_key}
        if workspace_id is not None:
            product_filters['workspace_id'] = workspace_id
            order_filters['workspace_id'] = workspace_id
        active_products = Product.objects.filter(**product_filters)
        active_orders = Order.objects.filter(**order_filters)
        active_order_items = OrderItem.objects.filter(order__in=active_orders)
        product_count = active_products.count()
        order_count = active_orders.count()
        item_count = active_order_items.count()

        def json_safe(record):
            return {
                key: value.isoformat() if isinstance(value, (date, datetime))
                else str(value) if isinstance(value, Decimal)
                else value
                for key, value in record.items()
            }

        snapshot_limit = settings.INGESTION_ARCHIVE_SNAPSHOT_ROW_LIMIT

        def snapshot_rows(queryset):
            # The complete trainable history is immutable in lake versions.
            # Keep only a bounded audit sample in transactional MySQL.
            return [
                json_safe(record)
                for record in queryset.values()[:snapshot_limit]
            ]

        archive = None
        if product_count or order_count or item_count:
            archive = ArchivedDataSet.objects.create(
                user_id=user_key,
                reason='INITIAL_IMPORT_REPLACED',
                product_count=product_count,
                order_count=order_count,
                snapshot_json={
                    'workspace_id': workspace_id,
                    'replaced_by_session_id': str(current_session_id) if current_session_id else None,
                    'snapshot_row_limit': snapshot_limit,
                    'snapshot_truncated': any(
                        count > snapshot_limit
                        for count in (product_count, order_count, item_count)
                    ),
                    'products': snapshot_rows(active_products),
                    'orders': snapshot_rows(active_orders),
                    'order_items': snapshot_rows(active_order_items),
                },
            )

        # Operational facts are scoped by workspace. The source-system user id
        # is not a tenant key and can legitimately own more than one business.
        DynamicFileImportService._delete_queryset_in_batches(active_order_items)
        DynamicFileImportService._delete_queryset_in_batches(active_orders)
        DynamicFileImportService._delete_queryset_in_batches(active_products)
        if workspace_id:
            DynamicFileImportService._delete_queryset_in_batches(
                DemandReturnEvent.objects.filter(workspace_id=workspace_id)
            )

        # CSV inventory snapshots belong to the replaced source. Retain ERP
        # evidence because it has an independent sync lifecycle.
        if workspace_id:
            DynamicFileImportService._delete_queryset_in_batches(
                InventoryRecord.objects.filter(
                    sku__workspace_id=workspace_id,
                    source_lineage_json__source_type='CSV_EXPLICIT_INVENTORY_SNAPSHOT',
                )
            )

        # Derived records are invalid after a replacement. Keep the immutable
        # ingestion history, but retire its active projection so the same file
        # can be intentionally loaded again after a user clears the workspace.
        if workspace_id:
            from supplyforge.models import (
                BackgroundJob,
                DatasetVersion,
                RiskExplanationRecord,
                RiskMonitoringRun,
                SlowMovingAssessmentRun,
                SlowMovingRiskAssessment,
            )
            from supplyforge.services.cache_policy import CachePolicy

            previous_sessions = IngestionSession.objects.filter(workspace_id=workspace_id)
            if current_session_id:
                previous_sessions = previous_sessions.exclude(id=current_session_id)

            DynamicFileImportService._delete_queryset_in_batches(
                SlowMovingRiskAssessment.objects.filter(session__in=previous_sessions)
            )
            DynamicFileImportService._delete_queryset_in_batches(
                RiskExplanationRecord.objects.filter(session__in=previous_sessions)
            )
            DynamicFileImportService._delete_queryset_in_batches(
                RiskMonitoringRun.objects.filter(session__in=previous_sessions)
            )

            # A clear/replacement must not leave a prior gold aggregate active;
            # otherwise the dashboard can continue serving the retired dataset.
            DatasetVersion.objects.filter(
                workspace_id=workspace_id,
                ingestion_session__in=previous_sessions,
                status=DatasetVersion.STATUS_ACTIVE,
            ).update(
                status=DatasetVersion.STATUS_SUPERSEDED,
                superseded_at=timezone.now(),
            )
            # The projection rows are deleted above, so an older run cannot
            # remain selectable as the current merchant result while a
            # replacement CSV is being imported.
            SlowMovingAssessmentRun.objects.filter(
                workspace_id=workspace_id,
                dataset_version__ingestion_session__in=previous_sessions,
                is_current=True,
            ).update(is_current=False)

            # Retain the session and source lineage for audit/training, while
            # removing it from the idempotency window for a deliberate reload.
            retired_sessions = previous_sessions.filter(status__in=[
                'UPLOADING', 'PROFILING', 'PROFILED', 'MAPPING', 'QUEUED',
                'PROCESSING', 'COMPLETED',
            ])
            BackgroundJob.objects.filter(
                workspace_id=workspace_id,
                ingestion_session__in=retired_sessions,
                status__in=['PENDING', 'RUNNING'],
            ).update(
                status='CANCELLED',
                error_message='Bộ dữ liệu đã được thay thế hoặc xóa bởi người dùng.',
            )
            retired_sessions.update(
                status='ARCHIVED',
                error_code='DATASET_RETIRED',
                error_message='Phiên đã được lưu trữ sau khi bộ dữ liệu hiện hành bị xóa hoặc thay thế.',
            )
            CachePolicy.bump_workspace_version(workspace_id)

        return archive

    @staticmethod
    def read_csv_in_chunks(file_path_or_stream, chunk_size=50000):
        """
        Requirement #24 Memory Streaming Engine:
        Reads CSV file/stream line-by-line using Python generator.
        Yields (header_line, chunk_lines) without reading entire file into RAM.
        """
        import io
        if isinstance(file_path_or_stream, str):
            f = io.open(file_path_or_stream, 'r', encoding='utf-8', errors='replace')
        elif isinstance(file_path_or_stream, io.TextIOBase):
            f = file_path_or_stream
        elif hasattr(file_path_or_stream, 'read'):
            f = io.TextIOWrapper(file_path_or_stream, encoding='utf-8', errors='replace')
        else:
            f = file_path_or_stream

        try:
            header_line = f.readline()
            if not header_line:
                return

            chunk_lines = []
            for line in f:
                chunk_lines.append(line)
                if len(chunk_lines) >= chunk_size:
                    yield header_line, chunk_lines
                    chunk_lines = []
            if chunk_lines:
                yield header_line, chunk_lines
        finally:
            if isinstance(file_path_or_stream, str):
                f.close()

    @staticmethod
    def process_file_in_chunks(
        file_path,
        mapping_rule,
        user_id,
        session_type='INITIAL',
        force_reset=False,
        session_id=None,
        workspace_id=None,
        chunk_size=None,
        run_post_import_hooks=True,
        progress_callback=None,
    ):
        """
        Requirement #24 & NFR-IMP-002: Bounded memory chunked streaming processing engine.
        Processes large CSV files in 50,000 row batches (CHUNK_ROW_SIZE), garbage collecting
        memory after each batch to prevent RAM exhaustion and application crashes.
        """
        import io
        from supplyforge.services.nfr_manager import NFRManager

        chunk_size = chunk_size or settings.INGESTION_CHUNK_ROW_SIZE
        iterator = iter(DynamicFileImportService.read_csv_in_chunks(file_path, chunk_size=chunk_size))
        current = next(iterator, None)
        if current is None:
            return {"status": "REJECT", "error": "ERR_EMPTY_FILE"}

        aggregate = None

        def append_limited(current_rows, incoming_rows):
            remaining = max(0, settings.INGESTION_MAX_REPORTED_ERRORS - len(current_rows))
            if remaining:
                current_rows.extend(incoming_rows[:remaining])

        def merge_result(total, result):
            if total is None:
                total = {
                    'status': 'DATA_READY',
                    'import_type': session_type,
                    'schema_matched': True,
                    'overlap_detected': False,
                    'temporal_range': result.get('temporal_range', {}),
                    'data_corrections': [],
                    'rejected_rows': [],
                    'dataset_consistency': None,
                }
                for field in (
                    'rows_received', 'new_rows', 'rows_valid', 'rows_rejected',
                    'rows_appended', 'duplicate_rows', 'updated_rows', 'warnings',
                    'inventory_snapshots_created', 'inventory_snapshot_incomplete_skus',
                ):
                    total[field] = 0
            for field in (
                'rows_received', 'new_rows', 'rows_valid', 'rows_rejected',
                'rows_appended', 'duplicate_rows', 'updated_rows', 'warnings',
                'inventory_snapshots_created', 'inventory_snapshot_incomplete_skus',
            ):
                total[field] += int(result.get(field) or 0)
            append_limited(total['data_corrections'], result.get('data_corrections') or [])
            append_limited(total['rejected_rows'], result.get('rejected_rows') or [])
            total['overlap_detected'] = total['overlap_detected'] or bool(result.get('overlap_detected'))
            if result.get('temporal_range'):
                total['temporal_range'] = result['temporal_range']
            if result.get('dataset_consistency') is not None:
                total['dataset_consistency'] = result['dataset_consistency']
            for field in ('products_count', 'orders_count', 'order_items_count'):
                total[field] = result.get(field, total.get(field, 0))
            return total

        # Keep one outer transaction so an INITIAL import cannot expose a
        # partially replaced operational projection if a later batch fails.
        with transaction.atomic():
            batch_index = 0
            source_line_offset = 0
            while current is not None:
                following = next(iterator, None)
                header_line, chunk_lines = current
                chunk_csv = header_line + ''.join(chunk_lines)
                chunk_io = io.BytesIO(chunk_csv.encode('utf-8'))
                is_last_batch = following is None
                result = DynamicFileImportService.process_batch_import(
                    chunk_io,
                    mapping_rule,
                    user_id,
                    session_type=session_type if batch_index == 0 else 'INCREMENTAL',
                    force_reset=force_reset if batch_index == 0 else False,
                    session_id=session_id,
                    workspace_id=workspace_id,
                    run_post_import_hooks=is_last_batch and run_post_import_hooks,
                    source_line_offset=source_line_offset,
                )
                aggregate = merge_result(aggregate, result)

                source_line_offset += len(chunk_lines)
                if progress_callback:
                    progress_callback({
                        'phase': 'OPERATIONAL_IMPORT',
                        'rowsProcessed': source_line_offset,
                        'batchNumber': batch_index + 1,
                    })
                del chunk_csv, chunk_io, chunk_lines
                NFRManager.release_chunk_memory()
                current = following
                batch_index += 1

            if session_id:
                try:
                    session = IngestionSession.objects.get(id=session_id)
                    session.incremental_merge_json = {
                        'duplicate_rows': aggregate['duplicate_rows'],
                        'updated_rows': aggregate['updated_rows'],
                        'new_rows': aggregate['new_rows'],
                        'data_corrections': aggregate['data_corrections'],
                        'rejected_rows': aggregate['rejected_rows'],
                        'batch_count': batch_index,
                    }
                    session.save(update_fields=['incremental_merge_json', 'updated_at'])
                except IngestionSession.DoesNotExist:
                    pass

        return aggregate
