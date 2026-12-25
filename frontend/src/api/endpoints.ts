import { apiClient } from './client';
import type {
  AlertItem,
  AlertPreferences,
  AlertStatus,
  AnalyticsOverview,
  BehaviourBaseline,
  CookieAnalysisReport,
  DashboardSummary,
  DataFlowItem,
  DetectedTrackerItem,
  DetectionItem,
  DeviceItem,
  DeviceRegisterResponse,
  DomainProfile,
  EvidenceDossier,
  MlModelRecord,
  PaginatedResponse,
  RecipientDomainDetail,
  RecipientGraphEdge,
  RecipientGroupedItem,
  RecipientHistoryItem,
  RecipientOrganisationDetail,
  RecipientOrganisationItem,
  RecipientRequestItem,
  RecipientsOverview,
  RequestTimelineItem,
  RiskCategory,
  TokenPairResponse,
  TrackerIntelStatus,
  TransmissionEvidenceItem,
  UserProfile,
  VisitDetail,
  VisitSummary,
} from '../types/api';

const V1 = '/api/v1';

export const authApi = {
  register: (payload: { email: string; password: string; full_name?: string }) =>
    apiClient.post<UserProfile>(`${V1}/auth/register`, payload).then((r) => r.data),
  login: (payload: { email: string; password: string }) =>
    apiClient.post<TokenPairResponse>(`${V1}/auth/login`, payload).then((r) => r.data),
  logout: (refresh_token: string) =>
    apiClient.post(`${V1}/auth/logout`, { refresh_token }).then((r) => r.data),
  forgotPassword: (email: string) =>
    apiClient.post<{ message: string }>(`${V1}/auth/forgot-password`, { email }).then((r) => r.data),
  resetPassword: (payload: { token: string; new_password: string }) =>
    apiClient.post<{ message: string }>(`${V1}/auth/reset-password`, payload).then((r) => r.data),
  me: (signal?: AbortSignal) =>
    apiClient.get<UserProfile>(`${V1}/auth/me`, { signal }).then((r) => r.data),
  updatePreferences: (payload: { alert_preferences?: AlertPreferences; retention_days?: number }) =>
    apiClient.patch<UserProfile>(`${V1}/auth/preferences`, payload).then((r) => r.data),
  deleteAccount: () => apiClient.delete(`${V1}/auth/data`).then((r) => r.data),
};

export const devicesApi = {
  list: (signal?: AbortSignal) =>
    apiClient.get<DeviceItem[]>(`${V1}/devices`, { signal }).then((r) => r.data),
  register: (payload: { device_name: string; browser_family?: string; extension_version?: string }) =>
    apiClient.post<DeviceRegisterResponse>(`${V1}/devices`, payload).then((r) => r.data),
  createPairingCode: (payload: { device_name: string; browser_family?: string; extension_version?: string }) =>
    apiClient
      .post<{ pairing_code: string; expires_in_seconds: number }>(`${V1}/devices/pairing-code`, payload)
      .then((r) => r.data),
  revoke: (deviceId: string) =>
    apiClient.post(`${V1}/devices/${deviceId}/revoke`).then((r) => r.data),
};

export const telemetryApi = {
  summary: (signal?: AbortSignal) =>
    apiClient.get<DashboardSummary>(`${V1}/summary`, { signal }).then((r) => r.data),
  websites: (
    params: {
      page?: number;
      page_size?: number;
      domain?: string;
      risk?: RiskCategory | '';
      sort_by?: 'started_at' | 'risk_score' | 'trackers';
    },
    signal?: AbortSignal
  ) => {
    const cleanParams = {
      ...params,
      domain: params.domain || undefined,
      risk: params.risk || undefined,
    };
    return apiClient
      .get<PaginatedResponse<VisitSummary>>(`${V1}/websites`, { params: cleanParams, signal })
      .then((r) => r.data);
  },
  visitDetail: (visitId: string, signal?: AbortSignal) =>
    apiClient.get<VisitDetail>(`${V1}/visits/${visitId}`, { signal }).then((r) => r.data),
  visitRequests: (visitId: string, signal?: AbortSignal) =>
    apiClient
      .get<{ visit_id: string; items: RequestTimelineItem[] }>(`${V1}/visits/${visitId}/requests`, {
        signal,
      })
      .then((r) => r.data),
  detections: (
    params: { page?: number; page_size?: number; evidence_level?: string; category?: string },
    signal?: AbortSignal
  ) =>
    apiClient
      .get<PaginatedResponse<DetectionItem>>(`${V1}/detections`, { params, signal })
      .then((r) => r.data),
};

export const alertsApi = {
  list: (
    params: {
      page?: number;
      page_size?: number;
      status?: AlertStatus | '';
      risk_category?: RiskCategory | '';
    },
    signal?: AbortSignal
  ) => {
    const clean = {
      ...params,
      status: params.status || undefined,
      risk_category: params.risk_category || undefined,
    };
    return apiClient
      .get<PaginatedResponse<AlertItem>>(`${V1}/alerts`, { params: clean, signal })
      .then((r) => r.data);
  },
  updateStatus: (alertId: string, status: AlertStatus) =>
    apiClient.patch<AlertItem>(`${V1}/alerts/${alertId}`, { status }).then((r) => r.data),
};

export const intelligenceApi = {
  trackerStatus: (signal?: AbortSignal) =>
    apiClient.get<TrackerIntelStatus>(`${V1}/intelligence/trackers/status`, { signal }).then((r) => r.data),
  refreshTrackers: () =>
    apiClient.post(`${V1}/intelligence/trackers/refresh`, {}).then((r) => r.data),
  detectedTrackers: (signal?: AbortSignal) =>
    apiClient
      .get<{ items: DetectedTrackerItem[] }>(`${V1}/intelligence/trackers/detected`, { signal })
      .then((r) => r.data),
  dataFlows: (params: { page?: number; page_size?: number; evidence_level?: string }, signal?: AbortSignal) =>
    apiClient
      .get<PaginatedResponse<DataFlowItem>>(`${V1}/intelligence/data-flows`, {
        params: { ...params, evidence_level: params.evidence_level || undefined },
        signal,
      })
      .then((r) => r.data),
  cookieAnalysis: (visitId: string, signal?: AbortSignal) =>
    apiClient
      .get<CookieAnalysisReport>(`${V1}/intelligence/cookies/analysis/${visitId}`, { signal })
      .then((r) => r.data),
  evidenceDossier: (detectionId: string, signal?: AbortSignal) =>
    apiClient
      .get<EvidenceDossier>(`${V1}/intelligence/evidence/${detectionId}`, { signal })
      .then((r) => r.data),
  behaviourBaseline: (domain: string, signal?: AbortSignal) =>
    apiClient
      .get<BehaviourBaseline>(`${V1}/intelligence/behaviour/${encodeURIComponent(domain)}`, { signal })
      .then((r) => r.data),
  domainLookup: (fqdn: string, firstParty?: string, signal?: AbortSignal) =>
    apiClient
      .get<DomainProfile>(`${V1}/intelligence/domains/${encodeURIComponent(fqdn)}`, {
        params: firstParty ? { first_party: firstParty } : undefined,
        signal,
      })
      .then((r) => r.data),
  analyticsOverview: (days = 30, signal?: AbortSignal) =>
    apiClient
      .get<AnalyticsOverview>(`${V1}/intelligence/analytics/overview`, { params: { days }, signal })
      .then((r) => r.data),
  getRiskWeights: (signal?: AbortSignal) =>
    apiClient
      .get<{ weights: Record<string, number> }>(`${V1}/intelligence/risk-weights`, { signal })
      .then((r) => r.data),
  saveRiskWeights: (weights: Record<string, number>) =>
    apiClient
      .put<{ weights: Record<string, number> }>(`${V1}/intelligence/risk-weights`, { weights })
      .then((r) => r.data),
  mlModels: (signal?: AbortSignal) =>
    apiClient.get<MlModelRecord[]>(`${V1}/intelligence/ml/models`, { signal }).then((r) => r.data),
  evaluateMl: () => apiClient.post(`${V1}/intelligence/ml/evaluate`).then((r) => r.data),
};

export const recipientsApi = {
  overview: (signal?: AbortSignal) =>
    apiClient.get<RecipientsOverview>(`${V1}/recipients/overview`, { signal }).then((r) => r.data),
  requests: (
    params: {
      page?: number;
      page_size?: number;
      search?: string;
      site?: string;
      evidence_level?: string;
      resource_type?: string;
      grouped?: boolean;
      sort_by?: 'observed_at' | 'destination' | 'frequency';
    },
    signal?: AbortSignal
  ) =>
    apiClient
      .get<{
        grouped: boolean;
        total: number;
        page: number;
        page_size: number;
        items: Array<RecipientRequestItem | RecipientGroupedItem>;
      }>(`${V1}/recipients/requests`, {
        params: {
          ...params,
          search: params.search || undefined,
          site: params.site || undefined,
          evidence_level: params.evidence_level || undefined,
          resource_type: params.resource_type || undefined,
        },
        signal,
      })
      .then((r) => r.data),
  domainDetail: (domain: string, signal?: AbortSignal) =>
    apiClient
      .get<RecipientDomainDetail>(`${V1}/recipients/domains/${encodeURIComponent(domain)}`, { signal })
      .then((r) => r.data),
  organisations: (search?: string, signal?: AbortSignal) =>
    apiClient
      .get<{ items: RecipientOrganisationItem[]; total: number }>(`${V1}/recipients/organisations`, {
        params: search ? { search } : undefined,
        signal,
      })
      .then((r) => r.data),
  organisationDetail: (orgId: string, signal?: AbortSignal) =>
    apiClient
      .get<RecipientOrganisationDetail>(`${V1}/recipients/organisations/${orgId}`, { signal })
      .then((r) => r.data),
  graph: (limit = 40, signal?: AbortSignal) =>
    apiClient
      .get<{ edges: RecipientGraphEdge[]; disclaimer: string }>(`${V1}/recipients/graph`, {
        params: { limit },
        signal,
      })
      .then((r) => r.data),
  history: (params: { site?: string; days?: number }, signal?: AbortSignal) =>
    apiClient
      .get<{ days: number; items: RecipientHistoryItem[] }>(`${V1}/recipients/history`, {
        params: { days: params.days ?? 30, site: params.site || undefined },
        signal,
      })
      .then((r) => r.data),
  evidence: (
    params: { page?: number; page_size?: number; classification?: string },
    signal?: AbortSignal
  ) =>
    apiClient
      .get<PaginatedResponse<TransmissionEvidenceItem>>(`${V1}/recipients/evidence`, {
        params: { ...params, classification: params.classification || undefined },
        signal,
      })
      .then((r) => r.data),
};
