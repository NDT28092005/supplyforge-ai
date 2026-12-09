import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable, interval, of } from 'rxjs';
import { switchMap, takeWhile, tap } from 'rxjs/operators';
import { environment } from '../../environments/environment';

export interface StageStatus {
  status: 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED' | 'CANCELLED';
  progress: number;
}

export interface BackgroundJobDto {
  jobId: string;
  sessionId?: string | null;
  jobType: string;
  status: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCEL_REQUESTED' | 'CANCELLED';
  currentStage: string;
  progressPct: number;
  stages?: { [stageName: string]: StageStatus };
  sessionType?: 'INITIAL' | 'INCREMENTAL' | null;
  estimatedTimeRemaining?: number | null;
  retryCount: number;
  file: {
    originalFilename: string;
    fileSizeBytes: number;
  };
  createdAt: string;
  updatedAt?: string;
  completedAt?: string | null;
  errorMessage?: string | null;
  resultSummary?: any;
}

export interface JobPagination {
  page: number;
  pageSize: number;
  totalItems: number;
  totalPages: number;
  hasNext: boolean;
  hasPrevious: boolean;
}

export interface JobListResponse {
  jobs: BackgroundJobDto[];
  activeOnly: boolean;
  historyOnly: boolean;
  pagination: JobPagination;
}

export interface JobListOptions {
  activeOnly?: boolean;
  historyOnly?: boolean;
  page?: number;
  pageSize?: number;
  useCache?: boolean;
}

@Injectable({
  providedIn: 'root'
})
export class JobQueueService {
  // A blank API URL is intentional: requests stay same-origin and Nginx
  // routes `/api` to the backend paired with this frontend deployment.
  private apiUrl = (() => {
    const runtimeUrl = typeof window !== 'undefined'
      ? (window as any).__SUPPLYFORGE_API_URL__
      : undefined;
    const configuredUrl = typeof runtimeUrl === 'string' ? runtimeUrl : environment.apiUrl;
    return configuredUrl.replace(/\/+$/, '');
  })();
  private readonly historyPages = new Map<string, JobListResponse>();

  constructor(private http: HttpClient) {}

  uploadAndEnqueueJob(file: File, workspaceId: number = 1): Observable<any> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('workspaceId', workspaceId.toString());

    return this.http.post<any>(`${this.apiUrl}/api/v2/jobs/upload`, formData);
  }

  getJobsList(options: JobListOptions = {}): Observable<JobListResponse> {
    const activeOnly = Boolean(options.activeOnly);
    const historyOnly = Boolean(options.historyOnly);
    const page = Math.max(1, options.page || 1);
    const pageSize = Math.min(100, Math.max(1, options.pageSize || 20));
    const cacheKey = `${page}:${pageSize}`;
    if (historyOnly && options.useCache !== false && this.historyPages.has(cacheKey)) {
      return of(this.historyPages.get(cacheKey)!);
    }

    let params = new HttpParams()
      .set('page', String(page))
      .set('pageSize', String(pageSize));
    if (activeOnly) params = params.set('active_only', 'true');
    if (historyOnly) params = params.set('history_only', 'true');
    return this.http.get<JobListResponse>(`${this.apiUrl}/api/v2/jobs/`, { params }).pipe(
      tap(response => {
        if (historyOnly) this.historyPages.set(cacheKey, response);
      }),
    );
  }

  getJobStatus(jobId: string): Observable<BackgroundJobDto> {
    return this.http.get<BackgroundJobDto>(`${this.apiUrl}/api/v2/jobs/${jobId}/status`);
  }

  cancelJob(jobId: string): Observable<any> {
    return this.http.post<any>(`${this.apiUrl}/api/v2/jobs/${jobId}/cancel`, {}).pipe(tap(() => this.invalidateHistory()));
  }

  retryJob(jobId: string): Observable<any> {
    return this.http.post<any>(`${this.apiUrl}/api/v2/jobs/${jobId}/retry`, {}).pipe(tap(() => this.invalidateHistory()));
  }

  deleteJob(jobId: string): Observable<any> {
    return this.http.delete<any>(`${this.apiUrl}/api/v2/jobs/${jobId}`).pipe(tap(() => this.invalidateHistory()));
  }

  invalidateHistory(): void {
    this.historyPages.clear();
  }

  pollJobStatus(jobId: string, intervalMs: number = 3000): Observable<BackgroundJobDto> {
    return interval(intervalMs).pipe(
      switchMap(() => this.getJobStatus(jobId)),
      takeWhile(job => !['COMPLETED', 'FAILED', 'CANCELLED'].includes(job.status), true)
    );
  }
}
