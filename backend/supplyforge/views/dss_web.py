"""
SupplyForge AI — Merchant DSS Web REST API Views
"""
import logging
import pandas as pd
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from supplyforge.services.dss_service import MerchantDSSWebService

_CACHE_PAYLOADS = {}
_CACHE_SUMMARY  = {}
logger = logging.getLogger(__name__)


def _workspace_cache_key(request):
    """Use only a validated workspace identifier as the cache namespace."""
    workspace_id = getattr(request, 'workspace_id', None)
    if not (
        getattr(request, 'tenant_context_validated', False)
        and workspace_id is not None
    ):
        return None, Response(
            {
                'error': 'Yêu cầu cần workspace đã xác thực.',
                'code': 'UNAUTHENTICATED',
            },
            status=status.HTTP_401_UNAUTHORIZED,
        )
    return f'workspace:{int(workspace_id)}', None

@api_view(['POST'])
def dss_upload(request):
    """
    POST /api/v1/dss/upload
    Accepts a tenant-provided CSV or Parquet upload.
    Returns summary and list of SKU IDs.
    """
    cache_key, error = _workspace_cache_key(request)
    if error:
        return error
    try:
        uploaded_file = request.FILES.get('file')
        if not uploaded_file:
            return Response(
                {'status': 'error', 'code': 'DSS_FILE_REQUIRED', 'message': 'Cần cung cấp tệp dữ liệu để phân tích.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        filename = uploaded_file.name.lower()
        if filename.endswith('.parquet'):
            df_gt = pd.read_parquet(uploaded_file)
        elif filename.endswith('.csv'):
            df_gt = pd.read_csv(uploaded_file)
        else:
            return Response(
                {'status': 'error', 'code': 'DSS_UNSUPPORTED_FILE', 'message': 'Chỉ hỗ trợ tệp CSV hoặc Parquet.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cutoff_date = request.data.get("cutoff_date", "2025-10-16")
        payloads, summary = MerchantDSSWebService.process_merchant_upload(df_gt, cutoff_date=cutoff_date)

        global _CACHE_PAYLOADS, _CACHE_SUMMARY
        _CACHE_PAYLOADS[cache_key] = payloads
        _CACHE_SUMMARY[cache_key] = summary

        return Response({
            "status": "success",
            "message": f"Successfully processed {summary['total_skus']} SKUs.",
            "summary": summary,
            "sample_sku_ids": [p["itemId"] for p in payloads[:10]]
        }, status=status.HTTP_200_OK)

    except Exception:
        logger.exception('DSS upload processing failed.')
        return Response(
            {'status': 'error', 'code': 'DSS_PROCESSING_FAILED', 'message': 'Không thể xử lý tệp dữ liệu.'},
            status=status.HTTP_400_BAD_REQUEST,
        )


@api_view(['GET'])
def dss_summary(request):
    """
    GET /api/v1/dss/summary
    Returns current catalog risk overview summary.
    """
    cache_key, error = _workspace_cache_key(request)
    if error:
        return error
    if cache_key not in _CACHE_SUMMARY:
        return Response(
            {
                'error': 'Workspace chưa có dữ liệu DSS để hiển thị.',
                'code': 'DSS_DATA_NOT_READY',
            },
            status=status.HTTP_409_CONFLICT,
        )

    return Response(_CACHE_SUMMARY[cache_key], status=status.HTTP_200_OK)


@api_view(['GET'])
def dss_sku_detail(request, sku_id):
    """
    GET /api/v1/dss/sku/<sku_id>
    Returns SKU decision card payload including SHAP evidence, cause tags, actions, and Vietnamese report.
    """
    cache_key, error = _workspace_cache_key(request)
    if error:
        return error
    if cache_key not in _CACHE_PAYLOADS:
        return Response(
            {
                'error': 'Workspace chưa có dữ liệu DSS để tra cứu SKU.',
                'code': 'DSS_DATA_NOT_READY',
            },
            status=status.HTTP_409_CONFLICT,
        )

    payloads = _CACHE_PAYLOADS[cache_key]
    card = MerchantDSSWebService.get_sku_decision_card(payloads, sku_id)
    if card is None:
        return Response({"error": f"SKU {sku_id} not found."}, status=status.HTTP_404_NOT_FOUND)

    return Response(card, status=status.HTTP_200_OK)
