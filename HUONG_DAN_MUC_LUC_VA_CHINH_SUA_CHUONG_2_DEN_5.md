# Hướng dẫn thống nhất mục lục và phạm vi nội dung Chương 2–5

Tài liệu này thay thế toàn bộ các file hướng dẫn Chương 2, 3 và 4 trước đây. Chỉ dùng file này để tránh xung đột.

Hướng dẫn được đối chiếu với Google Docs hiện tại. Mỗi lần tìm dùng `Ctrl+F` bằng đúng cụm đặt trong dấu `` ` ``. Khi cần cắt một mục, chọn từ heading tìm được đến ngay trước heading ở cột **Dừng trước**.

Không cập nhật mục lục tự động trong bước này. Chỉ sửa heading và nội dung. Khi toàn bộ heading đã ổn định, mới cập nhật mục lục một lần.

## A. Quy tắc chung

### A.1. Bốn cấp heading tối đa

| Cấp | Google Docs style | Ví dụ |
|---|---|---|
| 1 | Heading 1 | `Chương 2. CƠ SỞ LÝ THUYẾT VÀ CÁC NGHIÊN CỨU LIÊN QUAN` |
| 2 | Heading 2 | `2.2. Nhu cầu gián đoạn và các đặc trưng chuỗi thời gian` |
| 3 | Heading 3 | `2.2.1. Tỷ lệ ngày không phát sinh giao dịch và các đặc trưng thống kê` |
| 4 | Heading 4 | `2.2.1.1. Tỷ lệ ngày không phát sinh giao dịch ghi nhận` |

Không tạo `2.2.1.1.1` hoặc `4.5.2.1.1`. Các mục hiện có đã chỉ cần tối đa bốn cấp; việc sửa dưới đây chỉ chuẩn hóa tên và đánh số.

### A.2. Quy ước thuật ngữ và viết tắt

Ngay dưới heading `DANH MỤC TỪ VIẾT TẮT`, chèn ghi chú này trước bảng:

> **Quy ước sử dụng thuật ngữ.** Các thuật ngữ không chuyển sang tiếng Việt được liệt kê trong bảng dưới đây. Sau lần định nghĩa này, nội dung khóa luận chỉ dùng dạng viết tắt. Không viết xen kẽ thuật ngữ tiếng Việt và tiếng Anh trong cùng một cụm từ.

Thêm hoặc chuẩn hóa các dòng sau trong bảng danh mục từ viết tắt:

| Viết tắt | Thuật ngữ đầy đủ | Cách dùng trong nội dung |
|---|---|---|
| SKU | Stock Keeping Unit | Chỉ dùng `SKU` |
| ADI | Average Demand Interval | Chỉ dùng `ADI` |
| CV² | Squared Coefficient of Variation | Chỉ dùng `CV²` |
| XAI | Explainable Artificial Intelligence | Chỉ dùng `XAI` |
| SHAP | SHapley Additive exPlanations | Chỉ dùng `SHAP` |
| LLM | Large Language Model | Chỉ dùng `LLM` |
| DSS | Decision Support System | Chỉ dùng `DSS` |
| API | Application Programming Interface | Chỉ dùng `API` |
| PII | Personally Identifiable Information | Chỉ dùng `PII` |
| ERP | Enterprise Resource Planning | Chỉ dùng `ERP` |
| JWT | JSON Web Token | Chỉ dùng `JWT` |
| RBAC | Role-Based Access Control | Chỉ dùng `RBAC` |
| UAT | User Acceptance Testing | Chỉ dùng `UAT` |
| SBA | Syntetos–Boylan Approximation | Chỉ dùng `SBA` |
| TSB | Teunter–Syntetos–Babai | Chỉ dùng `TSB` |
| BABOK | Business Analysis Body of Knowledge | Chỉ dùng `BABOK` |
| CSV | Comma-Separated Values | Chỉ dùng `CSV` |
| REST | Representational State Transfer | Chỉ dùng `REST` |
| SLA | Service Level Agreement | Chỉ dùng `SLA` |
| k6 | Công cụ kiểm thử tải | Giữ nguyên `k6` |
| Prometheus | Công cụ giám sát | Giữ nguyên `Prometheus` |
| CRITICAL, HIGH_RISK, MEDIUM_RISK, LOW_RISK | Mã nhãn rủi ro | Giữ nguyên mã nhãn |

Sau đó, sửa thống nhất trong toàn luận văn:

| Không dùng | Dùng |
|---|---|
| `cutoff` | `mốc quyết định` |
| `feature` | `đặc trưng` |
| `feature contract` | `hợp đồng đặc trưng` |
| `outcome` | `kết quả tương lai` |
| `baseline` | `mô hình cơ sở` |
| `snapshot` | `bản ghi tại mốc quyết định` |
| `leakage` | `rò rỉ dữ liệu tương lai` |
| `provenance` | `nguồn gốc dữ liệu` |
| `metadata` | `thuộc tính mô tả` |
| `quality dashboard` | `bảng điều khiển chất lượng dữ liệu` |
| `tenant` | `phạm vi dữ liệu của người dùng` |
| `guardrail` | `cơ chế chặn` |
| `stakeholder` | `bên liên quan` |

Tên riêng của phần mềm hoặc thư viện như `Prometheus`, `Celery`, `Odoo`, `LightGBM`, `XGBoost` được giữ nguyên và chỉ xuất hiện khi cần mô tả đúng công nghệ.

### A.3. Ranh giới nội dung giữa các chương

| Chương | Chỉ trả lời | Không đưa vào |
|---|---|---|
| 2 | Lý thuyết, khái niệm, nghiên cứu liên quan | Dữ liệu KLTN, ngưỡng nhãn, kết quả, file hoặc metric |
| 3 | Dữ liệu KLTN, nhãn, đặc trưng, mô hình và giao thức | Kết quả model, kết quả SHAP, hiệu năng hệ thống |
| 4 | Yêu cầu, thiết kế, phần đã hiện thực và phần mở rộng | Lý thuyết lặp lại, metric, kết luận hiệu quả |
| 5 | Bằng chứng, kết quả và thảo luận | Thiết kế lại phương pháp hoặc mô tả lại kiến trúc |

Phạm vi bắt buộc của KLTN: đầu ra là rủi ro nhu cầu đã hoàn tất thấp trong tương lai của SKU. Không kết luận trực tiếp tồn kho dư thừa, vốn bị khóa, nguyên nhân bán chậm hoặc hiệu quả của hành động nghiệp vụ.

Chỉ dùng dữ liệu, mã nguồn, nhật ký và tệp bằng chứng của KLTN. Không dùng dữ liệu Online Retail, notebook cũ, demo, kết quả NCKH hoặc kết quả không truy được nguồn để làm kết quả luận văn.

---

## B. Cây heading cần dùng

Giữ cây này. Đây là thay đổi tối thiểu từ heading hiện có và không vượt quá bốn cấp.

```text
Chương 2. CƠ SỞ LÝ THUYẾT VÀ CÁC NGHIÊN CỨU LIÊN QUAN
  2.1. Hàng bán chậm, nhu cầu gián đoạn và rủi ro doanh số thấp
    2.1.1. Khái niệm SKU, giao dịch quan sát được và hàng bán chậm
    2.1.2. Phân biệt nhu cầu gián đoạn và rủi ro hàng bán chậm
    2.1.3. Đặc điểm dữ liệu bán hàng thương mại điện tử
  2.2. Nhu cầu gián đoạn và các đặc trưng chuỗi thời gian
    2.2.1. Tỷ lệ ngày không phát sinh giao dịch và các đặc trưng thống kê
      2.2.1.1. Tỷ lệ ngày không phát sinh giao dịch ghi nhận
      2.2.1.2. Tổng lượng giao dịch ghi nhận và tốc độ giao dịch
      2.2.1.3. Số ngày từ lần giao dịch gần nhất
      2.2.1.4. Trung bình và biến động lượng giao dịch ghi nhận
    2.2.2. ADI, CV² và phân loại nhu cầu
      2.2.2.1. ADI
      2.2.2.2. CV²
      2.2.2.3. Phân loại nhu cầu bằng ADI và CV²
    2.2.3. Các phương pháp dự báo nhu cầu gián đoạn
      2.2.3.1. Các phương pháp cơ sở
      2.2.3.2. Phương pháp Croston
      2.2.3.3. Phương pháp SBA
      2.2.3.4. Phương pháp TSB
  2.3. Học máy trong nhận diện rủi ro hàng bán chậm
    2.3.1. Bài toán phân loại rủi ro
      2.3.1.1. Phát biểu bài toán
    2.3.2. Mô hình phân loại và mô hình cơ sở
      2.3.2.1. Quy tắc cơ sở dựa trên cửa sổ lịch sử
      2.3.2.2. Hồi quy logistic đa lớp
      2.3.2.3. Rừng ngẫu nhiên
      2.3.2.4. Các mô hình tăng cường gradient trên cây
      2.3.2.5. Nguyên tắc so sánh mô hình
    2.3.3. Mất cân bằng lớp và hiệu chỉnh xác suất
      2.3.3.1. Xử lý mất cân bằng trong huấn luyện
      2.3.3.2. Hiệu chỉnh xác suất nhóm rủi ro cao
      2.3.3.3. Đánh giá chất lượng xác suất
    2.3.4. Đánh giá mô hình theo thời gian
      2.3.4.1. Nguyên tắc phân chia theo thời gian
      2.3.4.2. Đánh giá phân loại bốn lớp
      2.3.4.3. Đánh giá nhóm rủi ro cao và danh sách rà soát
      2.3.4.4. Độ ổn định theo mốc quyết định và bất định kết quả
      2.3.4.5. Quy tắc chọn mô hình và phạm vi kết luận
  2.4. XAI
    2.4.1. Khái niệm và vai trò của XAI
    2.4.2. Phương pháp SHAP
    2.4.3. Giải thích cục bộ, giải thích toàn cục và giới hạn của SHAP
  2.5. DSS và LLM
    2.5.1. Kiến trúc và thành phần của DSS
    2.5.2. Vai trò của quy tắc nghiệp vụ và nguồn gốc dữ liệu
    2.5.3. LLM trong diễn giải kết quả phân tích
  2.6. Tổng quan các nghiên cứu liên quan
    2.6.1. Các nghiên cứu về dự báo nhu cầu gián đoạn
    2.6.2. Các nghiên cứu về nhận diện hàng bán chậm
    2.6.3. Các nghiên cứu về XAI trong quản trị tồn kho và chuỗi cung ứng
    2.6.4. So sánh nghiên cứu và xác định khoảng trống
  2.7. Kết luận chương

Chương 3. PHƯƠNG PHÁP NGHIÊN CỨU
  3.1. Thiết kế nghiên cứu và quy trình tổng thể
    3.1.1. Mục tiêu phương pháp, đơn vị phân tích và ranh giới bằng chứng
    3.1.2. Quy trình từ dữ liệu giao dịch đến gói thông tin hỗ trợ rà soát
    3.1.3. Giả định và giới hạn phương pháp
  3.2. Dữ liệu nghiên cứu Mẹ và Bé
    3.2.1. Nguồn dữ liệu, phạm vi thời gian và đơn vị dữ liệu
    3.2.2. Các bảng dữ liệu và thuộc tính sản phẩm
    3.2.3. Chất lượng dữ liệu, trạng thái giao dịch và giới hạn diễn giải
  3.3. Chuẩn bị dữ liệu và xây dựng lớp dữ liệu phân tích
    3.3.1. Chuẩn hóa và đối chiếu lớp dữ liệu trung gian
    3.3.2. Xây dựng lưới dữ liệu ngày–SKU
    3.3.3. Bổ sung thuộc tính, đặc trưng thời gian và kiểm soát chất lượng
  3.4. Xây dựng đặc trưng cho bài toán rủi ro
    3.4.1. Đặc trưng giao dịch, tốc độ và mức độ hoạt động
    3.4.2. Đặc trưng nhu cầu gián đoạn
    3.4.3. Thuộc tính sản phẩm và điều kiện sử dụng
    3.4.4. Tập đặc trưng theo hợp đồng đặc trưng
    3.4.5. Kiểm soát rò rỉ dữ liệu tương lai
  3.5. Xây dựng nhãn rủi ro nhu cầu thấp trong tương lai
    3.5.1. Mốc quyết định, cửa sổ quan sát và cửa sổ kết quả 60 ngày
    3.5.2. Quy tắc gán nhãn bốn lớp
    3.5.3. Giới hạn của nhãn và điều kiện mở rộng
  3.6. Thiết kế giao thức phân loại và đánh giá
    3.6.1. Mô hình ứng viên và nguyên tắc so sánh
    3.6.2. Giao thức đánh giá theo thời gian
    3.6.3. Chỉ số đánh giá, hiệu chỉnh xác suất và nhóm rủi ro cao
    3.6.4. Kiểm soát tái lập, nguồn gốc dữ liệu và chính sách công bố chỉ số
  3.7. Thiết kế phương pháp giải thích và hỗ trợ rà soát
    3.7.1. Gói bằng chứng cho giải thích cục bộ và toàn cục
    3.7.2. Ranh giới giữa mô hình, SHAP, quy tắc nghiệp vụ và LLM
    3.7.3. Nguồn gốc dữ liệu và trạng thái thiếu bằng chứng
  3.8. Kết luận chương

Chương 4. THIẾT KẾ VÀ TRIỂN KHAI DSS CÓ GIẢI THÍCH
  4.1. Mục tiêu, phạm vi và yêu cầu hệ thống
    4.1.1. Mục tiêu hệ thống, ranh giới giải pháp và nguyên tắc thiết kế
    4.1.2. Các bên liên quan, vai trò người dùng và bối cảnh sử dụng (Vũ)
    4.1.3. Tổ chức yêu cầu theo BABOK và nguyên tắc truy vết (Vũ)
  4.2. Phân tích nghiệp vụ và đặc tả yêu cầu (Vũ)
    4.2.1. Quy trình hiện tại, quy trình mục tiêu và luồng rà soát SKU
    4.2.2. Yêu cầu nghiệp vụ và yêu cầu của các bên liên quan
    4.2.3. Yêu cầu chức năng, yêu cầu phi chức năng và tiêu chí chấp nhận
    4.2.4. Ma trận truy vết yêu cầu, thành phần và kiểm thử
  4.3. Kiến trúc tổng thể của giải pháp
    4.3.1. Sơ đồ bối cảnh và kiến trúc logic của hệ thống (Vũ/Tùng)
      4.3.1.1. Sơ đồ bối cảnh, tác nhân và ranh giới nghiệp vụ
      4.3.1.2. Kiến trúc kỹ thuật tổng thể
    4.3.2. Kiến trúc thành phần
    4.3.3. Luồng dữ liệu từ nhập liệu đến gói bằng chứng
    4.3.4. Kiến trúc triển khai và môi trường vận hành
  4.4. Thiết kế dịch vụ phân tích và hỗ trợ quyết định
    4.4.1. Nhập liệu, kiểm tra chất lượng, chuẩn hóa SKU và quản lý phiên bản dữ liệu
    4.4.2. Đặc trưng theo thời gian, dự báo rủi ro và vòng đời mô hình
    4.4.3. Giải thích SHAP, gói bằng chứng và kiểm tra quy tắc
    4.4.4. Hàng đợi rà soát, lịch sử quyết định và mô-đun tích hợp mở rộng (Vũ)
  4.5. Thiết kế dữ liệu, API và tích hợp
    4.5.1. Mô hình dữ liệu, nguồn gốc dữ liệu và vòng đời bằng chứng (Vũ)
    4.5.2. Thiết kế API, phiên bản, tác vụ không đồng bộ và hợp đồng dữ liệu (Vũ/Tùng)
      4.5.2.1. Hiện thực API và tác vụ nền
    4.5.3. Tích hợp ERP/Odoo và cơ chế chặn khi thiếu bằng chứng
  4.6. Thiết kế trải nghiệm người dùng cho rà soát có căn cứ
    4.6.1. Luồng nhập liệu, bảng điều khiển chất lượng dữ liệu và trạng thái sẵn sàng
    4.6.2. Bảng điều khiển rủi ro và hàng đợi ưu tiên SKU
    4.6.3. Trang chi tiết SKU, giải thích, nguồn gốc dữ liệu và lịch sử xử lý
  4.7. Thuộc tính chất lượng, bảo mật và khả năng vận hành
    4.7.1. Xác thực, phân quyền theo vai trò và cô lập phạm vi dữ liệu
    4.7.2. Độ tin cậy của tác vụ nền, xử lý lỗi, kiểm tra tình trạng và khôi phục
    4.7.3. Dấu vết kiểm toán, nhật ký, chỉ số kỹ thuật và giám sát
  4.8. Phạm vi hiện thực và liên kết sang đánh giá hệ thống
    4.8.1. Đối chiếu yêu cầu với các thành phần đã hiện thực (Vũ)
    4.8.2. Ranh giới giữa chức năng hiện thực, chức năng mở rộng và bằng chứng đánh giá (Vũ)
  4.9. Kết luận chương

Chương 5. ĐÁNH GIÁ, KẾT QUẢ VÀ THẢO LUẬN
  5.1. Mục tiêu đánh giá, phạm vi và nguồn bằng chứng
    5.1.1. Câu hỏi đánh giá kỹ thuật và đánh giá người dùng
    5.1.2. Ranh giới giữa hiệu năng hệ thống, phản hồi người dùng và chất lượng mô hình
    5.1.3. Tệp bằng chứng, khả năng tái lập và giới hạn kết luận
  5.2. Đánh giá mô hình và giải thích
    5.2.1. Điều kiện dữ liệu, nhãn và tái lập
    5.2.2. Kết quả phân loại theo thời gian
    5.2.3. Kết quả giải thích mô hình
  5.3. Đánh giá kỹ thuật hệ thống bằng k6 và Prometheus
    5.3.1. Môi trường kiểm thử riêng tư và cấu hình tái lập
    5.3.2. Kịch bản tải và ngưỡng đánh giá đặt trước
    5.3.3. Kết quả kiểm thử từ k6
    5.3.4. Quan sát Prometheus và giới hạn độ bao phủ chỉ số
    5.3.5. Xác định cận tải cục bộ
  5.4. Đánh giá người dùng đối với hệ thống hỗ trợ rà soát
    5.4.1. Mục tiêu khảo sát, đối tượng tham gia và cách thu thập phản hồi
    5.4.2. Kịch bản sử dụng và bộ câu hỏi đánh giá
    5.4.3. Kết quả đánh giá định lượng của người dùng
    5.4.4. Phản hồi định tính, vấn đề ghi nhận và đề xuất cải tiến
    5.4.5. Giới hạn của khảo sát người dùng
  5.5. Thảo luận tổng hợp
    5.5.1. Đối chiếu kết quả kỹ thuật, mô hình và phản hồi người dùng
    5.5.2. Những kết luận có thể và không thể rút ra
    5.5.3. Các đe dọa tới tính giá trị và hướng hoàn thiện
  5.6. Kết luận chương
```

---

## C. Hướng dẫn sửa Chương 2

### C.1. Sửa tên heading

| `Ctrl+F` tìm | Thay bằng | Lý do |
|---|---|---|
| `2.2.1.2.    Tổng lượng giao dịch ghi nhận và tốc độ theo cửa sổ` | `2.2.1.2. Tổng lượng giao dịch ghi nhận và tốc độ giao dịch` | Bỏ cách nói theo cửa sổ trong heading; công thức ở nội dung. |
| `2.2.1.3.    Số ngày kể từ lần ghi nhận giao dịch gần nhất` | `2.2.1.3. Số ngày từ lần giao dịch gần nhất` | Gọn và thống nhất. |
| `2.2.2.    Khoảng cách trung bình giữa các lần phát sinh nhu cầu (ADI) và hệ số biến thiên bình phương (CV²)` | `2.2.2. ADI, CV² và phân loại nhu cầu` | Thuật ngữ đã có trong danh mục viết tắt. |
| `2.2.2.1.    Khoảng cách trung bình giữa các lần phát sinh nhu cầu (ADI).` | `2.2.2.1. ADI` | Không lặp định nghĩa trong heading. |
| `2.2.2.2.    Hệ số biến thiên bình phương của lượng giao dịch dương(CV2)` | `2.2.2.2. CV²` | Sửa ký hiệu và thống nhất. |
| `2.2.2.3.    Phân loại nhu cầu bằng ADI và CV2` | `2.2.2.3. Phân loại nhu cầu bằng ADI và CV²` | Sửa ký hiệu. |
| `2.3.2.    Các mô hình phân loại và mô hình cơ sở` | `2.3.2. Mô hình phân loại và mô hình cơ sở` | Bỏ từ thừa. |
| `2.3.3.    Xử lý mất cân bằng lớp và hiệu chỉnh xác suất` | `2.3.3. Mất cân bằng lớp và hiệu chỉnh xác suất` | Heading nêu chủ đề, không nêu hành động. |
| `2.3.4.    Đánh giá mô hình phân loại theo thời gian` | `2.3.4. Đánh giá mô hình theo thời gian` | Ngắn, không đổi nghĩa. |
| `2.4.    Trí tuệ nhân tạo có khả năng giải thích (XAI)` | `2.4. XAI` | XAI đã có trong danh mục viết tắt. |
| `2.4.3.    Giải thích cục bộ và giải thích toàn cục` | `2.4.3. Giải thích cục bộ, giải thích toàn cục và giới hạn của SHAP` | Gộp nội dung 2.4.4, tránh một mục ngắn lặp ý. |
| `2.5.    Hệ thống hỗ trợ quyết định và mô hình ngôn ngữ lớn` | `2.5. DSS và LLM` | Hai viết tắt đã có trong danh mục. |
| `2.5.2.    Vai trò của quy tắc nghiệp vụ trong hỗ trợ quyết định` | `2.5.2. Vai trò của quy tắc nghiệp vụ và nguồn gốc dữ liệu` | Bao gồm đúng nội dung truy vết hiện có. |
| `2.5.3.    Ứng dụng LLM trong diễn giải kết quả phân tích` | `2.5.3. LLM trong diễn giải kết quả phân tích` | Không dùng động từ trong heading. |
| `2.6.4.    So sánh các nghiên cứu và xác định khoảng trống nghiên cứu` | `2.6.4. So sánh nghiên cứu và xác định khoảng trống` | Gọn và nhất quán. |

### C.2. Xóa hoặc chuyển đoạn trùng scope

| `Ctrl+F` bắt đầu tại | Dừng trước | Làm gì | Điểm đến |
|---|---|---|---|
| `Khóa luận theo dõi dữ liệu theo ngày và SKU.` | `Hệ thống quan sát số lượng trên từng dòng mặt hàng.` | Cắt cả đoạn; đây là đơn vị phân tích KLTN, không phải khái niệm. | Dán cuối 3.1.1. |
| `Mô hình dùng lịch sử giao dịch để tạo tín hiệu về mức phát sinh` | `2.1.2.` | Cắt cả đoạn; đây là mô tả feature, nhãn 60 ngày và scope KLTN. | Dán/viết lại ở 3.4 và 3.5; không để bản sao ở Chương 2. |
| `Trong khóa luận, ADI, CV², tỷ lệ ngày không có giao dịch` | `2.1.3.` | Cắt cả đoạn; đây là danh sách đặc trưng và cách gán nhãn của KLTN. | Dán vào 3.4.1–3.4.2. |
| `Trong khóa luận, các đơn COMPLETED/SHIPPED hợp lệ` | `Nhiều SKU có ngày không phát sinh doanh số.` | Cắt đoạn về trạng thái đơn và tổng hợp dữ liệu. | Dán vào 3.2.2 hoặc 3.3.1. |
| `Trung bình của toàn bộ lịch sử dễ che mất thay đổi gần đây.` | `Không có giao dịch chưa chắc không có nhu cầu.` | Cắt đoạn có các cửa sổ đặc trưng và mốc chấm điểm. | Dán vào 3.4.1. |
| `Trong phạm vi khóa luận, dữ liệu dòng mặt hàng lịch sử được tổng hợp` | `2.2.` | Cắt cả đoạn cuối 2.1.3. | Dán vào 3.1.2. |

### C.3. Xóa heading và gộp nội dung

| `Ctrl+F` bắt đầu tại | Dừng trước | Làm gì |
|---|---|---|
| `2.4.4.    Hạn chế của phương pháp giải thích mô hình` | `2.5.` | Cắt nội dung, dán xuống cuối 2.4.3, rồi xóa heading 2.4.4. |
| `2.5.4.    Kiểm soát tính chính xác và khả năng truy xuất nguồn gốc của giải thích` | `2.6.` | Cắt nội dung, dán xuống cuối 2.5.2, rồi xóa heading 2.5.4. |
| `2.3.1.2.    Xây dựng nhãn mục tiêu` | `2.3.1.3.` | Cắt cả mục và chuyển sang 3.5.2. |
| `2.3.1.3.    Xây dựng đặc trưng và ngăn ngừa rò rỉ dữ liệu` | `2.3.1.4.` | Cắt cả mục và chuyển sang 3.4.5. |
| `2.3.1.4.    Phân bố nhãn và hệ quả đối với bài toán` | `2.3.2.` | Cắt số liệu phân bố sang 5.2.1; giữ tối đa một đoạn lý thuyết về mất cân bằng ở 2.3.3. |
| `2.3.4.1.    Xây dựng snapshot và phân chia theo thời gian` | `2.3.4.2.` | Cắt quy trình cụ thể sang 3.6.2; trong Chương 2 chỉ giữ nguyên tắc chia theo thời gian. |

### C.4. Phạm vi nội dung còn lại

- **2.1:** định nghĩa khái niệm; không có file, số SKU, mốc quyết định, ngưỡng hoặc feature KLTN.
- **2.2:** công thức và ý nghĩa chung; không dùng giá trị ADI/CV² tính từ dữ liệu KLTN.
- **2.3:** nguyên lý phân loại, mô hình cơ sở, mất cân bằng và đánh giá; không có kết quả model.
- **2.4:** SHAP giải thích output model; không suy ra nguyên nhân.
- **2.5:** vai trò DSS, quy tắc nghiệp vụ, nguồn gốc dữ liệu; LLM chỉ là lớp diễn đạt có điều kiện.
- **2.6:** chỉ so sánh công trình đã công bố; không đưa kết quả NCKH hay kết quả nhóm.

---

## D. Hướng dẫn sửa Chương 3

### D.1. Sửa tên heading

| `Ctrl+F` tìm | Thay bằng |
|---|---|
| `Chương 3.     PHƯƠNG PHÁP NGHIÊN CỨU VÀ THIẾT KẾ HỆ THỐNG` | `Chương 3. PHƯƠNG PHÁP NGHIÊN CỨU` |
| `3.1.3.    Các giả định và giới hạn của phương pháp` | `3.1.3. Giả định và giới hạn phương pháp` |
| `3.2.    Dữ liệu nghiên cứu Mẹ & Bé` | `3.2. Dữ liệu nghiên cứu Mẹ và Bé` |
| `3.2.2.    Các bảng Silver và thông tin sản phẩm` | `3.2.2. Các bảng dữ liệu và thuộc tính sản phẩm` |
| `3.3.    Chuẩn bị dữ liệu và xây dựng lớp Gold` | `3.3. Chuẩn bị dữ liệu và xây dựng lớp dữ liệu phân tích` |
| `3.3.1.    Chuẩn hóa và đối chiếu dữ liệu Silver` | `3.3.1. Chuẩn hóa và đối chiếu lớp dữ liệu trung gian` |
| `3.3.3.    Bổ sung metadata, đặc trưng thời gian và kiểm soát chất lượng` | `3.3.3. Bổ sung thuộc tính, đặc trưng thời gian và kiểm soát chất lượng` |
| `3.4.2.    Đặc trưng nhu cầu gián đoạn và dự báo nhu cầu` | `3.4.2. Đặc trưng nhu cầu gián đoạn` |
| `3.4.3.    Đặc trưng sản phẩm, giá và khuyến mại` | `3.4.3. Thuộc tính sản phẩm và điều kiện sử dụng` |
| `3.4.4.    Tập đặc trưng snapshot 25 biến và mã hóa biến phân loại` | `3.4.4. Tập đặc trưng theo hợp đồng đặc trưng` |
| `3.5.    Xây dựng nhãn rủi ro lượng giao dịch ghi nhận thấp` | `3.5. Xây dựng nhãn rủi ro nhu cầu thấp trong tương lai` |
| `3.5.1.    Cutoff, cửa sổ quan sát và cửa sổ kết quả 60 ngày` | `3.5.1. Mốc quyết định, cửa sổ quan sát và cửa sổ kết quả 60 ngày` |
| `3.5.2.    Quy tắc gán nhãn CRITICAL, HIGH_RISK, MEDIUM_RISK và LOW_RISK` | `3.5.2. Quy tắc gán nhãn bốn lớp` |
| `3.5.4.    Giới hạn của nhãn và điều kiện mở rộng sang nhiều cutoff` | `3.5.3. Giới hạn của nhãn và điều kiện mở rộng` |
| `3.6.2.    Giao thức đánh giá theo thời gian đề xuất` | `3.6.2. Giao thức đánh giá theo thời gian` |
| `3.6.4.    Kiểm soát tái lập, provenance và chính sách không báo cáo metric chưa có artefact` | `3.6.4. Kiểm soát tái lập, nguồn gốc dữ liệu và chính sách công bố chỉ số` |
| `3.7.3.    Khả năng truy xuất nguồn gốc và trạng thái thiếu bằng chứng` | `3.7.3. Nguồn gốc dữ liệu và trạng thái thiếu bằng chứng` |

### D.2. Chuyển phần bị lặp với Chương 2 hoặc Chương 5

| `Ctrl+F` bắt đầu tại | Dừng trước | Làm gì |
|---|---|---|
| `3.5.3.    Phân bố nhãn tại snapshot ngày 16/10/2025` | `3.5.4.` | Cắt toàn bộ. Dán vào 5.2.1 với tên `Điều kiện dữ liệu, nhãn và tái lập`. Sau đó đổi 3.5.4 thành 3.5.3 theo bảng D.1. |
| `XGBoost được chọn` | Hết câu hoặc hết đoạn chứa metric | Xóa khỏi Chương 3. Việc chọn model chỉ được báo cáo tại 5.2.2 khi có bằng chứng tái lập. |
| `Macro-F1` | Hết câu có giá trị số | Xóa giá trị số ở Chương 3. Giữ tên chỉ số nếu đang mô tả giao thức. |
| `High-Risk Recall` | Hết câu có giá trị số | Xóa giá trị số ở Chương 3. Giữ tên chỉ số nếu đang mô tả giao thức. |
| `SHAP` kèm giá trị, thứ hạng hoặc case cụ thể | Hết bảng/đoạn kết quả | Chuyển sang 5.2.3 chỉ khi có artefact SHAP khớp model và mốc quyết định. Nếu không có, xóa. |

### D.3. Chỉnh phạm vi từng mục

| Mục | Phải giữ | Phải bỏ hoặc chuyển |
|---|---|---|
| 3.1 | Đơn vị SKU tại mốc quyết định; ranh giới bằng chứng; quy trình nghiên cứu | Lý thuyết SKU, nhu cầu gián đoạn, SHAP đã có ở Chương 2; kiến trúc hệ thống thuộc Chương 4 |
| 3.2 | Nguồn `orders_full`, trạng thái `COMPLETED`/`SHIPPED`, trả hàng ròng, PII bị loại | Online Retail, dữ liệu NCKH, số liệu không truy được nguồn |
| 3.3 | Chuẩn hóa, lưới ngày–SKU, kiểm tra chất lượng, lineage | Nhận định ngày không giao dịch đồng nghĩa không có nhu cầu |
| 3.4 | Hợp đồng 19 đặc trưng; nguồn, thời điểm, điều kiện dùng | Giá, giá vốn, thương hiệu, khuyến mãi nếu không có thời điểm hiệu lực |
| 3.5 | Eligibility lớn hơn 5, kết quả tương lai 60 ngày, bốn nhãn | Kết luận hàng lỗi thời, tồn kho dư hoặc quyết định xử lý |
| 3.6 | Model ứng viên, chia theo thời gian, metric dự kiến, manifest | Metric thực tế, model thắng cuộc khi thiếu benchmark manifest |
| 3.7 | Gói bằng chứng, SHAP, quy tắc, trạng thái thiếu bằng chứng | LLM tự suy luận nguyên nhân, tự tạo hành động hoặc số liệu mới |

### D.4. Hai thay thế bắt buộc trong nội dung

1. `Ctrl+F` tìm `25 biến`. Với mọi câu nói về hợp đồng đặc trưng KLTN, thay bằng `19 biến`. Không dùng `Replace all`.

2. `Ctrl+F` tìm `adi, cv2 và pattern_enc`. Nếu đoạn nói các biến này tính trên toàn kỳ có dữ liệu sau mốc quyết định, giữ kết luận sau và xóa mọi câu vẫn gọi chúng là đầu vào hợp lệ:

> Các biến này chỉ được dùng sau khi được tính lại riêng tại từng mốc quyết định từ dữ liệu có trước mốc đó. Nếu chưa tính lại, chúng bị loại khỏi vector đặc trưng.

---

## E. Hướng dẫn sửa Chương 4

### E.1. Sửa tên heading

| `Ctrl+F` tìm | Thay bằng |
|---|---|
| `Chương 4.     THIẾT KẾ VÀ TRIỂN KHAI HỆ THỐNG HỖ TRỢ QUYẾT ĐỊNH CÓ GIẢI THÍCH` | `Chương 4. THIẾT KẾ VÀ TRIỂN KHAI DSS CÓ GIẢI THÍCH` |
| `4.1.    Mục đích thiết kế, phạm vi giải pháp và phương pháp tổ chức yêu cầu` | `4.1. Mục tiêu, phạm vi và yêu cầu hệ thống` |
| `4.1.2.    Stakeholder, vai trò người dùng và bối cảnh sử dụng (Vũ)` | `4.1.2. Các bên liên quan, vai trò người dùng và bối cảnh sử dụng (Vũ)` |
| `4.1.3.    Cách tổ chức yêu cầu theo BABOK và nguyên tắc truy vết (Vũ)` | `4.1.3. Tổ chức yêu cầu theo BABOK và nguyên tắc truy vết (Vũ)` |
| `4.2.4.    Ma trận truy vết yêu cầu – thành phần – kiểm thử` | `4.2.4. Ma trận truy vết yêu cầu, thành phần và kiểm thử` |
| `4.3.2.    Kiến trúc container: giao diện, API, xử lý nền, lưu trữ và dịch vụ ngoài` | `4.3.2. Kiến trúc thành phần` |
| `4.3.4.    Kiến trúc triển khai và các môi trường vận hành` | `4.3.4. Kiến trúc triển khai và môi trường vận hành` |
| `4.4.    Thiết kế các dịch vụ phân tích và hỗ trợ quyết định` | `4.4. Thiết kế dịch vụ phân tích và hỗ trợ quyết định` |
| `4.4.2.    Dịch vụ đặc trưng theo thời gian, dự báo rủi ro và quản trị vòng đời mô hình` | `4.4.2. Đặc trưng theo thời gian, dự báo rủi ro và vòng đời mô hình` |
| `4.5.1.    Mô hình dữ liệu logic, provenance và vòng đời artefact (Vũ)` | `4.5.1. Mô hình dữ liệu, nguồn gốc dữ liệu và vòng đời bằng chứng (Vũ)` |
| `4.5.2.    Thiết kế REST API, versioning, tác vụ bất đồng bộ và hợp đồng dữ liệu` | `4.5.2. Thiết kế API, phiên bản, tác vụ không đồng bộ và hợp đồng dữ liệu` |
| `4.5.2.2.    Thực hiện thiết kế` | `4.5.2.1. Hiện thực API và tác vụ nền` |
| `4.5.3.    Tích hợp ERP/Odoo, ánh xạ dữ liệu vận hành và cơ chế chặn khi bằng chứng chưa đầy đủ` | `4.5.3. Tích hợp ERP/Odoo và cơ chế chặn khi thiếu bằng chứng` |
| `4.6.1.    Luồng nhập liệu, quality dashboard và trạng thái sẵn sàng dữ liệu` | `4.6.1. Luồng nhập liệu, bảng điều khiển chất lượng dữ liệu và trạng thái sẵn sàng` |
| `4.6.2.    Dashboard rủi ro và hàng đợi ưu tiên SKU` | `4.6.2. Bảng điều khiển rủi ro và hàng đợi ưu tiên SKU` |
| `4.6.3.    Trang chi tiết SKU, giải thích, provenance và lịch sử xử lý` | `4.6.3. Trang chi tiết SKU, giải thích, nguồn gốc dữ liệu và lịch sử xử lý` |
| `4.7.1.    Xác thực, phân quyền theo vai trò và cô lập dữ liệu tenant` | `4.7.1. Xác thực, phân quyền theo vai trò và cô lập phạm vi dữ liệu` |
| `4.7.2.    Độ tin cậy của tác vụ nền, xử lý lỗi, health check và khôi phục` | `4.7.2. Độ tin cậy của tác vụ nền, xử lý lỗi, kiểm tra tình trạng và khôi phục` |
| `4.7.3.    Dấu vết kiểm toán, nhật ký, thông số kỹ thuật và giám sát` | `4.7.3. Dấu vết kiểm toán, nhật ký, chỉ số kỹ thuật và giám sát` |

Giữ toàn bộ marker `(Vũ)` và `(Tùng)`. Với heading `4.3.1`, thay phần trong ngoặc bằng: `(Vũ: sơ đồ bối cảnh, tác nhân, nguồn dữ liệu và ranh giới nghiệp vụ; Tùng: kiến trúc kỹ thuật chi tiết.)`.

### E.2. Phân tách nội dung, không lặp với Chương 3

| `Ctrl+F` tìm | Làm gì |
|---|---|
| `Theo contract hiện hành, đầu ra đặc trưng gồm 19 biến` | Giữ một câu này ở 4.4.2 để mô tả hợp đồng giữa dịch vụ. Xóa mọi công thức, cửa sổ tính, label rule hoặc chi tiết leakage lặp lại từ Chương 3. |
| `CRITICAL`, `HIGH_RISK`, `MEDIUM_RISK`, `LOW_RISK` trong 4.4 | Chỉ được nhắc như output hệ thống. Không lặp bảng ngưỡng; bảng ngưỡng chỉ ở 3.5.2. |
| `TreeSHAP chỉ được gọi` | Giữ điều kiện contract và manifest. Xóa mọi giá trị SHAP, thứ hạng đặc trưng hoặc diễn giải case; các nội dung đó thuộc 5.2.3. |
| `Tại thời điểm viết khóa luận chưa có benchmark manifest` | Giữ. Đây là ranh giới bằng chứng, không phải kết quả. |
| `ERP/Odoo` | Giữ tại 4.5.3 với câu đầu: `Trạng thái: mở rộng. KLTN chưa dùng ERP/Odoo làm dữ liệu, nhãn hoặc bằng chứng đánh giá.` |
| `LLM` | Chỉ nói LLM diễn đạt lại gói bằng chứng. Không nói LLM xác định nguyên nhân hoặc đưa hành động. |

### E.3. Gắn trạng thái cho mục chưa hoàn thiện

Chèn dòng phù hợp ngay sau heading của các mục có marker phân công hoặc chưa có artefact:

| `Ctrl+F` tìm | Chèn ngay dưới heading |
|---|---|
| `4.1.2.` | `Trạng thái: thiết kế.` |
| `4.1.3.` | `Trạng thái: thiết kế.` |
| `4.2.` | `Trạng thái: thiết kế. Các yêu cầu sẽ được liên kết với thành phần và bằng chứng kiểm thử.` |
| `4.4.4.` | `Trạng thái: thiết kế và mở rộng.` |
| `4.5.1.` | `Trạng thái: thiết kế.` |
| `4.5.3.` | `Trạng thái: mở rộng. KLTN chưa dùng ERP/Odoo làm dữ liệu, nhãn hoặc bằng chứng đánh giá.` |
| `4.8.1.` | `Trạng thái: chờ đối chiếu requirement, mã nguồn và kiểm thử.` |
| `4.8.2.` | `Trạng thái: chờ tổng hợp bằng chứng KLTN.` |

### E.4. Nội dung mỗi mục phải dừng đúng scope

- **4.1–4.2:** mục tiêu, yêu cầu, actor, acceptance criteria; không mô tả lại nhãn hoặc feature.
- **4.3:** sơ đồ context, thành phần và dữ liệu đi qua hệ thống; không chép lại pipeline nghiên cứu.
- **4.4:** trách nhiệm dịch vụ và state; không công bố kết quả đánh giá.
- **4.5:** API, dữ liệu và integration; ERP/Odoo là mở rộng khi chưa có dữ liệu KLTN.
- **4.6:** ảnh giao diện thật hoặc ghi `Thiết kế đề xuất`; không dùng “dễ dùng” nếu chưa có UAT.
- **4.7:** cơ chế trong mã nguồn; không tuyên bố an toàn tuyệt đối, SLA hay khả năng mở rộng nếu chưa đo.
- **4.8:** bảng requirement–component–evidence–status; không kết luận hiệu quả.

---

## F. Hướng dẫn sửa Chương 5

Chương 5 hiện chưa có mục riêng cho đánh giá mô hình và giải thích, trong khi RQ2 và RQ3 yêu cầu hai phần này. Cần thêm một mục 5.2; các mục hiện có lùi một số. Đây là thay đổi cấu trúc bắt buộc để chương trả lời đủ câu hỏi nghiên cứu.

### F.1. Đổi numbering theo đúng thứ tự

Làm theo đúng thứ tự dưới đây, từng heading một. Đổi mục **người dùng và thảo luận trước**, rồi mới đổi mục kỹ thuật. Cách này tránh việc hai heading cùng mang số `5.3.x` trong lúc sửa. Không dùng `Replace all`.

| `Ctrl+F` tìm hiện tại | Thay bằng |
|---|---|
| `5.3.    Đánh giá người dùng đối với hệ thống hỗ trợ rà soát` | `5.4. Đánh giá người dùng đối với hệ thống hỗ trợ rà soát` |
| `5.3.1. Mục tiêu khảo sát, đối tượng tham gia và cách thu thập phản hồi` | `5.4.1. Mục tiêu khảo sát, đối tượng tham gia và cách thu thập phản hồi` |
| `5.3.2. Kịch bản sử dụng và bộ câu hỏi đánh giá` | `5.4.2. Kịch bản sử dụng và bộ câu hỏi đánh giá` |
| `5.3.3. Kết quả đánh giá định lượng của người dùng` | `5.4.3. Kết quả đánh giá định lượng của người dùng` |
| `5.3.4. Phản hồi định tính, vấn đề ghi nhận và đề xuất cải tiến` | `5.4.4. Phản hồi định tính, vấn đề ghi nhận và đề xuất cải tiến` |
| `5.3.5. Giới hạn của khảo sát người dùng` | `5.4.5. Giới hạn của khảo sát người dùng` |
| `5.4.    Thảo luận tổng hợp` | `5.5. Thảo luận tổng hợp` |
| `5.4.1. Đối chiếu kết quả kỹ thuật với phản hồi người dùng` | `5.5.1. Đối chiếu kết quả kỹ thuật, mô hình và phản hồi người dùng` |
| `5.4.2. Những kết luận hệ thống có thể và không thể rút ra` | `5.5.2. Những kết luận có thể và không thể rút ra` |
| `5.4.3. Các đe dọa tới tính giá trị và hướng hoàn thiện` | `5.5.3. Các đe dọa tới tính giá trị và hướng hoàn thiện` |
| `5.5.    Kết luận chương` | `5.6. Kết luận chương` |
| `5.2.    Đánh giá kỹ thuật hệ thống bằng k6 và Prometheus` | `5.3. Đánh giá kỹ thuật hệ thống bằng k6 và Prometheus` |
| `5.2.1. Môi trường kiểm thử riêng tư và cấu hình tái lập` | `5.3.1. Môi trường kiểm thử riêng tư và cấu hình tái lập` |
| `5.2.2. Kịch bản tải và ngưỡng đánh giá đặt trước` | `5.3.2. Kịch bản tải và ngưỡng đánh giá đặt trước` |
| `5.2.3. Kết quả kiểm thử từ k6` | `5.3.3. Kết quả kiểm thử từ k6` |
| `5.2.4. Quan sát Prometheus và giới hạn độ bao phủ metric` | `5.3.4. Quan sát Prometheus và giới hạn độ bao phủ chỉ số` |
| `5.2.5. Xác định cận tải cục bộ` | `5.3.5. Xác định cận tải cục bộ` |
| `5.1.3. Artefact, khả năng tái lập và giới hạn kết luận` | `5.1.3. Tệp bằng chứng, khả năng tái lập và giới hạn kết luận` |

Sau khi đổi số, chèn **trước heading 5.3 mới** khối sau:

```text
5.2. Đánh giá mô hình và giải thích
5.2.1. Điều kiện dữ liệu, nhãn và tái lập
5.2.2. Kết quả phân loại theo thời gian
5.2.3. Kết quả giải thích mô hình
```

### F.2. Chuyển nội dung đúng chỗ

| Nội dung cần tìm | Chuyển đến | Điều kiện |
|---|---|---|
| `3.5.3.    Phân bố nhãn tại snapshot ngày 16/10/2025` | 5.2.1 | Chỉ đưa bảng/biểu đồ có nguồn tái lập. |
| Bảng kiểm tra leakage và danh sách feature hợp lệ | 5.2.1 | Chỉ đưa kết quả kiểm tra; phương pháp vẫn ở 3.4–3.6. |
| Macro-F1, Balanced Accuracy, precision, recall, F1-score, ma trận nhầm lẫn | 5.2.2 | Chỉ khi có benchmark manifest đúng contract và chia theo thời gian. |
| SHAP cục bộ, SHAP toàn cục, kiểm tra cộng tính | 5.2.3 | Chỉ khi model, feature, mốc quyết định và artefact SHAP khớp nhau. |

Nếu chưa có benchmark manifest hợp lệ, dán vào 5.2.2 đoạn sau thay vì tạo bảng kết quả:

> Chưa có benchmark manifest tái lập theo thời gian khớp với hợp đồng đặc trưng hiện hành. Vì vậy, khóa luận không công bố chỉ số phân loại, so sánh mô hình hoặc kết quả hiệu chỉnh xác suất.

Nếu chưa có artefact SHAP hợp lệ, dán vào 5.2.3 đoạn sau:

> Chưa có artefact SHAP khớp với mô hình, hợp đồng đặc trưng và mốc quyết định của KLTN. Vì vậy, khóa luận không công bố thứ hạng đặc trưng, diễn giải cục bộ hoặc diễn giải toàn cục.

### F.3. Sửa phạm vi đánh giá kỹ thuật và người dùng

| `Ctrl+F` tìm | Hành động |
|---|---|
| `5.3. Đánh giá kỹ thuật hệ thống bằng k6 và Prometheus` | Giữ. Chỉ kết luận cho endpoint và kịch bản đã đo; không suy rộng ra toàn bộ pipeline dự báo. |
| `Kịch bản chỉ kiểm tra hai chức năng phản ánh trạng thái hoạt động` | Giữ. Đây là giới hạn quan trọng của phần k6. |
| `5.4. Đánh giá người dùng đối với hệ thống hỗ trợ rà soát` | Nếu chưa có UAT thật, giữ headings nhưng không tạo kết quả. Ghi: `Đánh giá người dùng chưa được thực hiện trong phạm vi bằng chứng hiện có.` |
| `5.5.1.` | Đối chiếu ba nguồn nếu có: model, kỹ thuật, người dùng. Nếu thiếu nguồn nào, nêu rõ nguồn đó chưa đủ bằng chứng. |

### F.4. Tránh lặp trong Chương 5

- **5.1:** câu hỏi, nguồn bằng chứng, quy tắc kết luận.
- **5.2:** model và giải thích; không lặp mô tả thuật toán từ Chương 3.
- **5.3:** tải, độ trễ, phản hồi endpoint; không dùng để suy ra chất lượng model.
- **5.4:** phản hồi người dùng; không dùng để chứng minh độ chính xác model.
- **5.5:** ghép các kết quả, giới hạn và đe dọa tính giá trị; không chép lại bảng kết quả.
- **5.6:** trả lời ngắn chương đã chứng minh được gì và chưa chứng minh được gì.

---

## G. Kiểm tra cuối trước khi cập nhật mục lục

- [ ] Mỗi heading thuộc một trong bốn cấp; không có cấp thứ năm.
- [ ] Mọi heading dùng tiếng Việt hoặc viết tắt đã có ở Danh mục từ viết tắt.
- [ ] Không còn `cutoff`, `feature`, `baseline`, `snapshot`, `leakage`, `provenance`, `metadata`, `quality dashboard`, `tenant`, `guardrail`, `stakeholder` trong headings hoặc nội dung thường.
- [ ] Chương 2 không còn chi tiết dữ liệu, nhãn hoặc kết quả KLTN.
- [ ] Chương 3 không còn kết quả model hoặc SHAP.
- [ ] Chương 4 không lặp lý thuyết/phương pháp và không coi ERP/Odoo, LLM là kết quả khi chưa có bằng chứng.
- [ ] Chương 5 có mục riêng cho model và giải thích; phần kỹ thuật và người dùng được tách riêng.
- [ ] Các marker `(Vũ)` và `(Tùng)` vẫn còn trong giai đoạn làm việc.
- [ ] Chỉ sau khi hoàn thành tất cả bước trên mới cập nhật mục lục, danh mục bảng và danh mục hình.
