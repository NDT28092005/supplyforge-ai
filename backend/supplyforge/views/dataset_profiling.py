"""
Dataset Profiling V2 — Views (Task 02)
========================================
REST API endpoints for Dataset Profiling execution and report retrieval.

POST /api/v2/ingestion/sessions/<id>/profile      Trigger full dataset profiling
GET  /api/v2/ingestion/sessions/<id>/profile      Get Dataset Profile JSON & Data Quality Report
GET  /api/v2/ingestion/sessions/<id>/sku-profiles Get paginated SKU Profiles
"""

import logging

from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from supplyforge.models import IngestionSession
from supplyforge.services.storage_backend import StorageBackend
from supplyforge.services.dataset_profile_artifacts import (
    build_dataset_profile_artifacts,
    get_sku_profile_page,
)

logger = logging.getLogger(__name__)


def _get_session_for_request(request, session_id):
    """Never resolve a session outside the validated workspace context."""
    query = IngestionSession.objects.filter(id=session_id)
    if getattr(request, 'tenant_context_validated', False):
        query = query.filter(workspace_id=request.workspace_id)
    return query.first()


@api_view(['POST'])
def trigger_dataset_profiling(request, session_id):
    """Trigger full dataset profiling on an ingestion session's CSV file."""
    session = _get_session_for_request(request, session_id)
    if session is None:
        return Response(
            {'error': 'Không tìm thấy phiên ingestion.'},
            status=status.HTTP_404_NOT_FOUND
        )

    if not session.storage_path or not StorageBackend.exists(session.storage_path):
        return Response(
            {'error': 'Tệp CSV của phiên này không tồn tại trên hệ thống.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # This explicit endpoint is retained for a manual retry/admin action. The
    # normal import flow builds the same artifacts inside its data worker so a
    # large file never blocks a browser request.
    column_mapping = request.data.get('columnMapping') or request.data.get('mappingRule') or {}

    try:
        profile_result = build_dataset_profile_artifacts(session, column_mapping)

        return Response({
            'sessionId': str(session.id),
            'status': session.status,
            'readiness': profile_result.get('readiness', {}),
            'profile': profile_result,
        })

    except Exception as e:
        logger.exception('Dataset profiling failed for session %s', session_id)
        return Response(
            {'error': f'Lỗi thực thi profiling: {str(e)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def get_dataset_profile(request, session_id):
    """Retrieve stored Dataset Profile JSON for a session."""
    session = _get_session_for_request(request, session_id)
    if session is None:
        return Response(
            {'error': 'Không tìm thấy phiên ingestion.'},
            status=status.HTTP_404_NOT_FOUND
        )

    profile = session.dataset_profile_json or {}
    has_readiness = isinstance(profile.get('readiness'), dict)
    has_sku_artifact = bool(
        session.sku_profile_storage_path and StorageBackend.exists(session.sku_profile_storage_path)
    )
    if not has_readiness or not has_sku_artifact:
        if session.status in {'UPLOADING', 'PROFILING', 'PROFILED', 'MAPPING', 'QUEUED', 'PROCESSING'}:
            return Response({
                'sessionId': str(session.id),
                'status': session.status,
                'profilePending': True,
                'message': 'Đang lập báo cáo mức sẵn sàng. Bạn có thể tiếp tục theo dõi tiến độ bên dưới.',
            }, status=status.HTTP_202_ACCEPTED)
        return Response(
            {'error': 'Báo cáo mức sẵn sàng chưa khả dụng cho phiên này. Vui lòng thử nhập lại tệp.'},
            status=status.HTTP_409_CONFLICT,
        )

    return Response(profile)


@api_view(['GET'])
def get_sku_profiles(request, session_id):
    """Retrieve paginated/searchable SKU profiles for a session."""
    session = _get_session_for_request(request, session_id)
    if session is None:
        return Response(
            {'error': 'Không tìm thấy phiên ingestion.'},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        page = max(1, int(request.GET.get('page', 1)))
        page_size = min(100, max(10, int(request.GET.get('pageSize', 20))))
    except (TypeError, ValueError):
        return Response({'error': 'page và pageSize phải là số nguyên hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)

    page_data = get_sku_profile_page(
        session,
        page=page,
        page_size=page_size,
        search=request.GET.get('search', ''),
    )
    if page_data is not None:
        return Response(page_data)

    if session.status in {'UPLOADING', 'PROFILING', 'PROFILED', 'MAPPING', 'QUEUED', 'PROCESSING'}:
        return Response({
            'profilePending': True,
            'status': session.status,
            'items': [],
            'page': page,
            'pageSize': page_size,
        }, status=status.HTTP_202_ACCEPTED)

    return Response({'total': 0, 'page': page, 'pageSize': page_size, 'totalPages': 1, 'items': []})
