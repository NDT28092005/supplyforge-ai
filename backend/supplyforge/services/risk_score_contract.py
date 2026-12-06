"""Public contract for operational risk-priority scores.

CSV and Odoo both present a 0--100 number in the operational screens, but
they are different source-bound rule engines.  This module makes that boundary
explicit in API responses so a client cannot silently present the values as
calibrated probabilities or as directly comparable cross-source scores.
"""

from __future__ import annotations

from typing import Any


SCORE_SEMANTICS = "RULE_PRIORITY_NOT_PROBABILITY"
CONTRACT_VERSION = "risk-score-contract-v1"


def build_risk_score_contract(
    *,
    source_type: str,
    engine_version: str | None,
    analysis_as_of: str | None = None,
    source_scope_fingerprint: str | None = None,
) -> dict[str, Any]:
    """Describe the score and its comparison boundary for API consumers.

    A matching numeric range is deliberately insufficient for comparison.  A
    direct comparison is only meaningful after the source, engine/version,
    cutoff and declared source scope have been aligned by a dedicated review.
    The product currently has no such CSV--Odoo reconciliation calculation,
    so it must advertise that fact instead of implying equivalence.
    """
    normalized_source = str(source_type or "UNKNOWN").upper()
    normalized_engine = str(engine_version or "UNDECLARED")
    return {
        "schema_version": CONTRACT_VERSION,
        "metric": "PRIORITY_SCORE",
        "display_label": "Điểm ưu tiên xử lý",
        "score_semantics": SCORE_SEMANTICS,
        "is_calibrated_probability": False,
        "scale": {"minimum": 0, "maximum": 100},
        "source_type": normalized_source,
        "engine_version": normalized_engine,
        "analysis_as_of": analysis_as_of,
        "source_scope_fingerprint": source_scope_fingerprint,
        "cross_source_comparison": {
            "status": "NOT_COMPARABLE",
            "allowed": False,
            "message": (
                "Không so sánh trực tiếp điểm ưu tiên giữa CSV và Odoo. "
                "Hai nguồn có phạm vi dữ liệu và engine/quy tắc riêng."
            ),
            "required_alignment": [
                "canonical_sku_mapping",
                "source_scope",
                "analysis_as_of",
                "risk_engine_version",
            ],
        },
    }
