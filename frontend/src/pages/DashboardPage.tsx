import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import {
  AlertTriangle,
  Cookie,
  Globe,
  Network,
  Radar,
  ShieldAlert,
  Share2,
} from 'lucide-react';
import { extractApiError } from '../api/client';
import { telemetryApi } from '../api/endpoints';
import { ExtensionLinkBanner } from '../components/ExtensionLinkBanner';
import { RiskBadge } from '../components/ui/RiskBadge';
import { StatCard } from '../components/ui/StatCard';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/ui/StateViews';

const RISK_COLORS: Record<string, string> = {
  low: '#22c55e',
  medium: '#f59e0b',
  high: '#f97316',
  critical: '#ef4444',
};

export const DashboardPage: React.FC = () => {
  const summaryQ = useQuery({
    queryKey: ['summary'],
    queryFn: ({ signal }) => telemetryApi.summary(signal),
  });

  const recentQ = useQuery({
    queryKey: ['websites', { page: 1, page_size: 6, sort_by: 'started_at' }],
    queryFn: ({ signal }) =>
      telemetryApi.websites({ page: 1, page_size: 6, sort_by: 'started_at' }, signal),
  });

  const highRiskQ = useQuery({
    queryKey: ['websites', { page: 1, page_size: 5, sort_by: 'risk_score' }],
    queryFn: ({ signal }) =>
      telemetryApi.websites({ page: 1, page_size: 5, sort_by: 'risk_score' }, signal),
  });

  if (summaryQ.isError) {
    return (
      <ErrorState
        message={extractApiError(summaryQ.error)}
        onRetry={() => void summaryQ.refetch()}
      />
    );
  }

  const s = summaryQ.data;
  const distData = s
    ? Object.entries(s.risk_distribution)
        .filter(([, count]) => count > 0)
        .map(([name, value]) => ({ name, value }))
    : [];

  const dominantRisk = (() => {
    if (!s) return 'low';
    if (s.risk_distribution.critical > 0) return 'critical';
    if (s.risk_distribution.high > 0) return 'high';
    if (s.risk_distribution.medium > 0) return 'medium';
    return 'low';
  })();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink">Privacy Overview</h1>
          <p className="text-xs text-muted mt-0.5">
            Live telemetry aggregated from PostgreSQL — zero simulated records
          </p>
        </div>
        {s && (
          <div className="flex items-center gap-2 text-xs text-muted">
            <span>Overall posture:</span>
            <RiskBadge category={dominantRisk} />
          </div>
        )}
      </div>

      <ExtensionLinkBanner />

      {/* KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
        <StatCard
          label="Monitored Websites"
          value={s?.total_websites_monitored ?? 0}
          sublabel={`${s?.total_visits ?? 0} recorded visit(s)`}
          icon={Globe}
          tone="accent"
          loading={summaryQ.isLoading}
        />
        <StatCard
          label="Third-Party Requests"
          value={s?.total_third_party_requests ?? 0}
          sublabel={`${s?.unique_third_party_domains ?? 0} unique 3P domain(s)`}
          icon={Share2}
          loading={summaryQ.isLoading}
        />
        <StatCard
          label="Known Trackers Detected"
          value={s?.known_trackers_detected ?? 0}
          sublabel="Verified against intelligence DB"
          icon={Radar}
          tone="warning"
          loading={summaryQ.isLoading}
        />
        <StatCard
          label="Cookies (Metadata)"
          value={s?.total_cookies_detected ?? 0}
          sublabel="Values never read or stored"
          icon={Cookie}
          loading={summaryQ.isLoading}
        />
        <StatCard
          label="Potential / Confirmed Exposure"
          value={`${s?.potential_exposure_events ?? 0} / ${s?.confirmed_exposure_events ?? 0}`}
          sublabel="Evidence-tiered findings"
          icon={ShieldAlert}
          tone={
            (s?.confirmed_exposure_events ?? 0) > 0
              ? 'danger'
              : (s?.potential_exposure_events ?? 0) > 0
              ? 'warning'
              : 'success'
          }
          loading={summaryQ.isLoading}
        />
        <StatCard
          label="Unread Alerts"
          value={s?.unread_alerts ?? 0}
          sublabel="Threshold-filtered notifications"
          icon={AlertTriangle}
          tone={(s?.unread_alerts ?? 0) > 0 ? 'danger' : 'default'}
          loading={summaryQ.isLoading}
        />
      </div>

      {/* Main Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Risk Distribution */}
        <div className="card-panel p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-ink">Risk Distribution</h2>
            <Link to="/analytics" className="text-xs text-accent hover:underline">
              Analytics →
            </Link>
          </div>
          {summaryQ.isLoading ? (
            <LoadingSkeleton rows={4} />
          ) : distData.length === 0 ? (
            <EmptyState
              title="No assessments yet"
              description="Pair your Chrome extension in Settings and browse websites to generate real risk assessments."
            />
          ) : (
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={distData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={52}
                    outerRadius={80}
                    paddingAngle={3}
                  >
                    {distData.map((entry) => (
                      <Cell key={entry.name} fill={RISK_COLORS[entry.name] ?? '#64748b'} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      background: 'var(--bg-surface)',
                      border: '1px solid var(--border-line)',
                      borderRadius: '8px',
                      fontSize: '12px',
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
          {distData.length > 0 && (
            <div className="mt-2 grid grid-cols-2 gap-2 text-xs">
              {distData.map((d) => (
                <div key={d.name} className="flex items-center justify-between px-2 py-1 rounded bg-elevated/60">
                  <span className="capitalize flex items-center gap-1.5 text-muted">
                    <span
                      className="h-2 w-2 rounded-full"
                      style={{ backgroundColor: RISK_COLORS[d.name] }}
                    />
                    {d.name}
                  </span>
                  <span className="font-semibold text-ink tabular-nums">{d.value}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* High-Risk Websites */}
        <div className="card-panel p-5 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-ink">Highest-Risk Monitored Websites</h2>
            <Link to="/websites" className="text-xs text-accent hover:underline">
              View all →
            </Link>
          </div>
          {highRiskQ.isLoading ? (
            <LoadingSkeleton rows={5} />
          ) : !highRiskQ.data || highRiskQ.data.items.length === 0 ? (
            <EmptyState
              title="No websites monitored yet"
              description="Register your Chrome extension under Settings → Browser Devices and enable Backend API Sync."
              action={
                <Link
                  to="/settings"
                  className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
                >
                  <Network className="h-3.5 w-3.5" /> Pair Extension
                </Link>
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-line text-muted uppercase tracking-wider text-[10px]">
                  <tr>
                    <th className="py-2 pr-3">Website</th>
                    <th className="py-2 px-3">3P Reqs</th>
                    <th className="py-2 px-3">Trackers</th>
                    <th className="py-2 px-3">Cookies</th>
                    <th className="py-2 pl-3 text-right">Risk</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {highRiskQ.data.items.map((w) => (
                    <tr key={w.id} className="hover:bg-elevated/40 transition-colors">
                      <td className="py-2.5 pr-3 font-medium text-ink">
                        <Link to={`/visits/${w.id}`} className="hover:text-accent hover:underline">
                          {w.domain}
                        </Link>
                      </td>
                      <td className="py-2.5 px-3 tabular-nums text-muted">{w.third_party_count}</td>
                      <td className="py-2.5 px-3 tabular-nums text-muted">{w.known_tracker_count}</td>
                      <td className="py-2.5 px-3 tabular-nums text-muted">{w.cookies_count}</td>
                      <td className="py-2.5 pl-3 text-right">
                        <RiskBadge category={w.risk_category} score={w.risk_score} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Recent Monitoring Activity */}
      <div className="card-panel p-5">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-semibold text-ink">Recent Monitoring Activity</h2>
          <Link to="/websites" className="text-xs text-accent hover:underline">
            Full history →
          </Link>
        </div>
        {recentQ.isLoading ? (
          <LoadingSkeleton rows={4} />
        ) : !recentQ.data || recentQ.data.items.length === 0 ? (
          <EmptyState
            title="Waiting for browser events"
            description="No visits recorded yet. Once synced, every visit appears here in real time."
          />
        ) : (
          <div className="divide-y divide-line">
            {recentQ.data.items.map((item) => (
              <Link
                key={item.id}
                to={`/visits/${item.id}`}
                className="flex flex-wrap items-center justify-between gap-3 py-3 hover:bg-elevated/40 px-2 rounded-lg transition-colors"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium text-ink truncate">{item.domain}</p>
                  <p className="text-[11px] text-muted truncate">
                    {new Date(item.started_at).toLocaleString()} · {item.third_party_count} 3P req(s) ·{' '}
                    {item.known_tracker_count} tracker(s)
                  </p>
                </div>
                <RiskBadge category={item.risk_category} score={item.risk_score} />
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
