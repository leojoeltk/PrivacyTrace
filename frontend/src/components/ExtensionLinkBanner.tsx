import React from 'react';
import { AlertCircle, CheckCircle2, Link2, RefreshCw } from 'lucide-react';
import { useExtensionBridge } from '../hooks/useExtensionBridge';

export const ExtensionLinkBanner: React.FC = () => {
  const ext = useExtensionBridge();

  if (ext.detected && ext.backendSyncEnabled) {
    if (ext.syncStatus?.state === 'error' || ext.error) {
      return (
        <div className="card-panel border-red-500/35 bg-red-500/[0.06] px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2 text-red-400">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>
              <strong>Extension Sync Issue:</strong> {ext.error ?? ext.syncStatus?.lastError ?? 'Unknown error'}
              {ext.syncStatus && ext.syncStatus.pendingCount > 0
                ? ` · ${ext.syncStatus.pendingCount} event(s) queued`
                : ''}
            </span>
          </div>
          <button
            onClick={ext.triggerSyncNow}
            disabled={ext.syncing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 bg-surface px-2.5 py-1 text-[11px] font-medium text-ink hover:border-red-400 disabled:opacity-50"
          >
            <RefreshCw className={`h-3 w-3 ${ext.syncing ? 'animate-spin' : ''}`} />
            Retry Sync
          </button>
        </div>
      );
    }

    if (ext.syncStatus?.state === 'syncing' || ext.syncing) {
      return (
        <div className="card-panel border-sky-500/30 bg-sky-500/[0.05] px-4 py-2.5 flex items-center gap-2 text-xs text-accent">
          <RefreshCw className="h-4 w-4 animate-spin shrink-0" />
          <span>
            Syncing Chrome extension data to PostgreSQL…
            {ext.syncStatus && ext.syncStatus.pendingCount > 0
              ? ` (${ext.syncStatus.pendingCount} event(s) remaining)`
              : ''}
          </span>
        </div>
      );
    }

    const when = ext.syncStatus?.lastSyncAt
      ? new Date(ext.syncStatus.lastSyncAt).toLocaleTimeString()
      : 'ready';
    return (
      <div className="card-panel border-emerald-500/25 bg-emerald-500/[0.04] px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex items-center gap-2 text-emerald-400">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>
            <strong>Chrome Extension Linked</strong> · {ext.syncStatus?.totalSyncedEvents ?? 0} event(s) synced · Last sync: {when}
            {ext.syncStatus && ext.syncStatus.pendingCount > 0
              ? ` · ${ext.syncStatus.pendingCount} pending`
              : ''}
          </span>
        </div>
        <button
          onClick={ext.triggerSyncNow}
          disabled={ext.syncing}
          className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-2.5 py-1 text-[11px] font-medium text-ink hover:border-accent disabled:opacity-50"
        >
          <RefreshCw className={`h-3 w-3 ${ext.syncing ? 'animate-spin' : ''}`} />
          Sync Now
        </button>
      </div>
    );
  }

  if (ext.detected) {
    return (
      <div className="card-panel border-sky-500/35 bg-sky-500/[0.06] p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-0.5">
          <h3 className="text-sm font-semibold text-ink flex items-center gap-2">
            <Link2 className="h-4 w-4 text-accent" />
            Chrome Extension Detected
            {ext.localSitesCount > 0 && (
              <span className="rounded-full bg-sky-500/20 px-2 py-0.5 text-[10px] font-bold text-accent">
                {ext.localSitesCount} site(s) ready to sync
              </span>
            )}
          </h3>
          <p className="text-xs text-muted">
            Pairs via a single-use 60-second code (no raw tokens in browser messages) and uploads your existing local monitoring data.
          </p>
          {(ext.error || ext.syncStatus?.state === 'error') && (
            <p className="text-xs text-red-400 flex items-center gap-1 pt-1">
              <AlertCircle className="h-3.5 w-3.5" /> {ext.error ?? ext.syncStatus?.lastError}
            </p>
          )}
        </div>
        <button
          onClick={() => void ext.linkAndSyncAutomatically()}
          disabled={ext.linking}
          className="shrink-0 inline-flex items-center gap-2 rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-60 px-4 py-2 text-xs font-semibold text-slate-950 transition-colors"
        >
          <Link2 className="h-3.5 w-3.5" />
          {ext.linking ? 'Linking & Syncing…' : 'Link Extension & Sync Data'}
        </button>
      </div>
    );
  }

  return (
    <div className="card-panel border-amber-500/30 bg-amber-500/[0.04] px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
      <div className="text-muted">
        <strong className="text-amber-400">Extension bridge not detected on this tab.</strong> Open{' '}
        <code className="rounded bg-elevated px-1 py-0.5 text-[11px] text-ink">chrome://extensions/</code>, click{' '}
        <strong className="text-ink">Reload</strong> on <strong className="text-ink">PRIVACYTRACE</strong>, then refresh this page for one-click auto-linking.
      </div>
    </div>
  );
};
