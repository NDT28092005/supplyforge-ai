"""Deterministic, Vietnamese-friendly rules for CSV column recognition.

The import path must be usable without a network call or a model response.
These rules deliberately return no result for an ambiguous header rather than
guessing a column and silently importing the wrong data.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable, Optional


# Keys are the browser/API mapping-rule keys, so this dictionary can be used by
# profiling, synchronous imports and background imports without translation.
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    'itemSku': (
        'sku', 'item sku', 'item_sku', 'ma sku', 'ma sp', 'ma san pham',
        'ma hang', 'ma mh', 'product id', 'product code', 'item id',
        'item code', 'barcode', 'model id', 'model sku', 'seller sku',
    ),
    'orderDate': (
        'order date', 'order_date', 'record date', 'record_date', 'date',
        'ngay', 'ngay ban', 'ngay dat', 'ngay dat hang', 'ngay giao dich',
        'ngay tao don', 'ngay tao', 'thoi gian', 'created at', 'created date',
        'transaction date', 'sale date', 'timestamp', 'order time',
    ),
    # ``stock`` is the legacy mapping name.  It remains available as a
    # compatibility alias for a sales-quantity column, but new import flows
    # must use the explicit names below.  A sales fact and an on-hand
    # inventory observation are different evidence and must never be picked
    # from the same CSV column by accident.
    'stock': (
        'quantity', 'qty', 'so luong', 'sl', 'slbh', 'sl ban',
        'so luong ban', 'so luong dat', 'so luong giao dich',
        'purchased quantity', 'purchased qty', 'quantity purchased',
        'order quantity',
    ),
    'salesQuantity': (
        'quantity', 'qty', 'so luong', 'sl', 'slbh', 'sl ban',
        'so luong ban', 'so luong dat', 'so luong giao dich',
        'purchased quantity', 'purchased qty', 'quantity purchased',
        'order quantity',
    ),
    'stockOnHand': (
        'stock', 'stock on hand', 'stock_on_hand', 'stock quantity', 'stock qty',
        'ton', 'ton kho', 'inventory quantity', 'inventory_qty',
        'available quantity', 'available stock',
    ),
    'productName': (
        'product name', 'product_name', 'item name', 'item_name', 'name',
        'ten san pham', 'ten sp', 'ten hang', 'san pham', 'title', 'model name',
    ),
    'price': (
        'price', 'selling price', 'selling_price', 'unit price', 'gia ban',
        'gia niem yet', 'sale price', 'discounted price', 'amount',
    ),
    'cost': (
        'cost', 'cost price', 'cost_price', 'gia von', 'gia nhap', 'von',
    ),
    'orderId': (
        'order id', 'order_id', 'order no', 'order number', 'order sn',
        'ma don', 'ma don hang', 'ma giao dich', 'transaction id',
    ),
    'buyerUsername': ('buyer username', 'buyer', 'khach hang', 'nguoi mua'),
    'expirationDate': ('expiration date', 'expiry', 'expiry date', 'han su dung', 'hsd'),
    'orderStatus': ('order status', 'status', 'trang thai don', 'trang thai'),
    'returnId': ('return id', 'return code', 'ma hoan', 'ma tra hang'),
    'returnQuantity': ('return quantity', 'returned quantity', 'return qty', 'so luong hoan', 'so luong tra', 'sl hoan'),
    'notCalculateMoney': ('not calculate money', 'notcaculatemoney', 'khong tinh tien'),
    'warehouse': ('warehouse', 'kho'),
    'inventoryAsOfDate': ('inventory as of date', 'stock as of date', 'inventory snapshot date', 'ngay chot ton'),
    'inventorySnapshotId': ('inventory snapshot id', 'stock snapshot id', 'snapshot id', 'ma phien ton'),
    'lifecycleStatus': ('lifecycle status', 'sku lifecycle', 'trang thai vong doi'),
}


def normalize_column_name(value: object) -> str:
    """Make Vietnamese/English headers comparable without changing the source."""
    text = unicodedata.normalize('NFD', str(value or '').strip().lower())
    text = ''.join(char for char in text if unicodedata.category(char) != 'Mn')
    text = text.replace('đ', 'd')
    return re.sub(r'[^a-z0-9]+', ' ', text).strip()


def header_match_score(header: object, field: str) -> int:
    """Return a conservative deterministic score for one header/field pair."""
    normalized_header = normalize_column_name(header)
    if not normalized_header:
        return 0

    header_tokens = set(normalized_header.split())
    best_score = 0
    for alias in COLUMN_ALIASES.get(field, ()):
        normalized_alias = normalize_column_name(alias)
        if not normalized_alias:
            continue
        if normalized_header == normalized_alias:
            best_score = max(best_score, 100)
            continue
        alias_tokens = set(normalized_alias.split())
        # Multi-word aliases such as "ngay giao dich" are safe when all
        # meaning-bearing tokens occur in a longer marketplace header.
        if len(alias_tokens) > 1 and alias_tokens.issubset(header_tokens):
            best_score = max(best_score, 90)
        # A long, unambiguous token such as "barcode" or "timestamp" can be
        # contained in labels like "Mã barcode của sản phẩm".
        elif len(normalized_alias) >= 5 and normalized_alias in normalized_header:
            best_score = max(best_score, 82)
    return best_score


def ranked_header_candidates(headers: Iterable[object], field: str) -> list[tuple[int, int]]:
    """Return ``(index, score)`` candidates ordered by confidence then index."""
    candidates = [
        (index, header_match_score(header, field))
        for index, header in enumerate(headers)
    ]
    return sorted(
        ((index, score) for index, score in candidates if score >= 82),
        key=lambda candidate: (-candidate[1], candidate[0]),
    )


def unique_header_index(headers: list[object], field: str) -> Optional[int]:
    """Return the single best candidate, or ``None`` if it needs review."""
    candidates = ranked_header_candidates(headers, field)
    if not candidates:
        return None
    best_index, best_score = candidates[0]
    # Two equally-good headers (e.g. ``Mã hàng`` and ``Mã sản phẩm``) must be
    # confirmed by the merchant; first-column-wins is unsafe.
    if len(candidates) > 1 and candidates[1][1] == best_score:
        return None
    return best_index
