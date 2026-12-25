import React from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2 } from 'lucide-react';
import { privacyRightsApi } from '../../api/privacyRights';
import { PrivacyRightsNavTabs } from '../../components/PrivacyRightsNavTabs';
import { EmptyState, ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

export const FollowUpCentrePage: React.FC = () => {
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['pr-followups'],
    queryFn: ({ signal }) => privacyRightsApi.followUps(undefined, signal),
  });

  const updateMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      privacyRightsApi.updateFollowUp(id, { status }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['pr-followups'] });
      qc.invalidateQueries({ queryKey: ['privacy-rights-overview'] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-ink">Follow-up Centre</h1>
        <p className="text-sm text-muted mt-1">
          User-configured reminders for awaiting responses. Statutory deadlines are never invented or assumed.
        </p>
      </div>

      <PrivacyRightsNavTabs />

      {isLoading && <LoadingSkeleton rows={4} />}
      {error && <ErrorState message="Could not load follow-up reminders." onRetry={() => refetch()} />}

      {data && data.items.length === 0 && (
        <EmptyState
          title="No follow-up reminders"
          description="Reminders are scheduled automatically when you submit or record a privacy request."
        />
      )}

      {data && data.items.length > 0 && (
        <div className="space-y-3">
          {data.items.map((f) => (
            <div key={f.id} className="rounded-xl border border-line bg-surface p-4 flex flex-wrap items-center justify-between gap-4 text-xs">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <Link
                    to={`/privacy-rights/requests/${f.privacy_request_id}`}
                    className="font-semibold text-sm text-ink hover:text-accent"
                  >
                    {f.organization_name || f.reference_code || 'Privacy Request'}
                  </Link>
                  {f.is_overdue && (
                    <span className="rounded bg-red-500/20 border border-red-500/30 px-2 py-0.5 text-[10px] text-red-300 font-semibold">
                      Overdue
                    </span>
                  )}
                  <span className="rounded border border-line px-2 py-0.5 text-[10px] capitalize text-muted">
                    {f.status}
                  </span>
                </div>
                <div className="text-muted">
                  Due: {new Date(f.due_at).toLocaleDateString()} · Interval: every {f.interval_days} day(s)
                </div>
                {f.legal_deadline_source && (
                  <div className="text-[11px] text-sky-300">
                    Legal source: {f.legal_deadline_source}
                  </div>
                )}
              </div>
              {f.status === 'pending' && (
                <div className="flex gap-2">
                  <button
                    onClick={() => updateMut.mutate({ id: f.id, status: 'completed' })}
                    className="inline-flex items-center gap-1 rounded border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-emerald-300"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Mark Done
                  </button>
                  <button
                    onClick={() => updateMut.mutate({ id: f.id, status: 'dismissed' })}
                    className="rounded border border-line px-3 py-1.5 text-muted hover:text-ink"
                  >
                    Dismiss
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
