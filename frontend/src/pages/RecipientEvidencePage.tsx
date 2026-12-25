import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { extractApiError } from '../api/client';
import { recipientsApi } from '../api/endpoints';
import { RecipientNavTabs } from '../components/RecipientNavTabs';
import { EvidenceBadge } from '../components/ui/EvidenceBadge';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/ui/StateViews';

export const RecipientEvidencePage: React.FC = () => {
  const [classification, setClassification] = useState('');

  const query = useQuery({
    queryKey: ['recipientEvidence', classification],
    queryFn: ({ signal }) =>
      recipientsApi.evidence({ page: 1, page_size: 40, classification }, signal),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-ink">Transmission Evidence Viewer</h1>
        <p className="text-xs text-muted mt-0.5">
          Strict evidence separation — confidence scores never replace actual observable proof
        </p>
      </div>

      <RecipientNavTabs />

      <div className="card-panel p-4 flex flex-wrap gap-3 items-center justify-between">
        <select
          aria-label="Filter evidence classification"
          value={classification}
          onChange={(e) => setClassification(e.target.value)}
          className="rounded-lg border border-line bg-elevated px-3 py-1.5 text-xs text-ink"
        >
          <option value="">All classifications</option>
          <option value="tracking_detected">Tracking Detected</option>
          <option value="potential_pii_transmission">Potential Personal Data Transmission</option>
          <option value="confirmed_pii_transmission">Transmission Supported by Evidence</option>
          <option value="unverified">Unverified</option>
        </select>
        <span className="text-[11px] text-muted">
          Encrypted HTTPS payloads are never inspected or claimed visible.
        </span>
      </div>

      {query.isError ? (
        <ErrorState message={extractApiError(query.error)} onRetry={() => void query.refetch()} />
      ) : query.isLoading ? (
        <LoadingSkeleton rows={6} />
      ) : !query.data || query.data.items.length === 0 ? (
        <div className="card-panel p-5">
          <EmptyState
            title="No evidence records match"
            description="Only real observed third-party requests populate this viewer."
          />
        </div>
      ) : (
        <div className="space-y-3">
          {query.data.items.map((item) => (
            <div key={item.id} className="card-panel p-4 space-y-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <EvidenceBadge level={item.classification} />
                  <Link
                    to={`/recipients/domains/${encodeURIComponent(item.destination_domain)}`}
                    className="font-mono font-semibold text-accent hover:underline"
                  >
                    {item.destination_domain}
                  </Link>
                  <span className="text-muted">← {item.parent_website}</span>
                </div>
                <span className="text-muted tabular-nums">
                  Confidence: {Math.round(item.confidence_score * 100)}% ·{' '}
                  {new Date(item.observed_at).toLocaleString()}
                </span>
              </div>
              <div className="text-muted">
                Source: <strong className="text-ink">{item.detection_source}</strong> ·{' '}
                {item.supporting_evidence.http_method} {item.supporting_evidence.resource_type} ·
                Params: {item.supporting_evidence.query_param_names.join(', ') || 'none'} ·
                Indicators: {item.supporting_evidence.indicator_count}
              </div>
              <div className="rounded-lg bg-elevated/60 px-3 py-2 text-[11px] text-muted">
                <strong>Limitation:</strong> {item.limitations}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
