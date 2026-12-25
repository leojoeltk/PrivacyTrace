import React from 'react';
import { NavLink } from 'react-router-dom';

const TABS = [
  { to: '/privacy-rights', label: 'Overview', end: true },
  { to: '/privacy-rights/organisations', label: 'Organisations' },
  { to: '/privacy-rights/recipients', label: 'Recipient Registry' },
  { to: '/privacy-rights/consents', label: 'Consent Manager' },
  { to: '/privacy-rights/requests/new', label: 'Create Request' },
  { to: '/privacy-rights/requests', label: 'Requests & Timeline' },
  { to: '/privacy-rights/verifications', label: 'Verification' },
  { to: '/privacy-rights/vault', label: 'Evidence Vault' },
  { to: '/privacy-rights/follow-ups', label: 'Follow-ups' },
  { to: '/privacy-rights/settings', label: 'Privacy Settings' },
];

export const PrivacyRightsNavTabs: React.FC = () => (
  <div className="mb-6 flex gap-1.5 overflow-x-auto pb-1 border-b border-line">
    {TABS.map(({ to, label, end }) => (
      <NavLink
        key={to}
        to={to}
        end={end}
        className={({ isActive }) =>
          `whitespace-nowrap rounded-t-lg px-3 py-2 text-xs font-medium transition-colors border-b-2 ${
            isActive
              ? 'border-sky-400 text-accent bg-sky-500/10'
              : 'border-transparent text-muted hover:text-ink hover:bg-elevated/60'
          }`
        }
      >
        {label}
      </NavLink>
    ))}
  </div>
);

export const STATUS_LABELS: Record<string, string> = {
  draft: 'Draft',
  awaiting_user_approval: 'Awaiting Approval',
  ready_for_submission: 'Ready to Submit',
  submitted: 'Submitted',
  acknowledged: 'Acknowledged',
  identity_verification_required: 'ID Verification Req.',
  in_progress: 'In Progress',
  completed_org_reported: 'Completed (Org Reported)',
  partially_completed: 'Partially Completed',
  rejected: 'Rejected',
  expired: 'Expired',
  follow_up_required: 'Follow-up Required',
};

export const STATUS_CLASSES: Record<string, string> = {
  draft: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
  awaiting_user_approval: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  ready_for_submission: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
  submitted: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
  acknowledged: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  identity_verification_required: 'bg-orange-500/15 text-orange-300 border-orange-500/30',
  in_progress: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
  completed_org_reported: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  partially_completed: 'bg-yellow-500/15 text-yellow-300 border-yellow-500/30',
  rejected: 'bg-red-500/15 text-red-300 border-red-500/30',
  expired: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  follow_up_required: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
};
