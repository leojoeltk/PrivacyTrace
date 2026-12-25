import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ExternalLink, Plus, Search } from 'lucide-react';
import { privacyRightsApi } from '../../api/privacyRights';
import { extractApiError } from '../../api/client';
import { PrivacyRightsNavTabs } from '../../components/PrivacyRightsNavTabs';
import { EmptyState, ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

export const PrivacyOrgsPage: React.FC = () => {
  const qc = useQueryClient();
  const [search, setSearch] = useState('');
  const [onlyObserved, setOnlyObserved] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [formError, setFormError] = useState('');
  const [form, setForm] = useState({
    name: '',
    legal_entity_name: '',
    category: 'unknown',
    official_website_url: '',
    privacy_policy_url: '',
    privacy_request_url: '',
    privacy_contact_email: '',
    ownership_evidence: '',
  });

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['pr-orgs', search, onlyObserved],
    queryFn: ({ signal }) =>
      privacyRightsApi.organisations({ search, only_observed: onlyObserved }, signal),
  });

  const createMut = useMutation({
    mutationFn: () => privacyRightsApi.createOrganisation(form),
    onSuccess: () => {
      setShowForm(false);
      setFormError('');
      setForm({
        name: '',
        legal_entity_name: '',
        category: 'unknown',
        official_website_url: '',
        privacy_policy_url: '',
        privacy_request_url: '',
        privacy_contact_email: '',
        ownership_evidence: '',
      });
      qc.invalidateQueries({ queryKey: ['pr-orgs'] });
      qc.invalidateQueries({ queryKey: ['privacy-rights-overview'] });
    },
    onError: (err) => setFormError(extractApiError(err)),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-ink">Third-Party Organisations</h1>
          <p className="text-sm text-muted mt-1">
            Official contacts, legal entities, verification confidence, and manual organisation registration.
          </p>
        </div>
        <button
          onClick={() => setShowForm((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-2 text-xs font-medium text-white hover:bg-sky-400"
        >
          <Plus className="h-4 w-4" /> Register Organisation
        </button>
      </div>

      <PrivacyRightsNavTabs />

      {showForm && (
        <div className="rounded-xl border border-line bg-surface p-5 space-y-4">
          <h2 className="text-sm font-semibold text-ink">Manual Organisation Registration</h2>
          <p className="text-xs text-muted">
            Only enter official URLs and contact addresses you have personally verified. User-registered entries remain private to your account.
          </p>
          {formError && <p className="text-xs text-red-400">{formError}</p>}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <input
              placeholder="Organisation Name *"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
            <input
              placeholder="Legal Entity Name (if distinct)"
              value={form.legal_entity_name}
              onChange={(e) => setForm({ ...form, legal_entity_name: e.target.value })}
              className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
            <input
              placeholder="Official Website (https://...)"
              value={form.official_website_url}
              onChange={(e) => setForm({ ...form, official_website_url: e.target.value })}
              className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
            <input
              placeholder="Privacy Policy URL (https://...)"
              value={form.privacy_policy_url}
              onChange={(e) => setForm({ ...form, privacy_policy_url: e.target.value })}
              className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
            <input
              placeholder="Official Privacy Request Portal URL"
              value={form.privacy_request_url}
              onChange={(e) => setForm({ ...form, privacy_request_url: e.target.value })}
              className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
            <input
              placeholder="Verified Privacy Contact Email"
              value={form.privacy_contact_email}
              onChange={(e) => setForm({ ...form, privacy_contact_email: e.target.value })}
              className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
            <input
              placeholder="Source / Evidence supporting this mapping"
              value={form.ownership_evidence}
              onChange={(e) => setForm({ ...form, ownership_evidence: e.target.value })}
              className="md:col-span-2 rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
          </div>
          <div className="flex gap-2">
            <button
              onClick={() => createMut.mutate()}
              disabled={!form.name.trim() || createMut.isPending}
              className="rounded-lg bg-sky-500 px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
            >
              {createMut.isPending ? 'Saving...' : 'Save Organisation'}
            </button>
            <button
              onClick={() => setShowForm(false)}
              className="rounded-lg border border-line px-4 py-2 text-xs text-muted hover:text-ink"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-4 w-4 text-muted absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search organisation or legal entity..."
            className="w-full rounded-lg border border-line bg-surface pl-9 pr-3 py-2 text-sm text-ink"
          />
        </div>
        <label className="inline-flex items-center gap-2 text-xs text-muted cursor-pointer">
          <input
            type="checkbox"
            checked={onlyObserved}
            onChange={(e) => setOnlyObserved(e.target.checked)}
          />
          Only organisations observed in my browsing
        </label>
      </div>

      {isLoading && <LoadingSkeleton rows={5} />}
      {error && <ErrorState message="Failed to load organisations." onRetry={() => refetch()} />}

      {data && data.items.length === 0 && (
        <EmptyState
          title="No matching organisations"
          description="Adjust your search filter or register an organisation manually."
        />
      )}

      {data && data.items.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-line bg-surface">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line text-[11px] uppercase text-muted">
              <tr>
                <th className="px-4 py-3">Organisation</th>
                <th className="px-4 py-3">Verification</th>
                <th className="px-4 py-3">Domains</th>
                <th className="px-4 py-3">Observed Reqs</th>
                <th className="px-4 py-3">Official Portals</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.items.map((org) => (
                <tr key={org.id} className="hover:bg-elevated/40">
                  <td className="px-4 py-3">
                    <Link
                      to={`/privacy-rights/organisations/${org.id}`}
                      className="font-semibold text-ink hover:text-accent"
                    >
                      {org.name}
                    </Link>
                    {org.legal_entity_name && (
                      <div className="text-[11px] text-muted">{org.legal_entity_name}</div>
                    )}
                    {org.is_user_registered && (
                      <span className="mt-1 inline-block rounded border border-sky-500/30 bg-sky-500/10 px-1.5 py-0.5 text-[10px] text-sky-300">
                        User Registered
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <span className="capitalize text-ink">{org.ownership_status}</span>
                    <div className="text-[11px] text-muted">
                      {Math.round(org.confidence_score * 100)}% conf.
                    </div>
                  </td>
                  <td className="px-4 py-3 tabular-nums">{org.known_domain_count}</td>
                  <td className="px-4 py-3 tabular-nums font-medium">{org.user_observed_requests}</td>
                  <td className="px-4 py-3 space-x-2">
                    {org.privacy_policy_url && (
                      <a
                        href={org.privacy_policy_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-accent hover:underline"
                      >
                        Policy <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                    {org.privacy_request_url && (
                      <a
                        href={org.privacy_request_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-emerald-400 hover:underline"
                      >
                        Portal <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                    {!org.privacy_policy_url && !org.privacy_request_url && (
                      <span className="text-muted">Not recorded</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap">
                    <Link
                      to={`/privacy-rights/organisations/${org.id}`}
                      className="rounded border border-line px-2.5 py-1 text-[11px] text-ink hover:bg-elevated mr-2"
                    >
                      Investigate
                    </Link>
                    <Link
                      to={`/privacy-rights/requests/new?orgId=${org.id}`}
                      className="rounded bg-sky-500/15 border border-sky-500/30 px-2.5 py-1 text-[11px] text-sky-300 hover:bg-sky-500/25"
                    >
                      Request Deletion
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
