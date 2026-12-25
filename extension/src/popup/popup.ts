import type {
  DetectionRecord,
  PrivacySettings,
  SiteVisitRecord,
  SyncStatus,
  TrackerListStatus,
} from '../shared/types';

interface PopupStateResponse {
  ok: boolean;
  activeDomain: string | null;
  isMonitorable: boolean;
  isDomainPaused: boolean;
  settings: PrivacySettings & { hasDeviceToken?: boolean };
  trackerStatus: TrackerListStatus;
  syncStatus: SyncStatus;
  visit: SiteVisitRecord | null;
  totalSitesMonitored: number;
  error?: string;
}

const el = {
  toggleMonitoring: document.getElementById('toggle-monitoring') as HTMLInputElement,
  syncDot: document.getElementById('sync-dot') as HTMLSpanElement,
  syncTitle: document.getElementById('sync-title') as HTMLSpanElement,
  syncMeta: document.getElementById('sync-meta') as HTMLDivElement,
  btnSyncNow: document.getElementById('btn-sync-now') as HTMLButtonElement,
  btnOpenDashboard: document.getElementById('btn-open-dashboard') as HTMLButtonElement,
  activeDomain: document.getElementById('active-domain') as HTMLDivElement,
  riskBadge: document.getElementById('risk-badge') as HTMLSpanElement,
  monitorStatus: document.getElementById('monitor-status') as HTMLSpanElement,
  btnPauseDomain: document.getElementById('btn-pause-domain') as HTMLButtonElement,
  btnRescan: document.getElementById('btn-rescan') as HTMLButtonElement,
  stat3pReq: document.getElementById('stat-3p-requests') as HTMLDivElement,
  stat3pDomains: document.getElementById('stat-3p-domains') as HTMLDivElement,
  statTrackers: document.getElementById('stat-trackers') as HTMLDivElement,
  statCookies: document.getElementById('stat-cookies') as HTMLDivElement,
  cookieChips: document.getElementById('cookie-chips') as HTMLDivElement,
  detectionCount: document.getElementById('detection-count') as HTMLSpanElement,
  detectionsList: document.getElementById('detections-list') as HTMLUListElement,
  toggleNotifications: document.getElementById('toggle-notifications') as HTMLInputElement,
  selectThreshold: document.getElementById('select-threshold') as HTMLSelectElement,
  trackerIntelInfo: document.getElementById('tracker-intel-info') as HTMLSpanElement,
  btnRefreshList: document.getElementById('btn-refresh-list') as HTMLButtonElement,
  inputBackendUrl: document.getElementById('input-backend-url') as HTMLInputElement,
  inputDeviceToken: document.getElementById('input-device-token') as HTMLInputElement,
  btnSaveSync: document.getElementById('btn-save-sync') as HTMLButtonElement,
  btnUnpair: document.getElementById('btn-unpair') as HTMLButtonElement,
  footerStatus: document.getElementById('footer-status') as HTMLSpanElement,
  btnClearData: document.getElementById('btn-clear-data') as HTMLButtonElement,
};

let currentDomain: string | null = null;
let lastActionError: string | null = null;

function formatEvidence(level: DetectionRecord['evidenceLevel']): string {
  return level.replace(/_/g, ' ');
}

function renderDetections(detections: DetectionRecord[]): void {
  const grouped = new Map<string, { det: DetectionRecord; count: number }>();
  for (const d of detections) {
    const key = `${d.destinationDomain}|${d.ruleCode}|${d.evidenceLevel}`;
    const existing = grouped.get(key);
    if (existing) existing.count += 1;
    else grouped.set(key, { det: d, count: 1 });
  }

  const rows = Array.from(grouped.values());
  el.detectionCount.textContent = `${detections.length} event${detections.length === 1 ? '' : 's'}`;
  el.detectionsList.innerHTML = '';

  if (rows.length === 0) {
    const empty = document.createElement('li');
    empty.className = 'empty-state';
    empty.textContent = 'No detections observed on this website yet.';
    el.detectionsList.appendChild(empty);
    return;
  }

  for (const { det, count } of rows.slice(0, 12)) {
    const li = document.createElement('li');
    li.className = `detection-item risk-${det.riskCategory}-border`;

    const top = document.createElement('div');
    top.className = 'detection-top';
    const targetWrap = document.createElement('span');
    targetWrap.textContent = det.trackerName
      ? `${det.trackerName} (${det.destinationDomain})`
      : det.destinationDomain;
    if (count > 1) {
      const badge = document.createElement('span');
      badge.className = 'detection-count-pill';
      badge.textContent = `×${count}`;
      targetWrap.appendChild(badge);
    }
    const cat = document.createElement('span');
    cat.textContent = det.category.replace('_', ' ').toUpperCase();
    top.appendChild(targetWrap);
    top.appendChild(cat);

    const meta = document.createElement('div');
    meta.className = 'detection-meta';
    const time = new Date(det.timestamp).toLocaleTimeString();
    meta.textContent = `${formatEvidence(det.evidenceLevel)} · ${det.detectionSource} · ${time}`;

    li.appendChild(top);
    li.appendChild(meta);
    el.detectionsList.appendChild(li);
  }
}

function renderSyncStatus(status: SyncStatus, enabled: boolean): void {
  el.syncDot.className = 'sync-dot';
  el.syncMeta.className = 'sync-meta';
  el.btnSyncNow.disabled = !enabled;
  el.btnUnpair.classList.toggle('hidden', !enabled);

  // Show error FIRST so pairing failures on an unpaired extension are never hidden
  const errorText = lastActionError ?? (status.state === 'error' ? status.lastError : null);
  if (errorText) {
    el.syncDot.classList.add('error');
    el.syncTitle.textContent = enabled ? 'Dashboard Sync Error' : 'Dashboard Link Error';
    el.syncMeta.classList.add('error');
    el.syncMeta.textContent = `${errorText}${status.pendingCount > 0 ? ` · ${status.pendingCount} queued` : ''}`;
    return;
  }

  if (!enabled || status.state === 'unpaired') {
    el.syncTitle.textContent = 'Dashboard: Not linked';
    el.syncMeta.textContent = 'Click "Dashboard" to auto-link in one click';
    return;
  }

  if (status.state === 'syncing') {
    el.syncDot.classList.add('syncing');
    el.syncTitle.textContent = 'Syncing to Dashboard…';
    el.syncMeta.textContent = `${status.pendingCount} event(s) queued`;
    return;
  }

  el.syncDot.classList.add('connected');
  el.syncTitle.textContent = `Linked${status.pairedDeviceName ? ` · ${status.pairedDeviceName}` : ''}`;
  const when = status.lastSyncAt ? new Date(status.lastSyncAt).toLocaleTimeString() : 'ready';
  el.syncMeta.textContent = `Last sync: ${when} · ${status.totalSyncedEvents} sent · ${status.pendingCount} pending`;
}

function renderState(state: PopupStateResponse): void {
  currentDomain = state.activeDomain;
  el.toggleMonitoring.checked = state.settings.monitoringEnabled;
  el.toggleNotifications.checked = state.settings.notificationsEnabled;
  el.selectThreshold.value = state.settings.alertThreshold;
  el.inputBackendUrl.value = state.settings.backendUrl || 'http://127.0.0.1:8000';
  // Never repopulate saved device secret back into DOM
  el.inputDeviceToken.value = '';
  el.inputDeviceToken.placeholder = state.settings.hasDeviceToken
    ? 'Token saved (paste to replace)'
    : 'ptd_...';

  renderSyncStatus(state.syncStatus, state.settings.backendSyncEnabled);

  if (!state.isMonitorable || !state.activeDomain) {
    el.activeDomain.textContent = 'Non-HTTP page';
    el.monitorStatus.textContent = 'Not monitorable';
    el.monitorStatus.className = 'status-pill paused';
    el.btnPauseDomain.disabled = true;
    el.btnRescan.disabled = true;
  } else {
    el.activeDomain.textContent = state.activeDomain;
    el.btnPauseDomain.disabled = false;
    el.btnRescan.disabled = false;
    el.btnPauseDomain.textContent = state.isDomainPaused ? 'Resume Site' : 'Pause Site';

    if (!state.settings.monitoringEnabled) {
      el.monitorStatus.textContent = 'Monitoring Off';
      el.monitorStatus.className = 'status-pill paused';
    } else if (state.isDomainPaused) {
      el.monitorStatus.textContent = 'Site Paused';
      el.monitorStatus.className = 'status-pill paused';
    } else {
      el.monitorStatus.textContent = 'Active Monitoring';
      el.monitorStatus.className = 'status-pill';
    }
  }

  const visit = state.visit;
  const riskScore = visit?.risk.score ?? 0;
  const riskCat = visit?.risk.category ?? 'low';
  el.riskBadge.textContent = `${riskCat.toUpperCase()} · ${riskScore}`;
  el.riskBadge.className = `risk-badge risk-${riskCat}`;

  el.stat3pReq.textContent = String(visit?.thirdPartyRequestCount ?? 0);
  el.stat3pDomains.textContent = String(visit?.uniqueThirdPartyDomains.length ?? 0);
  el.statTrackers.textContent = String(visit?.knownTrackerDomains.length ?? 0);
  el.statCookies.textContent = String(visit?.cookieSummary.total ?? 0);

  const cs = visit?.cookieSummary;
  el.cookieChips.innerHTML = '';
  for (const label of [
    `${cs?.thirdParty ?? 0} 3rd-party`,
    `${cs?.persistent ?? 0} persistent`,
    `${cs?.sameSiteNone ?? 0} SameSite=None`,
    `${cs?.insecure ?? 0} insecure`,
    `${cs?.redactedNames ?? 0} redacted`,
  ]) {
    const span = document.createElement('span');
    span.className = 'chip';
    span.textContent = label;
    el.cookieChips.appendChild(span);
  }

  renderDetections(visit?.recentDetections ?? []);

  const ts = state.trackerStatus;
  el.trackerIntelInfo.textContent = ts.lastError
    ? `List error: ${ts.lastError}`
    : `${ts.entryCount} domains · v${ts.listVersion}`;

  el.footerStatus.textContent = `${state.totalSitesMonitored} site${
    state.totalSitesMonitored === 1 ? '' : 's'
  } monitored locally`;
}

async function loadState(): Promise<void> {
  try {
    const response = (await chrome.runtime.sendMessage({
      type: 'GET_POPUP_STATE',
    })) as PopupStateResponse;
    if (response?.ok) {
      renderState(response);
    } else {
      el.syncTitle.textContent = 'Extension Error';
      el.syncMeta.textContent = response?.error ?? 'Unable to load status';
    }
  } catch (err) {
    el.syncDot.className = 'sync-dot error';
    el.syncTitle.textContent = 'Service Worker Busy';
    el.syncMeta.className = 'sync-meta error';
    el.syncMeta.textContent = err instanceof Error ? err.message : 'Please reopen popup.';
  }
}

el.toggleMonitoring.addEventListener('change', () => {
  void chrome.runtime
    .sendMessage({ type: 'SET_MONITORING', enabled: el.toggleMonitoring.checked })
    .then(loadState);
});

el.btnSyncNow.addEventListener('click', () => {
  lastActionError = null;
  el.btnSyncNow.disabled = true;
  el.btnSyncNow.textContent = 'Syncing…';
  void chrome.runtime
    .sendMessage({ type: 'SYNC_NOW' })
    .then((res: { ok?: boolean; error?: string } | undefined) => {
      if (!res?.ok) lastActionError = res?.error ?? 'Sync failed.';
    })
    .catch((err) => {
      lastActionError = err instanceof Error ? err.message : 'Sync failed.';
    })
    .finally(() => {
      el.btnSyncNow.textContent = 'Sync Now';
      el.btnSyncNow.disabled = false;
      void loadState();
    });
});

el.btnOpenDashboard.addEventListener('click', () => {
  void chrome.runtime.sendMessage({ type: 'OPEN_DASHBOARD' });
});

el.btnPauseDomain.addEventListener('click', () => {
  if (!currentDomain) return;
  void chrome.runtime
    .sendMessage({ type: 'TOGGLE_PAUSE_DOMAIN', domain: currentDomain })
    .then(loadState);
});

el.btnRescan.addEventListener('click', () => {
  el.btnRescan.disabled = true;
  el.btnRescan.textContent = 'Scanning…';
  void chrome.runtime
    .sendMessage({ type: 'RESCAN_CURRENT_TAB' })
    .finally(() => {
      el.btnRescan.textContent = 'Rescan';
      el.btnRescan.disabled = false;
      void loadState();
    });
});

el.toggleNotifications.addEventListener('change', () => {
  void chrome.runtime
    .sendMessage({
      type: 'UPDATE_SETTINGS',
      patch: { notificationsEnabled: el.toggleNotifications.checked },
    })
    .then(loadState);
});

el.selectThreshold.addEventListener('change', () => {
  void chrome.runtime
    .sendMessage({
      type: 'UPDATE_SETTINGS',
      patch: { alertThreshold: el.selectThreshold.value },
    })
    .then(loadState);
});

el.btnRefreshList.addEventListener('click', () => {
  el.btnRefreshList.disabled = true;
  el.btnRefreshList.textContent = 'Updating…';
  void chrome.runtime
    .sendMessage({ type: 'REFRESH_TRACKER_LIST' })
    .finally(() => {
      el.btnRefreshList.disabled = false;
      el.btnRefreshList.textContent = 'Update List';
      void loadState();
    });
});

el.btnSaveSync.addEventListener('click', () => {
  const token = el.inputDeviceToken.value.trim();
  const url = el.inputBackendUrl.value.trim();
  if (!token) {
    lastActionError = 'Paste a device token (ptd_...) to link manually.';
    void loadState();
    return;
  }
  lastActionError = null;
  el.btnSaveSync.disabled = true;
  el.btnSaveSync.textContent = 'Linking…';
  void chrome.runtime
    .sendMessage({ type: 'PAIR_EXTENSION', backendUrl: url, deviceToken: token })
    .then((res: { ok?: boolean; error?: string } | undefined) => {
      if (!res?.ok) lastActionError = res?.error ?? 'Pairing failed.';
    })
    .catch((err) => {
      lastActionError = err instanceof Error ? err.message : 'Pairing failed.';
    })
    .finally(() => {
      el.btnSaveSync.disabled = false;
      el.btnSaveSync.textContent = 'Link';
      void loadState();
    });
});

el.btnUnpair.addEventListener('click', () => {
  lastActionError = null;
  void chrome.runtime.sendMessage({ type: 'UNPAIR_EXTENSION' }).then(loadState);
});

el.btnClearData.addEventListener('click', () => {
  if (!window.confirm('Clear all locally captured browsing telemetry and unsent queue?')) {
    return;
  }
  lastActionError = null;
  void chrome.runtime.sendMessage({ type: 'CLEAR_ALL_DATA' }).then(loadState);
});

// Live updates while popup stays open
let refreshTimer: ReturnType<typeof setTimeout> | null = null;
chrome.storage.onChanged.addListener((changes, area) => {
  if (area !== 'local') return;
  if (changes.pt_sync_status || changes.pt_settings || changes.pt_visits_by_domain) {
    if (refreshTimer) clearTimeout(refreshTimer);
    refreshTimer = setTimeout(() => {
      void loadState();
    }, 250);
  }
});

void loadState();
