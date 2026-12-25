import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, ExternalLink, Plus } from 'lucide-react';
import { privacyRightsApi } from '../../api/privacyRights';
import { extractApiError } from '../../api/client';
import { PrivacyRightsNavTabs } from '../../components/PrivacyRightsNavTabs';
import { EmptyState, ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

const STATUS_BADGE: Record<string, string> = {
  unknown: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
  granted: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  denied: 'bg-red-500/15 text-red-300 border-red-500/30',
  withdrawn: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  expired: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  requires_verification: 'bg-orange-500/15 text-orange-300 border-orange-500/30',
};

export const ConsentManagementPage: React.FC = () => {
  const qc = useQueryClient();
  const [showAdd, setShowAdd] = useState(false);
  const [errMsg, setErrMsg] = useState('');
  const [form, setForm] = useState({
    organisation_id: '',
    purpose: 'Advertising / Marketing',
    status: 'unknown',
    source: 'user_recorded',
    is_optional: true,
    settings_url: '',
    notes: '',
  });

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['pr-consents'],
    queryFn: ({ signal }) => privacyRightsApi.consents({}, signal),
  });
  const { data: orgs } = useQuery({
    queryKey: ['pr-orgs-picker'],
    queryFn: ({ signal }) => privacyRightsApi.organisations({}, signal),
  });

  const createMut = useMutation({
    mutationFn: () =>
      privacyRightsApi.createConsent({
        ...form,
        organisation_id: form.organisation_id || undefined,
        settings_url: form.settings_url || undefined,
      }),
    onSuccess: () => {
      setShowAdd(false);
      setErrMsg('');
      qc.invalidateQueries({ queryKey: ['pr-consents'] });
    },
    onError: (err) => setErrMsg(extractApiError(err)),
  });

  const withdrawMut = useMutation({
    mutationFn: (id: string) =>
      privacyRightsApi.withdrawConsent(id, { confirmed_by_user: true }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['pr-consents'] }),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-ink">Consent Management & Withdrawal</h1>
          <p className="text-sm text-muted mt-1">
            Record observable or user-supplied consent choices and manage withdrawal workflows.
          </p>
        </div>
        <button
          onClick={() => setShowAdd((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-2 text-xs font-medium text-white hover:bg-sky-400"
        >
          <Plus className="h-4 w-4" /> Record Consent
        </button>
      </div>

      <PrivacyRightsNavTabs />

      <div className="flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
        <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" />
        <div>
          <strong>Important Distinction:</strong> Withdrawing consent does <strong>not</strong> automatically delete
          information previously collected. To address historical records, also create a{' '}
          <Link to="/privacy-rights/requests/new" className="underline text-amber-100">
            Personal Data Deletion Request
          </Link>
          .
        </div>
      </div>

      {showAdd && (
        <div className="rounded-xl border border-line bg-surface p-5 space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-ink">Record Consent Entry</h2>
          {errMsg && <p className="text-red-400">{errMsg}</p>}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <select
              value={form.organisation_id}
              onChange={(e) => setForm({ ...form, organisation_id: e.target.value })}
              className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            >
              <option value="">Select Organisation *</option>
              {orgs?.items.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
            <input
              value={form.purpose}
              onChange={(e) => setForm({ ...form, purpose: e.target.value })}
              placeholder="Purpose (e.g. Advertising, Analytics)"
              className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
            <select
              value={form.status}
              onChange={(e) => setForm({ ...form, status: e.target.value })}
              className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            >
              <option value="unknown">Unknown</option>
              <option value="granted">Granted</option>
              <option value="denied">Denied</option>
              <option value="withdrawn">Withdrawn</option>
              <option value="expired">Expired</option>
              <option value="requires_verification">Requires Verification</option>
            </select>
            <input
              value={form.settings_url}
              onChange={(e) => setForm({ ...form, settings_url: e.target.value })}
              placeholder="Official Consent Settings URL (optional)"
              className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
            <input
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
              placeholder="Notes / source of consent observation"
              className="md:col-span-2 rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
          </div>
          <label className="inline-flex items-center gap-2 text-muted">
            <input
              type="checkbox"
              checked={form.is_optional}
              onChange={(e) => setForm({ ...form, is_optional: e.target.checked })}
            />
            Optional processing (e.g. targeted ads / marketing)
          </label>
          <div className="flex gap-2">
            <button
              onClick={() => createMut.mutate()}
              disabled={!form.organisation_id || createMut.isPending}
              className="rounded-lg bg-sky-500 px-4 py-2 text-white font-medium disabled:opacity-50"
            >
              Save Consent Record
            </button>
            <button
              onClick={() => setShowAdd(false)}
              className="rounded-lg border border-line px-4 py-2 text-muted"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {isLoading && <LoadingSkeleton rows={4} />}
      {error && <ErrorState message="Could not load consent records." onRetry={() => refetch()} />}

      {data && data.items.length === 0 && (
        <EmptyState
          title="No consent records yet"
          description="Record your consent status for an organisation to track withdrawals and official settings links."
        />
      )}

      {data && data.items.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-line bg-surface">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line text-[11px] uppercase text-muted">
              <tr>
                <th className="px-4 py-3">Organisation</th>
                <th className="px-4 py-3">Purpose</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Recorded / Withdrawn</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.items.map((c) => (
                <tr key={c.id} className="hover:bg-elevated/40">
                  <td className="px-4 py-3 font-medium text-ink">
                    {c.organisation_name || c.domain_fqdn || 'Unspecified'}
                    {c.is_optional && (
                      <div className="text-[10px] text-amber-300">Optional processing</div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-muted">{c.purpose}</td>
                  <td className="px-4 py-3">
                    <span className={`inline-block rounded border px-2 py-0.5 text-[10px] capitalize ${STATUS_BADGE[c.status] || ''}`}>
                      {c.status.replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-muted text-[11px]">
                    <div>Recorded: {new Date(c.recorded_at).toLocaleDateString()}</div>
                    {c.withdrawn_at && (
                      <div className="text-amber-300">
                        Withdrawn: {new Date(c.withdrawn_at).toLocaleDateString()}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                    {c.settings_url && (
                      <a
                        href={c.settings_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-accent hover:underline"
                      >
                        CMP <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                    {c.status !== 'withdrawn' && (
                      <button
                        onClick={() => {
                          if (
                            window.confirm(
                              'Record consent withdrawal? Note: this does NOT automatically delete previously collected data.'
                            )
                          ) {
                            withdrawMut.mutate(c.id);
                          }
                        }}
                        className="rounded border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 text-[11px] text-amber-300 hover:bg-amber-500/20"
                      >
                        Withdraw Consent
                      </button>
                    )}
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
