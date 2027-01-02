# =============================================================================
# Windows helper for gt-auto + virtual Android emulator.
#
# Usage (PowerShell):
#   powershell -ExecutionPolicy Bypass -File helpers\windows.ps1
#   powershell -ExecutionPolicy Bypass -File helpers\windows.ps1 -Loop 1
#   powershell -ExecutionPolicy Bypass -File helpers\windows.ps1 -Headless
#   powershell -ExecutionPolicy Bypass -File helpers\windows.ps1 -SetupOnly
#   powershell -ExecutionPolicy Bypass -File helpers\windows.ps1 -NoEmulator
#
# What it does:
#   1. creates .venv and installs requirements.txt
#   2. finds Chrome / Edge / Chromium
#   3. launches the AI Studio applet browser with CDP on port 9222
#   4. runs github_signup.py with GT_USE_EMULATOR=auto
# =============================================================================
param(
    [int]$Loop = -1,
    [string]$Rest = "",
    [switch]$Headless,
    [switch]$NoEmulator,
    [switch]$SetupOnly,
    [switch]$NoRun
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Log([string]$msg) { Write-Host "[windows-helper] $msg" }

$CdpPort = if ($env:GT_EMULATOR_PORT) { [int]$env:GT_EMULATOR_PORT } else { 9222 }
$CdpUrl  = if ($env:GT_EMULATOR_CDP_URL) { $env:GT_EMULATOR_CDP_URL } else { "http://127.0.0.1:$CdpPort" }
$AppletId = if ($env:GT_EMULATOR_APPLET_ID) { $env:GT_EMULATOR_APPLET_ID } else { "85458b3c-1640-4e81-b66b-decf35ef5151" }
$AppletUrl = if ($env:GT_EMULATOR_APPLET_URL) { $env:GT_EMULATOR_APPLET_URL } else {
    "https://aistudio.google.com/apps/$AppletId?fullscreenApplet=true&showAssistant=true&showPreview=true"
}
$ProfileDir = if ($env:GT_EMULATOR_PROFILE_DIR) { $env:GT_EMULATOR_PROFILE_DIR } else {
    Join-Path $env:LOCALAPPDATA "gt-auto\aist_profile"
}

# --- Python venv -------------------------------------------------------------
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    Log "creating Python virtualenv..."
    $BasePy = Get-Command py -ErrorAction SilentlyContinue
    if ($BasePy) {
        & py -3 -m venv (Join-Path $Root ".venv")
    } else {
        & python -m venv (Join-Path $Root ".venv")
    }
}
$Pip = Join-Path $Root ".venv\Scripts\pip.exe"
$null = & $Py -c "import playwright, psutil, websockets, cv2, numpy, PIL, pytesseract" 2>$null
if ($LASTEXITCODE -ne 0) {
    Log "installing Python dependencies..."
    & $Pip install -q --upgrade pip 2>$null
    & $Pip install -q -r (Join-Path $Root "requirements.txt")
    & $Pip install -q pytesseract pillow 2>$null
}

# --- Browser discovery -------------------------------------------------------
function Find-Browser {
    $cands = @()
    if ($env:GT_EMULATOR_BROWSER) { $cands += $env:GT_EMULATOR_BROWSER }
    if ($env:GT_BROWSER_BIN) { $cands += $env:GT_BROWSER_BIN }
    $roots = @($env:PROGRAMFILES, ${env:PROGRAMFILES(x86)}, $env:LOCALAPPDATA) | Where-Object { $_ }
    $rels = @(
        "Google\Chrome\Application\chrome.exe",
        "Microsoft\Edge\Application\msedge.exe",
        "Chromium\Application\chrome.exe",
        "BraveSoftware\Brave-Browser\Application\brave.exe"
    )
    foreach ($r in $roots) {
        foreach ($rel in $rels) { $cands += (Join-Path $r $rel) }
    }
    foreach ($c in $cands) {
        if ($c -and (Test-Path $c)) { return $c }
    }
    return $null
}

$Browser = Find-Browser
if (-not $Browser) {
    Log "WARNING: Chrome/Edge/Chromium pawa jayni; emulator flow disabled."
    $NoEmulator = $true
} else {
    Log "browser: $Browser"
}

# --- Emulator CDP ------------------------------------------------------------
function Test-Cdp {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Uri "$CdpUrl/json/version" -TimeoutSec 2
        return ($r.StatusCode -eq 200)
    } catch { return $false }
}

if (-not $NoEmulator) {
    if (Test-Cdp) {
        Log "emulator CDP already running: $CdpUrl"
    } else {
        New-Item -ItemType Directory -Force -Path $ProfileDir | Out-Null
        Log "starting emulator browser (profile=$ProfileDir, port=$CdpPort)"
        $browserArgs = @(
            "--user-data-dir=$ProfileDir",
            "--remote-debugging-port=$CdpPort",
            "--remote-allow-origins=*",
            "--no-first-run",
            "--no-default-browser-check",
            "--password-store=basic",
            "--disable-background-timer-throttling",
            $AppletUrl
        )
        Start-Process -FilePath $Browser -ArgumentList $browserArgs | Out-Null
        $ok = $false
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 1
            if (Test-Cdp) { $ok = $true; break }
        }
        if ($ok) { Log "emulator CDP ready: $CdpUrl" }
        else { Log "WARNING: emulator CDP port $CdpPort asheni." }
    }
    $env:GT_USE_EMULATOR = if ($env:GT_USE_EMULATOR) { $env:GT_USE_EMULATOR } else { "auto" }
} else {
    $env:GT_USE_EMULATOR = "0"
}
$env:GT_EMULATOR_CDP_URL = $CdpUrl
if ($Loop -ge 0) { $env:GT_LOOP_COUNT = "$Loop" }
if ($Rest -ne "") { $env:GT_REST_MINUTES = "$Rest" }
if ($Headless) { $env:GT_HEADLESS = "1" } else { $env:GT_HEADLESS = "0" }

if ($SetupOnly -or $NoRun) {
    Log "setup complete; exiting without starting github_signup.py."
    exit 0
}

# --- Run ---------------------------------------------------------------------
Log "starting github_signup.py..."
& $Py -u (Join-Path $Root "github_signup.py")
exit $LASTEXITCODE
