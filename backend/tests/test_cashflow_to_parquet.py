import io

import pyarrow.parquet as pq
from openpyxl import Workbook

from app.cashflow_to_parquet import CashflowMappingError, cashflow_excel_to_parquet

HEADERS = ["Mã giao dịch", "Mã đơn hàng", "Phí hoa hồng Tiếp thị liên kết", "Ghi chú"]

ROWS = [
    ["T1", "O1", -5000, ""],
    ["T2", "O2", -3200, ""],
]


def make_xlsx_bytes(headers=HEADERS, rows=ROWS):
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def test_cashflow_excel_to_parquet_flips_negative_to_positive():
    parquet_bytes, row_count, mapping = cashflow_excel_to_parquet(make_xlsx_bytes())
    assert row_count == 2
    assert mapping["orderId"] == "Mã đơn hàng"
    assert mapping["phiAff"] == "Phí hoa hồng Tiếp thị liên kết"

    df = pq.read_table(io.BytesIO(parquet_bytes)).to_pandas()
    by_order = df.set_index("orderId")["phiAff"].to_dict()
    assert by_order["O1"] == 5000
    assert by_order["O2"] == 3200


def test_missing_order_id_column_raises():
    headers = ["Mã giao dịch", "Phí hoa hồng Tiếp thị liên kết"]
    rows = [["T1", -1000]]
    try:
        cashflow_excel_to_parquet(make_xlsx_bytes(headers, rows))
        assert False, "expected CashflowMappingError"
    except CashflowMappingError:
        pass


def test_header_row_preceded_by_decorative_banner_rows_is_still_detected():
    # Real Shopee "Doanh thu" export, 2026-09-07 (file T8-6.9.xlsx): row 1
    # is a decorative merged-cell category banner ("Thông tin đơn hàng" /
    # "Chi tiết doanh thu"), row 2 is mostly blank, and the real column
    # names (including "Mã đơn hàng") only start on row 3 — pd.read_excel's
    # default header=0 previously picked up row 1's banner as the header,
    # so "Mã đơn hàng" was never found even though the file has it.
    wb = Workbook()
    ws = wb.active
    ws.append(["Thông tin đơn hàng", None, None, "Chi tiết doanh thu", None])
    ws.append(["", None, None, "Doanh thu đơn hàng", None])
    ws.append(["Mã giao dịch", "Mã đơn hàng", "Ghi chú", "Phí hoa hồng Tiếp thị liên kết", "Khác"])
    ws.append(["T1", "O1", "", -5000, ""])
    ws.append(["T2", "O2", "", -3200, ""])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    parquet_bytes, row_count, mapping = cashflow_excel_to_parquet(buf)

    assert row_count == 2
    assert mapping["orderId"] == "Mã đơn hàng"
    assert mapping["phiAff"] == "Phí hoa hồng Tiếp thị liên kết"
    df = pq.read_table(io.BytesIO(parquet_bytes)).to_pandas()
    by_order = df.set_index("orderId")["phiAff"].to_dict()
    assert by_order["O1"] == 5000
    assert by_order["O2"] == 3200


def test_missing_phi_aff_column_raises():
    headers = ["Mã giao dịch", "Mã đơn hàng"]
    rows = [["T1", "O1"]]
    try:
        cashflow_excel_to_parquet(make_xlsx_bytes(headers, rows))
        assert False, "expected CashflowMappingError"
    except CashflowMappingError:
        pass


def test_blank_order_id_rows_are_skipped():
    headers = HEADERS
    rows = [["T1", "", -1000, ""], ["T2", "O2", -2000, ""]]
    parquet_bytes, row_count, _ = cashflow_excel_to_parquet(make_xlsx_bytes(headers, rows))
    assert row_count == 1
    df = pq.read_table(io.BytesIO(parquet_bytes)).to_pandas()
    assert df["orderId"].tolist() == ["O2"]


def test_shopee_style_file_has_zero_platform_fee():
    # Shopee's Phí sàn comes from the Orders file itself (fixedFee/
    # serviceFee/transactionFee), not from Cashflow — platformFee must
    # stay 0 for a Shopee-shaped Cashflow file.
    parquet_bytes, _, _ = cashflow_excel_to_parquet(make_xlsx_bytes())
    df = pq.read_table(io.BytesIO(parquet_bytes)).to_pandas()
    assert (df["platformFee"] == 0).all()


SHOPEE_TAX_HEADERS = ["Mã giao dịch", "Mã đơn hàng", "Phí hoa hồng Tiếp thị liên kết", "Thuế GTGT", "Thuế TNCN"]

SHOPEE_TAX_ROWS = [
    ["T1", "O1", 0, -3218, -1609],
    ["T2", "O2", -30139, -5814, -2907],
]


def test_shopee_style_file_computes_thue_from_plain_vat_pit_headers():
    # Real Shopee "Doanh thu" export, 2026-09-07/08: plain "Thuế GTGT"/
    # "Thuế TNCN" headers (no "do TikTok Shop khấu trừ" suffix) must still
    # resolve to vatWithheld/pitWithheld via the shorter keyword variants —
    # user confirmed 2026-09-08: Thuế = Thuế GTGT + Thuế TNCN (dương).
    parquet_bytes, row_count, mapping = cashflow_excel_to_parquet(make_xlsx_bytes(SHOPEE_TAX_HEADERS, SHOPEE_TAX_ROWS))
    assert row_count == 2
    assert mapping["vatWithheld"] == "Thuế GTGT"
    assert mapping["pitWithheld"] == "Thuế TNCN"

    df = pq.read_table(io.BytesIO(parquet_bytes)).to_pandas()
    by_order = df.set_index("orderId")
    assert by_order.loc["O1", "thue"] == 3218 + 1609
    assert by_order.loc["O2", "thue"] == 5814 + 2907
    # phiAff/platformFee stay computed exactly as before — thue is purely
    # additive, doesn't change either.
    assert by_order.loc["O1", "phiAff"] == 0
    assert by_order.loc["O2", "phiAff"] == 30139
    assert (df["platformFee"] == 0).all()


SHOPEE_SETTLEMENT_HEADERS = SHOPEE_TAX_HEADERS + ["Tổng tiền đã thanh toán"]

SHOPEE_SETTLEMENT_ROWS = [
    ["T1", "O1", 0, -3218, -1609, 212768],
    ["T2", "O2", -30139, -5814, -2907, 379972],
]


def test_shopee_style_file_passes_through_total_paid_amount_as_is():
    # "Tổng tiền đã thanh toán" is already positive in the real source file
    # (unlike thue/phiAff, which are stored negative and flipped) — user
    # confirmed 2026-09-09 it feeds "Số tiền đã thu"/"Còn lại" alongside
    # thue and the Điều chỉnh doanh thu file's "Số tiền điều chỉnh".
    parquet_bytes, _, mapping = cashflow_excel_to_parquet(
        make_xlsx_bytes(SHOPEE_SETTLEMENT_HEADERS, SHOPEE_SETTLEMENT_ROWS)
    )
    assert mapping["totalPaidAmount"] == "Tổng tiền đã thanh toán"
    df = pq.read_table(io.BytesIO(parquet_bytes)).to_pandas()
    by_order = df.set_index("orderId")
    assert by_order.loc["O1", "tongTienDaThanhToan"] == 212768
    assert by_order.loc["O2", "tongTienDaThanhToan"] == 379972


def test_total_paid_amount_is_zero_when_column_absent():
    # TikTok's "income" export has no such column — must default to 0, not error.
    parquet_bytes, _, mapping = cashflow_excel_to_parquet(make_xlsx_bytes())
    assert "totalPaidAmount" not in mapping
    df = pq.read_table(io.BytesIO(parquet_bytes)).to_pandas()
    assert (df["tongTienDaThanhToan"] == 0).all()


# TikTok's "income" export headers/values (confirmed with the user against
# a real file, 2026-08-26/27) — Phí AFF = Hoa hồng liên kết + Hoa hồng
# liên kết Quảng cáo cửa hàng; Phí sàn = Tổng phí minus those two minus
# the two withheld-tax columns. All stored negative in the source file.
TIKTOK_HEADERS = [
    "ID đơn hàng/điều chỉnh", "Loại giao dịch", "Tổng phí",
    "Hoa hồng liên kết", "Hoa hồng liên kết Quảng cáo cửa hàng",
    "Thuế GTGT do TikTok Shop khấu trừ", "Thuế TNCN do TikTok Shop khấu trừ",
]

TIKTOK_ROWS = [
    # T1: no affiliate involved — Phí sàn = toàn bộ Tổng phí (trừ thuế).
    ["T1", "Đơn hàng", -98793, 0, 0, -3247, -1624],
    # T2: has affiliate commission from both sources.
    ["T2", "Đơn hàng", -78660, -17860, -3637, -3247, -1624],
    # T3: a "Khoản bồi hoàn của nền tảng" row — excluded here specifically
    # because this fixture has no "ID đơn hàng liên quan" column to
    # attribute it to a real order through (see
    # test_tiktok_settlement_column_maps_to_total_paid_amount below for the
    # case where that column IS present, where it's included instead).
    ["T3", "Khoản bồi hoàn của nền tảng", 50000, 0, 0, 0, 0],
]


def make_tiktok_xlsx_bytes():
    return make_xlsx_bytes(TIKTOK_HEADERS, TIKTOK_ROWS)


def test_tiktok_style_file_computes_phi_aff_and_platform_fee():
    parquet_bytes, row_count, mapping = cashflow_excel_to_parquet(make_tiktok_xlsx_bytes())
    assert row_count == 2  # T3 excluded — no "ID đơn hàng liên quan" column in this fixture
    assert mapping["orderId"] == "ID đơn hàng/điều chỉnh"
    assert mapping["affiliateCommission"] == "Hoa hồng liên kết"
    assert mapping["affiliateAdsCommission"] == "Hoa hồng liên kết Quảng cáo cửa hàng"
    assert mapping["totalFee"] == "Tổng phí"

    df = pq.read_table(io.BytesIO(parquet_bytes)).to_pandas()
    by_order = df.set_index("orderId")

    t1 = by_order.loc["T1"]
    assert t1["phiAff"] == 0
    assert t1["platformFee"] == 98793 - 3247 - 1624

    t2 = by_order.loc["T2"]
    assert t2["phiAff"] == 17860 + 3637
    assert t2["platformFee"] == 78660 - 17860 - 3637 - 3247 - 1624

    assert "T3" not in by_order.index

    # thue is independent of, and additive to, platformFee/phiAff above —
    # both T1 and T2 share the same withheld-tax columns in this fixture.
    assert t1["thue"] == 3247 + 1624
    assert t2["thue"] == 3247 + 1624


TIKTOK_REVENUE_HEADERS = TIKTOK_HEADERS + ["Tổng doanh thu"]

TIKTOK_REVENUE_ROWS = [
    # T2: ordinary single-row order with nonzero net revenue — unaffected
    # by the full-refund rule, behaves exactly as before.
    ["T2", "Đơn hàng", -78660, -17860, -3637, -3247, -1624, 100000],
    # T4: a fully-refunded order — an original-charge row plus its return
    # row, whose "Tổng doanh thu" nets to 0. Mirrors a real TikTok order
    # (582572544565151151, confirmed with the user 2026-08-27): the return
    # row's affiliate columns are already 0 (TikTok never reversed them),
    # so summing the charge row's -26294 as-is would leave a nonzero Phí
    # AFF for an order that made no money.
    ["T4", "Đơn hàng", -81883, -26294, 0, -2191, -1096, 219120],
    ["T4", "Đơn hàng", 28889, 0, 0, 2191, 1096, -219120],
]


def test_tiktok_fully_refunded_order_zeroes_affiliate_commission():
    parquet_bytes, row_count, mapping = cashflow_excel_to_parquet(
        make_xlsx_bytes(TIKTOK_REVENUE_HEADERS, TIKTOK_REVENUE_ROWS)
    )
    assert row_count == 3
    assert mapping["totalRevenue"] == "Tổng doanh thu"

    df = pq.read_table(io.BytesIO(parquet_bytes)).to_pandas()

    t2 = df[df["orderId"] == "T2"]
    assert t2["phiAff"].sum() == 17860 + 3637
    assert t2["platformFee"].sum() == 78660 - 17860 - 3637 - 3247 - 1624

    t4 = df[df["orderId"] == "T4"]
    # Affiliate commission is reallocated into platformFee, not lost — the
    # combined total (52994) matches what an unaffected order's formula
    # would give if its Hoa hồng liên kết columns had simply been 0.
    assert t4["phiAff"].sum() == 0
    assert t4["platformFee"].sum() == 52994


TIKTOK_SETTLEMENT_HEADERS = TIKTOK_HEADERS + ["Tổng số tiền quyết toán", "ID đơn hàng liên quan"]

TIKTOK_SETTLEMENT_ROWS = [
    ["T1", "Đơn hàng", -98793, 0, 0, -3247, -1624, 240480, ""],
    ["T2", "Đơn hàng", -78660, -17860, -3637, -3247, -1624, 500000, ""],
    # A "Khoản bồi hoàn của nền tảng" row — its own id ("COMP1") is a
    # compensation-transaction id, not an order id (confirmed with the
    # user 2026-12-02 against 4 real rows, one worth 984870 exactly
    # offsetting that order's fully-reversed Tổng doanh thu); the order
    # this money is actually FOR is "ID đơn hàng liên quan" — here, T1.
    ["COMP1", "Khoản bồi hoàn của nền tảng", 0, 0, 0, 0, 0, 50000, "T1"],
    # A store-level ad-spend transaction row — not tied to any real order
    # (confirmed against a real file: "ID đơn hàng liên quan" is a
    # placeholder, "/\t", on every such row) — must never contribute to
    # any order's "Tổng tiền đã thanh toán", unlike the compensation row
    # above.
    ["T5", "GMV thanh toán cho Quảng cáo TikTok", 0, 0, 0, 0, 0, -34444444, "/\t"],
]


def test_tiktok_settlement_column_maps_to_total_paid_amount():
    # Confirmed with the user 2026-12-02: TikTok's cashflow export has no
    # "Tổng tiền đã thanh toán" column (Shopee-only), but does have "Tổng
    # số tiền quyết toán" — the real per-order settlement amount, verified
    # against a real order to equal NMV - Thuế exactly like Shopee's
    # column does. Both map to the same "totalPaidAmount" field.
    parquet_bytes, row_count, mapping = cashflow_excel_to_parquet(
        make_xlsx_bytes(TIKTOK_SETTLEMENT_HEADERS, TIKTOK_SETTLEMENT_ROWS)
    )
    assert mapping["totalPaidAmount"] == "Tổng số tiền quyết toán"
    assert mapping["relatedOrderId"] == "ID đơn hàng liên quan"
    # T5 (ad spend) stays excluded; COMP1 (platform compensation) is
    # included, attributed to T1 via "ID đơn hàng liên quan" rather than
    # its own orderId column — confirmed with the user 2026-12-02 that
    # this type IS real settlement money for a specific order, unlike ad
    # spend.
    assert row_count == 3

    df = pq.read_table(io.BytesIO(parquet_bytes)).to_pandas()
    by_order = df.groupby("orderId")["tongTienDaThanhToan"].sum()
    assert by_order["T1"] == 240480 + 50000  # T1's own row + COMP1's compensation
    assert by_order["T2"] == 500000
    assert "COMP1" not in by_order.index
    assert "T5" not in by_order.index
