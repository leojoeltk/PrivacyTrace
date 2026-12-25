import { meetsRiskThreshold } from '../shared/privacy-settings';
import type { DetectionRecord, PrivacySettings } from '../shared/types';
import { StorageManager } from './storage-manager';

const RISK_LABEL = {
  low: 'LOW',
  medium: 'MEDIUM',
  high: 'HIGH',
} as const;

export class NotificationManager {
  constructor(private readonly storage: StorageManager) {}

  async maybeNotify(detection: DetectionRecord, settings: PrivacySettings): Promise<boolean> {
    if (!settings.monitoringEnabled || !settings.notificationsEnabled) {
      return false;
    }

    if (!meetsRiskThreshold(detection.riskCategory, settings.alertThreshold)) {
      return false;
    }

    // Deduplicate per (site, destination, rule) within configured cooldown window
    const dedupKey = `${detection.siteDomain}|${detection.destinationDomain}|${detection.ruleCode}`;
    const nowMs = Date.now();
    const cooldownMs = settings.notificationCooldownSeconds * 1000;
    const history = await this.storage.getNotificationHistory();
    const lastSent = history[dedupKey];

    if (lastSent && nowMs - lastSent < cooldownMs) {
      return false;
    }

    const title = `PRIVACYTRACE [${RISK_LABEL[detection.riskCategory]}] — ${detection.siteDomain}`;
    const targetLabel = detection.trackerName
      ? `${detection.trackerName} (${detection.destinationDomain})`
      : detection.destinationDomain;
    const message = `${detection.category.replace('_', ' ').toUpperCase()}: ${targetLabel}\nEvidence: ${detection.evidenceLevel.replace(/_/g, ' ')}`;

    const notificationId = `pt-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;

    try {
      await chrome.notifications.create(notificationId, {
        type: 'basic',
        iconUrl: chrome.runtime.getURL('icons/icon128.png'),
        title,
        message,
        priority: detection.riskCategory === 'high' ? 2 : 1,
      });
      await this.storage.setNotificationTimestamp(dedupKey, nowMs);
      return true;
    } catch {
      return false;
    }
  }
}
