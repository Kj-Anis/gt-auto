#!/usr/bin/env bash
# gt-auto launcher for Linux (Chromium) — headless or headed.
#
# Usage:
#   ./run.sh                 # headed (private Xvfb :99, 1920x1080) + Chromium
#   ./run.sh --headless      # Chromium --headless=new (no X server needed)
#   ./run.sh --desktop       # headed on the visible sandbox desktop (DISPLAY=:1)
#   ./run.sh --display :1    # headed on any existing X display
#   ./run.sh --loop 1        # number of full cycles (0 = endless); default 1
#   ./run.sh --rest 0        # override rest minutes between cycles
#
# Logs: logs/run_YYYYmmdd_HHMMSS.log
# Profile: browser_profile/ (gitignored; cleared between cycles except Google cookies)
# Secrets: config_local.py (or env GITHUB_PASSWORD / PROTON_PASSWORD / GMAIL_VERIFY_BASE)
set -euo pipefail
ROOT="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"

# Delegating launcher: OS/environment-specific bootstrap lives in helpers/.
# Set GT_HELPER_ACTIVE=1 to call this core runner directly from a helper.
if [ "${GT_HELPER_ACTIVE:-}" != "1" ]; then
  if env | grep -q '^RAILWAY' || [ -e /opt/railway ] || [ -e /railway ] \
     || [ -f /data/home/MACHINE.md ] || [[ "$(hostname 2>/dev/null || true)" == instabox-* ]]; then
    exec bash "$ROOT/helpers/instabox_railway.sh" "$@"
  else
    exec bash "$ROOT/helpers/linux.sh" "$@"
  fi
fi

cd "$ROOT"

MODE="headed"
DISPLAY_OVERRIDE=""
XVFB_DISPLAY="${GT_XVFB_DISPLAY:-:99}"
SCREEN="${GT_XVFB_SCREEN:-1920x1080x24}"
LOOP_COUNT="${GT_LOOP_COUNT:-1}"
REST_MINUTES="${GT_REST_MINUTES:-}"

usage() {
  sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
  case "$1" in
    --headless) MODE="headless"; shift ;;
    --headed) MODE="headed"; shift ;;
    --display) DISPLAY_OVERRIDE="${2:?--display needs a value}"; shift 2 ;;
    --desktop) DISPLAY_OVERRIDE="${DISPLAY:-:1}"; shift ;;
    --xvfb-display) XVFB_DISPLAY="${2:?}"; shift 2 ;;
    --screen) SCREEN="${2:?}"; shift 2 ;;
    --loop) LOOP_COUNT="${2:?--loop needs a value}"; shift 2 ;;
    --rest) REST_MINUTES="${2:?--rest needs a value}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1 (try --help)"; exit 2 ;;
  esac
done

PY=".venv/bin/python"
if [ ! -x "$PY" ]; then
  echo "[run] creating virtualenv..."
  python3 -m venv .venv
fi
if ! "$PY" -c "import playwright, psutil, websockets, cv2, numpy, PIL" >/dev/null 2>&1; then
  echo "[run] installing Python dependencies..."
  .venv/bin/pip install -q --upgrade pip >/dev/null 2>&1 || true
  .venv/bin/pip install -q -r requirements-linux.txt
fi

# Some full-desktop packages need python3-tk (for pyautogui/mouseinfo).
if ! "$PY" -c "import tkinter" >/dev/null 2>&1; then
  echo "[run] warning: python3-tk missing; headed drag fallback will use CDP events."
fi

touch "$HOME/.Xauthority" 2>/dev/null || true
export GT_BROWSER="${GT_BROWSER:-chromium}"

if [ "$MODE" = "headless" ]; then
  export GT_HEADLESS=1
  export GT_WINDOW_SIZE="${GT_WINDOW_SIZE:-1920,1080}"
  echo "[run] mode: headless (Chromium --headless=new)"
else
  export GT_HEADLESS=0
  export GT_WINDOW_SIZE="${GT_WINDOW_SIZE:-1600,1000}"
  if [ -n "$DISPLAY_OVERRIDE" ]; then
    export DISPLAY="$DISPLAY_OVERRIDE"
  else
    export DISPLAY="$XVFB_DISPLAY"
    if ! xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
      echo "[run] starting Xvfb on $DISPLAY ($SCREEN)..."
      Xvfb "$DISPLAY" -screen 0 "$SCREEN" -nolisten tcp >/tmp/gt-auto-xvfb.log 2>&1 &
      sleep 1.5
    fi
  fi
  if ! xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
    echo "[error] X display $DISPLAY is not available" >&2
    exit 1
  fi
  echo "[run] mode: headed on DISPLAY=$DISPLAY (window $GT_WINDOW_SIZE)"
fi

BIN="${GT_BROWSER_BIN:-$(command -v chromium || command -v chromium-browser || command -v google-chrome || true)}"
if [ -z "$BIN" ]; then
  echo "[error] No Chromium/Chrome binary found (set GT_BROWSER_BIN)" >&2
  exit 1
fi
export GT_BROWSER_BIN="$BIN"

export GT_LOOP_COUNT="$LOOP_COUNT"
if [ -n "$REST_MINUTES" ]; then export GT_REST_MINUTES="$REST_MINUTES"; fi

mkdir -p logs
LOG="logs/run_$(date +%Y%m%d_%H%M%S).log"
echo "[run] browser: $BIN | loop: $GT_LOOP_COUNT | log: $LOG"

set +e
"$PY" -u github_signup.py 2>&1 | tee "$LOG"
rc=${PIPESTATUS[0]}
exit "$rc"
