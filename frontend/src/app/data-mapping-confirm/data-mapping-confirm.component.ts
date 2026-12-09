import { Component, Input, Output, EventEmitter, OnInit, OnDestroy, OnChanges, SimpleChanges } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { Subscription, forkJoin, of } from 'rxjs';
import { catchError } from 'rxjs/operators';
import { FieldConfig } from '../field-config';
import { ApiService } from '../api.service';
import { IngestionStateService } from '../core/state/ingestion-state.service';
import { ImportJobMonitorService } from '../core/state/import-job-monitor.service';
import { ImportUpdateService } from '../core/state/import-update.service';
import { WorkspaceViewCacheService } from '../core/state/workspace-view-cache.service';

export interface ExtendedFieldConfig extends FieldConfig {
  required?: boolean;
}

type MappingState = {
  kind: 'auto' | 'manual' | 'missing' | 'review';
  detail?: string;
};

type HeaderCandidate = {
  header: string;
  score: number;
};

@Component({
  selector: 'app-data-mapping-confirm',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './data-mapping-confirm.component.html',
  styleUrls: ['./data-mapping-confirm.component.css']
})
export class DataMappingConfirmComponent implements OnInit, OnDestroy, OnChanges {
  @Input() headers: string[] = [];
  @Input() sampleData: any[] = [];
  @Input() aiSuggestions: any = null;
  @Output() confirmMapping = new EventEmitter<{ finalMapping: Record<string, string> }>();

  fields: ExtendedFieldConfig[] = [
    { key: 'itemSku', label: 'Mã SKU', desc: 'Mã định danh duy nhất của sản phẩm/SKU', required: true },
    { key: 'orderDate', label: 'Ngày giao dịch', desc: 'Ngày bán hàng hoặc thời gian phát sinh đơn hàng', required: true },
    { key: 'stock', label: 'Số lượng', desc: 'Số lượng sản phẩm bán ra hoặc tồn kho', required: true },
    { key: 'productName', label: 'Tên sản phẩm', desc: 'Tên hoặc mô tả đầy đủ của sản phẩm', required: false },
    { key: 'price', label: 'Giá bán', desc: 'Giá bán niêm yết cho người tiêu dùng', required: false },
    { key: 'cost', label: 'Giá vốn', desc: 'Giá nhập kho của lô hàng', required: false },
  ];

  finalMapping: Record<string, string> = {
    productName: '',
    itemSku: '',
    price: '',
    cost: '',
    stock: '',
    orderDate: ''
  };

  userOverriddenKeys: Set<string> = new Set();
  mappingStates: Record<string, MappingState> = {};
  isProcessing = false;
  processingError = '';
  private stateSub?: Subscription;

  constructor(
    private apiService: ApiService,
    private ingestionState: IngestionStateService,
    private importJobMonitor: ImportJobMonitorService,
    private importUpdates: ImportUpdateService,
    private viewCache: WorkspaceViewCacheService,
    private router: Router
  ) {}

  ngOnInit(): void {
    this.stateSub = this.ingestionState.stateObservable.subscribe(state => {
      if (state.mappingData && (!this.headers || this.headers.length === 0)) {
        this.headers = state.mappingData.headers || [];
        this.sampleData = state.mappingData.sampleData || [];
        this.aiSuggestions = state.mappingData.aiSuggestions || null;
        this.detectMapping();
      }
    });

    const state = this.ingestionState.state;
    const mappingData = state.mappingData;
    if (mappingData && mappingData.headers && mappingData.headers.length > 0) {
      this.headers = mappingData.headers;
      this.sampleData = mappingData.sampleData || [];
      this.aiSuggestions = mappingData.aiSuggestions || null;
      this.detectMapping();
    } else if (state.activeSessionId) {
      this.recoverSessionFromBackend(state.activeSessionId);
    }
  }

  recoverSessionFromBackend(sessionId: string): void {
    if (!sessionId) return;
    this.apiService.getIngestionSession(sessionId).subscribe({
      next: (res: any) => {
        const profile = res?.profile || {};
        if (profile.headers && profile.headers.length > 0) {
          const recoveredMapping = {
            headers: profile.headers,
            sampleData: profile.previewRows ? profile.previewRows[0] : null,
          };
          this.headers = profile.headers;
          this.sampleData = recoveredMapping.sampleData;
          this.aiSuggestions = null;
          this.ingestionState.setMappingData(recoveredMapping);
          this.detectMapping();
        }
      },
      error: (err: any) => {
        if (this.isSessionMissingError(err)) {
          this.resetMissingSession();
          return;
        }
        this.processingError = err?.error?.error || 'Không thể khôi phục phiên nạp dữ liệu. Vui lòng thử lại.';
      }
    });
  }

  ngOnDestroy(): void {
    if (this.stateSub) {
      this.stateSub.unsubscribe();
    }
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['headers']) {
      this.detectMapping();
    }
  }

  detectMapping(): void {
    if (!this.headers?.length) return;

    // Import mapping is deliberately deterministic.  It must not vary with
    // Gemini availability or an opaque model response.  We only fill a field
    // when exactly one well-known header is a safe match; the selector remains
    // the recovery path for unfamiliar merchant exports.
    const usedHeaders = new Set<string>();
    this.fields.forEach(field => {
      if (this.userOverriddenKeys.has(field.key) && this.finalMapping[field.key]) {
        usedHeaders.add(this.finalMapping[field.key]);
      } else {
        this.finalMapping[field.key] = '';
      }
    });

    this.fields.forEach(field => {
      if (this.userOverriddenKeys.has(field.key)) {
        this.mappingStates[field.key] = { kind: 'manual' };
        return;
      }

      const candidates = this.getCandidates(field.key).filter(candidate => !usedHeaders.has(candidate.header));
      if (!candidates.length) {
        this.mappingStates[field.key] = { kind: 'missing' };
        return;
      }

      const [best, second] = candidates;
      if (second && second.score === best.score) {
        this.mappingStates[field.key] = {
          kind: 'review',
          detail: `Có nhiều cột phù hợp: ${candidates.filter(candidate => candidate.score === best.score).map(candidate => candidate.header).join(', ')}.`,
        };
        return;
      }

      this.finalMapping[field.key] = best.header;
      usedHeaders.add(best.header);
      this.mappingStates[field.key] = { kind: 'auto' };
    });
  }

  onFieldChange(fieldKey: string): void {
    this.userOverriddenKeys.add(fieldKey);
    this.mappingStates[fieldKey] = { kind: 'manual' };
  }

  private getCandidates(fieldKey: string): HeaderCandidate[] {
    return this.headers
      .map(header => ({ header, score: this.getHeaderScore(header, fieldKey) }))
      .filter(candidate => candidate.score >= 82 && this.isSampleCompatible(candidate.header, fieldKey))
      .sort((left, right) => right.score - left.score || this.headers.indexOf(left.header) - this.headers.indexOf(right.header));
  }

  private getHeaderScore(header: string, fieldKey: string): number {
    const normalizedHeader = this.normalizeHeader(header);
    if (!normalizedHeader) return 0;
    const headerTokens = new Set(normalizedHeader.split(' '));
    let score = 0;

    for (const alias of this.aliasesFor(fieldKey)) {
      const normalizedAlias = this.normalizeHeader(alias);
      if (normalizedHeader === normalizedAlias) {
        score = Math.max(score, 100);
        continue;
      }
      const aliasTokens = normalizedAlias.split(' ').filter(Boolean);
      if (aliasTokens.length > 1 && aliasTokens.every(token => headerTokens.has(token))) {
        score = Math.max(score, 90);
      } else if (normalizedAlias.length >= 5 && normalizedHeader.includes(normalizedAlias)) {
        score = Math.max(score, 82);
      }
    }
    return score;
  }

  private aliasesFor(fieldKey: string): string[] {
    const aliases: Record<string, string[]> = {
      itemSku: ['sku', 'item sku', 'mã sku', 'mã sp', 'mã sản phẩm', 'mã hàng', 'mã mh', 'product id', 'product code', 'item id', 'item code', 'barcode', 'model id', 'model sku', 'seller sku'],
      orderDate: ['order date', 'record date', 'date', 'ngày', 'ngày bán', 'ngày đặt', 'ngày đặt hàng', 'ngày giao dịch', 'ngày tạo đơn', 'ngày tạo', 'thời gian', 'created at', 'created date', 'transaction date', 'sale date', 'timestamp', 'order time'],
      stock: ['quantity', 'qty', 'số lượng', 'sl', 'slbh', 'sl bán', 'số lượng bán', 'số lượng đặt', 'số lượng giao dịch', 'purchased quantity', 'purchased qty', 'quantity purchased', 'order quantity', 'stock quantity', 'stock qty', 'tồn', 'tồn kho', 'stock on hand', 'inventory quantity'],
      productName: ['product name', 'item name', 'name', 'tên sản phẩm', 'tên sp', 'tên hàng', 'sản phẩm', 'title', 'model name'],
      price: ['price', 'selling price', 'unit price', 'giá bán', 'giá niêm yết', 'sale price', 'discounted price', 'amount'],
      cost: ['cost', 'cost price', 'giá vốn', 'giá nhập', 'vốn'],
    };
    return aliases[fieldKey] || [];
  }

  private normalizeHeader(value: string): string {
    return String(value || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .replace(/đ/g, 'd')
      .replace(/[^a-z0-9]+/g, ' ')
      .trim();
  }

  private isSampleCompatible(header: string, fieldKey: string): boolean {
    const value = this.sampleValueForHeader(header).trim();
    if (!value || fieldKey === 'itemSku' || !['orderDate', 'stock'].includes(fieldKey)) return true;
    if (fieldKey === 'orderDate') {
      return /^(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})/.test(value);
    }
    return /^\s*\d+(?:[.,]\d+)?\s*$/.test(value.replace(/\s/g, ''));
  }

  private sampleValueForHeader(header: string): string {
    const index = this.headers.indexOf(header);
    return index >= 0 && index < this.sampleData.length ? String(this.sampleData[index] ?? '') : '';
  }

  getSampleValue(fieldKey: string): string | null {
    if (!this.sampleData || !this.headers) return null;
    const header = this.finalMapping[fieldKey];
    if (!header) return null;
    const idx = this.headers.indexOf(header);
    return idx >= 0 && idx < this.sampleData.length ? this.sampleData[idx] : null;
  }

  getMissingRequiredFields(): string[] {
    const missing: string[] = [];
    if (!this.finalMapping['itemSku']) missing.push('Mã SKU');
    if (!this.finalMapping['orderDate']) missing.push('Ngày giao dịch');
    if (!this.finalMapping['stock']) missing.push('Số lượng');
    return missing;
  }

  isBlocked(): boolean {
    return this.getMissingRequiredFields().length > 0;
  }

  getMethodBadge(fieldKey: string): { label: string; class: string } {
    const state = this.mappingStates[fieldKey];
    if (state?.kind === 'manual') return { label: 'Bạn đã chọn', class: 'bg-indigo-50 text-indigo-700 border-indigo-200' };
    if (state?.kind === 'review') return { label: 'Cần kiểm tra', class: 'bg-amber-50 text-amber-800 border-amber-200' };
    if (state?.kind === 'auto') return { label: 'Khớp tự động', class: 'bg-emerald-50 text-emerald-700 border-emerald-200' };
    return { label: 'Chưa chọn', class: 'bg-rose-50 text-rose-700 border-rose-200' };
  }

  getFieldGuidance(fieldKey: string): string {
    return this.mappingStates[fieldKey]?.detail || '';
  }

  confirm(): void {
    if (this.isBlocked() || this.isProcessing) return;
    this.confirmMapping.emit({ finalMapping: this.finalMapping });

    const state = this.ingestionState.state;
    const activeSessionId = state.activeSessionId;
    const targetFile = state.uploadFile;

    if (this.router.url === '/app/import/mapping') {
      this.isProcessing = true;
      this.processingError = '';
      this.ingestionState.setProcessingBatch(true);
      this.ingestionState.setDatasetStatus('processing', 'Đang chuẩn hóa dữ liệu, kiểm tra trùng lặp và cập nhật báo cáo.');

      // Bổ sung dữ liệu must retain the published dataset until the worker
      // commits a fully valid replacement.  The user confirms the mapping in
      // this same wizard, then returns to their previous tab instead of being
      // forced into the monitoring page.
      if (state.sessionType === 'INCREMENTAL' && activeSessionId) {
        this.apiService.triggerDatasetProfiling(activeSessionId, this.finalMapping).subscribe({
          next: (profileRes: any) => {
            this.apiService.enqueueConfirmedImport(activeSessionId, this.finalMapping, 'INCREMENTAL').subscribe({
              next: (job: any) => {
                this.isProcessing = false;
                this.ingestionState.setProcessingBatch(false);
                if (profileRes?.profile) this.ingestionState.setProfileData(profileRes.profile);
                this.ingestionState.queueBackgroundJob(
                  job.jobId,
                  activeSessionId,
                  job.message || 'Dữ liệu đang được xử lý nền. Báo cáo hiện tại vẫn giữ nguyên.',
                );
                this.importUpdates.show({
                  kind: 'queued',
                  jobId: job.jobId,
                  sessionId: activeSessionId,
                  message: job.message || 'Dữ liệu đang được xử lý nền. Báo cáo hiện tại vẫn giữ nguyên.',
                });
                this.importJobMonitor.watch(job.jobId, activeSessionId);
                this.router.navigateByUrl(state.returnRoute || '/app/dashboard');
              },
              error: (err: any) => {
                this.handleProcessingError(err?.error?.error || 'Không thể bắt đầu nhập dữ liệu nền. Dữ liệu hiện tại chưa bị thay đổi.');
              },
            });
          },
          error: (err: any) => {
            this.handleProcessingError(err?.error?.error || 'Không thể hoàn tất kiểm tra dữ liệu. Hãy xem lại tệp và ánh xạ cột.');
          },
        });
        return;
      }

      const onComplete = (profileRes: any, processRes?: any) => {
        if (!processRes || processRes.status === 'REJECT') {
          this.handleProcessingError(processRes?.error || 'Hệ thống không thể hoàn tất việc nhập dữ liệu.');
          return;
        }
        this.isProcessing = false;
        this.ingestionState.setProcessingBatch(false);
        const baseProfile = profileRes?.profile || profileRes || {};
        const proc = processRes || {};
        const profileData = {
          ...baseProfile,
          ...proc,
          duplicate_rows: proc.duplicate_rows ?? baseProfile.duplicate_rows ?? 0,
          updated_rows: proc.updated_rows ?? proc.details?.updated_rows ?? baseProfile.updated_rows ?? 0,
          data_corrections: proc.data_corrections ?? proc.details?.data_corrections ?? baseProfile.data_corrections ?? [],
          rows_rejected: proc.rows_rejected ?? baseProfile.rows_rejected ?? 0,
          rejected_rows: proc.rejected_rows ?? proc.details?.rejected_rows ?? baseProfile.rejected_rows ?? [],
          overlap_detected: proc.overlap_detected ?? baseProfile.overlap_detected ?? false,
          rows_received: proc.rows_received ?? baseProfile.rows_received ?? 0,
          new_rows: proc.new_rows ?? baseProfile.new_rows ?? 0,
          temporal_range: proc.temporal_range ?? baseProfile.temporal_range ?? null
        };
        this.ingestionState.setProfileData(profileData);
        this.viewCache.invalidateWorkspace(this.apiService.getCurrentWorkspaceId());
        this.ingestionState.setDatasetStatus('ready', 'Bộ dữ liệu đã sẵn sàng để phân tích.');
        this.router.navigate(['/app/import/profile', activeSessionId || 'default']);
      };

      if (activeSessionId) {
        // Profiling enriches the report; importing the operational dataset is
        // the transaction that determines whether this flow is successful.
        const profile$ = this.apiService.triggerDatasetProfiling(activeSessionId, this.finalMapping).pipe(
          catchError(err => {
            console.warn('Dataset profiling error:', err);
            return of(null);
          })
        );

        // When a page is refreshed, File is intentionally unavailable in
        // sessionStorage. The backend safely reopens the uploaded session file.
        const process$ = this.apiService.processFile(
          targetFile,
          this.finalMapping,
          'user_default_001',
          state.sessionType,
          state.sessionType === 'INITIAL',
          activeSessionId,
        );

        forkJoin([profile$, process$]).subscribe({
          next: ([profileRes, processRes]) => onComplete(profileRes, processRes),
          error: (err: any) => {
            if (this.isSessionMissingError(err)) {
              this.resetMissingSession();
              return;
            }
            this.handleProcessingError(err?.error?.error || 'Không thể nhập dữ liệu. Dữ liệu hiện tại chưa bị thay thế.');
          }
        });
      } else if (targetFile) {
        this.apiService.processFile(
          targetFile,
          this.finalMapping,
          'user_default_001',
          state.sessionType,
          state.sessionType === 'INITIAL',
          activeSessionId,
        ).subscribe({
          next: (processRes) => onComplete(null, processRes),
          error: (err: any) => {
            if (this.isSessionMissingError(err)) {
              this.resetMissingSession();
              return;
            }
            this.handleProcessingError(err?.error?.error || 'Không thể nhập dữ liệu. Dữ liệu hiện tại chưa bị thay thế.');
          }
        });
      } else {
        this.handleProcessingError('Không tìm thấy tệp nguồn của phiên nhập dữ liệu. Vui lòng tải lại tệp.');
      }
    }
  }

  private handleProcessingError(message: string): void {
    this.isProcessing = false;
    this.processingError = message;
    this.ingestionState.setProcessingBatch(false);
    this.ingestionState.setErrorMessage(message);
  }

  private isSessionMissingError(err: any): boolean {
    const code = err?.error?.code;
    const message = String(err?.error?.error || err?.message || '').toLowerCase();
    return err?.status === 404 || code === 'SESSION_NOT_FOUND' || message.includes('ingestionsession');
  }

  private resetMissingSession(): void {
    const message = 'Phiên nạp dữ liệu không còn tồn tại hoặc không thuộc workspace hiện tại. Vui lòng tải lại tệp CSV.';
    this.isProcessing = false;
    this.processingError = message;
    this.ingestionState.setProcessingBatch(false);
    this.ingestionState.invalidateSession(message);
    this.router.navigate(['/app/import']);
  }
}
