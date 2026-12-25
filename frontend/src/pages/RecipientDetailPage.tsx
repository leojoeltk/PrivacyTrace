import React from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, Building2, CheckCircle2, ExternalLink, Info } from 'lucide-react';
import { extractApiError } from '../api/client';
import { recipientsApi } from '../api/endpoints';
import { EvidenceBadge } from '../components/ui/EvidenceBadge';
import { ErrorState, LoadingSkeleton } from '../components/ui/StateViews';

export const RecipientDetailPage: React.FC = () => {
  const { domain = '' } = useParams();
  const decoded = decodeURIComponent(domain);

  const query = useQuery({
    queryKey: ['recipientDomain', decoded],
    queryFn: ({ signal }) => recipientsApi.domainDetail(decoded, signal),
    enabled: Boolean(decoded),
  });

  if (query.isLoading) return <LoadingSkeleton rows={8} />;
  if (query.isError || !query.data) {
    return (
      <ErrorState
        message={query.isError ? extractApiError(query.error) : 'Domain not found.'}
        onRetry={() => void query.refetch()}
      />
    );
  }

  const d = query.data;

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/recipients/requests"
          className="inline-flex items-center gap-1.5 text-xs text-muted hover:text-accent mb-2"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Request Explorer
        </Link>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-mono font-semibold text-ink">{d.domain}</h1>
            <p className="text-xs text-muted mt-0.5">
              Category: <span className="capitalize text-ink">{d.category}</span> · Ownership:{' '}
              <span className="uppercase font-semibold text-ink">{d.ownership_status}</span> · Source:{' '}
              {d.intelligence_source}
            </p>
          </div>
          <div className="rounded-lg border border-line bg-surface px-4 py-2 text-right">
            <div className="text-[10px] uppercase text-muted">Risk Contribution</div>
            <div className="text-lg font-bold tabular-nums text-ink">{d.risk_contribution} pts</div>
          </div>
        </div>
      </div>

      {/* Summary Stats */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
        <div className="card-panel p-4">
          <div className="text-muted">Total Requests</div>
          <div className="text-xl font-semibold text-ink tabular-nums mt-1">{d.total_requests}</div>
        </div>
        <div className="card-panel p-4">
          <div className="text-muted">Websites Contacting</div>
          <div className="text-xl font-semibold text-ink tabular-nums mt-1">
            {d.contacting_websites.length}
          </div>
        </div>
        <div className="card-panel p-4">
          <div className="text-muted">First Observed</div>
          <div className="text-sm font-medium text-ink mt-1">
            {d.first_seen_at ? new Date(d.first_seen_at).toLocaleString() : 'Never'}
          </div>
        </div>
        <div className="card-panel p-4">
          <div className="text-muted">Last Observed</div>
          <div className="text-sm font-medium text-ink mt-1">
            {d.last_seen_at ? new Date(d.last_seen_at).toLocaleString() : 'Never'}
          </div>
        </div>
      </div>

      {/* Confirmed Facts vs Inferred Information */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="card-panel p-5 space-y-2.5">
          <h2 className="text-sm font-semibold text-emerald-400 flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4" /> Confirmed Facts
          </h2>
          <ul className="space-y-1.5 text-xs text-ink list-disc list-inside">
            {d.confirmed_facts.map((f, i) => (
              <li key={i}>{f}</li>
            ))}
          </ul>
        </div>
        <div className="card-panel p-5 space-y-2.5">
          <h2 className="text-sm font-semibold text-amber-400 flex items-center gap-2">
            <Info className="h-4 w-4" /> Inferred Information &amp; Limits
          </h2>
          <ul className="space-y-1.5 text-xs text-muted list-disc list-inside">
            {d.inferred_information.map((f, i) => (
              <li key={i}>{f}</li>
            ))}
          </ul>
          <p className="text-[11px] text-muted border-t border-line pt-2">{d.visibility_limitation}</p>
        </div>
      </div>

      {/* Organisation Card */}
      <div className="card-panel p-5">
        <h2 className="text-sm font-semibold text-ink mb-3 flex items-center gap-2">
          <Building2 className="h-4 w-4 text-accent" /> Associated Organisation
        </h2>
        {d.organisation ? (
          <div className="space-y-2 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Link
                to={`/recipients/organisations/${d.organisation.id}`}
                className="text-base font-semibold text-accent hover:underline"
              >
                {d.organisation.name}
              </Link>
              <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-semibold uppercase text-emerald-400">
                {d.organisation.ownership_status}
              </span>
            </div>
            {d.organisation.parent_organisation && (
              <p className="text-muted">Parent organisation: <strong className="text-ink">{d.organisation.parent_organisation}</strong></p>
            )}
            <p className="text-muted">{d.organisation.service_description}</p>
            <p className="text-[11px] text-muted">
              <strong>Ownership evidence:</strong> {d.organisation.ownership_evidence}
            </p>
            {d.organisation.privacy_policy_url && (
              <a
                href={d.organisation.privacy_policy_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-accent hover:underline"
              >
                Privacy Policy <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>
        ) : (
          <p className="text-xs text-muted">
            No verified organisation evidence exists for this domain. PRIVACYTRACE does not guess corporate ownership without authoritative data.
          </p>
        )}
      </div>

      {/* Contacting Websites + Evidence */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="card-panel p-5">
          <h2 className="text-sm font-semibold text-ink mb-3">Websites Contacting This Domain</h2>
          {d.contacting_websites.length === 0 ? (
            <p className="text-xs text-muted">No monitored websites have contacted this domain yet.</p>
          ) : (
            <div className="divide-y divide-line text-xs">
              {d.contacting_websites.map((w) => (
                <div key={w.site_domain} className="py-2.5 flex items-center justify-between gap-2">
                  <div>
                    <div className="font-medium text-ink">{w.site_domain}</div>
                    <div className="text-[11px] text-muted">{w.total_requests} request(s)</div>
                  </div>
                  <EvidenceBadge level={w.evidence_level} />
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card-panel p-5">
          <h2 className="text-sm font-semibold text-ink mb-3">Transmission Evidence Events</h2>
          {d.evidence_events.length === 0 ? (
            <p className="text-xs text-muted">No detection evidence events linked to this domain.</p>
          ) : (
            <div className="divide-y divide-line text-xs max-h-64 overflow-y-auto">
              {d.evidence_events.map((ev) => (
                <div key={ev.id} className="py-2.5 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-ink">{ev.rule_code}</span>
                    <EvidenceBadge level={ev.evidence_level} />
                  </div>
                  <p className="text-[11px] text-muted">{ev.summary}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Timeline */}
      <div className="card-panel p-5">
        <h2 className="text-sm font-semibold text-ink mb-3">Request Timeline</h2>
        {d.timeline.length === 0 ? (
          <p className="text-xs text-muted">No requests recorded for this domain.</p>
        ) : (
          <div className="overflow-x-auto max-h-72 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-muted uppercase text-[10px]">
                <tr>
                  <th className="py-2 pr-3">Time</th>
                  <th className="py-2 px-3">Website</th>
                  <th className="py-2 px-3">Method / Type</th>
                  <th className="py-2 px-3">Path</th>
                  <th className="py-2 pl-3">Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {d.timeline.map((t) => (
                  <tr key={t.id}>
                    <td className="py-2 pr-3 text-muted whitespace-nowrap">
                      {new Date(t.observed_at).toLocaleString()}
                    </td>
                    <td className="py-2 px-3 text-ink">{t.site_domain}</td>
                    <td className="py-2 px-3 font-mono text-muted">
                      {t.http_method} · {t.resource_type}
                    </td>
                    <td className="py-2 px-3 font-mono text-muted truncate max-w-[200px]">
                      {t.sanitized_path}
                    </td>
                    <td className="py-2 pl-3">
                      <EvidenceBadge level={t.evidence_level} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
