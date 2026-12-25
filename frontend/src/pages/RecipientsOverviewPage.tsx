import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Building2, Globe, HelpCircle, Radar, ShieldAlert, Share2 } from 'lucide-react';
import { extractApiError } from '../api/client';
import { recipientsApi } from '../api/endpoints';
import { ExtensionLinkBanner } from '../components/ExtensionLinkBanner';
import { RecipientNavTabs } from '../components/RecipientNavTabs';
import { StatCard } from '../components/ui/StatCard';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/ui/StateViews';

export const RecipientsOverviewPage: React.FC = () => {
  const overviewQ = useQuery({
    queryKey: ['recipientsOverview'],
    queryFn: ({ signal }) => recipientsApi.overview(signal),
  });

  const o = overviewQ.data;
  const chartData = o
    ? [
        { name: 'Tracking Detected', count: o.evidence_breakdown.tracking_detected ?? 0 },
        { name: 'Potential PII', count: o.evidence_breakdown.potential_pii_transmission ?? 0 },
        { name: 'Supported by Evidence', count: o.evidence_breakdown.confirmed_pii_transmission ?? 0 },
        { name: 'Unverified', count: o.evidence_breakdown.unverified ?? 0 },
      ]
    : [];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-ink">Third-Party Recipients</h1>
        <p className="text-xs text-muted mt-0.5">
          Investigate who third-party domains belong to, where requests go, and what evidence actually exists
        </p>
      </div>

      <RecipientNavTabs />

      <ExtensionLinkBanner />

      {overviewQ.isError ? (
        <ErrorState message={extractApiError(overviewQ.error)} onRetry={() => void overviewQ.refetch()} />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
            <StatCard
              label="Unique 3P Domains"
              value={o?.total_unique_third_party_domains ?? 0}
              sublabel="Distinct destinations observed"
              icon={Share2}
              tone="accent"
              loading={overviewQ.isLoading}
            />
            <StatCard
              label="Known Tracker Domains"
              value={o?.known_tracker_domains ?? 0}
              sublabel="Matched in tracker intelligence"
              icon={Radar}
              tone="warning"
              loading={overviewQ.isLoading}
            />
            <StatCard
              label="Identified Organisations"
              value={o?.identified_organisations ?? 0}
              sublabel="Verified or inferred entities"
              icon={Building2}
              tone="success"
              loading={overviewQ.isLoading}
            />
            <StatCard
              label="Unverified Domains"
              value={o?.unverified_domains ?? 0}
              sublabel="No verified owner evidence"
              icon={HelpCircle}
              loading={overviewQ.isLoading}
            />
            <StatCard
              label="Websites Contacting 3P"
              value={o?.websites_contacting_third_parties ?? 0}
              sublabel="Distinct first-party sites"
              icon={Globe}
              loading={overviewQ.isLoading}
            />
            <StatCard
              label="Potential PII Indicators"
              value={o?.potential_pii_indicators ?? 0}
              sublabel="Metadata only — unverified payload"
              icon={ShieldAlert}
              tone={(o?.potential_pii_indicators ?? 0) > 0 ? 'danger' : 'default'}
              loading={overviewQ.isLoading}
            />
          </div>

          <div className="card-panel p-5">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-sm font-semibold text-ink">Transmission Evidence Classifications</h2>
              <Link to="/recipients/evidence" className="text-xs text-accent hover:underline">
                Open Evidence Viewer →
              </Link>
            </div>
            {overviewQ.isLoading ? (
              <LoadingSkeleton rows={4} />
            ) : chartData.every((d) => d.count === 0) ? (
              <EmptyState
                title="No third-party requests recorded yet"
                description="Browse real sites with the Chrome extension synced to populate recipient evidence classifications."
              />
            ) : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border-line)" />
                    <XAxis dataKey="name" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                    <YAxis tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{
                        background: 'var(--bg-surface)',
                        border: '1px solid var(--border-line)',
                        borderRadius: '8px',
                        fontSize: '12px',
                      }}
                    />
                    <Bar dataKey="count" name="Requests" fill="#38bdf8" radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
};
