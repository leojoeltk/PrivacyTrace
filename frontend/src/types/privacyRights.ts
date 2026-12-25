export interface PrivacyRightsOverview {
  total_identified_organisations: number;
  organisations_requiring_investigation: number;
  requests_drafted: number;
  requests_submitted: number;
  requests_awaiting_response: number;
  organisation_reported_deletions: number;
  independently_verified_outcomes: number;
  failed_or_rejected_requests: number;
  pending_follow_ups: number;
  evidence_vault_items: number;
  status_breakdown: Record<string, number>;
  is_minor_guardian_mode: boolean;
  jurisdiction: string;
}

export interface PrivacyOrg {
  id: string;
  name: string;
  parent_organisation: string | null;
  legal_entity_name: string | null;
  legal_entity_verified: boolean;
  category: string;
  service_description: string | null;
  ownership_status: 'verified' | 'inferred' | 'unknown' | 'manual';
  ownership_evidence: string | null;
  intelligence_source: string;
  official_website_url: string | null;
  privacy_policy_url: string | null;
  privacy_policy_source: string | null;
  privacy_request_url: string | null;
  privacy_contact_email: string | null;
  dpo_contact_info: string | null;
  consent_management_url: string | null;
  supported_api_type: string | null;
  supported_api_endpoint: string | null;
  is_user_registered: boolean;
  confidence_score: number;
  known_domain_count: number;
  user_observed_requests: number;
  last_verified_at: string | null;
  updated_at: string | null;
}

export interface EvidenceEntry {
  id?: string;
  title: string;
  summary: string;
  source?: string;
  source_url?: string | null;
  confidence_score?: number;
  verified_at?: string | null;
  created_at?: string;
  is_user_entry?: boolean;
}

export interface OrgInvestigation extends PrivacyOrg {
  domains: Array<{
    id: string;
    fqdn: string;
    category: string;
    ownership_status: string;
    first_seen_at: string | null;
    last_seen_at: string | null;
  }>;
  observations: Array<{
    id: string;
    domain_id: string;
    observed_domain: string;
    parent_website: string;
    total_requests: number;
    first_seen_at: string;
    last_seen_at: string;
    evidence_level: string;
    classification: 'tracking_observed' | 'potential_pii_transmission' | 'direct_evidence_pii';
  }>;
  cookie_metadata_summary: {
    total_metadata_rows: number;
    third_party_count: number;
    persistent_count: number;
  };
  potential_data_categories: string[];
  evidence_by_category: Record<string, EvidenceEntry[]>;
  previous_requests: Array<{
    id: string;
    reference_code: string | null;
    request_type: string;
    status: string;
    submitted_at: string | null;
    created_at: string;
  }>;
}

export interface RegistryRecipient {
  id: string;
  domain_id: string;
  domain_name: string;
  parent_website: string;
  first_detected_at: string;
  last_detected_at: string;
  observed_requests: number;
  party_classification: string;
  evidence_level: string;
  classification: 'tracking_observed' | 'potential_pii_transmission' | 'direct_evidence_pii';
  is_known_tracker: boolean;
  organisation_id: string | null;
  organisation_name: string | null;
  official_website_url: string | null;
  privacy_policy_url: string | null;
  privacy_request_url: string | null;
  privacy_contact_email: string | null;
  identification_status: string;
  identification_confidence: number;
  identification_source: string;
}

export interface ConsentItem {
  id: string;
  organisation_id: string | null;
  organisation_name: string | null;
  domain_id: string | null;
  domain_fqdn: string | null;
  purpose: string;
  status: 'unknown' | 'granted' | 'denied' | 'withdrawn' | 'expired' | 'requires_verification';
  source: string;
  is_optional: boolean;
  settings_url: string | null;
  notes: string | null;
  consented_at: string | null;
  withdrawn_at: string | null;
  expires_at: string | null;
  recorded_at: string;
  updated_at: string | null;
  withdrawal_notice: string;
}

export interface JurisdictionInfo {
  code: string;
  label: string;
  framework_name: string;
  authoritative_source: string | null;
  deadline_note: string;
  last_verified_date: string | null;
  disclaimer: string;
}

export interface PrivacyProfile {
  jurisdiction: string;
  default_reminder_interval_days: number;
  evidence_retention_days: number;
  contact_email: string | null;
  has_contact_email: boolean;
  is_minor_guardian_mode: boolean;
  guardian_name: string | null;
  available_jurisdictions: JurisdictionInfo[];
}

export interface VerificationRecord {
  id?: string;
  verification_level: number;
  level_label: string;
  status_message: string;
  scope_claimed?: string | null;
  data_categories_addressed?: string[];
  exceptions_mentioned?: string[];
  backups_or_legal_retention_note?: string | null;
  independent_verification_available: boolean;
  limitations?: string;
  evaluated_by?: string;
  evaluated_at: string;
}

export interface PrivacyRequestItem {
  id: string;
  reference_code: string | null;
  organisation_id: string | null;
  organization_name: string;
  target_domain_id: string | null;
  request_type: string;
  request_type_label: string;
  status: string;
  jurisdiction: string;
  purpose: string | null;
  data_categories: string[];
  recipient_contact: string | null;
  official_target_url: string | null;
  mailto_draft_url: string | null;
  has_supported_api: boolean;
  supported_api_type: string | null;
  contact_email: string | null;
  has_contact_email: boolean;
  account_identifier: string | null;
  has_account_identifier: boolean;
  generated_content: string;
  submission_method: string;
  organisation_reference_number: string | null;
  user_approved_at: string | null;
  submitted_at: string | null;
  acknowledged_at: string | null;
  completed_at: string | null;
  follow_up_due_at: string | null;
  last_update_summary: string | null;
  response_notes: string | null;
  guardian_assisted: boolean;
  is_test_mock: boolean;
  latest_verification: VerificationRecord | null;
  created_at: string;
  updated_at: string | null;
}

export interface PrivacyRequestDetail extends PrivacyRequestItem {
  events: Array<{
    id: string;
    event_type: string;
    old_status: string | null;
    new_status: string | null;
    actor_type: string;
    summary: string;
    details: Record<string, unknown>;
    created_at: string;
  }>;
  responses: Array<{
    id: string;
    response_type: string;
    source: string;
    response_date: string;
    summary_redacted: string;
    scope_claimed: string | null;
    data_categories_addressed: string[];
    exceptions_mentioned: string[];
    retention_reasons: string | null;
    raw_reference_number: string | null;
    is_test_mock: boolean;
    created_at: string;
  }>;
  evidence: VaultEvidenceItem[];
  verifications: VerificationRecord[];
  follow_ups: Array<{
    id: string;
    due_at: string;
    interval_days: number;
    status: string;
    reminder_type: string;
    legal_deadline_source: string | null;
    notes: string | null;
  }>;
}

export interface VaultEvidenceItem {
  id: string;
  privacy_request_id?: string | null;
  organisation_id?: string | null;
  evidence_type: string;
  title: string;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  sha256_hash: string;
  redaction_count: number;
  redaction_notes?: string | null;
  encrypted_at_rest?: boolean;
  retention_until: string | null;
  created_at: string;
}

export interface FollowUpItem {
  id: string;
  privacy_request_id: string;
  reference_code: string | null;
  organization_name: string | null;
  request_status: string | null;
  due_at: string;
  is_overdue: boolean;
  interval_days: number;
  status: string;
  reminder_type: string;
  legal_deadline_source: string | null;
  legal_deadline_verified_at: string | null;
  notes: string | null;
  generated_followup_text: string | null;
  completed_at: string | null;
}
