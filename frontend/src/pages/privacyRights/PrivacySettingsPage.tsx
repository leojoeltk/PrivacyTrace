import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Save, ShieldAlert } from 'lucide-react';
import { privacyRightsApi } from '../../api/privacyRights';
import { extractApiError } from '../../api/client';
import { PrivacyRightsNavTabs } from '../../components/PrivacyRightsNavTabs';
import { ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

export const PrivacySettingsPage: React.FC = () => {
  const qc = useQueryClient();
  const [jurisdiction, setJurisdiction] = useState('IN');
  const [intervalDays, setIntervalDays] = useState(14);
  const [retentionDays, setRetentionDays] = useState(365);
  const [contactEmail, setContactEmail] = useState('');
  const [guardianMode, setGuardianMode] = useState(false);
  const [guardianName, setGuardianName] = useState('');
  const [savedMsg, setSavedMsg] = useState('');
  const [errMsg, setErrMsg] = useState('');

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['pr-profile'],
    queryFn: ({ signal }) => privacyRightsApi.profile(signal),
  });

  useEffect(() => {
    if (data) {
      setJurisdiction(data.jurisdiction);
      setIntervalDays(data.default_reminder_interval_days);
      setRetentionDays(data.evidence_retention_days);
      setContactEmail(data.contact_email || '');
      setGuardianMode(data.is_minor_guardian_mode);
      setGuardianName(data.guardian_name || '');
    }
  }, [data]);

  const saveMut = useMutation({
    mutationFn: () =>
      privacyRightsApi.updateProfile({
        jurisdiction,
        default_reminder_interval_days: intervalDays,
        evidence_retention_days: retentionDays,
        contact_email: contactEmail,
        is_minor_guardian_mode: guardianMode,
        guardian_name: guardianName,
      }),
    onSuccess: () => {
      setSavedMsg('Privacy settings saved (sensitive fields encrypted at rest).');
      setErrMsg('');
      qc.invalidateQueries({ queryKey: ['pr-profile'] });
      qc.invalidateQueries({ queryKey: ['privacy-rights-overview'] });
    },
    onError: (e) => setErrMsg(extractApiError(e)),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-ink">Privacy Rights Settings</h1>
        <p className="text-sm text-muted mt-1">
          Configure your jurisdiction, follow-up interval, vault retention, and minor/guardian-assisted safeguards.
        </p>
      </div>

      <PrivacyRightsNavTabs />

      {isLoading && <LoadingSkeleton rows={4} />}
      {error && <ErrorState message="Could not load privacy settings." onRetry={() => refetch()} />}

      {savedMsg && <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">{savedMsg}</div>}
      {errMsg && <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">{errMsg}</div>}

      {data && (
        <div className="rounded-xl border border-line bg-surface p-6 space-y-5 text-xs">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <label className="space-y-1">
              <span className="text-muted">Default Jurisdiction</span>
              <select
                value={jurisdiction}
                onChange={(e) => setJurisdiction(e.target.value)}
                className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              >
                {data.available_jurisdictions.map((j) => (
                  <option key={j.code} value={j.code}>
                    {j.label} ({j.code})
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-muted">Default Follow-up Reminder Interval (days)</span>
              <input
                type="number"
                min={1}
                max={180}
                value={intervalDays}
                onChange={(e) => setIntervalDays(Number(e.target.value))}
                className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              />
            </label>
            <label className="space-y-1">
              <span className="text-muted">Evidence Vault Retention (days)</span>
              <input
                type="number"
                min={7}
                max={1825}
                value={retentionDays}
                onChange={(e) => setRetentionDays(Number(e.target.value))}
                className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              />
            </label>
            <label className="space-y-1">
              <span className="text-muted">Optional Verified Reply Email (AES-256-GCM encrypted)</span>
              <input
                type="email"
                value={contactEmail}
                onChange={(e) => setContactEmail(e.target.value)}
                placeholder="Never inferred from browsing"
                className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              />
            </label>
          </div>

          <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-4 space-y-3">
            <label className="inline-flex items-center gap-2 font-medium text-amber-200">
              <input
                type="checkbox"
                checked={guardianMode}
                onChange={(e) => setGuardianMode(e.target.checked)}
              />
              <ShieldAlert className="h-4 w-4 text-amber-400" />
              Enable Guardian-Assisted Mode (for users who are minors)
            </label>
            <p className="text-[11px] text-amber-200/80">
              Prevents automated identity verification and requires explicit parent or legal guardian confirmation before approving or submitting any privacy request.
            </p>
            {guardianMode && (
              <input
                value={guardianName}
                onChange={(e) => setGuardianName(e.target.value)}
                placeholder="Parent / Legal Guardian Name (encrypted at rest)"
                className="w-full md:w-1/2 rounded-lg border border-line bg-surface px-3 py-2 text-ink"
              />
            )}
          </div>

          <button
            onClick={() => saveMut.mutate()}
            disabled={saveMut.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-5 py-2 text-sm font-medium text-white hover:bg-sky-400"
          >
            <Save className="h-4 w-4" /> Save Settings
          </button>
        </div>
      )}
    </div>
  );
};
