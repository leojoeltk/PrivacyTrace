import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { DataFlowGraph } from '../components/DataFlowGraph';
import { EvidenceBadge } from '../components/ui/EvidenceBadge';
import { RiskBadge } from '../components/ui/RiskBadge';

describe('UI Components & DataFlowGraph', () => {
  it('renders risk badges and evidence tiers cleanly', () => {
    render(
      <div>
        <RiskBadge category="critical" score={82} />
        <EvidenceBadge level="tracking_detected" />
      </div>
    );
    expect(screen.getByText(/critical · 82/i)).toBeInTheDocument();
    expect(screen.getByText(/tracking detected/i)).toBeInTheDocument();
  });

  it('renders interactive data flow graph with non-overclaiming disclaimer', () => {
    render(
      <DataFlowGraph
        flows={[
          {
            id: 'f1',
            visit_id: 'v1',
            site_domain: 'news.example.com',
            destination_domain: 'doubleclick.net',
            resource_type: 'script',
            is_third_party: true,
            request_count: 4,
            observed_param_names: [],
            evidence_level: 'tracking_detected',
            confidence_score: 0.95,
            classification: 'advertising',
            first_seen_at: new Date().toISOString(),
            last_seen_at: new Date().toISOString(),
          },
        ]}
      />
    );
    expect(screen.getByText('news.example.com')).toBeInTheDocument();
    expect(screen.getByText('doubleclick.net')).toBeInTheDocument();
    expect(
      screen.getByText(/does not prove personal data was transmitted/i)
    ).toBeInTheDocument();
  });
});
