import json
import uuid
from decimal import Decimal
from datetime import datetime
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from supplyforge.models import Product, Order, OrderItem


def _authenticated_workspace(request):
    """Return the server-derived identity, never a client-provided tenant."""
    workspace_id = getattr(request, 'workspace_id', None)
    user_id = getattr(request, 'user_id', None)
    if not (
        getattr(request, 'tenant_context_validated', False)
        and workspace_id is not None
        and user_id is not None
    ):
        return None, None, Response(
            {
                'error': 'Yêu cầu cần workspace đã xác thực.',
                'code': 'UNAUTHENTICATED',
            },
            status=status.HTTP_401_UNAUTHORIZED,
        )
    return int(workspace_id), str(user_id), None


@api_view(['POST'])
def sync_products(request):
    workspace_id, user_id, error = _authenticated_workspace(request)
    if error:
        return error

    file = request.FILES.get('file')
    if not file:
        return Response("File is missing", status=status.HTTP_400_BAD_REQUEST)
        
    try:
        content = file.read().decode('utf-8')
        root_node = json.loads(content)
        
        if isinstance(root_node, list):
            raw_products = root_node
        elif isinstance(root_node, dict) and "products" in root_node and isinstance(root_node["products"], list):
            raw_products = root_node["products"]
        else:
            raw_products = [root_node]
            
        products_to_create = []
        for raw in raw_products:
            p_id = raw.get('_id') or uuid.uuid4().hex[:24]
            
            def get_val(k1, k2, def_val):
                return raw.get(k1, raw.get(k2, def_val))
                
            def get_decimal(keys):
                for k in keys:
                    v = raw.get(k)
                    if v is not None:
                        return Decimal(str(v))
                return Decimal('0.00')
                
            def get_int(keys):
                for k in keys:
                    v = raw.get(k)
                    if v is not None:
                        return int(v)
                return 0

            p = Product(
                id=p_id,
                user_id=user_id,
                workspace_id=workspace_id,
                third_party_id=get_val('thirdPartyId', 'third_party_id', ''),
                item_id=get_val('itemId', 'item_id', None),
                product_name=get_val('productName', 'product_name', 'Unknown Product'),
                platform=get_val('platform', 'platform', 'sales_import'),
                item_sku=get_val('itemSku', 'item_sku', ''),
                canonical_sku=get_val('canonicalSku', 'canonical_sku', get_val('itemSku', 'item_sku', '')),
                price=get_decimal(['price']),
                cost=get_decimal(['cost']),
                stock=get_int(['stock']),
                total_revenue=get_decimal(['totalRevenue', 'total_revenue']),
                total_profit=get_decimal(['totalProfit', 'total_profit']),
                total_orders=get_int(['totalOrders', 'total_orders']),
                data=raw,
                active_on_web=True,
                created_at=timezone.now(),
                updated_at=timezone.now()
            )
            products_to_create.append(p)
            
        Product.objects.bulk_create(products_to_create)
        return Response("Products synced successfully.")
    except Exception:
        return Response(
            {'error': 'Không thể đồng bộ dữ liệu.', 'code': 'SYNC_FAILED'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(['POST'])
def sync_orders(request):
    workspace_id, user_id, error = _authenticated_workspace(request)
    if error:
        return error

    file = request.FILES.get('file')
    if not file:
        return Response("File is empty", status=status.HTTP_400_BAD_REQUEST)
        
    try:
        content = file.read().decode('utf-8')
        root_node = json.loads(content)
        
        if isinstance(root_node, list):
            raw_orders = root_node
        elif isinstance(root_node, dict):
            if "orders" in root_node and isinstance(root_node["orders"], list):
                raw_orders = root_node["orders"]
            elif "order" in root_node and isinstance(root_node["order"], dict):
                raw_orders = [root_node["order"]]
            else:
                raw_orders = [root_node]
        else:
            return Response("Unsupported JSON root type", status=status.HTTP_400_BAD_REQUEST)
            
        for raw in raw_orders:
            o_id = uuid.uuid4().hex[:24]
            created_at = None
            if raw.get('createdAt'):
                try:
                    dt_str = str(raw['createdAt']).replace('Z', '+00:00')
                    created_at = datetime.fromisoformat(dt_str)
                    if timezone.is_naive(created_at):
                        created_at = timezone.make_aware(created_at)
                except Exception:
                    pass

            o = Order.objects.create(
                id=o_id,
                user_id=user_id,
                workspace_id=workspace_id,
                order_id=str(raw.get('orderId', '')),
                platform=raw.get('platform'),
                amount=Decimal(str(raw.get('amount', 0.00))) if raw.get('amount') else None,
                buyer_user_name=raw.get('buyerUserName'),
                cancelled_after_packaged=bool(raw.get('cancelledAfterPackaged', False)),
                status=str(raw.get('status', 'UNKNOWN')).upper(),
                return_identifier=raw.get('returnId') or raw.get('return_identifier'),
                is_accounting=not bool(raw.get('notCaculateMoney', raw.get('notCalculateMoney', False))),
                warehouse_code=raw.get('warehouse') or raw.get('warehouseCode'),
                source_event_at=created_at,
                demand_eligibility_verified=bool(raw.get('demandEligibilityVerified', False)),
                data=raw,
                created_at=created_at,
                updated_at=timezone.now()
            )
            
            if "items" in raw and isinstance(raw["items"], list):
                for item_raw in raw["items"]:
                    OrderItem.objects.create(
                        order=o,
                        item_id=item_raw.get('itemId'),
                        model_id=item_raw.get('modelId'),
                        sku=item_raw.get('sku'),
                        canonical_sku=item_raw.get('canonicalSku') or item_raw.get('canonical_sku') or item_raw.get('sku'),
                        product_name=item_raw.get('productName'),
                        quantity=int(item_raw['quantity']) if item_raw.get('quantity') is not None else None,
                        price=Decimal(str(item_raw.get('price', 0))) if item_raw.get('price') is not None else None,
                        cost=Decimal(str(item_raw.get('cost', 0))) if item_raw.get('cost') is not None else Decimal('0.00')
                    )
                    
        return Response("Sync initiated successfully in batch mode.")
    except Exception:
        return Response(
            {'error': 'Không thể đồng bộ dữ liệu.', 'code': 'SYNC_FAILED'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
