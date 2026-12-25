/**
 * Strict-origin bridge between the local PRIVACYTRACE React Dashboard and the Chrome Extension.
 * Uses short-lived one-time pairing codes (ptc_...) — raw device tokens (ptd_...) NEVER cross postMessage.
 */

const DASHBOARD_SOURCE = 'privacytrace-dashboard';
const EXTENSION_SOURCE = 'privacytrace-extension';

function postToPage(payload: Record<string, unknown>): void {
  window.postMessage({ source: EXTENSION_SOURCE, ...payload }, window.location.origin);
}

async function announceStatus(): Promise<void> {
  try {
    const res = await chrome.runtime.sendMessage({ type: 'GET_SYNC_STATUS' });
    if (res?.ok) {
      postToPage({
        type: 'EXT_STATUS',
        extensionVersion: '0.2.0',
        syncStatus: res.syncStatus,
        backendSyncEnabled: res.backendSyncEnabled,
        localSitesCount: res.localSitesCount ?? 0,
      });
    }
  } catch {
    // Extension reloaded or SW temporarily asleep
  }
}

window.addEventListener('message', (event: MessageEvent) => {
  if (event.source !== window || event.origin !== window.location.origin) return;
  const data = event.data as Record<string, unknown> | null;
  if (!data || data.source !== DASHBOARD_SOURCE) return;

  if (data.type === 'PING') {
    void announceStatus();
    return;
  }

  if (data.type === 'PAIR_CODE_REQUEST') {
    const backendUrl = typeof data.backendUrl === 'string' ? data.backendUrl : '';
    const pairingCode = typeof data.pairingCode === 'string' ? data.pairingCode : '';
    if (!backendUrl || !pairingCode) {
      postToPage({ type: 'PAIR_RESULT', ok: false, error: 'Missing backendUrl or pairingCode.' });
      return;
    }

    void chrome.runtime
      .sendMessage({
        type: 'CLAIM_PAIRING_CODE',
        backendUrl,
        pairingCode,
      })
      .then((res) => {
        postToPage({
          type: 'PAIR_RESULT',
          ok: Boolean(res?.ok),
          syncStatus: res?.syncStatus,
          error: res?.error,
        });
      })
      .catch((err) => {
        postToPage({
          type: 'PAIR_RESULT',
          ok: false,
          error: err instanceof Error ? err.message : 'Extension messaging error.',
        });
      });
    return;
  }

  if (data.type === 'SYNC_NOW_REQUEST') {
    void chrome.runtime
      .sendMessage({ type: 'SYNC_NOW' })
      .then((res) => {
        postToPage({
          type: 'SYNC_COMPLETE',
          ok: Boolean(res?.ok),
          syncStatus: res?.syncStatus,
          error: res?.error,
        });
      })
      .catch((err) => {
        postToPage({
          type: 'SYNC_COMPLETE',
          ok: false,
          error: err instanceof Error ? err.message : 'Extension sync request failed.',
        });
      });
  }
});

chrome.runtime.onMessage.addListener((msg: { type?: string; syncStatus?: unknown }) => {
  if (msg?.type === 'SYNC_BROADCAST') {
    postToPage({ type: 'SYNC_COMPLETE', ok: true, syncStatus: msg.syncStatus });
    void announceStatus();
  }
});

void announceStatus();
