import { Injectable } from '@angular/core';
import { Observable, defer, finalize, of, shareReplay, tap } from 'rxjs';

interface CachedView<T> {
  savedAt: number;
  value: T;
}

/**
 * Small tenant-scoped read cache for dashboard views.
 *
 * Components are recreated while moving between Angular routes.  Keeping a
 * bounded response cache here makes a return to an unchanged tab immediate
 * without introducing a global route-reuse strategy or leaking one
 * workspace's data into another workspace.
 */
@Injectable({ providedIn: 'root' })
export class WorkspaceViewCacheService {
  private readonly storagePrefix = 'supplyforge.view-cache.v1';
  private readonly memory = new Map<string, CachedView<unknown>>();
  private readonly inFlight = new Map<string, Observable<unknown>>();

  getOrLoad<T>(
    workspaceId: number,
    viewKey: string,
    loader: () => Observable<T>,
    ttlMs = 5 * 60_000,
  ): Observable<T> {
    const key = this.key(workspaceId, viewKey);
    const cached = this.read<T>(key);
    if (cached && Date.now() - cached.savedAt <= ttlMs) {
      return of(this.clone(cached.value));
    }

    const existing = this.inFlight.get(key) as Observable<T> | undefined;
    if (existing) return existing;

    const request = defer(loader).pipe(
      tap(value => this.write(key, { savedAt: Date.now(), value: this.clone(value) })),
      finalize(() => this.inFlight.delete(key)),
      shareReplay({ bufferSize: 1, refCount: false }),
    );
    this.inFlight.set(key, request);
    return request;
  }

  invalidateWorkspace(workspaceId: number): void {
    const prefix = `${this.storagePrefix}:${workspaceId}:`;
    for (const key of Array.from(this.memory.keys())) {
      if (key.startsWith(prefix)) this.memory.delete(key);
    }
    try {
      for (let index = sessionStorage.length - 1; index >= 0; index -= 1) {
        const key = sessionStorage.key(index);
        if (key?.startsWith(prefix)) sessionStorage.removeItem(key);
      }
    } catch {
      // Memory caching is enough when sessionStorage is unavailable.
    }
  }

  invalidate(workspaceId: number, viewKey: string): void {
    const key = this.key(workspaceId, viewKey);
    this.memory.delete(key);
    try {
      sessionStorage.removeItem(key);
    } catch {
      // No persistent cache to clear.
    }
  }

  /** Clear a related view family without evicting unrelated workspace tabs. */
  invalidatePrefix(workspaceId: number, viewKeyPrefix: string): void {
    const prefix = `${this.storagePrefix}:${Number(workspaceId) || 0}:${viewKeyPrefix}`;
    for (const key of Array.from(this.memory.keys())) {
      if (key.startsWith(prefix)) this.memory.delete(key);
    }
    try {
      for (let index = sessionStorage.length - 1; index >= 0; index -= 1) {
        const key = sessionStorage.key(index);
        if (key?.startsWith(prefix)) sessionStorage.removeItem(key);
      }
    } catch {
      // Memory caching is enough when sessionStorage is unavailable.
    }
  }

  private key(workspaceId: number, viewKey: string): string {
    return `${this.storagePrefix}:${Number(workspaceId) || 0}:${viewKey}`;
  }

  private read<T>(key: string): CachedView<T> | null {
    const fromMemory = this.memory.get(key) as CachedView<T> | undefined;
    if (fromMemory) return fromMemory;
    try {
      const parsed = JSON.parse(sessionStorage.getItem(key) || 'null') as CachedView<T> | null;
      if (parsed && typeof parsed.savedAt === 'number' && Object.prototype.hasOwnProperty.call(parsed, 'value')) {
        this.memory.set(key, parsed);
        return parsed;
      }
    } catch {
      // A malformed prior browser entry is not trusted.
    }
    return null;
  }

  private write<T>(key: string, entry: CachedView<T>): void {
    this.memory.set(key, entry);
    try {
      sessionStorage.setItem(key, JSON.stringify(entry));
    } catch {
      // Persisting a large response is optional; retain the in-memory value.
    }
  }

  private clone<T>(value: T): T {
    if (value === null || value === undefined) return value;
    if (typeof structuredClone === 'function') return structuredClone(value);
    return JSON.parse(JSON.stringify(value)) as T;
  }
}
