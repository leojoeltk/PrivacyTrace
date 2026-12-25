import React from 'react';
import { NavLink } from 'react-router-dom';

const TABS = [
  { to: '/recipients', label: 'Overview', end: true },
  { to: '/recipients/requests', label: 'Request Explorer', end: false },
  { to: '/recipients/organisations', label: 'Organisations', end: false },
  { to: '/recipients/evidence', label: 'Evidence Viewer', end: false },
  { to: '/recipients/graph', label: 'Relationship Map', end: false },
  { to: '/recipients/history', label: 'History', end: false },
];

export const RecipientNavTabs: React.FC = () => (
  <div className="flex flex-wrap gap-1.5 border-b border-line pb-3">
    {TABS.map((t) => (
      <NavLink
        key={t.to}
        to={t.to}
        end={t.end}
        className={({ isActive }) =>
          `rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
            isActive
              ? 'bg-sky-500/15 text-accent border border-sky-500/30'
              : 'text-muted border border-transparent hover:bg-elevated hover:text-ink'
          }`
        }
      >
        {t.label}
      </NavLink>
    ))}
  </div>
);
