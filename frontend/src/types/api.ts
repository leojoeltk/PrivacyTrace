export type RiskCategory = 'low' | 'medium' | 'high' | 'critical';

export type EvidenceLevel =
  | 'unverified'
  | 'tracking_detected'
  | 'data_storage_confirmed'
  | 'potential_pii_transmission'
  | 'confirmed_pii_transmission'
  | 'unauthorised_disclosure';

export type AlertStatus = 'unread' | 'read' | 'dismissed' | 'escalated';

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface TokenPairResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_seconds: number;
}

export interface AlertPreferences {
  notifications_enabled: boolean;
  alert_threshold: 'low' | 'medium' | 'high';
  cooldown_seconds: number;
  muted_categories: string[];
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string | null;
  role: string;
  is_active: boolean;
  alert_preferences: AlertPreferences;
  retention_days: number;
  created_at: string;
}

export interface DashboardSummary {
  total_websites_monitored: number;
  total_visits: number;
  total_third_party_requests: number;
  unique_third_party_domains: number;
  known_trackers_detected: number;
  total_cookies_detected: number;
  potential_exposure_events: number;
  confirmed_exposure_events: number;
  unread_alerts: number;
  risk_distribution: Record<RiskCategory, number>;
}

export interface VisitSummary {
  id: string;
  domain: string;
  page_url_sanitized: string;
  started_at: string;
  ended_at: string | null;
  third_party_count: number;
  known_tracker_count: number;
  cookies_count: number;
  risk_score: number | null;
  risk_category: RiskCategory | null;
}

export interface RiskReason {
  code: string;
  description: string;
  points: number;
  source?: string;
}

export interface RiskAssessment {
  id: string;
  visit_id: string;
  rule_score: number;
  ml_anomaly_score: number;
  total_score: number;
  risk_category: RiskCategory;
  ml_status: string;
  model_version: string | null;
  reasons: RiskReason[];
  assessed_at: string;
}

export interface DetectionItem {
  id: string;
  visit_id: string;
  site_domain: string;
  destination_domain: string | null;
  rule_code: string;
  category: string;
  detection_source: string;
  evidence_level: EvidenceLevel;
  confidence_score: number;
  summary: string;
  evidence_payload: Record<string, unknown>;
  detected_at: string;
}

export interface VisitDetail {
  visit: VisitSummary;
  third_party_domains: string[];
  cookies_count: number;
  third_party_cookies_count: number;
  detections: DetectionItem[];
  risk_assessment: RiskAssessment | null;
}

export interface RequestTimelineItem {
  id: string;
  destination_domain: string;
  is_third_party: boolean;
  http_method: string;
  resource_type: string;
  sanitized_path: string;
  query_param_names: string[];
  indicator_count: number;
  observed_at: string;
}

export interface AlertItem {
  id: string;
  detection_event_id: string | null;
  risk_assessment_id: string | null;
  title: string;
  message: string;
  risk_category: RiskCategory;
  evidence_level: string;
  status: AlertStatus;
  delivered_ws: boolean;
  delivered_extension: boolean;
  created_at: string;
  acknowledged_at: string | null;
}

export interface DeviceItem {
  id: string;
  device_name: string;
  browser_family: string;
  extension_version: string;
  is_revoked: boolean;
  monitoring_enabled: boolean;
  last_seen_at: string | null;
  created_at: string;
}

export interface DeviceRegisterResponse {
  id: string;
  device_name: string;
  browser_family: string;
  extension_version: string;
  device_token: string;
  created_at: string;
}

export interface DataFlowItem {
  id: string;
  visit_id: string;
  site_domain: string;
  destination_domain: string;
  resource_type: string;
  is_third_party: boolean;
  request_count: number;
  observed_param_names: string[];
  evidence_level: EvidenceLevel;
  confidence_score: number;
  classification: string;
  first_seen_at: string;
  last_seen_at: string;
}

export interface DetectedTrackerItem {
  domain: string;
  tracker_name: string | null;
  organization: string | null;
  category: string;
  detection_source: string;
  first_detected_at: string | null;
  last_detected_at: string | null;
  observations: number;
  is_verified_tracker: boolean;
}

export interface TrackerIntelStatus {
  total_active_entries: number;
  sources: Array<{ source_list: string; entry_count: number; latest_version: string }>;
  categories: Record<string, number>;
  recent_updates: Array<{
    source_name: string;
    list_version: string;
    domains_added: number;
    domains_updated: number;
    status: string;
    error_message: string | null;
    fetched_at: string | null;
  }>;
}

export interface CookieFinding {
  domain: string;
  key_name: string;
  storage_type: string;
  is_third_party: boolean;
  risk_signals: string[];
  severity: 'informational' | 'low' | 'medium';
  note: string;
}

export interface CookieAnalysisReport {
  total_records: number;
  third_party_count: number;
  persistent_count: number;
  long_lived_count: number;
  missing_secure_count: number;
  missing_httponly_count: number;
  samesite_none_count: number;
  redacted_names_count: number;
  findings: CookieFinding[];
  disclaimer: string;
}

export interface EvidenceDossier {
  detection_id: string;
  visit_id: string;
  website: string;
  destination_domain: string | null;
  rule_code: string;
  detection_category: string;
  evidence_level: EvidenceLevel;
  evidence_description: string;
  evidence_source: string;
  confidence_score: number;
  evidence_payload: Record<string, unknown>;
  ml_prediction: Record<string, unknown> | null;
  risk_score: number | null;
  risk_category: RiskCategory | null;
  risk_explanation: RiskReason[];
  visibility_limitation: string;
  timestamp: string;
}

export interface BehaviourBaseline {
  domain: string;
  status?: string;
  sample_visit_count: number;
  avg_third_party_domains?: number;
  avg_known_trackers?: number;
  avg_persistent_cookies?: number;
  seen_third_party_domains?: string[];
  updated_at?: string | null;
}

export interface DomainProfile {
  domain_name: string;
  parent_domain: string;
  organization: string | null;
  category: string;
  is_third_party: boolean | null;
  is_known_tracker: boolean;
  tracker_name: string | null;
  tracker_severity: number | null;
  intelligence_source: string;
  detection_confidence: number;
  explanation: string;
}

export interface AnalyticsOverview {
  days: number;
  website_risks: Array<{ domain: string; max_risk: number; avg_risk: number; visits: number }>;
  daily_trends: Array<{
    date: string;
    visits: number;
    third_party_requests: number;
    trackers: number;
  }>;
  tracker_categories: Array<{ category: string; count: number }>;
  cookie_stats: {
    total: number;
    third_party: number;
    persistent: number;
    samesite_none: number;
    insecure: number;
  };
}

export interface MlModelRecord {
  model_name: string;
  version: string;
  algorithm: string;
  dataset_provenance: string;
  sample_count: number;
  metrics: Record<string, unknown>;
  limitations: string;
  is_active: boolean;
  trained_at: string | null;
}

export type OwnershipStatus = 'verified' | 'inferred' | 'unknown';

export interface RecipientsOverview {
  total_unique_third_party_domains: number;
  known_tracker_domains: number;
  identified_organisations: number;
  unverified_domains: number;
  websites_contacting_third_parties: number;
  potential_pii_indicators: number;
  evidence_breakdown: Record<string, number>;
}

export interface RecipientRequestItem {
  id: string;
  visit_id: string;
  parent_website: string;
  destination_domain: string;
  sanitized_url: string;
  initiator_domain: string | null;
  http_method: string;
  resource_type: string;
  status_code: number | null;
  query_param_names: string[];
  indicator_count: number;
  evidence_level: EvidenceLevel;
  confidence_score: number;
  tracker_category: string;
  organisation: string | null;
  ownership_status: OwnershipStatus;
  detection_source: string;
  observed_at: string;
}

export interface RecipientGroupedItem {
  destination_domain: string;
  organisation: string | null;
  ownership_status: OwnershipStatus;
  category: string;
  intelligence_source: string;
  request_count: number;
  website_count: number;
  first_seen_at: string;
  last_seen_at: string;
  confidence_score: number;
}

export interface RecipientDomainDetail {
  domain: string;
  parent_domain?: string;
  observed_by_user: boolean;
  ownership_status: OwnershipStatus;
  category: string;
  is_known_tracker: boolean;
  tracker_name: string | null;
  intelligence_source: string;
  confidence_score: number;
  organisation: {
    id: string;
    name: string;
    parent_organisation: string | null;
    ownership_status: OwnershipStatus;
    ownership_evidence: string | null;
    service_description: string | null;
    privacy_policy_url: string | null;
    last_verified_at: string | null;
  } | null;
  total_requests: number;
  first_seen_at: string | null;
  last_seen_at: string | null;
  risk_contribution: number;
  contacting_websites: Array<{
    site_domain: string;
    total_requests: number;
    first_seen_at: string;
    last_seen_at: string;
    evidence_level: EvidenceLevel;
  }>;
  timeline: Array<{
    id: string;
    site_domain: string;
    http_method: string;
    resource_type: string;
    sanitized_path: string;
    query_param_names: string[];
    initiator_domain: string | null;
    evidence_level: EvidenceLevel;
    confidence_score: number;
    observed_at: string;
  }>;
  evidence_events: Array<{
    id: string;
    site_domain: string;
    rule_code: string;
    evidence_level: EvidenceLevel;
    confidence_score: number;
    detection_source: string;
    summary: string;
    detected_at: string;
  }>;
  confirmed_facts: string[];
  inferred_information: string[];
  visibility_limitation: string;
}

export interface RecipientOrganisationItem {
  id: string;
  name: string;
  parent_organisation: string | null;
  category: string;
  service_description: string | null;
  ownership_status: OwnershipStatus;
  ownership_evidence: string | null;
  intelligence_source: string;
  privacy_policy_url: string | null;
  confidence_score: number;
  known_domain_count: number;
  user_observed_requests: number;
  last_verified_at: string | null;
}

export interface RecipientOrganisationDetail {
  id: string;
  name: string;
  parent_organisation: string | null;
  category: string;
  service_description: string | null;
  ownership_status: OwnershipStatus;
  ownership_evidence: string | null;
  intelligence_source: string;
  privacy_policy_url: string | null;
  confidence_score: number;
  last_verified_at: string | null;
  domains: Array<{
    fqdn: string;
    category: string;
    ownership_status: OwnershipStatus;
    observed_requests: number;
    contacting_sites: number;
  }>;
}

export interface RecipientGraphEdge {
  site_domain: string;
  destination_domain: string;
  organisation: string | null;
  organisation_id: string | null;
  ownership_status: OwnershipStatus;
  total_requests: number;
  is_known_tracker: boolean;
  category: string;
  evidence_level: EvidenceLevel;
}

export interface RecipientHistoryItem {
  site_domain: string;
  destination_domain: string;
  organisation: string | null;
  total_requests: number;
  first_seen_at: string;
  last_seen_at: string;
  is_known_tracker: boolean;
  prev_category: string | null;
  latest_category: string;
  classification_changed: boolean;
  evidence_level: EvidenceLevel;
  is_newly_appeared: boolean;
  is_inactive_recently: boolean;
}

export interface TransmissionEvidenceItem {
  id: string;
  parent_website: string;
  destination_domain: string;
  organisation: string | null;
  classification: EvidenceLevel;
  confidence_score: number;
  detection_source: string;
  supporting_evidence: {
    resource_type: string;
    http_method: string;
    query_param_names: string[];
    indicator_count: number;
    initiator_domain: string | null;
  };
  limitations: string;
  observed_at: string;
}
