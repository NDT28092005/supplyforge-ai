import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const artifactDir = process.argv[2];
if (!artifactDir) throw new Error('Usage: node summarize_local_health_burst.mjs <artifact-dir>');

const readJson = (name) => JSON.parse(fs.readFileSync(path.join(artifactDir, name), 'utf8'));
const number = (value, digits = 3) => Number.isFinite(value) ? value.toFixed(digits) : 'không có';
const percent = (value, digits = 2) => Number.isFinite(value) ? `${(value * 100).toFixed(digits)}%` : 'không có';
// `--summary-export` stores each metric directly. It does not wrap metric
// values in the terminal reporter’s `values` object.
const duration = (summary, key) => summary.metrics?.[key] || {};
const counter = (summary, key) => summary.metrics?.[key] || {};

function profileRow(profile) {
  const summary = readJson(`k6-${profile}-summary.json`);
  const req = counter(summary, 'http_reqs');
  const check = counter(summary, 'checks');
  const failed = counter(summary, 'http_req_failed');
  const latency = duration(summary, 'http_req_duration');
  const dropped = counter(summary, 'dropped_iterations');
  // k6 summary exports `true` when an individual threshold has failed. The
  // process exit status is the authoritative aggregate result.
  const exitStatus = Number(fs.readFileSync(path.join(artifactDir, `k6-${profile}-exit-code.txt`), 'utf8').trim());
  return {
    profile,
    requests: req.count ?? 0,
    checks: check.passes !== undefined && check.fails !== undefined ? `${check.passes}/${check.passes + check.fails}` : 'không có',
    failed: percent(failed.value ?? 0),
    p95: number(latency['p(95)']),
    p99: number(latency['p(99)']),
    average: number(latency.avg),
    max: number(latency.max),
    dropped: dropped.count ?? 0,
    passed: exitStatus === 0,
  };
}

function sampleSummary() {
  const samplePath = path.join(artifactDir, 'resource-samples.tsv');
  if (!fs.existsSync(samplePath)) return { rows: 0 };
  const rows = fs.readFileSync(samplePath, 'utf8').trim().split('\n').slice(1)
    .map((line) => line.split('\t'))
    .filter((cells) => cells.length >= 7);
  const nums = (index) => rows.map((cells) => Number(cells[index])).filter(Number.isFinite);
  const max = (values) => values.length ? Math.max(...values) : null;
  const min = (values) => values.length ? Math.min(...values) : null;
  return {
    rows: rows.length,
    backendCpuPeak: max(nums(3)),
    backendRssPeakKiB: max(nums(4)),
    backendProcessesPeak: max(nums(5)),
    hostAvailableMinKiB: min(nums(2)),
  };
}

const smoke = profileRow('smoke');
const burst = profileRow('burst');
const resources = sampleSummary();
const host = readJson('host.json');
const started = fs.readFileSync(path.join(artifactDir, 'started-at-utc.txt'), 'utf8').trim();
const completed = fs.readFileSync(path.join(artifactDir, 'completed-at-utc.txt'), 'utf8').trim();
const hostMemoryGiB = (host.totalMemoryBytes / 1024 ** 3).toFixed(1);
const rssMiB = resources.backendRssPeakKiB === null ? 'không có' : (resources.backendRssPeakKiB / 1024).toFixed(1);
const availableMiB = resources.hostAvailableMinKiB === null ? 'không có' : (resources.hostAvailableMinKiB / 1024).toFixed(1);

const result = `# Báo cáo kiểm thử tải cục bộ — SupplyForge AI\n\n## 1. Phạm vi và môi trường\n\nLượt đo chạy trên máy cục bộ từ ${started} đến ${completed}. Máy dùng ${host.cpuModel}, ${host.logicalCpuCount} luồng xử lý và ${hostMemoryGiB} GiB bộ nhớ vật lý. Hệ điều hành là ${host.platform}.\n\nDịch vụ được chạy cục bộ bằng Gunicorn với ba worker và SQLite. Công cụ tạo tải chạy trong container k6 tạm thời trên cùng máy. Kịch bản chỉ gọi chức năng kiểm tra trạng thái sống. Nó không thực hiện đăng nhập, truy xuất dashboard, nhập dữ liệu, dự báo rủi ro, tạo giải thích hoặc thay đổi dữ liệu nghiệp vụ.\n\nVì bộ tạo tải và dịch vụ cùng dùng một máy, kết quả phản ánh năng lực của cấu hình local end-to-end. Kết quả không đại diện cho năng lực production hoặc hạ tầng AWS.\n\n## 2. Tiêu chí đánh giá\n\nNgưỡng đặt trước gồm tỷ lệ lỗi dưới 1%, tỷ lệ kiểm tra thành công trên 99%, p95 dưới 800 ms và p99 dưới 1.500 ms.\n\n## 3. Kết quả k6\n\n| Kịch bản | Số yêu cầu | Kiểm tra thành công | Tỷ lệ lỗi | Trung bình | p95 | p99 | Lớn nhất | Lượt tạo tải bị bỏ qua | Đánh giá |\n|---|---:|---:|---:|---:|---:|---:|---:|---:|---|\n| Smoke | ${smoke.requests.toLocaleString('vi-VN')} | ${smoke.checks} | ${smoke.failed} | ${smoke.average} ms | ${smoke.p95} ms | ${smoke.p99} ms | ${smoke.max} ms | ${smoke.dropped.toLocaleString('vi-VN')} | ${smoke.passed ? 'Đạt' : 'Không đạt'} |\n| Burst | ${burst.requests.toLocaleString('vi-VN')} | ${burst.checks} | ${burst.failed} | ${burst.average} ms | ${burst.p95} ms | ${burst.p99} ms | ${burst.max} ms | ${burst.dropped.toLocaleString('vi-VN')} | ${burst.passed ? 'Đạt' : 'Không đạt'} |\n\nKịch bản smoke xác định phản hồi của dịch vụ ở tải nhẹ. Kịch bản burst tăng dần đến 800 yêu cầu/giây. Một lượt tạo tải bị bỏ qua thể hiện bộ tạo tải không khởi tạo được lượt mới đúng thời điểm. Chỉ số này phải được đọc cùng p95, p99 và tài nguyên máy.\n\n## 4. Quan sát tài nguyên cục bộ\n\nĐã ghi ${resources.rows} mẫu tài nguyên, mỗi giây một mẫu. Tổng CPU hiển thị ở đây là tổng giá trị %CPU của các tiến trình Gunicorn; trên máy nhiều luồng, giá trị này có thể vượt 100%.\n\n| Chỉ số | Giá trị quan sát |\n|---|---:|\n| Số worker Gunicorn lớn nhất | ${resources.backendProcessesPeak ?? 'không có'} |\n| %CPU Gunicorn lớn nhất | ${resources.backendCpuPeak === null ? 'không có' : `${resources.backendCpuPeak.toFixed(1)}%`} |\n| RSS Gunicorn lớn nhất | ${rssMiB} MiB |\n| Bộ nhớ host còn khả dụng thấp nhất | ${availableMiB} MiB |\n\nCác số liệu này chỉ phản ánh tiến trình backend và máy cục bộ. Chúng không đo MySQL, Redis, Celery hoặc luồng nghiệp vụ, vì các thành phần đó không nằm trong phạm vi lượt đo.\n\n## 5. Kết luận và giới hạn\n\n${burst.passed
  ? 'Trong phạm vi endpoint kiểm tra trạng thái, cấu hình local đáp ứng các ngưỡng đã đặt trước ở lượt burst này.'
  : 'Trong phạm vi endpoint kiểm tra trạng thái, cấu hình local không đáp ứng đầy đủ các ngưỡng đã đặt trước ở lượt burst này.'}\n\nKhông dùng kết quả này để khẳng định năng lực của luồng nghiệp vụ, chất lượng mô hình, khả năng dự báo, khả năng giải thích hoặc năng lực production. SQLite và bộ tạo tải cùng nằm trên một máy, nên điểm nghẽn có thể thuộc backend, bộ tạo tải hoặc tài nguyên dùng chung. Một lượt đánh giá tiếp theo cần tách bộ tạo tải khỏi dịch vụ và dùng MySQL, Redis cùng các luồng nghiệp vụ đọc thực tế.\n\n*Nguồn: Artefact kiểm thử tải cục bộ được tạo ngày ${completed.slice(0, 10)}.*\n`;

fs.writeFileSync(path.join(artifactDir, 'BAO_CAO_DANH_GIA_TAI_CUC_BO.md'), result);
