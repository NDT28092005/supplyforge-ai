"""Tenant-scoped CSV exports for operational reports.

Exports are an information-disclosure boundary. They require the same verified
workspace context as dashboards and never fall back to demo rows.
"""

from __future__ import annotations

import csv

from django.http import HttpResponse, JsonResponse
from django.views import View


def _operational_export_assessments(workspace_id):
    """Return one merchant-facing assessment scope for exports.

    Reports must follow the same current-run and readiness rules as the risk
    dashboard.  In particular, an incomplete assessment must never turn into
    a row labelled "An toàn" merely because it has a zero score.
    """
    from supplyforge.models import SlowMovingAssessmentRun, SlowMovingRiskAssessment

    current_run = (
        SlowMovingAssessmentRun.objects.filter(
            workspace_id=workspace_id,
            source_type=SlowMovingAssessmentRun.SOURCE_CSV,
            source_key='CSV',
            status=SlowMovingAssessmentRun.STATUS_COMPLETED,
            is_current=True,
        )
        .order_by('-completed_at', '-created_at')
        .first()
    )
    if current_run:
        return SlowMovingRiskAssessment.objects.filter(
            assessment_run=current_run,
            assessment_status='COMPLETE',
        )
    # Older workspace data did not have a versioned run. Preserve the export
    # contract for those records, but still exclude explicit data-blocked
    # outcomes and never mix them with a current operational run.
    return SlowMovingRiskAssessment.objects.filter(
        session__workspace_id=workspace_id,
        assessment_run__isnull=True,
        assessment_status='COMPLETE',
    )


def _workspace_id_or_unauthenticated(request):
    """Return the server-validated workspace or a consistent 401 response."""
    workspace_id = getattr(request, "workspace_id", None)
    if not (
        getattr(request, "tenant_context_validated", False)
        and workspace_id is not None
    ):
        return None, JsonResponse(
            {
                "error": "Yêu cầu cần workspace đã xác thực.",
                "code": "UNAUTHENTICATED",
            },
            status=401,
        )
    return int(workspace_id), None


def _safe_csv_cell(value):
    """Keep text cells from being evaluated as formulas by spreadsheet apps."""
    if value is None:
        return ""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _csv_response(filename: str, header: list[str]):
    response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)

    def write_row(row):
        writer.writerow([_safe_csv_cell(value) for value in row])

    write_row(header)
    return response, write_row


class ExportRiskReportView(View):
    def get(self, request, *args, **kwargs):
        workspace_id, error = _workspace_id_or_unauthenticated(request)
        if error:
            return error

        response, write_row = _csv_response(
            "bao_cao_rui_ro_ton_kho.csv",
            [
                "Mã sản phẩm", "Tên sản phẩm", "Danh mục", "Mức rủi ro",
                "Điểm ưu tiên vận hành (0–100)", "Số ngày tồn kho (DSLS)",
                "Tốc độ bán (sp/ngày)", "Giá trị vốn kẹt (VND)",
                "Mô hình sức mua", "Đánh giá AI",
            ],
        )

        assessments = _operational_export_assessments(workspace_id).order_by("-priority_score", "-risk_score", "sku")[:500]
        for assessment in assessments:
            evidence = assessment.evidence or {}
            risk_class = {
                "CRITICAL": "Rủi ro rất cao",
                "HIGH_RISK": "Rủi ro cao",
                "MEDIUM_RISK": "Cần theo dõi",
                "LOW_RISK": "Rủi ro thấp",
            }.get(assessment.risk_class, "Chưa thể đánh giá")
            priority = assessment.priority_score if assessment.priority_score is not None else assessment.risk_score
            readiness = evidence.get('inventory_readiness') or {}
            observed_capital = (
                assessment.capital_exposure_vnd
                if assessment.capital_exposure_vnd is not None
                else evidence.get('capital_exposure_vnd')
            )
            capital = observed_capital if readiness.get('status') == 'READY' else None
            write_row([
                assessment.sku,
                assessment.product_name or assessment.sku,
                assessment.category or "",
                risk_class,
                f"{float(priority):.1f}",
                evidence.get("dsls", 0),
                evidence.get("sales_velocity_90d", 0),
                capital if capital is not None else "Chưa đủ dữ liệu tồn kho đã xác minh",
                evidence.get("demand_pattern", ""),
                ", ".join(assessment.diagnostics) if assessment.diagnostics else "",
            ])
        return response


class ExportCapitalReportView(View):
    def get(self, request, *args, **kwargs):
        workspace_id, error = _workspace_id_or_unauthenticated(request)
        if error:
            return error

        response, write_row = _csv_response(
            "bao_cao_von_dong_nguy_co.csv",
            [
                "Mã sản phẩm", "Tên sản phẩm", "Danh mục", "Phân nhóm rủi ro",
                "Số ngày đọng vốn", "Tổng vốn tồn đọng (VND)",
                "Chi phí cơ hội ước tính (VND)", "Phân loại thời gian tồn kho",
                "Vốn thu hồi khả thi (VND)",
            ],
        )

        assessments = _operational_export_assessments(workspace_id).order_by("-priority_score", "-risk_score", "sku")[:500]
        for assessment in assessments:
            evidence = assessment.evidence or {}
            try:
                days_slow = max(0.0, float(evidence.get("dsls") or 0))
            except (TypeError, ValueError):
                days_slow = 0.0
            readiness = evidence.get('inventory_readiness') or {}
            observed_capital = (
                assessment.capital_exposure_vnd
                if assessment.capital_exposure_vnd is not None
                else evidence.get('capital_exposure_vnd')
            )
            capital = float(observed_capital) if (
                readiness.get('status') == 'READY' and observed_capital is not None
            ) else None
            opportunity_cost = capital * 0.12 / 365 * max(1, days_slow) if capital is not None else None
            aging_bucket = (
                "Trên 90 ngày" if days_slow > 90 else
                "61-90 ngày" if days_slow > 60 else
                "31-60 ngày" if days_slow > 30 else
                "Dưới 30 ngày"
            )
            recoverable = capital * (
                0.6 if assessment.risk_class in {"CRITICAL", "HIGH_RISK"} else 0.85
            ) if capital is not None else None
            risk_class = {
                "CRITICAL": "Rủi ro rất cao",
                "HIGH_RISK": "Rủi ro cao",
                "MEDIUM_RISK": "Cần theo dõi",
                "LOW_RISK": "Rủi ro thấp",
            }.get(assessment.risk_class, "Chưa thể đánh giá")
            write_row([
                assessment.sku,
                assessment.product_name or assessment.sku,
                assessment.category or "",
                risk_class,
                int(days_slow),
                int(capital) if capital is not None else "Chưa đủ dữ liệu tồn kho đã xác minh",
                int(opportunity_cost) if opportunity_cost is not None else "Chưa đủ dữ liệu",
                aging_bucket,
                int(recoverable) if recoverable is not None else "Chưa đủ dữ liệu",
            ])
        return response


class ExportDecisionReportView(View):
    def get(self, request, *args, **kwargs):
        workspace_id, error = _workspace_id_or_unauthenticated(request)
        if error:
            return error

        response, write_row = _csv_response(
            "bao_cao_de_xuat_phuong_an.csv",
            [
                "Mã đề xuất", "Mã sản phẩm", "Mức rủi ro", "Phương án AI đề xuất",
                "Mức giảm giá (%/giá)", "Mức độ ưu tiên", "Vốn tồn đọng (VND)",
                "Dự kiến thu hồi (VND)", "Tỉ lệ thu hồi (%)", "Trạng thái phê duyệt",
            ],
        )

        from supplyforge.models import DecisionRecord
        from supplyforge.services.decision_source_policy import csv_bound_decisions

        decisions = csv_bound_decisions(
            DecisionRecord.objects.filter(workspace_id=workspace_id)
        ).order_by("-priority_score")[:500]
        for decision in decisions:
            write_row([
                decision.decision_id,
                decision.sku,
                decision.risk_class,
                decision.action_type,
                f"{decision.discount_rate * 100:.0f}%" if decision.discount_rate else "0%",
                decision.priority_tier,
                int(decision.capital_exposure),
                int(decision.expected_recovery_value),
                f"{decision.recovery_rate * 100:.1f}%",
                decision.status,
            ])
        return response


class ExportActionPlanReportView(View):
    def get(self, request, *args, **kwargs):
        workspace_id, error = _workspace_id_or_unauthenticated(request)
        if error:
            return error

        response, write_row = _csv_response(
            "bao_cao_ke_hoach_xa_hang.csv",
            [
                "Mã kế hoạch", "Tên chiến dịch", "Mã sản phẩm", "Thời gian thực hiện (ngày)",
                "Chiến lược áp dụng", "Người phụ trách", "Ngày bắt đầu",
                "Trạng thái thực hiện", "Vốn thu hồi dự kiến (VND)",
                "Vốn thu hồi thực tế (VND)", "Độ chính xác AI (%)",
            ],
        )

        from supplyforge.models import ActionPlanRecord

        plans = ActionPlanRecord.objects.filter(
            workspace_id=workspace_id
        ).order_by("-created_at")[:500]
        for plan in plans:
            recovery_accuracy = (plan.outcome_review_json or {}).get("recovery_accuracy_pct")
            write_row([
                plan.plan_id,
                plan.campaign_name,
                plan.sku,
                plan.duration_days,
                plan.strategy,
                plan.owner,
                plan.start_date,
                plan.status,
                int(plan.expected_recovery_value),
                int(plan.actual_recovery_value or 0),
                f"{float(recovery_accuracy):.1f}%"
                if recovery_accuracy is not None else "Chưa đánh giá",
            ])
        return response
