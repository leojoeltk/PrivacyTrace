import { normalizeHostname } from '../shared/domain-utils';
import type { TrackerCategory, TrackerDataset, TrackerEntry, TrackerListStatus } from '../shared/types';

const DISCONNECT_CATEGORY_MAP: Record<string, { category: TrackerCategory; severity: number }> = {
  Advertising: { category: 'advertising', severity: 8 },
  Analytics: { category: 'analytics', severity: 6 },
  Social: { category: 'social', severity: 7 },
  FingerprintingInvasive: { category: 'fingerprinting', severity: 9 },
  FingerprintingGeneral: { category: 'fingerprinting', severity: 8 },
  Cryptomining: { category: 'cryptomining', severity: 10 },
  Disconnect: { category: 'advertising', severity: 8 },
};

/**
 * Parses either a native PRIVACYTRACE TrackerDataset JSON or an upstream
 * Disconnect `services.json` tracking-protection list.
 */
export function parseDisconnectServicesJson(
  raw: unknown,
  sourceName = 'disconnect_services'
): TrackerDataset | null {
  if (!raw || typeof raw !== 'object') return null;
  const obj = raw as Record<string, unknown>;
  if (!obj.categories || typeof obj.categories !== 'object') return null;

  const entries: TrackerEntry[] = [];
  const seenDomains = new Set<string>();
  const categories = obj.categories as Record<string, unknown>;

  for (const [catName, serviceList] of Object.entries(categories)) {
    const mapped = DISCONNECT_CATEGORY_MAP[catName];
    if (!mapped || !Array.isArray(serviceList)) continue;

    for (const serviceObj of serviceList) {
      if (!serviceObj || typeof serviceObj !== 'object') continue;
      for (const [entityName, entityData] of Object.entries(serviceObj as Record<string, unknown>)) {
        if (!entityData || typeof entityData !== 'object') continue;
        for (const [ownerUrl, domainList] of Object.entries(entityData as Record<string, unknown>)) {
          if (ownerUrl === 'dnt' || !Array.isArray(domainList)) continue;
          for (const domain of domainList) {
            if (typeof domain !== 'string') continue;
            const norm = normalizeHostname(domain);
            if (!norm || !norm.includes('.') || seenDomains.has(norm)) continue;
            seenDomains.add(norm);
            entries.push({
              domain: norm,
              name: entityName,
              category: mapped.category,
              owner: entityName,
              severity: mapped.severity,
              source: sourceName,
            });
          }
        }
      }
    }
  }

  if (entries.length === 0) return null;

  return {
    schema_version: '1.0.0',
    source_list: sourceName,
    list_version: new Date().toISOString().slice(0, 10),
    updated_at: new Date().toISOString(),
    trackers: entries,
  };
}

export function validateNativeDataset(raw: unknown): TrackerDataset | null {
  if (!raw || typeof raw !== 'object') return null;
  const obj = raw as Record<string, unknown>;
  if (!Array.isArray(obj.trackers) || typeof obj.source_list !== 'string') return null;

  const validTrackers: TrackerEntry[] = [];
  for (const item of obj.trackers) {
    if (!item || typeof item !== 'object') continue;
    const t = item as Record<string, unknown>;
    if (typeof t.domain !== 'string' || typeof t.name !== 'string' || typeof t.category !== 'string') {
      continue;
    }
    const domain = normalizeHostname(t.domain);
    if (!domain || !domain.includes('.')) continue;

    validTrackers.push({
      domain,
      name: t.name.slice(0, 120),
      category: t.category as TrackerCategory,
      owner: typeof t.owner === 'string' ? t.owner.slice(0, 120) : t.name.slice(0, 120),
      severity:
        typeof t.severity === 'number' && Number.isFinite(t.severity)
          ? Math.max(1, Math.min(10, Math.round(t.severity)))
          : 6,
      source: typeof t.source === 'string' ? t.source : obj.source_list,
    });
  }

  if (validTrackers.length === 0) return null;

  return {
    schema_version: typeof obj.schema_version === 'string' ? obj.schema_version : '1.0.0',
    source_list: obj.source_list,
    list_version: typeof obj.list_version === 'string' ? obj.list_version : new Date().toISOString().slice(0, 10),
    upstream_update_url: typeof obj.upstream_update_url === 'string' ? obj.upstream_update_url : undefined,
    updated_at: typeof obj.updated_at === 'string' ? obj.updated_at : new Date().toISOString(),
    trackers: validTrackers,
  };
}

export class TrackerDetector {
  private byDomain = new Map<string, TrackerEntry>();
  private status: TrackerListStatus = {
    sourceList: 'uninitialized',
    listVersion: '0',
    entryCount: 0,
    lastUpdatedAt: null,
    lastError: null,
  };

  loadDataset(dataset: TrackerDataset): void {
    const nextMap = new Map<string, TrackerEntry>();
    for (const entry of dataset.trackers) {
      nextMap.set(normalizeHostname(entry.domain), entry);
    }
    this.byDomain = nextMap;
    this.status = {
      sourceList: dataset.source_list,
      listVersion: dataset.list_version,
      entryCount: nextMap.size,
      lastUpdatedAt: dataset.updated_at ?? new Date().toISOString(),
      lastError: null,
    };
  }

  /**
   * Matches exact hostname or any parent domain suffix
   * (e.g. `stats.g.doubleclick.net` -> `doubleclick.net`).
   */
  matchDomain(hostname: string): TrackerEntry | null {
    const host = normalizeHostname(hostname);
    if (!host) return null;

    const parts = host.split('.');
    for (let i = 0; i < parts.length - 1; i++) {
      const candidate = parts.slice(i).join('.');
      const found = this.byDomain.get(candidate);
      if (found) return found;
    }
    return null;
  }

  getStatus(): TrackerListStatus {
    return { ...this.status };
  }

  recordError(message: string): void {
    this.status = { ...this.status, lastError: message };
  }

  /**
   * Merges a live remote list (Disconnect Services or native format) with the
   * currently loaded entries so curated session-replay/telemetry rules persist.
   */
  mergeRemoteDataset(remote: TrackerDataset): TrackerDataset {
    const merged = new Map<string, TrackerEntry>(this.byDomain);
    for (const entry of remote.trackers) {
      merged.set(normalizeHostname(entry.domain), entry);
    }
    const dataset: TrackerDataset = {
      schema_version: '1.0.0',
      source_list: `${remote.source_list}+curated`,
      list_version: remote.list_version,
      updated_at: new Date().toISOString(),
      trackers: Array.from(merged.values()),
    };
    this.loadDataset(dataset);
    return dataset;
  }

  /**
   * Fetches and validates an updated tracker intelligence list from HTTPS URL.
   */
  async fetchAndMergeFromUrl(url: string): Promise<{ ok: boolean; dataset?: TrackerDataset; error?: string }> {
    if (!url.startsWith('https://')) {
      const error = 'Tracker list update URL must use HTTPS.';
      this.recordError(error);
      return { ok: false, error };
    }

    try {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 15_000);
      const response = await fetch(url, { signal: controller.signal, cache: 'no-store' });
      clearTimeout(timeout);

      if (!response.ok) {
        const error = `Upstream list returned HTTP ${response.status}.`;
        this.recordError(error);
        return { ok: false, error };
      }

      const raw = await response.json();
      const parsed = validateNativeDataset(raw) ?? parseDisconnectServicesJson(raw);
      if (!parsed) {
        const error = 'Downloaded file did not match a valid tracker list schema.';
        this.recordError(error);
        return { ok: false, error };
      }

      const merged = this.mergeRemoteDataset(parsed);
      return { ok: true, dataset: merged };
    } catch (err) {
      const error = err instanceof Error ? err.message : 'Network error updating tracker list.';
      this.recordError(error);
      return { ok: false, error };
    }
  }
}
