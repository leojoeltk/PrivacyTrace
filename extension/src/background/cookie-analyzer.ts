import {
  isThirdPartyDomain,
  normalizeHostname,
  redactSensitiveKeyName,
} from '../shared/domain-utils';
import type { CookieMetadataRecord } from '../shared/types';

function stableShortTag(input: string): string {
  // Deterministic non-reversible FNV-1a 32-bit hex tag to prevent colliding redacted cookie records
  let hash = 0x811c9dc5;
  for (let i = 0; i < input.length; i++) {
    hash ^= input.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(16).padStart(8, '0');
}

/**
 * Transforms a Chrome Cookie object into privacy-minimized metadata.
 * SECURITY GUARANTEE: `cookie.value` is NEVER read, copied, logged, or stored.
 * Distinct sensitive cookies get a non-reversible `[REDACTED_<8-hex>]` tag so they never collide.
 */
export function extractCookieMetadata(
  cookie: chrome.cookies.Cookie,
  firstPartyDomain: string,
  observedAtIso = new Date().toISOString()
): CookieMetadataRecord {
  const cookieDomain = normalizeHostname(cookie.domain);
  const { redactedName, wasRedacted } = redactSensitiveKeyName(cookie.name);
  const uniqueRedactedName = wasRedacted
    ? `[REDACTED_${stableShortTag(`${cookieDomain}|${cookie.path || '/'}|${cookie.name}`)}]`
    : redactedName;
  const isSession = Boolean(cookie.session || !cookie.expirationDate);
  const nowSec = Date.now() / 1000;
  const expirationTimestamp = !isSession && cookie.expirationDate ? cookie.expirationDate : null;
  const lifetimeDays =
    expirationTimestamp !== null
      ? Math.max(0, Math.round(((expirationTimestamp - nowSec) / 86400) * 10) / 10)
      : null;

  return {
    domain: cookieDomain,
    redactedName: uniqueRedactedName,
    wasNameRedacted: wasRedacted,
    isSecure: Boolean(cookie.secure),
    isHttpOnly: Boolean(cookie.httpOnly),
    sameSite: cookie.sameSite || 'unspecified',
    isSession,
    expirationTimestamp,
    lifetimeDays,
    isThirdParty: isThirdPartyDomain(firstPartyDomain, cookieDomain),
    observedAt: observedAtIso,
  };
}

/**
 * Queries accessible cookie metadata for the first-party site AND any observed
 * third-party domains communicating during the current visit.
 */
export async function analyzeSiteCookies(
  firstPartyDomain: string,
  thirdPartyDomains: string[]
): Promise<CookieMetadataRecord[]> {
  const targets = Array.from(
    new Set([firstPartyDomain, ...thirdPartyDomains.slice(0, 15)].map(normalizeHostname).filter(Boolean))
  );
  const nowIso = new Date().toISOString();
  const seen = new Set<string>();
  const results: CookieMetadataRecord[] = [];

  for (const domain of targets) {
    try {
      const cookies = await chrome.cookies.getAll({ domain });
      for (const cookie of cookies) {
        const key = `${normalizeHostname(cookie.domain)}|${cookie.name}|${cookie.path}`;
        if (seen.has(key)) continue;
        seen.add(key);
        results.push(extractCookieMetadata(cookie, firstPartyDomain, nowIso));
      }
    } catch {
      // Ignore domains restricted by browser policy (e.g. internal browser hosts)
    }
  }

  // Sort: third-party first, then persistent longest-lived
  results.sort((a, b) => {
    if (a.isThirdParty !== b.isThirdParty) return a.isThirdParty ? -1 : 1;
    return (b.lifetimeDays ?? 0) - (a.lifetimeDays ?? 0);
  });

  return results;
}
