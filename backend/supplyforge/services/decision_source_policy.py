"""Source boundary for merchant-facing inventory decisions.

Risk signals from CSV and Odoo have separate source contracts.  Until a
separate action-governance review approves Odoo, Decision Center must not
turn an Odoo signal into a recommendation, portfolio item, weekly task, or
decision API response.  Keep this rule in one place so a new read path cannot
accidentally re-combine the two sources.
"""

from __future__ import annotations

from typing import Any

from django.db.models import Q, QuerySet


CSV_DECISION_SOURCE_KEY = "CSV"
POLICY_VERSION = "decision-source-policy-v1"
POLICY_MESSAGE = (
    "Decision Center hiện chỉ dùng kết quả CSV đã công bố. "
    "Rủi ro Odoo chỉ để theo dõi và chưa tạo phương án hành động."
)


def source_policy_payload() -> dict[str, Any]:
    """Return the explicit source boundary sent to merchants and persisted."""
    return {
        "version": POLICY_VERSION,
        "active_source_key": CSV_DECISION_SOURCE_KEY,
        "allowed_source_type": "CSV",
        "odoo_decisions_enabled": False,
        "message": POLICY_MESSAGE,
    }


def csv_bound_decisions(queryset: QuerySet):
    """Limit a decision queryset to the published CSV operational run.

    The blank ``source_key`` branch is intentionally narrow compatibility for
    historic decision rows which are linked to the CSV run but predate the
    denormalised source-key column.  A row without a linked run never passes.
    """
    return queryset.filter(
        assessment_run__source_type="CSV",
        assessment_run__source_key=CSV_DECISION_SOURCE_KEY,
    ).filter(
        Q(source_key=CSV_DECISION_SOURCE_KEY) | Q(source_key=""),
    )


def decision_is_csv_bound(decision: Any) -> bool:
    """Instance equivalent of :func:`csv_bound_decisions` for detail routes."""
    run = getattr(decision, "assessment_run", None)
    if run is None:
        return False
    return bool(
        getattr(run, "source_type", None) == "CSV"
        and getattr(run, "source_key", None) == CSV_DECISION_SOURCE_KEY
        and getattr(decision, "source_key", "") in {"", CSV_DECISION_SOURCE_KEY}
    )


def snapshot_is_csv_only(snapshot: Any) -> bool:
    """Fail closed for portfolio snapshots created before source labeling."""
    if not isinstance(snapshot, dict):
        return False
    payload = snapshot.get("decision_source")
    return bool(
        isinstance(payload, dict)
        and payload.get("version") == POLICY_VERSION
        and payload.get("active_source_key") == CSV_DECISION_SOURCE_KEY
        and payload.get("allowed_source_type") == "CSV"
        and payload.get("odoo_decisions_enabled") is False
    )
