import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { extractApiError } from '../api/client';
import { intelligenceApi } from '../api/endpoints';
import { DataFlowGraph } from '../components/DataFlowGraph';
import { EvidenceBadge } from '../components/ui/EvidenceBadge';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/ui/StateViews';

export const DataFlowsPage: React.FC = () => {
  const [evidenceFilter, setEvidenceFilter] = useState('');

  const flowsQ = useQuery({
    queryKey: ['dataFlows', { evidence_level: evidenceFilter }],
    queryFn: ({ signal }) =>
      intelligenceApi.dataFlows({ page: 1, page_size: 50, evidence_level: evidenceFilter }, signal),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink">Data Flow Visualisation</h1>
          <p className="text-xs text-muted mt-0.5">
            Interactive evidence-backed map of observed website → third-party domain connections
          </p>
        </div>
        <select
          aria-label="Filter by evidence level"
          value={evidenceFilter}
          onChange={(e) => setEvidenceFilter(e.target.value)}
          className="rounded-lg border border-line bg-surface px-3 py-2 text-xs text-ink"
        >
          <option value="">All evidence tiers</option>
          <option value="unverified">Unverified</option>
          <option value="tracking_detected">Tracking detected</option>
          <option value="potential_pii_transmission">Potential PII</option>
          <option value="confirmed_pii_transmission">Confirmed identifier</option>
        </select>
      </div>

      {flowsQ.isError ? (
        <ErrorState message={extractApiError(flowsQ.error)} onRetry={() => void flowsQ.refetch()} />
      ) : flowsQ.isLoading ? (
        <div className="card-panel p-5">
          <LoadingSkeleton rows={6} />
        </div>
      ) : !flowsQ.data || flowsQ.data.items.length === 0 ? (
        <div className="card-panel p-5">
          <EmptyState
            title="No data flows recorded yet"
            description="Browse websites with the synced extension to populate real first-party to third-party connection edges."
          />
        </div>
      ) : (
        <>
          <div className="card-panel p-5">
            <h2 className="text-sm font-semibold text-ink mb-3">
              Network Flow Graph (click any node to highlight connections)
            </h2>
            <DataFlowGraph flows={flowsQ.data.items} />
          </div>

          <div className="card-panel overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-elevated/60 border-b border-line text-muted uppercase text-[10px]">
                  <tr>
                    <th className="py-3 px-4">Source Website</th>
                    <th className="py-3 px-4">Destination Domain</th>
                    <th className="py-3 px-4">Resource</th>
                    <th className="py-3 px-4">Evidence</th>
                    <th className="py-3 px-4">Confidence</th>
                    <th className="py-3 px-4 text-right">Requests</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {flowsQ.data.items.map((f) => (
                    <tr key={f.id} className="hover:bg-elevated/40">
                      <td className="py-2.5 px-4 font-medium text-ink">
                        <Link to={`/visits/${f.visit_id}`} className="hover:text-accent hover:underline">
                          {f.site_domain}
                        </Link>
                      </td>
                      <td className="py-2.5 px-4 font-mono text-muted">{f.destination_domain}</td>
                      <td className="py-2.5 px-4 text-muted">{f.resource_type}</td>
                      <td className="py-2.5 px-4">
                        <EvidenceBadge level={f.evidence_level} />
                      </td>
                      <td className="py-2.5 px-4 tabular-nums text-ink">
                        {Math.round(f.confidence_score * 100)}%
                      </td>
                      <td className="py-2.5 px-4 text-right tabular-nums text-ink">
                        {f.request_count}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
