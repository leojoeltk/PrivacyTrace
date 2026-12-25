import React, { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, ExternalLink, PlusCircle, ShieldQuestion } from 'lucide-react';
import { privacyRightsApi } from '../../api/privacyRights';
import { PrivacyRightsNavTabs, STATUS_CLASSES, STATUS_LABELS } from '../../components/PrivacyRightsNavTabs';
import { ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

const EVIDENCE_CAT_LABELS: Record<string, string> = {
  browser_metadata: 'Directly Observed Browser Metadata',
  cookie_metadata: 'Cookie Metadata (values never read)',
  storage_metadata: 'Storage Metadata (secrets never read)',
  user_provided: 'User-Provided Evidence',
  org_confirmed: 'Organisation-Confirmed Information',
  unverified: 'Unknown / Unverified Information',
};

export const OrgInvestigationPage: React.FC = () => {
  const { orgId } = useParams<{ orgId: string }>();
  const qc = useQueryClient();
  const [evCat, setEvCat] = useState('user_provided');
  const [evTitle, setEvTitle] = useState('');
  const [evSummary, setEvSummary] = useState('');
  const [evUrl, setEvUrl] = useState('');

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['pr-org-detail', orgId],
    queryFn: ({ signal }) => privacyRightsApi.organisationDetail(orgId!, signal),
    enabled: Boolean(orgId),
  });

  const addEvMut = useMutation({
    mutationFn: () =>
      privacyRightsApi.addOrgEvidence(orgId!, {
        evidence_category: evCat,
        title: evTitle,
        summary: evSummary,
        source_url: evUrl || undefined,
      }),
    onSuccess: () => {
      setEvTitle('');
      setEvSummary('');
      setEvUrl('');
      qc.invalidateQueries({ queryKey: ['pr-org-detail', orgId] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            to="/privacy-rights/organisations"
            className="inline-flex items-center gap-1 text-xs text-muted hover:text-ink mb-2"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Organisations
          </Link>
          <h1 className="text-2xl font-bold text-ink">
            {data ? data.name : 'Organisation Investigation'}
          </h1>
          {data?.legal_entity_name && (
            <p className="text-xs text-muted mt-0.5">
              Legal entity: {data.legal_entity_name} ({data.legal_entity_verified ? 'Verified' : 'Unverified distinction'})
            </p>
          )}
        </div>
        {data && (
          <Link
            to={`/privacy-rights/requests/new?orgId=${data.id}`}
            className="rounded-lg bg-sky-500 px-4 py-2 text-xs font-medium text-white hover:bg-sky-400"
          >
            Create Privacy / Deletion Request
          </Link>
        )}
      </div>

      <PrivacyRightsNavTabs />

      {isLoading && <LoadingSkeleton rows={6} />}
      {error && <ErrorState message="Could not load organisation investigation." onRetry={() => refetch()} />}

      {data && (
        <div className="space-y-6">
          {/* Official links & confidence */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="lg:col-span-2 rounded-xl border border-line bg-surface p-5 space-y-3 text-xs">
              <h2 className="text-sm font-semibold text-ink">Organisation & Official Contacts</h2>
              <p className="text-muted">{data.service_description || 'No service description recorded.'}</p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                <div>
                  <span className="text-muted block">Ownership Status</span>
                  <span className="font-medium text-ink capitalize">
                    {data.ownership_status} ({Math.round(data.confidence_score * 100)}% confidence)
                  </span>
                </div>
                <div>
                  <span className="text-muted block">Privacy Contact Email</span>
                  <span className="font-medium text-ink">
                    {data.privacy_contact_email || 'Not recorded (never invented)'}
                  </span>
                </div>
                <div>
                  <span className="text-muted block">Official Links</span>
                  <div className="flex flex-wrap gap-3 mt-1">
                    {data.official_website_url && (
                      <a href={data.official_website_url} target="_blank" rel="noreferrer" className="text-accent hover:underline inline-flex items-center gap-1">
                        Website <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                    {data.privacy_policy_url && (
                      <a href={data.privacy_policy_url} target="_blank" rel="noreferrer" className="text-accent hover:underline inline-flex items-center gap-1">
                        Privacy Policy <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                    {data.privacy_request_url && (
                      <a href={data.privacy_request_url} target="_blank" rel="noreferrer" className="text-emerald-400 hover:underline inline-flex items-center gap-1">
                        Request Portal <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                    {data.consent_management_url && (
                      <a href={data.consent_management_url} target="_blank" rel="noreferrer" className="text-amber-400 hover:underline inline-flex items-center gap-1">
                        Consent Settings <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>
                </div>
                <div>
                  <span className="text-muted block">Observed Footprint</span>
                  <span className="font-medium text-ink">
                    {data.user_observed_requests} requests · {data.domains.length} domain(s) ·{' '}
                    {data.cookie_metadata_summary.total_metadata_rows} cookie metadata rows
                  </span>
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-line bg-surface p-5 space-y-2 text-xs">
              <div className="flex items-center gap-2 font-semibold text-ink text-sm">
                <ShieldQuestion className="h-4 w-4 text-amber-400" />
                Potential Data Categories
              </div>
              {data.potential_data_categories.length === 0 ? (
                <p className="text-muted">No personal data observations recorded yet for this organisation.</p>
              ) : (
                <ul className="list-disc pl-4 space-y-1 text-muted">
                  {data.potential_data_categories.map((cat) => (
                    <li key={cat}>{cat}</li>
                  ))}
                </ul>
              )}
              <p className="text-[11px] text-amber-300/80 pt-2">
                Browser observations indicate potential metadata exposure only — never confirmed server-side retention.
              </p>
            </div>
          </div>

          {/* 6 Evidence Categories */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {Object.entries(EVIDENCE_CAT_LABELS).map(([catKey, label]) => {
              const entries = data.evidence_by_category[catKey] || [];
              return (
                <div key={catKey} className="rounded-xl border border-line bg-surface p-4 space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-ink">{label}</h3>
                  {entries.length === 0 ? (
                    <p className="text-xs text-muted">None recorded.</p>
                  ) : (
                    <div className="space-y-2">
                      {entries.map((ev, idx) => (
                        <div key={ev.id || idx} className="rounded-lg border border-line bg-elevated/40 p-2.5 text-xs">
                          <div className="font-medium text-ink">{ev.title}</div>
                          <p className="text-muted mt-0.5">{ev.summary}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Add Evidence Entry */}
          <div className="rounded-xl border border-line bg-surface p-5 space-y-3 text-xs">
            <div className="flex items-center gap-2 font-semibold text-sm text-ink">
              <PlusCircle className="h-4 w-4 text-sky-400" /> Record Additional Evidence
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <select
                value={evCat}
                onChange={(e) => setEvCat(e.target.value)}
                className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              >
                {Object.entries(EVIDENCE_CAT_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
              <input
                value={evTitle}
                onChange={(e) => setEvTitle(e.target.value)}
                placeholder="Evidence title *"
                className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              />
              <input
                value={evUrl}
                onChange={(e) => setEvUrl(e.target.value)}
                placeholder="Source URL (optional)"
                className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              />
              <textarea
                value={evSummary}
                onChange={(e) => setEvSummary(e.target.value)}
                placeholder="Describe observed facts (never paste passwords, tokens, or raw cookies)..."
                rows={2}
                className="md:col-span-3 rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              />
            </div>
            <button
              onClick={() => addEvMut.mutate()}
              disabled={!evTitle.trim() || evSummary.trim().length < 5 || addEvMut.isPending}
              className="rounded-lg bg-sky-500 px-3.5 py-1.5 text-white font-medium disabled:opacity-50"
            >
              Save Evidence
            </button>
          </div>

          {/* Previous Requests */}
          <div className="rounded-xl border border-line bg-surface p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink">Previous Requests for {data.name}</h2>
            {data.previous_requests.length === 0 ? (
              <p className="text-xs text-muted">No privacy requests created yet for this organisation.</p>
            ) : (
              <div className="space-y-2">
                {data.previous_requests.map((pr) => (
                  <Link
                    key={pr.id}
                    to={`/privacy-rights/requests/${pr.id}`}
                    className="flex items-center justify-between rounded-lg border border-line bg-elevated/40 px-3 py-2 text-xs hover:bg-elevated"
                  >
                    <span className="font-medium text-ink">
                      {pr.reference_code || pr.id.slice(0, 8)} · {pr.request_type}
                    </span>
                    <span
                      className={`rounded border px-2 py-0.5 text-[10px] font-medium ${
                        STATUS_CLASSES[pr.status] || 'border-line text-muted'
                      }`}
                    >
                      {STATUS_LABELS[pr.status] || pr.status}
                    </span>
                  </Link>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
