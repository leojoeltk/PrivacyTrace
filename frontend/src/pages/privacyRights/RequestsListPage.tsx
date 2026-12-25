import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { privacyRightsApi } from '../../api/privacyRights';
import { PrivacyRightsNavTabs, STATUS_CLASSES, STATUS_LABELS } from '../../components/PrivacyRightsNavTabs';
import { EmptyState, ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

export const RequestsListPage: React.FC = () => {
  const [statusFilter, setStatusFilter] = useState('');

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['pr-requests', statusFilter],
    queryFn: ({ signal }) => privacyRightsApi.requests({ status: statusFilter }, signal),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-ink">Requests & Timeline</h1>
          <p className="text-sm text-muted mt-1">
            Persistent request tracking across draft, approval, submission, organisation response, and verification.
          </p>
        </div>
        <Link
          to="/privacy-rights/requests/new"
          className="rounded-lg bg-sky-500 px-4 py-2 text-xs font-medium text-white hover:bg-sky-400"
        >
          + New Request
        </Link>
      </div>

      <PrivacyRightsNavTabs />

      <div className="flex gap-3">
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-line bg-surface px-3 py-2 text-xs text-ink"
        >
          <option value="">All statuses</option>
          {Object.entries(STATUS_LABELS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </div>

      {isLoading && <LoadingSkeleton rows={5} />}
      {error && <ErrorState message="Could not load privacy requests." onRetry={() => refetch()} />}

      {data && data.items.length === 0 && (
        <EmptyState
          title="No privacy requests yet"
          description="Create your first deletion, erasure, access, or consent withdrawal request."
        />
      )}

      {data && data.items.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-line bg-surface">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line text-[11px] uppercase text-muted">
              <tr>
                <th className="px-4 py-3">Ref ID</th>
                <th className="px-4 py-3">Organisation</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Verification</th>
                <th className="px-4 py-3 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.items.map((r) => (
                <tr key={r.id} className="hover:bg-elevated/40">
                  <td className="px-4 py-3 font-mono text-ink">
                    {r.reference_code || r.id.slice(0, 8)}
                    {r.is_test_mock && (
                      <span className="ml-1.5 rounded bg-purple-500/20 px-1.5 py-0.5 text-[9px] text-purple-300">
                        TEST MOCK
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 font-medium text-ink">{r.organization_name}</td>
                  <td className="px-4 py-3 text-muted">{r.request_type_label}</td>
                  <td className="px-4 py-3">
                    <span className={`inline-block rounded border px-2 py-0.5 text-[10px] ${STATUS_CLASSES[r.status] || ''}`}>
                      {STATUS_LABELS[r.status] || r.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-[11px] text-muted">
                    {r.latest_verification
                      ? `Level ${r.latest_verification.verification_level}: ${r.latest_verification.level_label}`
                      : 'Level 0'}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <Link
                      to={`/privacy-rights/requests/${r.id}`}
                      className="rounded border border-line px-2.5 py-1 text-[11px] text-accent hover:bg-elevated"
                    >
                      Open
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
