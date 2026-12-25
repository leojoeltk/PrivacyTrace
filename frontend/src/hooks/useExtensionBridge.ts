import { useCallback, useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { devicesApi } from '../api/endpoints';

export interface ExtensionSyncStatus {
  state: 'unpaired' | 'connected' | 'syncing' | 'error';
  pendingCount: number;
  lastSyncAt: string | null;
  lastError: string | null;
  totalSyncedEvents: number;
  pairedDeviceName: string | null;
}

export interface ExtensionBridgeState {
  detected: boolean;
  extensionVersion: string | null;
  backendSyncEnabled: boolean;
  localSitesCount: number;
  syncStatus: ExtensionSyncStatus | null;
  linking: boolean;
  syncing: boolean;
  error: string | null;
}

const DASHBOARD_SOURCE = 'privacytrace-dashboard';
const EXTENSION_SOURCE = 'privacytrace-extension';

function invalidateAllTelemetry(qc: ReturnType<typeof useQueryClient>) {
  for (const key of [
    'summary',
    'websites',
    'recipientsOverview',
    'recipientRequests',
    'recipientGraph',
    'recipientHistory',
    'recipientOrgs',
    'recipientEvidence',
    'detectedTrackers',
    'dataFlows',
    'analytics',
    'alerts',
    'devices',
  ]) {
    void qc.invalidateQueries({ queryKey: [key] });
  }
}

export function useExtensionBridge() {
  const queryClient = useQueryClient();
  const [state, setState] = useState<ExtensionBridgeState>({
    detected: false,
    extensionVersion: null,
    backendSyncEnabled: false,
    localSitesCount: 0,
    syncStatus: null,
    linking: false,
    syncing: false,
    error: null,
  });

  const pairTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const syncTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const detectedRef = useRef(false);

  const clearPairTimer = () => {
    if (pairTimerRef.current) {
      clearTimeout(pairTimerRef.current);
      pairTimerRef.current = null;
    }
  };

  const clearSyncTimer = () => {
    if (syncTimerRef.current) {
      clearTimeout(syncTimerRef.current);
      syncTimerRef.current = null;
    }
  };

  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      if (event.source !== window || event.origin !== window.location.origin) return;
      const data = event.data as Record<string, unknown> | null;
      if (!data || data.source !== EXTENSION_SOURCE) return;

      if (data.type === 'EXT_STATUS') {
        detectedRef.current = true;
        setState((prev) => ({
          ...prev,
          detected: true,
          extensionVersion: (data.extensionVersion as string) ?? prev.extensionVersion,
          backendSyncEnabled: Boolean(data.backendSyncEnabled),
          localSitesCount: Number(data.localSitesCount ?? 0),
          syncStatus: (data.syncStatus as ExtensionSyncStatus) ?? prev.syncStatus,
        }));
      } else if (data.type === 'PAIR_RESULT') {
        clearPairTimer();
        const ok = Boolean(data.ok);
        setState((prev) => ({
          ...prev,
          linking: false,
          backendSyncEnabled: ok ? true : prev.backendSyncEnabled,
          syncStatus: (data.syncStatus as ExtensionSyncStatus) ?? prev.syncStatus,
          error: ok ? null : String(data.error ?? 'Failed to link extension.'),
        }));
        if (ok) invalidateAllTelemetry(queryClient);
      } else if (data.type === 'SYNC_COMPLETE') {
        clearSyncTimer();
        const ok = Boolean(data.ok);
        setState((prev) => ({
          ...prev,
          syncing: false,
          syncStatus: (data.syncStatus as ExtensionSyncStatus) ?? prev.syncStatus,
          error: ok ? null : String(data.error ?? 'Sync failed.'),
        }));
        if (ok) invalidateAllTelemetry(queryClient);
      }
    };

    window.addEventListener('message', onMessage);
    const sendPing = () =>
      window.postMessage({ source: DASHBOARD_SOURCE, type: 'PING' }, window.location.origin);

    sendPing();
    const retry1 = setTimeout(() => {
      if (!detectedRef.current) sendPing();
    }, 350);
    const retry2 = setTimeout(() => {
      if (!detectedRef.current) sendPing();
    }, 1000);

    return () => {
      clearTimeout(retry1);
      clearTimeout(retry2);
      clearPairTimer();
      clearSyncTimer();
      window.removeEventListener('message', onMessage);
    };
  }, [queryClient]);

  /**
   * Secure pairing via short-lived (60s), single-use pairing code (`ptc_...`).
   * The plaintext device token (`ptd_...`) NEVER traverses window.postMessage.
   */
  const linkAndSyncAutomatically = useCallback(
    async (deviceName = 'Chrome Extension') => {
      setState((prev) => ({ ...prev, linking: true, error: null }));
      try {
        const res = await devicesApi.createPairingCode({
          device_name: deviceName,
          browser_family: 'chrome',
          extension_version: state.extensionVersion ?? '0.2.0',
        });
        const backendUrl =
          (import.meta.env.VITE_API_BASE_URL as string | undefined) || 'http://127.0.0.1:8000';

        clearPairTimer();
        pairTimerRef.current = setTimeout(() => {
          setState((prev) =>
            prev.linking
              ? { ...prev, linking: false, error: 'Extension did not respond to pairing request.' }
              : prev
          );
        }, 15_000);

        window.postMessage(
          {
            source: DASHBOARD_SOURCE,
            type: 'PAIR_CODE_REQUEST',
            backendUrl,
            pairingCode: res.pairing_code,
          },
          window.location.origin
        );
      } catch (err) {
        setState((prev) => ({
          ...prev,
          linking: false,
          error: err instanceof Error ? err.message : 'Unable to start pairing.',
        }));
      }
    },
    [state.extensionVersion]
  );

  const triggerSyncNow = useCallback(() => {
    setState((prev) => ({ ...prev, syncing: true, error: null }));
    clearSyncTimer();
    syncTimerRef.current = setTimeout(() => {
      setState((prev) =>
        prev.syncing
          ? { ...prev, syncing: false, error: 'Sync timed out. Check backend or reload extension.' }
          : prev
      );
    }, 15_000);
    window.postMessage({ source: DASHBOARD_SOURCE, type: 'SYNC_NOW_REQUEST' }, window.location.origin);
  }, []);

  return {
    ...state,
    linkAndSyncAutomatically,
    triggerSyncNow,
  };
}
