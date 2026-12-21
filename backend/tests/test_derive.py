"""Regression tests for app.derive, covering all 6 status branches in
priority order. Values mirror the synthetic 6-row test dataset used to
verify the JS deriveOrderStatus() during Phase 1 development (see the
KPI sums: Doanh số 940.000, GMV 360.000, hủy chưa XK 150.000, hủy sau XK
200.000, hoàn 230.000 — 150.000 + 200.000 + 230.000 + 360.000 = 940.000).
"""
from datetime import date, datetime

from app.derive import (
    compute_discount,
    compute_piship_fee,
    compute_platform_fee,
    compute_voucher,
    derive_order_status,
    derive_row_fields,
)

MAPPING = {
    "quantity": "Số lượng",
    "originalPrice": "Giá gốc",
    "returnedQty": "Số lượng sản phẩm được hoàn trả",
    "status": "Trạng Thái Đơn Hàng",
    "cancelReason": "Lý do hủy",
    "skuVariant": "SKU phân loại hàng",
}


def row(sl, gia, hoan_tra, trang_thai, ly_do=""):
    return {
        "Số lượng": sl,
        "Giá gốc": gia,
        "Số lượng sản phẩm được hoàn trả": hoan_tra,
        "Trạng Thái Đơn Hàng": trang_thai,
        "Lý do hủy": ly_do,
        "SKU phân loại hàng": "A100-1",
    }


def test_huy_sau_xk_priority_over_everything_else():
    assert derive_order_status("Đã hủy", "Giao hàng thất bại", 2, 0) == "Hủy sau XK"


def test_huy_chua_xk_other_cancel_reason():
    assert derive_order_status("Đã hủy", "Người mua đổi ý", 3, 0) == "Hủy chưa XK"


def test_hoan_hang_full_return_beats_completed_status():
    # so_luong_thuc == 0 must win even though the raw status says Hoàn thành.
    assert derive_order_status("Hoàn thành", "", 0, 4) == "Hoàn hàng"


def test_hoan_1_phan_partial_return():
    assert derive_order_status("Hoàn thành", "", 3, 2) == "Hoàn 1 phần"


def test_hoan_thanh_no_return():
    assert derive_order_status("Hoàn thành", "", 1, 0) == "Hoàn thành"


def test_dang_giao_fallback():
    assert derive_order_status("Đang giao hàng", "", 2, 0) == "Đang giao"


def test_tiktok_status_and_cancel_reason_phrasing():
    # TikTok Shop's Vietnamese status/reason values differ slightly from
    # Shopee's for the same two states — confirmed against a real TikTok
    # order export (2026-08-26): "Đã hoàn tất" instead of "Hoàn thành",
    # and "Giao gói hàng thất bại" instead of "Giao hàng thất bại".
    assert derive_order_status("Đã hoàn tất", "", 1, 0) == "Hoàn thành"
    assert derive_order_status("Đã hủy", "Giao gói hàng thất bại", 2, 0) == "Hủy sau XK"
    # Still correctly falls through to Hoàn hàng/Hoàn 1 phần by quantity,
    # same as Shopee — TikTok's "Đã hoàn tất" doesn't override a real return.
    assert derive_order_status("Đã hoàn tất", "", 0, 4) == "Hoàn hàng"
    assert derive_order_status("Đã hoàn tất", "", 3, 2) == "Hoàn 1 phần"


def test_tiktok_shipped_status_not_misread_as_cancelled():
    # Real bug found 2026-11-09 against a real TikTok "Tất cả đơn hàng"
    # export: "huy" detection used a bare substring check, and "huy" is
    # also a substring of "chuyển" ("van chuyen" with diacritics stripped
    # contains "...c-huy-en...") — so TikTok's own "Đã vận chuyển"/"Cần
    # vận chuyển" (shipped/needs-shipping — ordinary, non-cancelled
    # statuses) were wrongly classified as "Hủy chưa XK", zeroing GMV for
    # the vast majority of a real file's orders (1082 of 1389 rows).
    assert derive_order_status("Đã vận chuyển", "", 1, 0) == "Đang giao"
    assert derive_order_status("Cần vận chuyển", "", 1, 0) == "Đang giao"
    # Genuine cancellations (a real standalone "huy" word) must still work.
    assert derive_order_status("Đã hủy", "", 1, 0) == "Hủy chưa XK"
    assert derive_order_status("Đã hủy", "Giao hàng thất bại", 2, 0) == "Hủy sau XK"


def test_six_row_kpi_reconciliation():
    rows = [
        row(2, 100000, 0, "Đã hủy", "Giao hàng thất bại"),   # Hủy sau XK: 200.000
        row(3, 50000, 0, "Đã hủy", "Người mua đổi ý"),        # Hủy chưa XK: 150.000
        row(4, 20000, 4, "Hoàn thành"),                        # Hoàn hàng: 80.000
        row(5, 30000, 2, "Hoàn thành"),                        # Hoàn 1 phần: 150.000
        row(1, 200000, 0, "Hoàn thành"),                       # Hoàn thành: 200.000
        row(2, 80000, 0, "Đang giao hàng"),                    # Đang giao: 160.000
    ]
    derived = [derive_row_fields(r, MAPPING) for r in rows]

    by_status = {}
    for d in derived:
        by_status.setdefault(d["trangThai"], 0)
        by_status[d["trangThai"]] += d["doanhSo"]

    total = sum(d["doanhSo"] for d in derived)
    assert total == 940000
    assert by_status["Hủy sau XK"] == 200000
    assert by_status["Hủy chưa XK"] == 150000
    assert by_status["Hoàn hàng"] == 80000
    assert by_status["Hoàn 1 phần"] == 150000
    gmv = by_status.get("Hoàn thành", 0) + by_status.get("Đang giao", 0)
    assert gmv == 360000
    hoan = by_status.get("Hoàn hàng", 0) + by_status.get("Hoàn 1 phần", 0)
    huy_chua_xk = by_status.get("Hủy chưa XK", 0)
    huy_sau_xk = by_status.get("Hủy sau XK", 0)
    assert gmv + huy_chua_xk + huy_sau_xk + hoan == total


def test_hoan_hang_requires_a_real_zero_not_an_unmapped_quantity():
    # Regression: so_luong_thuc == 0 used to trigger "Hoàn hàng" even when
    # it's 0 only because "Số lượng" wasn't mapped at all (quantity
    # defaults to 0 for every row) — misclassifying an entire report as
    # fully-returned and zeroing GMV report-wide. A genuine full return
    # (quantity_known=True) still correctly wins over "Hoàn thành".
    assert derive_order_status("Hoàn thành", "", 0, 0, quantity_known=False) == "Hoàn thành"
    assert derive_order_status("Đang giao hàng", "", 0, 0, quantity_known=False) == "Đang giao"
    assert derive_order_status("Hoàn thành", "", 0, 4, quantity_known=True) == "Hoàn hàng"


def test_derive_row_fields_unmapped_quantity_does_not_force_full_return():
    mapping_no_quantity = {k: v for k, v in MAPPING.items() if k != "quantity"}
    row_no_quantity = {
        "Giá gốc": 100000,
        "Số lượng sản phẩm được hoàn trả": 0,
        "Trạng Thái Đơn Hàng": "Hoàn thành",
        "Lý do hủy": "",
        "SKU phân loại hàng": "A100-1",
    }
    fields = derive_row_fields(row_no_quantity, mapping_no_quantity)
    assert fields["trangThai"] == "Hoàn thành"


def test_sku_parent_strips_variant_suffix():
    fields = derive_row_fields(row(1, 1000, 0, "Hoàn thành"), MAPPING)
    assert fields["skuVariant"] == "A100-1"
    assert fields["sku"] == "A100"


TIKTOK_MAPPING = {**MAPPING, "cancelOrReturnType": "Cancelation/Return Type"}


def test_cancel_type_zeroes_out_hoan_amount_for_cancelled_tiktok_rows():
    # Real bug found 2026-12-07 against a real TikTok "Tất cả đơn hàng"
    # export: EVERY "Đã hủy" row (1024/1024, including "Hủy sau XK" ones)
    # had "Sku Quantity of return" pre-filled to the row's full quantity,
    # with "Cancelation/Return Type" = "Cancel" — TikTok always echoes a
    # cancelled order's quantity there, it isn't a real return. Doanh số
    # hoàn used to double-count these rows' full doanhSo a second time on
    # top of Hủy chưa XK/Hủy sau XK (confirmed against real tháng 11/2026
    # Tổng quan data: TikTok's "hoan" was too high by exactly its own Hủy
    # chưa XK + Hủy sau XK total).
    r = {
        "Số lượng": 2, "Giá gốc": 100000,
        "Số lượng sản phẩm được hoàn trả": 2,  # TikTok: full qty, not a real return
        "Trạng Thái Đơn Hàng": "Đã hủy", "Lý do hủy": "Giao gói hàng thất bại",
        "SKU phân loại hàng": "A100-1", "Cancelation/Return Type": "Cancel",
    }
    fields = derive_row_fields(r, TIKTOK_MAPPING)
    assert fields["trangThai"] == "Hủy sau XK"  # cancellation itself still recognized
    assert fields["hoanAmount"] == 0


def test_cancel_type_return_refund_still_counts_hoan_amount():
    # "Return/Refund" (a genuine return, not a cancellation) must keep
    # counting normally — the override above is specific to "Cancel".
    r = {
        "Số lượng": 5, "Giá gốc": 30000,
        "Số lượng sản phẩm được hoàn trả": 2,
        "Trạng Thái Đơn Hàng": "Hoàn thành", "Lý do hủy": "",
        "SKU phân loại hàng": "D400-3", "Cancelation/Return Type": "Return/Refund",
    }
    fields = derive_row_fields(r, TIKTOK_MAPPING)
    assert fields["trangThai"] == "Hoàn 1 phần"
    assert fields["hoanAmount"] == 60000  # 30000 * 2, unaffected


def test_cancel_type_column_absent_keeps_old_behavior_eg_shopee():
    # No "cancelOrReturnType" mapped at all (Shopee, and every Report
    # converted before this field existed) — hoanAmount keeps counting
    # regardless of trạng thái, same as test_summary_hoan_counts_returned_
    # qty_regardless_of_final_status in test_query_engine.py.
    r = row(2, 100000, 1, "Đã hủy", "Giao hàng thất bại")
    fields = derive_row_fields(r, MAPPING)
    assert fields["trangThai"] == "Hủy sau XK"
    assert fields["hoanAmount"] == 100000


def test_compute_discount_scales_by_actual_quantity():
    # Người bán trợ giá 10.000 / Số lượng 4 = 2.500/đơn vị; 1 đơn vị bị hoàn
    # nên Số lượng thực chỉ còn 3 -> Giảm giá trên dashboard = 2.500 x 3.
    assert compute_discount(seller_subsidy=10000, quantity=4, so_luong_thuc=3) == 7500


def test_compute_discount_zero_quantity_is_safe():
    assert compute_discount(seller_subsidy=10000, quantity=0, so_luong_thuc=0) == 0


def test_compute_voucher_single_line_order_full_ratio():
    # Đơn chỉ có 1 dòng sản phẩm -> tỉ lệ = 100%.
    assert compute_voucher(shop_voucher=20000, voucher_ratio=1.0) == 20000


def test_compute_voucher_prorated_across_multi_line_order():
    # Dòng này chiếm 30% tỉ trọng (đã tính theo Số lượng thực) của đơn.
    voucher = compute_voucher(shop_voucher=20000, voucher_ratio=0.3)
    assert voucher == 6000


def test_compute_voucher_zero_ratio_is_safe():
    assert compute_voucher(shop_voucher=20000, voucher_ratio=0.0) == 0


def test_compute_platform_fee_prorated_by_order_paid_ratio():
    # (Phí cố định + Phí dịch vụ + Phí xử lý giao dịch) x tỉ lệ của đơn.
    fee = compute_platform_fee(fixed_fee=1000, service_fee=2000, transaction_fee=500, order_paid_ratio=0.4)
    assert fee == 3500 * 0.4


def test_compute_platform_fee_not_scaled_by_returns():
    # Phí sàn không giảm theo Số lượng thực dù đơn có hoàn hàng — hàm này
    # không nhận quantity/so_luong_thuc ở tất cả, nên không thể bị ảnh hưởng.
    fee_full_order = compute_platform_fee(1000, 2000, 500, order_paid_ratio=1.0)
    assert fee_full_order == 3500


def test_compute_piship_fee_full_ratio_gets_full_amount():
    assert compute_piship_fee(order_paid_ratio=1.0) == 1620


def test_compute_piship_fee_prorated_by_order_paid_ratio():
    # Confirmed with the user 2026-09-11: prorated across an order's lines
    # the same way Phí sàn/Phí AFF/Thuế/Tổng tiền đã thanh toán already
    # are (not "flat amount on just the first line") — so "Còn lại" nets
    # to 0 on each row directly, without needing several rows added
    # together first.
    assert compute_piship_fee(order_paid_ratio=0.4) == 1620 * 0.4
    assert compute_piship_fee(order_paid_ratio=0.6) == 1620 * 0.6


def test_compute_piship_fee_zero_ratio_gets_zero():
    assert compute_piship_fee(order_paid_ratio=0.0) == 0


# Confirmed with the user 2026-09-03: Shopee raised Piship from 1.620 to
# 2.700 starting exactly 23/05/2026, compared against the order's own date.
def test_compute_piship_fee_uses_old_rate_before_change_date():
    assert compute_piship_fee(1.0, datetime(2026, 5, 22)) == 1620


def test_compute_piship_fee_uses_new_rate_on_change_date():
    assert compute_piship_fee(1.0, datetime(2026, 5, 23)) == 2700


def test_compute_piship_fee_uses_new_rate_after_change_date():
    assert compute_piship_fee(1.0, datetime(2026, 9, 3)) == 2700


def test_compute_piship_fee_defaults_to_old_rate_when_date_unknown():
    # No date column mapped/parseable — don't silently assume the newer
    # rate, matching quantity_known/status_known's caution elsewhere.
    assert compute_piship_fee(1.0, None) == 1620
    assert compute_piship_fee(1.0) == 1620


def test_compute_piship_fee_accepts_plain_date_not_just_datetime():
    assert compute_piship_fee(1.0, date(2026, 5, 23)) == 2700
