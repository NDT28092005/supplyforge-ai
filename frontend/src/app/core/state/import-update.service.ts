import { Injectable } from '@angular/core';
import { BehaviorSubject, Subject } from 'rxjs';

export type ImportUpdateNotice = {
  kind: 'queued' | 'success' | 'error';
  message: string;
  jobId?: string;
  sessionId?: string;
};

@Injectable({ providedIn: 'root' })
export class ImportUpdateService {
  private readonly noticeSubject = new BehaviorSubject<ImportUpdateNotice | null>(null);
  private readonly datasetUpdatedSubject = new Subject<{ jobId: string; sessionId: string }>();
  readonly notice$ = this.noticeSubject.asObservable();
  readonly datasetUpdated$ = this.datasetUpdatedSubject.asObservable();

  show(notice: ImportUpdateNotice): void {
    this.noticeSubject.next(notice);
  }

  clear(): void {
    this.noticeSubject.next(null);
  }

  reportCompleted(jobId: string, sessionId: string): void {
    if (this.wasHandled(jobId)) return;
    this.rememberHandled(jobId);
    this.datasetUpdatedSubject.next({ jobId, sessionId });
    this.show({
      kind: 'success',
      jobId,
      sessionId,
      message: 'Dữ liệu đã cập nhật. Các báo cáo sẽ dùng bộ dữ liệu mới khi bạn mở lại.',
    });
  }

  private wasHandled(jobId: string): boolean {
    try {
      return sessionStorage.getItem(`supplyforge.import-complete:${jobId}`) === '1';
    } catch {
      return false;
    }
  }

  private rememberHandled(jobId: string): void {
    try {
      sessionStorage.setItem(`supplyforge.import-complete:${jobId}`, '1');
    } catch {
      // Duplicate notifications are preferable to breaking import completion.
    }
  }
}
