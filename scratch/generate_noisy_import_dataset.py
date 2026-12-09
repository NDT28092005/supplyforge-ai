#!/usr/bin/env python3
"""Generate a deterministic, large and realistic CSV for import verification.

The file deliberately contains valid rows only: it tests the application's
normal handling of selling-price variation, cancelled transactions, and exact
duplicate rows without turning a file upload into an avoidable parse failure.
No input column contains a risk label.
"""

from __future__ import annotations

import csv
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = PROJECT_ROOT / "test-data" / "e2e_noisy_import_5000_skus.csv"
REFERENCE_DATE = date(2026, 10, 29)
SKUS_PER_SEGMENT = 1_250
RANDOM_SEED = 20261029
NOISE_CANCELLED_ROWS = 500
NOISE_DUPLICATE_ROWS = 500

HEADERS = [
    "order_id", "item_sku", "product_name", "quantity", "price", "cost", "stock",
    "order_date", "order_status", "return_id", "not_calculate_money", "warehouse",
    "inventory_as_of_date", "inventory_snapshot_id", "lifecycle_status",
]

CATEGORIES = (
    "Thời trang", "Điện tử tiêu dùng", "Nhà cửa và đời sống", "Chăm sóc cá nhân", "Mẹ và bé",
)
WAREHOUSES = ("KHO-HCM", "KHO-HN", "KHO-DN")


@dataclass(frozen=True)
class Segment:
    name: str
    prefix: str
    product_label: str
    stock_base: int
    cost_base: int


SEGMENTS = (
    Segment("CRITICAL", "NOISY-CRIT", "Nhóm cần rà soát sớm", 340, 280_000),
    Segment("HIGH_RISK", "NOISY-HIGH", "Nhóm cần theo dõi sát", 220, 190_000),
    Segment("MEDIUM_RISK", "NOISY-MED", "Nhóm cần theo dõi", 130, 120_000),
    Segment("LOW_RISK", "NOISY-LOW", "Nhóm bán ổn định", 65, 75_000),
)


def sales_days_ago(segment: str, sku_index: int) -> list[int]:
    if segment == "CRITICAL":
        return [95 + sku_index % 7, 125 + sku_index % 11, 165 + sku_index % 13]
    if segment == "HIGH_RISK":
        last_sale_days = 45 + sku_index % 4
        return [last_sale_days + offset for offset in range(0, 45, 3)]
    if segment == "MEDIUM_RISK":
        last_sale_days = 18 + sku_index % 4
        return [last_sale_days + offset for offset in range(0, 72, 3)]
    if segment == "LOW_RISK":
        last_sale_days = sku_index % 2
        return [last_sale_days + offset for offset in range(0, 90, 2)]
    raise ValueError(f"Unsupported segment: {segment}")


def sale_quantity(segment: str, sequence: int) -> int:
    if segment == "LOW_RISK":
        return 2 + sequence % 2
    if segment == "MEDIUM_RISK":
        return 1 + int(sequence % 7 == 0)
    return 1


def generate_rows() -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    randomizer = random.Random(RANDOM_SEED)
    rows: list[dict[str, object]] = []
    completed_rows: list[dict[str, object]] = []
    order_number = 1

    for segment in SEGMENTS:
        for sku_index in range(1, SKUS_PER_SEGMENT + 1):
            sku = f"{segment.prefix}-{sku_index:04d}"
            category = CATEGORIES[(sku_index - 1) % len(CATEGORIES)]
            product_name = f"{segment.product_label} | {category} | Mẫu {sku_index:04d}"
            base_cost = segment.cost_base + sku_index * 700 + randomizer.randrange(0, 8_000, 500)
            base_price = int(round(base_cost * (1.28 + (sku_index % 5) * 0.02), -2))
            warehouse = WAREHOUSES[sku_index % len(WAREHOUSES)]

            for sequence, days_ago in enumerate(sales_days_ago(segment.name, sku_index), start=1):
                # Selling-price changes are ordinary merchant-source noise.
                # Cost and the dated stock snapshot stay constant per SKU so
                # the importer can verify one unambiguous inventory snapshot.
                cost = base_cost
                price = base_price + ((sequence % 5) - 2) * 1_000
                stock = segment.stock_base + (sku_index % 70) * 3
                row = {
                    "order_id": f"NOISY-ORD-{order_number:08d}",
                    "item_sku": sku,
                    "product_name": product_name,
                    "quantity": sale_quantity(segment.name, sequence),
                    "price": price,
                    "cost": cost,
                    "stock": max(0, stock),
                    "order_date": (REFERENCE_DATE - timedelta(days=days_ago)).isoformat(),
                    "order_status": "COMPLETED",
                    "return_id": "",
                    "not_calculate_money": "false",
                    "warehouse": warehouse,
                    "inventory_as_of_date": REFERENCE_DATE.isoformat(),
                    "inventory_snapshot_id": f"NOISY-SNAPSHOT-{warehouse}",
                    "lifecycle_status": "ACTIVE",
                }
                rows.append(row)
                completed_rows.append(row)
                order_number += 1

    # Cancelled transactions are intentionally valid source records. They must
    # import for audit but must not become fulfilled-demand evidence.
    for index in range(NOISE_CANCELLED_ROWS):
        source = completed_rows[index * 7]
        cancelled = dict(source)
        cancelled["order_id"] = f"NOISY-CANCEL-{index + 1:06d}"
        cancelled["order_status"] = "CANCELLED"
        cancelled["order_date"] = (REFERENCE_DATE - timedelta(days=1 + index % 20)).isoformat()
        rows.append(cancelled)

    # Exact copies exercise within-file deduplication. They are appended at
    # the end to mimic a merchant accidentally joining the same export twice.
    rows.extend(dict(completed_rows[index * 13]) for index in range(NOISE_DUPLICATE_ROWS))
    return rows, completed_rows


def main() -> None:
    rows, completed_rows = generate_rows()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Created {OUTPUT_PATH}")
    print(f"Rows received: {len(rows):,}")
    print(f"Completed demand rows before duplicate rows: {len(completed_rows):,}")
    print(f"Cancelled rows: {NOISE_CANCELLED_ROWS:,}; exact duplicate rows: {NOISE_DUPLICATE_ROWS:,}")
    for segment in SEGMENTS:
        count = sum(1 for row in completed_rows if str(row["item_sku"]).startswith(segment.prefix))
        print(f"{segment.name}: {SKUS_PER_SEGMENT:,} SKU, {count:,} completed rows")


if __name__ == "__main__":
    main()
