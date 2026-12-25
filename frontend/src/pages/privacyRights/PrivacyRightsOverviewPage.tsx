import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Clock,
  FileEdit,
  FileLock2,
  Send,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { privacyRightsApi } from '../../api/privacyRights';
import { PrivacyRightsNavTabs } from '../../components/PrivacyRightsNavTabs';
import { StatCard } from '../../components/ui/StatCard';
import { ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

export const PrivacyRightsOverviewPage: React.FC = () => {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['privacy-rights-overview'],
    queryFn: ({ signal }) => privacyRightsApi.overview(signal),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-ink">
            Privacy Rights & Data Removal Centre
          </h1>
          <p className="text-sm text-muted mt-1">
            Identify organisations, withdraw optional consent, send approved deletion requests, and track honest verification outcomes.
          </p>
        </div>
        <Link
          to="/privacy-rights/requests/new"
          className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-medium text-white hover:bg-sky-400 transition-colors"
        >
          + New Deletion Request
        </Link>
      </div>

      <PrivacyRightsNavTabs />

      {data?.is_minor_guardian_mode && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
          <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" />
          <div>
            <strong>Guardian-Assisted Mode Active:</strong> Automated legal identity verification is disabled.
            Requests require explicit parent/guardian confirmation before approval or submission.
          </div>
        </div>
      )}

      {isLoading && <LoadingSkeleton rows={4} />}
      {error && <ErrorState message="Could not load Privacy Rights overview." onRetry={() => refetch()} />}

      {data && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              label="Identified Organisations"
              value={data.total_identified_organisations}
              sublabel="Curated + manually registered"
              icon={Building2}
              tone="accent"
            />
            <StatCard
              label="Requiring Investigation"
              value={data.organisations_requiring_investigation}
              sublabel="Unverified observed domains"
              icon={AlertTriangle}
              tone="warning"
            />
            <StatCard
              label="Requests Drafted"
              value={data.requests_drafted}
              sublabel="Draft / awaiting approval"
              icon={FileEdit}
            />
            <StatCard
              label="Requests Submitted"
              value={data.requests_submitted}
              sublabel="Recorded or API-accepted"
              icon={Send}
              tone="accent"
            />
            <StatCard
              label="Awaiting Response"
              value={data.requests_awaiting_response}
              sublabel={`${data.pending_follow_ups} pending follow-up(s)`}
              icon={Clock}
            />
            <StatCard
              label="Org-Reported Deletions"
              value={data.organisation_reported_deletions}
              sublabel="Not independently verified"
              icon={CheckCircle2}
              tone="success"
            />
            <StatCard
              label="Independently Verified"
              value={data.independently_verified_outcomes}
              sublabel="Level 5 verified evidence only"
              icon={ShieldCheck}
              tone="success"
            />
            <StatCard
              label="Failed / Rejected"
              value={data.failed_or_rejected_requests}
              sublabel={`${data.evidence_vault_items} encrypted vault item(s)`}
              icon={XCircle}
              tone="danger"
            />
          </div>

          <div className="rounded-xl border border-line bg-surface p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-ink">
              <FileLock2 className="h-4 w-4 text-sky-400" />
              Honest Verification Policy
            </div>
            <p className="text-xs text-muted leading-relaxed">
              PRIVACYTRACE never displays &ldquo;Data Deleted&rdquo; simply because a request was drafted or a portal link was opened.
              Organisations reporting deletion are marked <strong>Level 3 — Organisation Confirmed Deletion</strong> with the notice{' '}
              <em>&ldquo;Organisation reported deletion. Independent verification is unavailable.&rdquo;</em>{' '}
              Level 5 requires documented external verification evidence.
            </p>
            <p className="text-xs text-muted">
              Active jurisdiction: <span className="font-semibold text-ink">{data.jurisdiction}</span> ·{' '}
              <Link to="/privacy-rights/settings" className="text-accent hover:underline">
                Change in Privacy Settings
              </Link>
            </p>
          </div>
        </>
      )}
    </div>
  );
};
