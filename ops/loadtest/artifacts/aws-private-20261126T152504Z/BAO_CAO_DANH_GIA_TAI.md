# Báo cáo đánh giá tải riêng tư — SupplyForge AI

## 1. Phạm vi và tính tái lập

Lượt đo thực hiện trong môi trường staging cô lập trên AWS, từ `2026-11-26T15:49:42Z` đến `2026-11-26T16:02:56Z`. Công cụ tạo tải là k6 chạy trong ECS Fargate; Prometheus được khởi tạo tạm thời trong mạng riêng để thu thập metric. Kịch bản chỉ gọi hai endpoint kiểm tra tình trạng của API: `GET /health/live` ở mỗi iteration và `GET /health/ready` ở mỗi 20 iteration. Kịch bản không gọi pipeline dự báo, SHAP, LLM, nhập liệu hoặc thay đổi dữ liệu nghiệp vụ.

Các ngưỡng được cấu hình trước khi chạy gồm tỷ lệ request lỗi dưới 2%, tỷ lệ check thành công trên 98%, p95 nhỏ hơn 800 ms và p99 nhỏ hơn 1.500 ms. Do đó, đây là kết quả quan sát vận hành của một lượt chạy staging riêng tư, không phải SLA, năng lực sản xuất tổng quát, hoặc kết quả đánh giá mô hình học máy.

Mã nguồn tại thời điểm chạy: commit `e114745b0749f9358c6a0900aec94c824f68b2e6`. Cấu hình kịch bản nằm tại `infra/terraform/evaluation_harness.tf`; log, trạng thái ECS và dữ liệu Prometheus gốc được lưu cùng thư mục artifact này.

## 2. Kết quả k6

| Profile | Kịch bản tải | Kết quả | Request | Check thành công | p95 | p99 | Đánh giá theo ngưỡng |
|---|---|---:|---:|---:|---:|---:|---|
| Smoke | 2 → 5 request/s, sau đó giảm về 0 | exit 0 | 359 | 359/359 | 10,676 ms | 14,662 ms | Đạt tất cả ngưỡng đã cấu hình |
| Burst | 5 → 20 → 50 → 80 request/s, sau đó giảm về 0 | exit 99 | 8.587 | 8.587/8.587 | 5.089,341 ms | 8.183,255 ms | Không đạt ngưỡng độ trễ |

Nguồn: `k6-smoke-logs.json` và `k6-burst-logs.json` trong artifact của lượt chạy.

Ở profile smoke, độ trễ trung bình là 4,736 ms và không phát sinh request lỗi. Điều này xác nhận đường kiểm tra tình trạng API hoạt động trong mức tải nhẹ của lượt đo.

Ở profile burst, k6 không ghi nhận request lỗi hay check thất bại; tuy nhiên p95 và p99 vượt lần lượt 6,36 và 5,46 lần ngưỡng cấu hình. Đồng thời có 953 iteration bị loại bỏ vì không còn virtual user sẵn sàng; số virtual user đạt mức tối đa 160. Exit code 99 là hệ quả của việc vi phạm ngưỡng độ trễ, không phải lỗi thu thập log. Vì vậy, không được diễn giải lượt này là hệ thống đáp ứng mức mục tiêu 80 request/s.

## 3. Quan sát Prometheus

Tác vụ capture Prometheus kết thúc với exit code 0. Metric `up{job="supplyforge-api-evaluation"}` có 121 mẫu, gồm 118 mẫu bằng 1 và 3 mẫu bằng 0, tương ứng 97,5% mẫu scrape thành công trong cửa sổ quan sát. Đây chỉ là tỷ lệ mẫu scrape của lượt đo, không phải chỉ số sẵn sàng dịch vụ hay SLA.

Query request-rate trả về series, với giá trị lớn nhất quan sát được là 52,018 request/s. Ba query `server_error_rate`, `latency_p95` và `latency_p99` không trả về series metric. Do đó, báo cáo không thay thế các giá trị này bằng 0, cũng không suy diễn rằng tỷ lệ 5xx hoặc latency phía máy chủ bằng 0. Hạn chế này cho thấy cần rà soát tên và cấu hình metric Django trước lượt đánh giá vận hành tiếp theo.

Nguồn: `prometheus-capture-logs.json`; khoảng capture Unix `1795708291`–`1795708891`, bước lấy mẫu 5 giây.

## 4. Kết luận và giới hạn

Lượt đo chứng minh hạ tầng đánh giá riêng tư có thể tạo tải, thu log k6 và thu thập một phần metric Prometheus mà không mở public ingress. Kết quả smoke đạt các ngưỡng đặt trước; ngược lại, profile burst bộc lộ giới hạn rõ ràng về độ trễ và năng lực tạo iteration của cấu hình đã đo. Các kết quả này không được dùng để kết luận về chất lượng phân loại rủi ro SKU, dữ liệu Mẹ & Bé, hiệu quả SHAP hay tác động tài chính.

Sau khi lưu artifact, runtime đánh giá tạm thời đã được teardown: API và worker có desired/running/pending bằng 0; dịch vụ Prometheus tạm thời không còn hoạt động; RDS, Redis, NAT gateway, private DNS namespace và security group có vòng đời `ephemeral-evaluation` đã được xóa. S3/ECR, Terraform state và các resource nền tảng không thuộc runtime tạm được giữ nguyên.

