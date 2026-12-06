"""Tenant-scoped Explainability API.

The API only returns persisted explanation evidence associated with the active
workspace's ingestion session.  It deliberately does not use file fallbacks:
such files have no tenant ownership and could disclose another merchant's data.
"""

from __future__ import annotations

import logging

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from supplyforge.models import RiskExplanationRecord
from supplyforge.serializers.explanation_serializer import BatchExplanationRequestSerializer

logger = logging.getLogger(__name__)


def _workspace_id_or_error(request):
    workspace_id = getattr(request, "workspace_id", None)
    if not (
        getattr(request, "tenant_context_validated", False)
        and workspace_id is not None
    ):
        return None, Response(
            {
                "status": "error",
                "code": "UNAUTHENTICATED",
                "message": "Yêu cầu cần workspace đã xác thực.",
            },
            status=status.HTTP_401_UNAUTHORIZED,
        )
    return int(workspace_id), None


def _workspace_records(workspace_id):
    """Return records whose session gives them an explicit tenant lineage."""
    return RiskExplanationRecord.objects.filter(session__workspace_id=workspace_id)


@api_view(["GET"])
@permission_classes([AllowAny])
def list_explanations_view(request):
    """List explanation payloads belonging to the authenticated workspace."""
    workspace_id, error = _workspace_id_or_error(request)
    if error:
        return error

    try:
        risk_class = request.query_params.get("risk_class")
        diagnostic_signal = request.query_params.get("diagnostic_signal")
        model_version = request.query_params.get("model_version")
        explanation_version = request.query_params.get("explanation_version")
        limit = min(500, max(1, int(request.query_params.get("limit", 100))))
    except (TypeError, ValueError):
        return Response(
            {"status": "error", "message": "limit phải là số nguyên từ 1 đến 500."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    records = _workspace_records(workspace_id)
    if risk_class:
        records = records.filter(risk_class=risk_class)
    if model_version:
        records = records.filter(model_version=model_version)
    if explanation_version:
        records = records.filter(explanation_version=explanation_version)

    explanations = []
    for record in records.order_by("-generated_at")[:limit]:
        payload = record.explanation_payload
        if diagnostic_signal:
            active_codes = [
                item.get("code")
                for item in payload.get("diagnostic_signals", [])
                if isinstance(item, dict) and item.get("active")
            ]
            if diagnostic_signal not in active_codes:
                continue
        explanations.append(payload)

    return Response(
        {"status": "success", "total_records": len(explanations), "explanations": explanations},
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def get_global_explanation_view(request):
    """Return workspace-level metadata without exposing an unscoped file artifact."""
    workspace_id, error = _workspace_id_or_error(request)
    if error:
        return error

    records = _workspace_records(workspace_id)
    latest = records.order_by("-generated_at").first()
    return Response(
        {
            "explanation_type": "GLOBAL",
            "explanation_version": latest.explanation_version if latest else "1.0",
            "population": {"total_skus": records.values("sku").distinct().count()},
            "top_features": [],
            "evidence_status": "AVAILABLE" if latest else "NOT_AVAILABLE",
            "disclaimer": (
                "Tổng hợp toàn cục chỉ dùng các giải thích đã lưu cho workspace hiện hành."
                if latest
                else "Chưa có giải thích đã lưu cho workspace hiện hành."
            ),
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def get_batch_explanations_view(request):
    """Return each requested SKU's latest persisted explanation in this workspace."""
    workspace_id, error = _workspace_id_or_error(request)
    if error:
        return error

    serializer = BatchExplanationRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"status": "error", "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    results = {}
    for sku in serializer.validated_data["skus"]:
        record = _workspace_records(workspace_id).filter(sku=sku).order_by("-generated_at").first()
        results[sku] = record.explanation_payload if record else None
    return Response(
        {
            "status": "success",
            "total_requested": len(results),
            "explanations": results,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def get_sku_explanation_view(request, sku_id):
    """Return the latest SKU explanation visible in the active workspace."""
    workspace_id, error = _workspace_id_or_error(request)
    if error:
        return error

    record = _workspace_records(workspace_id).filter(sku=sku_id).order_by("-generated_at").first()
    if not record:
        return Response(
            {"status": "error", "message": f"No explanation found for SKU '{sku_id}'."},
            status=status.HTTP_404_NOT_FOUND,
        )
    return Response(record.explanation_payload, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([AllowAny])
def get_sku_explanation_history_view(request, sku_id):
    """Return the SKU's version history within the active workspace only."""
    workspace_id, error = _workspace_id_or_error(request)
    if error:
        return error

    history = [
        record.explanation_payload
        for record in _workspace_records(workspace_id).filter(sku=sku_id).order_by("-generated_at")
    ]
    return Response(
        {"status": "success", "sku": sku_id, "total_records": len(history), "history": history},
        status=status.HTTP_200_OK,
    )
