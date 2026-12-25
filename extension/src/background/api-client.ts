import { isAllowedBackendUrl } from '../shared/privacy-settings';
import type {
  CookieMetadataRecord,
  DetectionRecord,
  MonitoredRequestEvent,
  PrivacySettings,
  SiteVisitRecord,
} from '../shared/types';

export interface BackendCookiePayload {
  domain: string;
  storageType: 'cookie' | 'local_storage' | 'session_storage' | 'indexed_db';
  redactedName: string;
  wasNameRedacted: boolean;
  isSecure: boolean | null;
  isHttpOnly: boolean | null;
  sameSite: string | null;
  isSession: boolean;
  lifetimeDays: number | null;
  approxSizeBytes?: number | null;
  observedAt: string;
}

export interface BackendBatchPayload {
  visit: {
    visitId: string;
    domain: string;
    pageUrlSanitized: string;
    startedAt: string;
  };
  requests: Array<{
    id: string;
    firstPartyDomain: string;
    destinationDomain: string;
    sanitizedUrl: string;
    resourceType: string;
    httpMethod: string;
    isPixelHeuristic: boolean;
    initiatorDomain?: string | null;
    queryParamNames: string[];
    identifierIndicators: MonitoredRequestEvent['identifierIndicators'];
    timestamp: string;
  }>;
  cookies: BackendCookiePayload[];
  detections: Array<{
    id: string;
    ruleCode: string;
    siteDomain: string;
    destinationDomain: string;
    trackerName: string | null;
    category: string;
    detectionSource: string;
    evidenceLevel: DetectionRecord['evidenceLevel'];
    summary: string;
    timestamp: string;
  }>;
}

export interface SendBatchResult {
  ok: boolean;
  status?: number;
  retryAfterSeconds?: number;
  error?: string;
}

const clampStr = (s: string, max: number): string => s.slice(0, max);

export class BackendApiClient {
  private isConfigured(settings: PrivacySettings): boolean {
    return Boolean(
      settings.backendSyncEnabled &&
        settings.backendUrl &&
        settings.backendDeviceToken &&
        isAllowedBackendUrl(settings.backendUrl)
    );
  }

  async sendBatch(
    settings: PrivacySettings,
    visit: SiteVisitRecord,
    requests: MonitoredRequestEvent[] = [],
    cookies: CookieMetadataRecord[] = [],
    detections: DetectionRecord[] = [],
    extraStorage: BackendCookiePayload[] = []
  ): Promise<SendBatchResult> {
    if (!this.isConfigured(settings)) {
      return { ok: false, status: 0, error: 'Backend sync not configured or invalid URL.' };
    }

    const baseUrl = settings.backendUrl.replace(/\/+$/, '');
    const payload: BackendBatchPayload = {
      visit: {
        visitId: clampStr(visit.visitId, 100),
        domain: clampStr(visit.domain, 255),
        pageUrlSanitized: clampStr(visit.pageUrlSanitized, 2048),
        startedAt: visit.startedAt,
      },
      requests: requests.map((r) => ({
        id: clampStr(r.id, 128),
        firstPartyDomain: clampStr(r.firstPartyDomain, 255),
        destinationDomain: clampStr(r.destinationDomain, 255),
        sanitizedUrl: clampStr(r.sanitizedUrl, 2048),
        resourceType: clampStr(r.resourceType || 'other', 30),
        httpMethod: clampStr(r.httpMethod || 'GET', 12),
        isPixelHeuristic: Boolean(r.isPixelHeuristic),
        initiatorDomain: r.initiatorDomain ? clampStr(r.initiatorDomain, 255) : null,
        queryParamNames: r.queryParamNames.slice(0, 50).map((p) => clampStr(p, 120)),
        identifierIndicators: r.identifierIndicators.slice(0, 20).map((i) => ({
          paramName: clampStr(i.paramName, 120),
          patternType: i.patternType,
          sha256Prefix: clampStr(i.sha256Prefix, 64),
        })),
        timestamp: r.timestamp,
      })),
      cookies: [
        ...cookies.map((c): BackendCookiePayload => ({
          domain: clampStr(c.domain, 255),
          storageType: 'cookie',
          redactedName: clampStr(c.redactedName, 255),
          wasNameRedacted: Boolean(c.wasNameRedacted),
          isSecure: Boolean(c.isSecure),
          isHttpOnly: Boolean(c.isHttpOnly),
          sameSite: c.sameSite ? clampStr(c.sameSite, 24) : null,
          isSession: Boolean(c.isSession),
          lifetimeDays:
            c.lifetimeDays !== null && Number.isFinite(c.lifetimeDays)
              ? Math.max(0, Math.min(36500, c.lifetimeDays))
              : null,
          observedAt: c.observedAt,
        })),
        ...extraStorage,
      ].slice(0, 200),
      detections: detections.map((d) => ({
        id: clampStr(d.id, 128),
        ruleCode: clampStr(d.ruleCode, 80),
        siteDomain: clampStr(d.siteDomain, 255),
        destinationDomain: clampStr(d.destinationDomain, 255),
        trackerName: d.trackerName ? clampStr(d.trackerName, 150) : null,
        category: clampStr(d.category || 'unknown', 40),
        detectionSource: clampStr(d.detectionSource, 80),
        evidenceLevel: d.evidenceLevel,
        summary: clampStr(d.summary, 1000),
        timestamp: d.timestamp,
      })),
    };

    try {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 10_000);
      const res = await fetch(`${baseUrl}/api/v1/ingestion/batch`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Device-Token': settings.backendDeviceToken,
        },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      clearTimeout(timeout);

      if (!res.ok) {
        const retryHeader = res.headers.get('Retry-After');
        const retryAfter = retryHeader ? Math.max(5, Math.min(300, Number(retryHeader) || 60)) : undefined;
        return {
          ok: false,
          status: res.status,
          retryAfterSeconds: retryAfter,
          error: res.status === 401 ? 'Invalid or revoked device token' : `HTTP ${res.status}`,
        };
      }
      return { ok: true, status: res.status };
    } catch (err) {
      return {
        ok: false,
        status: 0,
        error: err instanceof Error ? err.message : 'Network error',
      };
    }
  }
}
