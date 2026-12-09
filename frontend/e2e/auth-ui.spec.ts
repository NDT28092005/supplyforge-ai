import { expect, test } from '@playwright/test';

test('hiển thị hướng dẫn rõ ràng khi Google OAuth chưa được cấu hình', async ({ page }) => {
  await page.route('**/api/v1/auth/refresh', route => route.fulfill({
    status: 401,
    contentType: 'application/json',
    body: JSON.stringify({ error: 'Chưa đăng nhập.' }),
  }));

  await page.goto('/#/auth?error=google_auth_unavailable');

  await expect(page.getByText(
    'Đăng nhập Google chưa được cấu hình cho môi trường này. Vui lòng dùng email/mật khẩu hoặc liên hệ quản trị viên.',
  )).toBeVisible();
});
