import { expect, test as base, type Page, type Route } from '@playwright/test';

type SupplyForgeFixtures = {
  riskPage: Page;
  riskApiProbe: RiskApiProbe;
  unavailableRiskPage: Page;
  unassessedRiskPage: Page;
  importPage: Page;
  importApiProbe: ImportApiProbe;
};

type RiskApiProbe = {
  getAssessmentListCallCount: () => number;
};

type ImportApiProbe = {
  getProcessCallCount: () => number;
  getAsyncImportCallCount: () => number;
  getJobStatusCallCount: () => number;
  getLastAsyncImportPayload: () => Record<string, unknown> | null;
};

const token = [
  'eyJhbGciOiJub25lIn0',
  Buffer.from(JSON.stringify({
    email: 'merchant-e2e@example.test',
    name: 'Merchant E2E',
    role: 'OWNER',
    workspace_id: 91,
  })).toString('base64url'),
  '',
].join('.');

const assessment = {
  assessment_id: 'assessment-noisy-critical-0001',
  sku: 'NOISY-CRIT-0001',
  product_name: 'Sản phẩm kiểm thử bán rất chậm',
  risk: { class: 'CRITICAL', priority_score: 100 },
  evidence: {
    dsls: 95,
    sales_velocity_90d: 0,
    sold_30d: 0,
    sold_90d: 0,
    zero_rate_90d: 1,
    capital_exposure_vnd: 12_000_000,
    alert_state_id: 'alert-noisy-critical-0001',
    alert_lifecycle_status: 'OPEN',
  },
  primary_signals: [
    'NO_QUALIFIED_SALES_LAST_30_DAYS',
    'LONG_TIME_SINCE_LAST_QUALIFIED_SALE',
  ],
  recommendation: 'Ưu tiên kiểm tra phương án giảm tồn kho cho SKU này.',
};

function json(route: Route, body: unknown, status = 200): Promise<void> {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  });
}

function assertSameOriginApiRequest(page: Page, route: Route): URL {
  const requestUrl = new URL(route.request().url());
  expect(requestUrl.origin).toBe(new URL(page.url()).origin);
  return requestUrl;
}

async function mockRiskApi(
  page: Page,
  options: { listUnavailable?: boolean; allDataBlocked?: boolean } = {},
): Promise<RiskApiProbe> {
  let assessmentListCallCount = 0;
  const blockedReadiness = {
    status: 'DATA_BLOCKED',
    total_considered: 500,
    eligible_count: 0,
    data_blocked_count: 500,
    eligibility_status_counts: { DATA_INCOMPLETE: 500 },
    reason_counts: { NO_VERIFIED_INVENTORY_SNAPSHOT: 500 },
  };
  const blockedSource = {
    status: 'COMPLETED',
    dataset_version: 'enterprise-inventory-e2e-v1',
    analysis_as_of: '2026-09-30',
    summary: { eligible_skus: 0, total_skus_considered: 500 },
  };
  await page.route('**/api/**', async (route) => {
    const path = assertSameOriginApiRequest(page, route).pathname;

    if (path === '/api/v1/auth/refresh') {
      await json(route, {
        access_token: token,
        user: { name: 'Merchant E2E', email: 'merchant-e2e@example.test', role: 'OWNER', workspace_id: 91 },
      });
      return;
    }
    if (path === '/api/v1/data/check') {
      await json(route, { hasData: true });
      return;
    }
    if (path === '/api/v1/risk/assessments/list') {
      assessmentListCallCount += 1;
      if (options.listUnavailable) {
        await json(route, { error: 'Nguồn dữ liệu tạm thời chưa phản hồi.' }, 503);
        return;
      }
      if (options.allDataBlocked) {
        await json(route, {
          assessments: [],
          total_count: 0,
          readiness: blockedReadiness,
          source: blockedSource,
          pagination: { has_next: false, next_cursor: null },
        });
        return;
      }
      await json(route, {
        assessments: [assessment],
        total_count: 5_000,
        pagination: { has_next: false, next_cursor: null },
      });
      return;
    }
    if (path === '/api/v1/risk/summary') {
      if (options.allDataBlocked) {
        await json(route, {
          total_skus: 0,
          critical: 0,
          high_risk: 0,
          medium_risk: 0,
          low_risk: 0,
          readiness: blockedReadiness,
          source: blockedSource,
        });
        return;
      }
      await json(route, {
        total_skus: 5_000,
        critical: 1_250,
        high_risk: 1_250,
        medium_risk: 1_250,
        low_risk: 1_250,
        source: {
          status: 'COMPLETED',
          dataset_version: 'e2e-fixture-v1',
          analysis_as_of: '2026-10-29',
          summary: { eligible_skus: 5_000, total_skus_considered: 5_000 },
        },
      });
      return;
    }
    if (path === '/api/v1/risk/quality/') {
      await json(route, {
        state: 'QUEUE_ONLY',
        metrics: {
          accuracy_visibility: 'WITHHELD_INSUFFICIENT_EVIDENCE',
          matured_eligible_skus: 0,
          opened_high_risk_alert_count: 0,
          pending_outcome_count: 5_000,
          blocked_outcome_count: 0,
          confounded_outcome_count: 0,
        },
        gates: [],
        cohorts: [],
        model_diagnostics: {
          candidate: { available: true, model_version: 'temporal-shadow-e2e-v1' },
          uncertainty: {
            state: 'WITHHELD_INSUFFICIENT_EVIDENCE',
            matured_cohorts: 0,
            minimum_publishable_cohorts: 100,
          },
        },
      });
      return;
    }
    if (path === '/api/v1/risk/health/') {
      await json(route, { alerts: {}, remediation: {}, source: { data_as_of: '2026-10-29' } });
      return;
    }
    if (path === '/api/v1/risk/assessments/assessment-noisy-critical-0001/temporal-research') {
      await json(route, {
        status: 'RECORDED',
        prediction: {
          uncertainty: {
            prediction_set: ['CRITICAL', 'HIGH_RISK'],
            status: 'REVIEW_REQUIRED',
          },
        },
        cohort: {
          decision_cutoff: '2026-10-29',
          outcome_observation_ends_at: '2026-12-28',
        },
      });
      return;
    }
    if (path === '/api/v1/risk/alerts/alert-noisy-critical-0001/passport') {
      await json(route, { passport: null });
      return;
    }

    await json(route, {});
  });

  return {
    getAssessmentListCallCount: () => assessmentListCallCount,
  };
}

async function mockImportApi(page: Page): Promise<ImportApiProbe> {
  let processCallCount = 0;
  let asyncImportCallCount = 0;
  let jobStatusCallCount = 0;
  let lastAsyncImportPayload: Record<string, unknown> | null = null;
  let rejectedUpload = false;

  const validProfile = {
    totalRows: 2,
    totalColumns: 4,
    headers: ['order_id', 'item_sku', 'quantity', 'order_date'],
    columnTypes: {
      order_id: 'string', item_sku: 'string', quantity: 'integer', order_date: 'date',
    },
    dateRange: { start: '2026-10-28', end: '2026-10-29', spanDays: 2 },
    dateColumnDetected: 'order_date',
    skuColumnDetected: 'item_sku',
    uniqueSkuCount: 2,
    missingValues: {},
    previewRows: [['ORD-E2E-001', 'NOISY-CRIT-0001', '1', '2026-10-28']],
    validation: {
      status: 'VALIDATED',
      encoding: 'utf-8',
      delimiter: ',',
      headers: ['order_id', 'item_sku', 'quantity', 'order_date'],
      errors: [],
      warnings: [],
      corruptedRows: [],
      emptyRowsCount: 0,
      totalRows: 2,
      validRowsCount: 2,
    },
  };

  const rejectedProfile = {
    ...validProfile,
    validation: {
      ...validProfile.validation,
      status: 'REJECT',
      errors: ['Không tìm thấy dòng dữ liệu hợp lệ sau phần tiêu đề.'],
      validRowsCount: 0,
    },
  };

  const vietnameseProfile = {
    ...validProfile,
    totalColumns: 5,
    headers: ['Mã hàng', 'Ngày bán', 'SL bán', 'Tên hàng', 'Giá bán'],
    columnTypes: {
      'Mã hàng': 'string', 'Ngày bán': 'date', 'SL bán': 'integer', 'Tên hàng': 'string', 'Giá bán': 'decimal',
    },
    dateColumnDetected: 'Ngày bán',
    skuColumnDetected: 'Mã hàng',
    previewRows: [['AO-E2E-001', '14/05/2026', '2', 'Áo thun kiểm thử', '199000']],
    validation: {
      ...validProfile.validation,
      headers: ['Mã hàng', 'Ngày bán', 'SL bán', 'Tên hàng', 'Giá bán'],
    },
  };

  const ambiguousProfile = {
    ...vietnameseProfile,
    totalColumns: 4,
    headers: ['Mã hàng', 'Mã sản phẩm', 'Ngày bán', 'SL bán'],
    previewRows: [['AO-E2E-001', 'MODEL-E2E-001', '14/05/2026', '2']],
    validation: {
      ...validProfile.validation,
      headers: ['Mã hàng', 'Mã sản phẩm', 'Ngày bán', 'SL bán'],
    },
  };

  const unknownHeadersProfile = {
    ...validProfile,
    totalColumns: 4,
    headers: ['article_key', 'event_marker', 'units_moved', 'order_reference'],
    columnTypes: {
      article_key: 'string', event_marker: 'date', units_moved: 'integer', order_reference: 'string',
    },
    dateColumnDetected: null,
    skuColumnDetected: null,
    previewRows: [['AO-E2E-001', '2026-10-28', '2', 'ORD-E2E-001']],
    validation: {
      ...validProfile.validation,
      headers: ['article_key', 'event_marker', 'units_moved', 'order_reference'],
    },
  };

  // This mirrors the merchant fixture that has transactional rows and a
  // `stock_on_hand` column, but no verified inventory-snapshot contract.
  // It is deliberately importable: the mapping UI must clearly distinguish
  // "can ingest sales" from "can issue a risk decision".
  const enterpriseInventoryProfile = {
    ...validProfile,
    totalRows: 4_200,
    totalColumns: 11,
    headers: [
      'order_id', 'order_date', 'sku', 'product_name', 'category',
      'quantity', 'unit_price', 'total_amount', 'cost_price',
      'stock_on_hand', 'order_status',
    ],
    columnTypes: {
      order_id: 'string', order_date: 'date', sku: 'string', product_name: 'string', category: 'string',
      quantity: 'integer', unit_price: 'decimal', total_amount: 'decimal', cost_price: 'decimal',
      stock_on_hand: 'integer', order_status: 'string',
    },
    dateRange: { start: '2026-02-07', end: '2026-09-30', spanDays: 236 },
    dateColumnDetected: 'order_date',
    skuColumnDetected: 'sku',
    uniqueSkuCount: 500,
    previewRows: [[
      'ORD-2026-101340', '2026-02-07', 'SAFE-007', 'Sản phẩm Tồn Kho An Toàn 7', 'Mẹ & Bé',
      '2', '69550', '139100', '53500', '32', 'COMPLETED',
    ]],
    validation: {
      ...validProfile.validation,
      headers: [
        'order_id', 'order_date', 'sku', 'product_name', 'category',
        'quantity', 'unit_price', 'total_amount', 'cost_price',
        'stock_on_hand', 'order_status',
      ],
      totalRows: 4_200,
      validRowsCount: 4_200,
    },
  };
  let activeProfile: Record<string, any> = validProfile;

  await page.route('**/api/**', async (route) => {
    const path = assertSameOriginApiRequest(page, route).pathname;

    if (path === '/api/v1/auth/refresh') {
      await json(route, {
        access_token: token,
        user: { name: 'Merchant E2E', email: 'merchant-e2e@example.test', role: 'OWNER', workspace_id: 91 },
      });
      return;
    }
    if (path === '/api/v1/data/check') {
      // Import tests model a merchant that already has a published dataset.
      // This is required to exercise the incremental-return route through the
      // real dashboard availability guard.
      await json(route, { hasData: true });
      return;
    }
    if (path === '/api/v1/ingestion/upload') {
      const uploadedBody = route.request().postData() || '';
      if (uploadedBody.includes('sales-rejected-e2e.csv')) {
        rejectedUpload = true;
        await json(route, {
          sessionId: 'e2e-upload-session',
          error: 'Tệp CSV không đạt yêu cầu kiểm tra.',
          profile: rejectedProfile,
        }, 422);
        return;
      }
      rejectedUpload = false;
      activeProfile = uploadedBody.includes('sales-vietnamese-e2e.csv')
        ? vietnameseProfile
        : uploadedBody.includes('sales-ambiguous-e2e.csv')
          ? ambiguousProfile
          : uploadedBody.includes('sales-unknown-columns-e2e.csv')
            ? unknownHeadersProfile
            : uploadedBody.includes('enterprise-inventory-e2e.csv')
              ? enterpriseInventoryProfile
            : validProfile;
      await json(route, {
        sessionId: 'e2e-upload-session',
        status: 'VALIDATED',
        file: {
          originalFilename: 'sales-e2e.csv',
          fileSizeBytes: 118,
          fileSizeHuman: '118 B',
        },
        profile: activeProfile,
      });
      return;
    }
    if (path === '/api/v2/ingestion/process-async') {
      asyncImportCallCount += 1;
      try {
        lastAsyncImportPayload = route.request().postDataJSON() as Record<string, unknown>;
      } catch {
        lastAsyncImportPayload = null;
      }
      await json(route, {
        jobId: 'e2e-background-job',
        sessionId: 'e2e-upload-session',
        status: 'PENDING',
        message: 'Dữ liệu đang được xử lý nền. Báo cáo hiện tại vẫn giữ nguyên.',
      }, 202);
      return;
    }
    if (path === '/api/v2/jobs/e2e-background-job/status') {
      jobStatusCallCount += 1;
      const completed = jobStatusCallCount >= 2;
      await json(route, {
        jobId: 'e2e-background-job',
        status: completed ? 'COMPLETED' : 'PENDING',
        currentStage: completed ? 'COMPLETED' : 'VALIDATING',
        progressPct: completed ? 100 : 25,
        resultSummary: completed ? { session_id: 'e2e-upload-session' } : {},
      });
      return;
    }
    if (path === '/api/v1/ingestion/sessions/e2e-upload-session') {
      await json(route, {
        status: rejectedUpload ? 'REJECTED' : 'PROFILED',
        errorMessage: rejectedUpload ? 'Tệp CSV không đạt yêu cầu kiểm tra.' : '',
        profile: rejectedUpload ? rejectedProfile : activeProfile,
      });
      return;
    }
    if (path === '/api/v1/ingestion/sessions/e2e-upload-session/profile') {
      await json(route, {
        profile: activeProfile,
      });
      return;
    }
    if (path === '/api/v1/import/process') {
      processCallCount += 1;
      await json(route, {
        status: 'SUCCESS',
        import_type: 'INITIAL',
        rows_received: 2,
        new_rows: 2,
        duplicate_rows: 0,
        rows_rejected: 0,
        products_count: 2,
        orders_count: 2,
        order_items_count: 2,
        readiness: { status: 'READY', readinessScore: 100, checksPassed: ['headers', 'sku', 'date'] },
      });
      return;
    }
    if (path === '/api/v1/ingestion/sessions/e2e-upload-session/profile/detail') {
      await json(route, {
        ...(rejectedUpload ? rejectedProfile : activeProfile),
        import_type: rejectedUpload ? 'INCREMENTAL' : 'INITIAL',
        rows_received: rejectedUpload ? 0 : 2,
        new_rows: rejectedUpload ? 0 : 2,
        duplicate_rows: 0,
        rows_rejected: rejectedUpload ? 2 : 0,
        products_count: rejectedUpload ? 0 : 2,
        orders_count: rejectedUpload ? 0 : 2,
        order_items_count: rejectedUpload ? 0 : 2,
        readiness: rejectedUpload
          ? { status: 'NEEDS_CLEANING', readinessScore: 0, checksPassed: [] }
          : { status: 'READY', readinessScore: 100, checksPassed: ['headers', 'sku', 'date'] },
      });
      return;
    }
    if (path === '/api/v1/ingestion/sessions/e2e-upload-session/sku-profiles') {
      await json(route, { items: [], total: 0, totalPages: 1 });
      return;
    }

    await json(route, {});
  });

  return {
    getProcessCallCount: () => processCallCount,
    getAsyncImportCallCount: () => asyncImportCallCount,
    getJobStatusCallCount: () => jobStatusCallCount,
    getLastAsyncImportPayload: () => lastAsyncImportPayload,
  };
}

export const test = base.extend<SupplyForgeFixtures>({
  riskApiProbe: async ({ page }, use) => {
    await use(await mockRiskApi(page));
  },
  riskPage: async ({ page, riskApiProbe }, use) => {
    await page.goto('/#/app/risk');
    await expect(page.getByRole('heading', { name: 'SKU bán chậm cần xử lý' })).toBeVisible();
    await use(page);
  },
  unavailableRiskPage: async ({ page }, use) => {
    await mockRiskApi(page, { listUnavailable: true });
    await page.goto('/#/app/risk');
    await expect(page.getByRole('alert')).toBeVisible();
    await use(page);
  },
  unassessedRiskPage: async ({ page }, use) => {
    await mockRiskApi(page, { allDataBlocked: true });
    await page.goto('/#/app/risk');
    await expect(page.getByRole('heading', { name: 'Chưa có dữ liệu đánh giá rủi ro' })).toBeVisible();
    await use(page);
  },
  importApiProbe: async ({ page }, use) => {
    await use(await mockImportApi(page));
  },
  importPage: async ({ page, importApiProbe }, use) => {
    await page.goto('/#/app/import');
    await expect(page.getByRole('heading', { name: 'Nạp dữ liệu bán hàng & kho hàng' })).toBeVisible();
    await use(page);
  },
});

export { expect };
