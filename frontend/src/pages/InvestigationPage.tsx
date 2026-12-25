import React, { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, Cookie, Eye, Info, ShieldCheck, X } from 'lucide-react';
import { extractApiError } from '../api/client';
import { intelligenceApi, telemetryApi } from '../api/endpoints';
import { EvidenceBadge } from '../components/ui/EvidenceBadge';
import { RiskBadge } from '../components/ui/RiskBadge';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/ui/StateViews';

export const InvestigationPage: React.FC = () => {
  const { visitId = '' } = useParams();
  const [selectedDetectionId, setSelectedDetectionId] = useState<string | null>(null);

  const detailQ = useQuery({
    queryKey: ['visitDetail', visitId],
    queryFn: ({ signal }) => telemetryApi.visitDetail(visitId, signal),
    enabled: Boolean(visitId),
  });

  const requestsQ = useQuery({
    queryKey: ['visitRequests', visitId],
    queryFn: ({ signal }) => telemetryApi.visitRequests(visitId, signal),
    enabled: Boolean(visitId),
  });

  const cookieQ = useQuery({
    queryKey: ['cookieAnalysis', visitId],
    queryFn: ({ signal }) => intelligenceApi.cookieAnalysis(visitId, signal),
    enabled: Boolean(visitId),
  });

  const siteDomain = detailQ.data?.visit.domain ?? '';
  const baselineQ = useQuery({
    queryKey: ['behaviour', siteDomain],
    queryFn: ({ signal }) => intelligenceApi.behaviourBaseline(siteDomain, signal),
    enabled: Boolean(siteDomain),
  });

  const dossierQ = useQuery({
    queryKey: ['evidence', selectedDetectionId],
    queryFn: ({ signal }) => intelligenceApi.evidenceDossier(selectedDetectionId!, signal),
    enabled: Boolean(selectedDetectionId),
  });

  if (detailQ.isLoading) return <LoadingSkeleton rows={8} />;
  if (detailQ.isError || !detailQ.data) {
    return (
      <ErrorState
        message={detailQ.isError ? extractApiError(detailQ.error) : 'Visit not found.'}
        onRetry={() => void detailQ.refetch()}
      />
    );
  }

  const { visit, third_party_domains, cookies_count, third_party_cookies_count, detections, risk_assessment } =
    detailQ.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link
            to="/websites"
            className="inline-flex items-center gap-1.5 text-xs text-muted hover:text-accent mb-2"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Websites
          </Link>
          <h1 className="text-xl font-semibold text-ink">{visit.domain}</h1>
          <p className="text-xs text-muted font-mono mt-0.5 break-all">{visit.page_url_sanitized}</p>
          <p className="text-[11px] text-muted mt-1">
            Observed {new Date(visit.started_at).toLocaleString()} · {visit.third_party_count} 3P request(s) ·{' '}
            {cookies_count} cookie metadata record(s) ({third_party_cookies_count} third-party)
          </p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <RiskBadge category={risk_assessment?.risk_category} score={risk_assessment?.total_score} />
          <span className="text-[11px] text-muted">
            Rule: {risk_assessment?.rule_score ?? 0}/70 · ML: {risk_assessment?.ml_anomaly_score ?? 0}/30 (
            {risk_assessment?.ml_status ?? 'insufficient_baseline'})
          </span>
        </div>
      </div>

      {/* Risk Explanation + Behaviour Baseline */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="card-panel p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-ink mb-3 flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-accent" /> Explainable Risk Breakdown
          </h2>
          {!risk_assessment || risk_assessment.reasons.length === 0 ? (
            <p className="text-xs text-muted">
              No risk-elevating factors were triggered for this visit. Plain third-party requests alone do not inflate risk.
            </p>
          ) : (
            <ul className="space-y-2">
              {risk_assessment.reasons.map((r, i) => (
                <li
                  key={`${r.code}-${i}`}
                  className="flex items-start justify-between gap-3 rounded-lg bg-elevated/60 px-3 py-2.5 text-xs"
                >
                  <div>
                    <span className="font-semibold text-ink">{r.code.replace(/_/g, ' ')}</span>
                    {r.source && (
                      <span className="ml-2 rounded bg-surface px-1.5 py-0.5 text-[10px] text-muted border border-line">
                        {r.source}
                      </span>
                    )}
                    <p className="text-muted mt-0.5">{r.description}</p>
                  </div>
                  <span className="font-mono font-semibold text-accent shrink-0">+{r.points}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="card-panel p-5">
          <h2 className="text-sm font-semibold text-ink mb-3">Historical Baseline</h2>
          {baselineQ.isLoading ? (
            <LoadingSkeleton rows={3} />
          ) : baselineQ.data && baselineQ.data.sample_visit_count > 0 ? (
            <dl className="space-y-2.5 text-xs">
              <div className="flex justify-between">
                <dt className="text-muted">Prior visits</dt>
                <dd className="font-semibold text-ink tabular-nums">
                  {baselineQ.data.sample_visit_count}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-muted">Avg 3P domains</dt>
                <dd className="font-semibold text-ink tabular-nums">
                  {baselineQ.data.avg_third_party_domains}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-muted">Avg trackers</dt>
                <dd className="font-semibold text-ink tabular-nums">
                  {baselineQ.data.avg_known_trackers}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-muted">Avg persistent cookies</dt>
                <dd className="font-semibold text-ink tabular-nums">
                  {baselineQ.data.avg_persistent_cookies}
                </dd>
              </div>
            </dl>
          ) : (
            <p className="text-xs text-muted">No historical baseline stored yet.</p>
          )}
          <h3 className="text-xs font-semibold text-ink mt-5 mb-2">
            Third-Party Domains ({third_party_domains.length})
          </h3>
          <div className="flex flex-wrap gap-1.5 max-h-32 overflow-y-auto">
            {third_party_domains.map((d) => (
              <span
                key={d}
                className="rounded border border-line bg-elevated px-2 py-0.5 text-[11px] font-mono text-muted"
              >
                {d}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Detections & Evidence */}
      <div className="card-panel p-5">
        <h2 className="text-sm font-semibold text-ink mb-3">
          Detection Events &amp; Evidence ({detections.length})
        </h2>
        {detections.length === 0 ? (
          <EmptyState
            title="No detections triggered"
            description="Only known tracker matches, verified metadata findings, or identifier indicators create detections."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-muted uppercase tracking-wider text-[10px]">
                <tr>
                  <th className="py-2 pr-3">Rule / Category</th>
                  <th className="py-2 px-3">Destination</th>
                  <th className="py-2 px-3">Evidence Tier</th>
                  <th className="py-2 px-3">Confidence</th>
                  <th className="py-2 px-3">Source</th>
                  <th className="py-2 pl-3 text-right">Dossier</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {detections.map((d) => (
                  <tr key={d.id} className="hover:bg-elevated/40">
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-ink">{d.rule_code.replace(/_/g, ' ')}</div>
                      <div className="text-[11px] text-muted">{d.category}</div>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-muted">
                      {d.destination_domain ?? '—'}
                    </td>
                    <td className="py-2.5 px-3">
                      <EvidenceBadge level={d.evidence_level} />
                    </td>
                    <td className="py-2.5 px-3 tabular-nums text-ink">
                      {Math.round(d.confidence_score * 100)}%
                    </td>
                    <td className="py-2.5 px-3 text-muted">{d.detection_source}</td>
                    <td className="py-2.5 pl-3 text-right">
                      <button
                        onClick={() => setSelectedDetectionId(d.id)}
                        className="inline-flex items-center gap-1 rounded border border-line bg-elevated px-2 py-1 text-[11px] text-accent hover:border-accent"
                      >
                        <Eye className="h-3 w-3" /> Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Cookie Metadata Analysis */}
      <div className="card-panel p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
            <Cookie className="h-4 w-4 text-accent" /> Cookie Metadata Analysis
          </h2>
          <span className="text-[11px] text-muted">Raw cookie values are never stored</span>
        </div>
        {cookieQ.isLoading ? (
          <LoadingSkeleton rows={3} />
        ) : !cookieQ.data || cookieQ.data.total_records === 0 ? (
          <p className="text-xs text-muted">No cookie metadata captured for this visit.</p>
        ) : (
          <div className="space-y-3">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="rounded-lg bg-elevated/60 p-3">
                <div className="text-muted">Third-Party</div>
                <div className="text-lg font-semibold tabular-nums text-ink">
                  {cookieQ.data.third_party_count}
                </div>
              </div>
              <div className="rounded-lg bg-elevated/60 p-3">
                <div className="text-muted">Persistent</div>
                <div className="text-lg font-semibold tabular-nums text-ink">
                  {cookieQ.data.persistent_count}
                </div>
              </div>
              <div className="rounded-lg bg-elevated/60 p-3">
                <div className="text-muted">SameSite=None</div>
                <div className="text-lg font-semibold tabular-nums text-ink">
                  {cookieQ.data.samesite_none_count}
                </div>
              </div>
              <div className="rounded-lg bg-elevated/60 p-3">
                <div className="text-muted">Redacted Names</div>
                <div className="text-lg font-semibold tabular-nums text-ink">
                  {cookieQ.data.redacted_names_count}
                </div>
              </div>
            </div>
            {cookieQ.data.findings.length > 0 && (
              <div className="overflow-x-auto max-h-56 overflow-y-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-line text-muted text-[10px] uppercase">
                    <tr>
                      <th className="py-2 pr-3">Domain</th>
                      <th className="py-2 px-3">Key Name</th>
                      <th className="py-2 px-3">Signals</th>
                      <th className="py-2 pl-3">Severity</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {cookieQ.data.findings.map((f, idx) => (
                      <tr key={`${f.domain}-${f.key_name}-${idx}`}>
                        <td className="py-2 pr-3 font-mono text-muted">{f.domain}</td>
                        <td className="py-2 px-3 font-mono text-ink">{f.key_name}</td>
                        <td className="py-2 px-3 text-muted">{f.risk_signals.join(', ')}</td>
                        <td className="py-2 pl-3 capitalize text-ink">{f.severity}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="text-[11px] text-muted flex items-start gap-1.5">
              <Info className="h-3.5 w-3.5 shrink-0 mt-0.5" />
              {cookieQ.data.disclaimer}
            </p>
          </div>
        )}
      </div>

      {/* Request Timeline */}
      <div className="card-panel p-5">
        <h2 className="text-sm font-semibold text-ink mb-3">Sanitized Request Timeline</h2>
        {requestsQ.isLoading ? (
          <LoadingSkeleton rows={4} />
        ) : !requestsQ.data || requestsQ.data.items.length === 0 ? (
          <p className="text-xs text-muted">No outbound requests recorded for this visit.</p>
        ) : (
          <div className="overflow-x-auto max-h-72 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-muted text-[10px] uppercase sticky top-0 bg-surface">
                <tr>
                  <th className="py-2 pr-3">Time</th>
                  <th className="py-2 px-3">Method / Type</th>
                  <th className="py-2 px-3">Destination</th>
                  <th className="py-2 px-3">Path</th>
                  <th className="py-2 pl-3">Scope</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {requestsQ.data.items.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2 pr-3 text-muted whitespace-nowrap">
                      {new Date(r.observed_at).toLocaleTimeString()}
                    </td>
                    <td className="py-2 px-3 font-mono text-muted">
                      {r.http_method} · {r.resource_type}
                    </td>
                    <td className="py-2 px-3 font-mono text-ink">{r.destination_domain}</td>
                    <td className="py-2 px-3 font-mono text-muted truncate max-w-[200px]">
                      {r.sanitized_path}
                    </td>
                    <td className="py-2 pl-3">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                          r.is_third_party
                            ? 'bg-amber-500/10 text-amber-400'
                            : 'bg-sky-500/10 text-sky-400'
                        }`}
                      >
                        {r.is_third_party ? '3rd-party' : '1st-party'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Evidence Dossier Modal */}
      {selectedDetectionId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="card-panel w-full max-w-xl p-6 max-h-[85vh] overflow-y-auto space-y-4">
            <div className="flex items-start justify-between">
              <h3 className="text-base font-semibold text-ink">Evidence Dossier</h3>
              <button
                onClick={() => setSelectedDetectionId(null)}
                className="text-muted hover:text-ink"
                aria-label="Close evidence dossier"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {dossierQ.isLoading ? (
              <LoadingSkeleton rows={5} />
            ) : dossierQ.data ? (
              <div className="space-y-3 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <EvidenceBadge level={dossierQ.data.evidence_level} />
                  {dossierQ.data.risk_category && (
                    <RiskBadge category={dossierQ.data.risk_category} score={dossierQ.data.risk_score} />
                  )}
                  <span className="text-muted">
                    Confidence: {Math.round(dossierQ.data.confidence_score * 100)}%
                  </span>
                </div>
                <p className="text-ink leading-relaxed">{dossierQ.data.evidence_description}</p>
                <div className="grid grid-cols-2 gap-2 rounded-lg bg-elevated/60 p-3">
                  <div>
                    <span className="text-muted">Website</span>
                    <div className="font-mono text-ink">{dossierQ.data.website}</div>
                  </div>
                  <div>
                    <span className="text-muted">Destination</span>
                    <div className="font-mono text-ink">
                      {dossierQ.data.destination_domain ?? '—'}
                    </div>
                  </div>
                  <div>
                    <span className="text-muted">Source</span>
                    <div className="text-ink">{dossierQ.data.evidence_source}</div>
                  </div>
                  <div>
                    <span className="text-muted">Detected At</span>
                    <div className="text-ink">
                      {new Date(dossierQ.data.timestamp).toLocaleString()}
                    </div>
                  </div>
                </div>
                <div className="rounded-lg border border-amber-500/25 bg-amber-500/5 p-3 text-[11px] text-muted">
                  <strong className="text-amber-400">Visibility limitation:</strong>{' '}
                  {dossierQ.data.visibility_limitation}
                </div>
              </div>
            ) : (
              <p className="text-xs text-red-400">Unable to load dossier.</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
