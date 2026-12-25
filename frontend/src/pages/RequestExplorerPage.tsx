import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight, Search } from 'lucide-react';
import { extractApiError } from '../api/client';
import { recipientsApi } from '../api/endpoints';
import { RecipientNavTabs } from '../components/RecipientNavTabs';
import { EvidenceBadge } from '../components/ui/EvidenceBadge';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/ui/StateViews';
import type { RecipientGroupedItem, RecipientRequestItem } from '../types/api';

export const RequestExplorerPage: React.FC = () => {
  const [search, setSearch] = useState('');
  const [site, setSite] = useState('');
  const [evidenceLevel, setEvidenceLevel] = useState('');
  const [grouped, setGrouped] = useState(false);
  const [sortBy, setSortBy] = useState<'observed_at' | 'destination' | 'frequency'>('observed_at');
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const query = useQuery({
    queryKey: ['recipientRequests', { page, search, site, evidenceLevel, grouped, sortBy }],
    queryFn: ({ signal }) =>
      recipientsApi.requests(
        {
          page,
          page_size: pageSize,
          search: search.trim(),
          site: site.trim(),
          evidence_level: evidenceLevel,
          grouped,
          sort_by: sortBy,
        },
        signal
      ),
  });

  const totalPages = Math.max(1, Math.ceil((query.data?.total ?? 0) / pageSize));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-ink">Third-Party Request Explorer</h1>
        <p className="text-xs text-muted mt-0.5">
          Every recorded third-party request with sensitive parameters redacted before storage
        </p>
      </div>

      <RecipientNavTabs />

      <div className="card-panel p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[180px]">
          <Search className="h-4 w-4 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Search domain, org, or path…"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            className="w-full rounded-lg border border-line bg-elevated pl-9 pr-3 py-1.5 text-xs text-ink"
          />
        </div>
        <input
          type="text"
          placeholder="Parent website…"
          value={site}
          onChange={(e) => {
            setSite(e.target.value);
            setPage(1);
          }}
          className="w-40 rounded-lg border border-line bg-elevated px-3 py-1.5 text-xs text-ink"
        />
        <select
          aria-label="Filter evidence classification"
          value={evidenceLevel}
          onChange={(e) => {
            setEvidenceLevel(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-line bg-elevated px-3 py-1.5 text-xs text-ink"
        >
          <option value="">All evidence tiers</option>
          <option value="tracking_detected">Tracking detected</option>
          <option value="potential_pii_transmission">Potential PII</option>
          <option value="confirmed_pii_transmission">Supported by evidence</option>
          <option value="unverified">Unverified</option>
        </select>
        <select
          aria-label="Sort requests"
          value={sortBy}
          onChange={(e) => {
            setSortBy(e.target.value as 'observed_at' | 'destination' | 'frequency');
            setPage(1);
          }}
          className="rounded-lg border border-line bg-elevated px-3 py-1.5 text-xs text-ink"
        >
          <option value="observed_at">Most recent</option>
          <option value="destination">Destination (A–Z)</option>
          {grouped && <option value="frequency">Highest frequency</option>}
        </select>
        <label className="inline-flex items-center gap-2 text-xs text-ink cursor-pointer">
          <input
            type="checkbox"
            checked={grouped}
            onChange={(e) => {
              setGrouped(e.target.checked);
              if (!e.target.checked && sortBy === 'frequency') setSortBy('observed_at');
              setPage(1);
            }}
            className="accent-sky-400"
          />
          Group by domain
        </label>
      </div>

      {query.isError ? (
        <ErrorState message={extractApiError(query.error)} onRetry={() => void query.refetch()} />
      ) : query.isLoading ? (
        <div className="card-panel p-5">
          <LoadingSkeleton rows={6} />
        </div>
      ) : !query.data || query.data.items.length === 0 ? (
        <div className="card-panel p-5">
          <EmptyState
            title="No matching third-party requests"
            description="Adjust filters or browse monitored websites with Backend API Sync enabled."
          />
        </div>
      ) : (
        <div className="card-panel overflow-hidden">
          <div className="overflow-x-auto">
            {query.data.grouped ? (
              <table className="w-full text-left text-xs">
                <thead className="bg-elevated/60 border-b border-line text-muted uppercase text-[10px]">
                  <tr>
                    <th className="py-3 px-4">Destination Domain</th>
                    <th className="py-3 px-4">Organisation</th>
                    <th className="py-3 px-4">Category</th>
                    <th className="py-3 px-4">Sites</th>
                    <th className="py-3 px-4">Requests</th>
                    <th className="py-3 px-4">Last Seen</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {(query.data.items as RecipientGroupedItem[]).map((item) => (
                    <tr key={item.destination_domain} className="hover:bg-elevated/40">
                      <td className="py-3 px-4 font-mono font-semibold text-accent">
                        <Link
                          to={`/recipients/domains/${encodeURIComponent(item.destination_domain)}`}
                          className="hover:underline"
                        >
                          {item.destination_domain}
                        </Link>
                      </td>
                      <td className="py-3 px-4 text-ink">
                        {item.organisation ?? <span className="text-muted">Unknown</span>}
                        <span className="ml-2 text-[10px] uppercase text-muted">
                          {item.ownership_status}
                        </span>
                      </td>
                      <td className="py-3 px-4 capitalize text-muted">{item.category}</td>
                      <td className="py-3 px-4 tabular-nums text-ink">{item.website_count}</td>
                      <td className="py-3 px-4 tabular-nums font-semibold text-ink">
                        {item.request_count}
                      </td>
                      <td className="py-3 px-4 text-muted whitespace-nowrap">
                        {new Date(item.last_seen_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="bg-elevated/60 border-b border-line text-muted uppercase text-[10px]">
                  <tr>
                    <th className="py-3 px-4">Destination</th>
                    <th className="py-3 px-4">Parent Website</th>
                    <th className="py-3 px-4">Method / Type</th>
                    <th className="py-3 px-4">Evidence</th>
                    <th className="py-3 px-4">Organisation</th>
                    <th className="py-3 px-4">Time</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {(query.data.items as RecipientRequestItem[]).map((r) => (
                    <tr key={r.id} className="hover:bg-elevated/40">
                      <td className="py-2.5 px-4">
                        <Link
                          to={`/recipients/domains/${encodeURIComponent(r.destination_domain)}`}
                          className="font-mono font-semibold text-accent hover:underline"
                        >
                          {r.destination_domain}
                        </Link>
                        <div className="font-mono text-[10px] text-muted truncate max-w-[240px]">
                          {r.sanitized_url}
                        </div>
                      </td>
                      <td className="py-2.5 px-4 text-ink">{r.parent_website}</td>
                      <td className="py-2.5 px-4 font-mono text-muted">
                        {r.http_method} · {r.resource_type}
                      </td>
                      <td className="py-2.5 px-4">
                        <EvidenceBadge level={r.evidence_level} />
                      </td>
                      <td className="py-2.5 px-4 text-muted">
                        {r.organisation ?? 'Unknown'}
                      </td>
                      <td className="py-2.5 px-4 text-muted whitespace-nowrap">
                        {new Date(r.observed_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
          <div className="flex items-center justify-between border-t border-line px-4 py-3 text-xs text-muted">
            <span>
              Page {page} of {totalPages} · {query.data.total} total record(s)
            </span>
            <div className="flex items-center gap-2">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="rounded-lg border border-line p-1.5 disabled:opacity-40"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-lg border border-line p-1.5 disabled:opacity-40"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
