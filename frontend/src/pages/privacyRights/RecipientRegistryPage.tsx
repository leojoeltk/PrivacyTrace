import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ExternalLink, Search } from 'lucide-react';
import { privacyRightsApi } from '../../api/privacyRights';
import { PrivacyRightsNavTabs } from '../../components/PrivacyRightsNavTabs';
import { EmptyState, ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

const TIER_BADGES: Record<string, { label: string; cls: string }> = {
  tracking_observed: {
    label: 'A. Tracking Observed',
    cls: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
  },
  potential_pii_transmission: {
    label: 'B. Potential PII Transmission',
    cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  },
  direct_evidence_pii: {
    label: 'C. Direct Evidence (Metadata)',
    cls: 'bg-red-500/15 text-red-300 border-red-500/30',
  },
};

export const RecipientRegistryPage: React.FC = () => {
  const qc = useQueryClient();
  const [search, setSearch] = useState('');
  const [classification, setClassification] = useState('');
  const [overrideDomain, setOverrideDomain] = useState<{ domainId: string; domainName: string } | null>(null);
  const [selectedOrgId, setSelectedOrgId] = useState('');
  const [reason, setReason] = useState('');

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['pr-registry', search, classification],
    queryFn: ({ signal }) =>
      privacyRightsApi.recipients({ search, classification, page_size: 50 }, signal),
  });
  const { data: orgsData } = useQuery({
    queryKey: ['pr-orgs-picker'],
    queryFn: ({ signal }) => privacyRightsApi.organisations({}, signal),
  });

  const overrideMut = useMutation({
    mutationFn: () =>
      privacyRightsApi.overrideDomainOrg(overrideDomain!.domainId, {
        organisation_id: selectedOrgId,
        reason: reason || undefined,
      }),
    onSuccess: () => {
      setOverrideDomain(null);
      setSelectedOrgId('');
      setReason('');
      qc.invalidateQueries({ queryKey: ['pr-registry'] });
      qc.invalidateQueries({ queryKey: ['pr-orgs'] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-ink">Third-Party Recipient Registry</h1>
        <p className="text-sm text-muted mt-1">
          Observed third-party domains classified strictly by available browser evidence — never assuming personal data collection without proof.
        </p>
      </div>

      <PrivacyRightsNavTabs />

      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-4 w-4 text-muted absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by domain or parent website..."
            className="w-full rounded-lg border border-line bg-surface pl-9 pr-3 py-2 text-sm text-ink"
          />
        </div>
        <select
          value={classification}
          onChange={(e) => setClassification(e.target.value)}
          className="rounded-lg border border-line bg-surface px-3 py-2 text-xs text-ink"
        >
          <option value="">All evidence tiers</option>
          <option value="tracking_observed">A. Tracking Observed</option>
          <option value="potential_pii_transmission">B. Potential PII Transmission</option>
          <option value="direct_evidence_pii">C. Direct Evidence (Metadata)</option>
        </select>
      </div>

      {overrideDomain && (
        <div className="rounded-xl border border-sky-500/30 bg-sky-500/5 p-4 space-y-3 text-xs">
          <div className="font-semibold text-ink">
            Correct Organisation Mapping for <span className="text-accent">{overrideDomain.domainName}</span>
          </div>
          <p className="text-muted">
            This override applies strictly to your account and does not alter global curated intelligence for other users.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <select
              value={selectedOrgId}
              onChange={(e) => setSelectedOrgId(e.target.value)}
              className="rounded-lg border border-line bg-surface px-3 py-2 text-ink"
            >
              <option value="">Select organisation...</option>
              {orgsData?.items.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Evidence / reason for correction (optional)"
              className="rounded-lg border border-line bg-surface px-3 py-2 text-ink"
            />
          </div>
          <div className="flex gap-2">
            <button
              onClick={() => overrideMut.mutate()}
              disabled={!selectedOrgId || overrideMut.isPending}
              className="rounded-lg bg-sky-500 px-3 py-1.5 text-white disabled:opacity-50"
            >
              Save Mapping
            </button>
            <button
              onClick={() => setOverrideDomain(null)}
              className="rounded-lg border border-line px-3 py-1.5 text-muted"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {isLoading && <LoadingSkeleton rows={6} />}
      {error && <ErrorState message="Failed to load recipient registry." onRetry={() => refetch()} />}

      {data && data.items.length === 0 && (
        <EmptyState
          title="No third-party recipients recorded"
          description="Browse websites with the synced Chrome extension to populate your recipient registry."
        />
      )}

      {data && data.items.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-line bg-surface">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line text-[11px] uppercase text-muted">
              <tr>
                <th className="px-4 py-3">Observed Domain</th>
                <th className="px-4 py-3">Parent Site</th>
                <th className="px-4 py-3">Organisation</th>
                <th className="px-4 py-3">Classification</th>
                <th className="px-4 py-3">Requests</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.items.map((row) => {
                const badge = TIER_BADGES[row.classification] || TIER_BADGES.tracking_observed;
                return (
                  <tr key={row.id} className="hover:bg-elevated/40">
                    <td className="px-4 py-3">
                      <div className="font-mono text-ink">{row.domain_name}</div>
                      <div className="text-[10px] text-muted">
                        Last seen {new Date(row.last_detected_at).toLocaleDateString()}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-muted">{row.parent_website}</td>
                    <td className="px-4 py-3">
                      {row.organisation_id ? (
                        <Link
                          to={`/privacy-rights/organisations/${row.organisation_id}`}
                          className="font-medium text-accent hover:underline"
                        >
                          {row.organisation_name}
                        </Link>
                      ) : (
                        <span className="text-muted">Unknown / Unverified</span>
                      )}
                      <div className="text-[10px] text-muted capitalize">
                        {row.identification_status} · {Math.round(row.identification_confidence * 100)}%
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span className={`inline-block rounded border px-2 py-0.5 text-[10px] font-medium ${badge.cls}`}>
                        {badge.label}
                      </span>
                    </td>
                    <td className="px-4 py-3 tabular-nums">{row.observed_requests}</td>
                    <td className="px-4 py-3 text-right whitespace-nowrap space-x-2">
                      {row.privacy_request_url && (
                        <a
                          href={row.privacy_request_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-0.5 text-emerald-400 hover:underline"
                        >
                          Portal <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                      <button
                        onClick={() =>
                          setOverrideDomain({ domainId: row.domain_id, domainName: row.domain_name })
                        }
                        className="rounded border border-line px-2 py-1 text-[11px] text-muted hover:text-ink"
                      >
                        Correct Org
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
