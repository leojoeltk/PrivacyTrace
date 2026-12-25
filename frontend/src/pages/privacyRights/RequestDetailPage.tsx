import React, { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, Check, Copy, ExternalLink, Mail, Send, ShieldCheck, Upload } from 'lucide-react';
import { privacyRightsApi } from '../../api/privacyRights';
import { extractApiError } from '../../api/client';
import { PrivacyRightsNavTabs, STATUS_CLASSES, STATUS_LABELS } from '../../components/PrivacyRightsNavTabs';
import { ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

export const RequestDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const [msg, setMsg] = useState('');
  const [errMsg, setErrMsg] = useState('');
  const [orgRefInput, setOrgRefInput] = useState('');
  const [submitNotes, setSubmitNotes] = useState('');
  const [guardianConfirm, setGuardianConfirm] = useState(false);

  // Response form state
  const [respType, setRespType] = useState('acknowledgement');
  const [respSummary, setRespSummary] = useState('');
  const [respScope, setRespScope] = useState('');
  const [respRetention, setRespRetention] = useState('');
  const [respRef, setRespRef] = useState('');

  // Upload state
  const [evFile, setEvFile] = useState<File | null>(null);
  const [evTitle, setEvTitle] = useState('');
  const [evType, setEvType] = useState('submission_confirmation');

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['pr-request-detail', id],
    queryFn: ({ signal }) => privacyRightsApi.requestDetail(id!, signal),
    enabled: Boolean(id),
  });

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['pr-request-detail', id] });
    qc.invalidateQueries({ queryKey: ['pr-requests'] });
    qc.invalidateQueries({ queryKey: ['privacy-rights-overview'] });
  };

  const approveMut = useMutation({
    mutationFn: () =>
      privacyRightsApi.approveRequest(id!, {
        confirmed_by_user: true,
        guardian_confirmed: guardianConfirm,
      }),
    onSuccess: () => {
      setMsg('Request approved by you — ready for official submission.');
      setErrMsg('');
      invalidate();
    },
    onError: (e) => setErrMsg(extractApiError(e)),
  });

  const submitMut = useMutation({
    mutationFn: (method: string) =>
      privacyRightsApi.submitRequest(id!, {
        submission_method: method,
        confirmed_by_user: true,
        organisation_reference_number: orgRefInput || undefined,
        notes: submitNotes || undefined,
      }),
    onSuccess: () => {
      setMsg('Submission recorded. Follow-up reminder scheduled.');
      setErrMsg('');
      invalidate();
    },
    onError: (e) => setErrMsg(extractApiError(e)),
  });

  const responseMut = useMutation({
    mutationFn: () =>
      privacyRightsApi.recordResponse(id!, {
        response_type: respType,
        summary: respSummary,
        scope_claimed: respScope || undefined,
        retention_reasons: respRetention || undefined,
        raw_reference_number: respRef || undefined,
      }),
    onSuccess: () => {
      setRespSummary('');
      setRespScope('');
      setRespRetention('');
      setRespRef('');
      setMsg('Organisation response recorded and verification level updated.');
      setErrMsg('');
      invalidate();
    },
    onError: (e) => setErrMsg(extractApiError(e)),
  });

  const uploadMut = useMutation({
    mutationFn: () =>
      privacyRightsApi.uploadEvidence(id!, evFile!, evType, evTitle || evFile!.name),
    onSuccess: () => {
      setEvFile(null);
      setEvTitle('');
      setMsg('Evidence encrypted with AES-256-GCM and stored in vault.');
      setErrMsg('');
      invalidate();
    },
    onError: (e) => setErrMsg(extractApiError(e)),
  });

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/privacy-rights/requests"
          className="inline-flex items-center gap-1 text-xs text-muted hover:text-ink mb-2"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Requests
        </Link>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold text-ink">
            {data?.organization_name || 'Request Details'}
          </h1>
          {data && (
            <span className={`rounded border px-2.5 py-0.5 text-xs ${STATUS_CLASSES[data.status] || ''}`}>
              {STATUS_LABELS[data.status] || data.status}
            </span>
          )}
          {data?.is_test_mock && (
            <span className="rounded bg-purple-500/20 px-2 py-0.5 text-[10px] text-purple-300">
              TEST MOCK
            </span>
          )}
        </div>
        {data?.reference_code && (
          <p className="text-xs font-mono text-muted mt-1">{data.reference_code} · {data.request_type_label}</p>
        )}
      </div>

      <PrivacyRightsNavTabs />

      {msg && <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">{msg}</div>}
      {errMsg && <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">{errMsg}</div>}

      {isLoading && <LoadingSkeleton rows={6} />}
      {error && <ErrorState message="Could not load request details." onRetry={() => refetch()} />}

      {data && (
        <div className="space-y-6">
          {/* Verification Banner */}
          {data.latest_verification && (
            <div className="rounded-xl border border-line bg-surface p-4 flex items-start gap-3">
              <ShieldCheck className="h-5 w-5 text-sky-400 shrink-0 mt-0.5" />
              <div className="text-xs">
                <div className="font-semibold text-ink">
                  Verification Level {data.latest_verification.verification_level}:{' '}
                  {data.latest_verification.level_label}
                </div>
                <p className="text-muted mt-0.5">{data.latest_verification.status_message}</p>
              </div>
            </div>
          )}

          {/* Approval & Submission Step */}
          <div className="rounded-xl border border-line bg-surface p-5 space-y-4 text-xs">
            <h2 className="text-sm font-semibold text-ink">1. Review, Approve & Official Submission</h2>
            <pre className="whitespace-pre-wrap rounded-lg border border-line bg-elevated p-3 font-mono text-[11px] text-ink max-h-64 overflow-y-auto">
              {data.generated_content}
            </pre>
            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => {
                  navigator.clipboard.writeText(data.generated_content);
                  setMsg('Request text copied to clipboard.');
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-elevated px-3 py-1.5 text-ink hover:bg-elevated/70"
              >
                <Copy className="h-3.5 w-3.5" /> Copy Request Text
              </button>
              {data.official_target_url && (
                <a
                  href={data.official_target_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-emerald-300"
                >
                  Open Official Portal <ExternalLink className="h-3.5 w-3.5" />
                </a>
              )}
              {data.mailto_draft_url && (
                <a
                  href={data.mailto_draft_url}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-1.5 text-sky-300"
                >
                  <Mail className="h-3.5 w-3.5" /> Open Email Draft
                </a>
              )}
            </div>
            <p className="text-[11px] text-amber-300/80">
              Opening a portal or email draft does <strong>not</strong> mark this request submitted. Confirm submission below only after you actually send it.
            </p>

            {!data.user_approved_at && (
              <div className="border-t border-line pt-3 space-y-2">
                {data.guardian_assisted && (
                  <label className="inline-flex items-center gap-2 text-amber-200">
                    <input
                      type="checkbox"
                      checked={guardianConfirm}
                      onChange={(e) => setGuardianConfirm(e.target.checked)}
                    />
                    I confirm as parent/legal guardian that I reviewed and approve this request.
                  </label>
                )}
                <div>
                  <button
                    onClick={() => approveMut.mutate()}
                    disabled={approveMut.isPending}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-4 py-2 text-white font-medium hover:bg-sky-400"
                  >
                    <Check className="h-4 w-4" /> Approve Request for Submission
                  </button>
                </div>
              </div>
            )}

            {data.user_approved_at && !data.submitted_at && (
              <div className="border-t border-line pt-3 space-y-3">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <input
                    value={orgRefInput}
                    onChange={(e) => setOrgRefInput(e.target.value)}
                    placeholder="Organisation Ticket / Reference # (if provided)"
                    className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
                  />
                  <input
                    value={submitNotes}
                    onChange={(e) => setSubmitNotes(e.target.value)}
                    placeholder="Submission confirmation notes"
                    className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
                  />
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    onClick={() => submitMut.mutate('recorded_manual')}
                    disabled={submitMut.isPending}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-white font-medium hover:bg-emerald-500"
                  >
                    <Send className="h-3.5 w-3.5" /> Record Manual Submission
                  </button>
                  {data.has_supported_api && (
                    <button
                      onClick={() => submitMut.mutate('official_api')}
                      disabled={submitMut.isPending}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-4 py-2 text-white font-medium hover:bg-sky-500"
                    >
                      Submit via Official API ({data.supported_api_type})
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Record Organisation Response */}
          <div className="rounded-xl border border-line bg-surface p-5 space-y-3 text-xs">
            <h2 className="text-sm font-semibold text-ink">2. Record Organisation Response</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <select
                value={respType}
                onChange={(e) => setRespType(e.target.value)}
                className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              >
                <option value="acknowledgement">Acknowledgement</option>
                <option value="identity_verification">Identity Verification Required</option>
                <option value="in_progress">In Progress</option>
                <option value="deleted_claimed">Organisation Reported Deletion</option>
                <option value="partial_deletion">Partial Deletion</option>
                <option value="rejected">Rejected / Refused</option>
                <option value="exception_notice">Legal Exception Notice</option>
              </select>
              <input
                value={respRef}
                onChange={(e) => setRespRef(e.target.value)}
                placeholder="Organisation Ref #"
                className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              />
              <input
                value={respScope}
                onChange={(e) => setRespScope(e.target.value)}
                placeholder="Scope claimed (optional)"
                className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              />
              <textarea
                rows={2}
                value={respSummary}
                onChange={(e) => setRespSummary(e.target.value)}
                placeholder="Summary of the organisation's actual response (auto-redacted)..."
                className="md:col-span-3 rounded-lg border border-line bg-elevated p-2.5 text-ink"
              />
              <input
                value={respRetention}
                onChange={(e) => setRespRetention(e.target.value)}
                placeholder="Backups / legal retention exceptions mentioned (optional)"
                className="md:col-span-3 rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              />
            </div>
            <button
              onClick={() => responseMut.mutate()}
              disabled={respSummary.trim().length < 3 || responseMut.isPending}
              className="rounded-lg bg-sky-500 px-4 py-2 text-white font-medium disabled:opacity-50"
            >
              Record Response & Re-evaluate Verification
            </button>
          </div>

          {/* Evidence Vault Upload */}
          <div className="rounded-xl border border-line bg-surface p-5 space-y-3 text-xs">
            <h2 className="text-sm font-semibold text-ink">3. Encrypted Evidence Vault Attachments</h2>
            <div className="flex flex-wrap items-center gap-3">
              <select
                value={evType}
                onChange={(e) => setEvType(e.target.value)}
                className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              >
                <option value="submission_confirmation">Submission Confirmation</option>
                <option value="email_receipt">Email Receipt</option>
                <option value="organisation_response">Organisation Response</option>
                <option value="request_copy">Request Copy</option>
                <option value="policy_snapshot">Policy Snapshot</option>
                <option value="supporting_document">Supporting Document</option>
                <option value="verification_note">Verification Note</option>
              </select>
              <input
                value={evTitle}
                onChange={(e) => setEvTitle(e.target.value)}
                placeholder="Title"
                className="rounded-lg border border-line bg-elevated px-3 py-2 text-ink"
              />
              <input
                type="file"
                onChange={(e) => setEvFile(e.target.files?.[0] || null)}
                className="text-xs text-muted"
              />
              <button
                onClick={() => uploadMut.mutate()}
                disabled={!evFile || uploadMut.isPending}
                className="inline-flex items-center gap-1 rounded-lg bg-sky-500 px-3 py-2 text-white disabled:opacity-50"
              >
                <Upload className="h-3.5 w-3.5" /> Encrypt & Store
              </button>
            </div>
            {data.evidence.length > 0 && (
              <div className="space-y-1.5 pt-2">
                {data.evidence.map((ev) => (
                  <div key={ev.id} className="flex items-center justify-between rounded border border-line bg-elevated/40 px-3 py-2">
                    <span>
                      <strong>{ev.title}</strong> · {ev.original_filename} ({Math.ceil(ev.size_bytes / 1024)} KB, AES-256-GCM)
                    </span>
                    <button
                      onClick={() => privacyRightsApi.vaultDownload(ev.id, ev.original_filename)}
                      className="text-accent hover:underline"
                    >
                      Download
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Request Timeline */}
          <div className="rounded-xl border border-line bg-surface p-5 space-y-3 text-xs">
            <h2 className="text-sm font-semibold text-ink">Request Timeline</h2>
            <div className="space-y-3 border-l-2 border-line pl-4">
              {data.events.map((ev) => (
                <div key={ev.id} className="relative">
                  <div className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full bg-sky-400" />
                  <div className="text-[11px] text-muted">
                    {new Date(ev.created_at).toLocaleString()} · <span className="uppercase">{ev.actor_type}</span>
                  </div>
                  <div className="text-ink font-medium">{ev.summary}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
