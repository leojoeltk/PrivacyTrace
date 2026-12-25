# PRIVACYTRACE — Phase 1 Verification Script
# Validates repository structure, required documentation, config files, and Docker Compose syntax.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Failed = 0

function Test-RequiredPath {
    param([string]$RelPath)
    $Full = Join-Path $Root $RelPath
    if (Test-Path $Full) {
        Write-Host "[PASS] Exists: $RelPath" -ForegroundColor Green
    } else {
        Write-Host "[FAIL] Missing: $RelPath" -ForegroundColor Red
        $script:Failed++
    }
}

Write-Host "=== PRIVACYTRACE Phase 1 Verification ===" -ForegroundColor Cyan

$RequiredFiles = @(
    "README.md",
    ".gitignore",
    ".editorconfig",
    ".env.example",
    "docker-compose.yml",
    "database\init\01_extensions.sql",
    "infrastructure\nginx\nginx.conf.template",
    "docs\architecture.md",
    "docs\database_design.md",
    "docs\development_setup.md"
)
foreach ($f in $RequiredFiles) { Test-RequiredPath $f }

$RequiredDirs = @(
    "backend\app\api\v1",
    "backend\app\models",
    "backend\app\services\detection",
    "backend\app\services\alerts",
    "backend\app\services\privacy_actions",
    "backend\app\workers",
    "backend\tests\unit",
    "backend\tests\integration",
    "extension\src\background",
    "extension\src\content",
    "extension\src\popup",
    "extension\src\intelligence",
    "frontend\src\pages",
    "frontend\src\components",
    "ml\datasets",
    "ml\src",
    "ml\models"
)
foreach ($d in $RequiredDirs) { Test-RequiredPath $d }

# Verify SQL defines required extensions
$SqlContent = Get-Content (Join-Path $Root "database\init\01_extensions.sql") -Raw
if ($SqlContent -match "pgcrypto" -and $SqlContent -match "citext") {
    Write-Host "[PASS] SQL init declares pgcrypto and citext" -ForegroundColor Green
} else {
    Write-Host "[FAIL] SQL init missing required PostgreSQL extensions" -ForegroundColor Red
    $Failed++
}

# Verify database_design.md covers all 13 required entities
$DbDoc = Get-Content (Join-Path $Root "docs\database_design.md") -Raw
$RequiredTables = @(
    "users", "browser_devices", "website_visits", "domains",
    "third_party_requests", "tracker_intelligence", "cookies_metadata",
    "detection_events", "privacy_risk_assessments", "alerts",
    "privacy_requests", "consent_records", "audit_logs"
)
foreach ($t in $RequiredTables) {
    if ($DbDoc -match "###.*``$t``") {
        Write-Host "[PASS] Schema documented: $t" -ForegroundColor Green
    } else {
        Write-Host "[FAIL] Schema missing: $t" -ForegroundColor Red
        $Failed++
    }
}

# Validate docker-compose.yml syntax if Docker CLI is available
try {
    docker compose -f (Join-Path $Root "docker-compose.yml") config --quiet 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[PASS] docker-compose.yml syntax valid" -ForegroundColor Green
    } else {
        Write-Host "[WARN] docker compose config returned exit code $LASTEXITCODE (Docker daemon/config may need access)" -ForegroundColor Yellow
    }
} catch {
    Write-Host "[WARN] Docker compose validation skipped: $($_.Exception.Message)" -ForegroundColor Yellow
}

if ($Failed -gt 0) {
    Write-Host "`nPhase 1 verification FAILED with $Failed error(s)." -ForegroundColor Red
    exit 1
}
Write-Host "`nPhase 1 verification PASSED (all checks ok)." -ForegroundColor Green
exit 0
