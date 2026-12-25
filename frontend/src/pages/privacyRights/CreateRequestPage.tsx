import React, { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { AlertCircle, ShieldAlert } from 'lucide-react';
import { privacyRightsApi } from '../../api/privacyRights';
import { extractApiError } from '../../api/client';
import { PrivacyRightsNavTabs } from '../../components/PrivacyRightsNavTabs';

const REQUEST_TYPES = [
  { code: 'data_deletion', label: 'Personal Data Deletion Request' },
  { code: 'erasure', label: 'Erasure Request' },
  { code: 'consent_withdrawal', label: 'Consent Withdrawal Notice' },
  { code: 'data_access', label: 'Personal Data Access Request' },
  { code: 'data_correction', label: 'Data Correction Request' },
  { code: 'opt_out', label: 'Opt-Out Request' },
  { code: 'data_sharing_inquiry', label: 'Request for Info About Data Sharing' },
];

export const CreateRequestPage: React.FC = () => {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const presetOrgId = params.get('orgId') || '';

  const [orgId, setOrgId] = useState(presetOrgId);
  const [orgNameManual, setOrgNameManual] = useState('');
  const [requestType, setRequestType] = useState('data_deletion');
  const [jurisdiction, setJurisdiction] = useState('IN');
  const [contactEmail, setContactEmail] = useState('');
  const [accountId, setAccountId] = useState('');
  const [dataCategories, setDataCategories] = useState('tracking identifiers, cookies, advertising profile');
  const [purpose, setPurpose] = useState('');
  const [explanation, setExplanation] = useState('');
  const [submissionMethod, setSubmissionMethod] = useState('manual_portal');
  const [guardianAssisted, setGuardianAssisted] = useState(false);
  const [bodyText, setBodyText] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  const { data: orgs } = useQuery({
    queryKey: ['pr-orgs-picker'],
    queryFn: ({ signal }) => privacyRightsApi.organisations({}, signal),
  });
  const { data: profile } = useQuery({
    queryKey: ['pr-profile'],
    queryFn: ({ signal }) => privacyRightsApi.profile(signal),
  });

  useEffect(() => {
    if (profile) {
      setJurisdiction(profile.jurisdiction || 'IN');
      if (profile.is_minor_guardian_mode) setGuardianAssisted(true);
    }
  }, [profile]);

  const selectedOrg = orgs?.items.find((o) => o.id === orgId);
  const effectiveOrgName = selectedOrg?.name || orgNameManual || '[Organisation Name]';

  const tplMut = useMutation({
    mutationFn: () =>
      privacyRightsApi.previewTemplate({
        request_type: requestType,
        organisation_name: effectiveOrgName,
        jurisdiction,
        guardian_assisted: guardianAssisted,
      }),
    onSuccess: (res) => setBodyText(res.body),
  });

  const createMut = useMutation({
    mutationFn: () =>
      privacyRightsApi.createRequest({
        organisation_id: orgId || undefined,
        organization_name: selectedOrg?.name || orgNameManual,
        request_type: requestType,
        jurisdiction,
        purpose: purpose || undefined,
        data_categories: dataCategories
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        contact_email: contactEmail || undefined,
        account_identifier: accountId || undefined,
        additional_explanation: explanation || undefined,
        generated_content: bodyText || undefined,
        submission_method: submissionMethod,
        guardian_assisted: guardianAssisted,
      }),
    onSuccess: (created) => navigate(`/privacy-rights/requests/${created.id}`),
    onError: (err) => setErrorMsg(extractApiError(err)),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-ink">Create Privacy / Deletion Request</h1>
        <p className="text-sm text-muted mt-1">
          Drafts are never sent automatically. You will review, approve, and submit through an official channel in the next step.
        </p>
      </div>

      <PrivacyRightsNavTabs />

      <div className="flex items-start gap-3 rounded-xl border border-sky-500/30 bg-sky-500/10 p-4 text-xs text-sky-200">
        <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-sky-400" />
        <div>
          Templates are jurisdiction-aware starting drafts (India DPDP Act, 2023 configured initially). They do{' '}
          <strong>not</strong> guarantee legal enforceability or hardcode unverified statutory deadlines. Never enter passwords or auth tokens.
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
          {errorMsg}
        </div>
      )}

      <div className="rounded-xl border border-line bg-surface p-6 space-y-4 text-xs">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <label className="space-y-1">
            <span className="text-muted">Organisation (from Registry)</span>
            <select
              value={orgId}
              onChange={(e) => setOrgId(e.target.value)}
              className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            >
              <option value="">-- Select or enter manually below --</option>
              {orgs?.items.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
          </label>
          {!orgId && (
            <label className="space-y-1">
              <span className="text-muted">Manual Organisation Name *</span>
              <input
                value={orgNameManual}
                onChange={(e) => setOrgNameManual(e.target.value)}
                placeholder="e.g. Example Analytics Ltd."
                className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              />
            </label>
          )}
          <label className="space-y-1">
            <span className="text-muted">Request Type</span>
            <select
              value={requestType}
              onChange={(e) => setRequestType(e.target.value)}
              className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            >
              {REQUEST_TYPES.map((t) => (
                <option key={t.code} value={t.code}>
                  {t.label}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-muted">Jurisdiction</span>
            <select
              value={jurisdiction}
              onChange={(e) => setJurisdiction(e.target.value)}
              className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            >
              {(profile?.available_jurisdictions || [{ code: 'IN', label: 'India' }]).map((j) => (
                <option key={j.code} value={j.code}>
                  {j.label} ({j.code})
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-muted">Verified Reply Email (optional, encrypted at rest)</span>
            <input
              type="email"
              value={contactEmail}
              onChange={(e) => setContactEmail(e.target.value)}
              placeholder="Never inferred automatically"
              className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
          </label>
          <label className="space-y-1">
            <span className="text-muted">Account / Reference Identifier (optional, encrypted)</span>
            <input
              value={accountId}
              onChange={(e) => setAccountId(e.target.value)}
              placeholder="Do NOT enter passwords or tokens"
              className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
          </label>
          <label className="space-y-1 md:col-span-2">
            <span className="text-muted">Data Categories (comma-separated)</span>
            <input
              value={dataCategories}
              onChange={(e) => setDataCategories(e.target.value)}
              className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
          </label>
          <label className="space-y-1">
            <span className="text-muted">Purpose / Context (optional)</span>
            <input
              value={purpose}
              onChange={(e) => setPurpose(e.target.value)}
              placeholder="e.g. Cross-site ad tracking observed"
              className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            />
          </label>
          <label className="space-y-1">
            <span className="text-muted">Preferred Submission Method</span>
            <select
              value={submissionMethod}
              onChange={(e) => setSubmissionMethod(e.target.value)}
              className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
            >
              <option value="manual_portal">Method B — Official Privacy Portal</option>
              <option value="email_draft">Method B — Email Draft (manual send)</option>
              <option value="official_api">Method A — Supported Official API (if available)</option>
            </select>
          </label>
        </div>

        <label className="inline-flex items-center gap-2 text-amber-200">
          <input
            type="checkbox"
            checked={guardianAssisted}
            onChange={(e) => setGuardianAssisted(e.target.checked)}
          />
          <ShieldAlert className="h-4 w-4 text-amber-400" />
          Guardian-assisted workflow (for minors — requires explicit guardian approval)
        </label>

        <div className="space-y-2 pt-2">
          <div className="flex items-center justify-between">
            <span className="text-muted font-medium">Editable Request Text</span>
            <button
              type="button"
              onClick={() => tplMut.mutate()}
              className="rounded border border-line bg-elevated px-3 py-1 text-[11px] text-accent hover:bg-elevated/80"
            >
              {tplMut.isPending ? 'Generating...' : 'Generate Jurisdiction Template'}
            </button>
          </div>
          <textarea
            rows={10}
            value={bodyText}
            onChange={(e) => setBodyText(e.target.value)}
            placeholder="Click 'Generate Jurisdiction Template' or leave blank to auto-generate on save..."
            className="w-full rounded-lg border border-line bg-elevated p-3 font-mono text-[11px] text-ink"
          />
        </div>

        <label className="space-y-1 block">
          <span className="text-muted">Additional Explanation (optional)</span>
          <textarea
            rows={2}
            value={explanation}
            onChange={(e) => setExplanation(e.target.value)}
            className="w-full rounded-lg border border-line bg-elevated p-2.5 text-ink"
          />
        </label>

        <div className="flex gap-3 pt-2">
          <button
            onClick={() => createMut.mutate()}
            disabled={(!orgId && !orgNameManual.trim()) || createMut.isPending}
            className="rounded-lg bg-sky-500 px-5 py-2 text-sm font-medium text-white hover:bg-sky-400 disabled:opacity-50"
          >
            {createMut.isPending ? 'Creating Draft...' : 'Save Draft Request'}
          </button>
        </div>
      </div>
    </div>
  );
};
