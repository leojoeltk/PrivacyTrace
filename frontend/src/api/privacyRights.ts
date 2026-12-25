import { apiClient } from './client';
import type {
  ConsentItem,
  FollowUpItem,
  JurisdictionInfo,
  OrgInvestigation,
  PrivacyOrg,
  PrivacyProfile,
  PrivacyRequestDetail,
  PrivacyRequestItem,
  PrivacyRightsOverview,
  RegistryRecipient,
  VaultEvidenceItem,
  VerificationRecord,
} from '../types/privacyRights';

const API = '/api';

export const privacyRightsApi = {
  overview: (signal?: AbortSignal) =>
    apiClient.get<PrivacyRightsOverview>(`${API}/privacy-rights/overview`, { signal }).then((r) => r.data),

  profile: (signal?: AbortSignal) =>
    apiClient.get<PrivacyProfile>(`${API}/privacy-profile`, { signal }).then((r) => r.data),
  updateProfile: (payload: {
    jurisdiction?: string;
    default_reminder_interval_days?: number;
    evidence_retention_days?: number;
    contact_email?: string;
    is_minor_guardian_mode?: boolean;
    guardian_name?: string;
  }) => apiClient.patch<PrivacyProfile>(`${API}/privacy-profile`, payload).then((r) => r.data),

  organisations: (params?: { search?: string; ownership_status?: string; only_observed?: boolean }, signal?: AbortSignal) =>
    apiClient
      .get<{ items: PrivacyOrg[]; total: number }>(`${API}/organisations`, {
        params: {
          search: params?.search || undefined,
          ownership_status: params?.ownership_status || undefined,
          only_observed: params?.only_observed || undefined,
        },
        signal,
      })
      .then((r) => r.data),
  organisationDetail: (orgId: string, signal?: AbortSignal) =>
    apiClient.get<OrgInvestigation>(`${API}/organisations/${orgId}`, { signal }).then((r) => r.data),
  createOrganisation: (payload: Record<string, unknown>) =>
    apiClient.post<PrivacyOrg>(`${API}/organisations`, payload).then((r) => r.data),
  updateOrganisation: (orgId: string, payload: Record<string, unknown>) =>
    apiClient.patch<PrivacyOrg>(`${API}/organisations/${orgId}`, payload).then((r) => r.data),
  addOrgEvidence: (
    orgId: string,
    payload: {
      evidence_category: string;
      title: string;
      summary: string;
      source_url?: string;
      confidence_score?: number;
    }
  ) => apiClient.post(`${API}/organisations/${orgId}/evidence`, payload).then((r) => r.data),
  overrideDomainOrg: (domainId: string, payload: { organisation_id: string; reason?: string }) =>
    apiClient.post(`${API}/domains/${domainId}/organisation-override`, payload).then((r) => r.data),

  recipients: (
    params?: { page?: number; page_size?: number; search?: string; classification?: string },
    signal?: AbortSignal
  ) =>
    apiClient
      .get<{ total: number; page: number; page_size: number; items: RegistryRecipient[] }>(
        `${API}/recipients`,
        {
          params: {
            page: params?.page ?? 1,
            page_size: params?.page_size ?? 25,
            search: params?.search || undefined,
            classification: params?.classification || undefined,
          },
          signal,
        }
      )
      .then((r) => r.data),

  consents: (params?: { status?: string; organisation_id?: string }, signal?: AbortSignal) =>
    apiClient
      .get<{ items: ConsentItem[]; total: number; withdrawal_notice: string }>(`${API}/consents`, {
        params: {
          status: params?.status || undefined,
          organisation_id: params?.organisation_id || undefined,
        },
        signal,
      })
      .then((r) => r.data),
  createConsent: (payload: Record<string, unknown>) =>
    apiClient.post<ConsentItem>(`${API}/consents`, payload).then((r) => r.data),
  updateConsent: (id: string, payload: Record<string, unknown>) =>
    apiClient.patch<ConsentItem>(`${API}/consents/${id}`, payload).then((r) => r.data),
  withdrawConsent: (id: string, payload: { notes?: string; confirmed_by_user: boolean }) =>
    apiClient.post(`${API}/consents/${id}/withdraw`, payload).then((r) => r.data),

  previewTemplate: (params: {
    request_type: string;
    organisation_name: string;
    jurisdiction: string;
    observed_domain?: string;
    guardian_assisted?: boolean;
  }) =>
    apiClient
      .get<{
        subject: string;
        body: string;
        jurisdiction_code: string;
        framework_name: string;
        deadline_note: string;
        disclaimer: string;
        available_jurisdictions: JurisdictionInfo[];
        request_types: Array<{ code: string; label: string }>;
      }>(`${API}/privacy-requests/templates`, { params })
      .then((r) => r.data),

  requests: (params?: { status?: string; request_type?: string }, signal?: AbortSignal) =>
    apiClient
      .get<{ items: PrivacyRequestItem[]; total: number }>(`${API}/privacy-requests`, {
        params: {
          status: params?.status || undefined,
          request_type: params?.request_type || undefined,
        },
        signal,
      })
      .then((r) => r.data),
  requestDetail: (id: string, signal?: AbortSignal) =>
    apiClient.get<PrivacyRequestDetail>(`${API}/privacy-requests/${id}`, { signal }).then((r) => r.data),
  createRequest: (payload: Record<string, unknown>) =>
    apiClient.post<PrivacyRequestItem>(`${API}/privacy-requests`, payload).then((r) => r.data),
  updateRequest: (id: string, payload: Record<string, unknown>) =>
    apiClient.patch<PrivacyRequestItem>(`${API}/privacy-requests/${id}`, payload).then((r) => r.data),
  approveRequest: (id: string, payload: { confirmed_by_user: boolean; guardian_confirmed?: boolean; notes?: string }) =>
    apiClient.post<PrivacyRequestItem>(`${API}/privacy-requests/${id}/approve`, payload).then((r) => r.data),
  submitRequest: (id: string, payload: Record<string, unknown>) =>
    apiClient.post<PrivacyRequestItem>(`${API}/privacy-requests/${id}/submit`, payload).then((r) => r.data),
  addEvent: (id: string, payload: { event_type: string; new_status?: string; summary: string }) =>
    apiClient.post(`${API}/privacy-requests/${id}/events`, payload).then((r) => r.data),
  recordResponse: (id: string, payload: Record<string, unknown>) =>
    apiClient.post(`${API}/privacy-requests/${id}/responses`, payload).then((r) => r.data),
  evaluateVerification: (id: string, payload: Record<string, unknown>) =>
    apiClient.post<VerificationRecord>(`${API}/privacy-requests/${id}/verification`, payload).then((r) => r.data),
  followupDraft: (id: string) =>
    apiClient
      .post<{ draft_text: string; mailto_draft_url: string | null }>(`${API}/privacy-requests/${id}/followup-draft`)
      .then((r) => r.data),

  uploadEvidence: (reqId: string, file: File, evidenceType: string, title: string, redactionNotes?: string) => {
    const form = new FormData();
    form.append('file', file);
    form.append('evidence_type', evidenceType);
    form.append('title', title);
    if (redactionNotes) form.append('redaction_notes', redactionNotes);
    return apiClient
      .post<VaultEvidenceItem>(`${API}/privacy-requests/${reqId}/evidence`, form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      .then((r) => r.data);
  },
  vaultList: (signal?: AbortSignal) =>
    apiClient.get<{ items: VaultEvidenceItem[]; total: number }>(`${API}/evidence-vault`, { signal }).then((r) => r.data),
  vaultDownload: async (evidenceId: string, filename: string) => {
    const res = await apiClient.get(`${API}/evidence-vault/${evidenceId}/download`, {
      responseType: 'blob',
    });
    const url = window.URL.createObjectURL(res.data);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },
  vaultDelete: (evidenceId: string) =>
    apiClient.delete(`${API}/evidence-vault/${evidenceId}`).then((r) => r.data),

  followUps: (status?: string, signal?: AbortSignal) =>
    apiClient
      .get<{ items: FollowUpItem[]; total: number }>(`${API}/follow-ups`, {
        params: status ? { status } : undefined,
        signal,
      })
      .then((r) => r.data),
  createFollowUp: (payload: Record<string, unknown>) =>
    apiClient.post(`${API}/follow-ups`, payload).then((r) => r.data),
  updateFollowUp: (id: string, payload: Record<string, unknown>) =>
    apiClient.patch(`${API}/follow-ups/${id}`, payload).then((r) => r.data),
};
