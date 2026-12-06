# Rà soát và bổ sung Chương 5

Nguồn rà soát: Google Docs bản xuất ngày 05/12/2026; artefact tải AWS ngày
26/11/2026; artefact cận tải cục bộ ngày 30/11/2026; regression API và bảo mật
ngày 03/12/2026. Tài liệu này không dùng kết quả EXP-03 hoặc dashboard/runtime
để thay thế benchmark KLTN theo thời gian.

## Kết luận rà soát

Chương 5 chưa đạt trạng thái có thể nộp. Phần kỹ thuật có dữ liệu gốc và có thể
giữ sau khi sắp xếp lại. Phần mô hình, SHAP và khảo sát người dùng chưa có bằng
chứng tương ứng trong workspace để viết kết quả định lượng.

Cần sửa bốn điểm theo đúng thứ tự dưới đây.

1. Đổi toàn bộ tiêu đề chương thành `Chương 5. ĐÁNH GIÁ, KẾT QUẢ VÀ THẢO LUẬN`.
   Sửa cùng tên tại mục lục.
2. Xóa khỏi Chương 5 hiện tại từ `Hình 5.1a...` đến hết `Bảng 5.1. Phân bố
   nhãn...`. Hình quy tắc nhãn đã thuộc Chương 3. Bảng 940 SKU chưa có manifest
   KLTN đã xác minh nguồn, schema và cutoff. Không công bố số 598, 230, 19, 93
   như kết quả KLTN ở thời điểm này.
3. Cắt toàn bộ khối từ `Đợt kiểm thử được thực hiện trong môi trường AWS...` đến
   `Vì vậy, nghiên cứu không kết luận tỷ lệ lỗi phía máy chủ bằng 0...` khỏi mục
   5.2. Khối này phải nằm ở mục 5.3.
4. Đổi `5.4.1`, `5.4.2`, `5.4.3` dưới mục 5.5 thành `5.5.1`, `5.5.2`, `5.5.3`.
   Đổi `5.5. Kết luận chương` thành `5.6. Kết luận chương`.

Sau khi bỏ bảng phân bố nhãn chưa đủ evidence, đánh số bảng kỹ thuật như sau:

| Tên hiện tại | Đổi thành |
|---|---|
| Bảng 5.1. Thiết kế các kịch bản kiểm thử tải | Bảng 5.1. Thiết kế các kịch bản kiểm thử tải |
| Bảng 5.2. Kết quả kiểm thử tải | Bảng 5.2. Kết quả kiểm thử tải bằng k6 |
| Bảng 5.3. Kết quả quan sát từ Prometheus | Bảng 5.3. Quan sát Prometheus trong lượt đo AWS riêng tư |
| Bảng 5.4. Kết quả tìm cận tải cục bộ | Bảng 5.4. Kết quả tìm cận tải cục bộ cho endpoint health |

## Nội dung thay thế cho 5.1

### 5.1. Mục tiêu đánh giá, phạm vi và nguồn bằng chứng

Chương này đánh giá ba lớp bằng chứng tách biệt. Lớp thứ nhất là mức sẵn sàng
và phản hồi của API trong kịch bản tải riêng tư. Lớp này dùng k6 và Prometheus.
Lớp thứ hai là tính đúng đắn của các luồng chức năng, cô lập workspace và xử lý
dữ liệu qua regression tự động. Lớp thứ ba là phản hồi người dùng khi rà soát
SKU trên giao diện. Ba lớp này trả lời các câu hỏi khác nhau. Chúng không được
gộp thành một chỉ số chung.

#### 5.1.1. Câu hỏi đánh giá kỹ thuật và đánh giá người dùng

Đánh giá kỹ thuật trả lời ba câu hỏi. Thứ nhất, endpoint kiểm tra trạng thái có
duy trì được các ngưỡng độ trễ và tỷ lệ lỗi đã đặt trước hay không. Thứ hai, khi
tải tăng nhanh, hệ thống dừng ở cận nào trong cấu hình đo và dấu hiệu nào cho
thấy tải mục tiêu không còn được duy trì. Thứ ba, các luồng nhập CSV, phân quyền
workspace, xuất dữ liệu, suy luận và giải thích có tiếp tục thỏa hợp đồng sau
khi vá lỗi hay không.

Đánh giá người dùng chỉ xem xét mức độ hiểu kết quả, khả năng hoàn thành kịch
bản rà soát và phản hồi về giao diện. Nó không đo độ chính xác dự báo. Nó cũng
không chứng minh người dùng đã tạo ra giá trị tài chính hoặc quyết định tốt hơn
trong vận hành thực tế.

#### 5.1.2. Ranh giới giữa hiệu năng hệ thống, phản hồi người dùng và chất lượng mô hình

Độ trễ, tỷ lệ lỗi HTTP và số lượt tạo tải bị bỏ qua là chỉ số của cấu hình kỹ
thuật được đo. Chúng không phải Macro-F1, Recall hay chất lượng xác suất của mô
hình. Tương tự, một người dùng hoàn thành thao tác trên dashboard không xác
nhận nhãn rủi ro là đúng. Chất lượng phân loại chỉ được báo cáo khi có benchmark
theo thời gian khớp với hợp đồng dữ liệu, feature schema, cutoff và manifest
tái lập.

Đầu ra của khóa luận vẫn là rủi ro lượng giao dịch ghi nhận thấp trong 60 ngày
sau cutoff. Nó không đo trực tiếp tồn kho dư, vốn bị kẹt, nguyên nhân doanh số
thấp hoặc kết quả của khuyến nghị nghiệp vụ.

#### 5.1.3. Tệp bằng chứng, khả năng tái lập và giới hạn kết luận

Các kết quả tải AWS được truy vết bằng cấu hình Terraform, log k6, snapshot
trạng thái ECS và bản capture Prometheus. Các kết quả cục bộ đi kèm tệp tóm tắt
k6, mẫu tài nguyên tiến trình và cấu hình máy đo. Regression chức năng dùng cơ
sở dữ liệu Django trong bộ nhớ và thư mục tạm; nó không dùng AWS, S3, Odoo,
token thật hay dữ liệu merchant.

Mỗi kết luận bên dưới chỉ áp dụng cho endpoint, cấu hình và cửa sổ đo đã nêu.
Các lượt kiểm thử không gọi pipeline dự báo, tạo SHAP, nhập liệu dài hoặc tác
vụ Celery. Vì vậy, chúng không được dùng để suy ra SLA, năng lực production hay
chất lượng mô hình trên dữ liệu Mẹ & Bé.

## Nội dung thay thế cho 5.2

### 5.2. Đánh giá mô hình và giải thích

#### 5.2.1. Điều kiện dữ liệu, nhãn và tái lập

Giao thức đã xác định một quan sát là SKU tại mốc quyết định. Đặc trưng chỉ dùng
sự kiện không muộn hơn cutoff. Nhãn dùng lượng giao dịch đã hoàn tất trong 60
ngày tiếp theo. SKU chỉ đủ điều kiện khi lượng giao dịch lịch sử lớn hơn 5 đơn
vị. Các ngưỡng CRITICAL, HIGH_RISK, MEDIUM_RISK và LOW_RISK được công bố trước
đánh giá, không được điều chỉnh theo kết quả mô hình.

Tại thời điểm rà soát, workspace chưa có benchmark manifest KLTN đã xác minh
đồng thời source hash, contract nhãn, danh sách đặc trưng, temporal split và
held-out test. Vì vậy, chương này không báo cáo Accuracy, Macro-F1, Balanced
Accuracy, per-class Recall, Brier Score, ECE hoặc kết quả so sánh mô hình. Các
con số từ EXP-03, notebook, dashboard hoặc inference runtime không được dùng để
thay thế benchmark này.

#### 5.2.2. Trạng thái kết quả phân loại theo thời gian

Kết quả phân loại theo thời gian được giữ ở trạng thái chưa công bố. Điều này
không có nghĩa mô hình không chạy được. Nó chỉ có nghĩa bằng chứng hiện có chưa
đủ để trả lời RQ2 ở chuẩn khóa luận. Để công bố kết quả, cần tạo một benchmark
manifest chứa tối thiểu hash dữ liệu nguồn, các cutoff huấn luyện–xác thực–kiểm
tra, cửa sổ kết quả 60 ngày, policy nhãn, feature schema, phiên bản mô hình,
script chạy và bảng metric trên tập kiểm tra khóa.

Do lớp MEDIUM_RISK có thể ít mẫu, bảng kết quả tương lai phải kèm class support,
Precision, Recall và F1 theo từng lớp. Macro-F1 và Balanced Accuracy phải được
đọc cùng ma trận nhầm lẫn. Không chọn mô hình chỉ theo Accuracy.

#### 5.2.3. Trạng thái kết quả giải thích mô hình

TreeSHAP đã được hiện thực và được kiểm tra ở cấp chức năng. Tuy nhiên, chưa có
tệp bằng chứng KLTN cho tập quan sát, output được giải thích, giá trị cơ sở và
kiểm tra cộng tính. Vì vậy, chương này không công bố hình SHAP toàn cục, ví dụ
SHAP cục bộ hoặc kết luận về đặc trưng quan trọng. Khi có artefact tương ứng,
caption của mỗi hình phải nêu rõ phiên bản mô hình, tập quan sát, output đang
giải thích và ranh giới phi nhân quả của SHAP.

## Nội dung đặt vào 5.3

### 5.3. Đánh giá kỹ thuật hệ thống bằng k6 và Prometheus

#### 5.3.1. Môi trường kiểm thử riêng tư và cấu hình tái lập

Lượt đo AWS diễn ra trong môi trường staging cô lập từ 15:49:42 đến 16:02:56
UTC ngày 26/11/2026. k6 chạy trên ECS Fargate trong mạng riêng. Prometheus được
khởi tạo tạm thời trong cùng phạm vi mạng để thu thập metric. Kịch bản gọi
`GET /health/live` ở mỗi iteration và `GET /health/ready` ở mỗi 20 iteration.
Nó không gọi pipeline dự báo, SHAP, LLM, nhập liệu hoặc thao tác thay đổi dữ
liệu nghiệp vụ.

API được đo bằng task Fargate 0,5 vCPU và 1 GB bộ nhớ. Cấu hình tự mở rộng cho
phép tối đa hai bản sao. Trong toàn bộ cửa sổ burst, snapshot ECS chỉ ghi nhận
một bản sao API đang chạy. Quan sát này mô tả lượt đo. Nó chưa xác định nguyên
nhân cơ chế mở rộng không tăng số bản sao.

Nguồn: Artefact `aws-private-20261126T152504Z`, gồm
`BAO_CAO_DANH_GIA_TAI.md`, log k6, snapshot ECS và capture Prometheus.

#### 5.3.2. Kịch bản tải và ngưỡng đánh giá đặt trước

Giữ Bảng 5.1 hiện có, nhưng đặt ngay sau đoạn này. Sửa nguồn bảng thành:
`Nguồn: Tác giả trích xuất từ evaluation_harness.tf và nhật ký k6 của lượt đo AWS riêng tư ngày 26/11/2026.`

Ngưỡng được cấu hình trước khi chạy gồm tỷ lệ request lỗi dưới 2%, tỷ lệ check
thành công từ 98% trở lên, p95 dưới 800 ms và p99 dưới 1.500 ms. Ngưỡng này là
tiêu chí đánh giá cho lượt đo. Chúng không phải SLA đã cam kết cho người dùng.

#### 5.3.3. Kết quả kiểm thử từ k6

Đặt Bảng 5.2 tại đây. Trong dòng Burst, sửa p95 thành `5.089,341 ms` và p99
thành `8.183,255 ms`. Không dùng dạng `5.089 ms` hoặc `8.183 ms`, vì chúng làm
thay đổi ý nghĩa số liệu. Sửa tên cột `Đánh giá` thành `Đánh giá theo ngưỡng`.

Kịch bản smoke có 359/359 check thành công, không ghi nhận request lỗi, p95 là
10,676 ms và p99 là 14,662 ms. Kết quả đạt các ngưỡng đã đặt trước trong tải
nhẹ của lượt đo.

Kịch bản burst có 8.587/8.587 check thành công và không ghi nhận request lỗi.
Tuy nhiên, p95 là 5.089,341 ms và p99 là 8.183,255 ms. Hai giá trị này cao hơn
lần lượt 6,36 và 5,46 lần ngưỡng. k6 còn ghi nhận 953 lượt tạo tải bị bỏ qua do
đạt giới hạn 160 virtual user. Vì vậy, cấu hình đo không duy trì được mục tiêu
80 request/giây. Exit code 99 phản ánh vi phạm ngưỡng độ trễ, không phải lỗi
chức năng của endpoint.

Kết quả này không cho phép kết luận dịch vụ đáp ứng burst 80 request/giây. Nó
cũng không cho phép quy kết trực tiếp cho CPU, RAM, cơ sở dữ liệu, mạng hoặc
tự mở rộng, vì lượt đo chưa có metric đủ để tách các nguyên nhân đó.

#### 5.3.4. Quan sát Prometheus và giới hạn độ bao phủ chỉ số

Đặt Bảng 5.3 tại đây. Sửa mô tả `Mẫu thu thập thành công` thành `118/121 mẫu
up=1`; dòng còn lại là `3/121 mẫu up=0`. Đây là trạng thái scrape của Prometheus,
không phải uptime hay availability của API.

Prometheus quan sát tốc độ request lớn nhất là 52,018 request/giây. Giá trị này
thấp hơn mục tiêu burst 80 request/giây. Ba query về server error rate, p95 và
p99 phía dịch vụ không trả về series. Vì vậy, không thay chúng bằng 0 và không
kết luận backend không có 5xx hoặc có độ trễ thấp. Thiếu metric này cũng là lý
do không thể quy nguyên nhân burst cho riêng CPU hoặc RAM.

#### 5.3.5. Xác định cận tải cục bộ

Giữ Bảng 5.4, nhưng sửa câu mở đầu thành: `Môi trường cục bộ được dùng để tìm
cận tải tái lập cho endpoint /health/live, không dùng để ước lượng năng lực AWS
hoặc toàn hệ thống.`

Trong dải mức đã thử, 29 request/giây đạt trong hai lượt độc lập. Mỗi lượt có
3.052 request, tỷ lệ lỗi 0% và không có lượt tạo tải bị bỏ qua. Mức 30
request/giây có p99 3.653,846 ms và 11 lượt tạo tải bị bỏ qua. Vì vậy, 29
request/giây chỉ là cận cao nhất đã kiểm chứng trong tập cấu hình local này.
Nó không phải công suất tối đa của hệ thống.

#### 5.3.6. Kiểm thử hồi quy chức năng và bảo mật

Lượt regression cuối ngày 03/12/2026 chạy 628 kiểm thử, trong đó có một kiểm
thử được đánh dấu bỏ qua. Tất cả kiểm thử còn lại đạt. Phạm vi gồm nhập CSV,
export, xác thực, phân quyền theo workspace, cô lập tenant, health/readiness,
suy luận và TreeSHAP. Lượt chạy dùng cơ sở dữ liệu Django trong bộ nhớ và thư
mục tạm. Nó không dùng AWS, S3, Odoo, email, token thật hoặc dữ liệu merchant.

Kết quả này xác nhận các hợp đồng chức năng đã kiểm tra không bị hồi quy trong
môi trường test. Nó không thay thế pentest độc lập, kiểm thử migration,
sao lưu–khôi phục, IAM trên cloud hoặc đánh giá bảo mật từ Internet.

Nguồn: `ops/e2e-artifacts/20261203-import-security/final-full-regression-summary.md`.

## 5.4. Đánh giá người dùng đối với hệ thống hỗ trợ rà soát

Không điền bất kỳ tỷ lệ, điểm Likert, thời gian tiết kiệm hay trích dẫn người
dùng nào trước khi Vũ bàn giao dữ liệu gốc. Notebook `KAN-53` tham chiếu các
CSV khảo sát không tồn tại trong workspace; các số N=5, 4,8/5, 91,4% và 86,8%
trong notebook không đủ điều kiện đưa vào khóa luận.

### 5.4.1. Mục tiêu khảo sát, đối tượng tham gia và cách thu thập phản hồi

Khảo sát người dùng đánh giá mức độ hiểu thông tin rủi ro, khả năng truy xuất
lý do hiển thị và mức thuận tiện khi rà soát một SKU. Đối tượng, tiêu chí tuyển
chọn, số người tham gia, thời gian, hình thức thu thập và cơ chế đồng thuận phải
được mô tả từ biên bản khảo sát thực tế. Dữ liệu không định danh từng người
tham gia. [CẦN BỔ SUNG: nguồn khảo sát, n, thời gian và điều kiện đồng thuận]

### 5.4.2. Kịch bản sử dụng và bộ câu hỏi đánh giá

Mỗi người tham gia thực hiện cùng một kịch bản: mở danh sách SKU cần rà soát,
chọn một SKU, đọc mức rủi ro và dữ liệu giải thích, rồi trả lời câu hỏi về thông
tin cần kiểm tra tiếp theo. Bảng hỏi phải tách rõ câu về khả năng hiểu, khả năng
truy vết và mức hữu ích cảm nhận. Không hỏi người dùng liệu hệ thống đã tạo ra
lợi ích tài chính nếu nghiên cứu không đo kết quả hành động thực tế.

### 5.4.3. Kết quả đánh giá định lượng của người dùng

[CHỈ ĐIỀN SAU KHI CÓ FILE GỐC.] Báo cáo cỡ mẫu, số câu trả lời hợp lệ, thang đo,
trung bình hoặc trung vị, độ phân tán và mẫu số cho từng câu hỏi. Với cỡ mẫu
nhỏ, chỉ mô tả kết quả trên nhóm tham gia; không suy rộng cho cộng đồng người
bán thương mại điện tử.

### 5.4.4. Phản hồi định tính, vấn đề ghi nhận và đề xuất cải tiến

[CHỈ ĐIỀN SAU KHI CÓ BIÊN BẢN/MÃ HÓA.] Mỗi chủ đề cần có số lượt đề cập hoặc
trích dẫn đã ẩn danh. Tách phản hồi về giao diện khỏi nhận định về tính đúng đắn
của mô hình. Không dùng một câu nhận xét đơn lẻ để khẳng định hệ thống dễ dùng.

### 5.4.5. Giới hạn của khảo sát người dùng

Khảo sát phản ánh trải nghiệm của nhóm tham gia trong kịch bản ngắn. Nó có thể
chịu ảnh hưởng của cỡ mẫu, kinh nghiệm số, kiến thức nghiệp vụ và việc người
tham gia chưa dùng hệ thống trong chu kỳ vận hành thực tế. Vì vậy, phản hồi chỉ
được dùng để cải tiến giao diện và quy trình rà soát. Nó không chứng minh độ
chính xác mô hình, hiệu quả hành động hoặc giá trị tài chính.

## Nội dung thay thế cho 5.5

### 5.5. Thảo luận tổng hợp

#### 5.5.1. Đối chiếu kết quả kỹ thuật, mô hình và phản hồi người dùng

Kết quả kỹ thuật cho thấy hệ thống phản hồi tốt ở tải nhẹ của endpoint health,
nhưng cấu hình staging đã đo không đạt ngưỡng độ trễ ở burst. Regression xác
nhận các luồng được kiểm tra vận hành đúng sau các bản vá gần nhất. Hai kết quả
này chỉ nói về phần mềm và cấu hình được đo. Chúng không trả lời mô hình phân
lớp có tốt hơn baseline hay không.

Chất lượng mô hình và giải thích vẫn chờ benchmark KLTN tái lập. Khi dữ liệu
khảo sát được bàn giao, phản hồi người dùng sẽ bổ sung góc nhìn về khả năng sử
dụng. Phản hồi đó không thay thế benchmark mô hình hoặc tải kỹ thuật.

#### 5.5.2. Những kết luận có thể và không thể rút ra

Khóa luận có thể kết luận hệ thống đã hiện thực các lớp tiếp nhận dữ liệu, kiểm
tra chất lượng, cô lập workspace, gói bằng chứng và giao diện hỗ trợ rà soát.
Các endpoint health đạt ngưỡng trong smoke. Cấu hình staging đã đo không đạt
ngưỡng p95 và p99 trong burst. Cận tải local được quan sát tại endpoint health
chỉ đạt đến 29 request/giây trong tập mức tải đã thử.

Khóa luận không thể kết luận giới hạn burst do riêng CPU, RAM hoặc autoscaling.
Nó cũng không thể kết luận hệ thống nhận diện tồn kho dư, làm giảm hàng chậm,
giải phóng vốn hoặc cải thiện quyết định. Những kết luận này cần dữ liệu tồn kho
theo thời điểm, kết quả hành động và thiết kế đánh giá riêng.

#### 5.5.3. Các đe dọa tới tính giá trị và hướng hoàn thiện

Đe dọa thứ nhất là độ bao phủ của kiểm thử tải. Hai endpoint health không đại
diện cho luồng nhập CSV, truy vấn dashboard, xử lý nền hoặc suy luận. Đe dọa
thứ hai là metric phía server còn thiếu series lỗi và histogram độ trễ. Đe dọa
thứ ba là benchmark KLTN theo thời gian và artefact SHAP chưa được khóa. Đe dọa
thứ tư là dữ liệu khảo sát người dùng chưa có trong bộ bằng chứng hiện tại.

Lượt tiếp theo cần đo tách tải sinh ra và API, thu CPU, RSS, kết nối MySQL,
độ sâu hàng Celery, Redis và metric latency/error của Django. Cùng lúc, cần tạo
benchmark manifest KLTN cho temporal split và lưu dữ liệu khảo sát đã ẩn danh.

## Nội dung thay thế cho 5.6

### 5.6. Kết luận chương

Chương 5 đã đánh giá độc lập phản hồi kỹ thuật, regression chức năng và điều
kiện công bố kết quả mô hình. Smoke đạt ngưỡng trên endpoint health. Burst AWS
và các mức tải local vượt cận đã đặt trước, nên không được mô tả hệ thống là ổn
định ở tải cao. Regression xác nhận 628 kiểm thử đạt trong môi trường test.

Chương chưa công bố metric phân loại, hiệu chỉnh xác suất hoặc SHAP cho KLTN vì
thiếu benchmark manifest đã xác minh. Khảo sát người dùng chỉ được hoàn thiện
khi có dữ liệu gốc. Các giới hạn này tạo ranh giới rõ giữa những gì hệ thống đã
kiểm tra và những gì cần được đánh giá tiếp ở Chương 6.

## Dữ liệu cần nhận từ Vũ trước khi hoàn thiện 5.4

1. File dữ liệu khảo sát đã ẩn danh và codebook.
2. Số người được mời, số phản hồi hợp lệ, tiêu chí chọn mẫu và thời gian khảo sát.
3. Kịch bản tác vụ, đáp án chuẩn nếu có, và cách tính completion/time/accuracy.
4. Mẫu câu hỏi, thang Likert, quy tắc xử lý thiếu dữ liệu và sự đồng thuận.
5. Biên bản hoặc bảng mã hóa phản hồi mở đã ẩn danh.
