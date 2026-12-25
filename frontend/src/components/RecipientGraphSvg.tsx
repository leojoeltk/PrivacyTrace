import React, { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import type { RecipientGraphEdge } from '../types/api';

const WIDTH = 960;
const PAD_Y = 46;

export const RecipientGraphSvg: React.FC<{ edges: RecipientGraphEdge[] }> = ({ edges }) => {
  const navigate = useNavigate();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const layout = useMemo(() => {
    const sites = Array.from(new Set(edges.map((e) => e.site_domain)));
    const destMap = new Map<string, { isTracker: boolean; org: string | null; orgId: string | null }>();
    const orgMap = new Map<string, { id: string | null; name: string }>();

    for (const e of edges) {
      const prev = destMap.get(e.destination_domain);
      destMap.set(e.destination_domain, {
        isTracker: Boolean(prev?.isTracker || e.is_known_tracker),
        org: e.organisation,
        orgId: e.organisation_id,
      });
      if (e.organisation) {
        orgMap.set(e.organisation, { id: e.organisation_id, name: e.organisation });
      }
    }

    const dests = Array.from(destMap.entries());
    const orgs = Array.from(orgMap.values());
    const maxN = Math.max(sites.length, dests.length, orgs.length, 1);
    const height = Math.max(360, maxN * 42 + PAD_Y * 2);

    const posY = (i: number, n: number) =>
      n === 1 ? height / 2 : PAD_Y + (i * (height - PAD_Y * 2)) / (n - 1);

    const siteY = new Map(sites.map((s, i) => [s, posY(i, sites.length)]));
    const destY = new Map(dests.map(([d], i) => [d, posY(i, dests.length)]));
    const orgY = new Map(orgs.map((o, i) => [o.name, posY(i, orgs.length)]));

    return { sites, dests, orgs, siteY, destY, orgY, height };
  }, [edges]);

  const xSite = 175;
  const xDest = WIDTH / 2;
  const xOrg = WIDTH - 195;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
        <div className="flex flex-wrap items-center gap-4">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-sky-400" /> First-Party Site
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-400" /> Known Tracker Domain
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-slate-400" /> Other 3P Domain
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" /> Verified Organisation
          </span>
        </div>
        {selectedId && (
          <button onClick={() => setSelectedId(null)} className="text-accent hover:underline">
            Clear highlight
          </button>
        )}
      </div>

      <div className="overflow-x-auto rounded-xl border border-line bg-elevated/40 p-2">
        <svg viewBox={`0 0 ${WIDTH} ${layout.height}`} className="w-full min-w-[780px] h-auto">
          {/* Column headers */}
          <text x={xSite} y={22} textAnchor="end" className="fill-current text-[10px] font-semibold uppercase text-muted">
            Website
          </text>
          <text x={xDest} y={22} textAnchor="middle" className="fill-current text-[10px] font-semibold uppercase text-muted">
            Third-Party Domain
          </text>
          <text x={xOrg} y={22} textAnchor="start" className="fill-current text-[10px] font-semibold uppercase text-muted">
            Identified Organisation
          </text>

          {/* Site -> Domain edges */}
          {edges.map((e, i) => {
            const active =
              !selectedId ||
              selectedId === `s:${e.site_domain}` ||
              selectedId === `d:${e.destination_domain}` ||
              (e.organisation && selectedId === `o:${e.organisation}`);
            const y1 = layout.siteY.get(e.site_domain) ?? 100;
            const y2 = layout.destY.get(e.destination_domain) ?? 100;
            const stroke =
              e.evidence_level === 'confirmed_pii_transmission'
                ? '#ef4444'
                : e.is_known_tracker
                ? '#f59e0b'
                : '#64748b';
            return (
              <path
                key={`sd-${i}`}
                d={`M ${xSite + 8} ${y1} C ${xSite + 120} ${y1}, ${xDest - 120} ${y2}, ${xDest - 8} ${y2}`}
                fill="none"
                stroke={stroke}
                strokeOpacity={active ? 0.55 : 0.08}
                strokeWidth={Math.min(4.5, 1 + Math.log2(e.total_requests + 1))}
              >
                <title>{`${e.site_domain} → ${e.destination_domain} (${e.total_requests} reqs)`}</title>
              </path>
            );
          })}

          {/* Domain -> Organisation edges (only where verified/inferred exists) */}
          {layout.dests.map(([d, meta]) => {
            if (!meta.org) return null;
            const active =
              !selectedId || selectedId === `d:${d}` || selectedId === `o:${meta.org}`;
            const y1 = layout.destY.get(d) ?? 100;
            const y2 = layout.orgY.get(meta.org) ?? 100;
            return (
              <path
                key={`do-${d}`}
                d={`M ${xDest + 8} ${y1} C ${xDest + 120} ${y1}, ${xOrg - 120} ${y2}, ${xOrg - 8} ${y2}`}
                fill="none"
                stroke="#10b981"
                strokeOpacity={active ? 0.5 : 0.08}
                strokeWidth={1.6}
              >
                <title>{`${d} → ${meta.org}`}</title>
              </path>
            );
          })}

          {/* Website nodes */}
          {layout.sites.map((s) => (
            <g
              key={`s-${s}`}
              className="cursor-pointer"
              onClick={() => setSelectedId(selectedId === `s:${s}` ? null : `s:${s}`)}
            >
              <circle cx={xSite} cy={layout.siteY.get(s)} r={6.5} fill="#38bdf8" />
              <text
                x={xSite - 12}
                y={(layout.siteY.get(s) ?? 0) + 4}
                textAnchor="end"
                className="fill-current text-[11px] font-medium text-ink"
              >
                {s.length > 22 ? `${s.slice(0, 20)}…` : s}
              </text>
            </g>
          ))}

          {/* Third-Party Domain nodes (double-click or click opens investigation) */}
          {layout.dests.map(([d, meta]) => (
            <g
              key={`d-${d}`}
              className="cursor-pointer"
              onClick={() => setSelectedId(selectedId === `d:${d}` ? null : `d:${d}`)}
              onDoubleClick={() => navigate(`/recipients/domains/${encodeURIComponent(d)}`)}
            >
              <circle
                cx={xDest}
                cy={layout.destY.get(d)}
                r={6.5}
                fill={meta.isTracker ? '#f59e0b' : '#94a3b8'}
              />
              <text
                x={xDest}
                y={(layout.destY.get(d) ?? 0) - 10}
                textAnchor="middle"
                className="fill-current text-[10px] font-mono text-ink"
              >
                {d.length > 26 ? `${d.slice(0, 24)}…` : d}
              </text>
            </g>
          ))}

          {/* Organisation nodes */}
          {layout.orgs.map((o) => (
            <g
              key={`o-${o.name}`}
              className="cursor-pointer"
              onClick={() => {
                if (o.id) navigate(`/recipients/organisations/${o.id}`);
                else setSelectedId(selectedId === `o:${o.name}` ? null : `o:${o.name}`);
              }}
            >
              <circle cx={xOrg} cy={layout.orgY.get(o.name)} r={7} fill="#10b981" />
              <text
                x={xOrg + 12}
                y={(layout.orgY.get(o.name) ?? 0) + 4}
                textAnchor="start"
                className="fill-current text-[11px] font-medium text-ink"
              >
                {o.name.length > 24 ? `${o.name.slice(0, 22)}…` : o.name}
              </text>
            </g>
          ))}
        </svg>
      </div>
      <p className="text-[11px] text-muted">
        Click any node to highlight connections · Double-click a domain node to open its Investigation Dossier · Click an organisation node to view ownership details.
      </p>
    </div>
  );
};
