#!/usr/bin/env bash
# =============================================================================
# Local Linux helper (desktop / Xvfb) for gt-auto + virtual Android emulator.
#
# Usage:
#   ./helpers/linux.sh [run.sh options...]
#   ./helpers/linux.sh --loop 1 --headless
#
# What it does:
#   1. checks Python venv + dependencies
#   2. checks Chromium/Chrome + tesseract + Xvfb
#   3. starts Xvfb :99 when no usable DISPLAY exists
#   4. launches the AI Studio applet browser with CDP on port 9222
#   5. runs gt-auto (run.sh) with GT_USE_EMULATOR=auto
# =============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
cd "$ROOT"

CDP_URL="${GT_EMULATOR_CDP_URL:-http://127.0.0.1:9222}"
CDP_PORT="${GT_EMULATOR_PORT:-9222}"
PROFILE_DIR="${GT_EMULATOR_PROFILE_DIR:-$HOME/.gt-auto/aist_profile}"
APPLET_ID="${GT_EMULATOR_APPLET_ID:-85458b3c-1640-4e81-b66b-decf35ef5151}"
APPLET_URL="${GT_EMULATOR_APPLET_URL:-https://aistudio.google.com/apps/${APPLET_ID}?fullscreenApplet=true&showAssistant=true&showPreview=true}"
XVFB_DISPLAY="${GT_XVFB_DISPLAY:-:99}"

log() { echo "[linux-helper] $*"; }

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
fi

# --- System tools ------------------------------------------------------------
BIN="${GT_BROWSER_BIN:-${GT_EMULATOR_BROWSER:-}}"
if [ -z "$BIN" ]; then
  for c in chromium chromium-browser google-chrome google-chrome-stable; do
    if command -v "$c" >/dev/null 2>&1; then BIN="$(command -v "$c")"; break; fi
  done
fi
if [ -z "$BIN" ]; then
  log "ERROR: Chromium/Chrome pawa jayni. Install: sudo apt install chromium"
  exit 1
fi
export GT_BROWSER_BIN="$BIN"
export GT_EMULATOR_BROWSER="$BIN"

if ! command -v tesseract >/dev/null 2>&1; then
  log "WARNING: tesseract missing — phone OCR flow kaj korbe na. Install: sudo apt install tesseract-ocr"
fi
if ! "$PY" -c "import pytesseract" >/dev/null 2>&1; then
  log "WARNING: pytesseract missing — pip install pytesseract"
fi

# --- Display -----------------------------------------------------------------
if [ -z "${DISPLAY:-}" ] || ! xdpyinfo -display "${DISPLAY:-}" >/dev/null 2>&1; then
  export DISPLAY="$XVFB_DISPLAY"
  if ! command -v Xvfb >/dev/null 2>&1; then
    log "ERROR: Xvfb pawa jayni. Install: sudo apt install xvfb"
    exit 1
  fi
  if ! xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
    log "starting Xvfb on $DISPLAY..."
    mkdir -p /tmp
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
  log "starting emulator browser: $BIN (profile=$PROFILE_DIR, port=$CDP_PORT)"
  nohup "$BIN" \
    --user-data-dir="$PROFILE_DIR" \
    --remote-debugging-port="$CDP_PORT" \
    --remote-allow-origins='*' \
    --no-first-run \
    --no-default-browser-check \
    --password-store=basic \
    --no-sandbox \
    --disable-gpu \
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
export GT_HELPER_ACTIVE=1
exec env GT_HELPER_ACTIVE=1 bash "$ROOT/run.sh" "$@"
