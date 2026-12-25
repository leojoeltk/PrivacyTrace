import { describe, expect, it } from 'vitest';
import {
  analyzeQueryParameters,
  extractDomainFromUrl,
  getRegistrableDomain,
  isMonitorableUrl,
  isThirdPartyDomain,
  isTrackingPixelPath,
  redactSensitiveKeyName,
  sanitizeUrl,
} from '../src/shared/domain-utils';

describe('domain-utils', () => {
  it('extracts normalized domains and rejects non-HTTP schemes', () => {
    expect(extractDomainFromUrl('https://WWW.Example.COM/path?a=1')).toBe('www.example.com');
    expect(extractDomainFromUrl('chrome://extensions/')).toBeNull();
    expect(isMonitorableUrl('chrome-extension://abcdef/popup.html')).toBe(false);
    expect(isMonitorableUrl('https://example.com')).toBe(true);
  });

  it('handles multi-part public suffixes for 1P vs 3P classification', () => {
    expect(getRegistrableDomain('shop.example.co.uk')).toBe('example.co.uk');
    expect(isThirdPartyDomain('www.example.co.uk', 'cdn.example.co.uk')).toBe(false);
    expect(isThirdPartyDomain('www.example.co.uk', 'tracker.other.co.uk')).toBe(true);
    expect(isThirdPartyDomain('app.mysite.com', 'stats.doubleclick.net')).toBe(true);
  });

  it('strips raw query values and fragments when sanitizing URLs', () => {
    expect(sanitizeUrl('https://example.com/checkout?email=alice@test.com&token=secret#frag')).toBe(
      'https://example.com/checkout'
    );
  });

  it('redacts sensitive cookie/storage key names', () => {
    expect(redactSensitiveKeyName('session_id')).toEqual({
      redactedName: '[REDACTED_SENSITIVE]',
      wasRedacted: true,
    });
    expect(redactSensitiveKeyName('PHPSESSID').wasRedacted).toBe(true);
    expect(redactSensitiveKeyName('authToken').wasRedacted).toBe(true);
    expect(redactSensitiveKeyName('_ga')).toEqual({ redactedName: '_ga', wasRedacted: false });
  });

  it('detects observable identifier patterns in query strings without storing raw values', async () => {
    const result = await analyzeQueryParameters(
      'https://tracker.example.net/collect?email=user@example.org&uid=550e8400-e29b-41d4-a716-446655440000&auth_token=supersecret'
    );
    expect(result.paramNames).toContain('email');
    expect(result.paramNames).toContain('[REDACTED_SENSITIVE]');
    expect(result.indicators.some((i) => i.patternType === 'email_pattern')).toBe(true);
    expect(result.indicators.some((i) => i.patternType === 'uuid_token')).toBe(true);
    // Guarantee raw email is NOT stored anywhere in indicator payload
    expect(JSON.stringify(result)).not.toContain('user@example.org');
    expect(JSON.stringify(result)).not.toContain('supersecret');
  });

  it('identifies tracking pixel paths accurately', () => {
    expect(isTrackingPixelPath('https://cdn.example.net/pixel?id=1')).toBe(true);
    expect(isTrackingPixelPath('https://cdn.example.net/assets/logo.png')).toBe(false);
  });
});
