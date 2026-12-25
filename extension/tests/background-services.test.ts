import { beforeEach, describe, expect, it, vi } from 'vitest';
import { NotificationManager } from '../src/background/notification-manager';
import { StorageManager } from '../src/background/storage-manager';
import { DEFAULT_PRIVACY_SETTINGS } from '../src/shared/privacy-settings';
import type { DetectionRecord } from '../src/shared/types';

function createMemoryChromeStorage() {
  const store = new Map<string, unknown>();
  const api = {
    get: vi.fn(async (key?: string | string[]) => {
      if (!key) return Object.fromEntries(store.entries());
      if (typeof key === 'string') return { [key]: store.get(key) };
      const out: Record<string, unknown> = {};
      for (const k of key) out[k] = store.get(k);
      return out;
    }),
    set: vi.fn(async (obj: Record<string, unknown>) => {
      for (const [k, v] of Object.entries(obj)) store.set(k, v);
    }),
    remove: vi.fn(async (keys: string | string[]) => {
      const list = Array.isArray(keys) ? keys : [keys];
      for (const k of list) store.delete(k);
    }),
  };
  return api;
}

describe('StorageManager & NotificationManager', () => {
  let localApi: ReturnType<typeof createMemoryChromeStorage>;
  let sessionApi: ReturnType<typeof createMemoryChromeStorage>;
  let createNotification: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    localApi = createMemoryChromeStorage();
    sessionApi = createMemoryChromeStorage();
    createNotification = vi.fn(async () => 'notif-1');

    (globalThis as unknown as { chrome: unknown }).chrome = {
      storage: { local: localApi, session: sessionApi },
      notifications: { create: createNotification },
      runtime: { getURL: (p: string) => `chrome-extension://test/${p}` },
    };
  });

  it('persists visits & detections across StorageManager instances (SW restart simulation)', async () => {
    const sm1 = new StorageManager();
    await sm1.recordNavigation('example.com', 'https://example.com/');
    await sm1.recordRequestObservation({
      siteDomain: 'example.com',
      pageUrlSanitized: 'https://example.com/',
      destinationDomain: 'doubleclick.net',
      isThirdParty: true,
      trackerDomain: 'doubleclick.net',
      detection: {
        id: 'd1',
        ruleCode: 'KNOWN_TRACKER_ADVERTISING',
        siteDomain: 'example.com',
        destinationDomain: 'doubleclick.net',
        trackerName: 'Google DoubleClick',
        category: 'advertising',
        detectionSource: 'seed',
        evidenceLevel: 'tracking_detected',
        riskCategory: 'high',
        summary: 'Ad tracker observed.',
        timestamp: new Date().toISOString(),
      },
    });

    // Fresh instance simulates MV3 service worker restart with zero in-memory state
    const sm2 = new StorageManager();
    const visit = await sm2.getVisitByDomain('example.com');
    expect(visit).not.toBeNull();
    expect(visit!.thirdPartyRequestCount).toBe(1);
    expect(visit!.knownTrackerDomains).toEqual(['doubleclick.net']);
    expect(visit!.recentDetections.length).toBe(1);
  });

  it('deduplicates notifications and respects threshold settings', async () => {
    const storage = new StorageManager();
    const manager = new NotificationManager(storage);

    const medDetection: DetectionRecord = {
      id: 'd1',
      ruleCode: 'KNOWN_TRACKER_ANALYTICS',
      siteDomain: 'example.com',
      destinationDomain: 'google-analytics.com',
      trackerName: 'Google Analytics',
      category: 'analytics',
      detectionSource: 'seed',
      evidenceLevel: 'tracking_detected',
      riskCategory: 'medium',
      summary: 'Analytics tracker.',
      timestamp: new Date().toISOString(),
    };

    // High-only threshold blocks medium detection
    expect(
      await manager.maybeNotify(medDetection, { ...DEFAULT_PRIVACY_SETTINGS, alertThreshold: 'high' })
    ).toBe(false);

    // Medium threshold fires once, then deduplicates second identical alert
    const medSettings = { ...DEFAULT_PRIVACY_SETTINGS, alertThreshold: 'medium' as const };
    expect(await manager.maybeNotify(medDetection, medSettings)).toBe(true);
    expect(await manager.maybeNotify(medDetection, medSettings)).toBe(false);
    expect(createNotification).toHaveBeenCalledTimes(1);
  });
});
