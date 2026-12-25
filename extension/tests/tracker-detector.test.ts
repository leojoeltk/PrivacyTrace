import { describe, expect, it } from 'vitest';
import seedDataset from '../data/trackers.json';
import {
  TrackerDetector,
  parseDisconnectServicesJson,
  validateNativeDataset,
} from '../src/intelligence/tracker-detector';

describe('TrackerDetector', () => {
  it('loads curated seed dataset and matches subdomains accurately', () => {
    const validated = validateNativeDataset(seedDataset);
    expect(validated).not.toBeNull();
    const detector = new TrackerDetector();
    detector.loadDataset(validated!);

    const exact = detector.matchDomain('doubleclick.net');
    expect(exact?.name).toBe('Google DoubleClick');
    expect(exact?.category).toBe('advertising');

    const sub = detector.matchDomain('stats.g.doubleclick.net');
    expect(sub?.domain).toBe('doubleclick.net');

    // Negative test: unrelated legitimate domain must NOT match
    expect(detector.matchDomain('wikipedia.org')).toBeNull();
    expect(detector.matchDomain('notdoubleclick.net')).toBeNull();
  });

  it('parses upstream Disconnect Services JSON format', () => {
    const sampleDisconnect = {
      categories: {
        Advertising: [
          { ExampleAd: { 'https://examplead.test/': ['examplead.test', 'cdn.examplead.test'] } },
        ],
        Analytics: [{ ExampleStats: { 'https://exstats.test/': ['exstats.test'] } }],
      },
    };
    const parsed = parseDisconnectServicesJson(sampleDisconnect);
    expect(parsed).not.toBeNull();
    expect(parsed!.trackers.length).toBe(3);
    expect(parsed!.trackers.find((t) => t.domain === 'examplead.test')?.category).toBe('advertising');
  });

  it('rejects non-HTTPS tracker list update URLs', async () => {
    const detector = new TrackerDetector();
    const res = await detector.fetchAndMergeFromUrl('http://insecure.example.com/list.json');
    expect(res.ok).toBe(false);
    expect(res.error).toContain('HTTPS');
  });
});
