import React from 'react';
import type { RiskCategory } from '../../types/api';

const STYLES: Record<RiskCategory, string> = {
  low: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/30',
  medium: 'bg-amber-500/10 text-amber-500 border-amber-500/30',
  high: 'bg-orange-500/10 text-orange-500 border-orange-500/30',
  critical: 'bg-red-500/10 text-red-500 border-red-500/30',
};

export const RiskBadge: React.FC<{
  category?: RiskCategory | null;
  score?: number | null;
  className?: string;
}> = ({ category, score, className = '' }) => {
  const cat = category ?? 'low';
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide tabular-nums ${STYLES[cat]} ${className}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {cat}
      {typeof score === 'number' ? ` · ${score}` : ''}
    </span>
  );
};
