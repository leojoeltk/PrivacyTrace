import React, { useMemo, useState } from 'react';
import type { DataFlowItem } from '../types/api';

interface DataFlowGraphProps {
  flows: DataFlowItem[];
}

interface NodeItem {
  id: string;
  label: string;
  x: number;
  y: number;
  type: 'first_party' | 'tracker' | 'third_party';
  category?: string;
}

const WIDTH = 820;
const PADDING_Y = 48;

export const DataFlowGraph: React.FC<DataFlowGraphProps> = ({ flows }) => {
  const [selectedNode, setSelectedNode] = useState<string | null>(null);

  const { sites, destinations, edges, height } = useMemo(() => {
    const siteSet = new Set<string>();
    const destMap = new Map<string, { isTracker: boolean; category: string }>();

    const trimmed = flows.slice(0, 35);
    for (const f of trimmed) {
      siteSet.add(f.site_domain);
      const isTrk =
        f.evidence_level === 'tracking_detected' ||
        f.evidence_level === 'potential_pii_transmission' ||
        f.evidence_level === 'confirmed_pii_transmission';
      const existing = destMap.get(f.destination_domain);
      destMap.set(f.destination_domain, {
        isTracker: Boolean(existing?.isTracker || isTrk),
        category: f.classification,
      });
    }

    const siteArr = Array.from(siteSet);
    const destArr = Array.from(destMap.entries());
    const maxCount = Math.max(siteArr.length, destArr.length, 1);
    const h = Math.max(320, maxCount * 42 + PADDING_Y * 2);

    const buildY = (idx: number, total: number) =>
      total === 1 ? h / 2 : PADDING_Y + (idx * (h - PADDING_Y * 2)) / (total - 1);

    const siteNodes: NodeItem[] = siteArr.map((s, idx) => ({
      id: `fp:${s}`,
      label: s,
      x: 150,
      y: buildY(idx, siteArr.length),
      type: 'first_party',
    }));

    const destNodes: NodeItem[] = destArr.map(([d, meta], idx) => ({
      id: `tp:${d}`,
      label: d,
      x: WIDTH - 190,
      y: buildY(idx, destArr.length),
      type: meta.isTracker ? 'tracker' : 'third_party',
      category: meta.category,
    }));

    const siteY = new Map(siteNodes.map((n) => [n.label, n.y]));
    const destY = new Map(destNodes.map((n) => [n.label, n.y]));

    const computedEdges = trimmed.map((f) => ({
      id: f.id,
      fromId: `fp:${f.site_domain}`,
      toId: `tp:${f.destination_domain}`,
      x1: 158,
      y1: siteY.get(f.site_domain) ?? h / 2,
      x2: WIDTH - 198,
      y2: destY.get(f.destination_domain) ?? h / 2,
      count: f.request_count,
      evidence: f.evidence_level,
      isTracker:
        f.evidence_level === 'tracking_detected' ||
        f.evidence_level === 'potential_pii_transmission' ||
        f.evidence_level === 'confirmed_pii_transmission',
    }));

    return { sites: siteNodes, destinations: destNodes, edges: computedEdges, height: h };
  }, [flows]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
        <div className="flex items-center gap-4">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-sky-400" /> First-Party Site
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-400" /> Known Tracker / Flagged
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-slate-400" /> Other Third-Party
          </span>
        </div>
        {selectedNode && (
          <button
            onClick={() => setSelectedNode(null)}
            className="text-accent hover:underline"
          >
            Clear filter
          </button>
        )}
      </div>

      <div className="overflow-x-auto rounded-xl border border-line bg-elevated/40 p-2">
        <svg viewBox={`0 0 ${WIDTH} ${height}`} className="w-full min-w-[640px] h-auto">
          {edges.map((e) => {
            const active = !selectedNode || e.fromId === selectedNode || e.toId === selectedNode;
            const cx1 = e.x1 + 140;
            const cx2 = e.x2 - 140;
            const stroke =
              e.evidence === 'confirmed_pii_transmission'
                ? '#ef4444'
                : e.isTracker
                ? '#f59e0b'
                : '#64748b';
            return (
              <path
                key={e.id}
                d={`M ${e.x1} ${e.y1} C ${cx1} ${e.y1}, ${cx2} ${e.y2}, ${e.x2} ${e.y2}`}
                fill="none"
                stroke={stroke}
                strokeOpacity={active ? 0.55 : 0.08}
                strokeWidth={Math.min(4.5, 1 + Math.log2(e.count + 1))}
              >
                <title>
                  {`${e.fromId.slice(3)} → ${e.toId.slice(3)} | ${e.count} obs | ${e.evidence}`}
                </title>
              </path>
            );
          })}

          {sites.map((n) => {
            const isDim = selectedNode && selectedNode !== n.id;
            return (
              <g
                key={n.id}
                className="cursor-pointer"
                opacity={isDim ? 0.35 : 1}
                onClick={() => setSelectedNode(selectedNode === n.id ? null : n.id)}
              >
                <circle cx={n.x} cy={n.y} r={7} fill="#38bdf8" />
                <text
                  x={n.x - 12}
                  y={n.y + 4}
                  textAnchor="end"
                  className="fill-current text-[11px] font-medium text-ink"
                >
                  {n.label.length > 22 ? `${n.label.slice(0, 20)}…` : n.label}
                </text>
              </g>
            );
          })}

          {destinations.map((n) => {
            const isDim = selectedNode && selectedNode !== n.id;
            const fill = n.type === 'tracker' ? '#f59e0b' : '#94a3b8';
            return (
              <g
                key={n.id}
                className="cursor-pointer"
                opacity={isDim ? 0.35 : 1}
                onClick={() => setSelectedNode(selectedNode === n.id ? null : n.id)}
              >
                <circle cx={n.x} cy={n.y} r={7} fill={fill} />
                <text
                  x={n.x + 12}
                  y={n.y + 4}
                  textAnchor="start"
                  className="fill-current text-[11px] font-medium text-ink"
                >
                  {n.label.length > 28 ? `${n.label.slice(0, 26)}…` : n.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      <p className="text-[11px] text-muted">
        Connections indicate observed network metadata flows only — a third-party connection alone does not prove personal data was transmitted.
      </p>
    </div>
  );
};
