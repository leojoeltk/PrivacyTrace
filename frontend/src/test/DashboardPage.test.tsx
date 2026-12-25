import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { DashboardPage } from '../pages/DashboardPage';
import * as endpoints from '../api/endpoints';

vi.mock('recharts', async () => {
  const actual = await vi.importActual<typeof import('recharts')>('recharts');
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
      <div style={{ width: 400, height: 200 }}>{children}</div>
    ),
  };
});

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe('DashboardPage', () => {
  it('renders live KPI metrics returned by the backend summary API', async () => {
    vi.spyOn(endpoints.telemetryApi, 'summary').mockResolvedValue({
      total_websites_monitored: 12,
      total_visits: 28,
      total_third_party_requests: 145,
      unique_third_party_domains: 19,
      known_trackers_detected: 7,
      total_cookies_detected: 34,
      potential_exposure_events: 2,
      confirmed_exposure_events: 0,
      unread_alerts: 3,
      risk_distribution: { low: 8, medium: 3, high: 1, critical: 0 },
    });
    vi.spyOn(endpoints.telemetryApi, 'websites').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 6,
    });

    renderWithProviders(<DashboardPage />);

    expect(await screen.findByText('12')).toBeInTheDocument();
    expect(screen.getByText('145')).toBeInTheDocument();
    expect(screen.getByText('7')).toBeInTheDocument();
    expect(screen.getByText('34')).toBeInTheDocument();
    expect(screen.getByText('2 / 0')).toBeInTheDocument();
  });

  it('renders an actionable error state when backend request fails', async () => {
    vi.spyOn(endpoints.telemetryApi, 'summary').mockRejectedValue(new Error('Backend unreachable'));
    vi.spyOn(endpoints.telemetryApi, 'websites').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 6,
    });

    renderWithProviders(<DashboardPage />);
    expect(await screen.findByText(/unable to load data/i)).toBeInTheDocument();
    expect(screen.getByText(/backend unreachable/i)).toBeInTheDocument();
  });
});
