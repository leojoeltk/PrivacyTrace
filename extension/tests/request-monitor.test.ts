import { describe, expect, it } from 'vitest';
import seedDataset from '../data/trackers.json';
import { analyzeWebRequest } from '../src/background/request-monitor';
import { TrackerDetector, validateNativeDataset } from '../src/intelligence/tracker-detector';

function buildDetector(): TrackerDetector {
  const detector = new TrackerDetector();
  detector.loadDataset(validateNativeDataset(seedDataset)!);
  return detector;
}

describe('request-monitor', () => {
  it('marks plain unknown third-party requests as unverified (no false PII claim)', async () => {
    const res = await analyzeWebRequest(
      {
        url: 'https://cdn.example-fonts.org/fonts/inter.woff2',
        tabId: 1,
        type: 'font',
        method: 'GET',
        initiator: 'https://site.example.com',
        timeStamp: Date.now(),
      },
      'site.example.com',
      'visit-1',
      buildDetector()
    );
    expect(res).not.toBeNull();
    expect(res!.event.isThirdParty).toBe(true);
    expect(res!.event.evidenceLevel).toBe('unverified');
    expect(res!.detection).toBeNull();
  });

  it('flags known tracker requests as tracking_detected without claiming PII leak', async () => {
    const res = await analyzeWebRequest(
      {
        url: 'https://www.google-analytics.com/g/collect?v=2&tid=G-1234',
        tabId: 1,
        type: 'xmlhttprequest',
        method: 'POST',
        initiator: 'https://site.example.com',
        timeStamp: Date.now(),
      },
      'site.example.com',
      'visit-1',
      buildDetector()
    );
    expect(res!.event.trackerMatch?.name).toBe('Google Analytics');
    expect(res!.event.evidenceLevel).toBe('tracking_detected');
    expect(res!.detection?.ruleCode).toBe('KNOWN_TRACKER_ANALYTICS');
  });

  it('escalates observable email in third-party query string to confirmed_pii_transmission (redacted)', async () => {
    const res = await analyzeWebRequest(
      {
        url: 'https://stats.unknown-broker.test/sync?email=jane.doe@example.com',
        tabId: 1,
        type: 'image',
        method: 'GET',
        initiator: 'https://site.example.com',
        timeStamp: Date.now(),
      },
      'site.example.com',
      'visit-1',
      buildDetector()
    );
    expect(res!.event.evidenceLevel).toBe('confirmed_pii_transmission');
    expect(res!.detection?.riskCategory).toBe('high');
    // Raw email must never persist in event or detection record
    expect(JSON.stringify(res)).not.toContain('jane.doe@example.com');
  });

  it('flags tracker receiving UUID token as potential_pii_transmission', async () => {
    const res = await analyzeWebRequest(
      {
        url: 'https://pixel.doubleclick.net/r?id=550e8400-e29b-41d4-a716-446655440000',
        tabId: 1,
        type: 'image',
        method: 'GET',
        initiator: 'https://site.example.com',
        timeStamp: Date.now(),
      },
      'site.example.com',
      'visit-1',
      buildDetector()
    );
    expect(res!.event.evidenceLevel).toBe('potential_pii_transmission');
    expect(res!.detection?.riskCategory).toBe('high');
  });
});
