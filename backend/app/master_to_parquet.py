"""Excel -> Parquet conversion for one Master File Report.

One output row per source row (like Cashflow, not unpivoted like Combo).
Unlike Cashflow/Combo's simpler "first substring-or-exact match in header
order wins" detector, this needs real exact-match-priority scoring (same
shape as app.mapping.detect_mapping) because "SKU" is a literal substring of
"SKU phân loại" — relying on header order to disambiguate would be fragile.
"""
from __future__ import annotations

import io

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .excel_to_parquet import read_excel_rows
from .mapping import normalize_header, score_headers
from .parsing import to_number

MASTER_KEYWORDS = {
    "sku": ["sku"],
    # A separate variant-level column, present alongside "sku" (parent) in
    # some real files — see skuVariant's use in master_excel_to_parquet's
    # docstring and query_engine._master_join's mf_variant tier.
    "skuVariant": ["sku phan loai"],
    "warehouseType": ["phan loai kho onl", "phan loai kho"],
    "itemGroup": ["muc"],
    "productType": ["phan loai sp"],
    "unitCost": ["gia von"],
}


class MasterMappingError(ValueError):
    """Raised when the uploaded file is missing the SKU column."""


def detect_master_mapping(headers: list[str]) -> dict[str, str]:
    return score_headers(headers, MASTER_KEYWORDS)


_MAX_HEADER_SCAN_ROWS = 10


def _find_header_row(file_like, sheet_name) -> int | None:
    """Scans the first _MAX_HEADER_SCAN_ROWS rows for one containing an
    exact normalized match for "SKU" — same banner-row fallback as
    cashflow_to_parquet._find_header_row, for the same reason. Seen on a
    real internal Master File ("THEO DÕI PHÂN LOẠI HÀNG BB"), 2026-12-02:
    its "Masterfile" sheet has 3 blank rows before the real header on row
    4, so the default header=0 read never finds "SKU" at all — this file
    was never actually convertible, independent of (and discovered after)
    the 2026-11-30 variant-vs-parent join fix, which only addressed the
    join logic once a file DOES convert.
    """
    if hasattr(file_like, "seek"):
        file_like.seek(0)
    preview = pd.read_excel(
        file_like, sheet_name=sheet_name, header=None, nrows=_MAX_HEADER_SCAN_ROWS,
        keep_default_na=False, dtype=object, engine="openpyxl",
    )
    sku_words = set(MASTER_KEYWORDS["sku"])
    for i, row in preview.iterrows():
        normalized = {normalize_header(v) for v in row}
        if normalized & sku_words:
            return i
    return None


def master_excel_to_parquet(file_like, sheet_name=0) -> tuple[bytes, int, dict]:
    """Returns (parquet_bytes, row_count, resolved_mapping).

    Each output row is {"sku": ..., "skuVariant": ..., "muc": ...,
    "phanLoaiSp": ..., "phanLoaiKho": ..., "giaVon": ...} — "sku" is the
    parent SKU (this is Master File's own "SKU" column, already the
    parent-level code — not "SKU phân loại"). "skuVariant" is "" whenever
    the file has no separate "SKU phân loại" column — confirmed with the
    user 2026-12-02 this matters even when "sku" IS the parent-shared-
    across-variants convention: a real file ("Mẫu Master File") had the
    SAME parent ("TK01") with a DIFFERENT Giá vốn for 3 of its 28
    variants, which parent-only matching can't represent at all (it only
    ever sees one Giá vốn per parent, picked arbitrarily when they
    differ) — query_engine._master_join joins on this column first, ahead
    of the "sku"-based fallbacks, whenever it's present. Rows with a
    blank SKU are skipped.
    """
    raw_rows, headers = read_excel_rows(file_like, sheet_name=sheet_name)
    mapping = detect_master_mapping(headers)

    if "sku" not in mapping:
        # Retry assuming decorative/blank rows precede the real header —
        # see _find_header_row's docstring for the real file this was
        # seen on.
        header_row = _find_header_row(file_like, sheet_name)
        if header_row is not None:
            if hasattr(file_like, "seek"):
                file_like.seek(0)
            raw_rows, headers = read_excel_rows(file_like, sheet_name=sheet_name, header_row=header_row)
            mapping = detect_master_mapping(headers)

    if "sku" not in mapping:
        raise MasterMappingError("Không tìm thấy cột SKU trong file.")

    sku_col = mapping["sku"]
    sku_variant_col = mapping.get("skuVariant")
    warehouse_col = mapping.get("warehouseType")
    item_group_col = mapping.get("itemGroup")
    product_type_col = mapping.get("productType")
    unit_cost_col = mapping.get("unitCost")

    rows = []
    for row in raw_rows:
        sku = str(row.get(sku_col, "") or "").strip()
        if not sku:
            continue
        rows.append({
            "sku": sku,
            "skuVariant": str(row.get(sku_variant_col, "") or "").strip() if sku_variant_col else "",
            "muc": str(row.get(item_group_col, "") or "").strip() if item_group_col else "",
            "phanLoaiSp": str(row.get(product_type_col, "") or "").strip() if product_type_col else "",
            "phanLoaiKho": str(row.get(warehouse_col, "") or "").strip() if warehouse_col else "",
            "giaVon": to_number(row.get(unit_cost_col)) if unit_cost_col else 0.0,
        })

    if not rows:
        raise MasterMappingError("Không có dòng dữ liệu hợp lệ nào (không đọc được SKU ở bất kỳ dòng nào).")

    table = pa.Table.from_pylist(rows)
    buf = io.BytesIO()
    pq.write_table(table, buf)
    return buf.getvalue(), len(rows), mapping
