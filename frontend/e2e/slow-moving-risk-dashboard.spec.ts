import { expect, test } from './fixtures';

test.describe('Dashboard SKU bán chậm', () => {
  test('giữ dữ liệu trang Rủi ro trong cache khi quay lại tab', async ({ riskPage, riskApiProbe }) => {
    expect(riskApiProbe.getAssessmentListCallCount()).toBe(1);

    await riskPage.goto('/#/app/dashboard');
    await expect(riskPage).toHaveURL(/#\/app\/dashboard$/);
    await riskPage.goto('/#/app/risk');
    await expect(riskPage.getByRole('heading', { name: 'SKU bán chậm cần xử lý' })).toBeVisible();

    await expect.poll(() => riskApiProbe.getAssessmentListCallCount()).toBe(1);
  });

  test('giữ bằng chứng temporal ở chế độ tham khảo và không đổi mức ưu tiên vận hành', async ({ riskPage }) => {
    await test.step('Hiển thị số liệu dashboard và trạng thái nghiên cứu bằng tiếng Việt', async () => {
      await expect(riskPage.getByText(/5000\/5000 SKU đủ điều kiện/)).toBeVisible();
      await expect(riskPage.getByText('Kết quả tham khảo đang được theo dõi')).toBeVisible();
      await expect(riskPage.getByText('Chỉ để đối chiếu')).toBeVisible();
      await expect(riskPage.getByText('Đã có 0/100 SKU đủ 60 ngày. Hệ thống chưa công bố chỉ số để tránh kết luận vội.')).toBeVisible();
    });

    await test.step('Mở SKU và kiểm tra bằng chứng chỉ được tải khi cần', async () => {
      const row = riskPage.getByRole('row', { name: /NOISY-CRIT-0001/ });
      await expect(row).toContainText('Rủi ro rất cao');
      const evidenceResponse = riskPage.waitForResponse((response) =>
        response.url().includes('/temporal-research') && response.status() === 200,
      );

      await riskPage.getByText('NOISY-CRIT-0001', { exact: true }).click();
      await evidenceResponse;

      const drawer = riskPage.getByRole('dialog');
      await expect(drawer).toContainText('NOISY-CRIT-0001 - Sản phẩm kiểm thử bán rất chậm');
      await expect(drawer).toContainText('Kết quả tham khảo cho SKU này');
      await expect(drawer).toContainText('CRITICAL, HIGH_RISK');
      await expect(drawer).toContainText('Cần kiểm tra thêm dữ liệu');
      await expect(drawer).toContainText('Ưu tiên kiểm tra phương án giảm tồn kho cho SKU này.');
    });
  });

  test('hiển thị lỗi tải dữ liệu rõ ràng và có thao tác thử lại', async ({ unavailableRiskPage }) => {
    await expect(unavailableRiskPage.getByRole('alert')).toContainText('Chưa thể tải đánh giá rủi ro');
    await expect(unavailableRiskPage.getByRole('alert')).toContainText('Nguồn dữ liệu tạm thời chưa phản hồi.');
    await expect(unavailableRiskPage.getByRole('button', { name: 'Thử tải lại' })).toBeVisible();
  });

  test('không nhầm SKU thiếu bằng chứng tồn kho với SKU rủi ro thấp', async ({ unassessedRiskPage }) => {
    await expect(unassessedRiskPage.getByText('500 SKU chưa thể đánh giá; chúng không được xếp vào nhóm rủi ro thấp.')).toBeVisible();
    await expect(unassessedRiskPage.getByText('Chưa có ảnh chụp tồn kho đã xác minh (500 SKU)')).toBeVisible();
    await expect(unassessedRiskPage.getByRole('button', { name: 'Nạp tệp CSV' })).toBeVisible();
  });
});
