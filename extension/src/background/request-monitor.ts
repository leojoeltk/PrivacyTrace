import { TrackerDetector } from '../intelligence/tracker-detector';
import {
  analyzeQueryParameters,
  extractDomainFromUrl,
  isThirdPartyDomain,
  isTrackingPixelPath,
  sanitizeUrl,
} from '../shared/domain-utils';
import type {
  DetectionRecord,
  EvidenceLevel,
  MonitoredRequestEvent,
  RiskCategory,
} from '../shared/types';

export interface AnalyzedRequestResult {
  event: MonitoredRequestEvent;
  detection: DetectionRecord | null;
}

function deriveRiskCategory(severity: number, evidence: EvidenceLevel): RiskCategory {
  if (evidence === 'confirmed_pii_transmission') return 'high';
  if (evidence === 'potential_pii_transmission' || severity >= 8) return 'high';
  if (severity >= 5 || evidence === 'tracking_detected') return 'medium';
  return 'low';
}

/**
 * Analyses a single observable browser request from chrome.webRequest.onBeforeRequest.
 * Respects MV3 limits: never inspects encrypted HTTPS payloads or captures raw query values.
 */
export async function analyzeWebRequest(
  details: Pick<
    chrome.webRequest.WebRequestBodyDetails,
    'url' | 'tabId' | 'type' | 'method' | 'initiator' | 'timeStamp'
  >,
  firstPartyDomain: string,
  visitId: string,
  detector: TrackerDetector
): Promise<AnalyzedRequestResult | null> {
  const destinationDomain = extractDomainFromUrl(details.url);
  if (!destinationDomain) return null;

  const initiatorDomain = details.initiator ? extractDomainFromUrl(details.initiator) : null;
  const isThirdParty = isThirdPartyDomain(firstPartyDomain, destinationDomain);
  const sanitized = sanitizeUrl(details.url);
  const trackerMatch = isThirdParty ? detector.matchDomain(destinationDomain) : null;
  const isPixelHeuristic =
    isThirdParty &&
    (details.type === 'image' || details.type === 'ping') &&
    isTrackingPixelPath(details.url);

  // Inspect query parameters locally in memory (values discarded immediately)
  const { paramNames, indicators } = isThirdParty
    ? await analyzeQueryParameters(details.url)
    : { paramNames: [], indicators: [] };

  let evidenceLevel: EvidenceLevel = 'unverified';
  let detection: DetectionRecord | null = null;
  const timestamp = new Date(details.timeStamp || Date.now()).toISOString();

  const hasEmailOrPhone = indicators.some(
    (i) => i.patternType === 'email_pattern' || i.patternType === 'phone_pattern'
  );
  const hasTokenOrUuid = indicators.some(
    (i) => i.patternType === 'uuid_token' || i.patternType === 'long_hex_token'
  );

  if (hasEmailOrPhone) {
    evidenceLevel = 'confirmed_pii_transmission';
    const matched = indicators.filter(
      (i) => i.patternType === 'email_pattern' || i.patternType === 'phone_pattern'
    );
    const paramList = matched.map((m) => m.paramName).join(', ');
    detection = {
      id: crypto.randomUUID(),
      ruleCode: 'URL_DIRECT_IDENTIFIER_3P',
      siteDomain: firstPartyDomain,
      destinationDomain,
      trackerName: trackerMatch?.name ?? null,
      category: 'identifier',
      detectionSource: 'url_pattern_analyzer',
      evidenceLevel,
      riskCategory: 'high',
      summary: `Observable email/phone pattern in query parameter (${paramList}) sent to ${destinationDomain}. Value redacted locally.`,
      timestamp,
    };
  } else if (hasTokenOrUuid && trackerMatch) {
    evidenceLevel = 'potential_pii_transmission';
    detection = {
      id: crypto.randomUUID(),
      ruleCode: 'TRACKER_IDENTIFIER_TOKEN_3P',
      siteDomain: firstPartyDomain,
      destinationDomain,
      trackerName: trackerMatch.name,
      category: trackerMatch.category,
      detectionSource: trackerMatch.source,
      evidenceLevel,
      riskCategory: 'high',
      summary: `Tracker ${trackerMatch.name} (${destinationDomain}) received a persistent-style token/UUID query parameter (redacted locally).`,
      timestamp,
    };
  } else if (trackerMatch) {
    evidenceLevel = 'tracking_detected';
    detection = {
      id: crypto.randomUUID(),
      ruleCode: `KNOWN_TRACKER_${trackerMatch.category.toUpperCase()}`,
      siteDomain: firstPartyDomain,
      destinationDomain,
      trackerName: trackerMatch.name,
      category: trackerMatch.category,
      detectionSource: trackerMatch.source,
      evidenceLevel,
      riskCategory: deriveRiskCategory(trackerMatch.severity, evidenceLevel),
      summary: `Known ${trackerMatch.category.replace('_', ' ')} tracker ${trackerMatch.name} (${destinationDomain}) contacted. No personal identifier observed in URL metadata.`,
      timestamp,
    };
  } else if (isPixelHeuristic) {
    evidenceLevel = 'tracking_detected';
    detection = {
      id: crypto.randomUUID(),
      ruleCode: 'TRACKING_PIXEL_HEURISTIC',
      siteDomain: firstPartyDomain,
      destinationDomain,
      trackerName: null,
      category: 'analytics',
      detectionSource: 'pixel_path_heuristic',
      evidenceLevel,
      riskCategory: 'medium',
      summary: `Possible tracking pixel/beacon (${details.type}) requested from ${destinationDomain}.`,
      timestamp,
    };
  }

  const event: MonitoredRequestEvent = {
    id: crypto.randomUUID(),
    tabId: details.tabId,
    visitId,
    firstPartyDomain,
    destinationDomain,
    sanitizedUrl: sanitized,
    initiatorDomain,
    resourceType: details.type,
    httpMethod: details.method || 'GET',
    isThirdParty,
    isPixelHeuristic,
    queryParamNames: paramNames,
    identifierIndicators: indicators,
    trackerMatch,
    evidenceLevel,
    timestamp,
  };

  return { event, detection };
}
