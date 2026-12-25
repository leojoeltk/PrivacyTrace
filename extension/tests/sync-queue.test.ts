import { beforeEach, describe, expect, it, vi } from 'vitest';
import { SyncQueue } from '../src/background/sync-queue';
import { DEFAULT_PRIVACY_SETTINGS, isAllowedBackendUrl } from '../src/shared/privacy-settings';
import type { SiteVisitRecord } from '../src/shared/types';

function makeMemoryStorage() {
  const map = new Map<string, unknown>();
  return {
    get: vi.fn(async (key?: string | string[]) => {
      if (!key) return Object.fromEntries(map.entries());
      if (typeof key === 'string') return { [key]: map.get(key) };
      const out: Record<string, unknown> = {};
      for (const k of key) out[k] = map.get(k);
      return out;
    }),
    set: vi.fn(async (obj: Record<string, unknown>) => {
      for (const [k, v] of Object.entries(obj)) map.set(k, v);
    }),
    remove: vi.fn(async (keys: string | string[]) => {
      const list = Array.isArray(keys) ? keys : [keys];
      for (const k of list) map.delete(k);
    }),
  };
}

function makeVisit(id: string, domain: string): SiteVisitRecord {
  return {
    visitId: id,
    domain,
    pageUrlSanitized: `https://${domain}/`,
    startedAt: new Date().toISOString(),
    lastUpdatedAt: new Date().toISOString(),
    thirdPartyRequestCount: 1,
    uniqueThirdPartyDomains: ['googlesyndication.com'],
    knownTrackerCount: 1,
    knownTrackerDomains: ['googlesyndication.com'],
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
    recentRequests: [
      {
        id: `req-${id}`,
        tabId: 1,
        visitId: id,
        firstPartyDomain: domain,
        destinationDomain: 'pagead2.googlesyndication.com',
        sanitizedUrl: 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js',
        initiatorDomain: domain,
        resourceType: 'script',
        httpMethod: 'GET',
        isThirdParty: true,
        isPixelHeuristic: false,
        queryParamNames: [],
        identifierIndicators: [],
        trackerMatch: null,
        evidenceLevel: 'tracking_detected',
        timestamp: new Date().toISOString(),
      },
    ],
    recentDetections: [],
    risk: { score: 40, category: 'medium', reasons: [], assessedAt: new Date().toISOString() },
  };
}

describe('SyncQueue & URL Security', () => {
  beforeEach(() => {
    (globalThis as unknown as { chrome: unknown }).chrome = {
      storage: { local: makeMemoryStorage() },
    };
  });

  it('strictly rejects spoofed localhost, credentialed URLs, and remote HTTP', () => {
    expect(isAllowedBackendUrl('http://127.0.0.1:8000')).toBe(true);
    expect(isAllowedBackendUrl('http://localhost:8000')).toBe(true);
    expect(isAllowedBackendUrl('https://privacytrace.example.com')).toBe(true);

    expect(isAllowedBackendUrl('http://localhost.attacker.example')).toBe(false);
    expect(isAllowedBackendUrl('http://127.0.0.1.attacker.example')).toBe(false);
    expect(isAllowedBackendUrl('http://127.0.0.1@attacker.example')).toBe(false);
    expect(isAllowedBackendUrl('http://remote.example.com:8000')).toBe(false);
    expect(isAllowedBackendUrl('javascript:alert(1)')).toBe(false);
  });

  it('batches & backfills existing local visits and clears queue on success', async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ ok: true }), { status: 202 }));
    vi.stubGlobal('fetch', fetchMock);

    const onDone = vi.fn();
    const queue = new SyncQueue(onDone);
    const settings = {
      ...DEFAULT_PRIVACY_SETTINGS,
      backendSyncEnabled: true,
      backendUrl: 'http://127.0.0.1:8000',
      backendDeviceToken: 'ptd_test_token',
    };

    const status = await queue.backfillLocalVisits(() => Promise.resolve(settings), {
      'poki.com': makeVisit('v-poki', 'poki.com'),
    });
    expect(status.state).toBe('connected');
    expect(status.pendingCount).toBe(0);
    expect(status.totalSyncedEvents).toBe(1);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(onDone).toHaveBeenCalledTimes(1);
    vi.unstubAllGlobals();
  });

  it('drops poisoned HTTP 422 chunk instead of wedging subsequent visits', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response('Unprocessable', { status: 422 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 202 }));
    vi.stubGlobal('fetch', fetchMock);

    const queue = new SyncQueue();
    const settings = {
      ...DEFAULT_PRIVACY_SETTINGS,
      backendSyncEnabled: true,
      backendUrl: 'http://127.0.0.1:8000',
      backendDeviceToken: 'ptd_test_token',
    };

    const status = await queue.backfillLocalVisits(() => Promise.resolve(settings), {
      'bad.example.com': makeVisit('v-bad', 'bad.example.com'),
      'good.example.com': makeVisit('v-good', 'good.example.com'),
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(status.pendingCount).toBe(0);
    expect(status.totalSyncedEvents).toBe(1);
    vi.unstubAllGlobals();
  });

  it('invokes auth-invalid callback and stops retrying on HTTP 401', async () => {
    const fetchMock = vi.fn(async () => new Response('Unauthorized', { status: 401 }));
    vi.stubGlobal('fetch', fetchMock);

    const onAuthInvalid = vi.fn(async () => undefined);
    const queue = new SyncQueue(undefined, onAuthInvalid);
    const settings = {
      ...DEFAULT_PRIVACY_SETTINGS,
      backendSyncEnabled: true,
      backendUrl: 'http://127.0.0.1:8000',
      backendDeviceToken: 'ptd_revoked',
    };

    const status = await queue.backfillLocalVisits(() => Promise.resolve(settings), {
      'poki.com': makeVisit('v-1', 'poki.com'),
      'other.com': makeVisit('v-2', 'other.com'),
    });
    expect(status.state).toBe('error');
    expect(onAuthInvalid).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    vi.unstubAllGlobals();
  });

  it('retains queued events safely with backoff when backend is unreachable', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => {
      throw new Error('Network down');
    }));

    const queue = new SyncQueue();
    const settings = {
      ...DEFAULT_PRIVACY_SETTINGS,
      backendSyncEnabled: true,
      backendUrl: 'http://127.0.0.1:8000',
      backendDeviceToken: 'ptd_test_token',
    };

    const status = await queue.backfillLocalVisits(() => Promise.resolve(settings), {
      'poki.com': makeVisit('v-net', 'poki.com'),
    });
    expect(status.state).toBe('error');
    expect(status.pendingCount).toBe(1);
    expect(status.lastError).toContain('Network down');
    vi.unstubAllGlobals();
  });
});
