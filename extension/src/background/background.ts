import { TrackerDetector, validateNativeDataset } from '../intelligence/tracker-detector';
import {
  extractDomainFromUrl,
  isMonitorableUrl,
  sanitizeUrl,
} from '../shared/domain-utils';
import { isAllowedBackendUrl, isDomainPaused } from '../shared/privacy-settings';
import type { DetectionRecord, RuntimeMessage, SyncStatus } from '../shared/types';
import { analyzeSiteCookies } from './cookie-analyzer';
import { NotificationManager } from './notification-manager';
import { analyzeWebRequest } from './request-monitor';
import { StorageManager } from './storage-manager';
import { SyncQueue } from './sync-queue';

const ALARM_TRACKER_REFRESH = 'privacytrace_tracker_refresh';
const ALARM_RETENTION_CLEANUP = 'privacytrace_retention_cleanup';
const ALARM_SYNC_FLUSH = 'privacytrace_sync_flush';
const DEFAULT_DASHBOARD_URL = 'http://127.0.0.1:5173';
const ALLOWED_DASHBOARD_ORIGINS = new Set(['http://127.0.0.1:5173', 'http://localhost:5173']);

const storage = new StorageManager();
const detector = new TrackerDetector();
const notifications = new NotificationManager(storage);

async function broadcastSyncToDashboardTabs(syncStatus: SyncStatus): Promise<void> {
  try {
    const tabs = await chrome.tabs.query({
      url: ['http://127.0.0.1:5173/*', 'http://localhost:5173/*'],
    });
    for (const tab of tabs) {
      if (tab.id) {
        void chrome.tabs
          .sendMessage(tab.id, { type: 'SYNC_BROADCAST', syncStatus })
          .catch(() => undefined);
      }
    }
  } catch {
    // Ignore if no dashboard tabs open
  }
}

const syncQueue = new SyncQueue(
  (status) => {
    void broadcastSyncToDashboardTabs(status);
  },
  async (_reason) => {
    // Pause syncing automatically on HTTP 401/403 so we never hammer revoked credentials
    await storage.updateSettings({ backendSyncEnabled: false });
  }
);

const getSettings = () => storage.getSettings();
const recentNavMap = new Map<string, number>();

let detectorReadyPromise: Promise<void> | null = null;
const cookieScanTimers = new Map<string, ReturnType<typeof setTimeout>>();

async function ensureDetectorReady(): Promise<void> {
  if (detector.getStatus().entryCount > 0) return;
  if (detectorReadyPromise) return detectorReadyPromise;

  detectorReadyPromise = (async () => {
    const cached = await storage.getCachedTrackerDataset();
    if (cached && cached.trackers.length > 0) {
      detector.loadDataset(cached);
      return;
    }
    const seedUrl = chrome.runtime.getURL('data/trackers.json');
    const resp = await fetch(seedUrl);
    const raw = await resp.json();
    const dataset = validateNativeDataset(raw);
    if (dataset) {
      detector.loadDataset(dataset);
      await storage.saveTrackerDataset(dataset, detector.getStatus());
    }
  })().finally(() => {
    detectorReadyPromise = null;
  });

  return detectorReadyPromise;
}

function isExtensionPageSender(sender: chrome.runtime.MessageSender): boolean {
  return sender.id === chrome.runtime.id && !sender.tab;
}

function isAllowedDashboardSender(sender: chrome.runtime.MessageSender): boolean {
  if (sender.id !== chrome.runtime.id || !sender.tab || !sender.url) return false;
  try {
    return ALLOWED_DASHBOARD_ORIGINS.has(new URL(sender.url).origin);
  } catch {
    return false;
  }
}

function ensureAlarms(): void {
  chrome.alarms.get(ALARM_TRACKER_REFRESH, (a) => {
    if (!a) chrome.alarms.create(ALARM_TRACKER_REFRESH, { periodInMinutes: 60 * 24 });
  });
  chrome.alarms.get(ALARM_RETENTION_CLEANUP, (a) => {
    if (!a) chrome.alarms.create(ALARM_RETENTION_CLEANUP, { periodInMinutes: 60 * 12 });
  });
  chrome.alarms.get(ALARM_SYNC_FLUSH, (a) => {
    if (!a) chrome.alarms.create(ALARM_SYNC_FLUSH, { periodInMinutes: 1 });
  });
}

async function resolveFirstPartyContext(
  tabId: number
): Promise<{ domain: string; visitId: string; origin: string } | null> {
  if (tabId < 0) return null;
  try {
    const tab = await chrome.tabs.get(tabId);
    if (!isMonitorableUrl(tab.url)) return null;
    const origin = new URL(tab.url).origin;
    const cached = await storage.getTabContext(tabId);
    if (cached) return { ...cached, origin };
    const domain = extractDomainFromUrl(tab.url);
    if (!domain) return null;
    const visit = await storage.recordNavigation(domain, sanitizeUrl(tab.url));
    await storage.setTabDomain(tabId, domain, visit.visitId);
    return { domain, visitId: visit.visitId, origin };
  } catch {
    return null;
  }
}

function scheduleCookieScan(siteDomain: string, thirdPartyDomains: string[]): void {
  const existing = cookieScanTimers.get(siteDomain);
  if (existing) clearTimeout(existing);

  const timer = setTimeout(async () => {
    cookieScanTimers.delete(siteDomain);
    const settings = await storage.getSettings();
    if (!settings.monitoringEnabled || isDomainPaused(siteDomain, settings)) return;

    const cookies = await analyzeSiteCookies(siteDomain, thirdPartyDomains);
    const updatedVisit = await storage.updateCookies(siteDomain, cookies);
    if (settings.backendSyncEnabled) {
      void syncQueue.addObservation(settings, updatedVisit, [], cookies, []);
    }
  }, 900);

  cookieScanTimers.set(siteDomain, timer);
}

async function handleNavigation(tabId: number, rawUrl: string): Promise<void> {
  if (!isMonitorableUrl(rawUrl)) return;
  const domain = extractDomainFromUrl(rawUrl);
  if (!domain) return;

  // Debounce duplicate main_frame / tabs.onUpdated / tabs.onActivated fires within 2.5s
  const navKey = `${tabId}|${domain}`;
  const now = Date.now();
  const prev = recentNavMap.get(navKey) ?? 0;
  if (now - prev < 2500) return;
  recentNavMap.set(navKey, now);

  const settings = await storage.getSettings();
  if (!settings.monitoringEnabled || isDomainPaused(domain, settings)) return;

  await ensureDetectorReady();
  const visit = await storage.recordNavigation(domain, sanitizeUrl(rawUrl));
  await storage.setTabDomain(tabId, domain, visit.visitId);
  scheduleCookieScan(domain, visit.uniqueThirdPartyDomains);
}

async function refreshTrackerList(): Promise<{
  ok: boolean;
  entryCount: number;
  version: string;
  error?: string;
}> {
  await ensureDetectorReady();
  const settings = await storage.getSettings();
  const result = await detector.fetchAndMergeFromUrl(settings.trackerListUpdateUrl);
  const status = detector.getStatus();

  if (result.ok && result.dataset) {
    await storage.saveTrackerDataset(result.dataset, status);
    return { ok: true, entryCount: status.entryCount, version: status.listVersion };
  }
  await storage.saveTrackerDataset(
    (await storage.getCachedTrackerDataset()) ?? {
      schema_version: '1.0.0',
      source_list: status.sourceList,
      list_version: status.listVersion,
      trackers: [],
    },
    status
  );
  return {
    ok: false,
    entryCount: status.entryCount,
    version: status.listVersion,
    error: result.error,
  };
}

// ---------- Lifecycle & Alarms ----------

ensureAlarms();

chrome.runtime.onInstalled.addListener(() => {
  void ensureDetectorReady();
  ensureAlarms();
});

chrome.runtime.onStartup.addListener(() => {
  void ensureDetectorReady();
  ensureAlarms();
  void storage.getSettings().then((s) => {
    if (s.backendSyncEnabled) void syncQueue.flush(getSettings);
  });
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === ALARM_TRACKER_REFRESH) {
    void refreshTrackerList();
  } else if (alarm.name === ALARM_RETENTION_CLEANUP) {
    void storage.pruneExpiredData();
  } else if (alarm.name === ALARM_SYNC_FLUSH) {
    void syncQueue.flush(getSettings);
  }
});

// ---------- Tab & Navigation Tracking ----------

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.url) {
    void handleNavigation(tabId, changeInfo.url);
  } else if (changeInfo.status === 'complete' && tab.url) {
    void handleNavigation(tabId, tab.url);
  }
});

chrome.tabs.onActivated.addListener(({ tabId }) => {
  void (async () => {
    try {
      const tab = await chrome.tabs.get(tabId);
      if (tab.url && isMonitorableUrl(tab.url)) {
        await handleNavigation(tabId, tab.url);
      }
    } catch {
      // Tab closed before lookup
    }
  })();
});

chrome.tabs.onRemoved.addListener((tabId) => {
  void storage.removeTabContext(tabId);
});

// ---------- Real-Time WebRequest Metadata Monitoring ----------

chrome.webRequest.onBeforeRequest.addListener(
  (details) => {
    if (details.tabId < 0 || !isMonitorableUrl(details.url)) return;

    void (async () => {
      const settings = await storage.getSettings();
      if (!settings.monitoringEnabled) return;

      await ensureDetectorReady();

      if (details.type === 'main_frame') {
        await handleNavigation(details.tabId, details.url);
        return;
      }

      const context = await resolveFirstPartyContext(details.tabId);
      if (!context || isDomainPaused(context.domain, settings)) return;

      // Skip monitoring local PrivacyTrace dashboard itself
      if (context.domain === '127.0.0.1' || context.domain === 'localhost') return;

      const analyzed = await analyzeWebRequest(details, context.domain, context.visitId, detector);
      if (!analyzed) return;

      const updatedVisit = await storage.recordRequestObservation({
        siteDomain: context.domain,
        pageUrlSanitized: `${context.origin}/`,
        destinationDomain: analyzed.event.destinationDomain,
        isThirdParty: analyzed.event.isThirdParty,
        trackerDomain: analyzed.event.trackerMatch ? analyzed.event.destinationDomain : null,
        requestEvent: analyzed.event,
        detection: analyzed.detection,
      });

      if (analyzed.event.isThirdParty) {
        scheduleCookieScan(context.domain, updatedVisit.uniqueThirdPartyDomains);
      }

      if (settings.backendSyncEnabled && analyzed.event.isThirdParty) {
        void syncQueue.addObservation(
          settings,
          updatedVisit,
          [analyzed.event],
          [],
          analyzed.detection ? [analyzed.detection] : []
        );
      }

      if (analyzed.detection) {
        await notifications.maybeNotify(analyzed.detection, settings);
      }
    })();
  },
  { urls: ['http://*/*', 'https://*/*'] }
);

// ---------- Strict Sender-Validated Message Router ----------

chrome.runtime.onMessage.addListener((message: RuntimeMessage, sender, sendResponse) => {
  void (async () => {
    if (sender.id !== chrome.runtime.id) {
      sendResponse({ ok: false, error: 'Unauthorized sender.' });
      return;
    }

    await ensureDetectorReady();
    const isExtPage = isExtensionPageSender(sender);
    const isDashboard = isAllowedDashboardSender(sender);

    switch (message.type) {
      // Privileged extension-page-only messages
      case 'GET_POPUP_STATE':
      case 'SET_MONITORING':
      case 'TOGGLE_PAUSE_DOMAIN':
      case 'UPDATE_SETTINGS':
      case 'UNPAIR_EXTENSION':
      case 'CLEAR_ALL_DATA':
      case 'REFRESH_TRACKER_LIST':
      case 'RESCAN_CURRENT_TAB':
      case 'OPEN_DASHBOARD':
      case 'PAIR_EXTENSION': {
        if (!isExtPage) {
          sendResponse({ ok: false, error: 'Privileged action allowed from extension popup only.' });
          return;
        }
        break;
      }

      // Bridge-allowed messages (dashboard OR extension page)
      case 'GET_SYNC_STATUS':
      case 'SYNC_NOW':
      case 'CLAIM_PAIRING_CODE': {
        if (!isExtPage && !isDashboard) {
          sendResponse({ ok: false, error: 'Unauthorized origin for sync bridge.' });
          return;
        }
        break;
      }

      case 'CONTENT_TELEMETRY':
        break;

      default:
        sendResponse({ ok: false, error: 'Unsupported message type.' });
        return;
    }

    switch (message.type) {
      case 'GET_POPUP_STATE': {
        const settings = await storage.getSettings();
        const trackerStatus = detector.getStatus();
        const syncStatus = await syncQueue.getStatus();
        const [activeTab] = await chrome.tabs.query({ active: true, currentWindow: true });
        const domain = activeTab?.url ? extractDomainFromUrl(activeTab.url) : null;
        const visit = domain ? await storage.getVisitByDomain(domain) : null;
        const allVisits = await storage.getAllVisits();
        // Never expose stored plaintext token back to popup DOM
        const safeSettings = {
          ...settings,
          hasDeviceToken: Boolean(settings.backendDeviceToken),
          backendDeviceToken: '',
        };
        sendResponse({
          ok: true,
          activeDomain: domain,
          isMonitorable: Boolean(domain),
          isDomainPaused: domain ? isDomainPaused(domain, settings) : false,
          settings: safeSettings,
          trackerStatus,
          syncStatus,
          visit,
          totalSitesMonitored: Object.keys(allVisits).length,
        });
        break;
      }

      case 'GET_SYNC_STATUS': {
        const settings = await storage.getSettings();
        const syncStatus = await syncQueue.getStatus();
        const allVisits = await storage.getAllVisits();
        sendResponse({
          ok: true,
          backendSyncEnabled: settings.backendSyncEnabled,
          syncStatus,
          localSitesCount: Object.keys(allVisits).length,
        });
        break;
      }

      case 'CLAIM_PAIRING_CODE': {
        if (!isAllowedBackendUrl(message.backendUrl)) {
          sendResponse({ ok: false, error: 'Invalid backend URL.' });
          break;
        }
        const current = await storage.getSettings();
        if (current.backendSyncEnabled && current.backendDeviceToken && !message.allowReplace) {
          sendResponse({
            ok: false,
            error: 'Extension is already paired. Unlink first to pair a different account.',
          });
          break;
        }
        const claimed = await syncQueue.claimPairingCode(message.backendUrl, message.pairingCode);
        if (!claimed.ok || !claimed.deviceToken) {
          const st = await syncQueue.saveStatus({
            state: 'error',
            lastError: claimed.error ?? 'Pairing code rejected.',
          });
          sendResponse({ ok: false, error: claimed.error, syncStatus: st });
          break;
        }
        await storage.updateSettings({
          backendUrl: message.backendUrl,
          backendDeviceToken: claimed.deviceToken,
          backendSyncEnabled: true,
        });
        await syncQueue.saveStatus({
          state: 'connected',
          lastError: null,
          pairedDeviceName: claimed.deviceName ?? 'Chrome Extension',
        });
        const allVisits = await storage.getAllVisits();
        const syncStatus = await syncQueue.backfillLocalVisits(getSettings, allVisits);
        sendResponse({ ok: true, syncStatus });
        break;
      }

      case 'PAIR_EXTENSION': {
        if (!isAllowedBackendUrl(message.backendUrl)) {
          const st = await syncQueue.saveStatus({
            state: 'error',
            lastError: 'Backend URL must use HTTPS (or loopback HTTP).',
          });
          sendResponse({ ok: false, error: st.lastError, syncStatus: st });
          break;
        }
        const curSettings = await storage.getSettings();
        const verify = await syncQueue.verifyConnection(
          message.backendUrl,
          message.deviceToken,
          curSettings.monitoringEnabled
        );
        if (!verify.ok) {
          const st = await syncQueue.saveStatus({
            state: 'error',
            lastError: verify.error ?? 'Pairing failed',
          });
          sendResponse({ ok: false, error: verify.error, syncStatus: st });
          break;
        }
        await storage.updateSettings({
          backendUrl: message.backendUrl,
          backendDeviceToken: message.deviceToken,
          backendSyncEnabled: true,
        });
        await syncQueue.saveStatus({
          state: 'connected',
          lastError: null,
          pairedDeviceName: message.deviceName ?? verify.deviceName ?? 'Chrome Extension',
        });
        const allVisits = await storage.getAllVisits();
        const syncStatus = await syncQueue.backfillLocalVisits(getSettings, allVisits);
        sendResponse({ ok: true, syncStatus });
        break;
      }

      case 'UNPAIR_EXTENSION': {
        await storage.updateSettings({
          backendSyncEnabled: false,
          backendDeviceToken: '',
        });
        await syncQueue.clearQueue();
        const syncStatus = await syncQueue.saveStatus({
          state: 'unpaired',
          lastError: null,
          pairedDeviceName: null,
        });
        void broadcastSyncToDashboardTabs(syncStatus);
        sendResponse({ ok: true, syncStatus });
        break;
      }

      case 'SYNC_NOW': {
        const settings = await storage.getSettings();
        if (!settings.backendSyncEnabled) {
          sendResponse({ ok: false, error: 'Extension is not linked to the dashboard yet.' });
          break;
        }
        const allVisits = await storage.getAllVisits();
        const syncStatus = await syncQueue.backfillLocalVisits(getSettings, allVisits);
        sendResponse({ ok: syncStatus.state !== 'error', syncStatus, error: syncStatus.lastError });
        break;
      }

      case 'OPEN_DASHBOARD': {
        await chrome.tabs.create({ url: DEFAULT_DASHBOARD_URL });
        sendResponse({ ok: true });
        break;
      }

      case 'SET_MONITORING': {
        const updated = await storage.updateSettings({ monitoringEnabled: message.enabled });
        sendResponse({ ok: true, settings: updated });
        break;
      }

      case 'TOGGLE_PAUSE_DOMAIN': {
        const settings = await storage.getSettings();
        const domain = message.domain.trim().toLowerCase();
        const exists = settings.pausedDomains.includes(domain);
        const pausedDomains = exists
          ? settings.pausedDomains.filter((d) => d !== domain)
          : [...settings.pausedDomains, domain];
        const updated = await storage.updateSettings({ pausedDomains });
        sendResponse({ ok: true, settings: updated, isDomainPaused: !exists });
        break;
      }

      case 'UPDATE_SETTINGS': {
        const updated = await storage.updateSettings(message.patch);
        sendResponse({ ok: true, settings: updated });
        break;
      }

      case 'REFRESH_TRACKER_LIST': {
        const result = await refreshTrackerList();
        sendResponse(result);
        break;
      }

      case 'RESCAN_CURRENT_TAB': {
        const [activeTab] = await chrome.tabs.query({ active: true, currentWindow: true });
        const domain = activeTab?.url ? extractDomainFromUrl(activeTab.url) : null;
        if (activeTab?.id && activeTab.url && domain) {
          await handleNavigation(activeTab.id, activeTab.url);
          const visit = await storage.getVisitByDomain(domain);
          const cookies = await analyzeSiteCookies(domain, visit?.uniqueThirdPartyDomains ?? []);
          const refreshed = await storage.updateCookies(domain, cookies);
          const settings = await storage.getSettings();
          if (settings.backendSyncEnabled) {
            await syncQueue.addObservation(settings, refreshed, [], cookies, []);
            void syncQueue.flush(getSettings);
          }
          sendResponse({ ok: true, visit: refreshed });
        } else {
          sendResponse({ ok: false, error: 'Active tab is not a monitorable HTTP/HTTPS page.' });
        }
        break;
      }

      case 'CLEAR_ALL_DATA': {
        await storage.clearAllTelemetry();
        await syncQueue.clearQueue();
        sendResponse({ ok: true });
        break;
      }

      case 'CONTENT_TELEMETRY': {
        if (!sender.tab?.url || !isMonitorableUrl(sender.tab.url)) {
          sendResponse({ ok: false });
          break;
        }
        const siteDomain = extractDomainFromUrl(sender.tab.url);
        if (!siteDomain || siteDomain === '127.0.0.1' || siteDomain === 'localhost') {
          sendResponse({ ok: false });
          break;
        }
        const settings = await storage.getSettings();
        if (!settings.monitoringEnabled || isDomainPaused(siteDomain, settings)) {
          sendResponse({ ok: false });
          break;
        }

        const detections: DetectionRecord[] = [];
        const now = new Date().toISOString();

        for (const s of message.storage) {
          if (s.suspiciousKeyCount > 0) {
            detections.push({
              id: crypto.randomUUID(),
              ruleCode: `STORAGE_KEYS_${s.storageType.toUpperCase()}`,
              siteDomain,
              destinationDomain: siteDomain,
              trackerName: null,
              category: 'storage',
              detectionSource: 'content_script_metadata',
              evidenceLevel: 'data_storage_confirmed',
              riskCategory: 'low',
              summary: `${s.suspiciousKeyCount} tracking-style key name(s) detected in ${s.storageType} (values never read).`,
              timestamp: now,
            });
          }
        }

        for (const hint of message.pixelHints.slice(0, 5)) {
          const match = detector.matchDomain(hint.destinationDomain);
          detections.push({
            id: crypto.randomUUID(),
            ruleCode: 'DOM_TRACKING_PIXEL_1X1',
            siteDomain,
            destinationDomain: hint.destinationDomain,
            trackerName: match?.name ?? null,
            category: match?.category ?? 'analytics',
            detectionSource: 'dom_pixel_observer',
            evidenceLevel: 'tracking_detected',
            riskCategory: match && match.severity >= 8 ? 'high' : 'medium',
            summary: `Hidden ${hint.width}x${hint.height} image element loading from ${hint.destinationDomain}.`,
            timestamp: hint.observedAt,
          });
        }

        const updatedVisit = await storage.updateStorageSummary(
          siteDomain,
          message.storage,
          detections
        );
        if (settings.backendSyncEnabled && detections.length > 0) {
          void syncQueue.addObservation(settings, updatedVisit, [], [], detections);
        }
        sendResponse({ ok: true });
        break;
      }

      default:
        sendResponse({ ok: false, error: 'Unsupported message type.' });
    }
  })().catch((err) => {
    sendResponse({ ok: false, error: err instanceof Error ? err.message : 'Internal error' });
  });

  return true;
});
