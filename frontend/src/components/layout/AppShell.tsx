import React, { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  BarChart3,
  Bell,
  GitBranch,
  Globe,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Network,
  Radar,
  Scale,
  Settings,
  Shield,
  Sun,
  X,
} from 'lucide-react';
import { telemetryApi } from '../../api/endpoints';
import { useAuth } from '../../contexts/AuthContext';
import { useTheme } from '../../contexts/ThemeContext';
import { useAlertSocket } from '../../hooks/useAlertSocket';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/websites', label: 'Websites', icon: Globe },
  { to: '/recipients', label: 'Third-Party Recipients', icon: Network },
  { to: '/privacy-rights', label: 'Privacy Rights Centre', icon: Scale },
  { to: '/trackers', label: 'Tracker Intel', icon: Radar },
  { to: '/data-flows', label: 'Data Flows', icon: GitBranch },
  { to: '/analytics', label: 'Risk Analytics', icon: BarChart3 },
  { to: '/alerts', label: 'Alert Centre', icon: Bell },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export const AppShell: React.FC = () => {
  const { user, logout, isAuthenticated } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const [drawerOpen, setDrawerOpen] = useState(false);

  const wsStatus = useAlertSocket(isAuthenticated);
  const { data: summary } = useQuery({
    queryKey: ['summary'],
    queryFn: ({ signal }) => telemetryApi.summary(signal),
    refetchInterval: 60_000,
  });

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const unread = summary?.unread_alerts ?? 0;

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between px-5 py-4 border-b border-line">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400 border border-sky-500/30">
            <Shield className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-wider text-ink">PRIVACYTRACE</div>
            <div className="text-[10px] text-muted uppercase tracking-widest">Privacy Platform</div>
          </div>
        </div>
        <button
          className="lg:hidden text-muted hover:text-ink"
          onClick={() => setDrawerOpen(false)}
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={() => setDrawerOpen(false)}
            className={({ isActive }) =>
              `flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-sky-500/10 text-accent border border-sky-500/25'
                  : 'text-muted hover:bg-elevated hover:text-ink border border-transparent'
              }`
            }
          >
            <span className="flex items-center gap-2.5">
              <Icon className="h-4 w-4" />
              {label}
            </span>
            {label === 'Alert Centre' && unread > 0 && (
              <span className="rounded-full bg-red-500/20 px-2 py-0.5 text-[10px] font-bold text-red-400 tabular-nums">
                {unread}
              </span>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-line p-4 space-y-3">
        <div className="flex items-center justify-between text-[11px] text-muted">
          <span className="flex items-center gap-1.5">
            <Activity
              className={`h-3.5 w-3.5 ${
                wsStatus === 'connected' ? 'text-emerald-400' : 'text-amber-400'
              }`}
            />
            {wsStatus === 'connected' ? 'Live alerts connected' : 'Alerts reconnecting'}
          </span>
        </div>
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="text-xs font-medium text-ink truncate">
              {user?.full_name || 'Account'}
            </p>
            <p className="text-[11px] text-muted truncate">{user?.email}</p>
          </div>
          <button
            onClick={handleLogout}
            className="rounded-lg p-2 text-muted hover:bg-elevated hover:text-red-400 transition-colors"
            title="Log out"
            aria-label="Log out"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex h-screen overflow-hidden bg-canvas text-ink">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 border-r border-line bg-surface">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-black/60"
            onClick={() => setDrawerOpen(false)}
          />
          <aside className="relative z-10 w-64 max-w-[80vw] bg-surface border-r border-line">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0 overflow-hidden">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-line bg-surface px-4 lg:px-6">
          <div className="flex items-center gap-3">
            <button
              className="lg:hidden rounded-lg p-1.5 text-muted hover:bg-elevated hover:text-ink"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-xs text-muted hidden sm:inline">
              Privacy-preserving monitoring · real PostgreSQL telemetry
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={toggleTheme}
              className="rounded-lg border border-line bg-elevated/60 p-2 text-muted hover:text-ink transition-colors"
              aria-label="Toggle theme"
              title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <NavLink
              to="/alerts"
              className="relative rounded-lg border border-line bg-elevated/60 p-2 text-muted hover:text-ink transition-colors"
              aria-label="Alert Centre"
            >
              <Bell className="h-4 w-4" />
              {unread > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white tabular-nums">
                  {unread > 99 ? '99+' : unread}
                </span>
              )}
            </NavLink>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 lg:p-6">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
};
