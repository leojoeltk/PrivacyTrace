# PRIVACYTRACE — Chrome Extension (MV3) Installation, Testing & Troubleshooting Guide

> **Phase 2 Deliverable** — Manifest V3 Chrome Extension (`extension/`)

---

## 1. Architecture & Privacy Guarantees

- **Minimum permissions:** `tabs`, `webRequest`, `cookies`, `storage`, `notifications`, `alarms`.
- **Why `host_permissions: ["<all_urls>"]` is required:** Chrome MV3 requires host permissions for `chrome.webRequest` metadata monitoring and `chrome.cookies.getAll` on visited websites.
- **Strictly excluded data:** Passwords, payment details, form contents, private messages, `Authorization`/`Cookie` header values, raw URL query parameter values, and raw `cookie.value` / `localStorage` values are **never** collected, stored, or logged.
- **Sensitive name redaction:** Cookie and storage keys matching auth/session/token/secret patterns are stored only as `[REDACTED_SENSITIVE]`.
- **Evidence honesty:** Plain unknown third-party requests are marked `unverified` — never reported as personal data leaks.

---

## 2. Build & Automated Test Commands (PowerShell)

Run from `c:\Users\Joel\OneDrive\Desktop\PrivacyTrace\extension`:

```powershell
npm install
npm run verify
```

`npm run verify` runs:
1. `tsc --noEmit` (strict TypeScript typecheck)
2. `vitest run` (unit tests for domain utils, tracker detector, cookie analyzer, request monitor, storage persistence, and notification deduplication)
3. `node build.mjs` (bundles `background.js`, `content.js`, `popup.js` + static assets into `extension/dist/`)

---

## 3. Load into Google Chrome (Developer Mode)

1. Open Google Chrome and visit `chrome://extensions/`.
2. Enable **Developer mode** (toggle in top-right corner).
3. Click **Load unpacked**.
4. Select `c:\Users\Joel\OneDrive\Desktop\PrivacyTrace\extension\dist`.
5. Confirm **PRIVACYTRACE — Privacy Monitor** appears with **zero errors**.
6. Click the puzzle-piece Extensions icon in Chrome's toolbar and **pin** PRIVACYTRACE for quick access.

---

## 4. Manual Browser Verification Checklist (9 Real-World Scenarios)

| # | Test Scenario | Steps | Expected Result |
| :--- | :--- | :--- | :--- |
| 1 | **Website identification** | Open `https://example.com` and click popup icon | Current Website shows `example.com`, status `Active Monitoring`. |
| 2 | **Navigation detection** | Navigate same tab to `https://www.wikipedia.org` | Popup updates to `www.wikipedia.org`; `example.com` remains counted in footer (`2 sites monitored locally`). |
| 3 | **Third-party requests** | Visit a major news/tech website (e.g., `https://www.bbc.com` or `https://www.theverge.com`) | `3P Requests` and `3P Domains` increment from live `webRequest` observations. |
| 4 | **Known tracker detection** | Visit a site loading Google Analytics / DoubleClick / Clarity / Meta Pixel | `Known Trackers` increments; Recent Detections shows tracker name, category, `tracking detected`, and source list. |
| 5 | **Cookie metadata analysis** | Click **Rescan** in popup on a site that sets cookies | Cookie Metadata Summary updates (`3rd-party`, `persistent`, `SameSite=None`, `insecure`, `redacted`). No cookie values exist in `chrome.storage.local`. |
| 6 | **Live popup accuracy** | Compare `chrome://extensions` → Service Worker DevTools → `chrome.storage.local` with popup | Popup numbers match stored telemetry exactly. |
| 7 | **Chrome notifications** | Set Alert Threshold to `Medium & above`, clear data, visit a site with a known tracker | Windows/Chrome notification fires once per `(site, destination, rule)` within cooldown (300s default); repeat reloads do NOT spam. |
| 8 | **SW suspension & restart** | In `chrome://extensions`, click **Reload** or wait for service worker to go *inactive*, then reopen popup | Monitored site counts, tracker list, and settings persist intact from `chrome.storage.local`. |
| 9 | **Permission & privacy controls** | Toggle **Pause Site**, reload, or toggle global monitoring Off; inspect `chrome://extensions/?id=<ID>` | No new events recorded while paused; **Clear Data** wipes local visits immediately. |

### Inspecting Stored Data (Verify Zero Secrets Stored)
1. Go to `chrome://extensions/` → click **service worker** link under PRIVACYTRACE.
2. Open the **Console** tab and run:
   ```js
   chrome.storage.local.get('pt_visits_by_domain', (r) => console.log(JSON.stringify(r, null, 2)));
   ```
3. Verify: NO cookie `value` fields, NO raw query strings with secrets, NO form inputs.

---

## 5. Updating the Tracker Intelligence List
- Click **Update List** in the popup to fetch and merge Disconnect's public `services.json` (`https://raw.githubusercontent.com/disconnectme/disconnect-tracking-protection/master/services.json`).
- Automatic daily refresh runs via `chrome.alarms` (`privacytrace_tracker_refresh`).
- If offline, the curated seed (`data/trackers.json`, 57 real domains) remains active and any network error is displayed honestly in the popup.

---

## 6. Troubleshooting

- **"Could not load manifest" / missing icons:** Make sure you loaded `extension/dist`, NOT `extension/`. Run `npm run build` first.
- **No notifications appear on Windows 11:** Check **Windows Settings → System → Notifications → Google Chrome** is enabled and Focus Assist / Do Not Disturb is off.
- **Popup shows `Not monitorable`:** Expected on internal pages (`chrome://`, `edge://`, `chrome-extension://`, Chrome Web Store).
- **Content script did not report storage keys:** Existing tabs opened *before* loading/reloading the extension need one page refresh (`F5`).
- **Service worker shows `inactive`:** Normal in Chrome Manifest V3! It wakes automatically on navigation, requests, messages, and alarms.
