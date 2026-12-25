import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight, Search } from 'lucide-react';
import { extractApiError } from '../api/client';
import { telemetryApi } from '../api/endpoints';
import { RiskBadge } from '../components/ui/RiskBadge';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/ui/StateViews';
import type { RiskCategory } from '../types/api';

export const WebsitesPage: React.FC = () => {
  const [search, setSearch] = useState('');
  const [risk, setRisk] = useState<RiskCategory | ''>('');
  const [sortBy, setSortBy] = useState<'started_at' | 'risk_score' | 'trackers'>('started_at');
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const query = useQuery({
    queryKey: ['websites', { page, page_size: pageSize, domain: search, risk, sort_by: sortBy }],
    queryFn: ({ signal }) =>
      telemetryApi.websites(
        { page, page_size: pageSize, domain: search.trim(), risk, sort_by: sortBy },
        signal
      ),
  });

  const totalPages = Math.max(1, Math.ceil((query.data?.total ?? 0) / pageSize));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-ink">Website Monitoring</h1>
        <p className="text-xs text-muted mt-0.5">
          Click any recorded visit to open its full privacy investigation dossier
        </p>
      </div>

      {/* Filters */}
      <div className="card-panel p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="h-4 w-4 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Filter by domain (e.g. bbc.com)…"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            className="w-full rounded-lg border border-line bg-elevated pl-9 pr-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
          />
        </div>
        <select
          aria-label="Filter by risk category"
          value={risk}
          onChange={(e) => {
            setRisk(e.target.value as RiskCategory | '');
            setPage(1);
          }}
          className="rounded-lg border border-line bg-elevated px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
        >
          <option value="">All risk tiers</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <select
          aria-label="Sort websites"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as 'started_at' | 'risk_score' | 'trackers')}
          className="rounded-lg border border-line bg-elevated px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
        >
          <option value="started_at">Most recent</option>
          <option value="risk_score">Highest risk score</option>
          <option value="trackers">Most trackers</option>
        </select>
      </div>

      {query.isError ? (
        <ErrorState message={extractApiError(query.error)} onRetry={() => void query.refetch()} />
      ) : (
        <div className="card-panel overflow-hidden">
          {query.isLoading ? (
            <div className="p-5">
              <LoadingSkeleton rows={6} />
            </div>
          ) : !query.data || query.data.items.length === 0 ? (
            <EmptyState
              title="No matching website visits"
              description="Adjust your filters or browse monitored sites with the Chrome extension synced."
            />
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-elevated/60 border-b border-line text-muted uppercase tracking-wider text-[10px]">
                    <tr>
                      <th className="py-3 px-4">Website Domain</th>
                      <th className="py-3 px-4">Last Activity</th>
                      <th className="py-3 px-4">3P Requests</th>
                      <th className="py-3 px-4">Trackers</th>
                      <th className="py-3 px-4">Cookies (Meta)</th>
                      <th className="py-3 px-4 text-right">Risk Score</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {query.data.items.map((w) => (
                      <tr key={w.id} className="hover:bg-elevated/40 transition-colors">
                        <td className="py-3 px-4">
                          <Link
                            to={`/visits/${w.id}`}
                            className="font-semibold text-ink hover:text-accent hover:underline"
                          >
                            {w.domain}
                          </Link>
                          <p className="text-[11px] text-muted truncate max-w-xs">
                            {w.page_url_sanitized}
                          </p>
                        </td>
                        <td className="py-3 px-4 text-muted whitespace-nowrap">
                          {new Date(w.started_at).toLocaleString()}
                        </td>
                        <td className="py-3 px-4 tabular-nums text-ink">{w.third_party_count}</td>
                        <td className="py-3 px-4 tabular-nums text-ink">{w.known_tracker_count}</td>
                        <td className="py-3 px-4 tabular-nums text-ink">{w.cookies_count}</td>
                        <td className="py-3 px-4 text-right">
                          <RiskBadge category={w.risk_category} score={w.risk_score} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex items-center justify-between border-t border-line px-4 py-3 text-xs text-muted">
                <span>
                  Page {page} of {totalPages} · {query.data.total} total visit(s)
                </span>
                <div className="flex items-center gap-2">
                  <button
                    disabled={page <= 1}
                    onClick={() => setPage((p) => p - 1)}
                    className="rounded-lg border border-line p-1.5 hover:border-accent disabled:opacity-40"
                    aria-label="Previous page"
                  >
                    <ChevronLeft className="h-4 w-4" />
                  </button>
                  <button
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                    className="rounded-lg border border-line p-1.5 hover:border-accent disabled:opacity-40"
                    aria-label="Next page"
                  >
                    <ChevronRight className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
};
