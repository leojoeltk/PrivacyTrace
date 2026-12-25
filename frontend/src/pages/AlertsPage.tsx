import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, ChevronLeft, ChevronRight, XCircle } from 'lucide-react';
import { extractApiError } from '../api/client';
import { alertsApi } from '../api/endpoints';
import { RiskBadge } from '../components/ui/RiskBadge';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/ui/StateViews';
import type { AlertStatus, RiskCategory } from '../types/api';

export const AlertsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<AlertStatus | ''>('');
  const [riskFilter, setRiskFilter] = useState<RiskCategory | ''>('');
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const query = useQuery({
    queryKey: ['alerts', { page, page_size: pageSize, status: statusFilter, risk_category: riskFilter }],
    queryFn: ({ signal }) =>
      alertsApi.list(
        { page, page_size: pageSize, status: statusFilter, risk_category: riskFilter },
        signal
      ),
  });

  const statusMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: AlertStatus }) =>
      alertsApi.updateStatus(id, status),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['alerts'] });
      void queryClient.invalidateQueries({ queryKey: ['summary'] });
    },
  });

  const totalPages = Math.max(1, Math.ceil((query.data?.total ?? 0) / pageSize));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-ink">Alert Centre</h1>
        <p className="text-xs text-muted mt-0.5">
          Real-time threshold-filtered privacy alerts updated via WebSocket
        </p>
      </div>

      <div className="card-panel p-4 flex flex-wrap gap-3">
        <select
          aria-label="Filter alert status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value as AlertStatus | '');
            setPage(1);
          }}
          className="rounded-lg border border-line bg-elevated px-3 py-2 text-xs text-ink"
        >
          <option value="">All statuses</option>
          <option value="unread">Unread</option>
          <option value="read">Read</option>
          <option value="dismissed">Dismissed</option>
          <option value="escalated">Escalated</option>
        </select>
        <select
          aria-label="Filter alert risk"
          value={riskFilter}
          onChange={(e) => {
            setRiskFilter(e.target.value as RiskCategory | '');
            setPage(1);
          }}
          className="rounded-lg border border-line bg-elevated px-3 py-2 text-xs text-ink"
        >
          <option value="">All severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
      </div>

      {query.isError ? (
        <ErrorState message={extractApiError(query.error)} onRetry={() => void query.refetch()} />
      ) : query.isLoading ? (
        <div className="card-panel p-5">
          <LoadingSkeleton rows={5} />
        </div>
      ) : !query.data || query.data.items.length === 0 ? (
        <div className="card-panel p-5">
          <EmptyState
            title="No alerts match these filters"
            description="Alerts are generated strictly from validated backend detection events meeting your threshold preferences."
          />
        </div>
      ) : (
        <div className="card-panel divide-y divide-line">
          {query.data.items.map((a) => (
            <div
              key={a.id}
              className={`p-4 flex flex-wrap items-start justify-between gap-4 ${
                a.status === 'unread' ? 'bg-sky-500/[0.03]' : ''
              }`}
            >
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <RiskBadge category={a.risk_category} />
                  <span className="text-xs font-semibold text-ink">{a.title}</span>
                  <span className="text-[10px] uppercase tracking-wider rounded border border-line px-1.5 py-0.5 text-muted">
                    {a.status}
                  </span>
                </div>
                <p className="text-xs text-muted">{a.message}</p>
                <p className="text-[11px] text-muted">
                  Evidence: <strong className="text-ink">{a.evidence_level.replace(/_/g, ' ')}</strong> ·{' '}
                  {new Date(a.created_at).toLocaleString()}
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {a.status === 'unread' && (
                  <button
                    onClick={() => statusMut.mutate({ id: a.id, status: 'read' })}
                    className="inline-flex items-center gap-1 rounded-lg border border-line bg-elevated px-2.5 py-1.5 text-[11px] text-ink hover:border-accent"
                  >
                    <Check className="h-3.5 w-3.5" /> Mark read
                  </button>
                )}
                {a.status !== 'dismissed' && (
                  <button
                    onClick={() => statusMut.mutate({ id: a.id, status: 'dismissed' })}
                    className="inline-flex items-center gap-1 rounded-lg border border-line bg-elevated px-2.5 py-1.5 text-[11px] text-muted hover:text-red-400 hover:border-red-500/40"
                  >
                    <XCircle className="h-3.5 w-3.5" /> Dismiss
                  </button>
                )}
              </div>
            </div>
          ))}
          <div className="flex items-center justify-between px-4 py-3 text-xs text-muted">
            <span>
              Page {page} of {totalPages} · {query.data.total} alert(s)
            </span>
            <div className="flex items-center gap-2">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="rounded-lg border border-line p-1.5 disabled:opacity-40"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-lg border border-line p-1.5 disabled:opacity-40"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
