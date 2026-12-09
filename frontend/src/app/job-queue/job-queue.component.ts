import { Component, HostListener, OnDestroy, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';
import { Subscription, forkJoin, interval } from 'rxjs';
import { switchMap } from 'rxjs/operators';
import { BackgroundJobDto, JobPagination, JobQueueService } from '../services/job-queue.service';

type PipelineStage = { key: string; label: string; status: string };

@Component({
  selector: 'app-job-queue',
  standalone: true,
  imports: [CommonModule, RouterModule],
  templateUrl: './job-queue.component.html',
  styleUrls: ['./job-queue.component.css'],
})
export class JobQueueComponent implements OnInit, OnDestroy {
  activeJobs: BackgroundJobDto[] = [];
  historyJobs: BackgroundJobDto[] = [];
  historyPagination: JobPagination = {
    page: 1, pageSize: 15, totalItems: 0, totalPages: 0, hasNext: false, hasPrevious: false,
  };
  isLoading = false;
  isHistoryLoading = false;
  errorMessage = '';
  private pollSub?: Subscription;

  private readonly stageLabels: Record<string, string> = {
    PARSING: 'Đọc tệp',
    PROFILING: 'Kiểm tra dữ liệu',
    MAPPING: 'Xác nhận cột',
    IMPORTING: 'Cập nhật dữ liệu',
    ML_INFERENCE: 'Tạo báo cáo rủi ro',
    FINALIZING: 'Hoàn tất',
  };
  private readonly stageOrder = ['PARSING', 'PROFILING', 'MAPPING', 'IMPORTING', 'ML_INFERENCE', 'FINALIZING'];

  constructor(private jobs: JobQueueService) {}

  ngOnInit(): void {
    this.loadOverview();
  }

  ngOnDestroy(): void {
    this.stopPolling();
  }

  loadOverview(): void {
    this.isLoading = true;
    this.errorMessage = '';
    forkJoin({
      active: this.jobs.getJobsList({ activeOnly: true, pageSize: 20, useCache: false }),
      history: this.jobs.getJobsList({
        historyOnly: true,
        page: this.historyPagination.page || 1,
        pageSize: this.historyPagination.pageSize,
      }),
    }).subscribe({
      next: ({ active, history }) => {
        this.activeJobs = active.jobs || [];
        this.historyJobs = history.jobs || [];
        this.historyPagination = history.pagination || this.historyPagination;
        this.isLoading = false;
        this.syncPolling();
      },
      error: () => {
        this.errorMessage = 'Không thể tải trạng thái xử lý. Bạn có thể tải lại trang để thử lại.';
        this.isLoading = false;
      },
    });
  }

  loadHistory(page: number): void {
    if (page < 1 || (this.historyPagination.totalPages && page > this.historyPagination.totalPages)) return;
    this.isHistoryLoading = true;
    this.jobs.getJobsList({ historyOnly: true, page, pageSize: this.historyPagination.pageSize }).subscribe({
      next: response => {
        this.historyJobs = response.jobs || [];
        this.historyPagination = response.pagination || this.historyPagination;
        this.isHistoryLoading = false;
      },
      error: () => {
        this.errorMessage = 'Không thể tải lịch sử xử lý.';
        this.isHistoryLoading = false;
      },
    });
  }

  private startPolling(): void {
    if (this.pollSub || !this.activeJobs.length || !this.isDocumentVisible()) return;
    this.pollSub = interval(3_000).pipe(
      switchMap(() => this.jobs.getJobsList({ activeOnly: true, pageSize: 20, useCache: false })),
    ).subscribe({
      next: response => {
        const next = response.jobs || [];
        const terminalTransition = this.activeJobs.some(current => !next.some(job => job.jobId === current.jobId));
        if (!this.sameActiveJobs(this.activeJobs, next)) this.activeJobs = next;
        if (terminalTransition) {
          this.jobs.invalidateHistory();
          this.loadHistory(1);
        }
        this.syncPolling();
      },
    });
  }

  @HostListener('document:visibilitychange')
  onVisibilityChange(): void {
    this.syncPolling();
  }

  private syncPolling(): void {
    if (this.activeJobs.length && this.isDocumentVisible()) this.startPolling();
    else this.stopPolling();
  }

  private stopPolling(): void {
    this.pollSub?.unsubscribe();
    this.pollSub = undefined;
  }

  private isDocumentVisible(): boolean {
    return typeof document === 'undefined' || document.visibilityState === 'visible';
  }

  private sameActiveJobs(previous: BackgroundJobDto[], next: BackgroundJobDto[]): boolean {
    return previous.length === next.length && previous.every((job, index) => {
      const candidate = next[index];
      return job.jobId === candidate?.jobId
        && job.status === candidate.status
        && job.currentStage === candidate.currentStage
        && job.progressPct === candidate.progressPct
        && job.updatedAt === candidate.updatedAt;
    });
  }

  onCancelJob(jobId: string): void {
    if (!confirm('Bạn muốn dừng tiến trình này? Dữ liệu đang công bố sẽ không bị thay đổi.')) return;
    this.jobs.cancelJob(jobId).subscribe({
      next: () => this.loadOverview(),
      error: (err) => this.errorMessage = err?.error?.message || 'Không thể gửi yêu cầu dừng tiến trình.',
    });
  }

  onRetryJob(jobId: string): void {
    this.jobs.retryJob(jobId).subscribe({
      next: () => this.loadOverview(),
      error: (err) => this.errorMessage = err?.error?.message || 'Không thể chạy lại tiến trình.',
    });
  }

  onDeleteJob(jobId: string): void {
    if (!confirm('Xóa mục này khỏi lịch sử xử lý?')) return;
    this.jobs.deleteJob(jobId).subscribe({
      next: () => this.loadHistory(Math.min(this.historyPagination.page, Math.max(1, this.historyPagination.totalPages))),
      error: (err) => this.errorMessage = err?.error?.message || 'Không thể xóa mục lịch sử.',
    });
  }

  getStages(job: BackgroundJobDto): PipelineStage[] {
    return this.stageOrder.map(key => ({
      key,
      label: this.stageLabels[key],
      status: job.stages?.[key]?.status || (job.currentStage === key ? 'PROCESSING' : 'PENDING'),
    }));
  }

  getStageLabel(stage: string): string {
    return this.stageLabels[stage] || 'Đang chuẩn bị';
  }

  getStatusLabel(status: BackgroundJobDto['status']): string {
    const labels: Record<string, string> = {
      PENDING: 'Chờ xử lý', RUNNING: 'Đang xử lý', CANCEL_REQUESTED: 'Đang dừng',
      COMPLETED: 'Hoàn tất', FAILED: 'Cần kiểm tra', CANCELLED: 'Đã dừng',
    };
    return labels[status] || status;
  }

  formatBytes(bytes: number): string {
    if (!bytes) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB'];
    const index = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
    return `${(bytes / Math.pow(1024, index)).toFixed(index ? 1 : 0)} ${units[index]}`;
  }

  trackByJob(_: number, job: BackgroundJobDto): string {
    return job.jobId;
  }
}
