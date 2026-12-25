import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { extractApiError } from '../api/client';
import { intelligenceApi, telemetryApi } from '../api/endpoints';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/ui/StateViews';

const TOOLTIP_STYLE = {
  background: 'var(--bg-surface)',
  border: '1px solid var(--border-line)',
  borderRadius: '8px',
  fontSize: '12px',
};

const RISK_COLORS: Record<string, string> = {
  low: '#22c55e',
  medium: '#f59e0b',
  high: '#f97316',
  critical: '#ef4444',
};

export const AnalyticsPage: React.FC = () => {
  const [days, setDays] = useState(30);

  const analyticsQ = useQuery({
    queryKey: ['analytics', days],
    queryFn: ({ signal }) => intelligenceApi.analyticsOverview(days, signal),
  });

  const summaryQ = useQuery({
    queryKey: ['summary'],
    queryFn: ({ signal }) => telemetryApi.summary(signal),
  });

  if (analyticsQ.isError) {
    return (
      <ErrorState
        message={extractApiError(analyticsQ.error)}
        onRetry={() => void analyticsQ.refetch()}
      />
    );
  }

  const a = analyticsQ.data;
  const distData = summaryQ.data
    ? Object.entries(summaryQ.data.risk_distribution)
        .filter(([, count]) => count > 0)
        .map(([name, value]) => ({ name, value }))
    : [];

  const cookieChartData = a
    ? [
        { name: 'Total', value: a.cookie_stats.total },
        { name: '3rd-Party', value: a.cookie_stats.third_party },
        { name: 'Persistent', value: a.cookie_stats.persistent },
        { name: 'SameSite=None', value: a.cookie_stats.samesite_none },
        { name: 'Insecure', value: a.cookie_stats.insecure },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink">Privacy Risk Analytics</h1>
          <p className="text-xs text-muted mt-0.5">
            Computed directly from PostgreSQL risk assessments &amp; detection history
          </p>
        </div>
        <select
          aria-label="Analytics time range"
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className="rounded-lg border border-line bg-surface px-3 py-2 text-xs text-ink"
        >
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
          <option value={90}>Last 90 days</option>
          <option value={365}>Last 365 days</option>
        </select>
      </div>

      {analyticsQ.isLoading ? (
        <LoadingSkeleton rows={8} />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {/* Daily Trend */}
          <div className="card-panel p-5">
            <h2 className="text-sm font-semibold text-ink mb-4">
              Third-Party Requests &amp; Tracker Trends
            </h2>
            {!a || a.daily_trends.length === 0 ? (
              <EmptyState title="No trend data yet" description="No visits recorded in this period." />
            ) : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={a.daily_trends}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border-line)" />
                    <XAxis dataKey="date" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                    <YAxis tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Line
                      type="monotone"
                      dataKey="third_party_requests"
                      name="3P Requests"
                      stroke="#38bdf8"
                      strokeWidth={2}
                    />
                    <Line
                      type="monotone"
                      dataKey="trackers"
                      name="Known Trackers"
                      stroke="#f59e0b"
                      strokeWidth={2}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          {/* Website-wise Risk Scores */}
          <div className="card-panel p-5">
            <h2 className="text-sm font-semibold text-ink mb-4">Website-Wise Risk Scores</h2>
            {!a || a.website_risks.length === 0 ? (
              <EmptyState title="No risk assessments" description="Browse monitored sites to populate scores." />
            ) : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={a.website_risks} layout="vertical" margin={{ left: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border-line)" />
                    <XAxis type="number" domain={[0, 100]} tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                    <YAxis
                      dataKey="domain"
                      type="category"
                      width={120}
                      tick={{ fill: 'var(--text-muted)', fontSize: 10 }}
                    />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Bar dataKey="max_risk" name="Max Risk Score" fill="#f97316" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          {/* Tracker Category Distribution */}
          <div className="card-panel p-5">
            <h2 className="text-sm font-semibold text-ink mb-4">Detection Category Distribution</h2>
            {!a || a.tracker_categories.length === 0 ? (
              <EmptyState title="No detections yet" description="Category counts populate from verified backend detections." />
            ) : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={a.tracker_categories}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border-line)" />
                    <XAxis dataKey="category" tick={{ fill: 'var(--text-muted)', fontSize: 10 }} />
                    <YAxis tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Bar dataKey="count" name="Detections" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          {/* Cookie Metadata Statistics */}
          <div className="card-panel p-5">
            <h2 className="text-sm font-semibold text-ink mb-4">Cookie Metadata Statistics</h2>
            {cookieChartData.every((d) => d.value === 0) ? (
              <EmptyState title="No cookies recorded" description="Cookie hygiene metadata appears here once synced." />
            ) : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={cookieChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border-line)" />
                    <XAxis dataKey="name" tick={{ fill: 'var(--text-muted)', fontSize: 10 }} />
                    <YAxis tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Bar dataKey="value" name="Cookies" fill="#a78bfa" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          {/* Risk Category Distribution */}
          <div className="card-panel p-5 lg:col-span-2">
            <h2 className="text-sm font-semibold text-ink mb-4">Risk Category Distribution</h2>
            {distData.length === 0 ? (
              <EmptyState title="No assessments yet" description="Low / Medium / High / Critical counts appear automatically." />
            ) : (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={distData}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={55}
                      outerRadius={85}
                      paddingAngle={3}
                    >
                      {distData.map((d) => (
                        <Cell key={d.name} fill={RISK_COLORS[d.name] ?? '#64748b'} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
