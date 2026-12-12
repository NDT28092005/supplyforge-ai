import { expect, test } from '@playwright/test';

async function isolatePublicPage(page: import('@playwright/test').Page): Promise<void> {
  await page.route('**/api/**', async (route) => {
    if (route.request().url().includes('/data/check')) {
      await route.fulfill({ contentType: 'application/json', body: JSON.stringify({ hasData: false }) });
      return;
    }
    await route.abort();
  });
}

const responsiveViewports = [
  { name: 'phone-small', width: 375, height: 667, usesMobileMenu: true },
  { name: 'phone-large', width: 430, height: 932, usesMobileMenu: true },
  { name: 'tablet-portrait', width: 768, height: 1024, usesMobileMenu: true },
  { name: 'tablet-landscape', width: 1024, height: 768, usesMobileMenu: false },
  { name: 'laptop', width: 1280, height: 800, usesMobileMenu: false },
  { name: 'wide-desktop', width: 1440, height: 900, usesMobileMenu: false },
  { name: 'large-desktop', width: 1847, height: 2828, usesMobileMenu: false }
] as const;

test.describe('Public Home: CSV-first journey', () => {
  test('the Home message remains understandable when JavaScript is unavailable', async ({ browser }, testInfo) => {
    const context = await browser.newContext({ javaScriptEnabled: false });
    const page = await context.newPage();
    await page.goto(`${testInfo.project.use.baseURL}/#/`);

    await expect(page.getByRole('heading', { name: 'Kiểm tra dữ liệu đơn hàng trước khi quyết định xử lý tồn kho.' })).toBeVisible();
    // Chromium exposes descendants of <noscript> through the accessibility tree
    // but `getByText` does not reliably query those descendants with JavaScript
    // disabled. Assert the rendered fallback container instead.
    await expect(page.locator('main.sf-noscript')).toContainText('Vui lòng bật JavaScript để đăng nhập và nhập file CSV đơn hàng.');
    await context.close();
  });

  test('anonymous visitors see a complete static-first Home and authenticate before import', async ({ page }) => {
    await test.step('Open Home without an application session', async () => {
      await isolatePublicPage(page);
      await page.goto('/#/');
      await expect(page.getByRole('heading', { name: 'Nhìn ra hàng cần xem trước, trước khi vốn bị kẹt.' })).toBeVisible();
      await expect(page.getByText('Bạn sẽ đăng nhập trước khi chọn hoặc tải tệp lên.')).toBeVisible();
      await expect(page.locator('input[type="file"]')).toHaveCount(0);
    });

    await test.step('Primary CTA preserves the intended destination without selecting or uploading a file', async () => {
      let ingestionRequestCount = 0;
      page.on('request', (request) => {
        if (request.url().includes('/ingestion/upload')) ingestionRequestCount += 1;
      });

      await page.getByRole('button', { name: /Nhập file CSV đơn hàng/ }).first().click();
      await expect(page).toHaveURL(/#\/auth\?returnUrl=%2Fapp%2Fimport/);
      await expect(page.getByRole('heading', { name: 'Tiếp tục phân tích tồn kho' })).toBeVisible();
      expect(ingestionRequestCount).toBe(0);
    });
  });

  test('signed-in visitors go directly to the existing Import route', async ({ page }) => {
    await page.addInitScript(() => window.localStorage.setItem('sf_auth_token', 'test-session-only'));
    await isolatePublicPage(page);
    await page.goto('/#/');

    await page.getByRole('button', { name: /Nhập file CSV đơn hàng/ }).first().click();
    await expect(page).toHaveURL(/#\/app\/import$/);
    await expect(page.getByText('Quy trình nạp và đánh giá dữ liệu')).toBeVisible();
  });

  test('mobile uses the static scene fallback while keeping the same information and CTA', async ({ page }) => {
    await isolatePublicPage(page);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/#/');

    await expect(page.getByText('Tệp CSV', { exact: true })).toBeVisible();
    await expect(page.getByText('SKU cần xem', { exact: true })).toBeVisible();
    await expect(page.locator('app-public-scene canvas')).toHaveCSS('opacity', '0');
    await expect(page.getByRole('button', { name: /Nhập file CSV đơn hàng/ }).first()).toBeVisible();
  });

  test('a 1847px-wide tall desktop keeps the public composition comfortably scaled', async ({ page }) => {
    await isolatePublicPage(page);
    await page.setViewportSize({ width: 1847, height: 2828 });
    await page.goto('/#/');

    const metrics = await page.locator('.home-hero').evaluate((hero) => ({
      heroWidth: Math.round(hero.getBoundingClientRect().width),
      heroHeight: Math.round(hero.getBoundingClientRect().height),
      documentWidth: document.documentElement.scrollWidth,
      viewportWidth: window.innerWidth,
      rootFontSize: Number.parseFloat(getComputedStyle(document.documentElement).fontSize)
    }));

    expect(metrics.heroWidth).toBeGreaterThanOrEqual(1640);
    expect(metrics.heroHeight).toBeGreaterThanOrEqual(850);
    expect(metrics.rootFontSize).toBeGreaterThanOrEqual(18);
    expect(metrics.documentWidth).toBe(metrics.viewportWidth);
    await expect(page.getByRole('button', { name: /Nhập file CSV đơn hàng/ }).first()).toBeVisible();
  });

  test('the public Home has a usable layout from phone through large desktop', async ({ page }) => {
    await isolatePublicPage(page);

    for (const viewport of responsiveViewports) {
      await test.step(`${viewport.name} (${viewport.width}×${viewport.height})`, async () => {
        await page.setViewportSize({ width: viewport.width, height: viewport.height });
        await page.goto('/#/');

        await expect(page.getByRole('heading', { name: 'Nhìn ra hàng cần xem trước, trước khi vốn bị kẹt.' })).toBeVisible();
        await expect(page.getByRole('button', { name: /Nhập file CSV đơn hàng/ }).first()).toBeVisible();

        const layout = await page.locator('.home-hero').evaluate((hero) => ({
          heroWidth: Math.round(hero.getBoundingClientRect().width),
          documentWidth: document.documentElement.scrollWidth,
          viewportWidth: window.innerWidth
        }));
        expect(layout.heroWidth).toBeGreaterThan(0);
        expect(layout.heroWidth).toBeLessThanOrEqual(viewport.width);
        expect(layout.documentWidth).toBe(layout.viewportWidth);

        const mobileMenuButton = page.getByRole('button', { name: 'Mở menu' });
        const primaryNavigation = page.getByRole('navigation', { name: 'Điều hướng chính' });
        if (viewport.usesMobileMenu) {
          await expect(mobileMenuButton).toBeVisible();
          await expect(primaryNavigation).toBeHidden();
          await mobileMenuButton.click();
          await expect(page.getByRole('navigation', { name: 'Điều hướng trên mobile' })).toBeVisible();
          await expect(page.getByRole('link', { name: 'Giải pháp' }).last()).toBeVisible();
          await mobileMenuButton.click();
          await expect(page.getByRole('navigation', { name: 'Điều hướng trên mobile' })).toBeHidden();
        } else {
          await expect(primaryNavigation).toBeVisible();
          await expect(mobileMenuButton).toBeHidden();
        }
      });
    }
  });

  test('Giải pháp and Nền tảng retain a no-overflow reading layout at each device class', async ({ page }) => {
    await isolatePublicPage(page);
    const deviceClasses = responsiveViewports.filter(({ name }) =>
      ['phone-small', 'tablet-portrait', 'laptop', 'large-desktop'].includes(name)
    );

    for (const viewport of deviceClasses) {
      for (const pageSpec of [
        { route: '/about', heading: 'Biến dữ liệu tồn kho thành thứ tự ưu tiên rõ ràng.' },
        { route: '/services', heading: 'Dữ liệu rõ ràng, bối cảnh phân tích được bảo toàn.' }
      ]) {
        await test.step(`${pageSpec.route} on ${viewport.name}`, async () => {
          await page.setViewportSize({ width: viewport.width, height: viewport.height });
          await page.goto(`/#${pageSpec.route}`);
          await expect(page.getByRole('heading', { name: pageSpec.heading })).toBeVisible();
          await expect(page.locator('app-public-footer')).toBeVisible();

          const layout = await page.locator('.internal-hero').evaluate((hero) => ({
            heroWidth: Math.round(hero.getBoundingClientRect().width),
            documentWidth: document.documentElement.scrollWidth,
            viewportWidth: window.innerWidth
          }));
          expect(layout.heroWidth).toBeGreaterThan(0);
          expect(layout.heroWidth).toBeLessThanOrEqual(viewport.width);
          expect(layout.documentWidth).toBe(layout.viewportWidth);
        });
      }
    }
  });

  test('reduced-motion preference keeps the full Home useful without starting the animated scene', async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await isolatePublicPage(page);
    await page.goto('/#/');

    await expect(page.locator('app-public-scene canvas')).toHaveCSS('opacity', '0');
    await expect(page.locator('.motion-control')).toHaveCount(0);
    await expect(page.getByRole('heading', { name: 'Nhìn ra hàng cần xem trước, trước khi vốn bị kẹt.' })).toBeVisible();
    await expect(page.getByRole('button', { name: /Nhập file CSV đơn hàng/ }).first()).toBeVisible();
  });

  test('other public pages retain their routes and share the CSV authentication gate', async ({ page }) => {
    await isolatePublicPage(page);
    for (const route of ['about', 'services', 'blog']) {
      await page.goto(`/#/${route}`);
      await expect(page.locator('app-public-footer')).toBeVisible();
    }

    await page.getByRole('button', { name: /Nhập file CSV đơn hàng|Nạp tệp CSV/ }).first().click();
    await expect(page).toHaveURL(/#\/auth\?.*returnUrl=%2Fapp%2Fimport/);
  });
});
