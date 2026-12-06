# Báo cáo kiểm thử tải cục bộ — SupplyForge AI

## 1. Phạm vi và môi trường

Lượt đo chạy trên máy cục bộ từ 2026-11-30T15:15:50Z đến 2026-11-30T15:20:13Z. Máy dùng Intel(R) Core(TM) i7-8550U CPU @ 1.80GHz, 8 luồng xử lý và 7.7 GiB bộ nhớ vật lý. Hệ điều hành là Linux 6.18.33.1-microsoft-standard-WSL2.

Dịch vụ được chạy cục bộ bằng Gunicorn với ba worker và SQLite. Công cụ tạo tải chạy trong container k6 tạm thời trên cùng máy. Kịch bản chỉ gọi chức năng kiểm tra trạng thái sống. Nó không thực hiện đăng nhập, truy xuất dashboard, nhập dữ liệu, dự báo rủi ro, tạo giải thích hoặc thay đổi dữ liệu nghiệp vụ.

Vì bộ tạo tải và dịch vụ cùng dùng một máy, kết quả phản ánh năng lực của cấu hình local end-to-end. Kết quả không đại diện cho năng lực production hoặc hạ tầng AWS.

## 2. Tiêu chí đánh giá

Ngưỡng đặt trước gồm tỷ lệ lỗi dưới 1%, tỷ lệ kiểm tra thành công trên 99%, p95 dưới 800 ms và p99 dưới 1.500 ms.

## 3. Kết quả k6

| Kịch bản | Số yêu cầu | Kiểm tra thành công | Tỷ lệ lỗi | Trung bình | p95 | p99 | Lớn nhất | Lượt tạo tải bị bỏ qua | Đánh giá |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Smoke | 569 | 569/569 | 0.00% | 9.372 ms | 4.088 ms | 5.582 ms | 3785.143 ms | 0 | Đạt |
| Burst | 18.899 | 18899/18899 | 0.00% | 4515.465 ms | 11055.147 ms | 14077.169 ms | 31638.156 ms | 36.361 | Không đạt |

Kịch bản smoke xác định phản hồi của dịch vụ ở tải nhẹ. Kịch bản burst tăng dần đến 800 yêu cầu/giây. Một lượt tạo tải bị bỏ qua thể hiện bộ tạo tải không khởi tạo được lượt mới đúng thời điểm. Chỉ số này phải được đọc cùng p95, p99 và tài nguyên máy.

## 4. Quan sát tài nguyên cục bộ

Đã ghi 234 mẫu tài nguyên, mỗi giây một mẫu. Tổng CPU hiển thị ở đây là tổng giá trị %CPU của các tiến trình Gunicorn; trên máy nhiều luồng, giá trị này có thể vượt 100%.

| Chỉ số | Giá trị quan sát |
|---|---:|
| Số worker Gunicorn lớn nhất | 4 |
| %CPU Gunicorn lớn nhất | 366.1% |
| RSS Gunicorn lớn nhất | 1099.2 MiB |
| Bộ nhớ host còn khả dụng thấp nhất | 6077.1 MiB |

Các số liệu này chỉ phản ánh tiến trình backend và máy cục bộ. Chúng không đo MySQL, Redis, Celery hoặc luồng nghiệp vụ, vì các thành phần đó không nằm trong phạm vi lượt đo.

## 5. Kết luận và giới hạn

Trong phạm vi endpoint kiểm tra trạng thái, cấu hình local không đáp ứng đầy đủ các ngưỡng đã đặt trước ở lượt burst này.

Không dùng kết quả này để khẳng định năng lực của luồng nghiệp vụ, chất lượng mô hình, khả năng dự báo, khả năng giải thích hoặc năng lực production. SQLite và bộ tạo tải cùng nằm trên một máy, nên điểm nghẽn có thể thuộc backend, bộ tạo tải hoặc tài nguyên dùng chung. Một lượt đánh giá tiếp theo cần tách bộ tạo tải khỏi dịch vụ và dùng MySQL, Redis cùng các luồng nghiệp vụ đọc thực tế.

*Nguồn: Artefact kiểm thử tải cục bộ được tạo ngày 2026-11-30.*
