import React from 'react';
import { AlertTriangle, Inbox } from 'lucide-react';

export const LoadingSkeleton: React.FC<{ rows?: number }> = ({ rows = 4 }) => (
  <div className="space-y-2.5 animate-pulse" role="status" aria-label="Loading data">
    {Array.from({ length: rows }).map((_, i) => (
      <div key={i} className="h-10 rounded-lg bg-elevated" />
    ))}
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="flex flex-col items-center justify-center py-12 px-4 text-center">
    <div className="rounded-xl bg-elevated p-3 text-muted mb-3">
      <Inbox className="h-5 w-5" />
    </div>
    <h3 className="text-sm font-semibold text-ink">{title}</h3>
    <p className="mt-1 text-xs text-muted max-w-md">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const ErrorState: React.FC<{
  message: string;
  onRetry?: () => void;
}> = ({ message, onRetry }) => (
  <div className="card-panel border-red-500/30 bg-red-500/5 p-5 flex items-start gap-3">
    <AlertTriangle className="h-5 w-5 text-red-400 shrink-0 mt-0.5" />
    <div className="min-w-0 flex-1">
      <h3 className="text-sm font-semibold text-red-400">Unable to load data</h3>
      <p className="mt-1 text-xs text-muted break-words">{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-3 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:border-accent transition-colors"
        >
          Retry
        </button>
      )}
    </div>
  </div>
);
