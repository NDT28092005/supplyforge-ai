import { Injectable } from '@angular/core';
import { HttpClient, HttpHeaders, HttpParams } from '@angular/common/http';
import { Observable, tap } from 'rxjs';
import { environment } from '../environments/environment';
import { AuthService } from './auth.service';
import { WorkspaceViewCacheService } from './core/state/workspace-view-cache.service';

export interface IngestionSessionPage {
  items: any[];
  pagination: {
    page: number;
    pageSize: number;
    totalItems: number;
    totalPages: number;
    hasNext: boolean;
    hasPrevious: boolean;
  };
}

@Injectable({
  providedIn: 'root'
})
export class ApiService {
  // A runtime URL remains available for explicit integrations, but the
  // deliberate empty string is meaningful: it makes all API traffic relative
  // to the UI origin and lets Nginx route it to the matching backend stack.
  private apiUrl = (() => {
    const runtimeUrl = typeof window !== 'undefined'
      ? (window as any).__SUPPLYFORGE_API_URL__
      : undefined;
    const configuredUrl = typeof runtimeUrl === 'string' ? runtimeUrl : environment.apiUrl;
    return configuredUrl.replace(/\/+$/, '');
  })();

  constructor(
    private http: HttpClient,
    private authService: AuthService,
    private viewCache: WorkspaceViewCacheService,
  ) {}

  getCurrentWorkspaceId(): number {
    return this.authService.getWorkspaceId();
  }

  setApiUrl(url: string): void {
    if (url) {
      this.apiUrl = url;
    }
  }

  getApiUrl(): string {
    return this.apiUrl;
  }

  private cachedView<T>(viewKey: string, loader: () => Observable<T>, ttlMs = 5 * 60_000): Observable<T> {
    return this.viewCache.getOrLoad(this.getCurrentWorkspaceId(), viewKey, loader, ttlMs);
  }

  private cacheKey(prefix: string, params: Record<string, unknown> = {}): string {
    const entries = Object.keys(params).sort().map(key => [key, params[key]]);
    return `${prefix}:${JSON.stringify(entries)}`;
  }

  private invalidateDecisionViews(): void {
    this.viewCache.invalidatePrefix(this.getCurrentWorkspaceId(), 'decisions:');
  }

  private invalidateCapitalViews(): void {
    this.viewCache.invalidatePrefix(this.getCurrentWorkspaceId(), 'capital:');
  }

  ping(): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ping`);
  }

  checkData(): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/data/check`);
  }

  // ── Content REST API Methods ──────────────────────────────────────
  getAboutUs(): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/about_us`);
  }

  getServices(): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/services`);
  }

  getBlogPosts(): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/blog`);
  }

  getBlogDetail(slug: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/blog/${slug}`);
  }

  syncProducts(file: File, userId = 'user_default_001'): Observable<any> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('userId', userId);
    return this.http.post(`${this.apiUrl}/api/v1/sync/products`, formData);
  }

  syncOrders(file: File, userId = 'user_default_001'): Observable<any> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('userId', userId);
    return this.http.post(`${this.apiUrl}/api/v1/sync/orders`, formData);
  }

  analyzeFile(file: File): Observable<any> {
    const formData = new FormData();
    formData.append('file', file);
    return this.http.post(`${this.apiUrl}/api/v1/import/analyze`, formData);
  }

  // ── Module 01 Data Ingestion ─────────────────────────────────────
  uploadCsvV2(
    file: File,
    workspaceId: number = this.getCurrentWorkspaceId(),
    sessionType: string = 'INITIAL',
    idempotencyKey = ''
  ): Observable<any> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('workspaceId', workspaceId.toString());
    formData.append('sessionType', sessionType);
    if (idempotencyKey) {
      formData.append('idempotencyKey', idempotencyKey);
    }
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/upload`, formData);
  }

  initiateMultipartUpload(
    file: File,
    sessionType: 'INITIAL' | 'INCREMENTAL',
    idempotencyKey: string,
  ): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v2/jobs/upload/initiate`, {
      filename: file.name,
      sizeBytes: file.size,
      contentType: file.type || 'text/csv',
      sessionType,
      idempotencyKey,
    }, {
      headers: new HttpHeaders({ 'Idempotency-Key': idempotencyKey }),
    });
  }

  completeMultipartUpload(sessionId: string, uploadId: string, parts: Array<{ partNumber: number; eTag: string }>): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v2/jobs/${sessionId}/upload/complete`, {
      uploadId,
      parts,
    });
  }

  uploadFile(file: File, workspaceId: string): Observable<any> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('workspaceId', workspaceId);
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/upload`, formData);
  }

  getIngestionSession(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}`);
  }

  cancelIngestionSession(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v2/ingestion/sessions/${sessionId}/cancel`, {});
  }

  listIngestionSessions(page: number = 1, pageSize: number = 20, status?: string): Observable<IngestionSessionPage> {
    let params = new HttpParams()
      .set('page', page.toString())
      .set('pageSize', Math.min(100, Math.max(1, pageSize)).toString());
    if (status) {
      params = params.set('status', status);
    }
    return this.http.get<IngestionSessionPage>(`${this.apiUrl}/api/v2/ingestion/sessions`, { params });
  }

  getIngestionSessions(page: number = 1, pageSize: number = 20, status?: string): Observable<IngestionSessionPage> {
    return this.listIngestionSessions(page, pageSize, status);
  }

  // ── Module 01 Task 02 Dataset Profiling ─────────────────────────────
  triggerDatasetProfiling(sessionId: string, columnMapping: any = {}): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/profile`, { columnMapping });
  }

  getDatasetProfile(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/profile/detail`);
  }

  getSkuProfiles(sessionId: string, page: number = 1, search: string = '', pageSize: number = 20): Observable<any> {
    let params = new HttpParams()
      .set('page', page.toString())
      .set('pageSize', Math.min(100, Math.max(10, pageSize)).toString());
    if (search) params = params.set('search', search);
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/sku-profiles`, { params });
  }

  processFile(file: File | null, mappingRule: any, userId = 'user_default_001', sessionType = 'INITIAL', forceReset = false, sessionId = ''): Observable<any> {
    const formData = new FormData();
    if (file) {
      formData.append('file', file);
    }
    formData.append('mappingRule', JSON.stringify(mappingRule));
    formData.append('userId', userId);
    formData.append('sessionType', sessionType);
    if (sessionId) {
      formData.append('sessionId', sessionId);
    }
    if (forceReset) {
      formData.append('forceReset', 'true');
    }
    return this.http.post(`${this.apiUrl}/api/v1/import/process`, formData);
  }

  enqueueConfirmedImport(sessionId: string, mappingRule: Record<string, string>, sessionType: 'INITIAL' | 'INCREMENTAL'): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v2/ingestion/process-async`, {
      sessionId,
      mappingRule,
      sessionType,
    });
  }

  clearData(userId = 'user_default_001'): Observable<any> {
    return this.http.delete(`${this.apiUrl}/api/v1/import/clear?userId=${userId}`);
  }

  refreshDashboard(workspaceId: number, userId = 'user_default_001'): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/workspaces/${workspaceId}/dead-stock/refresh?userId=${userId}`, {});
  }

  getDashboard(workspaceId: number = this.getCurrentWorkspaceId(), userId = 'user_default_001'): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/workspaces/${workspaceId}/dead-stock?userId=${userId}`);
  }

  getAging(workspaceId: number, userId = 'user_default_001'): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/workspaces/${workspaceId}/aging?userId=${userId}`);
  }

  getPortfolioCommand(workspaceId: number, userId = 'user_default_001'): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/workspaces/${workspaceId}/portfolio/command?userId=${userId}`);
  }

  getFinancialAnalysis(workspaceId: number, userId = 'user_default_001', discount = 0.35, accounting = 'FIFO', skuId?: string, skuName?: string): Observable<any> {
    let params = new HttpParams()
      .set('userId', userId)
      .set('discount', discount.toString())
      .set('accounting', accounting);
    if (skuId) params = params.set('skuId', skuId);
    if (skuName) params = params.set('skuName', skuName);

    return this.http.get(`${this.apiUrl}/api/v1/workspaces/${workspaceId}/portfolio/financial-analysis`, { params });
  }

  getSkuXai(workspaceId: number, skuId: string, userId = 'user_default_001'): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/workspaces/${workspaceId}/sku/${skuId}/xai?userId=${userId}`);
  }

  getCandidates(workspaceId: number, userId = 'user_default_001'): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/workspaces/${workspaceId}/sku-merge/candidates?userId=${userId}`);
  }

  mergeProducts(workspaceId: number, parentId: string, childId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/workspaces/${workspaceId}/sku-merge/merge`, {
      parentSkuId: parentId,
      childSkuId: childId
    });
  }

  getNotifications(workspaceId: number = 1, unreadOnly: boolean = false): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/notifications/?workspace_id=${workspaceId}&unread_only=${unreadOnly}`);
  }

  markNotificationRead(id?: number, markAll: boolean = false, workspaceId: number = 1): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/notifications/mark-read/`, {
      id,
      mark_all: markAll,
      workspace_id: workspaceId
    });
  }

  undoMerge(workspaceId: number, parentId: string, childId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/workspaces/${workspaceId}/sku-merge/undo`, {
      parentSkuId: parentId,
      childSkuId: childId
    });
  }

  ignorePair(workspaceId: number, skuAId: string, skuBId: string, userId = 'user_default_001'): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/workspaces/${workspaceId}/sku-merge/ignore`, {
      skuAId,
      skuBId,
      userId
    });
  }

  enqueueUploadJob(file: File, workspaceId: number = 1, sessionType: 'INITIAL' | 'INCREMENTAL' = 'INITIAL'): Observable<any> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('workspaceId', workspaceId.toString());
    formData.append('sessionType', sessionType);
    return this.http.post(`${this.apiUrl}/api/v2/jobs/upload`, formData);
  }

  getJobsList(workspaceId: number = this.getCurrentWorkspaceId()): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v2/jobs/?workspaceId=${workspaceId}`);
  }

  getExecutiveDashboardSummaryCached(workspaceId: number = this.getCurrentWorkspaceId()): Observable<any> {
    return this.viewCache.getOrLoad(workspaceId, 'executive:summary', () =>
      this.http.get(`${this.apiUrl}/api/v2/query/dashboard-summary?workspaceId=${workspaceId}`),
    );
  }

  getJobStatus(jobId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v2/jobs/${encodeURIComponent(jobId)}/status`);
  }

  refreshExecutiveDashboardCache(): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v2/query/cache-refresh`, {});
  }

  completeGooglePhone(tempUserId: string, phone: string, picture = ''): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/auth/google/complete-phone`, {
      tempUserId,
      phone,
      picture
    });
  }

  loginUser(email: string, password: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/auth/login`, {
      email,
      password
    });
  }

  registerUser(email: string, password: string, shopName: string, phone = ''): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/auth/register`, {
      email,
      password,
      shopName,
      phone
    });
  }

  verifyEmail(email: string, code: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/auth/verify-email`, {
      email,
      code
    });
  }

  resendVerification(email: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/auth/resend-verification`, {
      email
    });
  }

  forgotPassword(email: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/auth/forgot-password`, {
      email
    });
  }

  resetPassword(email: string, code: string, newPassword: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/auth/reset-password`, {
      email,
      code,
      new_password: newPassword
    });
  }

  refreshToken(): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/auth/refresh`, {});
  }

  logoutUser(): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/auth/logout`, {});
  }


  // ── Module 01 Task 03 Column Mapping API ─────────────────────────────
  triggerColumnMapping(sessionId: string, userOverrides?: Record<string, string>): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/map-columns`, {
      userOverrides: userOverrides || {}
    });
  }

  submitMappingOverride(sessionId: string, sourceColumn: string, canonicalField: string | null): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/mapping-override`, {
      sourceColumn,
      canonicalField
    });
  }

  // ── Module 01 Task 04 Canonical Schema Validation API ─────────────
  validateCanonicalSchema(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/validate-schema`, {});
  }

  getSchemaValidationReport(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/schema-validation`);
  }

  // ── Module 01 DAT-05 Data Quality Validation API ───────────────
  validateDataQuality(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/quality-validation`, {});
  }

  getSkuQualityProfiles(sessionId: string, page: number = 1, pageSize: number = 5): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/sku-quality-profiles?page=${page}&pageSize=${pageSize}`);
  }

  // ── Module 01 DAT-06 SKU Normalization API ───────────────────────
  normalizeSkus(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/normalize-skus`, {});
  }

  getSkuCandidates(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/sku-candidates`);
  }

  mergeSkuPair(sessionId: string, canonicalSkuId: string, childSkuId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/sku-merge`, {
      canonicalSkuId,
      childSkuId
    });
  }

  undoSkuMerge(sessionId: string, canonicalSkuId: string, childSkuId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/sku-undo-merge`, {
      canonicalSkuId,
      childSkuId
    });
  }

  getSkuMasterCatalog(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/sku-master`);
  }

  // ── Module 01 DAT-07 Incremental Upload & Dataset Merge API ───────
  executeIncrementalMerge(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/incremental-merge`, {});
  }

  getMergeReport(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/merge-report`);
  }

  getDatasetVersions(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/dataset-versions`);
  }

  // ── Module 01 DAT-08 Data Freshness Tracking API ──────────────────
  trackDataFreshness(sessionId: string, customThresholds?: any): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/freshness-tracking`, {
      customThresholds: customThresholds || null
    });
  }

  getFreshnessStatus(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/freshness-status`);
  }

  getSkuFreshnessReport(sessionId: string, page: number = 1, pageSize: number = 5): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/sku-freshness?page=${page}&pageSize=${pageSize}`);
  }

  // ── Module 01 DAT-09 Ingestion History & Audit Trail API ─────────
  recordIngestionHistory(sessionId: string, payload: any): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/record-history`, payload);
  }

  getIngestionHistoryDetail(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/history`);
  }

  getAllIngestionHistory(): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/history-list`);
  }

  // ── Module 01 DAT-10 Data Quality Report UI & Readiness Guard API ──
  generateConsolidatedQualityReport(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/generate-quality-report`, {});
  }

  getConsolidatedQualityDashboard(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/quality-dashboard`);
  }

  getAffectedRecordsSample(sessionId: string, issueId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/affected-records?issueId=${issueId}`);
  }

  // ── Module 01 DAT-11 Data Readiness Gate & Downstream Guard API ──
  evaluateDataReadinessGate(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/evaluate-readiness`, {});
  }

  getDataReadinessGateStatus(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/ingestion/sessions/${sessionId}/readiness-gate-status`);
  }

  // ── Module 02 Analytics M2-01 Slow-Moving Risk Feature Engineering API ──
  computeSlowMovingFeatures(sessionId: string, decisionDate?: string): Observable<any> {
    const payload = decisionDate ? { decisionDate } : {};
    return this.http.post(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/compute-features`, payload);
  }

  getSlowMovingFeatures(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/features`);
  }

  getFeatureQualityReport(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/feature-quality`);
  }

  // ── Module 02 Analytics M2-02 Demand Pattern Classification API ──
  classifyDemandPatterns(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/classify-demand-patterns`, {});
  }

  getDemandPatterns(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/demand-patterns`);
  }

  getDemandPatternSummary(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/demand-pattern-summary`);
  }

  // ── Module 02 Analytics M2-03 Slow-Moving Risk Feature Assembly API ──
  assembleRiskFeatures(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/assemble-risk-features`, {});
  }

  getRiskFeatures(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/risk-features`);
  }

  getRiskFeatureRegistry(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/feature-registry`);
  }

  // ── Module 02 Analytics M2-04 Slow-Moving Risk Feature Engineering API ──
  buildRiskFeatureMatrix(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/build-risk-feature-matrix`, {});
  }

  getRiskFeatureMatrix(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/risk-feature-matrix`);
  }

  getFeatureDictionary(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/feature-dictionary`);
  }

  getFeatureCorrelation(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/feature-correlation`);
  }

  // ── Module 02 Analytics M2-05 Slow-Moving Risk Feature Scoring API ──
  computeRiskScores(sessionId: string, customThresholds?: any): Observable<any> {
    const payload = customThresholds ? { customThresholds } : {};
    return this.http.post(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/compute-risk-scores`, payload);
  }

  getRiskScores(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/risk-scores`);
  }

  getRiskScoringConfig(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/risk-scoring-config`);
  }

  // ── Module 02 Analytics M2-06 Slow-Moving Risk Classification API ──
  classifySlowMovingRisk(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/classify-slow-moving-risk`, {});
  }

  getRiskClassifications(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/risk-classifications`);
  }

  getRiskClassificationSummary(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/risk-classification-summary`);
  }

  // ── Module 02 Analytics M2-07 Slow-Moving Risk Ranking & Prioritization API ──
  prioritizeSlowMovingRisk(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/prioritize-slow-moving-risk`, {});
  }

  getRiskPrioritizedQueue(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/risk-prioritized-queue`);
  }

  getRiskPrioritizationSummary(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/risk-prioritization-summary`);
  }

  // ── Module 02 Analytics M2-08 Feature Validation & Readiness Gate API ──
  validateFeatureMatrix(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/validate-feature-matrix`, {});
  }

  getFeatureReadinessCertificate(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/feature-readiness-certificate`);
  }

  getFrozenFeatureMatrix(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/frozen-feature-matrix`);
  }

  // ── Module 02 Analytics M2-09 Feature Snapshot & Downstream Handoff API ──
  createFeatureSnapshot(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/create-feature-snapshot`, {});
  }

  getFeatureSnapshotMetadata(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/feature-snapshot-metadata`);
  }

  getRiskModelContract(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/risk-model-contract`);
  }

  // ── Module 02 Analytics M2-10 Risk Dashboard UI & Module 02 Acceptance API ──
  runModule02Acceptance(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/run-module02-acceptance`, {});
  }

  getRiskSummary(sessionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/risk-summary`);
  }

  getRiskProducts(sessionId: string, params: any = {}): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/risk-products`, { params });
  }

  getRiskProductDetail(sessionId: string, sku: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/analytics/sessions/${sessionId}/risk-products/${sku}`);
  }

  // ── Module 03 Analytics M3-07 & M3-08 APIs ──
  getM3RiskSummary(sessionId?: string): Observable<any> {
    const params = sessionId ? { session_id: sessionId } : {};
    return this.cachedView(this.cacheKey('risk-summary', params), () =>
      this.http.get(`${this.apiUrl}/api/v1/risk/summary`, { params }),
    );
  }

  getM3RiskAssessments(params: any = {}): Observable<any> {
    return this.cachedView(this.cacheKey('risk-assessments', params), () =>
      this.http.get(`${this.apiUrl}/api/v1/risk/assessments/list`, { params }),
    );
  }

  getSlowMovingQuality(source: string = 'CSV'): Observable<any> {
    return this.cachedView(this.cacheKey('risk-quality', { source }), () =>
      this.http.get(`${this.apiUrl}/api/v1/risk/quality/`, { params: { source } }),
    );
  }

  getSlowMovingAlertHealth(source: string = 'CSV'): Observable<any> {
    return this.cachedView(this.cacheKey('risk-health', { source }), () =>
      this.http.get(`${this.apiUrl}/api/v1/risk/health/`, { params: { source } }),
    );
  }

  getSlowMovingAlertPassport(alertId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/risk/alerts/${alertId}/passport`);
  }

  listSlowMovingCatalogContexts(params: any = {}): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/risk/catalog-contexts/`, { params });
  }

  createSlowMovingCatalogContext(payload: any): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/risk/catalog-contexts/`, payload);
  }

  listSlowMovingRemediations(params: any = {}): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/risk/remediations/`, { params });
  }

  recordSlowMovingDisposition(payload: {
    source?: string; canonical_sku: string; event_type: string;
    occurred_at: string; evidence_reference?: string;
  }): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/risk/dispositions`, payload);
  }

  getM3RiskAssessmentDetail(id: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/risk/assessments/${id}`);
  }

  getTemporalResearchEvidence(assessmentId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/risk/assessments/${assessmentId}/temporal-research`);
  }

  getM3SkuRisk(skuId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/risk/skus/${skuId}`);
  }

  updateSlowMovingAlert(
    alertId: string,
    action: 'ACKNOWLEDGE' | 'SNOOZE' | 'RESOLVE' | 'REOPEN' | 'ASSIGN',
    note = '',
    days?: number,
    feedbackReason?: string,
    ownerLabel?: string,
  ): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/risk/alerts/${alertId}/state`, {
      action, note, ...(days ? { days } : {}),
      ...(feedbackReason ? { feedback_reason: feedbackReason } : {}),
      ...(ownerLabel ? { owner_label: ownerLabel } : {}),
    });
  }

  runM3RiskAssessmentAssembly(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/risk/assessments`, { session_id: sessionId });
  }

  runM3RiskMonitoring(sessionId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/risk/monitoring/run`, { session_id: sessionId });
  }

  getM3MonitoringRuns(sessionId?: string): Observable<any> {
    const params = sessionId ? { session_id: sessionId } : {};
    return this.http.get(`${this.apiUrl}/api/v1/risk/monitoring`, { params });
  }

  getM3MonitoringRunDetail(runId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/risk/monitoring/${runId}`);
  }

  getM3ActiveMonitoringAlerts(sessionId?: string): Observable<any> {
    const params = sessionId ? { session_id: sessionId } : {};
    return this.http.get(`${this.apiUrl}/api/v1/risk/monitoring/alerts`, { params });
  }

  // ── Module 04 Explainability APIs (M4-08 & M4-09) ──
  getSkuExplanation(skuId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/explanations/${skuId}`);
  }

  getSkuExplanationHistory(skuId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/explanations/${skuId}/history`);
  }

  getBatchExplanations(skus: string[]): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/explanations/batch`, { skus });
  }

  getGlobalExplanation(): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/explanations/global`);
  }

  listExplanations(params: any = {}): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/explanations`, { params });
  }

  // ── Module 05 Capital Exposure & Aging APIs (M5-09 & M5-10) ──
  createCapitalExposureAnalysis(payload: any = {}): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/capital-exposure/analyses`, payload).pipe(
      tap(() => this.invalidateCapitalViews()),
    );
  }

  getLatestCapitalExposureAnalysis(): Observable<any> {
    return this.cachedView('capital:latest', () =>
      this.http.get(`${this.apiUrl}/api/capital-exposure/analyses/latest`),
    );
  }

  getCapitalExposureAnalysis(analysisId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/capital-exposure/analyses/${analysisId}`);
  }

  getCapitalExposureSummary(analysisId: string): Observable<any> {
    return this.cachedView(`capital:summary:${analysisId}`, () =>
      this.http.get(`${this.apiUrl}/api/capital-exposure/analyses/${analysisId}/summary`),
    );
  }

  listCapitalExposureItems(analysisId: string, params: any = {}): Observable<any> {
    return this.cachedView(this.cacheKey(`capital:items:${analysisId}`, params), () =>
      this.http.get(`${this.apiUrl}/api/capital-exposure/analyses/${analysisId}/items`, { params }),
    );
  }

  getCapitalExposureSkuDetail(analysisId: string, skuId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/capital-exposure/analyses/${analysisId}/items/${skuId}`);
  }

  getCapitalExposureAgingDistribution(analysisId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/capital-exposure/analyses/${analysisId}/aging`);
  }

  getCapitalExposureRiskDistribution(analysisId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/capital-exposure/analyses/${analysisId}/risk-distribution`);
  }

  // ── Module 06 Decision Support & Capital Recovery APIs (M6-10 & M6-11) ──
  listDecisions(filters: any = {}): Observable<any> {
    let params = new HttpParams();
    Object.keys(filters).forEach(key => {
      if (filters[key] !== null && filters[key] !== undefined && filters[key] !== '' && filters[key] !== 'ALL') {
        params = params.set(key, filters[key]);
      }
    });
    return this.cachedView(this.cacheKey('decisions:list', filters), () =>
      this.http.get(`${this.apiUrl}/api/v1/decisions/`, { params }),
    );
  }

  getDecisionSummary(): Observable<any> {
    return this.cachedView('decisions:summary', () => this.http.get(`${this.apiUrl}/api/v1/decisions/summary/`));
  }

  getDecisionDataStatus(): Observable<any> {
    return this.cachedView('decisions:data-status', () => this.http.get(`${this.apiUrl}/api/v1/decisions/data-status/`));
  }

  getDecisionLearningReport(days: number = 7): Observable<any> {
    return this.cachedView(`decisions:learning:${days}`, () => this.http.get(`${this.apiUrl}/api/v1/decisions/learning-report/`, {
      params: new HttpParams().set('days', String(days)),
    }));
  }

  refreshDecisionRecommendations(): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/decisions/refresh/`, {}).pipe(
      tap(() => this.invalidateDecisionViews()),
    );
  }

  getDecisionPortfolioQueue(): Observable<any> {
    return this.cachedView('decisions:portfolio-queue', () => this.http.get(`${this.apiUrl}/api/v1/decisions/portfolio-queue/`));
  }

  buildDecisionPortfolioQueue(constraints: any): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/decisions/portfolio-queue/`, { constraints }).pipe(
      tap(() => this.invalidateDecisionViews()),
    );
  }

  getWeeklyActionPlan(): Observable<any> {
    return this.cachedView('decisions:weekly-action-plan', () => this.http.get(`${this.apiUrl}/api/v1/decisions/weekly-action-plan/`));
  }

  createWeeklyActionPlan(payload: any): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/decisions/weekly-action-plan/`, payload).pipe(
      tap(() => this.invalidateDecisionViews()),
    );
  }

  getDecisionDetail(decisionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/decisions/${decisionId}/`);
  }

  getDecisionRevalidation(decisionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/decisions/${decisionId}/revalidation/`);
  }

  approveDecisionRevalidation(decisionId: string, note: string = ''): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/decisions/${decisionId}/revalidation/`, { note }).pipe(
      tap(() => this.invalidateDecisionViews()),
    );
  }

  updateDecisionStatus(
    decisionId: string, status: string, actor: string = 'merchant', notes: string = '',
    feedback?: { reason: string; note?: string },
  ): Observable<any> {
    return this.http.patch(`${this.apiUrl}/api/v1/decisions/${decisionId}/status/`, {
      status, actor, notes,
      feedback_reason: feedback?.reason || '',
      feedback_note: feedback?.note || '',
    }).pipe(tap(() => this.invalidateDecisionViews()));
  }

  getDecisionHistory(decisionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/decisions/${decisionId}/history/`);
  }

  getDecisionExplanation(decisionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/decisions/${decisionId}/explanation/`);
  }

  persistDecision(
    recommendation: any,
    assessmentRunId: string,
    explanation: any = null,
    datasetVersion: string = 'v1.0',
  ): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/decisions/`, {
      recommendation,
      explanation,
      dataset_version: datasetVersion,
      assessment_run_id: assessmentRunId,
    }).pipe(tap(() => this.invalidateDecisionViews()));
  }

  simulateDecision(payload: any): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/decisions/simulate/`, payload);
  }

  // ── Module 06 ACT-001 & ACT-002 Action Plan & Status Management APIs ──
  getActionPlans(filters: { sku?: string; status?: string; owner?: string; q?: string; overdue?: boolean; page?: number; page_size?: number } = {}): Observable<any> {
    let params = new HttpParams();
    if (filters.sku) params = params.set('sku', filters.sku);
    if (filters.status && filters.status !== 'ALL') params = params.set('status', filters.status);
    if (filters.owner) params = params.set('owner', filters.owner);
    if (filters.q) params = params.set('q', filters.q);
    if (filters.overdue) params = params.set('overdue', 'true');
    if (filters.page) params = params.set('page', String(filters.page));
    if (filters.page_size) params = params.set('page_size', String(filters.page_size));
    return this.http.get(`${this.apiUrl}/api/v1/action-plans/`, { params });
  }

  getActionPlanSummary(): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/action-plans/summary/`);
  }

  getActionPlanAssignees(): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/action-plans/assignees/`);
  }

  getDecisionEffectiveness(k: number = 100): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/decision-effectiveness/`, {
      params: new HttpParams().set('k', String(k)),
    });
  }

  createActionPlan(payload: any): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/action-plans/`, payload).pipe(
      tap(() => this.invalidateDecisionViews()),
    );
  }

  updateActionPlanStatus(planId: string, status: string, notes: string = ''): Observable<any> {
    return this.http.patch(`${this.apiUrl}/api/v1/action-plans/${planId}/status/`, { status, notes }).pipe(
      tap(() => this.invalidateDecisionViews()),
    );
  }

  recordActionPlanOutcome(planId: string, outcome: any): Observable<any> {
    return this.http.patch(`${this.apiUrl}/api/v1/action-plans/${planId}/outcome/`, outcome).pipe(
      tap(() => this.invalidateDecisionViews()),
    );
  }

  getActionPlanHistory(planId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/action-plans/${planId}/history/`);
  }

  getActionPlanTasks(planId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/action-plans/${planId}/tasks/`);
  }

  updateActionPlanTask(planId: string, taskId: number, payload: { status: string; note?: string; skipped_reason?: string }): Observable<any> {
    return this.http.patch(`${this.apiUrl}/api/v1/action-plans/${planId}/tasks/${taskId}/`, payload).pipe(
      tap(() => this.invalidateDecisionViews()),
    );
  }

  addActionPlanEvidence(planId: string, taskId: number, payload: { title: string; reference_url?: string; note?: string }): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/action-plans/${planId}/tasks/${taskId}/evidence/`, payload).pipe(
      tap(() => this.invalidateDecisionViews()),
    );
  }

  getPricingScenario(sku: string, channel: string, durationDays: number = 14, warehouseCode: string = ''): Observable<any> {
    let params = new HttpParams().set('channel', channel).set('duration_days', durationDays.toString());
    if (warehouseCode) params = params.set('warehouse_code', warehouseCode);
    return this.http.get(`${this.apiUrl}/api/v1/pricing/scenarios/${encodeURIComponent(sku)}/`, { params });
  }

  getProcurementForecast(sku: string, horizonDays: number = 90, warehouseCode: string = ''): Observable<any> {
    let params = new HttpParams().set('horizon_days', horizonDays.toString());
    if (warehouseCode) params = params.set('warehouse_code', warehouseCode);
    return this.http.get(`${this.apiUrl}/api/v1/procurement/forecast/${encodeURIComponent(sku)}/`, {
      params,
    });
  }

  getProcurementCashFlow(horizonDays: number = 90): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/procurement/cash-flow/`, {
      params: new HttpParams().set('horizon_days', horizonDays.toString()),
    });
  }

  getProcurementPortfolio(horizonDays: number = 90, limit: number = 500, page: number = 1, pageSize: number = 25): Observable<any> {
    return this.cachedView(`procurement:portfolio:${horizonDays}:${limit}:${page}:${pageSize}`, () => this.http.get(`${this.apiUrl}/api/v1/procurement/portfolio/`, {
      params: new HttpParams()
        .set('horizon_days', horizonDays.toString())
        .set('limit', limit.toString())
        .set('page', page.toString())
        .set('page_size', pageSize.toString()),
    }));
  }

  // ── Odoo operational data source ───────────────────────────────────

  listIntegrationConnections(): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/integrations/connections/`);
  }

  createIntegrationConnection(payload: any): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/integrations/connections/`, payload);
  }

  updateIntegrationConnection(connectionId: string, payload: any): Observable<any> {
    return this.http.patch(`${this.apiUrl}/api/v1/integrations/connections/${connectionId}/`, payload);
  }

  runIntegration(connectionId: string, runType: 'validate' | 'initial-sync' | 'sync'): Observable<any> {
    return this.http.post(`${this.apiUrl}/api/v1/integrations/connections/${connectionId}/runs/${runType}/`, {});
  }

  getIntegrationOverview(connectionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/integrations/connections/${connectionId}/overview/`);
  }

  getOperationalRiskAssessments(connectionId: string, params: any = {}): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/integrations/connections/${connectionId}/operational-risk/`, { params });
  }

  getOperationalRiskSummary(connectionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/integrations/connections/${connectionId}/operational-risk/summary/`);
  }

  getOperationalCapitalAnalysis(connectionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/integrations/connections/${connectionId}/operational-capital/latest/`);
  }

  getOperationalExecutiveDashboardSummary(connectionId: string): Observable<any> {
    return this.http.get(`${this.apiUrl}/api/v1/integrations/connections/${connectionId}/operational-dashboard/summary/`);
  }

  listIntegrationSkuMappings(
    connectionId: string,
    page: number = 1,
    pageSize: number = 25,
    status: 'NEEDS_REVIEW' | 'LINKED' | 'IGNORED' | 'ALL' = 'NEEDS_REVIEW',
  ): Observable<any> {
    const params = new HttpParams()
      .set('page', String(page))
      .set('pageSize', String(pageSize))
      .set('status', status);
    return this.http.get(`${this.apiUrl}/api/v1/integrations/connections/${connectionId}/sku-mappings/`, { params });
  }

  listIntegrationSkuCandidates(connectionId: string, query: string): Observable<any> {
    const params = new HttpParams().set('q', query).set('limit', '20');
    return this.http.get(`${this.apiUrl}/api/v1/integrations/connections/${connectionId}/sku-candidates/`, { params });
  }

  resolveIntegrationSkuMapping(connectionId: string, mappingId: number, payload: {
    action: 'CONFIRM' | 'IGNORE' | 'REOPEN' | 'UNLINK';
    canonical_product_id?: string;
    expected_updated_at: string;
    note?: string;
  }): Observable<any> {
    return this.http.patch(
      `${this.apiUrl}/api/v1/integrations/connections/${connectionId}/sku-mappings/${mappingId}/`,
      payload,
    );
  }
}
