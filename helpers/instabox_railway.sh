#!/usr/bin/env bash
# =============================================================================
# InstaBox + Railway cloud Linux helper for gt-auto + virtual Android emulator.
#
# Usage:
#   ./helpers/instabox_railway.sh [run.sh options...]
#   GT_LOOP_COUNT=1 ./helpers/instabox_railway.sh --headless
#
# What it does:
#   1. installs missing system tools (chromium, Xvfb, tesseract, python venv)
#      when apt-get + sudo/root is available
#   2. creates Python venv + installs requirements-linux.txt
#   3. starts Xvfb :99
#   4. launches Chromium with --no-sandbox/--disable-dev-shm-usage on CDP :9222
#   5. runs gt-auto (run.sh) with GT_USE_EMULATOR=auto
#   6. keeps the emulator profile persistent when a workdir/volume is present
# =============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
cd "$ROOT"

CDP_URL="${GT_EMULATOR_CDP_URL:-http://127.0.0.1:9222}"
CDP_PORT="${GT_EMULATOR_PORT:-9222}"
APPLET_ID="${GT_EMULATOR_APPLET_ID:-85458b3c-1640-4e81-b66b-decf35ef5151}"
APPLET_URL="${GT_EMULATOR_APPLET_URL:-https://aistudio.google.com/apps/${APPLET_ID}?fullscreenApplet=true&showAssistant=true&showPreview=true}"
XVFB_DISPLAY="${GT_XVFB_DISPLAY:-:99}"

log() { echo "[instabox-railway-helper] $*"; }

# --- Environment / profile ---------------------------------------------------
ENV_NAME="linux-cloud"
if env | grep -q '^RAILWAY'; then ENV_NAME="railway"; fi
if [ -f /data/home/MACHINE.md ] || [[ "$(hostname 2>/dev/null || true)" == instabox-* ]]; then ENV_NAME="instabox"; fi
log "detected environment: $ENV_NAME"

if [ -n "${GT_EMULATOR_PROFILE_DIR:-}" ]; then
  PROFILE_DIR="$GT_EMULATOR_PROFILE_DIR"
elif [ "$ENV_NAME" = "instabox" ]; then
  # Preserve the existing profile (Google login) in InstaBox.
  PROFILE_DIR="/tmp/aist_profile"
elif [ -d "/opt/gt-auto" ] && [ -w "/opt/gt-auto" ]; then
  PROFILE_DIR="/opt/gt-auto/.aist_profile"
else
  PROFILE_DIR="/tmp/aist_profile"
fi

# --- System packages (best effort) ------------------------------------------
need_pkgs=()
command -v python3 >/dev/null 2>&1 || need_pkgs+=(python3 python3-venv)
command -v chromium >/dev/null 2>&1 || command -v chromium-browser >/dev/null 2>&1 || command -v google-chrome >/dev/null 2>&1 || need_pkgs+=(chromium)
command -v Xvfb >/dev/null 2>&1 || need_pkgs+=(xvfb)
command -v tesseract >/dev/null 2>&1 || need_pkgs+=(tesseract-ocr)
if [ "${#need_pkgs[@]}" -gt 0 ]; then
  if command -v apt-get >/dev/null 2>&1 && { [ "$(id -u)" = "0" ] || command -v sudo >/dev/null 2>&1; }; then
    SUDO=""; [ "$(id -u)" != "0" ] && SUDO="sudo"
    log "installing missing packages: ${need_pkgs[*]}"
    $SUDO env DEBIAN_FRONTEND=noninteractive apt-get update -qq || true
    $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${need_pkgs[@]}" || true
  else
    log "WARNING: missing packages (${need_pkgs[*]}) and apt-get/sudo not available"
  fi
fi

# --- Python venv -------------------------------------------------------------
PY="$ROOT/.venv/bin/python"
if [ ! -x "$PY" ]; then
  log "creating Python virtualenv..."
  python3 -m venv "$ROOT/.venv"
fi
if ! "$PY" -c "import playwright, psutil, websockets, cv2, numpy, PIL, pytesseract" >/dev/null 2>&1; then
  log "installing Python dependencies..."
  "$ROOT/.venv/bin/pip" install -q --upgrade pip >/dev/null 2>&1 || true
  "$ROOT/.venv/bin/pip" install -q -r requirements-linux.txt
  "$ROOT/.venv/bin/pip" install -q pytesseract || true
fi

# --- Browser binary ----------------------------------------------------------
BIN="${GT_BROWSER_BIN:-${GT_EMULATOR_BROWSER:-}}"
if [ -z "$BIN" ]; then
  for c in chromium chromium-browser google-chrome google-chrome-stable; do
    if command -v "$c" >/dev/null 2>&1; then BIN="$(command -v "$c")"; break; fi
  done
fi
if [ -z "$BIN" ]; then
  log "ERROR: Chromium/Chrome pawa jayni (apt install chromium)."
  exit 1
fi
export GT_BROWSER_BIN="$BIN"
export GT_EMULATOR_BROWSER="$BIN"

# --- Xvfb display ------------------------------------------------------------
if [ -z "${DISPLAY:-}" ] || ! xdpyinfo -display "${DISPLAY:-}" >/dev/null 2>&1; then
  export DISPLAY="$XVFB_DISPLAY"
  if command -v Xvfb >/dev/null 2>&1 && ! xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
    log "starting Xvfb on $DISPLAY..."
    Xvfb "$DISPLAY" -screen 0 "${GT_XVFB_SCREEN:-1920x1080x24}" -nolisten tcp \
      >/tmp/gt-auto-xvfb.log 2>&1 &
    sleep 1.5
  fi
fi
log "display: $DISPLAY"

# --- Emulator CDP browser ----------------------------------------------------
cdp_up() {
  "$PY" - "$CDP_URL" <<'PY'
import sys, urllib.request, json
try:
    with urllib.request.urlopen(sys.argv[1].rstrip("/") + "/json/version", timeout=2) as r:
        json.loads(r.read().decode("utf-8", "replace"))
    sys.exit(0)
except Exception:
    sys.exit(1)
PY
}

if cdp_up; then
  log "emulator CDP already running: $CDP_URL"
else
  mkdir -p "$PROFILE_DIR"
  log "starting emulator browser: $BIN (env=$ENV_NAME, profile=$PROFILE_DIR, port=$CDP_PORT)"
  nohup "$BIN" \
    --user-data-dir="$PROFILE_DIR" \
    --remote-debugging-port="$CDP_PORT" \
    --remote-allow-origins='*' \
    --no-first-run \
    --no-default-browser-check \
    --password-store=basic \
    --no-sandbox \
    --disable-setuid-sandbox \
    --disable-gpu \
    --disable-dev-shm-usage \
    "$APPLET_URL" >/tmp/gt-emulator-browser.log 2>&1 &
  for _ in $(seq 1 30); do
    if cdp_up; then break; fi
    sleep 1
  done
  if ! cdp_up; then
    log "WARNING: emulator CDP port $CDP_PORT asheni; log: /tmp/gt-emulator-browser.log"
  fi
fi

# --- Run gt-auto -------------------------------------------------------------
export GT_USE_EMULATOR="${GT_USE_EMULATOR:-auto}"
export GT_EMULATOR_CDP_URL="$CDP_URL"
exec env GT_HELPER_ACTIVE=1 bash "$ROOT/run.sh" "$@"
