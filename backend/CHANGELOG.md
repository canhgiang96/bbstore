# BBStore Dashboard — Nhật ký thay đổi

Tóm tắt các tính năng và bản sửa lỗi đã triển khai, theo thứ tự thời gian.
Dùng file này để tra cứu nhanh "cái gì đã làm, ở đâu" khi mở lại project
trên VSCode. Chi tiết kiến trúc/schema đầy đủ xem
`/Users/canhgiang/.claude/plans/temporal-rolling-crystal.md`.

Kiến trúc nền tảng: FastAPI + Supabase (Postgres qua PostgREST) + Cloudflare
R2 (lưu file gốc + Parquet) + DuckDB (query engine) + frontend JS thuần.
Mô hình "1 file Excel = 1 Report" — mỗi lần upload tạo ra một Report độc
lập, dữ liệu được join với nhau tại **thời điểm truy vấn** (query-time),
không gộp sẵn lúc upload.

---

## 1. Bố cục KPI & công thức Giá vốn

- Nhóm lại các thẻ KPI: **Doanh thu thuần → Phí sàn → Phí Piship → Phí AFF**
  chung 1 dòng; **NMV → Giá vốn** chung 1 dòng.
- **Giá vốn** chỉ tính trên đơn hàng trạng thái Hoàn thành/Đang giao/Hoàn 1
  phần — không tính trên đơn hủy.
- File chính: `app/query_engine.py` (`GMV_STATUSES_SQL`, các `*_row_expr`
  trong `_build_orders_working`).

## 2. Tab "Dữ liệu chi tiết" (Detail-table)

- Tab con trong Dashboard: bảng dữ liệu chi tiết với group-by, filter, sort,
  chọn cột hiển thị, xuất Excel — tương tự cách làm của Combo/Dòng tiền.
- **Group theo nhiều tầng (phân cấp/cây mở rộng)**: chọn nhiều tiêu chí
  group-by theo thứ tự, mỗi tầng là một cây con có thể mở rộng, tầng cuối
  cùng hiển thị dữ liệu chi tiết. Cột mới: **GMV, NMV, Lợi nhuận gộp** (tính
  theo đúng công thức KPI, để SUM theo group luôn khớp với thẻ KPI).
- File chính: `app/query_engine.py` (`run_grouped_rows_query`,
  `_grouped_agg_sql`, `GROUP_BY_COLUMNS`), `frontend/js/app.js`
  (`dash.expandedGroups`, `dash.pathFiltersByKey`, `renderGroupByPicker`).
- Bug đã sửa: `initTabs()` bắt nhầm nút của tab con (`data-subtab`) do
  selector không giới hạn phạm vi — làm sập toàn bộ menu tab chính. Đã sửa
  bằng cách giới hạn `querySelectorAll` trong `#mainTabs`.

## 3. Bộ lọc multi-select + loại trừ Piship

- Các bộ lọc Trạng thái/Phân loại kho/Phân loại mục/Phân loại sản phẩm/Kênh
  bán hàng chuyển từ chọn 1 giá trị sang **chọn nhiều giá trị** (multi-select
  checkbox, gửi API dạng `?status=A&status=B`).
- **Phí Piship không tính trên đơn "Hủy chưa XK"** (trước đây tính trên mọi
  đơn trừ dòng phụ trong 1 đơn).
- File chính: `app/query_engine.py` (`_in_clause`, `_where_clause`,
  `piship_row_expr`).

## 4. Tối ưu Dashboard cho điện thoại/iPad

- Sửa layout topbar/filter bar bị vỡ trên màn hình nhỏ — responsive cho
  mobile và tablet.
- File chính: `frontend/css/style.css`, `frontend/index.html`.

## 5. Bộ lọc thời gian dạng preset (kiểu Shopee/Lazada)

- Thay 2 ô "Từ ngày"/"Đến ngày" bằng 1 popover thời gian với các lựa chọn
  nhanh: Hôm nay, Hôm qua, 7/30 ngày trước, Tháng này/trước, Quý này/trước,
  Năm nay/trước, và **Tùy chọn** (chọn theo ngày/tháng/quý/năm cụ thể).
- File chính: `frontend/js/app.js` (`computePresetRange`,
  `computeMonthRange/QuarterRange/YearRange`, `wireTimeFilter`),
  `frontend/index.html` (`#timeFilterPicker`).

## 6. Kênh bán hàng (Sales Channels)

- Tab quản lý riêng "Kênh bán hàng" (CRUD: thêm/sửa/xóa tên kênh — Shopee,
  Lazada, TikTok Shop...).
- File Đơn hàng và Dòng tiền: gán Kênh bán hàng cho từng Report sau khi
  upload (`PATCH /api/reports/{id}/channel`,
  `PATCH /api/cashflow-reports/{id}/channel`).
- Dashboard: thêm cột **Kênh bán hàng** vào bảng chi tiết, thêm vào group-by,
  thêm bộ lọc multi-select theo kênh.
- Kỹ thuật: DuckDB `UNION ALL BY NAME` gắn nhãn kênh cho từng Report ngay
  tại thời điểm truy vấn (không sửa dữ liệu gốc trong Parquet).
- File chính: `app/routers/sales_channels.py` (mới),
  `app/query_engine.py` (`_channel_tagged_source_sql`).

## 7. Điều chỉnh doanh thu → chuyển lên server

- Trước đây "Điều chỉnh doanh thu" chỉ lưu ở trình duyệt (IndexedDB), không
  liên kết với Dashboard. Đã chuyển thành Report trên server giống Combo/
  Dòng tiền/Master File: upload → xử lý nền → lưu Parquet trên R2, có thêm
  xem danh sách dòng dữ liệu đã upload (read-only) và gán Kênh bán hàng.
- **Lưu ý đã báo trước đó**: dữ liệu cũ lưu trong trình duyệt (IndexedDB)
  không tự chuyển sang — cần upload lại qua tab mới.
- File chính: `app/adjustments_to_parquet.py` (mới),
  `app/routers/adjustments_reports.py` (mới). Đã xóa `frontend/js/db.js`
  (không còn dùng IndexedDB).

## 8. Tối ưu tốc độ upload & tải Dashboard

Chia làm 2 đợt vì đợt đầu chưa giải quyết đúng gốc vấn đề:

**Đợt 1 — chỉ giúp khi có nhiều người dùng cùng lúc, KHÔNG giúp 1 người
dùng đơn lẻ nhanh hơn:**
- Chuyển toàn bộ thao tác chặn luồng (block event loop) — đọc/ghi R2
  (boto3), parse Excel (openpyxl), chạy truy vấn DuckDB — sang thread pool
  (`starlette.concurrency.run_in_threadpool`), để 1 request nặng không làm
  đứng mọi request khác.
- Song song hóa các lượt gọi Supabase/R2 độc lập trong Dashboard bằng
  `asyncio.gather` thay vì gọi tuần tự.
- File chính: `app/query_engine.py` (`get_local_parquet_async`),
  `app/routers/dashboard.py`, và cả 5 router upload (`reports.py`,
  `cashflow_reports.py`, `combo_reports.py`, `master_reports.py`,
  `adjustments_reports.py`).

**Đợt 2 — thực sự giảm khối lượng công việc, giúp 1 lượt tải/upload nhanh
hơn:**
- **Đẩy bộ lọc ngày xuống trước khi join**: trước đây `orders_working`
  (bảng tạm gộp Combo/Cashflow/Master File) luôn được dựng trên TOÀN BỘ
  lịch sử đơn hàng, rồi mới lọc theo ngày ở bước sau — nghĩa là chọn khoảng
  thời gian hẹp không hề giảm khối lượng xử lý. Đã sửa để lọc ngày ngay khi
  đọc dữ liệu gốc, trước khi join — chọn "Tháng này" giờ thực sự chỉ xử lý
  dữ liệu của tháng đó.
- **Dashboard mặc định "Tháng này"** thay vì "Tất cả thời gian", để tối ưu
  trên tự động áp dụng mỗi lần mở Dashboard, không cần người dùng tự chọn.
- **Parse Excel nhanh hơn**: đọc file qua chế độ `read_only` của openpyxl
  thay vì chế độ mặc định (phải dựng toàn bộ cấu trúc ô + định dạng trong
  bộ nhớ) — nhanh hơn đáng kể với file có style/định dạng (như file xuất từ
  Shopee).
- File chính: `app/query_engine.py` (`_build_orders_working`,
  `_base_date_filter_sql`), `app/excel_to_parquet.py` (`read_excel_rows`),
  `frontend/js/app.js` (`wireTimeFilter` — default preset `thisMonth`).

---

## 10. Hỗ trợ file Đơn hàng kênh TikTok Shop

- Trước đây `app/mapping.py`/`app/excel_to_parquet.py` chỉ nhận diện được
  cấu trúc cột tiếng Việt của Shopee. Đã bổ sung nhận diện cột tiếng Anh
  của TikTok Shop vào **cùng** danh sách từ khóa hiện có (không cần kiến
  trúc "theo kênh" riêng, vì tiếng Việt và tiếng Anh không trùng từ khóa
  nên không có rủi ro xung đột giữa các kênh).
- Mapping cột cho TikTok (đã xác nhận với user, dựa trên file export thật
  ngày 2026-08-26): `Order ID`→Mã đơn hàng, `Created Time`→Ngày,
  `Order Status`→Trạng thái, `Cancel Reason`→Lý do hủy,
  `Seller SKU`→SKU phân loại hàng, `Quantity`→Số lượng,
  `SKU Unit Original Price`→Giá gốc, `Sku Quantity of return`→SL hoàn trả,
  `SKU Seller Discount`→Người bán trợ giá (Giảm giá = SKU Seller Discount /
  Số lượng). File Đơn hàng TikTok **không có** Voucher/Phí sàn/Phí
  AFF/Piship — các khoản này sẽ đến từ file Dòng tiền tương ứng của TikTok
  (chưa làm — xem mục "Việc còn để ngỏ").
- **Giá trị trạng thái/lý do hủy của TikTok khác Shopee dù cùng tiếng
  Việt**: TikTok dùng "Đã hoàn tất" (Shopee dùng "Hoàn thành") và "Giao
  gói hàng thất bại" (Shopee dùng "Giao hàng thất bại" — thiếu chữ "gói").
  Đã bổ sung nhận diện cả 2 cách viết trong `app/derive.py`.
- **Bug sửa kèm theo (ảnh hưởng mọi kênh, không riêng TikTok)**: file
  TikTok test thực tế lộ ra lỗi đọc Excel — một số công cụ xuất file tạo
  ra 1 thẻ `<row>` XML riêng cho **mỗi ô** thay vì mỗi dòng thực, khiến chế
  độ đọc nhanh (`read_only=True`, thêm ở mục 8) âm thầm cắt file 56 cột
  xuống còn 1 cột mà không báo lỗi gì. `read_excel_rows` giờ tự phát hiện
  kết quả bất thường (≤1 cột) và đọc lại ở chế độ đầy đủ.
- File chính: `app/mapping.py` (`KEYWORDS`), `app/derive.py`
  (`derive_order_status`), `app/excel_to_parquet.py` (`read_excel_rows`).

## 11. Hỗ trợ file Dòng tiền TikTok Shop (Phí sàn/Phí AFF) + chọn Kênh bán hàng lúc upload

- **File Dòng tiền TikTok** (`income_*.xlsx`, tiếng Việt, đã xác nhận với
  user dựa trên file thật 2026-08-26/27):
  - Phí AFF = Hoa hồng liên kết + Hoa hồng liên kết Quảng cáo cửa hàng.
  - Phí sàn = Tổng phí − Hoa hồng liên kết − Hoa hồng liên kết Quảng cáo
    cửa hàng − Thuế GTGT do TikTok Shop khấu trừ − Thuế TNCN do TikTok
    Shop khấu trừ.
  - Cả 2 đều lưu số âm trong file gốc, đảo dấu thành dương (giống Phí AFF
    Shopee). Loại trừ các dòng "Loại giao dịch" = "Khoản bồi hoàn của nền
    tảng" (không phải giao dịch đơn hàng thật).
  - `app/cashflow_to_parquet.py` giờ dùng `score_headers` (exact-match) thay
    vì `first_match_mapping` để tránh nhầm "Hoa hồng liên kết" với các cột
    dài hơn chứa chuỗi này. Cột "platformFee" mới (Phí sàn) chỉ khác 0 với
    file TikTok — file Shopee (chỉ có "phiAff") vẫn giữ nguyên hành vi cũ.
  - `app/query_engine.py`'s `_cashflow_agg_join` giờ join+cộng thêm Phí sàn
    từ Cashflow vào cột "platformFee" (cộng dồn với Phí sàn tính từ file
    Đơn hàng — mỗi kênh chỉ đóng góp 1 trong 2 nguồn).
- **Piship chỉ áp dụng cho kênh Shopee**: phát hiện Phí Piship (1.620đ/đơn)
  trước đây bị tính cho MỌI kênh không phân biệt. Giờ chỉ tính khi Report
  được gán kênh "Shopee" (không phân biệt hoa/thường) — kênh khác (TikTok,
  Lazada,...) mặc định KHÔNG tính; không chọn kênh nào thì mặc định vẫn
  tính (giữ hành vi cũ cho toàn bộ report trước đây, đều là Shopee).
  `app/derive.py` (`channel_has_piship`, `PISHIP_CHANNEL_NAMES`).
- **Chọn Kênh bán hàng ngay lúc upload** (thay vì chỉ gán sau khi upload
  xong): thêm ô chọn kênh vào form upload của 3 tab Đơn hàng/Dòng
  tiền/Điều chỉnh doanh thu — để backend biết kênh NGAY khi xử lý file
  (Piship cần biết kênh tại thời điểm này, không thể biết sau). PATCH gán
  kênh sau khi upload vẫn còn (sửa nhầm), nhưng KHÔNG re-convert lại file
  — muốn áp dụng lại Piship theo kênh mới phải dùng "Chỉnh cột" để convert
  lại. File chính: `app/routers/_report_crud.py` (`channel_aware_converter`,
  `sales_channel_id` tại `POST /api/reports`), `frontend/js/app.js`
  (`uploadChannelSelectId`, `populateUploadChannelSelects`).
- **Đơn TikTok bị hoàn toàn bộ → Phí AFF = 0** (xác nhận với user
  2026-08-27, đơn thật `582572544565151151`): khi 1 đơn có nhiều dòng
  trong file Dòng tiền và tổng "Tổng doanh thu" của các dòng đó = 0 (đơn
  bị hoàn/huỷ hoàn toàn), cột Hoa hồng liên kết/Hoa hồng liên kết Quảng
  cáo cửa hàng được coi là 0 khi tính cả Phí AFF lẫn Phí sàn cho đơn đó —
  vì dòng hoàn của TikTok không luôn đảo ngược lại đúng 2 cột này, cộng
  thô sẽ để lại Phí AFF khác 0 cho 1 đơn không tạo ra doanh thu nào. Tổng
  chi phí (Phí AFF + Phí sàn) không đổi, chỉ chuyển hẳn sang Phí sàn.
  `app/cashflow_to_parquet.py` (`totalRevenue` mapping mới, `_REVENUE_EPSILON`).
- **PATCH gán Kênh bán hàng giờ tự re-convert** (fix bug: report Đơn hàng
  TikTok cũ được gán kênh SAU khi upload — qua tab Kênh bán hàng — vẫn hiện
  Phí Piship khác 0 trên Dashboard). Trước đây PATCH `/{id}/channel` chỉ
  sửa metadata, không tính lại Piship; giờ với Report Đơn hàng
  (`channel_aware_converter`), PATCH này tự tải lại file gốc từ R2 và
  convert lại bằng đúng mapping cột đã lưu, chỉ đổi kênh dùng để gate
  Piship. `app/routers/_report_crud.py` (`update_channel`).

## 12. Gộp tab nav thành "Dữ liệu bán hàng" + "Danh mục"

- Theo yêu cầu user: 7 tab trên cùng (Đơn hàng, Master File, Combo, Dòng
  tiền, Điều chỉnh doanh thu, Kênh bán hàng) rút gọn còn 3 (Dashboard, Dữ
  liệu bán hàng, Danh mục):
  - **Dữ liệu bán hàng**: gộp Đơn hàng + Dòng tiền + Điều chỉnh doanh thu,
    chọn qua dropdown "Loại file" (sẽ thêm Kênh AFF TikTok vào đây sau).
  - **Danh mục**: gộp Master File + Combo + Kênh bán hàng, cùng cơ chế
    dropdown "Loại file".
  - Chỉ đổi cấu trúc nav/hiển thị — mỗi panel con (`panel-orders`,
    `panel-cashflow`,...) giữ nguyên id/wiring cũ từ `createReportTab()`,
    không đổi logic upload/list/xóa/gán kênh nào cả. `frontend/index.html`
    (bỏ class `tab-panel` khỏi 6 panel con, chỉ 3 panel gộp còn giữ class
    này), `frontend/js/app.js` (`wireFileTypeGroup`).

## 13. Kênh nhỏ TikTok (LIVE/VIDEO/PSA/AFF) — Report "Kênh AFF" mới

- **⚠️ Cần chạy SQL migration trên Supabase trước khi dùng được** — xem
  `/Users/canhgiang/.claude/plans/declarative-rolling-curry.md` để lấy đúng
  câu SQL tạo 2 bảng mới: `aff_channel_reports` (Report Kênh AFF) và
  `inhouse_creator_handles` (danh sách ID Inhouse, quản lý qua UI). Chưa
  chạy migration thì tính năng này tự động no-op (best-effort try/except,
  giống Combo/Master File lúc mới thêm) — Dashboard không bị lỗi, chỉ là
  Kênh nhỏ luôn trống.
- **Rule phân loại** (xác nhận với user 2026-08-27, dùng file thật
  `affiliate_orders_7669777829750097685.xlsx` +
  `Tất cả đơn hàng-2026-08-04-11_54.xlsx`):
  1. Match theo (Mã đơn hàng, SKU ID) với file Kênh AFF đã upload → luôn
     luôn **AFF**, bất kể trạng thái "Đã quyết toán"/"Không đủ điều kiện".
  2. Còn lại, dựa vào 2 cột có sẵn trên file Đơn hàng TikTok — "Creator
     Handle" và "Order Channel": handle trống/"0" → **PSA** (kênh chính);
     handle nằm trong danh sách "ID Inhouse" (quản lý được, seed
     bbstores.vn/bbcongso/bbstores_forlady) → map theo Order Channel
     (Videos→VIDEO, Product cards→PSA, LIVE→LIVE); handle khác → **AFF**.
  3. Chỉ áp dụng cho đơn kênh TikTok — kênh khác luôn để trống (NULL).
  - **Sửa lại đề xuất ban đầu của user**: cột join đúng là **"SKU ID"** (mã
    nội bộ TikTok, ~19 chữ số) chứ không phải "SKU phân loại" (map từ
    "Seller SKU") — 2 cột này khác giá trị hoàn toàn, đã verify bằng đơn
    thật (`582836886501426351`) trước khi code.
- **Backend**: `app/aff_channel_to_parquet.py` (converter mới, output
  (orderId, skuId) đã dedupe); `app/mapping.py` (3 field mới `skuId`/
  `creatorHandle`/`contentChannel`, optional, chỉ TikTok có); `skuId` luôn
  đọc dạng text (không qua `to_number()`, tránh mất độ chính xác số 19 chữ
  số); `app/query_engine.py` (`_aff_channel_join`, `kenhNho` CASE expr mới
  trong `_build_orders_working`, cột `kenhNho` cho Detail-table/Group
  theo/Export/facet); `app/routers/aff_channel_reports.py` (Report CRUD,
  không có Kênh bán hàng riêng); `app/routers/_named_list_crud.py` (factory
  dùng chung cho Kênh bán hàng + ID Inhouse, refactor từ
  `sales_channels.py`); `app/routers/inhouse_handles.py` (CRUD mới).
- **Frontend**: option "Kênh AFF" trong dropdown "Loại file" của tab Dữ
  liệu bán hàng; option "ID Inhouse" trong tab Danh mục; bộ lọc "Kênh nhỏ"
  mới trên Dashboard (giống Kênh bán hàng); `wireNamedListTab()` factory
  dùng chung cho 2 tab named-list.

## 14. Upload chung 1 file cho 31 LVS/HARA/WEBSITE/ZALO

- File `sale_report_*.xlsx` (xác nhận với user 2026-08-28, file thật
  `sale_report_28_08_2026_927871_1`) gộp cả 4 kênh vào 1 file, đánh dấu
  từng dòng bằng cột "Kênh bán hàng" (POS/Harasocial/Web/Zalo) — giờ upload
  được trực tiếp qua tab Đơn hàng như bình thường (không cần tách 4 file,
  không cần chọn kênh lúc upload — hệ thống tự nhận diện theo cột này,
  không cần đổi UI upload).
  - Map: POS→31 LVS, Harasocial→HARA, Web→WEBSITE, chứa "zalo"→ZALO.
    `app/derive.py` (`normalize_combined_sales_channel`,
    `COMBINED_SALES_CHANNEL_MAP`). Không nhận diện được (kênh khác) thì
    giữ nguyên kênh gán lúc upload (như trước giờ).
  - Piship tự động tắt cho cả 4 kênh này ở từng dòng (không phụ thuộc kênh
    chọn lúc upload).
  - **Phát hiện quan trọng khi test bằng file thật**: file này lưu "Số sản
    phẩm trả"/"Giảm giá"/"Hoàn trả" dưới dạng **số ÂM** (khác quy ước dương
    của Shopee/TikTok) — đã chuẩn hoá về dương (`abs()`) khi đọc, nếu không
    sẽ tính sai SL thực (cộng nhầm thay vì trừ) và Doanh thu thuần (cộng
    giảm giá thay vì trừ).
  - File này cũng không có "Trạng thái đơn hàng"/"Giá gốc"/"Lý do hủy" —
    3 field này chuyển từ `required=True` sang required tùy điều kiện (có
    "Trạng thái đơn hàng" thì vẫn bắt buộc đủ 3, không có thì bắt buộc
    "Doanh thu" thay "Giá gốc" — xem `app/excel_to_parquet.py`). Không có
    Trạng thái đơn hàng → mọi dòng mặc định "Hoàn thành" (trừ khi SL hoàn
    trả cho thấy Hoàn hàng/Hoàn 1 phần) — xác nhận: file dạng này không có
    khái niệm đơn hủy.
  - Field mapping trực tiếp theo đúng yêu cầu user (không tính lại qua
    công thức Shopee): Số lượng=Số sản phẩm, SL hoàn trả=Số sản phẩm trả,
    Giảm giá=Giảm giá (field mới `discountAmount`), Doanh số=Doanh thu
    (originalPrice suy ra = Doanh thu/Số lượng khi không có Giá gốc), Doanh
    số hoàn=Hoàn trả (field mới `refundAmount`, cột mới `hoanAmount` —
    persist ở Parquet, KPI "hoan" đổi từ tính lại `originalPrice x
    returnedQty` sang `SUM(hoanAmount)`, có fallback cho Report cũ chưa có
    cột này).
  - `app/mapping.py` (field mới `channelRaw`/`discountAmount`/
    `refundAmount`, keyword mới cho quantity/returnedQty/skuVariant, guard
    exact-match-only cho 3 field mới tránh nhầm cột dài hơn của Shopee).

## 15. Khóa Report để tránh xóa nhầm

- **⚠️ Cần chạy SQL migration trên Supabase trước khi dùng được**:
  ```sql
  alter table reports add column locked boolean not null default false;
  alter table cashflow_reports add column locked boolean not null default false;
  alter table combo_reports add column locked boolean not null default false;
  alter table master_reports add column locked boolean not null default false;
  alter table adjustments_reports add column locked boolean not null default false;
  alter table aff_channel_reports add column locked boolean not null default false;
  ```
  Chưa chạy thì nút "Khóa" vẫn hiện nhưng bấm sẽ báo lỗi (cột chưa tồn
  tại) — không ảnh hưởng phần còn lại của hệ thống.
- Mỗi Report (cả 6 loại: Đơn hàng/Dòng tiền/Combo/Master File/Điều chỉnh
  doanh thu/Kênh AFF) có nút "Khóa"/"Mở khóa" (admin) trong danh sách —
  Report khóa hiện 🔒 trước tên, nút "Xóa" bị vô hiệu hóa (kèm tooltip).
  Backend cũng chặn xóa Report đã khóa (409) dù request đến trực tiếp qua
  API, không chỉ chặn ở giao diện. `app/routers/_report_crud.py`
  (`update_lock`, guard trong `delete_report`), `app/models.py`
  (`LockUpdateRequest`, `ReportOut.locked`), `frontend/js/app.js`
  (`createReportTab`'s Thao tác column).

## 16. Sub-tab "Phân tích tháng" (bảng P&L theo tháng)

- **⚠️ Cần chạy SQL migration trên Supabase trước khi dùng được**:
  ```sql
  create table monthly_expenses (
    month date primary key,
    chi_phi_ban_hang numeric not null default 0,
    chi_phi_quan_ly numeric not null default 0,
    updated_at timestamptz not null default now(),
    updated_by uuid references profiles(id)
  );
  alter table monthly_expenses enable row level security;
  ```
  Chưa chạy thì tab vẫn hiện, Chi phí bán hàng/Chi phí quản lý mặc định 0
  (không báo lỗi — try/except giống Combo/Master File/Kênh AFF lúc mới
  thêm), chỉ là chưa lưu được số nhập vào.
- Thêm sub-tab thứ 3 "Phân tích tháng" cạnh "Tổng quan"/"Dữ liệu chi
  tiết" trong Dashboard — bảng P&L theo tháng đúng công thức trong file
  mẫu user gửi (đối chiếu khớp chính xác với số liệu thật, 2026-08-28),
  nhưng **thay cột GMV bằng Doanh thu thuần** theo đúng yêu cầu user:
  Tháng, Doanh thu thuần, %NMV/DTT, NMV, %LNG (=LNG/NMV), Lợi nhuận gộp,
  %CPBH/LNG, Chi phí bán hàng, %CPQL/LNG, Chi phí quản lý, %LN/NMV, Lợi
  nhuận (=LNG − Chi phí bán hàng − Chi phí quản lý), %TCP/LNG.
  - **Cố ý KHÔNG áp dụng bộ lọc Dashboard** (Thời gian/Trạng thái/Kênh bán
    hàng...) — luôn hiện toàn bộ lịch sử theo tháng, đúng tinh thần báo
    cáo tài chính tổng thể (xác nhận với user). Ẩn luôn thanh filter khi
    đang ở sub-tab này để tránh gây hiểu nhầm là có lọc.
  - Doanh thu thuần/NMV/Lợi nhuận gộp: tổng hợp từ toàn bộ Report đã sẵn
    sàng qua query engine hiện có (không cần dữ liệu mới). Chi phí bán
    hàng/Chi phí quản lý: chi phí vận hành cấp công ty, KHÔNG có trong
    file Excel nào — admin bấm trực tiếp vào ô trên bảng để nhập/sửa theo
    tháng, lưu qua API (không cần form/màn hình riêng).
  - `app/query_engine.py` (`run_monthly_analysis_query` — duy nhất trong
    các `run_*_query` không nhận tham số lọc nào); `app/routers/
    monthly_analysis.py` (mới, tái dùng `_all_ready_reports`/
    `_all_dashboard_sources` từ `dashboard.py`); `frontend/index.html`
    (sub-tab + bảng mới), `frontend/js/app.js` (`fetchAndRenderMonthly
    Analysis`, ô nhập trực tiếp `.monthly-expense-input`).

## 17. Spinner khi bấm "Tìm kiếm"/"Xóa lọc"

- Nút "Tìm kiếm" và "Xóa lọc" trên Dashboard giờ hiện vòng tròn xoay +
  tự vô hiệu hóa trong lúc chờ dữ liệu lọc tải xong, tránh cảm giác bấm
  không phản hồi khi query chậm. `app.js` (`withButtonLoading()`,
  `applyFiltersAndRender()` đổi thành `async`/trả về Promise để gọi
  `await` được), `style.css` (`.btn-spinner`).

## 18. Xác nhận: Giảm giá/Voucher/Giá vốn ở Tổng quan vs Dữ liệu chi tiết KHÔNG khớp nhau — đây là chủ đích, không phải bug

- User nhờ kiểm tra tổng Giảm giá 2 tab có khớp không — phát hiện KHÔNG
  khớp khi Report có đơn Hủy/Hoàn kèm giảm giá: Tổng quan chỉ tính cho
  đơn thuộc nhóm GMV (Hoàn thành/Đang giao/Hoàn 1 phần), Dữ liệu chi tiết
  (bảng phẳng, Group theo, Xuất Excel) cộng cả đơn Hủy/Hoàn.
  - **Thử sửa cho khớp nhau (commit trước) rồi bị user yêu cầu revert**:
    user xác nhận đây là chủ đích — Tổng quan cố ý thể hiện phễu số liệu
    từ GMV xuống (chỉ đơn tính vào GMV), Dữ liệu chi tiết cố ý giữ nguyên
    data gốc từng dòng, không lọc theo trạng thái. Đã revert lại đúng
    hành vi ban đầu, sửa comment trong code + test để ghi rõ đây là 2
    mục đích khác nhau, tránh bị "sửa nhầm" lần sau.
  - `app/query_engine.py` (`_build_orders_working`'s 3 cột `discount`/
    `voucher`/`giaVon` giữ nguyên công thức KHÔNG lọc trạng thái, chỉ
    dùng bản đã lọc `scoped_discount_row_expr`/... cho công thức NMV/Lợi
    nhuận gộp nội bộ, không gán cho 3 cột này).

## 19. Phí Piship tăng từ 1.620 lên 2.700 kể từ 23/05/2026

- User xác nhận: đơn Shopee từ ngày 23/05/2026 trở đi áp dụng Piship
  2.700/đơn thay vì 1.620/đơn (đơn trước ngày đó vẫn giữ 1.620). So sánh
  theo **ngày đặt hàng của chính đơn đó** ("Ngày đặt hàng" trong file
  Excel), không phải ngày upload hay ngày hiện tại.
  - Không đọc được ngày (cột Ngày chưa map/không parse được) thì mặc định
    giữ mức cũ 1.620, không tự đoán mức mới — cùng nguyên tắc thận trọng
    như `quantity_known`/`status_known` ở chỗ khác trong code.
  - Report Shopee **đã upload từ trước** với đơn từ 23/05/2026 trở đi vẫn
    đang lưu Piship=1.620 cũ trong Parquet đã convert — cần bấm chọn lại
    đúng kênh "Shopee" ở dropdown "Kênh bán hàng" của report đó (không
    cần đổi gì khác) để hệ thống tự convert lại file gốc với mức phí mới.
  - `app/derive.py` (`compute_piship_fee` nhận thêm `order_date`,
    `PISHIP_FEE_PER_ORDER_RAISED`, `PISHIP_RATE_CHANGE_DATE`),
    `app/excel_to_parquet.py` (truyền `date` vào `compute_piship_fee`),
    `frontend/index.html`/`frontend/js/app.js` (cập nhật chú thích KPI
    card "Phí Piship").

## 20. Điều chỉnh doanh thu: chấp nhận file không có "Mã giao dịch"

- File TikTok thật ("ĐIỀU CHỈNH.xlsx", xác nhận với user 2026-09-03) chỉ
  có 6 cột, không có "Mã giao dịch" — trước đây bắt buộc cột này nên
  upload báo lỗi "Không tìm thấy cột Mã giao dịch trong file".
  - Giờ chỉ cần có ÍT NHẤT MỘT trong 2 cột "Mã giao dịch" HOẶC "Mã đơn
    hàng liên quan" — dùng cột nào có sẵn trong file để xác định dòng nào
    là dữ liệu thật (bỏ qua dòng trống cả 2 cột). "Mã đơn hàng liên quan"
    được xác nhận là KHÔNG dùng để gộp trùng — cùng 1 mã đơn có thể lặp
    lại ở nhiều dòng vì là các lần điều chỉnh khác nhau (khác ngày/lý
    do/số tiền), verify bằng dữ liệu thật (2.817 dòng convert đúng).
  - `app/adjustments_to_parquet.py`.

## 21. Fix công thức Voucher (Shopee): tổng theo đơn phải đúng bằng Mã giảm giá của Shop

- **Bug thật, user yêu cầu sửa 2026-09-03**: "Mã giảm giá của Shop" là 1
  số tiền cấp cho CẢ ĐƠN, lặp lại giống hệt nhau trên mọi dòng trong file
  gốc — công thức cũ chia theo tỷ lệ "Số tiền người mua thanh toán" của
  TOÀN BỘ đơn (trước khi trừ hàng hoàn), sau đó CÒN nhân thêm 1 lần nữa
  với (Số lượng thực/Số lượng) cho riêng dòng đó → khi 1 đơn có hàng hoàn
  1 phần, tổng Voucher cộng lại các dòng bị THIẾU so với số gốc (phần
  giảm giá tương ứng SL hoàn bị "mất" thay vì chia lại cho các dòng còn
  lại của đơn).
  - Đã sửa: tỷ lệ chia Voucher giờ tính trực tiếp theo tỷ trọng "Số tiền
    người mua thanh toán" ĐÃ QUY THEO Số lượng thực (không nhân thêm lần
    2) — đảm bảo cộng Voucher của mọi dòng trong 1 đơn LUÔN bằng đúng Mã
    giảm giá của Shop gốc, kể cả khi có hàng hoàn. Đã verify: đơn 2 dòng,
    dòng 1 hoàn 1/2 sản phẩm, tổng Voucher = đúng 10.000 (khớp số gốc)
    thay vì bị hụt như công thức cũ.
  - Phí sàn/Phí AFF (`orderPaidRatio`) hoàn toàn KHÔNG bị ảnh hưởng —
    vẫn tính theo số tiền thanh toán gốc trước hoàn hàng như cũ, đúng
    nguyên tắc "phí sàn đã phát sinh thì không được hoàn lại" đã xác nhận
    trước đây.
  - `app/derive.py` (`compute_voucher` đổi signature, nhận thẳng tỷ lệ đã
    tính sẵn thay vì tự nhân lại theo Số lượng thực), `app/
    excel_to_parquet.py` (`_order_paid_kept_totals`/`_order_kept_qty_totals`
    mới — tỷ lệ Voucher riêng, tách khỏi `order_paid_ratio` dùng chung cho
    Phí sàn/Phí AFF).

## 22. Nút "Chuyển đổi lại" — reconvert Report mà không cần chọn lại Kênh bán hàng

- **User hỏi 2026-09-03**: sau khi sửa công thức Phí Piship (mục 19) và
  Voucher (mục 21), Report đã upload từ trước không tự cập nhật số liệu
  (Parquet được tính 1 lần lúc convert, không tự tính lại khi công thức
  đổi). Cách duy nhất trước đây để ép tính lại là chọn lại đúng Kênh bán
  hàng đang có (PATCH `/channel` vô tình có side effect reconvert) — user
  hỏi có cách nào không phải làm thao tác "giả" đó không.
  - Đã thêm endpoint mới `POST /{report_id}/reconvert` cho **cả 6 loại
    Report** (Đơn hàng, Dòng tiền, Combo, Master File, Điều chỉnh doanh
    thu, Kênh AFF) — tải lại file gốc đã upload, chuyển đổi lại với đúng
    mapping cột đã lưu (và Kênh bán hàng hiện tại nếu có), ghi đè Parquet
    cũ trên R2, invalidate cache local, cập nhật `row_count`/`mapping`.
  - `app/routers/_report_crud.py`: tách logic reconvert dùng chung
    thành `_reconvert_report()`, dùng lại cho cả endpoint mới lẫn PATCH
    `/channel` cũ (hành vi PATCH không đổi, chỉ gọn code hơn).
  - Frontend: mỗi dòng Report trong danh sách có thêm nút "Chuyển đổi
    lại" (cạnh nút Khóa/Xóa), disable khi Report đang `processing`, có
    confirm trước khi chạy.
- **Vá sau khi code review 2026-09-03**: bug nghiêm trọng — endpoint mới
  gửi `mapping_override` cho **cả 6 converter**, nhưng chỉ `excel_to_parquet`
  (Đơn hàng) nhận tham số này; 5 converter còn lại raise `TypeError` →
  lỗi 500 chưa xử lý. Nghĩa là nút "Chuyển đổi lại" chỉ thực sự chạy được
  cho Đơn hàng, còn 5 loại Report kia bấm vào là lỗi. Đã sửa: thêm cờ
  `supports_mapping_override` (chỉ `true` cho Đơn hàng) để chỉ gửi kwarg
  này khi converter thực sự hỗ trợ. Đồng thời vá thêm 3 lỗi khác phát
  hiện cùng lúc: (1) không có guard khi Report đang `processing` → có thể
  chạy 2 lần convert chồng nhau; (2) reconvert thành công không set lại
  `status`/`parquet_key`, nên 1 Report từng `failed` mà reconvert lại
  thành công sẽ mãi mãi không hiện lên Dashboard; (3) chỉ bắt lỗi
  `mapping_error`, lỗi khác (file hỏng, timeout R2...) sẽ crash 500 thay
  vì trả về lỗi rõ ràng.

## 23. Ô lọc (Trạng thái/Kênh bán hàng/...) hiện tất cả giá trị, không phụ thuộc khoảng thời gian đang chọn

- **User báo 2026-09-03**: chọn "Tháng trước" (tháng không có đơn hàng
  nào) thì mọi ô lọc (Trạng thái, Phân loại kho/mục/sản phẩm, Kênh bán
  hàng, Kênh nhỏ) đều hiện "Không có giá trị" — nhìn giống lỗi. Thực ra
  các ô lọc trước đây CÓ phụ thuộc khoảng thời gian (chỉ không phụ thuộc
  các bộ lọc khác như Trạng thái/Kênh bán hàng), nên khi 1 khoảng thời
  gian không có đơn hàng thì facets rỗng theo. User xác nhận muốn ô lọc
  hiện **tất cả giá trị từng tồn tại trong toàn bộ dữ liệu**, bất kể đang
  lọc thời gian nào — chỉ số KPI/bảng chi tiết vẫn lọc theo thời gian như
  cũ, chỉ riêng danh sách lựa chọn trong ô lọc là không lọc theo thời
  gian nữa.
  - `app/query_engine.py` (`run_summary_query`): bảng tạm `orders_working`
    được build lại 1 lần nữa (không truyền from_date/to_date) ngay trước
    khi tính facets, sau khi mọi truy vấn KPI/timeline/top_n ở trên đã
    chạy xong trên bản có lọc thời gian như cũ. Bỏ qua bước build lại này
    khi không có bộ lọc thời gian nào (build lại sẽ y hệt bản đã có).
  - **Đánh đổi hiệu năng đã biết**: khi CÓ chọn khoảng thời gian (vd mặc
    định "Tháng này"), mỗi lần load Dashboard giờ chạy join
    Combo/Dòng tiền/Master/AFF **2 lần** (1 lần theo thời gian cho
    KPI, 1 lần không giới hạn cho ô lọc) thay vì 1 lần như trước — chấp
    nhận đánh đổi này để ô lọc luôn đủ giá trị; nếu sau này dữ liệu lớn
    lên nhiều và thấy chậm/tốn RAM rõ rệt, cần cân nhắc tách hẳn 1 query
    nhẹ chỉ lấy danh sách giá trị riêng thay vì build lại toàn bộ
    `orders_working`.

## 24. File Dòng tiền Shopee mẫu mới: báo lỗi "Không tìm thấy cột Mã đơn hàng" dù file có cột đó

- **User báo lỗi 2026-09-07**, kèm file thật `T8-6.9.xlsx`: upload file
  Dòng tiền Shopee bị lỗi "Không tìm thấy cột Mã đơn hàng trong file."
  dù cột đó CÓ tồn tại. Nguyên nhân: Shopee đổi mẫu xuất file "Doanh thu"
  — thêm 2 dòng banner trang trí phía trên (dòng 1 gộp ô ghi nhóm "Thông
  tin đơn hàng"/"Chi tiết doanh thu", dòng 2 gần như trống) trước khi tới
  dòng tiêu đề cột thật (dòng 3) — code cũ luôn coi dòng 1 là tiêu đề nên
  đọc nhầm cả dòng 2 lẫn dòng 3 (chứa "Mã đơn hàng" thật) thành dữ liệu.
  - `app/excel_to_parquet.py` (`read_excel_rows`): thêm tham số
    `header_row` (mặc định 0, hành vi cũ không đổi cho 5 loại Report còn
    lại) để cho phép đọc file với dòng tiêu đề không phải dòng 1.
  - `app/cashflow_to_parquet.py`: khi không tìm thấy "Mã đơn hàng" ở dòng
    1 như thường lệ, quét thử 10 dòng đầu tìm dòng nào có ô khớp chính
    xác "Mã đơn hàng" rồi đọc lại file với dòng đó làm tiêu đề. Đã verify
    bằng file thật: 11.274 dòng convert đúng.

## 25. Thẻ KPI "Thuế" mới (Thuế GTGT + Thuế TNCN, chỉ thông tin)

- **User yêu cầu 2026-09-08**: "Thuế của kênh Shopee = Thuế GTGT + Thuế
  TNCN (lấy giá trị dương) trên file dòng tiền Shopee". Đã hỏi lại và
  user xác nhận: KHÔNG trừ vào Doanh thu thuần/NMV/Lợi nhuận gộp (khác
  với Phí sàn/Piship/Phí AFF) — chỉ thêm 1 thẻ KPI để xem số liệu.
  - Thêm keyword ngắn "thue gtgt"/"thue tncn" bên cạnh 2 keyword TikTok
    đầy đủ đã có ("... do TikTok Shop khấu trừ") cho cùng 2 field
    `vatWithheld`/`pitWithheld` trong `app/cashflow_to_parquet.py` — nhờ
    cơ chế so khớp ưu tiên khớp chính xác (score_headers) nên không bị
    nhầm giữa file Shopee (tiêu đề ngắn) và file TikTok (tiêu đề dài) dù
    dùng chung field.
  - Field mới `thue` tính = -(Thuế GTGT + Thuế TNCN), độc lập hoàn toàn
    với `platformFee`/`phiAff` — áp dụng bất kể kênh nào có 2 cột này
    (không riêng Shopee), tính trước khi rẽ nhánh has_direct_aff.
  - `app/query_engine.py`: `_cashflow_agg_join` join thêm `thue` (có kiểm
    tra cột tồn tại, backward-compat với Report cũ chưa có), cộng vào
    `orders_working` theo đúng tỷ lệ `orderPaidRatio`/combo giống
    `phiAff`, KHÔNG đưa vào `nmv_row_expr`/`loi_nhuan_gop_row_expr`. Thêm
    KPI `thue` ở `run_summary_query` và cột `thue` ở
    `run_grouped_rows_query`/Detail table/Xuất Excel.
  - Frontend: thẻ KPI "Thuế" mới (nhóm cùng NMV/Giá vốn ở Tổng quan, ghi
    chú rõ "chỉ để tham khảo, không trừ vào NMV"), cột "Thuế" mới ở bảng
    Dữ liệu chi tiết (cả 2 chế độ phẳng và group).
  - Đã verify bằng file thật `T8-6.9.xlsx`: tổng Thuế = 67.727.902,
    NMV/Lợi nhuận gộp không đổi khi có/không có cashflow_source.

## 26. "Số tiền đã thu"/"Còn lại" — đối chiếu tiền thực nhận với NMV − Thuế

- **User yêu cầu 2026-09-09**: lấy "Tổng tiền đã thanh toán" (file Dòng
  tiền Shopee, đã dương sẵn) + "Số tiền điều chỉnh" (file Điều chỉnh
  doanh thu, giữ nguyên dấu âm/dương trong file) để tính:
  - Số tiền đã thu (1 đơn) = Tổng tiền đã thanh toán + Số tiền điều chỉnh
    (nếu có) — về lý thuyết bằng NMV − Thuế.
  - Còn lại = NMV − Thuế − Số tiền đã thu (khoảng chênh giữa lý thuyết và
    tiền thực đã về, ví dụ tiền Shopee giữ lại chưa thanh toán).
  - Cả 4 chỉ số này (Tổng tiền đã thanh toán, Số tiền điều chỉnh, Số tiền
    đã thu, Còn lại) **chỉ mang tính thông tin/đối chiếu** — không đưa
    vào `nmv_row_expr`/`loi_nhuan_gop_row_expr`, giống Thuế ở mục 25.
  - `app/cashflow_to_parquet.py`: thêm field `totalPaidAmount` ("Tổng
    tiền đã thanh toán") — giữ nguyên giá trị, không đảo dấu (khác
    thue/phiAff vốn lưu âm trong file gốc).
  - `app/query_engine.py`: **Điều chỉnh doanh thu lần đầu tiên được join
    vào `orders_working`** (`_adjustment_agg_join` mới, JOIN theo "Mã đơn
    hàng liên quan" = orderId, GROUP BY để cộng dồn nhiều lần điều chỉnh
    trên cùng 1 đơn) — trước đây file này chỉ là kho lưu trữ độc lập,
    không tham gia tính toán Dashboard. Cả 2 giá trị mới đều nhân theo tỷ
    lệ `orderPaidRatio`/combo giống `phiAff`/`thue`.
  - `app/routers/dashboard.py`: thêm `_all_ready_adjustments_parquet_paths()`
    (cùng cơ chế best-effort []-on-error như Cashflow/Combo/Master
    File/Kênh AFF), truyền `adjustment_source` xuyên suốt 4 endpoint
    summary/rows/rows-grouped/export qua `_all_dashboard_sources` dùng
    chung.
  - Frontend: 4 thẻ KPI mới (Tổng tiền đã thanh toán, Số tiền điều chỉnh,
    Số tiền đã thu, Còn lại) sau Lợi nhuận gộp ở Tổng quan, cột tương ứng
    ở bảng Dữ liệu chi tiết (cả 2 chế độ) và Xuất Excel.
  - Đã verify với file thật `T8-6.9.xlsx` (Dòng tiền) + file điều chỉnh
    tự tạo cho cùng 1 đơn: công thức Số tiền đã thu/Còn lại tính đúng,
    NMV/Lợi nhuận gộp không đổi.

## 27. Kéo-thả sắp xếp thứ tự cột ở popover "Cột hiển thị" (tab Dữ liệu chi tiết)

- **User yêu cầu 2026-09-09**: muốn tự sắp xếp thứ tự hiển thị các cột ở
  tab Dữ liệu chi tiết — trước đây popover "Cột hiển thị" chỉ cho ẩn/hiện
  cột (checkbox), thứ tự cột luôn cố định theo thứ tự khai báo trong code.
  - `frontend/js/app.js`: thêm `dash.colOrder` (mảng key TABLE_COLS theo
    thứ tự người dùng chọn, lưu localStorage `bbstore_detail_col_order`,
    độc lập với tập ẩn/hiện `visibleCols`). Mỗi dòng trong popover giờ có
    thể kéo-thả (`draggable`, HTML5 drag-and-drop thuần, không dùng thư
    viện ngoài) để đổi vị trí; thứ tự này áp dụng cho cả bảng phẳng, bảng
    group (kể cả các mức lồng nhau khi mở rộng nhóm), và file Xuất Excel.
  - Cột mới thêm sau này (vd "Thuế", "Còn lại"...) mà chưa có trong thứ tự
    đã lưu của người dùng sẽ tự động xếp ở cuối, không bị mất khỏi bảng.
  - `frontend/css/style.css`: thêm style tay cầm kéo (`.col-drag-handle`).

## 28. Chọn số dòng/trang ở tab Dữ liệu chi tiết

- **User báo 2026-09-11**: mặc định 15 dòng/trang khiến bảng 16.424 dòng
  phải lật 1095 trang mới hết, muốn xem danh sách dài hơn mỗi trang.
  - Thêm dropdown "Số dòng/trang" (15/50/100/200/500) cạnh nút Trước/Sau ở
    tab Dữ liệu chi tiết — chọn preset thay vì nhập tự do để giới hạn kích
    thước response mà không cần thêm cap ở backend (API `/rows`/`/rows/
    grouped` vốn không giới hạn `pageSize`).
  - Lựa chọn được lưu localStorage (`bbstore_detail_page_size`), giữ
    nguyên khi tải lại trang, tương tự cách lưu Cột hiển thị/thứ tự cột.

## 29. Fix Phí Piship: chia theo tỷ lệ Số tiền người mua thanh toán thay vì gán hết vào 1 dòng

- **User yêu cầu 2026-09-11** (sau khi tự kiểm tra 2 đơn hàng thật, đơn
  260701FNKH79AR và 260701FPT2BH4U): muốn "Còn lại" (NMV − Thuế − Số tiền
  đã thu) hiện đúng = 0 ngay trên TỪNG dòng của 1 đơn nhiều dòng SKU,
  không cần cộng các dòng lại mới triệt tiêu về 0.
  - Nguyên nhân: Phí sàn/Phí AFF/Thuế/Tổng tiền đã thanh toán đều đã chia
    theo tỷ lệ `orderPaidRatio` (theo Số tiền người mua thanh toán từng
    dòng) — riêng Phí Piship trước đây gán TOÀN BỘ vào dòng đầu tiên của
    đơn (dòng khác = 0), nên "Còn lại" chỉ triệt tiêu đúng khi cộng hết
    các dòng của 1 đơn, không đúng ngay trên từng dòng riêng lẻ.
  - Đã sửa `compute_piship_fee()` (`app/derive.py`) nhận `order_paid_ratio`
    thay vì `is_first_line_of_order` — Phí Piship giờ chia theo đúng tỷ lệ
    đó, giống Phí sàn. Tổng theo đơn vẫn giữ nguyên 1.620/2.700 (không đổi),
    chỉ đổi cách chia giữa các dòng.
  - Đã verify bằng 2 đơn hàng thật (`Order.all...xlsx` + `T7.xlsx`,
    260701FNKH79AR 1 dòng và 260701FPT2BH4U 2 dòng): "Còn lại" = 0 chính
    xác trên từng dòng sau khi sửa.
  - **Lưu ý**: các Report Đơn hàng đã convert trước khi sửa cần bấm
    "Chuyển đổi lại" để áp dụng cách chia Piship mới.

## 30. NMV/Còn lại ở Dữ liệu chi tiết: đơn Hủy/Hoàn chỉ còn trừ Piship

- **User yêu cầu 2026-09-11** (sau khi cùng kiểm tra đơn thật
  260701FNATRM9E, 1 đơn hoàn toàn bộ): Shopee đã tự điều chỉnh lại Doanh
  thu thuần/Phí sàn/Phí AFF/Thuế qua file Điều chỉnh doanh thu cho các
  đơn Hủy chưa XK/Hủy sau XK/Hoàn hàng (chỉ riêng Phí Piship là KHÔNG
  được hoàn) — nên cột NMV/Còn lại ở tab Dữ liệu chi tiết trừ thêm Phí
  sàn/Phí AFF/Thuế cho các đơn này là tính trùng (khoản đó Shopee đã tự
  hoàn qua file điều chỉnh rồi).
  - Với đơn Hủy chưa XK/Hủy sau XK/Hoàn hàng: NMV giờ = Doanh thu thuần
    (= 0, các đơn này không tính GMV) − Phí Piship (Hủy chưa XK thì
    Piship cũng = 0 sẵn, giữ nguyên như trước). Còn lại = NMV − Số tiền
    đã thu (bỏ Thuế ra khỏi công thức Còn lại cho các đơn này).
  - Đơn Hoàn 1 phần/Hoàn thành/Đang giao: giữ nguyên công thức cũ, không
    đổi gì.
  - Cột Phí sàn/Phí Piship/Phí AFF/Thuế bản thân vẫn hiển thị số liệu
    thô (raw) như cũ, không đổi — chỉ công thức NMV/Còn lại bên trong là
    có xét trạng thái đơn.
  - **Chỉ áp dụng cho cột NMV/Còn lại ở Dữ liệu chi tiết** — user xác
    nhận giữ nguyên thẻ KPI NMV/Lợi nhuận gộp bên Tổng quan như cũ
    (không status-scope), giống tiền lệ Giảm giá/Voucher trước đây —
    nhưng lần này theo CHIỀU NGƯỢC LẠI (Chi tiết bị scope chặt hơn Tổng
    quan, thay vì Tổng quan chặt hơn Chi tiết như Giảm giá/Voucher).
  - Đã verify khớp chính xác với đơn thật: NMV = −2.700 (đúng bằng
    Piship), Còn lại = 33.546 (đúng bằng Phí AFF của đơn đó).

## 31. [NGHIÊM TRỌNG] Đơn TikTok "Đã vận chuyển"/"Cần vận chuyển" bị tính nhầm thành Hủy chưa XK → GMV = 0

- **Phát hiện 2026-11-09** khi kiểm tra công thức Doanh thu thuần cho
  TikTok (yêu cầu của user), đối chiếu với file thật `Tất cả đơn
  hàng-2026-11-09-11_04.xlsx`: logic nhận diện "đơn hủy" trước giờ chỉ
  kiểm tra cụm con "huy" có nằm trong chuỗi trạng thái hay không — nhưng
  "huy" cũng là 1 cụm con nằm NGAY TRONG chữ "chuyển" (bỏ dấu thành "van
  **chuy**en" → trùng "huy" ở giữa chữ). TikTok dùng đúng cụm "Đã vận
  chuyển"/"Cần vận chuyển" (đơn đang giao/chờ giao, hoàn toàn bình
  thường) làm trạng thái đơn hàng — nên MỌI đơn TikTok ở 2 trạng thái
  này bị tính nhầm thành "Hủy chưa XK" (GMV = 0).
  - Kiểm tra trên file thật: **1.082/1.389 dòng (78%)** bị tính sai trạng
    thái trước khi sửa — gần như toàn bộ doanh thu TikTok của Report này
    bị ẩn khỏi GMV/Doanh thu thuần/NMV.
  - Đã sửa `app/derive.py` (`derive_order_status`): đổi kiểm tra "huy"
    từ so khớp chuỗi con (`"huy" in status_norm`) sang so khớp theo ranh
    giới từ (`re.search(r"\bhuy\b", status_norm)`) — "Đã hủy" (đơn hủy
    thật) vẫn nhận đúng, "Đã vận chuyển"/"Cần vận chuyển" giờ về đúng
    "Đang giao".
  - **QUAN TRỌNG — cần hành động ngay**: mọi Report Đơn hàng TikTok đã
    convert TRƯỚC thời điểm này cần bấm **"Chuyển đổi lại"** để số liệu
    GMV/Doanh thu thuần/NMV cập nhật đúng — nếu chưa làm, Dashboard vẫn
    đang hiển thị sai cho các Report đó.

- **Trả lời câu hỏi gốc (công thức Doanh thu thuần của TikTok)**: Doanh
  thu thuần = GMV − Giảm giá − Voucher, công thức giống hệt mọi kênh.
  Với TikTok: Giảm giá lấy từ cột **"SKU Seller Discount"** (giống "Người
  bán trợ giá" của Shopee). Cột **"SKU Platform Discount"** (giảm giá do
  TikTok tài trợ) KHÔNG trừ vào Doanh thu thuần — đúng tiền lệ đã xác
  nhận với Shopee ("Được Shopee trợ giá" cũng không trừ, chỉ giảm giá do
  NGƯỜI BÁN tự bỏ tiền mới trừ). Voucher hiện luôn = 0 cho TikTok vì
  chưa thấy cột nào trong file thật tương ứng với "Mã giảm giá của Shop"
  (TikTok có vẻ không tách riêng khái niệm voucher khỏi Seller Discount)
  — cần xác nhận lại với user nếu TikTok thực sự có khái niệm voucher
  riêng cần bổ sung mapping.

## 32. [NGHIÊM TRỌNG] Giá vốn = 0 khi Master File ghi SKU theo từng biến thể (không phải mã cha)

- **Phát hiện 2026-11-30** khi kiểm tra lại Giá vốn của Shopee, đối chiếu
  với file quản lý SKU thật ("THEO DÕI PHÂN LOẠI HÀNG BB"): join Giá vốn
  (`_master_join`) trước giờ CHỈ so khớp theo mã CHA (cắt bỏ phần "-N"
  sau dấu gạch ngang của SKU phân loại hàng trong Đơn hàng, vd "A1045-1"
  → "A1045"), rồi so với cột "SKU" của Master File.
  - Nhưng file Master File thật của user lại ghi "SKU" theo TỪNG BIẾN THỂ
    luôn (vd "A1045-1", "A1045-2"...), không phải mã cha (mã cha nằm ở
    cột riêng "MÃ" mà hệ thống không đọc tới) — nên "A1045" (đã cắt) không
    bao giờ khớp với "A1045-1" (chưa cắt) → Giá vốn join ra NULL → mặc
    định về 0 cho MỌI dòng của Master File dạng này.
  - Đây là lỗi áp dụng cho MỌI kênh (không riêng Shopee) hễ Master File
    được ghi theo kiểu "mỗi dòng 1 biến thể" thay vì "mỗi dòng 1 mã cha
    dùng chung cho các biến thể".
  - **Đã sửa** `app/query_engine.py` (`_master_join`): join 2 lần — ưu
    tiên so khớp CHÍNH XÁC theo SKU phân loại hàng (biến thể) trước, nếu
    không khớp mới rơi xuống so khớp theo mã cha (cách cũ) — hỗ trợ cả 2
    kiểu Master File (và cả file trộn lẫn cả 2 kiểu) mà không cần biết
    trước file thuộc kiểu nào.
  - Đã verify bằng dữ liệu Master File thật: Giá vốn SKU "A1045-1" từ 0 →
    đúng 86.000 sau khi sửa.
  - **Cần hành động**: mọi Report Đơn hàng có dùng Master File theo kiểu
    "mỗi dòng 1 biến thể" cần bấm **"Chuyển đổi lại"** (hoặc chỉ cần
    load lại Dashboard — Giá vốn tính ở QUERY TIME, không lưu cứng vào
    Report Đơn hàng, nên không cần "Chuyển đổi lại" Report Đơn hàng,
    chỉ cần đảm bảo Report Master File đang "Sẵn sàng").

## 33. Bảng "P&L theo kênh bán hàng" (tab Tổng quan)

- Thêm 1 bảng mới ngay dưới các thẻ KPI ở tab Tổng quan: mỗi dòng là 1 chỉ
  số (đúng 19 chỉ số đang có ở các thẻ KPI — Doanh số, GMV, Giảm giá,
  Voucher, Doanh thu thuần, Phí sàn, Phí Piship, Phí AFF, NMV, Giá vốn,
  Thuế, Lợi nhuận gộp, Tổng tiền đã thanh toán, Số tiền điều chỉnh, Số
  tiền đã thu, Còn lại, Doanh số hủy chưa XK/hủy sau XK/hoàn...), mỗi cột
  là 1 Kênh bán hàng + 1 cột "Tổng cộng".
  - Dùng ĐÚNG công thức Tổng quan (Giảm giá/Voucher/Giá vốn chỉ tính cho
    đơn GMV-status, NMV không status-scope Phí sàn/Piship/Phí AFF) —
    KHÔNG dùng công thức "Group theo" sẵn có ở Dữ liệu chi tiết (cộng thô,
    không status-scope), để tránh lẫn 2 kiểu công thức khác nhau vào 1
    bảng (xem mục 18 — 2 tab vốn đã CHỦ Ý không khớp nhau khi có đơn
    hủy/hoàn có Giảm giá/Giá vốn khác 0).
  - Backend: tách phần SELECT tính KPI dùng chung giữa `run_summary_query`
    (1 dòng tổng) và hàm mới `run_summary_by_channel_query` (1 dòng/kênh,
    `GROUP BY "salesChannel"`) thành 1 hằng số SQL
    (`_KPI_TOTALS_SELECT_SQL`) + 1 hàm dựng dict chung (`_kpi_row_to_dict`)
    — để công thức 2 nơi không bao giờ lệch nhau theo thời gian. Endpoint
    mới: `GET /api/dashboard/summary/by-channel` (cùng các filter với
    `/summary`).
  - Frontend: bảng mới tái dùng trực tiếp danh sách `KPI_CARDS` (label +
    cách tính) làm danh sách dòng, nên không cần duy trì 1 danh sách chỉ
    số thứ 2 có thể lệch với các thẻ KPI phía trên.
  - File chính: `app/query_engine.py`, `app/models.py`
    (`PnlByChannelOut`), `app/routers/dashboard.py`, `frontend/index.html`,
    `frontend/js/app.js`, `frontend/css/style.css`.

## 34. "Tổng tiền đã thanh toán" cho TikTok (dùng cột "Tổng số tiền quyết toán")

- **Phát hiện 2026-12-02** khi kiểm tra file Dòng tiền TikTok thật
  (`DT TIKTOK 1-30.11.xlsx`): trước giờ "Tổng tiền đã thanh toán" (và do
  đó "Số tiền đã thu"/"Còn lại") luôn = 0 cho TikTok vì file TikTok không
  có cột tên đúng "Tổng tiền đã thanh toán" (cột của Shopee). Nhưng
  TikTok có cột tương đương — "Tổng số tiền quyết toán" — là số tiền
  quyết toán thật cho từng đơn.
  - Verify bằng 1 đơn thật (587439164523710462): NMV − Thuế = 245.808 −
    5.328 = **240.480**, đúng khớp "Tổng số tiền quyết toán" của đơn đó
    trong file — đúng như quan hệ Tổng tiền đã thanh toán = NMV − Thuế đã
    xác nhận với Shopee ở mục 26.
  - **Đã sửa**: thêm "tong so tien quyet toan" vào danh sách từ khóa nhận
    diện cột `totalPaidAmount` (`app/cashflow_to_parquet.py`). Loại giao
    dịch "GMV thanh toán cho Quảng cáo TikTok" (chi tiêu quảng cáo cấp
    shop, không gắn với đơn nào — "ID đơn hàng liên quan" của các dòng
    này luôn là giá trị rác "/\t") vẫn bị loại, như bộ lọc "Loại giao
    dịch" == "Đơn hàng" có từ trước.
  - **Sửa tiếp 2026-12-02 (theo phản hồi của user)**: "Khoản bồi hoàn của
    nền tảng" (TikTok bồi hoàn khi đơn bị mất/hư hỏng...) ban đầu cũng bị
    loại theo bộ lọc trên, nhưng đây LÀ tiền quyết toán thật cho 1 đơn cụ
    thể — chỉ là mã đơn hàng ở cột chính ("ID đơn hàng/điều chỉnh") của
    dòng này là mã giao dịch bồi hoàn, không phải mã đơn; đơn hàng thật
    sự được bồi hoàn nằm ở cột riêng "ID đơn hàng liên quan". Verify bằng
    4 dòng thật: 1 dòng bồi hoàn 984.870 cho đơn mà "Tổng doanh thu" đã
    bị đảo ngược hoàn toàn về 0 (đơn bị hủy/mất hàng) — tiền bồi hoàn này
    thay thế đúng phần doanh thu đã mất. Đã sửa để dòng "Khoản bồi hoàn
    của nền tảng" được tính vào Tổng tiền đã thanh toán của đơn ghi ở
    "ID đơn hàng liên quan" (không phải mã ở cột chính của chính dòng
    đó).
  - **Cần hành động**: các Report Dòng tiền TikTok đã tải lên trước đây
    cần bấm **"Chuyển đổi lại"** để tính ra "Tổng tiền đã thanh toán"
    (và theo đó "Số tiền đã thu"/"Còn lại") — join này dựa vào cột được
    lưu sẵn trong Parquet của Report Dòng tiền, khác với Giá vốn/Master
    File (join hoàn toàn ở query time).
  - File chính: `app/cashflow_to_parquet.py`.

## 35. [NGHIÊM TRỌNG] Master File không upload được khi header không ở dòng 1; Giá vốn sai khi 1 mã cha có nhiều mức giá theo biến thể

- **Phát hiện 2026-12-02** khi kiểm tra random Giá vốn của vài đơn Shopee
  bằng dữ liệu thật — 2 lỗi riêng biệt:
  1. File Master File thật ("THEO DÕI PHÂN LOẠI HÀNG BB", sheet
     "Masterfile") có 3 dòng trống trước dòng tiêu đề thật (dòng tiêu đề ở
     dòng 4) — `master_to_parquet.py` trước giờ luôn đọc dòng 1 làm tiêu
     đề, nên file này **chưa bao giờ upload được**, báo lỗi "Không tìm
     thấy cột SKU trong file." **Đã sửa**: thêm cơ chế dò dòng tiêu đề
     thật (giống `cashflow_to_parquet.py` đã làm cho file Dòng tiền
     Shopee ở mục 24).
  2. File Master File thật khác ("Mẫu Master File.xlsx") có CẢ 2 cột
     "SKU" (mã cha) và "SKU phân loại" (mã biến thể) — và cùng 1 mã cha có
     thể có Giá vốn KHÁC NHAU giữa các biến thể (mã cha thật "TK01": 25/28
     biến thể giá 140.000, nhưng 3 biến thể giá 155.000). Trước giờ
     `master_to_parquet.py` chỉ đọc cột "SKU" (mã cha), nên join theo mã
     cha gộp tất cả biến thể lại và chọn Giá vốn một cách tùy ý (không
     đảm bảo đúng cho biến thể nào) — ví dụ SKU phân loại "TK01-25" có
     thể bị tính nhầm thành 140.000 thay vì 155.000 đúng của nó.
  - **Đã sửa**: `master_to_parquet.py` đọc thêm cột "SKU phân loại" (nếu
    có) thành field riêng `skuVariant`; `_master_join` (`query_engine.py`)
    giờ ưu tiên join theo đúng cột này trước tiên, sau đó mới rơi xuống 2
    cách cũ (so khớp "SKU" như biến thể, rồi so khớp theo mã cha) — xử lý
    đúng cả 3 kiểu Master File thật đã gặp.
  - Verify bằng dữ liệu thật: SKU phân loại "TK01-25" → đúng 155.000 (SKU
    phân loại "TK01-2" cùng mã cha vẫn đúng 140.000) sau khi sửa.
  - File chính: `app/master_to_parquet.py`, `app/query_engine.py`.

## 36. Nút "Xuất Excel" cho bảng "P&L theo kênh bán hàng"

- Thêm nút `⬇ Xuất Excel` vào header của bảng P&L theo kênh (tab Tổng
  quan, cạnh tiêu đề "P&L theo kênh bán hàng"), xuất ra file .xlsx với
  mỗi dòng là 1 chỉ số (giống thứ tự các thẻ KPI) và mỗi cột là 1 kênh
  bán hàng + cột "Tổng cộng".
- Làm hoàn toàn ở client (giống `exportOverviewExcel` của các thẻ KPI
  Tổng quan) bằng thư viện SheetJS đã có sẵn trong `index.html` — tái sử
  dụng dữ liệu `dash.lastPnlByChannel` đã có trên màn hình (cache lại
  trong `renderPnlByChannel`), không gọi lại API.
- File chính: `frontend/index.html`, `frontend/js/app.js`
  (`exportPnlByChannelExcel`).

## 37. [NGHIÊM TRỌNG] "Doanh số hoàn" của TikTok cộng trùng toàn bộ đơn Hủy chưa XK/Hủy sau XK

- **Phát hiện 2026-12** từ báo cáo của user: dashboard tháng 11, Tổng
  GMV + Doanh số hủy chưa XK + Doanh số hủy sau XK + Doanh số hoàn KHÔNG
  bằng Doanh số — lệch nhiều nhất ở TikTok (lệch dương ~847 triệu, đúng
  bằng tổng Hủy chưa XK + Hủy sau XK của TikTok tháng đó).
- **Nguyên nhân** (xác nhận bằng file Đơn hàng TikTok thật 2026-12-07, 56
  cột, 4.335 dòng — trước giờ chỉ có bản "Order ID"-only nên chưa kiểm tra
  được): TikTok tự điền cột "Sku Quantity of return" = TOÀN BỘ số lượng
  cho MỌI đơn bị hủy (kể cả "Hủy sau XK" — lý do "Giao gói hàng thất
  bại"), dù không hề có hoàn trả thật — nhận biết qua cột riêng
  "Cancelation/Return Type" = "Cancel" (phân biệt với "Return/Refund" —
  698 dòng hoàn trả thật trong cùng file). "Doanh số hoàn" (công thức Giá
  gốc × SL hoàn trả, không phụ thuộc trạng thái — xem mục quyết định
  21/08/2026) vì vậy cộng trùng thêm 1 lần toàn bộ giá trị các đơn đã bị
  hủy này.
- **Đã sửa CHỈ RIÊNG cho TikTok** (theo yêu cầu của user — giữ nguyên hành
  vi cho Shopee/kênh khác, vì không có bằng chứng Shopee gặp tình huống
  tương tự): field mới `cancelOrReturnType` đọc cột "Cancelation/Return
  Type" (chỉ TikTok có); khi giá trị = "Cancel" thì "Doanh số hoàn" của
  dòng đó = 0, bỏ qua SL hoàn trả. Cột không tồn tại (Shopee, Report cũ)
  → hành vi giữ nguyên y như trước.
  - Verify bằng file thật: Doanh số = 3.207.745.000; GMV + Hủy chưa XK +
    Hủy sau XK + Hoàn = 3.207.745.000 — khớp tuyệt đối (gap = 0) sau khi
    sửa.
  - File chính: `app/mapping.py` (field + keyword mới), `app/derive.py`
    (`derive_row_fields`).

## 38. Kiểm tra lại Phí sàn TikTok + xác nhận GMV quảng cáo TikTok là khoản dòng tiền, không phải doanh thu

- **Theo yêu cầu user ("kiểm tra lại phí sàn của kênh TikTok")**: verify lại
  công thức Phí sàn TikTok (mục 11) bằng file Dòng tiền thật tháng 11
  (`DT TIKTOK 1-30.11.xlsx`, sheet "Báo cáo" có sẵn số liệu tổng chính thức
  của TikTok để đối chiếu). **Kết luận: công thức đúng** — chạy qua đúng
  hàm `cashflow_excel_to_parquet`, Phí sàn (471.775.124) + Phí AFF
  (26.047.023) + Thuế (23.732.003) = 521.554.150, khớp tuyệt đối với
  "Tổng phí" TikTok tự báo cáo. Không có thay đổi code nào cho Phí sàn.
- **Phát hiện kèm theo (không phải Phí sàn)**: 7 dòng "Loại giao dịch" =
  "GMV thanh toán cho Quảng cáo TikTok" trong cùng file mang số tiền thật
  ở cột "Tổng số tiền quyết toán" (-208.265.828đ riêng tháng 11) nhưng bị
  loại hoàn toàn khỏi `included_rows` (không có Mã đơn hàng thật để join).
  Đã hỏi user: khoản này có nên trừ vào "Số tiền đã thu"/"Còn lại" không?
  **User xác nhận (2026-12-21)**: đây là khoản chi quảng cáo, bản chất chỉ
  liên quan dòng tiền, KHÔNG liên quan doanh thu → giữ nguyên hành vi hiện
  tại (không trừ vào Số tiền đã thu/Còn lại), và KHÔNG cần hiển thị bất kỳ
  đâu trên Dashboard. Đã đặt tên hằng số riêng
  (`_CASHFLOW_AD_SPEND_TRANSACTION_TYPE`) và bổ sung docstring xác nhận rõ
  đây là quyết định có chủ đích, không phải lỗi bỏ sót — tránh nhầm là bug
  cần sửa ở lần kiểm tra sau. Không đổi hành vi, 233 test vẫn pass.
  - File chính: `app/cashflow_to_parquet.py`.

## 39. [Vận hành, không phải code bug] Phí sàn TikTok tháng 12 bị tính cao bất thường do upload chồng report Dòng tiền

- **Phát hiện 2026-12-21**, cùng đợt yêu cầu kiểm tra Phí sàn ở mục 38:
  user báo tỷ lệ Phí sàn/Doanh thu thuần của TikTok tháng 12 (~44%) cao
  bất thường so với tháng 11 (~30%).
- **Nguyên nhân (xác nhận bằng cách chạy lại đúng hàm production trên file
  thật)**: KHÔNG phải lỗi công thức. TikTok luôn xuất file Dòng tiền kiểu
  "lũy kế từ đầu tháng đến ngày tải" (vd file tải ngày 14/12 phủ 01-13/12,
  file tải ngày 21/12 phủ 01-20/12 — 2 file CHỒNG NGÀY nhau). Hệ thống
  cộng dồn Phí sàn theo Mã đơn hàng trên MỌI report Dòng tiền đã upload
  (không phân biệt report nào), nên nếu cả 2 bản chồng ngày cùng tồn tại,
  tiền phí của các đơn ngày 01-13/12 bị cộng trùng 2 lần.
  - Mô phỏng lại bằng dữ liệu thật: 1 file Dòng tiền duy nhất (01-20/12)
    → tỷ lệ 25,76% (bình thường). Có thêm file chồng ngày (01-13/12) →
    tỷ lệ nhảy lên 43,82% — khớp với con số user báo (~44%).
  - User xác nhận có report Dòng tiền TikTok tháng 12 chồng ngày trên hệ
    thống thật và đã tự xóa report thừa — không cần sửa code.
- **Rủi ro lặp lại các tháng sau**: tháng nào đang chạy dở (chưa chốt) mà
  tải lại file Dòng tiền TikTok nhiều lần trong tháng đều sẽ gặp lại tình
  huống chồng ngày này nếu không xóa bản cũ trước khi upload bản mới hơn
  cùng tháng. Đã hỏi user có muốn thêm cảnh báo/chặn upload khi phát hiện
  Mã đơn hàng trùng với report Dòng tiền cùng kênh đã có sẵn — **user từ
  chối, muốn tự nhớ xóa thủ công**. Không có code nào thay đổi ở mục này.

## 40. [Hiệu năng] Lọc dữ liệu trên Dashboard bị chậm — gộp các request Supabase trùng lặp

- **Phát hiện 2026-12-21** theo phản hồi của user: "thời gian lọc dữ liệu
  bị mất rất nhiều thời gian".
- **Nguyên nhân**: mỗi lần đổi bộ lọc, frontend bắn đồng thời 2-3 request
  (`/summary` + `/summary/by-channel` + `/rows` hoặc `/rows/grouped`, xem
  `applyFiltersAndRender`/`fetchAndRenderSummary` trong `frontend/js/
  app.js`). Mỗi request lại **tự gọi riêng** `_all_ready_reports()` +
  `_all_dashboard_sources()` ở `app/routers/dashboard.py` — tức là 8 lượt
  gọi Supabase (PostgREST) độc lập mỗi request: `reports`,
  `cashflow_reports`, `combo_reports`, `master_reports`,
  `aff_channel_reports`, `sales_channels`, `inhouse_creator_handles`,
  `adjustments_reports`. Kết quả: **1 lần đổi filter = 16-24 request
  Supabase gần như cùng lúc**, trong khi dữ liệu các bảng này hầu như
  không đổi giữa các lần lọc (chỉ đổi khi có report mới được upload/xoá/
  remap) — càng nhiều report tích lũy qua các tháng, chi phí này càng lớn.
- **Sửa**: thêm `_coalesced` (single-flight) trong `app/routers/
  dashboard.py` — bọc quanh 8 hàm fetch Supabase không tham số kể trên, để
  các lệnh gọi đồng thời (từ 2-3 request Dashboard bắn cùng lúc) dùng
  chung 1 request Supabase đang chạy dở thay vì mỗi request tự bắn request
  riêng. Cùng ý tưởng single-flight như `get_local_parquet_async` đã dùng
  cho việc tải Parquet từ R2 (khoá theo `report_id`), ở đây khoá theo chính
  hàm fetch (không có tham số). Khác với cache theo thời gian (TTL): cách
  này **không bao giờ trả dữ liệu cũ** — ngay khi loạt request đồng thời
  xong, lần gọi tiếp theo (không đồng thời) luôn fetch lại từ Supabase.
- Không đổi công thức/logic nghiệp vụ nào — chỉ giảm số lượt gọi mạng dư
  thừa. Test mới: `tests/test_dashboard_sources.py::
  test_all_ready_reports_coalesces_concurrent_calls` (mô phỏng 3 lệnh gọi
  đồng thời, xác nhận Supabase chỉ thực sự được gọi 1 lần; xác nhận lệnh
  gọi sau đó, không đồng thời, vẫn fetch lại chứ không dùng kết quả cũ).
- **Chưa đụng tới** (ghi nhận nhưng chưa sửa, rủi ro thấp hơn và đụng vùng
  code Giá vốn vừa sửa ở mục 35): `_master_join` trong `app/
  query_engine.py` hiện quét lại toàn bộ Master File 2-3 lần (1 lần cho
  `mf_variant` nếu có cột `skuVariant`, và 2 lần riêng biệt — giống hệt
  nhau — cho `mf_sku_as_variant`/`mf_parent`) mỗi lần dựng `orders_working`,
  tức là mỗi request lại nhân thêm việc quét Master File dư thừa này.
  Không sửa ngay vì tác động nhỏ hơn nhiều so với mục Supabase ở trên (Master
  File thường chỉ vài trăm-vài nghìn dòng) và vùng này vừa được sửa lỗi
  nghiêm trọng ở mục 35 — cần cẩn trọng nếu đụng lại.

## 41. [Vận hành, không phải code bug] Đơn hàng có SKU combo bị nhảy double dòng trên Dữ liệu chi tiết

- **Phát hiện 2026-12-21** theo báo cáo của user kèm ảnh chụp dashboard:
  đơn TikTok `587486502082741977` (SKU "BD4558B-15") hiện **4 dòng** trên
  bảng Dữ liệu chi tiết (D4558B x2, TK4094 x2) thay vì đúng 2 dòng.
- **Nguyên nhân (xác nhận bằng cách chạy lại đúng `run_rows_query` trên
  file Đơn hàng + Combo thật)**: "BD4558B-15" là 1 combo hợp lệ trong file
  COMBO.xlsx (D4558B tỉ lệ 83,23% + TK4094 tỉ lệ 16,77% — TK4094 còn xuất
  hiện trong 27 combo khác, đúng kiểu quà tặng kèm chung, không phải mapping
  sai) — nổ đúng 2 dòng, tiền chia theo tỉ lệ cộng lại khớp tuyệt đối giá
  gốc/giảm giá gốc của đơn. Việc bị nhân thành 4 dòng là do **có ≥ 2 report
  Combo cùng tồn tại** trên hệ thống (ví dụ upload bản COMBO.xlsx cập nhật
  nhưng không xóa bản cũ) — `_combo_join` trong `app/query_engine.py` LEFT
  JOIN với TẤT CẢ report Combo đã upload (`_all_ready_combo_parquet_paths`),
  không loại trừ report nào, nên 1 đơn khớp cả 2 report → mỗi report tự nổ
  2 dòng → 4 dòng. Giống hệt lỗi "chồng report" ở mục 39, nhưng lần này ảnh
  hưởng trực tiếp tới cả Dữ liệu chi tiết (không chỉ KPI tổng).
- **Khác với Dòng tiền (period-based, có thể hợp lệ có nhiều report cùng
  kênh nếu không chồng ngày)**: Combo là bảng ánh xạ SKU tĩnh, không có lý
  do hợp lệ nào để cần ≥ 2 report Combo cùng hiệu lực.
- User xác nhận hệ thống thật đang có ≥ 2 report Combo. Đã đề xuất sửa code
  (chỉ dùng report Combo mới nhất) — **user từ chối, muốn tự xóa report
  Combo cũ/trùng thủ công**. Không có code nào thay đổi ở mục này.

## Việc còn để ngỏ (chưa làm, chờ thông tin)

- **Đa kênh khác (Lazada,...)**: áp dụng cách làm tương tự mục 10/11 khi có
  mẫu file thật.
- **Voucher cho TikTok**: hiện luôn = 0, chưa rõ TikTok có cột nào tương
  đương "Mã giảm giá của Shop" (Shopee) không — xem mục 31.

## Cache-busting frontend

Mỗi lần sửa `frontend/js/app.js` hoặc `frontend/index.html`, nhớ tăng số
`?v=N` ở 2 dòng `<script src="js/...">` cuối `index.html` — nếu không trình
duyệt có thể dùng bản JS cũ trong cache. Phiên bản hiện tại: **v=47**.

## 9. Tối ưu hóa code (reuse/simplification/efficiency)

- **Backend**: dùng chung 1 `httpx.AsyncClient`/boto3 client thay vì tạo
  mới mỗi lần gọi Supabase/R2; `db.mark_failed()` chống Report kẹt mãi ở
  "processing" nếu bước ghi lỗi cũng lỗi; gộp code trùng ở
  `query_engine.py` (4 hàm `run_*_query`), 5 router upload (Đơn hàng/Dòng
  tiền/Combo/Master File/Điều chỉnh — qua `routers/_report_crud.py`), và
  logic nhận diện cột Excel (`mapping.score_headers`/`first_match_mapping`,
  dùng lại ở `master_to_parquet.py`/`adjustments_to_parquet.py`/
  `cashflow_to_parquet.py`/`combo_to_parquet.py`); gộp 2 lượt tải Parquet
  từ R2 khi `/summary` và `/rows` chạy song song lúc cache nguội
  (`get_local_parquet_async`); bỏ cột "sku" dư thừa không ai đọc lại trong
  Parquet Đơn hàng.
- **Frontend**: gộp 5 controller tab upload/poll/list/delete gần như giống
  hệt nhau (Đơn hàng/Dòng tiền/Combo/Master File/Điều chỉnh) thành 1
  `createReportTab()` dùng chung trong `app.js`.
- File chính: `app/db.py`, `app/storage.py`, `app/query_engine.py`,
  `app/routers/_report_crud.py` (mới), `app/mapping.py`,
  `frontend/js/app.js` (`createReportTab`).
