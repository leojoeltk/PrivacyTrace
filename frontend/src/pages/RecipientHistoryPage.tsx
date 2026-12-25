import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { extractApiError } from '../api/client';
import { recipientsApi } from '../api/endpoints';
import { RecipientNavTabs } from '../components/RecipientNavTabs';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/ui/StateViews';

export const RecipientHistoryPage: React.FC = () => {
  const [site, setSite] = useState('');
  const [days, setDays] = useState(30);

  const query = useQuery({
    queryKey: ['recipientHistory', { site, days }],
    queryFn: ({ signal }) => recipientsApi.history({ site: site.trim() || undefined, days }, signal),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-ink">Data Recipient History</h1>
        <p className="text-xs text-muted mt-0.5">
          Track newly appeared recipients, inactive domains, frequency, and tracker classification changes
        </p>
      </div>

      <RecipientNavTabs />

      <div className="card-panel p-4 flex flex-wrap gap-3">
        <input
          type="text"
          placeholder="Filter by website domain…"
          value={site}
          onChange={(e) => setSite(e.target.value)}
          className="flex-1 min-w-[180px] rounded-lg border border-line bg-elevated px-3 py-1.5 text-xs text-ink"
        />
        <select
          aria-label="History range"
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className="rounded-lg border border-line bg-elevated px-3 py-1.5 text-xs text-ink"
        >
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
          <option value={90}>Last 90 days</option>
          <option value={365}>Last 365 days</option>
        </select>
      </div>

      {query.isError ? (
        <ErrorState message={extractApiError(query.error)} />
      ) : query.isLoading ? (
        <LoadingSkeleton rows={6} />
      ) : !query.data || query.data.items.length === 0 ? (
        <div className="card-panel p-5">
          <EmptyState
            title="No historical relationships in range"
            description="Expand the date range or browse monitored websites."
          />
        </div>
      ) : (
        <div className="card-panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-elevated/60 border-b border-line text-muted uppercase text-[10px]">
                <tr>
                  <th className="py-3 px-4">Website</th>
                  <th className="py-3 px-4">Recipient Domain</th>
                  <th className="py-3 px-4">Category</th>
                  <th className="py-3 px-4">Status Flags</th>
                  <th className="py-3 px-4">First / Last Seen</th>
                  <th className="py-3 px-4 text-right">Requests</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {query.data.items.map((item, i) => (
                  <tr key={`${item.site_domain}-${item.destination_domain}-${i}`} className="hover:bg-elevated/40">
                    <td className="py-2.5 px-4 font-medium text-ink">{item.site_domain}</td>
                    <td className="py-2.5 px-4">
                      <Link
                        to={`/recipients/domains/${encodeURIComponent(item.destination_domain)}`}
                        className="font-mono text-accent hover:underline"
                      >
                        {item.destination_domain}
                      </Link>
                      {item.organisation && (
                        <div className="text-[10px] text-muted">{item.organisation}</div>
                      )}
                    </td>
                    <td className="py-2.5 px-4 capitalize text-muted">
                      {item.classification_changed && item.prev_category
                        ? `${item.prev_category} → ${item.latest_category}`
                        : item.latest_category}
                    </td>
                    <td className="py-2.5 px-4 space-x-1">
                      {item.is_newly_appeared && (
                        <span className="rounded bg-sky-500/15 px-1.5 py-0.5 text-[10px] text-sky-400">
                          New
                        </span>
                      )}
                      {item.is_inactive_recently && (
                        <span className="rounded bg-slate-500/15 px-1.5 py-0.5 text-[10px] text-slate-400">
                          Inactive &gt;7d
                        </span>
                      )}
                      {item.classification_changed && (
                        <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-400">
                          Reclassified
                        </span>
                      )}
                      {!item.is_newly_appeared &&
                        !item.is_inactive_recently &&
                        !item.classification_changed && (
                          <span className="text-muted">Active</span>
                        )}
                    </td>
                    <td className="py-2.5 px-4 text-[11px] text-muted whitespace-nowrap">
                      <div>{new Date(item.first_seen_at).toLocaleDateString()}</div>
                      <div>{new Date(item.last_seen_at).toLocaleDateString()}</div>
                    </td>
                    <td className="py-2.5 px-4 text-right font-semibold tabular-nums text-ink">
                      {item.total_requests}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
