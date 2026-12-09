"""Persistent, paginated artifacts for the dataset-readiness screen.

The readiness screen must never recompute a whole CSV in a web request.  A
worker creates a compact SKU-profile CSV once; the API then streams only the
requested page from that artifact.
"""

from __future__ import annotations

import csv
import os
import tempfile
from typing import Any

import pandas as pd

from supplyforge.models import IngestionSession
from supplyforge.services.storage_backend import StorageBackend
from src.ingestion.dataset_profiler import DatasetProfiler


NUMERIC_PROFILE_FIELDS = {
    'observation_days': int,
    'total_sales': float,
    'active_sales_days': int,
    'zero_sales_days': int,
    'zero_sales_rate': float,
    'sales_velocity': float,
    'days_since_last_sale': int,
    'avg_inter_purchase_interval': float,
    'transaction_count': int,
}


def build_dataset_profile_artifacts(
    session: IngestionSession,
    column_mapping: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build the complete readiness profile once in a worker.

    The returned JSON is intentionally small enough for the readiness summary.
    SKU rows live in durable object/local storage and are retrieved page by
    page, which avoids returning thousands of rows to the browser or keeping a
    multi-megabyte dataframe in the web process.
    """
    if not session.storage_path or not StorageBackend.exists(session.storage_path):
        raise FileNotFoundError('Tệp CSV của phiên này không còn khả dụng.')

    with StorageBackend.localize(session.storage_path) as local_path:
        dataframe = pd.read_csv(local_path, encoding_errors='replace')

    profiler = DatasetProfiler(
        df=dataframe,
        column_mapping=column_mapping or session.column_mapping_json or {},
        session_id=str(session.id),
    )
    profile = profiler.run_full_profile()

    # Always use CSV for the paged API. CSV is streamable in both local and S3
    # storage and does not depend on an optional Parquet engine in web pods.
    with tempfile.TemporaryDirectory(prefix='supplyforge-sku-profile-') as temp_dir:
        artifact_path = os.path.join(temp_dir, 'sku_profile.csv')
        profiler._last_sku_df.to_csv(artifact_path, index=False, encoding='utf-8')
        artifact_key = (
            f'profiles/workspace-{session.workspace_id}/sessions/{session.id}/sku_profile.csv'
        )
        stored_path = StorageBackend.save_processed_file(
            artifact_path,
            artifact_key,
            content_type='text/csv',
        )

    readiness = profile.get('readiness') or {}
    session.dataset_profile_json = profile
    session.sku_profile_storage_path = stored_path
    session.readiness_status = str(readiness.get('status') or 'PROFILED')
    session.readiness_score = readiness.get('readinessScore')
    session.save(update_fields=[
        'dataset_profile_json',
        'sku_profile_storage_path',
        'readiness_status',
        'readiness_score',
        'updated_at',
    ])
    return profile


def _deserialize_profile_row(row: dict[str, str]) -> dict[str, Any]:
    parsed: dict[str, Any] = dict(row)
    for field, converter in NUMERIC_PROFILE_FIELDS.items():
        value = parsed.get(field)
        if value in (None, ''):
            parsed[field] = 0
            continue
        try:
            parsed[field] = converter(float(value)) if converter is int else converter(value)
        except (TypeError, ValueError):
            parsed[field] = 0
    return parsed


def get_sku_profile_page(
    session: IngestionSession,
    *,
    page: int,
    page_size: int,
    search: str = '',
) -> dict[str, Any] | None:
    """Stream one page of SKU rows without loading the full artifact in memory."""
    artifact_path = session.sku_profile_storage_path
    if not artifact_path or not StorageBackend.exists(artifact_path):
        return None

    normalized_search = search.strip().casefold()
    start_index = (page - 1) * page_size
    items: list[dict[str, Any]] = []
    matched = 0
    # A no-search page knows its total from the worker's profile, so stop
    # reading as soon as its requested window is full. Search intentionally
    # scans the artifact to return an accurate filtered total.
    total_hint = int((session.dataset_profile_json or {}).get('sku_profile_count') or 0)

    with StorageBackend.localize(artifact_path) as local_path:
        with open(local_path, 'r', encoding='utf-8', newline='') as profile_file:
            for row in csv.DictReader(profile_file):
                if normalized_search:
                    haystack = f"{row.get('sku', '')} {row.get('product_name', '')}".casefold()
                    if normalized_search not in haystack:
                        continue
                if matched >= start_index and len(items) < page_size:
                    items.append(_deserialize_profile_row(row))
                matched += 1
                if not normalized_search and len(items) >= page_size:
                    break

    total = matched if normalized_search else total_hint
    return {
        'total': total,
        'page': page,
        'pageSize': page_size,
        'totalPages': max(1, (total + page_size - 1) // page_size),
        'items': items,
    }
