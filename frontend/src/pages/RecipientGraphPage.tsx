import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { extractApiError } from '../api/client';
import { recipientsApi } from '../api/endpoints';
import { RecipientGraphSvg } from '../components/RecipientGraphSvg';
import { RecipientNavTabs } from '../components/RecipientNavTabs';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/ui/StateViews';

export const RecipientGraphPage: React.FC = () => {
  const query = useQuery({
    queryKey: ['recipientGraph'],
    queryFn: ({ signal }) => recipientsApi.graph(45, signal),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-ink">Website → Recipient → Organisation Map</h1>
        <p className="text-xs text-muted mt-0.5">
          Interactive 3-tier relationship graph constructed exclusively from real PostgreSQL observations
        </p>
      </div>

      <RecipientNavTabs />

      {query.isError ? (
        <ErrorState message={extractApiError(query.error)} onRetry={() => void query.refetch()} />
      ) : query.isLoading ? (
        <LoadingSkeleton rows={6} />
      ) : !query.data || query.data.edges.length === 0 ? (
        <div className="card-panel p-5">
          <EmptyState
            title="No recipient relationships recorded yet"
            description="No imaginary connections are displayed. Browse websites with Backend API Sync enabled."
          />
        </div>
      ) : (
        <div className="card-panel p-5 space-y-3">
          <RecipientGraphSvg edges={query.data.edges} />
          <p className="text-[11px] text-muted">{query.data.disclaimer}</p>
        </div>
      )}
    </div>
  );
};
