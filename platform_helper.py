#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OS / environment helpers shared by the emulator flow.

Supported environments:
  - windows             (native Windows Chrome/Edge/Chromium)
  - linux               (local Linux desktop / Xvfb)
  - instabox            (InstaBox Linux sandbox)
  - railway             (Railway Linux container / sandbox)

Each environment also has its own bootstrap helper script under ``helpers/``:
  helpers/windows.ps1
  helpers/linux.sh
  helpers/instabox_railway.sh

The functions here only deal with browser/profile discovery and launching the
CDP browser that hosts the AI Studio virtual Android applet.  Secrets/passwords
never live here.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Optional

DEFAULT_CDP_URL = os.environ.get(
    "GT_EMULATOR_CDP_URL", "http://127.0.0.1:9222"
).strip()
DEFAULT_CDP_PORT = 9222
DEFAULT_APPLET_ID = os.environ.get(
    "GT_EMULATOR_APPLET_ID", "85458b3c-1640-4e81-b66b-decf35ef5151"
).strip()
DEFAULT_APPLET_URL = os.environ.get(
    "GT_EMULATOR_APPLET_URL",
    f"https://aistudio.google.com/apps/{DEFAULT_APPLET_ID}"
    "?fullscreenApplet=true&showAssistant=true&showPreview=true",
).strip()


def _log(msg, log=None):
    (log or (lambda *a, **k: print(*a, flush=True)))(msg)


def is_windows() -> bool:
    return os.name == "nt" or sys.platform.startswith("win")


def _env_has_prefix(prefix: str) -> bool:
    return any(k.startswith(prefix) for k in os.environ)


def is_instabox() -> bool:
    if is_windows():
        return False
    host = socket.gethostname().lower()
    if host.startswith("instabox-") or "instabox" in host:
        return True
    if _env_has_prefix("INSTABOX"):
        return True
    # InstaBox sandboxes ship /data/home/MACHINE.md and /data/workspace.
    if Path("/data/home/MACHINE.md").is_file() and Path("/data/workspace").is_dir():
        return True
    return False


def is_railway() -> bool:
    if is_windows():
        return False
    if _env_has_prefix("RAILWAY"):
        return True
    # Railway containers commonly expose these markers.
    if Path("/opt/railway").exists() or Path("/railway").exists():
        return True
    return False


def detect_environment() -> str:
    if is_windows():
        return "windows"
    if is_instabox():
        return "instabox"
    if is_railway():
        return "railway"
    return "linux"


def helper_script_for_env(env: Optional[str] = None) -> str:
    env = env or detect_environment()
    if env == "windows":
        return "helpers/windows.ps1"
    if env in ("instabox", "railway"):
        return "helpers/instabox_railway.sh"
    return "helpers/linux.sh"


def get_emulator_profile_dir(env: Optional[str] = None) -> str:
    override = os.environ.get("GT_EMULATOR_PROFILE_DIR", "").strip()
    if override:
        return override
    env = env or detect_environment()
    if env == "windows":
        base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
        return os.path.join(base, "gt-auto", "aist_profile")
    if env == "instabox":
        # Keep the existing profile (Google login) used by previous runs.
        return "/tmp/aist_profile"
    if env == "railway":
        return os.path.join(
            os.environ.get("GT_WORKDIR", "/opt/gt-auto"), ".aist_profile"
        )
    return os.path.join(os.path.expanduser("~"), ".gt-auto", "aist_profile")


def _windows_browser_candidates():
    roots = [
        os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
        os.environ.get("LOCALAPPDATA", ""),
    ]
    rels = [
        r"Google\Chrome\Application\chrome.exe",
        r"Microsoft\Edge\Application\msedge.exe",
        r"Chromium\Application\chrome.exe",
        r"BraveSoftware\Brave-Browser\Application\brave.exe",
    ]
    for root in roots:
        if not root:
            continue
        for rel in rels:
            yield os.path.join(root, rel)


def find_browser_exe(env: Optional[str] = None) -> Optional[str]:
    for var in ("GT_EMULATOR_BROWSER", "GT_BROWSER_BIN"):
        v = os.environ.get(var, "").strip()
        if v and (os.path.isfile(v) or shutil.which(v)):
            return v if os.path.isfile(v) else shutil.which(v)
    env = env or detect_environment()
    if env == "windows":
        for p in _windows_browser_candidates():
            if os.path.isfile(p):
                return p
        for name in ("chrome.exe", "msedge.exe", "chromium.exe", "brave.exe"):
            w = shutil.which(name)
            if w:
                return w
        return None
    # Linux / cloud
    names = (
        "chromium",
        "chromium-browser",
        "google-chrome",
        "google-chrome-stable",
        "chrome",
    )
    for name in names:
        w = shutil.which(name)
        if w:
            return w
    for p in (
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/snap/bin/chromium",
    ):
        if os.path.isfile(p):
            return p
    return None


def cdp_available(cdp_url: str = DEFAULT_CDP_URL, timeout: float = 2.5) -> bool:
    try:
        with urllib.request.urlopen(
            cdp_url.rstrip("/") + "/json/version", timeout=timeout
        ) as r:
            return bool(json.loads(r.read().decode("utf-8", "replace")))
    except Exception:
        return False


def browser_flags(env: Optional[str] = None, profile_dir: Optional[str] = None,
                  port: int = DEFAULT_CDP_PORT, start_url: Optional[str] = None):
    env = env or detect_environment()
    profile_dir = profile_dir or get_emulator_profile_dir(env)
    flags = [
        f"--user-data-dir={profile_dir}",
        f"--remote-debugging-port={port}",
        "--remote-allow-origins=*",
        "--no-first-run",
        "--no-default-browser-check",
        "--password-store=basic",
    ]
    if env == "windows":
        # Keep GPU/video available on Windows; add only light stability flags.
        flags += ["--disable-background-timer-throttling"]
    elif env in ("instabox", "railway"):
        flags += [
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--disable-setuid-sandbox",
        ]
    else:
        # Local Linux desktop/Xvfb; --no-sandbox is needed for root/container.
        flags += ["--no-sandbox", "--disable-gpu"]
    if start_url:
        flags.append(start_url)
    return flags


def launch_emulator_browser(
    cdp_url: str = DEFAULT_CDP_URL,
    profile_dir: Optional[str] = None,
    start_url: Optional[str] = None,
    env: Optional[str] = None,
    log=None,
    wait_timeout: float = 30.0,
) -> bool:
    """Launch the CDP browser hosting the AI Studio applet if not reachable."""
    env = env or detect_environment()
    if cdp_available(cdp_url):
        _log(f"[platform] emulator CDP already running ({env}): {cdp_url}", log)
        return True
    try:
        port = int(re.search(r":(\d+)", cdp_url).group(1))
    except Exception:
        port = DEFAULT_CDP_PORT
    exe = find_browser_exe(env)
    if not exe:
        _log(
            f"[platform] browser pawa jayni ({env}); GT_EMULATOR_BROWSER set korun.",
            log,
        )
        return False
    profile_dir = profile_dir or get_emulator_profile_dir(env)
    try:
        os.makedirs(profile_dir, exist_ok=True)
    except Exception:
        pass
    start_url = start_url or DEFAULT_APPLET_URL
    cmd = [exe] + browser_flags(
        env=env, profile_dir=profile_dir, port=port, start_url=start_url
    )
    _log(
        f"[platform] starting emulator browser ({env}) on port {port}, profile={profile_dir}",
        log,
    )
    kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if env == "windows":
        try:
            kwargs["creationflags"] = (
                getattr(subprocess, "DETACHED_PROCESS", 0)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            )
        except Exception:
            pass
    else:
        kwargs["start_new_session"] = True
        # On Linux/cloud a DISPLAY is needed for headed Chromium (WebRTC video).
        if env in ("instabox", "railway", "linux") and not os.environ.get("DISPLAY"):
            kwargs["env"] = dict(os.environ)
            kwargs["env"].setdefault("DISPLAY", ":99")
    try:
        subprocess.Popen(cmd, **kwargs)
    except Exception as e:
        _log(f"[platform] emulator browser launch fail: {type(e).__name__}: {e}", log)
        return False
    t0 = time.time()
    while time.time() - t0 < wait_timeout:
        if cdp_available(cdp_url):
            _log(f"[platform] emulator CDP ready: {cdp_url}", log)
            return True
        time.sleep(1.0)
    _log(
        f"[platform] CDP port {port} {int(wait_timeout)}s er moddhe asheni; "
        f"helper script chalate paren: {helper_script_for_env(env)}",
        log,
    )
    return False


if __name__ == "__main__":
    env = detect_environment()
    print("os:", platform.system(), platform.release())
    print("environment:", env)
    print("helper:", helper_script_for_env(env))
    print("profile_dir:", get_emulator_profile_dir(env))
    print("browser:", find_browser_exe(env))
    print("cdp_available:", cdp_available())
