#!/usr/bin/env python3
"""Create a reproducible evidence check for the ``orders_full`` risk inputs.

This script validates the frozen research snapshots used to explain risk trends.
It does not call the live application, retrain a model, or create a monetary
inventory metric: ``orders_full`` contains demand events, not stock/cost data.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ARTIFACT_DIR = (
    PROJECT_ROOT / 'reports_NCKH' / 'system_ml_rerun_orders_full_20261123T000000Z'
)
DEFAULT_SOURCE = PROJECT_ROOT / 'test-data' / 'Database - NCKH' / 'orders_full.zip'
DEFAULT_OUTPUT = PROJECT_ROOT / 'reports_NCKH' / 'audit' / 'orders_full_dashboard_evidence.json'

LABELS = {
    0: 'CRITICAL',
    1: 'HIGH_RISK',
    2: 'MEDIUM_RISK',
    3: 'LOW_RISK',
}
ORDERED_LABELS = tuple(LABELS.values())
REQUIRED_COLUMNS = {
    'cutoff',
    'historical_total_qty',
    'future_net_qty_60d',
    'risk_label',
    'split',
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as file_obj:
        while chunk := file_obj.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def expected_risk_label(frame: pd.DataFrame) -> pd.Series:
    """Recompute the published 60-day risk policy without using model output."""
    future = pd.to_numeric(frame['future_net_qty_60d'], errors='coerce')
    historical = pd.to_numeric(frame['historical_total_qty'], errors='coerce')
    labels = pd.Series(3, index=frame.index, dtype='int64')
    labels.loc[(future >= 1) & (future <= 5)] = 1
    labels.loc[(future >= 6) & (future <= 25)] = 2
    labels.loc[(future == 0) & (historical > 5)] = 0
    return labels


def named_counts(frame: pd.DataFrame) -> dict[str, int]:
    counts = Counter(int(value) for value in frame['risk_label'])
    return {label: int(counts.get(code, 0)) for code, label in LABELS.items()}


def load_published_distribution(path: Path) -> dict[str, dict[str, int]]:
    expected: dict[str, dict[str, int]] = {}
    with path.open(newline='', encoding='utf-8') as file_obj:
        for row in csv.DictReader(file_obj):
            split = str(row['split'])
            expected.setdefault(split, {})[str(row['risk_class'])] = int(row['snapshot_count'])
    return {
        split: {label: int(values.get(label, 0)) for label in ORDERED_LABELS}
        for split, values in expected.items()
    }


def build_report(source: Path, artifact_dir: Path) -> dict[str, Any]:
    manifest_path = artifact_dir / 'model_manifest.json'
    snapshots_path = artifact_dir / 'risk_snapshots.parquet'
    distribution_path = artifact_dir / 'class_distribution.csv'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    expected_source_hash = str((manifest.get('source') or {}).get('sha256') or '')
    actual_source_hash = sha256_file(source)

    snapshots = pd.read_parquet(snapshots_path)
    missing_columns = sorted(REQUIRED_COLUMNS.difference(snapshots.columns))
    if missing_columns:
        raise ValueError(f'risk_snapshots.parquet is missing columns: {", ".join(missing_columns)}')

    actual_labels = pd.to_numeric(snapshots['risk_label'], errors='coerce')
    expected_labels = expected_risk_label(snapshots)
    valid_label_codes = set(LABELS)
    label_codes_valid = bool(actual_labels.notna().all()) and set(actual_labels.astype(int)).issubset(valid_label_codes)
    label_match = bool(label_codes_valid and (actual_labels.astype(int) == expected_labels).all())
    eligibility_ok = bool((pd.to_numeric(snapshots['historical_total_qty'], errors='coerce') > 5).all())
    future_values = pd.to_numeric(snapshots['future_net_qty_60d'], errors='coerce')
    future_quantity_ok = bool(future_values.notna().all() and (future_values >= 0).all())

    normalized = snapshots.copy()
    normalized['risk_label'] = actual_labels.astype(int)
    observed_by_split = {
        split: named_counts(group)
        for split, group in normalized.groupby('split', sort=True)
    }
    published_by_split = load_published_distribution(distribution_path)
    comparable_splits = sorted(published_by_split)
    distribution_match = all(
        observed_by_split.get(split) == published_by_split[split]
        for split in comparable_splits
    )

    cutoff_totals = normalized.groupby('cutoff').size()
    cutoff_class_totals = normalized.groupby(['cutoff', 'risk_label']).size().unstack(fill_value=0)
    cutoff_reconciliation_ok = all(
        int(cutoff_class_totals.loc[cutoff].sum()) == int(total)
        for cutoff, total in cutoff_totals.items()
    )

    checks = {
        'source_hash_matches_manifest': actual_source_hash == expected_source_hash,
        'snapshot_columns_present': not missing_columns,
        'all_snapshot_rows_are_eligible': eligibility_ok,
        'future_demand_is_non_negative': future_quantity_ok,
        'risk_labels_match_independent_policy_recalculation': label_match,
        'class_distribution_matches_published_csv': distribution_match,
        'every_cutoff_reconciles_to_its_total': cutoff_reconciliation_ok,
    }
    return {
        'generated_at_utc': datetime.now(timezone.utc).isoformat(),
        'scope': {
            'purpose': 'Kiểm chứng đầu vào nhãn rủi ro cho biểu đồ xu hướng nghiên cứu.',
            'not_validated': [
                'Giá trị tồn kho hoặc vốn thu hồi: orders_full không có tồn kho/giá vốn.',
                'Hiệu năng mô hình production: artefact có trạng thái EVALUATION_CANDIDATE_ONLY.',
            ],
        },
        'inputs': {
            'source_zip': str(source.relative_to(PROJECT_ROOT)),
            'source_sha256_expected': expected_source_hash,
            'source_sha256_actual': actual_source_hash,
            'artifact_directory': str(artifact_dir.relative_to(PROJECT_ROOT)),
            'risk_snapshot_rows': int(len(normalized)),
            'risk_snapshot_cutoffs': int(cutoff_totals.shape[0]),
        },
        'policy': {
            'horizon_days': 60,
            'eligibility': 'historical_total_qty > 5',
            'labels': {
                'CRITICAL': 'future_net_qty_60d = 0',
                'HIGH_RISK': 'future_net_qty_60d = 1..5',
                'MEDIUM_RISK': 'future_net_qty_60d = 6..25',
                'LOW_RISK': 'future_net_qty_60d > 25',
            },
        },
        'results': {
            'all_snapshots': named_counts(normalized),
            'observed_by_split': observed_by_split,
            'published_by_split': published_by_split,
            'cutoff_snapshot_count': {
                'min': int(cutoff_totals.min()),
                'median': float(cutoff_totals.median()),
                'max': int(cutoff_totals.max()),
            },
        },
        'checks': checks,
        'status': 'PASS' if all(checks.values()) else 'FAIL',
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--artifact-dir', type=Path, default=DEFAULT_ARTIFACT_DIR)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    report = build_report(args.source.resolve(), args.artifact_dir.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
