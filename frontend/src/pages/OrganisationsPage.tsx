import React, { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, ExternalLink, Search } from 'lucide-react';
import { extractApiError } from '../api/client';
import { recipientsApi } from '../api/endpoints';
import { RecipientNavTabs } from '../components/RecipientNavTabs';
import { ErrorState, LoadingSkeleton } from '../components/ui/StateViews';

export const OrganisationsPage: React.FC = () => {
  const { orgId } = useParams();
  const [search, setSearch] = useState('');

  const listQ = useQuery({
    queryKey: ['recipientOrgs', search],
    queryFn: ({ signal }) => recipientsApi.organisations(search.trim() || undefined, signal),
    enabled: !orgId,
  });

  const detailQ = useQuery({
    queryKey: ['recipientOrgDetail', orgId],
    queryFn: ({ signal }) => recipientsApi.organisationDetail(orgId!, signal),
    enabled: Boolean(orgId),
  });

  if (orgId) {
    if (detailQ.isLoading) return <LoadingSkeleton rows={6} />;
    if (detailQ.isError || !detailQ.data) {
      return <ErrorState message={extractApiError(detailQ.error)} />;
    }
    const org = detailQ.data;
    return (
      <div className="space-y-5">
        <Link
          to="/recipients/organisations"
          className="inline-flex items-center gap-1.5 text-xs text-muted hover:text-accent"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Organisations
        </Link>
        <div className="card-panel p-5 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h1 className="text-xl font-semibold text-ink">{org.name}</h1>
            <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-semibold uppercase text-emerald-400">
              {org.ownership_status}
            </span>
          </div>
          {org.parent_organisation && (
            <p className="text-xs text-muted">
              Parent company: <strong className="text-ink">{org.parent_organisation}</strong>
            </p>
          )}
          <p className="text-xs text-muted">{org.service_description}</p>
          <p className="text-[11px] text-muted">
            <strong>Ownership evidence:</strong> {org.ownership_evidence} · Source: {org.intelligence_source}
          </p>
          {org.privacy_policy_url && (
            <a
              href={org.privacy_policy_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-xs text-accent hover:underline"
            >
              Privacy Policy <ExternalLink className="h-3 w-3" />
            </a>
          )}
        </div>

        <div className="card-panel overflow-hidden">
          <table className="w-full text-left text-xs">
            <thead className="bg-elevated/60 border-b border-line text-muted uppercase text-[10px]">
              <tr>
                <th className="py-3 px-4">Domain</th>
                <th className="py-3 px-4">Category</th>
                <th className="py-3 px-4">Ownership</th>
                <th className="py-3 px-4">Sites</th>
                <th className="py-3 px-4 text-right">Observed Requests</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {org.domains.map((d) => (
                <tr key={d.fqdn} className="hover:bg-elevated/40">
                  <td className="py-2.5 px-4 font-mono font-semibold text-accent">
                    <Link to={`/recipients/domains/${encodeURIComponent(d.fqdn)}`} className="hover:underline">
                      {d.fqdn}
                    </Link>
                  </td>
                  <td className="py-2.5 px-4 capitalize text-muted">{d.category}</td>
                  <td className="py-2.5 px-4 uppercase text-[10px] text-muted">{d.ownership_status}</td>
                  <td className="py-2.5 px-4 tabular-nums text-ink">{d.contacting_sites}</td>
                  <td className="py-2.5 px-4 text-right tabular-nums text-ink">{d.observed_requests}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-ink">Organisation Intelligence</h1>
        <p className="text-xs text-muted mt-0.5">
          Verified corporate entities linked to tracker and infrastructure domains
        </p>
      </div>
      <RecipientNavTabs />
      <div className="card-panel p-4">
        <div className="relative max-w-md">
          <Search className="h-4 w-4 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Search organisation or parent company…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-lg border border-line bg-elevated pl-9 pr-3 py-1.5 text-xs text-ink"
          />
        </div>
      </div>

      {listQ.isError ? (
        <ErrorState message={extractApiError(listQ.error)} />
      ) : listQ.isLoading ? (
        <LoadingSkeleton rows={6} />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {(listQ.data?.items ?? []).map((o) => (
            <Link
              key={o.id}
              to={`/recipients/organisations/${o.id}`}
              className="card-panel p-4 hover:border-accent transition-colors space-y-2"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-ink">{o.name}</h2>
                  {o.parent_organisation && (
                    <p className="text-[11px] text-muted">Parent: {o.parent_organisation}</p>
                  )}
                </div>
                <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] uppercase font-semibold text-emerald-400">
                  {o.ownership_status}
                </span>
              </div>
              <p className="text-xs text-muted line-clamp-2">{o.service_description}</p>
              <div className="flex items-center justify-between text-[11px] text-muted pt-1 border-t border-line">
                <span>{o.known_domain_count} known domain(s)</span>
                <span className="font-semibold text-ink tabular-nums">
                  {o.user_observed_requests} obs.
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
};
