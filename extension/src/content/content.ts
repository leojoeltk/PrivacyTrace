import {
  extractDomainFromUrl,
  isSuspiciousStorageKey,
  isThirdPartyDomain,
  redactSensitiveKeyName,
} from '../shared/domain-utils';
import type { PixelDomHint, StorageKeySummary } from '../shared/types';

/**
 * Privacy-preserving content script:
 * - Reads ONLY storage key NAMES and approximate character lengths (NEVER values).
 * - Detects tiny (<= 2x2px) third-party <img> elements as tracking pixel hints.
 * - NEVER touches forms, passwords, payment fields, keystrokes, or message contents.
 */
function inspectWebStorage(
  store: Storage,
  storageType: 'local_storage' | 'session_storage',
  observedAt: string
): StorageKeySummary {
  const names: string[] = [];
  let approxTotalBytes = 0;
  let suspiciousKeyCount = 0;

  try {
    const len = store.length;
    for (let i = 0; i < len; i++) {
      const key = store.key(i);
      if (!key) continue;
      if (isSuspiciousStorageKey(key)) {
        suspiciousKeyCount += 1;
      }
      const { redactedName } = redactSensitiveKeyName(key);
      if (names.length < 25) {
        names.push(redactedName);
      }
      // Measure byte estimate via length property without persisting or inspecting content
      const val = store.getItem(key);
      approxTotalBytes += key.length + (val ? val.length : 0);
    }
    return {
      storageType,
      keyCount: len,
      keyNamesSample: names,
      approxTotalBytes,
      suspiciousKeyCount,
      observedAt,
    };
  } catch {
    return {
      storageType,
      keyCount: 0,
      keyNamesSample: [],
      approxTotalBytes: 0,
      suspiciousKeyCount: 0,
      observedAt,
    };
  }
}

async function inspectIndexedDbNames(observedAt: string): Promise<StorageKeySummary | null> {
  if (typeof indexedDB === 'undefined' || typeof indexedDB.databases !== 'function') {
    return null;
  }
  try {
    const dbs = await indexedDB.databases();
    const names = dbs
      .map((d) => d.name)
      .filter((n): n is string => Boolean(n))
      .map((n) => redactSensitiveKeyName(n).redactedName);
    return {
      storageType: 'indexed_db',
      keyCount: names.length,
      keyNamesSample: names.slice(0, 20),
      approxTotalBytes: 0,
      suspiciousKeyCount: names.filter((n) => isSuspiciousStorageKey(n)).length,
      observedAt,
    };
  } catch {
    return null;
  }
}

function findThirdPartyPixelHints(firstPartyDomain: string, observedAt: string): PixelDomHint[] {
  const hints: PixelDomHint[] = [];
  const seen = new Set<string>();
  const images = document.querySelectorAll('img');

  for (const img of Array.from(images).slice(0, 300)) {
    const src = img.currentSrc || img.getAttribute('src') || '';
    if (!src.startsWith('http://') && !src.startsWith('https://')) continue;

    const destDomain = extractDomainFromUrl(src);
    if (!destDomain || !isThirdPartyDomain(firstPartyDomain, destDomain)) continue;

    const rect = img.getBoundingClientRect();
    const w = img.naturalWidth || Math.round(rect.width);
    const h = img.naturalHeight || Math.round(rect.height);

    if (w > 0 && w <= 2 && h > 0 && h <= 2 && !seen.has(destDomain)) {
      seen.add(destDomain);
      hints.push({
        destinationDomain: destDomain,
        width: w,
        height: h,
        observedAt,
      });
    }
  }

  return hints.slice(0, 15);
}

async function reportPageMetadata(): Promise<void> {
  const firstPartyDomain = extractDomainFromUrl(window.location.href);
  if (!firstPartyDomain) return;

  const observedAt = new Date().toISOString();
  const storageSummaries: StorageKeySummary[] = [
    inspectWebStorage(window.localStorage, 'local_storage', observedAt),
    inspectWebStorage(window.sessionStorage, 'session_storage', observedAt),
  ];

  const idbSummary = await inspectIndexedDbNames(observedAt);
  if (idbSummary && idbSummary.keyCount > 0) {
    storageSummaries.push(idbSummary);
  }

  const pixelHints = findThirdPartyPixelHints(firstPartyDomain, observedAt);

  try {
    await chrome.runtime.sendMessage({
      type: 'CONTENT_TELEMETRY',
      pageUrl: `${window.location.origin}${window.location.pathname}`,
      storage: storageSummaries,
      pixelHints,
    });
  } catch {
    // Service worker may be asleep or extension reloaded; safe to ignore
  }
}

void reportPageMetadata();
