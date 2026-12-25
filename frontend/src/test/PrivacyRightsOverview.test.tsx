import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { PrivacyRightsOverviewPage } from '../pages/privacyRights/PrivacyRightsOverviewPage';

vi.mock('../api/privacyRights', () => ({
  privacyRightsApi: {
    overview: vi.fn().mockResolvedValue({
      total_identified_organisations: 40,
      organisations_requiring_investigation: 5,
      requests_drafted: 2,
      requests_submitted: 3,
      requests_awaiting_response: 1,
      organisation_reported_deletions: 1,
      independently_verified_outcomes: 0,
      failed_or_rejected_requests: 1,
      pending_follow_ups: 1,
      evidence_vault_items: 2,
      status_breakdown: { submitted: 1, completed_org_reported: 1, rejected: 1 },
      is_minor_guardian_mode: true,
      jurisdiction: 'IN',
    }),
  },
}));

describe('PrivacyRightsOverviewPage', () => {
  it('renders real database KPIs, guardian warning, and honest verification policy', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <PrivacyRightsOverviewPage />
        </MemoryRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('40')).toBeInTheDocument();
    });
    expect(screen.getByText(/Guardian-Assisted Mode Active/i)).toBeInTheDocument();
    expect(screen.getByText(/Organisation reported deletion\. Independent verification is unavailable\./i)).toBeInTheDocument();
  });
});
