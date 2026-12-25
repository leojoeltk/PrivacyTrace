import React from 'react';
import type { EvidenceLevel } from '../../types/api';

const LABELS: Record<EvidenceLevel, { label: string; style: string }> = {
  unverified: {
    label: 'Unverified',
    style: 'bg-slate-500/10 text-slate-400 border-slate-500/25',
  },
  data_storage_confirmed: {
    label: 'Storage Confirmed',
    style: 'bg-sky-500/10 text-sky-400 border-sky-500/25',
  },
  tracking_detected: {
    label: 'Tracking Detected',
    style: 'bg-amber-500/10 text-amber-400 border-amber-500/25',
  },
  potential_pii_transmission: {
    label: 'Potential PII',
    style: 'bg-orange-500/10 text-orange-400 border-orange-500/25',
  },
  confirmed_pii_transmission: {
    label: 'Confirmed Identifier',
    style: 'bg-red-500/10 text-red-400 border-red-500/25',
  },
  unauthorised_disclosure: {
    label: 'Unauthorised Disclosure',
    style: 'bg-rose-600/15 text-rose-400 border-rose-500/35',
  },
};

export const EvidenceBadge: React.FC<{ level: EvidenceLevel }> = ({ level }) => {
  const cfg = LABELS[level] ?? LABELS.unverified;
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium ${cfg.style}`}
    >
      {cfg.label}
    </span>
  );
};
