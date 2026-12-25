import { DEFAULT_PRIVACY_SETTINGS, sanitizeSettingsPatch } from '../shared/privacy-settings';
import type {
  CookieMetadataRecord,
  DetectionRecord,
  MonitoredRequestEvent,
  PrivacySettings,
  RiskAssessment,
  RiskReason,
  SiteVisitRecord,
  StorageKeySummary,
  TrackerDataset,
  TrackerListStatus,
} from '../shared/types';

const STORAGE_KEYS = {
  settings: 'pt_settings',
  visitsByDomain: 'pt_visits_by_domain',
  tabVisits: 'pt_tab_visits',
  trackerDataset: 'pt_tracker_dataset',
  trackerStatus: 'pt_tracker_status',
  notificationHistory: 'pt_notification_history',
} as const;

/**
 * Pure, explainable local rule-based risk calculation (0..100).
 * Never treats a plain unknown third-party request as personal data sharing.
 */
export function computeLocalRisk(visit: Omit<SiteVisitRecord, 'risk'>): RiskAssessment {
  const reasons: RiskReason[] = [];
  let score = 0;

  const trackerCount = visit.knownTrackerDomains.length;
  if (trackerCount > 0) {
    const pts = Math.min(35, trackerCount * 10);
    score += pts;
    reasons.push({
      code: 'KNOWN_TRACKERS',
      description: `${trackerCount} known tracker domain(s) detected on this site.`,
      points: pts,
    });
  }

  const tpDomainCount = visit.uniqueThirdPartyDomains.length;
  if (tpDomainCount >= 8) {
    score += 10;
    reasons.push({
      code: 'HIGH_3P_FANOUT',
      description: `Communicates with ${tpDomainCount} unique third-party domains (fan-out observation only).`,
      points: 10,
    });
  } else if (tpDomainCount >= 4) {
    score += 5;
    reasons.push({
      code: 'MODERATE_3P_FANOUT',
      description: `Communicates with ${tpDomainCount} unique third-party domains.`,
      points: 5,
    });
  }

  if (visit.cookieSummary.thirdParty > 0) {
    const pts = Math.min(15, visit.cookieSummary.thirdParty * 5);
    score += pts;
    reasons.push({
      code: 'THIRD_PARTY_COOKIES',
      description: `${visit.cookieSummary.thirdParty} third-party cookie(s) metadata observed.`,
      points: pts,
    });
  }

  if (visit.cookieSummary.sameSiteNone > 0) {
    const pts = Math.min(10, visit.cookieSummary.sameSiteNone * 4);
    score += pts;
    reasons.push({
      code: 'CROSS_SITE_SAMESITE_NONE',
      description: `${visit.cookieSummary.sameSiteNone} cookie(s) allow cross-site transmission (SameSite=None).`,
      points: pts,
    });
  }

  if (visit.cookieSummary.insecure > 0) {
    const pts = Math.min(10, visit.cookieSummary.insecure * 3);
    score += pts;
    reasons.push({
      code: 'INSECURE_COOKIES',
      description: `${visit.cookieSummary.insecure} cookie(s) lack the Secure flag.`,
      points: pts,
    });
  }

  const hasPotentialPii = visit.recentDetections.some(
    (d) => d.evidenceLevel === 'potential_pii_transmission'
  );
  const hasConfirmedPii = visit.recentDetections.some(
    (d) => d.evidenceLevel === 'confirmed_pii_transmission'
  );

  if (hasConfirmedPii) {
    score += 45;
    reasons.push({
      code: 'CONFIRMED_IDENTIFIER_URL',
      description: 'Observable personal identifier literal detected in outbound third-party URL query (redacted locally).',
      points: 45,
    });
  } else if (hasPotentialPii) {
    score += 25;
    reasons.push({
      code: 'POTENTIAL_IDENTIFIER_URL',
      description: 'Identifier-like pattern detected in third-party URL query parameter (unverified without payload context).',
      points: 25,
    });
  }

  const hasSuspiciousStorage = visit.storageSummary.some((s) => s.suspiciousKeyCount > 0);
  if (hasSuspiciousStorage) {
    score += 8;
    reasons.push({
      code: 'STORAGE_TRACKING_KEYS',
      description: 'Browser storage contains identifier-like key names (values not read).',
      points: 8,
    });
  }

  const bounded = Math.max(0, Math.min(100, score));
  const category = bounded >= 70 ? 'high' : bounded >= 35 ? 'medium' : 'low';

  return {
    score: bounded,
    category,
    reasons,
    assessedAt: new Date().toISOString(),
  };
}

export class StorageManager {
  // Serializes mutations so bursts of chrome.webRequest events never clobber updates
  private writeChain: Promise<unknown> = Promise.resolve();

  private enqueue<T>(task: () => Promise<T>): Promise<T> {
    const next = this.writeChain.then(task, task);
    this.writeChain = next.catch(() => undefined);
    return next;
  }

  async getSettings(): Promise<PrivacySettings> {
    const res = await chrome.storage.local.get(STORAGE_KEYS.settings);
    const stored = res[STORAGE_KEYS.settings] as Partial<PrivacySettings> | undefined;
    return sanitizeSettingsPatch(DEFAULT_PRIVACY_SETTINGS, stored ?? {});
  }

  async updateSettings(patch: Partial<PrivacySettings>): Promise<PrivacySettings> {
    return this.enqueue(async () => {
      const current = await this.getSettings();
      const updated = sanitizeSettingsPatch(current, patch);
      await chrome.storage.local.set({ [STORAGE_KEYS.settings]: updated });
      return updated;
    });
  }

  async getCachedTrackerDataset(): Promise<TrackerDataset | null> {
    const res = await chrome.storage.local.get(STORAGE_KEYS.trackerDataset);
    return (res[STORAGE_KEYS.trackerDataset] as TrackerDataset | undefined) ?? null;
  }

  async saveTrackerDataset(dataset: TrackerDataset, status: TrackerListStatus): Promise<void> {
    await chrome.storage.local.set({
      [STORAGE_KEYS.trackerDataset]: dataset,
      [STORAGE_KEYS.trackerStatus]: status,
    });
  }

  async getTrackerStatus(): Promise<TrackerListStatus | null> {
    const res = await chrome.storage.local.get(STORAGE_KEYS.trackerStatus);
    return (res[STORAGE_KEYS.trackerStatus] as TrackerListStatus | undefined) ?? null;
  }

  /**
   * Tracks active tab -> domain mapping in session storage (serialized to avoid race drops),
   * falling back cleanly to chrome.tabs when the service worker restarts.
   */
  async setTabDomain(tabId: number, domain: string, visitId: string): Promise<void> {
    return this.enqueue(async () => {
      const key = String(tabId);
      const storageArea = chrome.storage.session ?? chrome.storage.local;
      const res = await storageArea.get(STORAGE_KEYS.tabVisits);
      const map = (res[STORAGE_KEYS.tabVisits] as Record<string, { domain: string; visitId: string }>) ?? {};
      map[key] = { domain, visitId };
      await storageArea.set({ [STORAGE_KEYS.tabVisits]: map });
    });
  }

  async getTabContext(tabId: number): Promise<{ domain: string; visitId: string } | null> {
    const storageArea = chrome.storage.session ?? chrome.storage.local;
    const res = await storageArea.get(STORAGE_KEYS.tabVisits);
    const map = (res[STORAGE_KEYS.tabVisits] as Record<string, { domain: string; visitId: string }>) ?? {};
    return map[String(tabId)] ?? null;
  }

  async removeTabContext(tabId: number): Promise<void> {
    return this.enqueue(async () => {
      const storageArea = chrome.storage.session ?? chrome.storage.local;
      const res = await storageArea.get(STORAGE_KEYS.tabVisits);
      const map = (res[STORAGE_KEYS.tabVisits] as Record<string, { domain: string; visitId: string }>) ?? {};
      delete map[String(tabId)];
      await storageArea.set({ [STORAGE_KEYS.tabVisits]: map });
    });
  }

  async getAllVisits(): Promise<Record<string, SiteVisitRecord>> {
    const res = await chrome.storage.local.get(STORAGE_KEYS.visitsByDomain);
    return (res[STORAGE_KEYS.visitsByDomain] as Record<string, SiteVisitRecord>) ?? {};
  }

  async getVisitByDomain(domain: string): Promise<SiteVisitRecord | null> {
    const all = await this.getAllVisits();
    return all[domain] ?? null;
  }

  private createEmptyVisit(domain: string, pageUrlSanitized: string): SiteVisitRecord {
    const now = new Date().toISOString();
    const base: Omit<SiteVisitRecord, 'risk'> = {
      visitId: crypto.randomUUID(),
      domain,
      pageUrlSanitized,
      startedAt: now,
      lastUpdatedAt: now,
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
      recentRequests: [],
      recentDetections: [],
    };
    return { ...base, risk: computeLocalRisk(base) };
  }

  private pruneVisits(
    visits: Record<string, SiteVisitRecord>,
    maxVisits: number,
    retentionDays: number
  ): Record<string, SiteVisitRecord> {
    const cutoffMs = Date.now() - retentionDays * 86_400_000;
    const kept = Object.entries(visits).filter(
      ([, v]) => new Date(v.lastUpdatedAt).getTime() >= cutoffMs
    );
    kept.sort(
      ([, a], [, b]) => new Date(b.lastUpdatedAt).getTime() - new Date(a.lastUpdatedAt).getTime()
    );
    return Object.fromEntries(kept.slice(0, maxVisits));
  }

  async recordNavigation(domain: string, pageUrlSanitized: string): Promise<SiteVisitRecord> {
    return this.enqueue(async () => {
      const settings = await this.getSettings();
      const visits = await this.getAllVisits();
      const existing = visits[domain];
      const now = new Date().toISOString();

      let visit: SiteVisitRecord;
      const idleMs = existing ? Date.now() - new Date(existing.lastUpdatedAt).getTime() : 0;
      if (existing && idleMs < 30 * 60 * 1000) {
        visit = { ...existing, pageUrlSanitized, lastUpdatedAt: now };
      } else {
        visit = this.createEmptyVisit(domain, pageUrlSanitized);
      }
      visit.risk = computeLocalRisk(visit);
      visits[domain] = visit;

      const pruned = this.pruneVisits(visits, settings.maxStoredVisits, settings.retentionDays);
      await chrome.storage.local.set({ [STORAGE_KEYS.visitsByDomain]: pruned });
      return visit;
    });
  }

  async recordRequestObservation(params: {
    siteDomain: string;
    pageUrlSanitized: string;
    destinationDomain: string;
    isThirdParty: boolean;
    trackerDomain: string | null;
    requestEvent?: MonitoredRequestEvent;
    detection: DetectionRecord | null;
  }): Promise<SiteVisitRecord> {
    return this.enqueue(async () => {
      const settings = await this.getSettings();
      const visits = await this.getAllVisits();
      const visit =
        visits[params.siteDomain] ??
        this.createEmptyVisit(params.siteDomain, params.pageUrlSanitized);

      visit.lastUpdatedAt = new Date().toISOString();

      if (params.isThirdParty) {
        visit.thirdPartyRequestCount += 1;
        if (!visit.uniqueThirdPartyDomains.includes(params.destinationDomain)) {
          visit.uniqueThirdPartyDomains.push(params.destinationDomain);
        }
      }

      if (params.trackerDomain) {
        visit.knownTrackerCount += 1;
        if (!visit.knownTrackerDomains.includes(params.trackerDomain)) {
          visit.knownTrackerDomains.push(params.trackerDomain);
        }
      }

      if (params.requestEvent && params.isThirdParty) {
        const list = visit.recentRequests ?? [];
        list.push(params.requestEvent);
        visit.recentRequests = list.slice(-150);
      }

      if (params.detection) {
        visit.recentDetections.unshift(params.detection);
        visit.recentDetections = visit.recentDetections.slice(0, settings.maxStoredDetectionsPerVisit);
      }

      visit.risk = computeLocalRisk(visit);
      visits[params.siteDomain] = visit;

      const pruned = this.pruneVisits(visits, settings.maxStoredVisits, settings.retentionDays);
      await chrome.storage.local.set({ [STORAGE_KEYS.visitsByDomain]: pruned });
      return visit;
    });
  }

  async updateCookies(siteDomain: string, records: CookieMetadataRecord[]): Promise<SiteVisitRecord> {
    return this.enqueue(async () => {
      const settings = await this.getSettings();
      const visits = await this.getAllVisits();
      const visit = visits[siteDomain] ?? this.createEmptyVisit(siteDomain, `https://${siteDomain}/`);

      visit.cookieSummary = {
        total: records.length,
        thirdParty: records.filter((r) => r.isThirdParty).length,
        persistent: records.filter((r) => !r.isSession).length,
        insecure: records.filter((r) => !r.isSecure).length,
        sameSiteNone: records.filter((r) => r.sameSite === 'no_restriction').length,
        redactedNames: records.filter((r) => r.wasNameRedacted).length,
        records: records.slice(0, 60),
      };
      visit.lastUpdatedAt = new Date().toISOString();
      visit.risk = computeLocalRisk(visit);
      visits[siteDomain] = visit;

      const pruned = this.pruneVisits(visits, settings.maxStoredVisits, settings.retentionDays);
      await chrome.storage.local.set({ [STORAGE_KEYS.visitsByDomain]: pruned });
      return visit;
    });
  }

  async updateStorageSummary(
    siteDomain: string,
    summary: StorageKeySummary[],
    detections: DetectionRecord[]
  ): Promise<SiteVisitRecord> {
    return this.enqueue(async () => {
      const settings = await this.getSettings();
      const visits = await this.getAllVisits();
      const visit = visits[siteDomain] ?? this.createEmptyVisit(siteDomain, `https://${siteDomain}/`);

      visit.storageSummary = summary;
      for (const det of detections) {
        const duplicate = visit.recentDetections.some(
          (existing) => existing.ruleCode === det.ruleCode && existing.destinationDomain === det.destinationDomain
        );
        if (!duplicate) {
          visit.recentDetections.unshift(det);
        }
      }
      visit.recentDetections = visit.recentDetections.slice(0, settings.maxStoredDetectionsPerVisit);
      visit.lastUpdatedAt = new Date().toISOString();
      visit.risk = computeLocalRisk(visit);
      visits[siteDomain] = visit;

      const pruned = this.pruneVisits(visits, settings.maxStoredVisits, settings.retentionDays);
      await chrome.storage.local.set({ [STORAGE_KEYS.visitsByDomain]: pruned });
      return visit;
    });
  }

  async getNotificationHistory(): Promise<Record<string, number>> {
    const res = await chrome.storage.local.get(STORAGE_KEYS.notificationHistory);
    return (res[STORAGE_KEYS.notificationHistory] as Record<string, number>) ?? {};
  }

  async setNotificationTimestamp(dedupKey: string, epochMs: number): Promise<void> {
    return this.enqueue(async () => {
      const history = await this.getNotificationHistory();
      const cutoff = epochMs - 86_400_000;
      const pruned: Record<string, number> = {};
      for (const [k, v] of Object.entries(history)) {
        if (v >= cutoff) pruned[k] = v;
      }
      pruned[dedupKey] = epochMs;
      await chrome.storage.local.set({ [STORAGE_KEYS.notificationHistory]: pruned });
    });
  }

  async clearAllTelemetry(): Promise<void> {
    return this.enqueue(async () => {
      await chrome.storage.local.remove([
        STORAGE_KEYS.visitsByDomain,
        STORAGE_KEYS.notificationHistory,
      ]);
      const storageArea = chrome.storage.session ?? chrome.storage.local;
      await storageArea.remove(STORAGE_KEYS.tabVisits);
    });
  }

  async pruneExpiredData(): Promise<number> {
    return this.enqueue(async () => {
      const settings = await this.getSettings();
      const visits = await this.getAllVisits();
      const before = Object.keys(visits).length;
      const pruned = this.pruneVisits(visits, settings.maxStoredVisits, settings.retentionDays);
      await chrome.storage.local.set({ [STORAGE_KEYS.visitsByDomain]: pruned });
      return before - Object.keys(pruned).length;
    });
  }
}
