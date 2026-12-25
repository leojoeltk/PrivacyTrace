import React from 'react';
import type { LucideIcon } from 'lucide-react';

interface StatCardProps {
  label: string;
  value: string | number;
  sublabel?: string;
  icon: LucideIcon;
  tone?: 'default' | 'accent' | 'warning' | 'danger' | 'success';
  loading?: boolean;
}

const TONE_CLASS: Record<NonNullable<StatCardProps['tone']>, string> = {
  default: 'text-muted bg-elevated',
  accent: 'text-sky-400 bg-sky-500/10',
  warning: 'text-amber-400 bg-amber-500/10',
  danger: 'text-red-400 bg-red-500/10',
  success: 'text-emerald-400 bg-emerald-500/10',
};

export const StatCard: React.FC<StatCardProps> = ({
  label,
  value,
  sublabel,
  icon: Icon,
  tone = 'default',
  loading = false,
}) => (
  <div className="card-panel p-4 flex items-start justify-between gap-3">
    <div className="min-w-0">
      <p className="text-xs font-medium text-muted uppercase tracking-wider truncate">{label}</p>
      {loading ? (
        <div className="mt-2 h-7 w-16 rounded bg-elevated animate-pulse" />
      ) : (
        <p className="mt-1.5 text-2xl font-semibold text-ink tabular-nums">{value}</p>
      )}
      {sublabel && <p className="mt-1 text-xs text-muted truncate">{sublabel}</p>}
    </div>
    <div className={`shrink-0 rounded-lg p-2.5 ${TONE_CLASS[tone]}`}>
      <Icon className="h-4 w-4" />
    </div>
  </div>
);
