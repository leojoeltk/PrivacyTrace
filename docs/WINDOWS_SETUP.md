# Windows 11 & VS Code Setup — Phase 7

All commands use **Windows PowerShell 5.1** from `c:\Users\Joel\OneDrive\Desktop\PrivacyTrace`.

## 1. Environment Variables
Add a strong encryption key to your `.env` (keep secret, never commit):
```powershell
python3 -c "import secrets; print('VAULT_ENCRYPTION_KEY=' + secrets.token_urlsafe(48))"
```
Paste the generated line into `.env`.

## 2. Start Docker Desktop, Build Backend & Run Migration
1. Open **Docker Desktop** and wait until the engine shows running.
2. Start PostgreSQL, Redis, and the rebuilt FastAPI backend:
```powershell
docker compose up -d --build
docker compose exec -T backend alembic upgrade head
```

## 3. Run Phase 7 Tests
```powershell
# Pure unit tests (no DB required)
docker compose exec -T backend pytest tests/test_phase7_privacy_rights_unit.py -v

# Full integration & E2E tests (live PostgreSQL 16 + Redis 7)
docker compose exec -T backend pytest -v
```

## 4. Run & Verify React Dashboard
```powershell
Set-Location c:\Users\Joel\OneDrive\Desktop\PrivacyTrace\frontend
npm run verify
npm run dev
```
Open `http://127.0.0.1:5173/privacy-rights` in Chrome.

## 5. Rollback Migration (if needed)
```powershell
docker compose exec -T backend alembic downgrade 0003_recipient_intelligence
```
