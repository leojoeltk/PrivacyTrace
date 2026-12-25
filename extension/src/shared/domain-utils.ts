import type { IdentifierIndicator } from './types';

/**
 * Common multi-part public suffixes so eTLD+1 checks accurately distinguish
 * first-party vs third-party domains (e.g. a.co.uk vs b.co.uk).
 */
const MULTI_PART_SUFFIXES = new Set([
  'co.uk',
  'org.uk',
  'gov.uk',
  'ac.uk',
  'com.au',
  'net.au',
  'org.au',
  'co.in',
  'net.in',
  'org.in',
  'gov.in',
  'co.jp',
  'ne.jp',
  'or.jp',
  'com.br',
  'com.mx',
  'co.nz',
  'co.za',
  'com.sg',
  'com.hk',
  'co.kr',
  'com.tr',
]);

const SENSITIVE_NAME_PATTERN =
  /(passw(or)?d|pwd|secret|token|auth|session|sess|phpsessid|jsessionid|aspsessionid|sid|jwt|oauth|bearer|csrf|xsrf|api[-_]?key|refresh|credential|card|cvv|ssn|pan)/i;

const EMAIL_VALUE_REGEX = /^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i;
const UUID_VALUE_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const PHONE_VALUE_REGEX = /^\+?[0-9][0-9\-()\s]{7,16}[0-9]$/;
const LONG_HEX_REGEX = /^[0-9a-f]{32,}$/i;

const EMAIL_PARAM_HINT = /(email|e[-_]?mail|mail|user_email|contact)/i;
const PHONE_PARAM_HINT = /(phone|tel|mobile|msisdn|cell)/i;
const TRACKING_PIXEL_PATH_HINT = /(\/pixel|\/beacon|\/collect|\/track|\/tr\b|\/imp|\/impression|\/sync|\/1x1)/i;

export function normalizeHostname(input: string): string {
  return input.trim().toLowerCase().replace(/^\.+/, '').replace(/\.+$/, '');
}

export function extractDomainFromUrl(rawUrl: string): string | null {
  try {
    const parsed = new URL(rawUrl);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      return null;
    }
    return normalizeHostname(parsed.hostname);
  } catch {
    return null;
  }
}

export function isMonitorableUrl(rawUrl: string | undefined): rawUrl is string {
  if (!rawUrl) return false;
  return rawUrl.startsWith('http://') || rawUrl.startsWith('https://');
}

export function getRegistrableDomain(hostname: string): string {
  const host = normalizeHostname(hostname);
  if (!host) return '';

  // Return IP addresses unchanged (IPv4 or IPv6)
  if (/^\d{1,3}(\.\d{1,3}){3}$/.test(host) || host.includes(':')) {
    return host;
  }

  const labels = host.split('.').filter(Boolean);
  if (labels.length <= 2) {
    return host;
  }

  const lastTwo = `${labels[labels.length - 2]}.${labels[labels.length - 1]}`;
  if (MULTI_PART_SUFFIXES.has(lastTwo) && labels.length >= 3) {
    return `${labels[labels.length - 3]}.${lastTwo}`;
  }
  return lastTwo;
}

export function isThirdPartyDomain(firstPartyHost: string, targetHost: string): boolean {
  const fp = getRegistrableDomain(firstPartyHost);
  const target = getRegistrableDomain(targetHost);
  if (!fp || !target) return false;
  return fp !== target;
}

/**
 * Strips raw query parameter values and fragments so URLs never persist sensitive data.
 */
export function sanitizeUrl(rawUrl: string): string {
  try {
    const parsed = new URL(rawUrl);
    return `${parsed.origin}${parsed.pathname}`;
  } catch {
    return '[invalid-url]';
  }
}

export function redactSensitiveKeyName(name: string): { redactedName: string; wasRedacted: boolean } {
  if (SENSITIVE_NAME_PATTERN.test(name)) {
    return { redactedName: '[REDACTED_SENSITIVE]', wasRedacted: true };
  }
  return { redactedName: name.slice(0, 80), wasRedacted: false };
}

export function isTrackingPixelPath(rawUrl: string): boolean {
  try {
    const parsed = new URL(rawUrl);
    return TRACKING_PIXEL_PATH_HINT.test(parsed.pathname);
  } catch {
    return false;
  }
}

export async function sha256Prefix(value: string): Promise<string> {
  const encoded = new TextEncoder().encode(value);
  const digest = await crypto.subtle.digest('SHA-256', encoded);
  const hex = Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('');
  return hex.slice(0, 12);
}

/**
 * Inspects URL query parameters locally in memory to detect observable identifier
 * patterns WITHOUT storing raw parameter values.
 */
export async function analyzeQueryParameters(rawUrl: string): Promise<{
  paramNames: string[];
  indicators: IdentifierIndicator[];
}> {
  let parsed: URL;
  try {
    parsed = new URL(rawUrl);
  } catch {
    return { paramNames: [], indicators: [] };
  }

  const paramNamesSet = new Set<string>();
  const indicators: IdentifierIndicator[] = [];

  for (const [rawKey, rawValue] of parsed.searchParams.entries()) {
    const { redactedName } = redactSensitiveKeyName(rawKey);
    paramNamesSet.add(redactedName);

    const value = rawValue.trim();
    if (!value || value.length > 256) continue;

    let patternType: IdentifierIndicator['patternType'] | null = null;

    if (EMAIL_VALUE_REGEX.test(value) || (EMAIL_PARAM_HINT.test(rawKey) && value.includes('@'))) {
      patternType = 'email_pattern';
    } else if (PHONE_PARAM_HINT.test(rawKey) && PHONE_VALUE_REGEX.test(value)) {
      patternType = 'phone_pattern';
    } else if (UUID_VALUE_REGEX.test(value)) {
      patternType = 'uuid_token';
    } else if (LONG_HEX_REGEX.test(value)) {
      patternType = 'long_hex_token';
    }

    if (patternType) {
      const digest = await sha256Prefix(`${rawKey.toLowerCase()}:${value.toLowerCase()}`);
      indicators.push({
        paramName: redactedName,
        patternType,
        sha256Prefix: digest,
      });
    }
  }

  return {
    paramNames: Array.from(paramNamesSet).slice(0, 40),
    indicators: indicators.slice(0, 15),
  };
}

export function isSuspiciousStorageKey(keyName: string): boolean {
  return /(uid|uuid|device[_-]?id|visitor|anon|user[_-]?id|analytics|track|fbp|fbc|ga_|gclid|amplitude|mixpanel|segment|distinct[_-]?id)/i.test(
    keyName
  );
}
