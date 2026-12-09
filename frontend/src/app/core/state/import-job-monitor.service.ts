import { Injectable } from '@angular/core';
import { Subscription, timer } from 'rxjs';
import { exhaustMap } from 'rxjs/operators';
import { ApiService } from '../../api.service';
import { DashboardStateService } from './dashboard-state.service';
import { IngestionStateService } from './ingestion-state.service';
import { ImportUpdateService } from './import-update.service';
import { WorkspaceViewCacheService } from './workspace-view-cache.service';

/** Watches the merchant's own queued import without changing their route. */
@Injectable({ providedIn: 'root' })
export class ImportJobMonitorService {
  private pollSubscription?: Subscription;
  private watchedJobId = '';

  constructor(
    private api: ApiService,
    private ingestionState: IngestionStateService,
    private dashboardState: DashboardStateService,
    private viewCache: WorkspaceViewCacheService,
    private updates: ImportUpdateService,
  ) {}

  resume(): void {
    const state = this.ingestionState.state;
    if (state.activeJobId) this.watch(state.activeJobId, state.activeSessionId);
  }

  watch(jobId: string, sessionId: string): void {
    if (!jobId) return;
    if (this.watchedJobId === jobId && this.pollSubscription) return;
    this.stop();
    this.watchedJobId = jobId;
    this.pollSubscription = timer(0, 3_000).pipe(
      exhaustMap(() => this.api.getJobStatus(jobId)),
    ).subscribe({
      next: job => this.handleStatus(job, sessionId),
      // A transient polling failure must not discard a running job. The next
      // scheduled call will try again.
      error: () => undefined,
    });
  }

  stop(): void {
    this.pollSubscription?.unsubscribe();
    this.pollSubscription = undefined;
    this.watchedJobId = '';
  }

  private handleStatus(job: any, fallbackSessionId: string): void {
    const status = String(job?.status || '');
    if (!['COMPLETED', 'FAILED', 'CANCELLED'].includes(status)) return;

    const jobId = String(job?.jobId || this.watchedJobId);
    const sessionId = String(job?.resultSummary?.session_id || fallbackSessionId || '');
    this.stop();
    if (status === 'COMPLETED') {
      const workspaceId = this.api.getCurrentWorkspaceId();
      this.viewCache.invalidateWorkspace(workspaceId);
      this.dashboardState.invalidateData(true);
      this.ingestionState.completeBackgroundJob('Dữ liệu đã cập nhật.');
      this.updates.reportCompleted(jobId, sessionId);
      return;
    }

    const message = job?.errorMessage || 'Không thể hoàn tất nhập dữ liệu. Dữ liệu đang hiển thị chưa bị thay đổi.';
    this.ingestionState.failBackgroundJob(message);
    this.updates.show({ kind: 'error', jobId, sessionId, message });
  }
}
