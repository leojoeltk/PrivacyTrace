/**
 * PRIVACYTRACE Extension Shared Types
 * Strictly aligned with Phase 1 architecture & PostgreSQL schema docs.
 */

export type EvidenceLevel =
  | 'unverified'
  | 'tracking_detected'
  | 'data_storage_confirmed'
  | 'potential_pii_transmission'
  | 'confirmed_pii_transmission'
  | 'unauthorised_disclosure';

export type RiskCategory = 'low' | 'medium' | 'high';

export type TrackerCategory =
  | 'advertising'
  | 'analytics'
  | 'social'
  | 'session_replay'
  | 'fingerprinting'
  | 'marketing'
  | 'telemetry'
  | 'cryptomining'
  | 'other';

export interface TrackerEntry {
  domain: string;
  name: string;
  category: TrackerCategory;
  owner: string;
  severity: number; // 1..10
  source: string;
}

export interface TrackerDataset {
  schema_version: string;
  source_list: string;
  list_version: string;
  upstream_update_url?: string;
  description?: string;
  updated_at?: string;
  trackers: TrackerEntry[];
}

export interface IdentifierIndicator {
  paramName: string;
  patternType: 'email_pattern' | 'phone_pattern' | 'uuid_token' | 'long_hex_token';
  sha256Prefix: string; // Privacy-preserving prefix digest only; raw value never stored
}

export interface MonitoredRequestEvent {
  id: string;
  tabId: number;
  visitId: string;
  firstPartyDomain: string;
  destinationDomain: string;
  sanitizedUrl: string; // Origin + path only; query values stripped
  initiatorDomain: string | null;
  resourceType: string;
  httpMethod: string;
  isThirdParty: boolean;
  isPixelHeuristic: boolean;
  queryParamNames: string[];
  identifierIndicators: IdentifierIndicator[];
  trackerMatch: TrackerEntry | null;
  evidenceLevel: EvidenceLevel;
  timestamp: string; // ISO-8601 UTC
}

export interface CookieMetadataRecord {
  domain: string;
  redactedName: string;
  wasNameRedacted: boolean;
  isSecure: boolean;
  isHttpOnly: boolean;
  sameSite: string;
  isSession: boolean;
  expirationTimestamp: number | null; // Unix epoch seconds
  lifetimeDays: number | null;
  isThirdParty: boolean;
  observedAt: string; // ISO-8601 UTC
}

export interface StorageKeySummary {
  storageType: 'local_storage' | 'session_storage' | 'indexed_db';
  keyCount: number;
  keyNamesSample: string[]; // Key NAMES only; sensitive names redacted; values NEVER read
  approxTotalBytes: number;
  suspiciousKeyCount: number;
  observedAt: string;
}

export interface PixelDomHint {
  destinationDomain: string;
  width: number;
  height: number;
  observedAt: string;
}

export interface DetectionRecord {
  id: string;
  ruleCode: string;
  siteDomain: string;
  destinationDomain: string;
  trackerName: string | null;
  category: TrackerCategory | 'storage' | 'identifier' | 'unknown';
  detectionSource: string;
  evidenceLevel: EvidenceLevel;
  riskCategory: RiskCategory;
  summary: string;
  timestamp: string;
}

export interface RiskReason {
  code: string;
  description: string;
  points: number;
}

export interface RiskAssessment {
  score: number; // 0..100
  category: RiskCategory;
  reasons: RiskReason[];
  assessedAt: string;
}

export interface SiteVisitRecord {
  visitId: string;
  domain: string;
  pageUrlSanitized: string;
  startedAt: string;
  lastUpdatedAt: string;
  thirdPartyRequestCount: number;
  uniqueThirdPartyDomains: string[];
  knownTrackerCount: number;
  knownTrackerDomains: string[];
  cookieSummary: {
    total: number;
    thirdParty: number;
    persistent: number;
    insecure: number;
    sameSiteNone: number;
    redactedNames: number;
    records: CookieMetadataRecord[];
  };
  storageSummary: StorageKeySummary[];
  recentRequests?: MonitoredRequestEvent[];
  recentDetections: DetectionRecord[];
  risk: RiskAssessment;
}

export interface SyncStatus {
  state: 'unpaired' | 'connected' | 'syncing' | 'error';
  pendingCount: number;
  lastSyncAt: string | null;
  lastError: string | null;
  totalSyncedEvents: number;
  pairedDeviceName: string | null;
}

export interface PrivacySettings {
  monitoringEnabled: boolean;
  notificationsEnabled: boolean;
  alertThreshold: RiskCategory; // Minimum risk level to trigger notifications
  notificationCooldownSeconds: number;
  pausedDomains: string[];
  maxStoredVisits: number;
  maxStoredDetectionsPerVisit: number;
  retentionDays: number;
  trackerListUpdateUrl: string;
  backendSyncEnabled: boolean;
  backendUrl: string;
  backendDeviceToken: string;
}

export interface TrackerListStatus {
  sourceList: string;
  listVersion: string;
  entryCount: number;
  lastUpdatedAt: string | null;
  lastError: string | null;
}

export type RuntimeMessage =
  | { type: 'GET_POPUP_STATE' }
  | { type: 'GET_SYNC_STATUS' }
  | { type: 'SET_MONITORING'; enabled: boolean }
  | { type: 'TOGGLE_PAUSE_DOMAIN'; domain: string }
  | { type: 'UPDATE_SETTINGS'; patch: Partial<PrivacySettings> }
  | { type: 'PAIR_EXTENSION'; backendUrl: string; deviceToken: string; deviceName?: string; allowReplace?: boolean }
  | { type: 'CLAIM_PAIRING_CODE'; backendUrl: string; pairingCode: string; allowReplace?: boolean }
  | { type: 'UNPAIR_EXTENSION' }
  | { type: 'SYNC_NOW' }
  | { type: 'OPEN_DASHBOARD' }
  | { type: 'REFRESH_TRACKER_LIST' }
  | { type: 'CLEAR_ALL_DATA' }
  | { type: 'RESCAN_CURRENT_TAB' }
  | {
      type: 'CONTENT_TELEMETRY';
      pageUrl: string;
      storage: StorageKeySummary[];
      pixelHints: PixelDomHint[];
    };
