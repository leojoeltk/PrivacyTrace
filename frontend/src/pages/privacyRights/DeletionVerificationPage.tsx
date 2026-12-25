import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ShieldAlert } from 'lucide-react';
import { privacyRightsApi } from '../../api/privacyRights';
import { PrivacyRightsNavTabs } from '../../components/PrivacyRightsNavTabs';
import { EmptyState, ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

const LEVEL_STYLES: Record<number, string> = {
  0: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
  1: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
  2: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  3: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  4: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
  5: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
};

export const DeletionVerificationPage: React.FC = () => {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['pr-requests-verif'],
    queryFn: ({ signal }) => privacyRightsApi.requests({}, signal),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-ink">Deletion Verification</h1>
        <p className="text-sm text-muted mt-1">
          A completed request does not prove every copy disappeared. Review honest evidence-bound Levels 0–5.
        </p>
      </div>

      <PrivacyRightsNavTabs />

      <div className="grid grid-cols-2 md:grid-cols-6 gap-2 text-[10px]">
        {[
          [0, 'Not Submitted'],
          [1, 'Submitted'],
          [2, 'Acknowledged'],
          [3, 'Org Confirmed'],
          [4, 'Evidence Reviewed'],
          [5, 'Indep. Verified'],
        ].map(([lvl, label]) => (
          <div key={lvl} className={`rounded-lg border p-2.5 text-center ${LEVEL_STYLES[lvl as number]}`}>
            <div className="font-bold">LEVEL {lvl}</div>
            <div>{label}</div>
          </div>
        ))}
      </div>

      {isLoading && <LoadingSkeleton rows={4} />}
      {error && <ErrorState message="Could not load verification statuses." onRetry={() => refetch()} />}

      {data && data.items.length === 0 && (
        <EmptyState
          title="No deletion requests to verify"
          description="Create and submit a deletion request to track verification levels here."
        />
      )}

      {data && data.items.length > 0 && (
        <div className="space-y-3">
          {data.items.map((req) => {
            const v = req.latest_verification;
            const lvl = v?.verification_level ?? 0;
            return (
              <div key={req.id} className="rounded-xl border border-line bg-surface p-4 flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-1 text-xs max-w-2xl">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-ink text-sm">{req.organization_name}</span>
                    <span className={`rounded border px-2 py-0.5 text-[10px] font-semibold ${LEVEL_STYLES[lvl]}`}>
                      LEVEL {lvl} — {v?.level_label || 'Not Submitted'}
                    </span>
                  </div>
                  <p className="text-muted">
                    {v?.status_message || 'No request has been submitted yet.'}
                  </p>
                  {lvl === 3 && (
                    <p className="inline-flex items-center gap-1.5 text-[11px] text-amber-300">
                      <ShieldAlert className="h-3.5 w-3.5" />
                      Organisation reported deletion. Independent verification is unavailable.
                    </p>
                  )}
                </div>
                <Link
                  to={`/privacy-rights/requests/${req.id}`}
                  className="rounded-lg border border-line px-3 py-1.5 text-xs text-accent hover:bg-elevated"
                >
                  Inspect / Update Evidence
                </Link>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
