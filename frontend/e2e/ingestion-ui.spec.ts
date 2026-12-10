import { expect, test } from './fixtures';

test.describe('Nạp tệp CSV', () => {
  test('từ chối định dạng không phải CSV bằng hướng dẫn rõ ràng', async ({ importPage }) => {
    await importPage.locator('input[type="file"]').setInputFiles({
      name: 'sales-e2e.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('not a csv'),
    });

    await expect(importPage.getByText('Không thể đọc hoặc phân tích tệp CSV')).toBeVisible();
    await expect(importPage.getByText('Chỉ hỗ trợ tệp định dạng .csv. Vui lòng kiểm tra lại.')).toBeVisible();
    await expect(importPage.getByRole('button', { name: 'Thử chọn tệp CSV khác' })).toBeVisible();
  });

  test('đưa CSV hợp lệ qua xác nhận cột rồi mới hiển thị tổng quan dữ liệu', async ({ importPage, importApiProbe }) => {
    await importPage.locator('input[type="file"]').setInputFiles({
      name: 'sales-e2e.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from(
        'order_id,item_sku,quantity,order_date\nORD-E2E-001,NOISY-CRIT-0001,1,2026-10-28\nORD-E2E-002,NOISY-HIGH-0001,1,2026-10-29\n',
      ),
    });

    await expect(importPage.getByText('Kiểm tra cấu trúc CSV: HỢP LỆ')).toBeVisible();
    await expect(importPage.getByText('Dòng hợp lệ:')).toBeVisible();
    await expect(importPage.getByRole('button', { name: 'Tiếp tục sang Xác nhận cột →' })).toBeVisible();
    expect(importApiProbe.getProcessCallCount()).toBe(0);

    await importPage.getByRole('button', { name: 'Tiếp tục sang Xác nhận cột →' }).click();
    await expect(importPage).toHaveURL(/#\/app\/import\/mapping$/);
    await expect(importPage.getByRole('heading', { name: 'Khớp các trường thông tin bán hàng' })).toBeVisible();
    await expect(importPage.getByText('Đã chọn đủ các trường thông tin bắt buộc')).toBeVisible();
    expect(importApiProbe.getProcessCallCount()).toBe(0);

    await importPage.getByRole('button', { name: /Xác nhận & Xem tổng quan tệp/ }).click();
    // Initial uploads now use the same durable worker as incremental
    // uploads.  Waiting for this request protects the UI from regressing to
    // the synchronous endpoint, which blocks the browser on a large CSV.
    await expect.poll(() => importApiProbe.getAsyncImportCallCount()).toBe(1);
    expect(importApiProbe.getProcessCallCount()).toBe(0);
    await expect(importPage).toHaveURL(/#\/app\/import\/profile\/e2e-upload-session$/);
    await expect(importPage.getByRole('heading', { name: 'Kết quả kiểm tra & Thống kê dữ liệu' })).toBeVisible();
    await expect(importPage.getByText('ĐẠT YÊU CẦU')).toBeVisible();
    await expect(importPage.getByText('Bản ghi hợp lệ mới thêm:')).toBeVisible();
  });

  test('giữ tệp lớn trong wizard để người dùng vẫn xác nhận ánh xạ cột', async ({ importPage, importApiProbe }) => {
    // The browser must serialize the actual 5 MB fixture before the mocked
    // upload route receives it; reserve time for transport, not for a fixed
    // UI sleep.
    test.setTimeout(75_000);

    await importPage.locator('input[type="file"]').setInputFiles({
      name: 'sales-large-e2e.csv',
      mimeType: 'text/csv',
      buffer: Buffer.concat([
        Buffer.from('order_id,item_sku,quantity,order_date\nORD-E2E-001,NOISY-CRIT-0001,1,2026-10-28\n'),
        Buffer.alloc(5 * 1024 * 1024, 'a'),
      ]),
    });

    await expect(importPage.getByText('Kiểm tra cấu trúc CSV: HỢP LỆ')).toBeVisible({ timeout: 55_000 });
    await expect(importPage).not.toHaveURL(/#\/app\/queue$/);
    expect(importApiProbe.getProcessCallCount()).toBe(0);
    expect(importApiProbe.getAsyncImportCallCount()).toBe(0);

    await importPage.getByRole('button', { name: 'Tiếp tục sang Xác nhận cột →' }).click();
    await expect(importPage).toHaveURL(/#\/app\/import\/mapping$/);
    await expect(importPage.getByRole('heading', { name: 'Khớp các trường thông tin bán hàng' })).toBeVisible();
  });

  test('tự nhận diện tiêu đề tiếng Việt phổ biến mà không cần Gemini', async ({ importPage }) => {
    await importPage.locator('input[type="file"]').setInputFiles({
      name: 'sales-vietnamese-e2e.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from('Mã hàng,Ngày bán,SL bán,Tên hàng,Giá bán\nAO-E2E-001,14/05/2026,2,Áo thun,199000\n'),
    });

    await importPage.getByRole('button', { name: 'Tiếp tục sang Xác nhận cột →' }).click();
    await expect(importPage.getByLabel('Cột cho Mã SKU')).toHaveValue('Mã hàng');
    await expect(importPage.getByLabel('Cột cho Ngày giao dịch')).toHaveValue('Ngày bán');
    await expect(importPage.getByLabel('Cột cho Số lượng')).toHaveValue('SL bán');
    await expect(importPage.getByText('Đã chọn đủ các trường thông tin bắt buộc')).toBeVisible();
    await expect(importPage.getByRole('alert')).toHaveCount(0);
  });

  test('không tự đoán khi có hai cột SKU phù hợp và hướng dẫn người dùng chọn', async ({ importPage }) => {
    await importPage.locator('input[type="file"]').setInputFiles({
      name: 'sales-ambiguous-e2e.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from('Mã hàng,Mã sản phẩm,Ngày bán,SL bán\nAO-E2E-001,MODEL-E2E-001,14/05/2026,2\n'),
    });

    await importPage.getByRole('button', { name: 'Tiếp tục sang Xác nhận cột →' }).click();
    await expect(importPage.getByRole('alert')).toContainText('Mã SKU');
    await expect(importPage.getByLabel('Cột cho Mã SKU')).toHaveValue('');
    await expect(importPage.getByText('Có nhiều cột phù hợp: Mã hàng, Mã sản phẩm.')).toBeVisible();

    await importPage.getByLabel('Cột cho Mã SKU').selectOption('Mã hàng');
    await expect(importPage.getByRole('alert')).toHaveCount(0);
    await expect(importPage.getByText('Đã chọn đủ các trường thông tin bắt buộc')).toBeVisible();
  });

  test('cho phép người dùng khôi phục tệp có tiêu đề lạ bằng chọn cột thủ công', async ({ importPage, importApiProbe }) => {
    await importPage.locator('input[type="file"]').setInputFiles({
      name: 'sales-unknown-columns-e2e.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from('article_key,event_marker,units_moved,order_reference\nAO-E2E-001,2026-10-28,2,ORD-E2E-001\n'),
    });

    await importPage.getByRole('button', { name: 'Tiếp tục sang Xác nhận cột →' }).click();
    await expect(importPage.getByRole('alert')).toContainText('Mã SKU, Ngày giao dịch, Số lượng');

    await importPage.getByLabel('Cột cho Mã SKU').selectOption('article_key');
    await importPage.getByLabel('Cột cho Ngày giao dịch').selectOption('event_marker');
    await importPage.getByLabel('Cột cho Số lượng').selectOption('units_moved');
    await expect(importPage.getByRole('alert')).toHaveCount(0);

    await importPage.getByRole('button', { name: /Xác nhận & Xem tổng quan tệp/ }).click();
    await expect.poll(() => importApiProbe.getAsyncImportCallCount()).toBe(1);
    expect(importApiProbe.getProcessCallCount()).toBe(0);
    await expect(importPage.getByRole('heading', { name: 'Kết quả kiểm tra & Thống kê dữ liệu' })).toBeVisible();
  });

  test('chặn một cột bị gán đồng thời cho hai trường bắt buộc', async ({ importPage }) => {
    await importPage.locator('input[type="file"]').setInputFiles({
      name: 'sales-unknown-columns-e2e.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from('article_key,event_marker,units_moved,order_reference\nAO-E2E-001,2026-10-28,2,ORD-E2E-001\n'),
    });

    await importPage.getByRole('button', { name: 'Tiếp tục sang Xác nhận cột →' }).click();
    await importPage.getByLabel('Cột cho Mã SKU').selectOption('article_key');
    await importPage.getByLabel('Cột cho Ngày giao dịch').selectOption('event_marker');
    await importPage.getByLabel('Cột cho Số lượng').selectOption('article_key');

    await expect(importPage.getByRole('alert')).toContainText('Một cột không thể đồng thời là hai thông tin bắt buộc');
    await expect(importPage.getByRole('button', { name: /Xác nhận & Xem tổng quan tệp/ })).toBeDisabled();

    await importPage.getByLabel('Cột cho Số lượng').selectOption('units_moved');
    await expect(importPage.getByRole('alert')).toHaveCount(0);
    await expect(importPage.getByRole('button', { name: /Xác nhận & Xem tổng quan tệp/ })).toBeEnabled();
  });

  test('yêu cầu người dùng chọn cột số lượng khi tệp có nhiều cột số lượng hợp lệ', async ({ importPage }) => {
    await importPage.locator('input[type="file"]').setInputFiles({
      name: 'enterprise-inventory-e2e.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from(
        'order_id,order_date,sku,product_name,category,quantity,unit_price,total_amount,cost_price,stock_on_hand,order_status\n'
        + 'ORD-2026-101340,2026-02-07,SAFE-007,Sản phẩm Tồn Kho An Toàn 7,Mẹ & Bé,2,69550,139100,53500,32,COMPLETED\n',
      ),
    });

    await importPage.getByRole('button', { name: 'Tiếp tục sang Xác nhận cột →' }).click();
    await expect(importPage.getByRole('alert')).toContainText('Số lượng');
    await importPage.getByLabel('Cột cho Số lượng').selectOption('quantity');
    await expect(importPage.getByRole('alert')).toHaveCount(0);
    await expect(importPage.getByRole('button', { name: /Xác nhận & Xem tổng quan tệp/ })).toBeEnabled();
  });

  test('nạp bổ sung chạy nền, giữ người dùng ở tab trước đó và chỉ cập nhật khi job hoàn tất', async ({ page, importApiProbe }) => {
    await page.goto('/#/app/dashboard');
    await expect(page.getByRole('button', { name: 'Bổ sung dữ liệu' })).toBeVisible();
    await page.getByRole('button', { name: 'Bổ sung dữ liệu' }).click();
    await expect(page).toHaveURL(/#\/app\/import$/);

    await page.locator('input[type="file"]').setInputFiles({
      name: 'sales-incremental-e2e.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from(
        'order_id,item_sku,quantity,order_date\nORD-E2E-003,NOISY-CRIT-0001,1,2026-10-30\n',
      ),
    });
    await expect(page.getByText('Kiểm tra cấu trúc CSV: HỢP LỆ')).toBeVisible();
    await page.getByRole('button', { name: 'Tiếp tục sang Xác nhận cột →' }).click();
    await expect(page).toHaveURL(/#\/app\/import\/mapping$/);

    const enqueueRequest = page.waitForRequest((request) =>
      request.url().includes('/api/v2/ingestion/process-async'),
    );
    await page.getByRole('button', { name: /Xác nhận & Xem tổng quan tệp/ }).click();
    await enqueueRequest;

    await expect.poll(() => importApiProbe.getAsyncImportCallCount()).toBe(1);
    expect(importApiProbe.getProcessCallCount()).toBe(0);
    expect(importApiProbe.getLastAsyncImportPayload()).toMatchObject({
      sessionId: 'e2e-upload-session',
      sessionType: 'INCREMENTAL',
      mappingRule: {
        itemSku: 'item_sku',
        orderDate: 'order_date',
        stock: 'quantity',
      },
    });
    await expect(page).toHaveURL(/#\/app\/dashboard$/);
    await expect(page).not.toHaveURL(/#\/app\/queue$/);
    await expect(page.getByText('Dữ liệu đang được xử lý nền. Báo cáo hiện tại vẫn giữ nguyên.')).toBeVisible();

    await expect(page.getByText('Dữ liệu đã cập nhật. Các báo cáo sẽ dùng bộ dữ liệu mới khi bạn mở lại.')).toBeVisible({ timeout: 6_000 });
    await expect.poll(() => importApiProbe.getJobStatusCallCount()).toBeGreaterThanOrEqual(2);
  });

  test('đưa lỗi kiểm tra CSV về màn kết quả cuối thay vì hàng chờ', async ({ importPage, importApiProbe }) => {
    await importPage.locator('input[type="file"]').setInputFiles({
      name: 'sales-rejected-e2e.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from('order_id,item_sku,quantity,order_date\n'),
    });

    await expect(importPage).toHaveURL(/#\/app\/import\/profile\/e2e-upload-session$/);
    await expect(importPage.getByRole('heading', { name: 'Kết quả kiểm tra & Thống kê dữ liệu' })).toBeVisible();
    await expect(importPage.getByRole('alert')).toContainText('Tệp CSV không đạt yêu cầu kiểm tra.');
    await expect(importPage).not.toHaveURL(/#\/app\/queue$/);
    expect(importApiProbe.getProcessCallCount()).toBe(0);
    expect(importApiProbe.getAsyncImportCallCount()).toBe(0);
  });
});
