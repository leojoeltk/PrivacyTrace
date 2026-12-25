import { isAllowedBackendUrl } from '../shared/privacy-settings';
import type {
  CookieMetadataRecord,
  DetectionRecord,
  MonitoredRequestEvent,
  PrivacySettings,
  SiteVisitRecord,
  SyncStatus,
} from '../shared/types';
import { BackendApiClient, type BackendCookiePayload } from './api-client';

const QUEUE_KEY = 'pt_sync_queue';
const STATUS_KEY = 'pt_sync_status';
const RETRY_KEY = 'pt_sync_retry_meta';
const FLUSH_DELAY_MS = 3_500;
const MAX_BATCH_TRIGGER = 20;
const MAX_GLOBAL_QUEUED_EVENTS = 1_500;
const MAX_CHUNKS_PER_FLUSH = 6;
const CHUNK_SIZE = 120;

interface QueuedBatchItem {
  visitId: string;
  domain: string;
  pageUrlSanitized: string;
  startedAt: string;
  requests: MonitoredRequestEvent[];
  cookies: CookieMetadataRecord[];
  storageItems: BackendCookiePayload[];
  detections: DetectionRecord[];
}

interface RetryMeta {
  nextRetryAt: number;
  consecutiveFailures: number;
}

const DEFAULT_SYNC_STATUS: SyncStatus = {
  state: 'unpaired',
  pendingCount: 0,
  lastSyncAt: null,
  lastError: null,
  totalSyncedEvents: 0,
  pairedDeviceName: null,
};

/**
 * Hardened MV3 persistent sync queue:
 * - Deduplicates queued requests/detections by ID & removes sent items by ID (never positional slice!).
 * - Prevents HTTP 400/413/422 head-of-line blocking by dropping poisoned chunks.
 * - Stops hammering on HTTP 401/403 by pausing sync and flagging auth error cleanly.
 * - Applies exponential backoff + Retry-After on HTTP 429/5xx/network errors.
 * - Enforces global event cap to stay safely inside chrome.storage.local quota.
 * - Re-reads fresh settings on every chunk so UNPAIR cancels in-flight sync immediately.
 */
export class SyncQueue {
  private flushTimer: ReturnType<typeof setTimeout> | null = null;
  private flushing = false;
  private writeChain: Promise<unknown> = Promise.resolve();
  private generation = 0;
  private readonly apiClient = new BackendApiClient();

  constructor(
    private readonly onSyncComplete?: (status: SyncStatus) => void,
    private readonly onAuthInvalid?: (reason: string) => Promise<void>
  ) {}

  private enqueueOp<T>(fn: () => Promise<T>): Promise<T> {
    const next = this.writeChain.then(fn, fn);
    this.writeChain = next.catch(() => undefined);
    return next;
  }

  async getStatus(): Promise<SyncStatus> {
    const res = await chrome.storage.local.get(STATUS_KEY);
    return { ...DEFAULT_SYNC_STATUS, ...((res[STATUS_KEY] as Partial<SyncStatus>) ?? {}) };
  }

  async saveStatus(patch: Partial<SyncStatus>): Promise<SyncStatus> {
    return this.enqueueOp(async () => {
      const current = await this.getStatus();
      const next = { ...current, ...patch };
      await chrome.storage.local.set({ [STATUS_KEY]: next });
      return next;
    });
  }

  private async getRetryMeta(): Promise<RetryMeta> {
    const res = await chrome.storage.local.get(RETRY_KEY);
    return (res[RETRY_KEY] as RetryMeta | undefined) ?? { nextRetryAt: 0, consecutiveFailures: 0 };
  }

  private async setRetryMeta(meta: RetryMeta): Promise<void> {
    await chrome.storage.local.set({ [RETRY_KEY]: meta });
  }

  private async loadQueue(): Promise<Record<string, QueuedBatchItem>> {
    const res = await chrome.storage.local.get(QUEUE_KEY);
    return (res[QUEUE_KEY] as Record<string, QueuedBatchItem>) ?? {};
  }

  private countPending(queue: Record<string, QueuedBatchItem>): number {
    let total = 0;
    for (const item of Object.values(queue)) {
      total +=
        item.requests.length +
        item.cookies.length +
        (item.storageItems?.length ?? 0) +
        item.detections.length;
    }
    return total;
  }

  private enforceGlobalCap(queue: Record<string, QueuedBatchItem>): void {
    let total = this.countPending(queue);
    if (total <= MAX_GLOBAL_QUEUED_EVENTS) return;
    // Evict oldest request rows from the largest visit entries first
    const entries = Object.values(queue).sort((a, b) => b.requests.length - a.requests.length);
    for (const entry of entries) {
      while (total > MAX_GLOBAL_QUEUED_EVENTS && entry.requests.length > 0) {
        entry.requests.shift();
        total -= 1;
      }
      if (total <= MAX_GLOBAL_QUEUED_EVENTS) break;
    }
  }

  private isConfigured(settings: PrivacySettings): boolean {
    return Boolean(
      settings.backendSyncEnabled &&
        settings.backendUrl &&
        settings.backendDeviceToken &&
        isAllowedBackendUrl(settings.backendUrl)
    );
  }

  async addObservation(
    settings: PrivacySettings,
    visit: SiteVisitRecord,
    requests: MonitoredRequestEvent[] = [],
    cookies: CookieMetadataRecord[] = [],
    detections: DetectionRecord[] = [],
    storageItems: BackendCookiePayload[] = []
  ): Promise<void> {
    if (!this.isConfigured(settings)) return;
    if (
      requests.length === 0 &&
      cookies.length === 0 &&
      detections.length === 0 &&
      storageItems.length === 0
    ) {
      return;
    }

    const pending = await this.enqueueOp(async () => {
      const queue = await this.loadQueue();
      const entry = queue[visit.visitId] ?? {
        visitId: visit.visitId,
        domain: visit.domain,
        pageUrlSanitized: visit.pageUrlSanitized,
        startedAt: visit.startedAt,
        requests: [],
        cookies: [],
        storageItems: [],
        detections: [],
      };
      if (!entry.storageItems) entry.storageItems = [];

      // Deduplicate requests by ID
      const existingReqIds = new Set(entry.requests.map((r) => r.id));
      for (const r of requests) {
        if (!existingReqIds.has(r.id)) {
          entry.requests.push(r);
          existingReqIds.add(r.id);
        }
      }

      // Deduplicate cookies by domain + unique redactedName tag
      for (const c of cookies) {
        const idx = entry.cookies.findIndex(
          (e) => e.domain === c.domain && e.redactedName === c.redactedName
        );
        if (idx >= 0) entry.cookies[idx] = c;
        else entry.cookies.push(c);
      }

      // Deduplicate storage metadata entries by storageType + redactedName
      for (const s of storageItems) {
        const idx = entry.storageItems.findIndex(
          (e) => e.storageType === s.storageType && e.redactedName === s.redactedName
        );
        if (idx >= 0) entry.storageItems[idx] = s;
        else entry.storageItems.push(s);
      }

      // Deduplicate detections by ID
      const existingDetIds = new Set(entry.detections.map((d) => d.id));
      for (const d of detections) {
        if (!existingDetIds.has(d.id)) {
          entry.detections.push(d);
          existingDetIds.add(d.id);
        }
      }

      queue[visit.visitId] = entry;
      this.enforceGlobalCap(queue);
      await chrome.storage.local.set({ [QUEUE_KEY]: queue });

      const count = this.countPending(queue);
      const currentStatus = await this.getStatus();
      await chrome.storage.local.set({
        [STATUS_KEY]: { ...currentStatus, pendingCount: count },
      });
      return count;
    });

    const retryMeta = await this.getRetryMeta();
    if (Date.now() < retryMeta.nextRetryAt) return;

    if (pending >= MAX_BATCH_TRIGGER) {
      void this.flush(() => Promise.resolve(settings));
    } else {
      this.scheduleFlush(() => Promise.resolve(settings));
    }
  }

  private scheduleFlush(getSettings: () => Promise<PrivacySettings>): void {
    if (this.flushTimer) return;
    this.flushTimer = setTimeout(() => {
      this.flushTimer = null;
      void this.flush(getSettings);
    }, FLUSH_DELAY_MS);
  }

  async verifyConnection(
    backendUrl: string,
    deviceToken: string,
    monitoringEnabled: boolean
  ): Promise<{ ok: boolean; deviceName?: string; error?: string }> {
    const base = backendUrl.trim().replace(/\/+$/, '');
    if (!isAllowedBackendUrl(base)) {
      return { ok: false, error: 'Backend URL must use HTTPS (or loopback HTTP).' };
    }
    try {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 8000);
      const res = await fetch(`${base}/api/v1/devices/status`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          'X-Device-Token': deviceToken.trim(),
        },
        body: JSON.stringify({
          monitoring_enabled: monitoringEnabled,
          extension_version: '0.2.0',
        }),
        signal: controller.signal,
      });
      clearTimeout(timeout);
      if (!res.ok) {
        return {
          ok: false,
          error: res.status === 401 ? 'Invalid or revoked device token' : `HTTP ${res.status}`,
        };
      }
      const data = (await res.json()) as { device_name?: string };
      return { ok: true, deviceName: data.device_name };
    } catch (err) {
      return { ok: false, error: err instanceof Error ? err.message : 'Backend unreachable' };
    }
  }

  async claimPairingCode(
    backendUrl: string,
    pairingCode: string
  ): Promise<{ ok: boolean; deviceToken?: string; deviceName?: string; error?: string }> {
    const base = backendUrl.trim().replace(/\/+$/, '');
    if (!isAllowedBackendUrl(base)) {
      return { ok: false, error: 'Backend URL must use HTTPS (or loopback HTTP).' };
    }
    try {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 8000);
      const res = await fetch(`${base}/api/v1/devices/claim`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pairing_code: pairingCode.trim() }),
        signal: controller.signal,
      });
      clearTimeout(timeout);
      if (!res.ok) {
        return {
          ok: false,
          error: res.status === 401 ? 'Pairing code expired or already used.' : `HTTP ${res.status}`,
        };
      }
      const data = (await res.json()) as { device_token?: string; device_name?: string };
      if (!data.device_token) return { ok: false, error: 'Invalid claim response.' };
      return { ok: true, deviceToken: data.device_token, deviceName: data.device_name };
    } catch (err) {
      return { ok: false, error: err instanceof Error ? err.message : 'Backend unreachable' };
    }
  }

  async backfillLocalVisits(
    getSettings: () => Promise<PrivacySettings>,
    visits: Record<string, SiteVisitRecord>
  ): Promise<SyncStatus> {
    const settings = await getSettings();
    if (!this.isConfigured(settings)) {
      return this.saveStatus({ state: 'unpaired', lastError: 'Not linked to dashboard.' });
    }

    for (const v of Object.values(visits)) {
      const reqs = v.recentRequests ?? [];
      const cookies = v.cookieSummary?.records ?? [];
      const dets = v.recentDetections ?? [];
      const storageItems: BackendCookiePayload[] = (v.storageSummary ?? []).flatMap((s) =>
        s.keyNamesSample.slice(0, 15).map((name) => ({
          domain: v.domain.slice(0, 255),
          storageType: s.storageType,
          redactedName: name.slice(0, 255),
          wasNameRedacted: name.includes('REDACTED'),
          isSecure: null,
          isHttpOnly: null,
          sameSite: null,
          isSession: s.storageType === 'session_storage',
          lifetimeDays: null,
          approxSizeBytes: Math.max(0, Math.round(s.approxTotalBytes / Math.max(1, s.keyCount))),
          observedAt: s.observedAt,
        }))
      );

      if (reqs.length === 0 && cookies.length === 0 && dets.length === 0 && storageItems.length === 0) {
        await this.enqueueOp(async () => {
          const queue = await this.loadQueue();
          if (!queue[v.visitId]) {
            queue[v.visitId] = {
              visitId: v.visitId,
              domain: v.domain,
              pageUrlSanitized: v.pageUrlSanitized,
              startedAt: v.startedAt,
              requests: [],
              cookies: [],
              storageItems: [],
              detections: [],
            };
            await chrome.storage.local.set({ [QUEUE_KEY]: queue });
          }
        });
      } else {
        await this.addObservation(settings, v, reqs, cookies, dets, storageItems);
      }
    }

    // Manual backfill bypasses backoff wait
    await this.setRetryMeta({ nextRetryAt: 0, consecutiveFailures: 0 });
    return this.flush(getSettings);
  }

  async flush(getSettings: () => Promise<PrivacySettings>): Promise<SyncStatus> {
    if (this.flushing) return this.getStatus();

    const startGen = this.generation;
    const initialSettings = await getSettings();
    if (!this.isConfigured(initialSettings)) {
      return this.saveStatus({ state: 'unpaired', lastError: null });
    }

    const retryMeta = await this.getRetryMeta();
    if (Date.now() < retryMeta.nextRetryAt) {
      return this.getStatus();
    }

    if (this.flushTimer) {
      clearTimeout(this.flushTimer);
      this.flushTimer = null;
    }

    this.flushing = true;
    await this.saveStatus({ state: 'syncing', lastError: null });

    let syncedNow = 0;
    let droppedPoisoned = 0;
    let lastError: string | null = null;
    let chunksSent = 0;

    try {
      while (chunksSent < MAX_CHUNKS_PER_FLUSH) {
        // Re-read fresh settings before EVERY chunk so unpair/revoke cancels immediately
        const settings = await getSettings();
        if (this.generation !== startGen || !this.isConfigured(settings)) {
          return this.getStatus();
        }

        const queue = await this.loadQueue();
        const entry = Object.values(queue)[0];
        if (!entry) break;

        const reqChunk = entry.requests.slice(0, CHUNK_SIZE);
        const cookieChunk = entry.cookies.slice(0, CHUNK_SIZE);
        const storageChunk = (entry.storageItems ?? []).slice(0, 60);
        const detChunk = entry.detections.slice(0, CHUNK_SIZE);

        const visitSnapshot: SiteVisitRecord = {
          visitId: entry.visitId,
          domain: entry.domain,
          pageUrlSanitized: entry.pageUrlSanitized,
          startedAt: entry.startedAt,
          lastUpdatedAt: new Date().toISOString(),
          thirdPartyRequestCount: 0,
          uniqueThirdPartyDomains: [],
          knownTrackerCount: 0,
          knownTrackerDomains: [],
          cookieSummary: {
            total: 0,
            thirdParty: 0,
            persistent: 0,
            insecure: 0,
            sameSiteNone: 0,
            redactedNames: 0,
            records: [],
          },
          storageSummary: [],
          recentDetections: [],
          risk: { score: 0, category: 'low', reasons: [], assessedAt: new Date().toISOString() },
        };

        const res = await this.apiClient.sendBatch(
          settings,
          visitSnapshot,
          reqChunk,
          cookieChunk,
          detChunk,
          storageChunk
        );
        chunksSent += 1;

        if (this.generation !== startGen) {
          return this.getStatus();
        }

        const removeSentChunk = async () => {
          const sentReqIds = new Set(reqChunk.map((r) => r.id));
          const sentDetIds = new Set(detChunk.map((d) => d.id));
          const sentCookieKeys = new Set(cookieChunk.map((c) => `${c.domain}|${c.redactedName}`));
          const sentStorageKeys = new Set(
            storageChunk.map((s) => `${s.storageType}|${s.redactedName}`)
          );

          await this.enqueueOp(async () => {
            const latest = await this.loadQueue();
            const cur = latest[entry.visitId];
            if (!cur) return;
            cur.requests = cur.requests.filter((r) => !sentReqIds.has(r.id));
            cur.detections = cur.detections.filter((d) => !sentDetIds.has(d.id));
            cur.cookies = cur.cookies.filter(
              (c) => !sentCookieKeys.has(`${c.domain}|${c.redactedName}`)
            );
            cur.storageItems = (cur.storageItems ?? []).filter(
              (s) => !sentStorageKeys.has(`${s.storageType}|${s.redactedName}`)
            );
            if (
              cur.requests.length === 0 &&
              cur.detections.length === 0 &&
              cur.cookies.length === 0 &&
              cur.storageItems.length === 0
            ) {
              delete latest[entry.visitId];
            }
            await chrome.storage.local.set({ [QUEUE_KEY]: latest });
          });
        };

        if (res.ok) {
          syncedNow +=
            reqChunk.length + cookieChunk.length + storageChunk.length + detChunk.length;
          await removeSentChunk();
          await this.setRetryMeta({ nextRetryAt: 0, consecutiveFailures: 0 });
          continue;
        }

        // Permanent auth failure: stop hammering & notify handler to pause sync
        if (res.status === 401 || res.status === 403) {
          lastError = res.error ?? 'Device token revoked or invalid. Please re-link.';
          if (this.onAuthInvalid) {
            await this.onAuthInvalid(lastError);
          }
          const pendingNow = this.countPending(await this.loadQueue());
          return this.saveStatus({
            state: 'error',
            pendingCount: pendingNow,
            lastError,
          });
        }

        // Poisoned payload (400 / 413 / 422): drop chunk so queue NEVER wedges permanently
        if (res.status === 400 || res.status === 413 || res.status === 422) {
          droppedPoisoned +=
            reqChunk.length + cookieChunk.length + storageChunk.length + detChunk.length;
          await removeSentChunk();
          lastError = `Dropped invalid batch chunk (${res.error}).`;
          continue;
        }

        // Transient failure (429 / 5xx / network): exponential backoff + Retry-After
        const meta = await this.getRetryMeta();
        const failures = meta.consecutiveFailures + 1;
        const backoffSec =
          res.retryAfterSeconds ?? Math.min(300, Math.pow(2, Math.min(failures, 6)) * 5);
        await this.setRetryMeta({
          nextRetryAt: Date.now() + backoffSec * 1000,
          consecutiveFailures: failures,
        });
        lastError = `${res.error ?? 'Sync failed'} (retrying in ${backoffSec}s)`;
        break;
      }

      const remainingQueue = await this.loadQueue();
      const pending = this.countPending(remainingQueue);
      const currentStatus = await this.getStatus();
      const updated = await this.saveStatus({
        state: lastError && droppedPoisoned === 0 ? 'error' : 'connected',
        pendingCount: pending,
        lastError,
        lastSyncAt:
          syncedNow > 0 || (!lastError && pending === 0)
            ? new Date().toISOString()
            : currentStatus.lastSyncAt,
        totalSyncedEvents: currentStatus.totalSyncedEvents + syncedNow,
      });

      if (syncedNow > 0 || !lastError) {
        this.onSyncComplete?.(updated);
      }
      return updated;
    } finally {
      this.flushing = false;
    }
  }

  async clearQueue(): Promise<void> {
    this.generation += 1;
    if (this.flushTimer) {
      clearTimeout(this.flushTimer);
      this.flushTimer = null;
    }
    await this.enqueueOp(async () => {
      await chrome.storage.local.remove([QUEUE_KEY, RETRY_KEY]);
      const current = await this.getStatus();
      await chrome.storage.local.set({
        [STATUS_KEY]: { ...current, pendingCount: 0 },
      });
    });
  }
}
