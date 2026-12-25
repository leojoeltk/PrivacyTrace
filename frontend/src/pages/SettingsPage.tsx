import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Copy, Laptop, Plus, ShieldOff, Trash2 } from 'lucide-react';
import { extractApiError } from '../api/client';
import { authApi, devicesApi, intelligenceApi } from '../api/endpoints';
import { useAuth } from '../contexts/AuthContext';
import { useTheme } from '../contexts/ThemeContext';
import { ExtensionLinkBanner } from '../components/ExtensionLinkBanner';
import { LoadingSkeleton } from '../components/ui/StateViews';

export const SettingsPage: React.FC = () => {
  const { user, refreshProfile, logout } = useAuth();
  const { theme, setTheme } = useTheme();
  const queryClient = useQueryClient();

  const [notifEnabled, setNotifEnabled] = useState(
    user?.alert_preferences?.notifications_enabled ?? true
  );
  const [threshold, setThreshold] = useState<'low' | 'medium' | 'high'>(
    user?.alert_preferences?.alert_threshold ?? 'medium'
  );
  const [cooldown, setCooldown] = useState(user?.alert_preferences?.cooldown_seconds ?? 300);
  const [retentionDays, setRetentionDays] = useState(user?.retention_days ?? 90);
  const [prefSavedMsg, setPrefSavedMsg] = useState<string | null>(null);

  const [deviceName, setDeviceName] = useState('Chrome Windows 11');
  const [newlyIssuedToken, setNewlyIssuedToken] = useState<string | null>(null);

  const devicesQ = useQuery({
    queryKey: ['devices'],
    queryFn: ({ signal }) => devicesApi.list(signal),
  });

  const weightsQ = useQuery({
    queryKey: ['riskWeights'],
    queryFn: ({ signal }) => intelligenceApi.getRiskWeights(signal),
  });

  const [weights, setWeights] = useState<Record<string, number>>({});
  useEffect(() => {
    if (weightsQ.data?.weights) setWeights(weightsQ.data.weights);
  }, [weightsQ.data]);

  const prefMut = useMutation({
    mutationFn: () =>
      authApi.updatePreferences({
        alert_preferences: {
          notifications_enabled: notifEnabled,
          alert_threshold: threshold,
          cooldown_seconds: cooldown,
          muted_categories: user?.alert_preferences?.muted_categories ?? [],
        },
        retention_days: retentionDays,
      }),
    onSuccess: async () => {
      await refreshProfile();
      setPrefSavedMsg('Preferences saved to PostgreSQL.');
      setTimeout(() => setPrefSavedMsg(null), 3000);
    },
  });

  const registerDeviceMut = useMutation({
    mutationFn: () =>
      devicesApi.register({
        device_name: deviceName.trim(),
        browser_family: 'chrome',
        extension_version: '0.2.0',
      }),
    onSuccess: (data) => {
      setNewlyIssuedToken(data.device_token);
      void queryClient.invalidateQueries({ queryKey: ['devices'] });
    },
  });

  const revokeDeviceMut = useMutation({
    mutationFn: (id: string) => devicesApi.revoke(id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['devices'] }),
  });

  const weightsMut = useMutation({
    mutationFn: () => intelligenceApi.saveRiskWeights(weights),
  });

  const deleteAccountMut = useMutation({
    mutationFn: () => authApi.deleteAccount(),
    onSuccess: () => void logout(),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-ink">Settings &amp; Device Pairing</h1>
        <p className="text-xs text-muted mt-0.5">
          Manage notifications, data retention, Chrome extension tokens, risk weights, and theme
        </p>
      </div>

      {/* Theme & Notification Preferences */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="card-panel p-5 space-y-4">
          <h2 className="text-sm font-semibold text-ink">Notification &amp; Retention Preferences</h2>
          <label className="flex items-center justify-between text-xs">
            <span className="text-muted">Enable privacy alerts</span>
            <input
              type="checkbox"
              checked={notifEnabled}
              onChange={(e) => setNotifEnabled(e.target.checked)}
              className="accent-sky-400"
            />
          </label>
          <div className="flex items-center justify-between text-xs gap-3">
            <label htmlFor="pref-threshold" className="text-muted">
              Minimum alert threshold
            </label>
            <select
              id="pref-threshold"
              value={threshold}
              onChange={(e) => setThreshold(e.target.value as 'low' | 'medium' | 'high')}
              className="rounded-lg border border-line bg-elevated px-3 py-1.5 text-ink"
            >
              <option value="low">Low &amp; above</option>
              <option value="medium">Medium &amp; above</option>
              <option value="high">High &amp; critical only</option>
            </select>
          </div>
          <div className="flex items-center justify-between text-xs gap-3">
            <label htmlFor="pref-cooldown" className="text-muted">
              Alert cooldown (seconds)
            </label>
            <input
              id="pref-cooldown"
              type="number"
              min={30}
              max={3600}
              value={cooldown}
              onChange={(e) => setCooldown(Number(e.target.value))}
              className="w-24 rounded-lg border border-line bg-elevated px-2.5 py-1.5 text-right text-ink tabular-nums"
            />
          </div>
          <div className="flex items-center justify-between text-xs gap-3">
            <label htmlFor="pref-retention" className="text-muted">
              Raw event retention (days)
            </label>
            <input
              id="pref-retention"
              type="number"
              min={7}
              max={730}
              value={retentionDays}
              onChange={(e) => setRetentionDays(Number(e.target.value))}
              className="w-24 rounded-lg border border-line bg-elevated px-2.5 py-1.5 text-right text-ink tabular-nums"
            />
          </div>
          <div className="flex items-center justify-between pt-2">
            <button
              onClick={() => prefMut.mutate()}
              disabled={prefMut.isPending}
              className="rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
            >
              {prefMut.isPending ? 'Saving…' : 'Save Preferences'}
            </button>
            {prefSavedMsg && <span className="text-xs text-emerald-400">{prefSavedMsg}</span>}
            {prefMut.isError && (
              <span className="text-xs text-red-400">{extractApiError(prefMut.error)}</span>
            )}
          </div>
        </div>

        {/* Appearance & Risk Weights */}
        <div className="card-panel p-5 space-y-4">
          <h2 className="text-sm font-semibold text-ink">Appearance</h2>
          <div className="flex gap-2">
            <button
              onClick={() => setTheme('dark')}
              className={`flex-1 rounded-lg border px-3 py-2 text-xs font-medium ${
                theme === 'dark'
                  ? 'border-accent bg-sky-500/10 text-accent'
                  : 'border-line bg-elevated text-muted'
              }`}
            >
              Dark (Default)
            </button>
            <button
              onClick={() => setTheme('light')}
              className={`flex-1 rounded-lg border px-3 py-2 text-xs font-medium ${
                theme === 'light'
                  ? 'border-accent bg-sky-500/10 text-accent'
                  : 'border-line bg-elevated text-muted'
              }`}
            >
              Light
            </button>
          </div>

          <h2 className="text-sm font-semibold text-ink pt-2">Risk Scoring Weights (0.0 – 2.5)</h2>
          <div className="grid grid-cols-2 gap-3 text-xs">
            {Object.entries(weights).map(([k, v]) => (
              <label key={k} className="space-y-1">
                <span className="text-muted capitalize">{k.replace(/_/g, ' ')}</span>
                <input
                  type="number"
                  step={0.1}
                  min={0}
                  max={2.5}
                  value={v}
                  onChange={(e) =>
                    setWeights((prev) => ({ ...prev, [k]: Number(e.target.value) }))
                  }
                  className="w-full rounded-lg border border-line bg-elevated px-2.5 py-1.5 text-ink tabular-nums"
                />
              </label>
            ))}
          </div>
          <div className="flex items-center justify-between">
            <button
              onClick={() => weightsMut.mutate()}
              disabled={weightsMut.isPending}
              className="rounded-lg border border-line bg-elevated px-3.5 py-1.5 text-xs font-medium text-ink hover:border-accent"
            >
              Update Weights
            </button>
            {weightsMut.isSuccess && (
              <span className="text-xs text-emerald-400">Weights saved.</span>
            )}
          </div>
        </div>
      </div>

      {/* Browser Devices (Chrome Extension Pairing) */}
      <ExtensionLinkBanner />

      <div className="card-panel p-5 space-y-4">
        <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
          <Laptop className="h-4 w-4 text-accent" /> Paired Chrome Extensions
        </h2>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (deviceName.trim().length >= 2) registerDeviceMut.mutate();
          }}
          className="flex flex-wrap gap-2"
        >
          <input
            type="text"
            value={deviceName}
            onChange={(e) => setDeviceName(e.target.value)}
            placeholder="Device label (e.g. Chrome Laptop)"
            className="flex-1 min-w-[200px] rounded-lg border border-line bg-elevated px-3 py-2 text-xs text-ink"
          />
          <button
            type="submit"
            disabled={registerDeviceMut.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
          >
            <Plus className="h-3.5 w-3.5" /> Generate Device Token
          </button>
        </form>

        {newlyIssuedToken && (
          <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs space-y-1.5">
            <p className="font-semibold text-amber-400">
              One-time device token — copy into the Chrome extension popup now (never shown again):
            </p>
            <div className="flex items-center gap-2">
              <code className="flex-1 rounded bg-surface border border-line px-2 py-1 font-mono text-[11px] text-ink break-all">
                {newlyIssuedToken}
              </code>
              <button
                onClick={() => void navigator.clipboard.writeText(newlyIssuedToken)}
                className="rounded border border-line bg-elevated p-1.5 text-ink hover:border-accent"
                aria-label="Copy device token"
              >
                <Copy className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}

        {devicesQ.isLoading ? (
          <LoadingSkeleton rows={2} />
        ) : !devicesQ.data || devicesQ.data.length === 0 ? (
          <p className="text-xs text-muted">No browser devices registered yet.</p>
        ) : (
          <div className="divide-y divide-line">
            {devicesQ.data.map((d) => (
              <div key={d.id} className="py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
                <div>
                  <div className="font-medium text-ink">
                    {d.device_name}{' '}
                    <span className="text-muted">({d.browser_family} · v{d.extension_version})</span>
                  </div>
                  <div className="text-[11px] text-muted">
                    {d.is_revoked ? (
                      <span className="text-red-400">Revoked</span>
                    ) : (
                      <span className="text-emerald-400">Active</span>
                    )}{' '}
                    · Last seen:{' '}
                    {d.last_seen_at ? new Date(d.last_seen_at).toLocaleString() : 'Never'}
                  </div>
                </div>
                {!d.is_revoked && (
                  <button
                    onClick={() => revokeDeviceMut.mutate(d.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-line bg-elevated px-2.5 py-1.5 text-[11px] text-red-400 hover:border-red-500/40"
                  >
                    <ShieldOff className="h-3.5 w-3.5" /> Revoke
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Danger Zone */}
      <div className="card-panel border-red-500/30 p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-sm font-semibold text-red-400">Delete Account &amp; All Data</h2>
          <p className="text-xs text-muted mt-0.5">
            Permanently cascades deletion of your visits, requests, detections, cookies, and alerts.
          </p>
        </div>
        <button
          onClick={() => {
            if (window.confirm('Permanently delete your account and all stored privacy records?')) {
              deleteAccountMut.mutate();
            }
          }}
          className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 bg-red-500/10 px-3.5 py-2 text-xs font-semibold text-red-400 hover:bg-red-500/20"
        >
          <Trash2 className="h-3.5 w-3.5" /> Delete My Data
        </button>
      </div>
    </div>
  );
};
