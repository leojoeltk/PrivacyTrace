import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, HelpCircle, RefreshCw, Search } from 'lucide-react';
import { extractApiError } from '../api/client';
import { intelligenceApi } from '../api/endpoints';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/ui/StateViews';

export const TrackersPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [filterMode, setFilterMode] = useState<'all' | 'verified' | 'unverified'>('all');
  const [domainQuery, setDomainQuery] = useState('');
  const [lookupTarget, setLookupTarget] = useState<string | null>(null);

  const detectedQ = useQuery({
    queryKey: ['detectedTrackers'],
    queryFn: ({ signal }) => intelligenceApi.detectedTrackers(signal),
  });

  const statusQ = useQuery({
    queryKey: ['trackerStatus'],
    queryFn: ({ signal }) => intelligenceApi.trackerStatus(signal),
  });

  const mlModelsQ = useQuery({
    queryKey: ['mlModels'],
    queryFn: ({ signal }) => intelligenceApi.mlModels(signal),
  });

  const lookupQ = useQuery({
    queryKey: ['domainLookup', lookupTarget],
    queryFn: ({ signal }) => intelligenceApi.domainLookup(lookupTarget!, undefined, signal),
    enabled: Boolean(lookupTarget),
  });

  const refreshMutation = useMutation({
    mutationFn: () => intelligenceApi.refreshTrackers(),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['trackerStatus'] });
      void queryClient.invalidateQueries({ queryKey: ['detectedTrackers'] });
    },
  });

  const items = (detectedQ.data?.items ?? []).filter((t) => {
    const matchesSearch =
      !search ||
      t.domain.toLowerCase().includes(search.toLowerCase()) ||
      (t.tracker_name ?? '').toLowerCase().includes(search.toLowerCase()) ||
      (t.organization ?? '').toLowerCase().includes(search.toLowerCase());
    if (!matchesSearch) return false;
    if (filterMode === 'verified') return t.is_verified_tracker;
    if (filterMode === 'unverified') return !t.is_verified_tracker;
    return true;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink">Tracker Intelligence</h1>
          <p className="text-xs text-muted mt-0.5">
            Confirmed tracker matches clearly separated from unknown third-party domains
          </p>
        </div>
        <button
          onClick={() => refreshMutation.mutate()}
          disabled={refreshMutation.isPending}
          className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-3.5 py-2 text-xs font-medium text-ink hover:border-accent disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${refreshMutation.isPending ? 'animate-spin' : ''}`} />
          {refreshMutation.isPending ? 'Updating Disconnect list…' : 'Refresh Tracker List'}
        </button>
      </div>

      {/* Intelligence Database Status + Live Lookup */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="card-panel p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-ink mb-3">Intelligence Database Status</h2>
          {statusQ.isLoading ? (
            <LoadingSkeleton rows={3} />
          ) : statusQ.data ? (
            <div className="space-y-3 text-xs">
              <div className="flex flex-wrap gap-4">
                <div>
                  <span className="text-muted">Active entries</span>
                  <div className="text-xl font-semibold text-ink tabular-nums">
                    {statusQ.data.total_active_entries}
                  </div>
                </div>
                {statusQ.data.sources.map((s) => (
                  <div key={s.source_list}>
                    <span className="text-muted">{s.source_list}</span>
                    <div className="text-sm font-semibold text-ink tabular-nums">
                      {s.entry_count} · v{s.latest_version}
                    </div>
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(statusQ.data.categories).map(([cat, cnt]) => (
                  <span
                    key={cat}
                    className="rounded-md border border-line bg-elevated px-2 py-0.5 text-[11px] text-muted"
                  >
                    {cat}: <strong className="text-ink">{cnt}</strong>
                  </span>
                ))}
              </div>
              {refreshMutation.isSuccess && (
                <p className="text-emerald-400">
                  Updated tracker list: added {(refreshMutation.data as { domains_added?: number })?.domains_added ?? 0},
                  updated {(refreshMutation.data as { domains_updated?: number })?.domains_updated ?? 0} ({(refreshMutation.data as { status?: string })?.status}).
                </p>
              )}
            </div>
          ) : (
            <ErrorState message={extractApiError(statusQ.error)} />
          )}
        </div>

        <div className="card-panel p-5">
          <h2 className="text-sm font-semibold text-ink mb-3">Domain Lookup</h2>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (domainQuery.trim()) setLookupTarget(domainQuery.trim());
            }}
            className="flex gap-2"
          >
            <input
              type="text"
              placeholder="e.g. doubleclick.net"
              value={domainQuery}
              onChange={(e) => setDomainQuery(e.target.value)}
              className="flex-1 min-w-0 rounded-lg border border-line bg-elevated px-3 py-1.5 text-xs text-ink focus:border-accent focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400"
            >
              Check
            </button>
          </form>
          {lookupQ.isFetching && <p className="text-xs text-muted mt-3">Checking…</p>}
          {lookupQ.data && (
            <div className="mt-3 rounded-lg bg-elevated/60 p-3 text-xs space-y-1">
              <div className="font-mono font-semibold text-ink">{lookupQ.data.domain_name}</div>
              <div className="text-muted">
                {lookupQ.data.is_known_tracker ? (
                  <span className="text-amber-400 font-medium">
                    Verified tracker ({lookupQ.data.category})
                  </span>
                ) : (
                  <span className="text-emerald-400 font-medium">
                    Not listed as tracker ({lookupQ.data.category})
                  </span>
                )}
              </div>
              {lookupQ.data.organization && (
                <div className="text-muted">Org: {lookupQ.data.organization}</div>
              )}
              <div className="text-[11px] text-muted">{lookupQ.data.explanation}</div>
            </div>
          )}
        </div>
      </div>

      {/* Observed Domains Table */}
      <div className="card-panel overflow-hidden">
        <div className="p-4 border-b border-line flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="h-4 w-4 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search observed domain, tracker, or provider…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-lg border border-line bg-elevated pl-9 pr-3 py-1.5 text-xs text-ink focus:border-accent focus:outline-none"
            />
          </div>
          <select
            aria-label="Filter tracker status"
            value={filterMode}
            onChange={(e) => setFilterMode(e.target.value as 'all' | 'verified' | 'unverified')}
            className="rounded-lg border border-line bg-elevated px-3 py-1.5 text-xs text-ink"
          >
            <option value="all">All observed 3P domains</option>
            <option value="verified">Verified trackers only</option>
            <option value="unverified">Unknown / unverified only</option>
          </select>
        </div>

        {detectedQ.isLoading ? (
          <div className="p-5">
            <LoadingSkeleton rows={6} />
          </div>
        ) : detectedQ.isError ? (
          <div className="p-5">
            <ErrorState message={extractApiError(detectedQ.error)} />
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            title="No third-party domains observed yet"
            description="Once your Chrome extension sends real visit telemetry, verified trackers and unverified domains will appear here."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-elevated/60 border-b border-line text-muted uppercase text-[10px]">
                <tr>
                  <th className="py-3 px-4">Domain / Tracker</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Category</th>
                  <th className="py-3 px-4">Provider</th>
                  <th className="py-3 px-4">Source</th>
                  <th className="py-3 px-4">First / Last Seen</th>
                  <th className="py-3 px-4 text-right">Obs.</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {items.map((t, idx) => (
                  <tr key={`${t.domain}-${idx}`} className="hover:bg-elevated/40">
                    <td className="py-3 px-4">
                      <div className="font-mono font-medium text-ink">{t.domain}</div>
                      {t.tracker_name && (
                        <div className="text-[11px] text-muted">{t.tracker_name}</div>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      {t.is_verified_tracker ? (
                        <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-400">
                          <CheckCircle2 className="h-3 w-3" /> Verified Tracker
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full border border-slate-500/30 bg-slate-500/10 px-2 py-0.5 text-[10px] font-medium text-slate-400">
                          <HelpCircle className="h-3 w-3" /> Unverified 3P
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4 capitalize text-muted">{t.category}</td>
                    <td className="py-3 px-4 text-muted">{t.organization ?? '—'}</td>
                    <td className="py-3 px-4 text-muted">{t.detection_source}</td>
                    <td className="py-3 px-4 text-[11px] text-muted whitespace-nowrap">
                      <div>{t.first_detected_at ? new Date(t.first_detected_at).toLocaleDateString() : '—'}</div>
                      <div>{t.last_detected_at ? new Date(t.last_detected_at).toLocaleDateString() : '—'}</div>
                    </td>
                    <td className="py-3 px-4 text-right font-semibold tabular-nums text-ink">
                      {t.observations}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ML Model Registry (Honest Evaluation Provenance) */}
      {mlModelsQ.data && mlModelsQ.data.length > 0 && (
        <div className="card-panel p-5">
          <h2 className="text-sm font-semibold text-ink mb-3">ML Model Registry</h2>
          <div className="space-y-2 text-xs">
            {mlModelsQ.data.map((m) => (
              <div key={`${m.model_name}-${m.version}`} className="rounded-lg bg-elevated/60 p-3">
                <div className="flex flex-wrap justify-between gap-2 font-medium text-ink">
                  <span>
                    {m.model_name} v{m.version} ({m.algorithm})
                  </span>
                  <span className="text-muted tabular-nums">n={m.sample_count}</span>
                </div>
                <p className="text-[11px] text-muted mt-1">{m.dataset_provenance}</p>
                <p className="text-[11px] text-muted mt-1">{m.limitations}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
