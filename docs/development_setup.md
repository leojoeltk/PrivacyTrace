# PRIVACYTRACE — Windows 11 Development Setup Guide

This guide matches the verified environment on your Windows 11 workstation.

## 1. Detected Local Toolchain (Verified)

| Tool | Detected Status | Notes |
| :--- | :--- | :--- |
| **Node.js** | `v25.9.0` | Ready for Vite/React dashboard & TypeScript extension build |
| **npm** | `11.12.1` | Ready |
| **Git** | `2.55.0.windows.5` | Ready |
| **Docker** | `29.8.2` | Ready (ensure Docker Desktop is running before `docker compose up`) |
| **Python** | `3.14.3` (`C:\Users\Joel\AppData\Local\Python\bin\python3.exe`) | Installed, though `python.exe` may hit the Windows Store alias. Note: for maximum wheel compatibility with `scikit-learn`/`pandas`/`psycopg`, Docker uses **Python 3.12-slim**, and locally `python3` or installing Python 3.12 alongside 3.14 works cleanly. |
| **PostgreSQL** | `19` (`C:\Program Files\PostgreSQL\19`) | Installed locally (not currently on `PATH`). You can use **either** Docker PostgreSQL 16 (recommended for parity) or your local PostgreSQL 19. |
| **Redis** | Run via Docker Compose | Recommended on Windows 11 since native Redis is not officially maintained for Windows. |

---

## 2. Recommended PowerShell Setup Steps

> Run these commands in **Windows PowerShell** from `c:\Users\Joel\OneDrive\Desktop\PrivacyTrace`.

### A. Fix Python PATH Alias (Optional but Helpful)
If `python --version` triggers the Microsoft Store alias instead of your installed Python:
1. Open **Settings → Apps → Advanced app settings → App execution aliases**.
2. Disable `python.exe` and `python3.exe` aliases, OR always invoke:
   ```powershell
   & "C:\Users\Joel\AppData\Local\Python\bin\python3.exe" --version
   ```

### B. Add PostgreSQL 19 `bin` to PATH (Optional, if using local Postgres)
```powershell
$pgBin = "C:\Program Files\PostgreSQL\19\bin"
[Environment]::SetEnvironmentVariable("Path", $env:Path + ";$pgBin", "User")
```
Restart your terminal and verify with `psql --version`.

### C. Copy Environment Configuration
```powershell
Copy-Item .env.example .env
```
Generate a real cryptographic secret for `SECRET_KEY` and `DEVICE_TOKEN_PEPPER` inside `.env`:
```powershell
& "C:\Users\Joel\AppData\Local\Python\bin\python3.exe" -c "import secrets; print(secrets.token_urlsafe(48))"
```

### D. Start Core Infrastructure (PostgreSQL + Redis)
With Docker Desktop running:
```powershell
docker compose up -d postgres redis
docker compose ps
```
Verify PostgreSQL extensions were initialized:
```powershell
docker compose exec postgres psql -U privacytrace -d privacytrace -c "\dx"
```

### E. Prepare Google Chrome for Extension Development (Phase 3)
1. Open Chrome and navigate to `chrome://extensions/`.
2. Enable **Developer mode** (top-right toggle).
3. In Phase 3, click **Load unpacked** and select `c:\Users\Joel\OneDrive\Desktop\PrivacyTrace\extension\dist`.

---

## 3. Recommended VS Code Extensions
- **Python** & **Pylance** (`ms-python.python`, `ms-python.vscode-pylance`)
- **ESLint** & **Prettier**
- **Tailwind CSS IntelliSense**
- **Docker** (`ms-azuretools.vscode-docker`)
- **PostgreSQL** (`ckolkman.vscode-postgres` or Database Client)
- **GitLens**
