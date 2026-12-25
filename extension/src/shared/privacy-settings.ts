import type { PrivacySettings, RiskCategory } from './types';

export const DEFAULT_TRACKER_LIST_UPDATE_URL =
  'https://raw.githubusercontent.com/disconnectme/disconnect-tracking-protection/master/services.json';

const LOOPBACK_HOSTS = new Set(['127.0.0.1', 'localhost', '[::1]', '::1']);

/**
 * Strict URL parser guard preventing host-suffix spoofing (e.g. http://localhost.evil.com)
 * and credentialed URLs (e.g. http://127.0.0.1@evil.com).
 */
export function isAllowedBackendUrl(raw: string): boolean {
  try {
    const parsed = new URL(raw.trim());
    if (parsed.username || parsed.password) return false;
    if (parsed.protocol === 'https:') return Boolean(parsed.hostname);
    if (parsed.protocol === 'http:') return LOOPBACK_HOSTS.has(parsed.hostname.toLowerCase());
    return false;
  } catch {
    return false;
  }
}

export const DEFAULT_PRIVACY_SETTINGS: PrivacySettings = {
  monitoringEnabled: true,
  notificationsEnabled: true,
  alertThreshold: 'medium',
  notificationCooldownSeconds: 300,
  pausedDomains: [],
  maxStoredVisits: 150,
  maxStoredDetectionsPerVisit: 50,
  retentionDays: 30,
  trackerListUpdateUrl: DEFAULT_TRACKER_LIST_UPDATE_URL,
  backendSyncEnabled: false,
  backendUrl: 'http://127.0.0.1:8000',
  backendDeviceToken: '',
};

const RISK_ORDER: Record<RiskCategory, number> = {
  low: 1,
  medium: 2,
  high: 3,
};

export function meetsRiskThreshold(category: RiskCategory, threshold: RiskCategory): boolean {
  return RISK_ORDER[category] >= RISK_ORDER[threshold];
}

export function isDomainPaused(domain: string, settings: PrivacySettings): boolean {
  const normalized = domain.trim().toLowerCase();
  return settings.pausedDomains.some(
    (paused) => normalized === paused || normalized.endsWith(`.${paused}`)
  );
}

export function sanitizeSettingsPatch(
  current: PrivacySettings,
  patch: Partial<PrivacySettings>
): PrivacySettings {
  const next: PrivacySettings = { ...current };

  if (typeof patch.monitoringEnabled === 'boolean') {
    next.monitoringEnabled = patch.monitoringEnabled;
  }
  if (typeof patch.notificationsEnabled === 'boolean') {
    next.notificationsEnabled = patch.notificationsEnabled;
  }
  if (patch.alertThreshold === 'low' || patch.alertThreshold === 'medium' || patch.alertThreshold === 'high') {
    next.alertThreshold = patch.alertThreshold;
  }
  if (typeof patch.notificationCooldownSeconds === 'number' && Number.isFinite(patch.notificationCooldownSeconds)) {
    next.notificationCooldownSeconds = Math.max(30, Math.min(3600, Math.round(patch.notificationCooldownSeconds)));
  }
  if (Array.isArray(patch.pausedDomains)) {
    next.pausedDomains = Array.from(
      new Set(
        patch.pausedDomains
          .map((d) => String(d).trim().toLowerCase())
          .filter((d) => /^[a-z0-9.-]+$/.test(d))
      )
    );
  }
  if (typeof patch.retentionDays === 'number' && Number.isFinite(patch.retentionDays)) {
    next.retentionDays = Math.max(1, Math.min(180, Math.round(patch.retentionDays)));
  }
  if (typeof patch.trackerListUpdateUrl === 'string' && patch.trackerListUpdateUrl.startsWith('https://')) {
    next.trackerListUpdateUrl = patch.trackerListUpdateUrl.trim();
  }
  if (typeof patch.backendSyncEnabled === 'boolean') {
    next.backendSyncEnabled = patch.backendSyncEnabled;
  }
  if (typeof patch.backendUrl === 'string') {
    const trimmed = patch.backendUrl.trim().replace(/\/+$/, '');
    if (trimmed === '' || isAllowedBackendUrl(trimmed)) {
      next.backendUrl = trimmed;
    }
  }
  if (typeof patch.backendDeviceToken === 'string') {
    next.backendDeviceToken = patch.backendDeviceToken.trim().slice(0, 200);
  }

  return next;
}
