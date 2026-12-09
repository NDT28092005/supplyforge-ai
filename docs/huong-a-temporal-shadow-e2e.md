# Hướng A — kiểm chứng temporal, import CSV lớn và E2E

**Cập nhật cuối:** 07/12/2026  
**Trạng thái:** Hoàn thành và đang chạy ở Docker local.  
**Mục tiêu:** chứng minh đề tài có chiều sâu ML/AI nhưng không làm thay đổi cách merchant vận hành hệ thống.

> Quy tắc bất biến: kết quả **“Đối chiếu kết quả theo thời gian”** chỉ là bằng chứng nghiên cứu. Nó không thay đổi nhóm rủi ro, điểm ưu tiên, thứ tự bảng, cảnh báo, hành động hoặc khuyến nghị mà merchant đang dùng.

## 1. Tóm tắt kết quả

- Đã triển khai candidate temporal theo cơ chế `SHADOW` có version, checksum, temporal split và split-conformal 90%.
- Đã import thật qua giao diện Docker local file CSV 109.750 dòng; job hoàn tất, dashboard phân đúng 5.000 SKU thành bốn nhóm, drawer của bốn SKU mẫu khớp tính tay.
- Đã tạo một tài khoản thử nghiệm chỉ trong Docker local và xác nhận đăng nhập qua giao diện. Không đưa thông tin đăng nhập vào tài liệu, log hay mã nguồn.
- Đã kiểm thử hồi quy toàn bộ backend trong chính image deploy: **633/633 đạt, 1 skip theo thiết kế**.
- E2E Playwright: **10/10 đạt** trên Angular source và **10/10 đạt** trên bundle frontend Docker.
- Docker local đang healthy. Frontend giữ API cùng origin và vẫn gọi được API sau khi chỉ restart backend; merchant không còn bị lỗi 502 do Nginx giữ IP container cũ.

## 2. Hướng A đã triển khai

| Hạng mục | Cách thực hiện | Trạng thái |
| --- | --- | --- |
| Chia dữ liệu theo thời gian | Train/validation/test theo thời gian; validation chọn model, phần validation sau hiệu chỉnh uncertainty, test chỉ để báo cáo. | Hoàn thành |
| Độ không chắc chắn | Split-conformal đa lớp, coverage mục tiêu 90%, prediction set và tỷ lệ cần xem thêm được lưu trong artifact. | Hoàn thành |
| An toàn nghiệp vụ | Candidate chỉ được stage `SHADOW`; command từ chối `CANARY` và `ACTIVE`. | Hoàn thành |
| API nghiên cứu | `GET /api/v1/risk/assessments/{id}/temporal-research` chỉ đọc evidence đã lưu, không inference live, không ghi đè rule. | Hoàn thành |
| UX merchant | Nội dung tiếng Việt dễ hiểu: “Đối chiếu kết quả theo thời gian”, “Kết quả tham khảo”, “Cần xem thêm”. Không dùng huy hiệu AI, emoji hay icon trang trí. | Hoàn thành |
| Hiệu năng dashboard | Danh sách dùng payload có sẵn, không gọi API theo từng SKU; evidence chỉ tải khi merchant mở drawer. | Hoàn thành |
| Kiểm thử thực tế | Import file lớn có nhiễu hợp lệ qua UI Docker local, đối chiếu số import, phân nhóm và bốn SKU mẫu. | Hoàn thành |

### Rào chắn để không ảnh hưởng logic hiện có

- Candidate temporal bắt buộc là research-only (`SHADOW`).
- Rule priority CSV hiện hành vẫn là nguồn quyết định duy nhất cho dashboard và hành động.
- Chỉ công bố chỉ số uncertainty khi cohort đủ trưởng thành (ít nhất 100 bản ghi); lát cắt cần ít nhất 30 bản ghi.
- Temporal evidence chỉ áp dụng CSV, không trộn nguồn Odoo.
- Khi chưa có candidate/evidence hợp lệ, UI hiển thị “Chưa có dữ liệu đối chiếu”, không hiển thị lỗi kỹ thuật kiểu đường dẫn model/manifest.

## 3. Cải tiến độ bền runtime đã phát hiện khi E2E

Các mục dưới đây là sửa lỗi đóng gói/deploy; không thay đổi công thức điểm rủi ro hay nghiệp vụ merchant.

| Vấn đề phát hiện | Cách sửa | Kết quả kiểm chứng |
| --- | --- | --- |
| Job import hoàn tất nhưng thiếu `result_summary_json` | Lưu summary trước khi cập nhật progress cuối. | Regression riêng đạt; UI hàng chờ hiển thị đúng tổng kết import. |
| Image thiếu một số đường dẫn runtime legacy | Đóng gói policy/schema/model, feature-store immutable, contracts và Nginx config ở đúng cả đường dẫn root lẫn `/app`; cấp quyền ghi tối thiểu cho runtime. | XGBoost, feature store, snapshot contract và full suite trong container đều đạt. |
| Feature store không có trong Docker context | Chỉ cho phép hai artifact immutable cần để serving đi qua `.dockerignore`; không đưa toàn bộ dữ liệu phát sinh vào image. | `ModelLoaderService` nạp 940 SKU, XGBoost + calibrator + TreeSHAP sẵn sàng. |
| Nginx giữ IP cũ khi backend container được thay | Dùng Docker DNS `127.0.0.11` với resolver động, giữ nguyên `$request_uri` khi proxy. | Chỉ recreate backend, không restart frontend; `/api/v1/ping` và `/health/ready` qua frontend vẫn HTTP 200. |
| Nginx cấu hình 2.048 kết nối/worker nhưng container chỉ mở 1.024 file descriptor | Đặt `nofile` riêng cho service frontend là 4.096 (soft/hard), không thay đổi giới hạn các service khác. | Recreate frontend; `ulimit -n` = 4.096, `nginx -t` không còn warning và hai endpoint qua frontend vẫn HTTP 200. |
| Celery Beat liên tục restart | Ghi database lịch vào `/app/data/celerybeat-schedule`, là thư mục runtime đã cấp quyền ghi. | Beat healthy ổn định; không thay đổi lịch/tác vụ định kỳ. |

## 4. Bộ dữ liệu import lớn, nhiễu nhưng hợp lệ

| Hạng mục | Giá trị |
| --- | --- |
| File | `test-data/e2e_noisy_import_5000_skus.csv` |
| Script tái tạo | `scratch/generate_noisy_import_dataset.py` |
| Seed | `20261029` |
| Dung lượng | 20.897.668 bytes |
| SHA-256 | `448cd994fdc4b60b146ccbf4e5682318b4576e3a9f0226ddaee046862efef011` |
| Dòng dữ liệu, không tính header | 109.750 |
| Mốc dữ liệu/snapshot | 29/10/2026 |
| SKU | 5.000 |

Tạo lại đúng file:

```bash
python3 scratch/generate_noisy_import_dataset.py
sha256sum test-data/e2e_noisy_import_5000_skus.csv
```

| Thành phần | SKU | Dòng | Ý nghĩa kiểm thử |
| --- | ---: | ---: | --- |
| `NOISY-CRIT-*` | 1.250 | 3.750 `COMPLETED` | Không bán trong 90 ngày gần nhất. |
| `NOISY-HIGH-*` | 1.250 | 18.750 `COMPLETED` | Bán thưa, lần bán gần nhất khoảng 45–48 ngày. |
| `NOISY-MED-*` | 1.250 | 30.000 `COMPLETED` | Bán gián đoạn, lần bán gần nhất khoảng 18–21 ngày. |
| `NOISY-LOW-*` | 1.250 | 56.250 `COMPLETED` | Bán đều, lần bán gần nhất 0–1 ngày. |
| Nhiễu hợp lệ | — | 500 `CANCELLED` | Có cho audit, không trở thành fulfilled demand. |
| Nhiễu hợp lệ | — | 500 bản sao chính xác | Kiểm tra deduplication trong file. |

Các cột: `order_id`, `item_sku`, `product_name`, `quantity`, `price`, `cost`, `stock`, `order_date`, `order_status`, `return_id`, `not_calculate_money`, `warehouse`, `inventory_as_of_date`, `inventory_snapshot_id`, `lifecycle_status`.

Giá bán dao động nhẹ như dữ liệu xuất bán thông thường; giá vốn và snapshot tồn kho được giữ cố định theo SKU để không tạo mâu thuẫn tồn kho giả.

## 5. Kết quả import thật qua UI Docker local

Tài khoản local đã đăng nhập, file phía trên đã được import qua UI. Không xoá/reset dữ liệu hoặc tài khoản test sau khi kiểm thử.

| Bằng chứng | Giá trị |
| --- | --- |
| Job | `750e4fd9-2f2e-4078-bdfd-4511d3970303` |
| Ingestion session | `9e3fe96c-5187-404c-9c26-f255f345b373` |
| Dataset version | `6cab78ac-615d-442c-8dc6-8dec46b027ce` |
| Assessment run | `930252aa-ec2f-4f4a-bcb7-d0b7c7fe2f99` |
| Trạng thái job | `COMPLETED`, 100%, retry 2 |

### Số import phải thấy và kết quả thực tế

| Chỉ số | Kỳ vọng | Thực tế |
| --- | ---: | ---: |
| `rows_received` | 109.750 | 109.750 |
| `duplicate_rows` | 500 | 500 |
| `rows_valid` / `new_rows` | 109.250 / 109.250 | 109.250 / 109.250 |
| `rows_rejected` | 0 | 0 |
| `products_count` | 5.000 | 5.000 |
| `orders_count` / `order_items_count` | 109.250 / 109.250 | 109.250 / 109.250 |
| `inventory_snapshots_created` | 5.000 | 5.000 |
| `inventory_snapshot_incomplete_skus` | 0 | 0 |

500 dòng `CANCELLED` là record audit hợp lệ; query demand loại chúng ra. 500 bản sao bị trừ khỏi kết quả valid/new.

### Phân nhóm trên dashboard sau assessment CSV

| Nhóm merchant nhìn thấy | Kỳ vọng | Thực tế |
| --- | ---: | ---: |
| Khẩn cấp (`CRITICAL`) | 1.250 | 1.250 |
| Rủi ro cao (`HIGH_RISK`) | 1.250 | 1.250 |
| Cần theo dõi (`MEDIUM_RISK`) | 1.250 | 1.250 |
| Bán ổn định (`LOW_RISK`) | 1.250 | 1.250 |
| Tổng SKU đủ điều kiện | 5.000 | 5.000 |

## 6. Đối chiếu tính tay để merchant kiểm tra UI

Rule CSV đang dùng, với mỗi thành phần tối đa theo đúng code vận hành:

```text
Điểm = min(100,
  min(1, ngày từ lần bán cuối / 90) × 40
  + tỷ lệ ngày không có đơn × 25
  + (20 nếu không bán 30 ngày)
  + mức phủ tồn kho × 15)

>= 85 hoặc không bán 90 ngày: Khẩn cấp
>= 65: Rủi ro cao
>= 40: Cần theo dõi
< 40: Bán ổn định
```

Tất cả SKU fixture đều có tồn kho đủ cao để phần “mức phủ tồn kho” đạt 15 điểm. UI làm tròn điểm để dễ đọc; số trong cột “Điểm UI” là giá trị đã quan sát.

| SKU mở trong drawer | Số lượng bán 90 ngày / 30 ngày | Tỷ lệ ngày không có đơn 90 ngày | Ngày từ lần bán cuối | Tính tay theo rule | Điểm UI | Nhóm UI |
| --- | --- | ---: | ---: | --- | ---: | --- |
| `NOISY-CRIT-0001` | 0 / 0 | 100,00% | 97 | `40 + 25 + 20 + 15 = 100` | 100 | Khẩn cấp |
| `NOISY-HIGH-0001` | 15 / 0 | 83,33% | 47 | khoảng `20,9 + 20,8 + 20 + 15 = 76,7` | 77 | Rủi ro cao |
| `NOISY-MED-0001` | 27 / 4 | 73,33% | 20 | khoảng `8,9 + 18,3 + 0 + 15 = 42,2` | 42 | Cần theo dõi |
| `NOISY-LOW-0001` | 110 / 35 | 51,11% | 2 | khoảng `0,9 + 12,8 + 0 + 15 = 28,7` | 29 | Bán ổn định |

Các con số bán 90/30 ngày, tỷ lệ ngày không có đơn và ngày từ lần bán cuối ở bảng trên đã được lấy từ assessment/drawer của UI. Số lượng bán không đồng nghĩa với số ngày có đơn (một ngày có thể bán nhiều hơn một sản phẩm), vì vậy tỷ lệ ngày không có đơn được ghi riêng để merchant đối chiếu đúng thành phần điểm. Chênh lệch phần thập phân nhỏ là do UI làm tròn; nhãn nhóm và điểm UI khớp rule sau khi làm tròn.

## 7. Kịch bản E2E tái lập

1. Mở `http://localhost:4200`, đăng nhập tài khoản test Docker local.
2. Vào **Nhập dữ liệu**, chọn `test-data/e2e_noisy_import_5000_skus.csv` và đối chiếu SHA-256.
3. Mapping đủ các cột, đặc biệt: ngày snapshot, mã snapshot và lifecycle.
4. Xác nhận xử lý; trong hàng chờ đối chiếu tám số ở bảng import.
5. Mở dashboard CSV; đối chiếu 5.000 SKU đủ điều kiện và bốn nhóm, mỗi nhóm 1.250.
6. Lọc/nhập từng prefix `NOISY-CRIT-`, `NOISY-HIGH-`, `NOISY-MED-`, `NOISY-LOW-`; mở SKU `0001` và so bảng tính tay.
7. Mở/đóng drawer, lọc và phân trang. Chỉ drawer mới gọi API evidence temporal; danh sách không được gọi API theo từng SKU.
8. Khối temporal chỉ được nói rõ là “Kết quả tham khảo”; không được làm đổi risk badge, thứ tự hay hành động hiện tại.

Không dùng dataset này để mô phỏng doanh thu thật, fairness ngành hàng hoặc kết quả tài chính. Nó là synthetic deterministic phục vụ kiểm thử tải, dedupe, mapping, snapshot tồn kho và rule risk.

### Lệnh chạy lại E2E dữ liệu lớn trong Docker

Image deploy không mang theo fixture synthetic 20 MB. Điều này tránh làm nặng image production; khi kiểm thử, mount file trong checkout ở chế độ chỉ đọc. Chạy từ thư mục gốc dự án:

```bash
docker compose up -d
docker compose run --rm --no-deps \
  -v "$PWD/test-data:/test-data:ro" \
  -e RUN_E2E_NOISY_IMPORT=1 \
  backend python manage.py test \
  supplyforge.tests.test_e2e_noisy_import_manual --verbosity 1
```

Lệnh đã được chạy lại với image Docker hiện tại: **1/1 đạt trong 115,645 giây**. Test tự xác nhận 109.750 dòng nhận vào, 109.250 dòng mới/hợp lệ, 500 bản sao, 5.000 SKU/tồn kho và bốn nhóm rủi ro, mỗi nhóm 1.250 SKU. Có thể đặt biến `E2E_NOISY_IMPORT_FIXTURE` nếu CI lưu file ở vị trí khác; không copy fixture vào image deploy.

## 8. Kiểm thử đã chạy

| Lệnh/luồng | Kết quả |
| --- | --- |
| `docker compose run --rm --no-deps backend python manage.py test supplyforge --verbosity 1` | **633/633 đạt**, 1 skipped theo thiết kế, **127,244 giây**; chạy lại trong image Docker hiện tại. |
| Regression temporal giữ nguyên logic vận hành (`test_temporal_demand_contract`, `test_slow_moving_alert_outcomes`) | **36/36 đạt trong 3,635 giây**; candidate chỉ ghi evidence SHADOW, không ghi đè nhóm rủi ro hay điểm ưu tiên rule. |
| Regression image đường dẫn/runtime (`test_feature_snapshot_engine`, `test_p1_scale_acceptance`, `test_ml_model`) | **13/13 đạt**. |
| Regression summary background job | **3/3 đạt**. |
| Regression các lỗi Docker runtime trước đó | **53/53 đạt**. |
| E2E backend dữ liệu lớn | **1/1 đạt trong 115,645 giây**: chạy trong Docker với volume fixture read-only; 109.750 dòng, 5.000 SKU, 4 nhóm × 1.250. |
| `npm run build` frontend production | Thành công, bundle initial 2,59 MB (ước tính transfer 606,55 kB), 171,237 giây. |
| Playwright E2E Angular source | **10/10 đạt**. |
| Playwright E2E bundle frontend Docker | **10/10 đạt trong 36,2 giây** trên desktop Chromium và Pixel 7. |
| `npm audit --omit=dev --json` | 0 lỗ hổng dependency production. |
| `git diff --check` | Không có whitespace error. |
| `nginx -t` với config runtime | Thành công. |
| Smoke Docker qua frontend | `/health/ready` và `/api/v1/ping` đều HTTP 200. |
| Test restart deploy | Recreate **backend duy nhất**, frontend không restart; hai endpoint qua frontend vẫn HTTP 200. |

### Ghi nhận hiệu năng

Lượt import thật qua UI trước đó hoàn thành import và assessment trong **93,453 giây** cho 109.750 dòng, xấp xỉ **1.174 dòng nguồn/giây** trên máy local. Lượt tái lập mới nhất trong database test độc lập mất **115,645 giây** vì phải tạo database và persist toàn bộ fixture từ đầu. Cả hai là số đo kỹ thuật end-to-end có persist và rule assessment, không phải SLA production.

Dashboard tránh N+1 request vì danh sách đã có payload cần thiết; temporal evidence chỉ tải lúc merchant chủ động mở một SKU. Điều này giữ UI mượt khi có 5.000 SKU.

## 9. Trạng thái Docker local cuối

- Backend, frontend, MySQL, Redis, Celery data/ML/decision/integration và Celery Beat đều healthy.
- Migrate đã hoàn tất trước backend.
- `http://localhost:4200/api/v1/ping` đi qua Nginx cùng origin, không gọi host bên ngoài.
- `http://localhost:4200/health/ready` báo database và Redis sẵn sàng.
- Dữ liệu import, job fail cũ và dữ liệu/tài khoản thử nghiệm được giữ lại để truy vết; không có thao tác xoá/reset merchant data.

### Kiểm tra lại tài khoản demo

Lần kiểm tra cuối xác nhận một tài khoản merchant demo cục bộ đang `ACTIVE`, đã xác thực email, có quyền `OWNER`, là chủ workspace của lượt import này và có membership `OWNER` hợp lệ. Workspace đó vẫn chứa đúng **5.000 sản phẩm** và **109.250 đơn** của dataset ở trên. Không tạo tài khoản trùng, không thay đổi mật khẩu và không đưa email/mật khẩu vào tài liệu, log hoặc mã nguồn mới. Đây là account chỉ dành cho Docker local; không dùng thông tin khách hàng thật hoặc tài khoản bên ngoài.

Evidence browser (screenshot, trace nội bộ, network đã hạn chế dữ liệu nhạy cảm) nằm ngoài repository tại `/home/tungn/supplyforge-e2e-evidence/live-import`.

## 10. Diễn giải academic đúng mức

Temporal candidate là điểm cộng để trình bày khóa luận: temporal split/embargo, artifact checksum, prediction set, calibration và human-in-the-loop khi model mơ hồ. Tuy nhiên cần nói đúng:

- Coverage 90% là bằng chứng held-out, không phải cam kết khi thị trường thay đổi.
- Model temporal chưa promotion; cần feature parity theo workspace, shadow cohort đủ trưởng thành và governance độc lập trước mọi thay đổi vận hành.
- Model doanh số không thay thế snapshot tồn kho/giá vốn có ngày xác minh.
- Không overclaim quan hệ nhân quả, lợi ích tài chính hay khả năng tự động quyết định.

Sơ đồ trình bày ngắn gọn:

```text
Đơn hoàn tất theo thời gian
        ↓
Feature không leakage → train/validation/test theo thời gian
        ↓
Candidate + split-conformal → SHADOW evidence (chỉ tham khảo)
        ↓
Coverage / prediction set / “Cần xem thêm”
        ↓
Merchant vẫn quyết định dựa trên rule, tồn kho và hành động vận hành hiện có
```

## 11. Tệp cần review

- `config/temporal_demand_risk_uncertainty_contract.json`
- `backend/supplyforge/ml/temporal_benchmark.py`
- `backend/supplyforge/management/commands/stage_temporal_demand_candidate.py`
- `backend/supplyforge/services/temporal_candidate_model.py`
- `backend/supplyforge/services/slow_moving_candidate_shadow.py`
- `backend/supplyforge/services/slow_moving_run_service.py`
- `frontend/src/app/slow-moving-risk-dashboard/slow-moving-risk-dashboard.component.{ts,html,css}`
- `frontend/e2e/` và `frontend/playwright.config.ts`
- `backend/Dockerfile`, `frontend/nginx.conf`, `frontend/nginx-main.conf`, `docker-compose.yml`
- `backend/supplyforge/tests/test_e2e_noisy_import_manual.py`
- `scratch/generate_noisy_import_dataset.py`

## 12. Bổ sung luồng import nền và trải nghiệm dữ liệu (Plan B)

Mục tiêu UX của phần này là giữ nguyên wizard **tải tệp → kiểm tra → xác nhận cột → kết quả kiểm tra**. Hàng chờ là nơi theo dõi tùy chọn, không phải một màn hình bắt buộc hay đường tắt bỏ qua kiểm tra dữ liệu.

### Quy tắc đã triển khai

1. Mọi tệp CSV đều được profile và kiểm tra định dạng trong wizard trước; kích thước tệp không còn tự đưa browser sang Queue.
2. Chỉ import **bổ sung** sau khi merchant xác nhận đủ `Mã SKU`, `Ngày giao dịch`, `Số lượng` mới tạo background job từ `sessionId` đã profile. Worker dùng đúng mapping đã xác nhận, không ghi đè bằng suy đoán cột.
3. Background job chỉ publish sau các checkpoint lake/operational/risk hoàn tất. Trong lúc chạy, dashboard tiếp tục đọc dataset đã active.
4. Job hoàn tất sẽ invalidate cache theo workspace và hiển thị thông báo: **“Dữ liệu đã cập nhật.”** Job fail/cancel giữ dataset active không đổi; thông báo dẫn về màn kết quả kiểm tra của session thay vì đẩy merchant vào Queue.
5. Queue có hai truy vấn độc lập: job đang chạy (poll có điều kiện) và lịch sử phân trang (`history_only`, `page`, `pageSize`). UI chỉ áp dụng lại binding progress khi payload thực sự đổi; thanh tiến độ dùng `width` CSS transition 360 ms, không chạy animation DOM lặp lại.
6. Cache tab là tenant-scoped, memory + `sessionStorage`, TTL 5 phút. Các query CSV nặng (tổng quan, rủi ro/cursor page, vốn/page, quyết định/page, mua hàng) trả ngay cache khi quay lại tab. Cache workspace chỉ bị xoá khi dataset publish thành công hoặc import mới hoàn tất.

### Thiết kế Queue

- Palette: giấy trắng `#ffffff`, nền ứng dụng `#f5f7f9`, chữ than xanh `#172033`, action xanh vận hành `#1e5bb8`, trạng thái thành công xanh lá đậm `#166534`, lỗi đỏ `#b91c1c`.
- Typography: kế thừa font ứng dụng; số dùng `font-variant-numeric: tabular-nums`, không dùng monospace.
- Bố cục: một header hành động, tiến trình đang chạy, rồi lịch sử phân trang. Không có gradient, pulse, icon trang trí, hay nhãn “AI”.
- Motion: duy nhất transition phản hồi cho độ rộng progress bar; tôn trọng `prefers-reduced-motion`.

### Evidence cần chạy lại sau khi build image mới

- `test_confirmed_async_ingestion`: mapping thiếu/cột sai không tạo job; mapping hợp lệ tạo đúng một job idempotent; worker giữ mapping merchant xác nhận.
- `test_job_list_pagination`: lịch sử chỉ trả terminal jobs và có metadata page chuẩn.
- Browser E2E: vào tab Dashboard/Rủi ro/Vốn/Quyết định rồi quay lại phải có dữ liệu ngay; incremental import giữ dashboard cũ, completion hiển thị thông báo và lần mở tab tiếp theo có dataset mới; failure dẫn về profile session.
- Docker rebuild trước E2E vì container hiện chạy image cũ và không bind-mount source.

### Kiểm chứng lại sau thay đổi Plan B

- Frontend production build: thành công.
- Backend regression import/queue/pagination: `11/11` đạt, gồm cả ràng buộc endpoint async từ chối phiên Nhập mới (`ASYNC_INCREMENTAL_ONLY`).
- Playwright trên bundle Docker mới: `16/16` đạt trên Chromium desktop và Pixel 7. Bộ test bao phủ wizard tệp lớn, mapping xác nhận, import bổ sung chạy nền/quay về dashboard, completion notice, lỗi validation về profile và cache tab Rủi ro.
- Smoke cùng origin: `/health/ready` và `/api/v1/ping` đều trả `200` qua `http://localhost:4200`.
