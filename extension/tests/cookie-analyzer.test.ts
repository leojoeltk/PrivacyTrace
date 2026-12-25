import { describe, expect, it } from 'vitest';
import { extractCookieMetadata } from '../src/background/cookie-analyzer';

describe('cookie-analyzer', () => {
  it('extracts metadata while NEVER copying cookie values and redacting sensitive names', () => {
    const fakeCookie = {
      name: 'session_token',
      value: 'TOP_SECRET_AUTH_COOKIE_VALUE_DO_NOT_LEAK',
      domain: '.tracker.example.net',
      path: '/',
      secure: false,
      httpOnly: true,
      sameSite: 'no_restriction',
      session: false,
      expirationDate: Math.floor(Date.now() / 1000) + 86400 * 30,
      hostOnly: false,
      storeId: '0',
    } as chrome.cookies.Cookie;

    const meta = extractCookieMetadata(fakeCookie, 'news.example.com');
    expect(meta.redactedName).toMatch(/^\[REDACTED_[0-9a-f]{8}\]$/);
    expect(meta.wasNameRedacted).toBe(true);
    expect(meta.isThirdParty).toBe(true);
    expect(meta.isSecure).toBe(false);
    expect(meta.isHttpOnly).toBe(true);
    expect(meta.sameSite).toBe('no_restriction');
    expect(meta.isSession).toBe(false);
    expect(meta.lifetimeDays).toBeGreaterThan(29);
    // Strict security check: raw cookie value and name must not appear anywhere
    expect(JSON.stringify(meta)).not.toContain('TOP_SECRET_AUTH_COOKIE_VALUE_DO_NOT_LEAK');
    expect(JSON.stringify(meta)).not.toContain('session_token');

    // Distinct sensitive cookies on same domain must NOT collide
    const otherSensitive = extractCookieMetadata(
      { ...fakeCookie, name: 'csrf_token' } as chrome.cookies.Cookie,
      'news.example.com'
    );
    expect(otherSensitive.redactedName).not.toBe(meta.redactedName);
  });

  it('marks first-party session cookies correctly', () => {
    const fakeCookie = {
      name: 'ui_theme',
      value: 'dark',
      domain: 'news.example.com',
      path: '/',
      secure: true,
      httpOnly: false,
      sameSite: 'lax',
      session: true,
      hostOnly: true,
      storeId: '0',
    } as chrome.cookies.Cookie;

    const meta = extractCookieMetadata(fakeCookie, 'www.news.example.com');
    expect(meta.isThirdParty).toBe(false);
    expect(meta.isSession).toBe(true);
    expect(meta.lifetimeDays).toBeNull();
    expect(meta.redactedName).toBe('ui_theme');
  });
});
