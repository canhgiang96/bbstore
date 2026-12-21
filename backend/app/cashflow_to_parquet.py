"""Excel -> Parquet conversion for one Cashflow (Dòng tiền) Report.

Supplies per-order Phí AFF (both channels) and Phí sàn (TikTok only —
Shopee's Phí sàn is computed from the Orders file itself, see
excel_to_parquet.py) for the Dashboard's query-time join. Shopee's file has
one already-combined "Phí hoa hồng Tiếp thị liên kết" column; TikTok's
"income" export instead has separate affiliate-commission and
platform-fee-decomposition columns that need to be summed/subtracted (see
CASHFLOW_KEYWORDS and the formulas below — confirmed with the user against
a real TikTok income export, 2026-08-26/27):
    Phí AFF      = Hoa hồng liên kết + Hoa hồng liên kết Quảng cáo cửa hàng
    Phí sàn      = Tổng phí - Hoa hồng liên kết - Hoa hồng liên kết Quảng
                   cáo cửa hàng - Thuế GTGT do TikTok Shop khấu trừ -
                   Thuế TNCN do TikTok Shop khấu trừ
Both channels store these as negative amounts; the Dashboard wants them
positive, same as Shopee's phiAff always has.

Also supplies "Thuế" (informational only, confirmed with the user
2026-09-08 to NOT be subtracted anywhere — it does not reduce NMV/Lợi
nhuận gộp like Phí sàn/Piship/Phí AFF do):
    Thuế = Thuế GTGT + Thuế TNCN
computed whenever the file has those columns, regardless of channel —
Shopee's plain-named columns and TikTok's "... do TikTok Shop khấu trừ"
columns both resolve to the same vatWithheld/pitWithheld mapping keys.

Also passes through the real per-order settlement amount as-is (already
positive in the source file, unlike phiAff/thue) — Shopee's "Tổng tiền đã
thanh toán", or TikTok's "Tổng số tiền quyết toán" (confirmed with the
user 2026-12-02 against a real TikTok file, order 587439164523710462:
NMV - Thuế = 245808 - 5328 = 240480, exactly equal to that order's "Tổng
số tiền quyết toán") — used alongside "Thuế" and the Điều chỉnh doanh thu
file's "Số tiền điều chỉnh" for the "Số tiền đã thu"/"Còn lại"
reconciliation KPIs (see query_engine.py, confirmed with the user
2026-09-09). Both map to the same "totalPaidAmount" key; only one of the
two column names exists in any given file, so there's no ambiguity about
which applies.

TikTok's cashflow export also has non-"Đơn hàng" rows. "GMV thanh toán cho
Quảng cáo TikTok" (store-level ad spend) stays excluded — not attributable
to any order (confirmed its own "ID đơn hàng liên quan" is a placeholder,
"/\t", on every real row). This row's own "Tổng số tiền quyết toán" is a
real cash deduction (confirmed with the user 2026-12-21 against a real
November file, 7 rows totaling -208,265,828đ) but is deliberately excluded
from "tongTienDaThanhToan"/"Số tiền đã thu"/"Còn lại" too, not just from
Phí sàn/Phí AFF — the user confirmed this spend is purely a cashflow item,
unrelated to doanh thu, so it must not reduce that revenue-reconciliation
KPI; it's also intentionally never surfaced anywhere on the Dashboard.
"Khoản bồi hoàn của nền tảng" (platform
compensation, e.g. TikTok's lost-package guarantee program) IS real
settlement money for a specific order, just keyed by a separate "ID đơn
hàng liên quan" column instead of the row's own "ID đơn hàng/điều chỉnh"
(a compensation-transaction id, not an order id) — confirmed with the
user 2026-12-02 (see _CASHFLOW_COMPENSATION_TRANSACTION_TYPE below) and
included via that column.

For a fully-refunded TikTok order (its rows' "Tổng doanh thu" nets to 0),
the affiliate-commission columns are treated as 0 in both formulas above —
see _REVENUE_EPSILON's comment for why. Thuế/vatWithheld/pitWithheld are
NOT zeroed by that same rule — the user only confirmed it for Phí AFF.

This is intentionally a small, separate module rather than reusing
app.mapping's FIELDS/detect_mapping() — that machinery is Orders-specific
(it requires a "date" column, which Cashflow doesn't need at all here).
"""
from __future__ import annotations

import io

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .excel_to_parquet import read_excel_rows
from .mapping import normalize_header, score_headers
from .parsing import to_number

CASHFLOW_KEYWORDS = {
    "orderId": ["ma don hang", "id don hang dieu chinh"],
    "transactionType": ["loai giao dich"],
    "phiAff": ["phi hoa hong tiep thi lien ket"],
    "affiliateCommission": ["hoa hong lien ket"],
    "affiliateAdsCommission": ["hoa hong lien ket quang cao cua hang"],
    "totalFee": ["tong phi"],
    # The longer TikTok-only phrase is listed first but both variants map to
    # the same field — score_headers' exact-match-priority scoring picks
    # whichever one is actually an exact normalized match for a given file's
    # header (Shopee's plain "Thuế GTGT"/"Thuế TNCN" vs TikTok's "... do
    # TikTok Shop khấu trừ"), so there's no risk of the short Shopee keyword
    # accidentally winning over the longer TikTok header or vice versa.
    "vatWithheld": ["thue gtgt do tiktok shop khau tru", "thue gtgt"],
    "pitWithheld": ["thue tncn do tiktok shop khau tru", "thue tncn"],
    "totalRevenue": ["tong doanh thu"],
    # Shopee's "Tổng tiền đã thanh toán" and TikTok's "Tổng số tiền quyết
    # toán" both map to the same field — neither file has the other's
    # column, so there's no exact-match-priority ambiguity to resolve here
    # the way vatWithheld/pitWithheld above need it.
    "totalPaidAmount": ["tong tien da thanh toan", "tong so tien quyet toan"],
    # TikTok-only — a "Khoản bồi hoàn của nền tảng" (platform compensation)
    # row's own orderId column is a compensation-transaction id, never a
    # real order id; the real order it's FOR is given here instead. See
    # _CASHFLOW_COMPENSATION_TRANSACTION_TYPE below.
    "relatedOrderId": ["id don hang lien quan"],
}

# On a full return, TikTok's own settlement rows for an order net "Tổng
# doanh thu" to 0 (a positive charge row followed by its negative reversal)
# — but the affiliate-commission columns don't always get a matching
# reversal row, so summing them as-is leaves a nonzero Phí AFF for an order
# that earned nothing. Confirmed with the user (2026-08-27, real order
# 582572544565151151: charge row had Hoa hồng liên kết -26294, its return
# row had 0, net doanh thu 0): when an order's rows net to 0 revenue, its
# affiliate-commission columns are treated as 0 too — the money doesn't
# disappear, it just stops being categorized as Phí AFF and stays inside
# Phí sàn (Tổng phí) instead, since total fee is unaffected by this rule.
_REVENUE_EPSILON = 0.5

# TikTok's "income" export also has non-"Đơn hàng" rows:
# - "Khoản bồi hoàn của nền tảng" (platform compensation, e.g. TikTok's lost-
#   package guarantee program) IS real settlement money for a specific
#   order — confirmed with the user 2026-12-02 against 4 real rows (one,
#   984870, exactly offsetting that order's fully-reversed Tổng doanh thu)
#   — so these are included too, keyed by "relatedOrderId" instead of the
#   row's own orderId column (see cashflow_excel_to_parquet below).
# - "GMV thanh toán cho Quảng cáo TikTok" (store-level ad spend) stays
#   excluded — confirmed not attributable to any order (its own
#   "ID đơn hàng liên quan" is a placeholder, "/\t", on every real row), and
#   also deliberately excluded from "Tổng tiền đã thanh toán" (confirmed
#   with the user 2026-12-21 — see module docstring).
_CASHFLOW_ORDER_TRANSACTION_TYPE = "Đơn hàng"
_CASHFLOW_COMPENSATION_TRANSACTION_TYPE = "Khoản bồi hoàn của nền tảng"
_CASHFLOW_AD_SPEND_TRANSACTION_TYPE = "GMV thanh toán cho Quảng cáo TikTok"


class CashflowMappingError(ValueError):
    """Raised when the uploaded file is missing the order id or every Phí AFF/Phí sàn source column."""


_MAX_HEADER_SCAN_ROWS = 10


def _find_header_row(file_like, sheet_name) -> int | None:
    """Scans the first _MAX_HEADER_SCAN_ROWS rows for one containing an
    exact normalized match for "Mã đơn hàng" — used when row 1 isn't the
    real header. Seen on a real Shopee "Doanh thu" export 2026-09-07: row 1
    is a decorative merged-cell category banner ("Thông tin đơn hàng" /
    "Chi tiết doanh thu"), row 2 is mostly blank, and the actual column
    names (including "Mã đơn hàng") only start on row 3.
    """
    if hasattr(file_like, "seek"):
        file_like.seek(0)
    preview = pd.read_excel(
        file_like, sheet_name=sheet_name, header=None, nrows=_MAX_HEADER_SCAN_ROWS,
        keep_default_na=False, dtype=object, engine="openpyxl",
    )
    order_id_words = set(CASHFLOW_KEYWORDS["orderId"])
    for i, row in preview.iterrows():
        normalized = {normalize_header(v) for v in row}
        if normalized & order_id_words:
            return i
    return None


def detect_cashflow_mapping(headers: list[str]) -> dict[str, str]:
    # score_headers (not the simpler first_match_mapping used by
    # Combo/Master File) because "Hoa hồng liên kết" is a substring of
    # several other TikTok columns ("...Quảng cáo cửa hàng",
    # "...trước thuế TNCN") — needs real exact-match-priority scoring to
    # disambiguate, the same class of collision Master File's "SKU" vs
    # "SKU phân loại" already solves.
    return score_headers(headers, CASHFLOW_KEYWORDS)


def cashflow_excel_to_parquet(file_like, sheet_name=0) -> tuple[bytes, int, dict]:
    """Returns (parquet_bytes, row_count, resolved_mapping).

    Each output row is {"orderId": ..., "phiAff": ..., "platformFee": ...,
    "thue": ..., "tongTienDaThanhToan": ...} — "platformFee" is 0 for a
    Shopee-style file (its Phí sàn already comes from the Orders file) and
    only nonzero when the TikTok-style component columns were detected
    instead of Shopee's single combined column. "thue" is 0 whenever the
    file has neither a vatWithheld nor pitWithheld column.
    "tongTienDaThanhToan" is 0 whenever the file has neither a "Tổng tiền
    đã thanh toán" nor a "Tổng số tiền quyết toán" column. One row per
    source row — the same Mã đơn hàng can legitimately repeat (a real
    TikTok export settles a partial return on a separate later row for the
    same order; _cashflow_agg_join's GROUP BY "orderId" sums these back
    together before the Orders join, so this is already handled, not a
    gap).
    """
    raw_rows, headers = read_excel_rows(file_like, sheet_name=sheet_name)
    mapping = detect_cashflow_mapping(headers)

    if "orderId" not in mapping:
        # Retry assuming a decorative row (or two) precedes the real header
        # — see _find_header_row's docstring for the real export this was
        # seen on.
        header_row = _find_header_row(file_like, sheet_name)
        if header_row is not None:
            if hasattr(file_like, "seek"):
                file_like.seek(0)
            raw_rows, headers = read_excel_rows(file_like, sheet_name=sheet_name, header_row=header_row)
            mapping = detect_cashflow_mapping(headers)

    if "orderId" not in mapping:
        raise CashflowMappingError("Không tìm thấy cột Mã đơn hàng trong file.")
    has_direct_aff = "phiAff" in mapping
    has_tiktok_components = "affiliateCommission" in mapping or "affiliateAdsCommission" in mapping
    if not has_direct_aff and not has_tiktok_components:
        raise CashflowMappingError("Không tìm thấy cột Phí hoa hồng Tiếp thị liên kết trong file.")

    order_col = mapping["orderId"]
    type_col = mapping.get("transactionType")
    revenue_col = mapping.get("totalRevenue")
    vat_col = mapping.get("vatWithheld")
    pit_col = mapping.get("pitWithheld")
    paid_col = mapping.get("totalPaidAmount")
    related_order_col = mapping.get("relatedOrderId")

    included_rows = []
    order_revenue_totals: dict[str, float] = {}
    for row in raw_rows:
        row_type = str(row.get(type_col, "") or "").strip() if type_col else ""
        if row_type in ("", _CASHFLOW_ORDER_TRANSACTION_TYPE):
            order_id = str(row.get(order_col, "") or "").strip()
        elif row_type == _CASHFLOW_COMPENSATION_TRANSACTION_TYPE and related_order_col:
            order_id = str(row.get(related_order_col, "") or "").strip()
        elif row_type == _CASHFLOW_AD_SPEND_TRANSACTION_TYPE:
            continue  # cashflow-only, not revenue — see module docstring
        else:
            continue
        if not order_id:
            continue
        included_rows.append((order_id, row))
        if revenue_col:
            order_revenue_totals[order_id] = order_revenue_totals.get(order_id, 0.0) + to_number(row.get(revenue_col))

    rows = []
    for order_id, row in included_rows:
        vat = to_number(row.get(vat_col)) if vat_col else 0.0
        pit = to_number(row.get(pit_col)) if pit_col else 0.0
        if has_direct_aff:
            phi_aff = -to_number(row.get(mapping["phiAff"]))
            platform_fee = 0.0
        else:
            order_fully_refunded = revenue_col and abs(order_revenue_totals.get(order_id, 1.0)) < _REVENUE_EPSILON
            if order_fully_refunded:
                aff1 = aff2 = 0.0
            else:
                aff1 = to_number(row.get(mapping["affiliateCommission"])) if "affiliateCommission" in mapping else 0.0
                aff2 = to_number(row.get(mapping["affiliateAdsCommission"])) if "affiliateAdsCommission" in mapping else 0.0
            total_fee = to_number(row.get(mapping["totalFee"])) if "totalFee" in mapping else 0.0
            phi_aff = -(aff1 + aff2)
            platform_fee = -(total_fee - aff1 - aff2 - vat - pit)
        thue = -(vat + pit)
        tong_tien_da_thanh_toan = to_number(row.get(paid_col)) if paid_col else 0.0

        rows.append({
            "orderId": order_id, "phiAff": phi_aff, "platformFee": platform_fee,
            "thue": thue, "tongTienDaThanhToan": tong_tien_da_thanh_toan,
        })

    if not rows:
        raise CashflowMappingError("Không có dòng dữ liệu hợp lệ nào (không đọc được Mã đơn hàng ở bất kỳ dòng nào).")

    table = pa.Table.from_pylist(rows)
    buf = io.BytesIO()
    pq.write_table(table, buf)
    return buf.getvalue(), len(rows), mapping
