#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitHub mobile-web signup + classic PAT flow on the AI Studio virtual phone.

This is the emulator counterpart of the desktop GitHub phase.  The desktop
IP is blocked by DataDome, but the Android Chrome inside the AI Studio virtual
device can open GitHub normally.  This module drives that phone with
``emulator_phone.VirtualPhone`` (OCR + real taps/swipes) to:

  1. open ``https://github.com/signup`` in Android Chrome,
  2. fill email / password / username and submit,
  3. wait for the launch-code screen and get the 8-digit code through the
     caller-supplied ``launch_code_reader`` (desktop Proton inbox tab),
  4. enter the code, sign in with the new account,
  5. create a classic PAT with only the ``codespace`` scope and
     ``No expiration``,
  6. read the displayed token from the screen, validate it through the GitHub
     API (OCR ambiguity brute-force like the manual run), and save it through
     the caller callback.

The module is intentionally independent from the giant legacy script except
for optional ``core`` hooks passed by the caller.  It can be used by
``github_signup.py`` / ``flow.runner`` as an automatic fallback.
"""

from __future__ import annotations

import json
import os
import random
import re
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Optional

from PIL import Image

from emulator_phone import VirtualPhone, DEFAULT_CDP_URL, DEFAULT_APPLET_URL

try:
    import pytesseract
except Exception:  # pragma: no cover
    pytesseract = None


class PhoneFlowError(RuntimeError):
    pass


class PhoneBlockedError(PhoneFlowError):
    """GitHub signup is blocked / did not load on the phone as well."""


# ---------------------------------------------------------------------------
# logging / OCR helpers
# ---------------------------------------------------------------------------
_DEFAULT_LOG = lambda *a, **k: print(*a, flush=True)


def _compact(text: str) -> str:
    return " ".join((text or "").split())


def _words(ph: VirtualPhone, img: Optional[Image.Image] = None):
    return ph.ocr_words(img or ph.screenshot())


def _text(ph: VirtualPhone, img: Optional[Image.Image] = None) -> str:
    return _compact(ph.ocr_text(img or ph.screenshot()))


def _wait_any(
    ph: VirtualPhone,
    patterns,
    timeout: float = 40.0,
    interval: float = 1.5,
    log=_DEFAULT_LOG,
):
    """Wait until OCR text matches any regex in patterns.

    Returns ``(matched_pattern, text, img, words)`` or ``(None, text, img, words)``.
    """
    rx = [re.compile(p, re.I) for p in patterns]
    t0 = time.time()
    last_text, last_img, last_words = "", None, []
    while time.time() - t0 < timeout:
        img = ph.screenshot()
        words = ph.ocr_words(img)
        text = _compact(" ".join(w["text"] for w in words))
        last_text, last_img, last_words = text, img, words
        for pat, r in zip(patterns, rx):
            if r.search(text):
                return pat, text, img, words
        time.sleep(interval)
    return None, last_text, last_img, last_words


def _find_line(words, pattern, regex=False, min_conf=20):
    rx = re.compile(pattern, re.I) if regex else None
    lines = {}
    for w in words or []:
        if w.get("conf", 0) >= min_conf:
            lines.setdefault(w.get("line"), []).append(w)
    for _key, ws in sorted(lines.items(), key=lambda kv: min(x["cy"] for x in kv[1])):
        ws = sorted(ws, key=lambda x: x["cx"])
        txt = " ".join(x["text"] for x in ws)
        hit = bool(rx.search(txt)) if rx else (pattern.lower() in txt.lower())
        if hit:
            x0 = min(x["x"] for x in ws)
            x1 = max(x["x"] + x["w"] for x in ws)
            y0 = min(x["y"] for x in ws)
            y1 = max(x["y"] + x["h"] for x in ws)
            return {
                "text": txt,
                "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0,
                "cx": (x0 + x1) / 2.0, "cy": (y0 + y1) / 2.0,
                "words": ws,
            }
    # single-word fallback
    for w in words or []:
        if w.get("conf", 0) < min_conf:
            continue
        hit = bool(rx.search(w["text"])) if rx else (pattern.lower() in w["text"].lower())
        if hit:
            return {
                "text": w["text"], "x": w["x"], "y": w["y"],
                "w": w["w"], "h": w["h"], "cx": w["cx"], "cy": w["cy"],
                "words": [w],
            }
    return None


def _tap_line(ph: VirtualPhone, line, dy: float = 0.0, wait: float = 0.8):
    ph.tap_px(line["cx"], line["cy"] + dy, wait=wait)


def _ensure_chrome(ph: VirtualPhone, log=_DEFAULT_LOG):
    """Bring Android Chrome to foreground and dismiss first-run dialogs."""
    img = ph.screenshot()
    words = ph.ocr_words(img)
    txt = _compact(" ".join(w["text"] for w in words))
    log(f"[phone] current screen: {txt[:120]}")

    for label in ("Use without an account", "No thanks"):
        if label.lower() in txt.lower():
            m = _find_line(words, label)
            if m:
                _tap_line(ph, m, wait=1.8)
                time.sleep(1.0)
                img = ph.screenshot()
                words = ph.ocr_words(img)
                txt = _compact(" ".join(w["text"] for w in words))

    launcher_markers = ("Hello, World", "Hello World", "Gmail", "Photos", "YouTube")
    if any(k in txt for k in launcher_markers) and "Chrome" not in txt:
        ph.go_home()
        time.sleep(1.2)
        ph.tap_norm(0.591, 0.823, wait=3.0)
        time.sleep(1.5)
        img = ph.screenshot()
        words = ph.ocr_words(img)
        txt = _compact(" ".join(w["text"] for w in words))
        log(f"[phone] after Chrome icon: {txt[:120]}")
        if "Use without an account" in txt:
            m = _find_line(words, "Use without an account")
            if m:
                _tap_line(ph, m, wait=1.8)
                time.sleep(1.0)
                img = ph.screenshot()
                words = ph.ocr_words(img)
                txt = _compact(" ".join(w["text"] for w in words))
        if "No thanks" in txt:
            m = _find_line(words, "No thanks")
            if m:
                _tap_line(ph, m, wait=1.6)
                time.sleep(1.0)
                img = ph.screenshot()
                words = ph.ocr_words(img)
                txt = _compact(" ".join(w["text"] for w in words))
        if "No thanks" in txt:
            m = _find_line(words, "No thanks")
            if m:
                _tap_line(ph, m, wait=1.5)


def _open_url(ph: VirtualPhone, url: str, log=_DEFAULT_LOG, wait_after: float = 1.2):
    _ensure_chrome(ph, log=log)
    # Android Chrome omnibox sits near the top; tap, select-all, type, Enter.
    ph.tap_px(250, 65, wait=1.0)
    try:
        ph.clear_field()
    except Exception:
        pass
    ph.type_text(url, delay_ms=45)
    time.sleep(0.4)
    ph.press("Enter", wait=wait_after)
    time.sleep(1.0)


def _hide_keyboard(ph: VirtualPhone):
    try:
        ph.press("Escape", wait=0.6)
    except Exception:
        pass


def _swipe_up(ph: VirtualPhone, amount: float = 0.5, wait: float = 1.0):
    # Finger moves up -> page scrolls down.
    ph.swipe_norm(0.5, 0.82, 0.5, max(0.12, 0.82 - amount), duration=0.38, wait=wait)


def _scroll_until(ph, predicate, max_swipes=8, amount=0.45, wait=0.9):
    """Swipe down the page until predicate(words, text) is truthy.

    Returns (img, words, text) if found, otherwise last state.
    """
    img = ph.screenshot()
    words = ph.ocr_words(img)
    text = _compact(" ".join(w["text"] for w in words))
    for _ in range(max_swipes):
        if predicate(words, text):
            return img, words, text
        _swipe_up(ph, amount=amount, wait=wait)
        time.sleep(0.4)
        img = ph.screenshot()
        words = ph.ocr_words(img)
        text = _compact(" ".join(w["text"] for w in words))
    return img, words, text


# ---------------------------------------------------------------------------
# emulator browser bootstrap
# ---------------------------------------------------------------------------
def emulator_cdp_available(cdp_url: str = DEFAULT_CDP_URL) -> bool:
    try:
        with urllib.request.urlopen(cdp_url.rstrip("/") + "/json/version", timeout=2.5) as r:
            return bool(json.loads(r.read().decode("utf-8", "replace")))
    except Exception:
        return False


def ensure_emulator_browser(cdp_url: str = DEFAULT_CDP_URL, log=_DEFAULT_LOG) -> bool:
    """Launch the Chromium that hosts the AI Studio applet if it is not running."""
    if emulator_cdp_available(cdp_url):
        return True
    try:
        port = int(re.search(r":(\d+)", cdp_url).group(1))
    except Exception:
        port = 9222
    exe = (
        os.environ.get("GT_BROWSER_BIN")
        or next(
            (p for p in ("/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome") if os.path.exists(p)),
            None,
        )
    )
    if not exe:
        log("[phone] emulator Chromium binary pawa jayni.")
        return False
    cmd = [
        exe,
        "--user-data-dir=/tmp/aist_profile",
        f"--remote-debugging-port={port}",
        "--remote-allow-origins=*",
        "--no-first-run",
        "--no-default-browser-check",
        "--password-store=basic",
        "--no-sandbox",
        "--disable-gpu",
        "about:blank",
    ]
    log(f"[phone] Chromium remote-debugging port {port} bondho; applet browser launch korchi...")
    try:
        subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as e:
        log(f"[phone] emulator browser launch fail: {e}")
        return False
    t0 = time.time()
    while time.time() - t0 < 25:
        if emulator_cdp_available(cdp_url):
            return True
        time.sleep(1.0)
    return False


# ---------------------------------------------------------------------------
# GitHub mobile signup
# ---------------------------------------------------------------------------
def _fill_github_signup_form(ph: VirtualPhone, email: str, password: str, username: str, log=_DEFAULT_LOG):
    # Start from the top of the signup page.
    ph.swipe_norm(0.5, 0.28, 0.5, 0.88, duration=0.35, wait=0.8)
    img = ph.screenshot()
    words = ph.ocr_words(img)
    text = _compact(" ".join(w["text"] for w in words))
    if "Sign up for GitHub" not in text and "Create your free account" not in text:
        # Some page variants load slower; pull top once more and recheck.
        time.sleep(2.0)
        img = ph.screenshot()
        words = ph.ocr_words(img)
        text = _compact(" ".join(w["text"] for w in words))
    if "Access is temporarily restricted" in text or "temporarily restricted" in text:
        raise PhoneBlockedError("GitHub phone page-eo temporarily restricted dekha jacche.")

    # --- Email ---
    m = _find_line(words, r"^Email\b", regex=True)
    if m:
        tap_y = m["cy"] + 46
        log(f"[phone][github] Email label y={m['cy']:.0f}; field y={tap_y:.0f}")
        ph.tap_px(270, tap_y, wait=1.2)
    else:
        ph.tap_px(270, 828, wait=1.2)
    ph.type_text(email, delay_ms=55)
    _hide_keyboard(ph)
    time.sleep(0.4)

    # --- Password ---
    img = ph.screenshot()
    words = ph.ocr_words(img)
    m = _find_line(words, r"^Password\b", regex=True)
    if m:
        tap_y = m["cy"] + 46
        log(f"[phone][github] Password label y={m['cy']:.0f}; field y={tap_y:.0f}")
        ph.tap_px(270, tap_y, wait=1.2)
    else:
        ph.tap_px(270, 935, wait=1.2)
    ph.type_text(password, delay_ms=95)
    _hide_keyboard(ph)
    time.sleep(0.4)

    # --- Username (usually below the fold after keyboard hides) ---
    def _has_username_field(ws, txt):
        return bool(_find_line(ws, r"^Username\b", regex=True))

    img, words, text = _scroll_until(ph, _has_username_field, max_swipes=4, amount=0.32)
    m = _find_line(words, r"^Username\b", regex=True)
    if m:
        # In the filled-form layout the label is ~45px above the input.
        tap_y = m["cy"] + 46
        log(f"[phone][github] Username label y={m['cy']:.0f}; field y={tap_y:.0f}")
        ph.tap_px(270, tap_y, wait=1.2)
    else:
        ph.tap_px(270, 660, wait=1.2)
    ph.type_text(username, delay_ms=70)
    _hide_keyboard(ph)
    time.sleep(0.5)

    # verify the filled values briefly on screen (OCR may miss dots, so log only)
    img = ph.screenshot()
    words = ph.ocr_words(img)
    txt = _compact(" ".join(w["text"] for w in words))
    log(f"[phone][github] form OCR: {txt[:240]}")

    # --- Create account button ---
    def _has_create(ws, txt):
        return bool(_find_line(ws, r"Create account", regex=True))

    img, words, txt = _scroll_until(ph, _has_create, max_swipes=6, amount=0.42)
    m = _find_line(words, r"Create account", regex=True)
    if not m:
        # fallback button position from the manual run
        log("[phone][github] Create account OCR miss; tapping fallback (270, 963)")
        ph.tap_px(270, 963, wait=1.2)
    else:
        log(f"[phone][github] Create account at ({m['cx']:.0f},{m['cy']:.0f})")
        _tap_line(ph, m, wait=1.2)
    time.sleep(1.5)


def _submit_signup_and_wait_code(ph: VirtualPhone, log=_DEFAULT_LOG, timeout: float = 45.0):
    """Wait for the email-code screen after Create account.

    Returns the OCR text on the code screen.  Raises PhoneBlockedError for
    DataDome/restricted and PhoneFlowError for form errors.
    """
    patterns = [
        r"Confirm your email address",
        r"Enter code",
        r"We have sent a code",
        r"temporarily restricted",
        r"Access is temporarily restricted",
        r"error creating your account",
        r"Something went wrong",
    ]
    pat, text, img, words = _wait_any(ph, patterns, timeout=timeout, interval=1.5, log=log)
    if pat is None:
        raise PhoneFlowError(f"GitHub phone signup-er por code screen asheni. OCR: {text[:240]}")
    if "temporarily restricted" in pat.lower() or "temporarily restricted" in text.lower():
        raise PhoneBlockedError("GitHub phone signup DataDome-restricted.")
    if pat in (r"error creating your account", r"Something went wrong"):
        raise PhoneFlowError(f"GitHub phone signup form error: {text[:240]}")
    log(f"[phone][github] code screen ready: {text[:160]}")
    return text


def _enter_launch_code(ph: VirtualPhone, code: str, log=_DEFAULT_LOG):
    # First OTP box: at top layout (no keyboard) it is around (50, 743);
    # when the numeric keyboard is open the page scrolls and it moves up.
    img = ph.screenshot()
    words = ph.ocr_words(img)
    txt = _compact(" ".join(w["text"] for w in words))
    if "Confirm your email address" in txt or "We have sent a code" in txt:
        ph.tap_px(50, 743, wait=0.8)
    else:
        ph.tap_px(50, 394, wait=0.8)
    ph.type_text(str(code), delay_ms=110)
    time.sleep(0.8)
    img = ph.screenshot()
    words = ph.ocr_words(img)
    txt = _compact(" ".join(w["text"] for w in words))
    log(f"[phone][github] code typed OCR: {txt[:180]}")

    # Continue button sits above the numeric keyboard.
    cont = _find_line(words, r"^Continue$", regex=True)
    if cont:
        log(f"[phone][github] Continue at ({cont['cx']:.0f},{cont['cy']:.0f})")
        _tap_line(ph, cont, wait=1.2)
    else:
        # s7 (keyboard open) has Continue at y=511; s1 (no keyboard) at y=825.
        tap_y = 511 if "Enter code" in txt and _find_line(words, r"Enter code") and _find_line(words, r"Enter code")["cy"] < 500 else 825
        ph.tap_px(270, tap_y, wait=1.2)
    time.sleep(3.0)


def _phone_login(ph: VirtualPhone, username: str, password: str, log=_DEFAULT_LOG):
    """Sign in on mobile login page if signup didn't auto-login."""
    img = ph.screenshot()
    words = ph.ocr_words(img)
    txt = _compact(" ".join(w["text"] for w in words))
    if "Sign in to GitHub" not in txt and "Sign in" not in txt:
        return
    log("[phone][github] sign-in page e ashechi; username+password diye login korchi...")
    # Username field is focused by default in mobile login page; tap it if not.
    m = _find_line(words, r"Username or email", regex=True)
    if m:
        ph.tap_px(270, m["cy"] + 36, wait=0.8)
    else:
        ph.tap_px(270, 489, wait=0.8)
    _hide_keyboard(ph)
    ph.tap_px(270, 489, wait=0.8) if m else None
    try:
        ph.clear_field()
    except Exception:
        pass
    ph.type_text(username, delay_ms=75)
    _hide_keyboard(ph)
    time.sleep(0.5)

    img = ph.screenshot()
    words = ph.ocr_words(img)
    m = _find_line(words, r"^Password$", regex=True)
    if m:
        ph.tap_px(270, m["cy"] + 46, wait=1.0)
    else:
        ph.tap_px(270, 591, wait=1.0)
    ph.type_text(password, delay_ms=100)
    _hide_keyboard(ph)
    time.sleep(0.5)

    img = ph.screenshot()
    words = ph.ocr_words(img)
    signin = _find_line(words, r"^Sign in$", regex=True)
    if not signin:
        # Choose the bottom-most exact "sign in" label (button, not page heading).
        cands = [w for w in words if w.get("text", "").strip().lower() == "sign in"]
        if cands:
            w = max(cands, key=lambda x: x["cy"])
            signin = {"cx": w["cx"], "cy": w["cy"]}
    if signin:
        _tap_line(ph, signin, wait=1.2)
    else:
        ph.tap_px(270, 680, wait=1.2)
    time.sleep(6.0)
    img = ph.screenshot()
    txt = _compact(ph.ocr_text(img))
    log(f"[phone][github] after sign-in OCR: {txt[:180]}")


def _open_token_new_page(ph: VirtualPhone, log=_DEFAULT_LOG, timeout: float = 45.0):
    _open_url(ph, "github.com/settings/tokens/new", log=log, wait_after=1.0)
    pat, text, img, words = _wait_any(
        ph,
        [r"New personal access token", r"Tokens \(classic\)", r"Sign in to GitHub"],
        timeout=timeout,
        interval=1.8,
        log=log,
    )
    if pat is None:
        raise PhoneFlowError(f"Token page load hoyni. OCR: {text[:240]}")
    if "Sign in to GitHub" in text:
        raise PhoneFlowError("Token page-e login page dekhacche; login fail hoyeche.")
    if "New personal access token" not in text:
        # Page can be scrolled; still on tokens page, scroll up to top.
        ph.swipe_norm(0.5, 0.25, 0.5, 0.88, duration=0.35, wait=0.8)
        text = _compact(ph.ocr_text())
    return img, words, text


def _create_classic_token(
    ph: VirtualPhone,
    note: str,
    log=_DEFAULT_LOG,
):
    img, words, text = _open_token_new_page(ph, log=log)
    img = ph.screenshot()
    words = ph.ocr_words(img)

    # --- Note ---
    note_line = _find_line(words, r"^Note$", regex=True)
    if note_line:
        # Note input is right under the label (label at ~815; input center ~815? on mobile
        # the blue-bordered input actually starts ~40px below the label centre).
        ph.tap_px(270, note_line["cy"] + 38, wait=1.0)
    else:
        ph.tap_px(270, 816, wait=1.0)
    _hide_keyboard(ph)
    try:
        ph.clear_field()
    except Exception:
        pass
    ph.type_text(note, delay_ms=50)
    _hide_keyboard(ph)
    time.sleep(0.5)

    # --- Expiration -> No expiration ---
    img = ph.screenshot()
    words = ph.ocr_words(img)
    # Dropdown currently shows "30 days (...)"; find text ending/containing 'days'.
    exp = _find_line(words, r"\bdays?\b|\bNo expiration\b", regex=True)
    if exp is None:
        exp = _find_line(words, "Expiration")
    if exp:
        log(f"[phone][token] expiration dropdown at ({exp['cx']:.0f},{exp['cy']:.0f})")
        _tap_line(ph, exp, dy=0, wait=1.0)
    else:
        ph.tap_px(150, 950, wait=1.0)
    img = ph.screenshot()
    words = ph.ocr_words(img)
    noexp = _find_line(words, r"No expiration", regex=True)
    if noexp is None:
        # menu might need a small scroll
        img, words, txt = _scroll_until(
            ph, lambda ws, t: bool(_find_line(ws, r"No expiration", regex=True)),
            max_swipes=3, amount=0.25,
        )
        noexp = _find_line(words, r"No expiration", regex=True)
    if noexp is None:
        raise PhoneFlowError("Expiration menu-e 'No expiration' pawa jayni.")
    log(f"[phone][token] tapping No expiration at ({noexp['cx']:.0f},{noexp['cy']:.0f})")
    _tap_line(ph, noexp, wait=1.2)
    time.sleep(0.6)

    # --- Select codespace scope ---
    def _codespace_word(ws, txt):
        for w in ws:
            if w.get("conf", 0) >= 20 and w["text"].strip().lower() == "codespace":
                return w
        return None

    img, words, txt = _scroll_until(ph, _codespace_word, max_swipes=14, amount=0.42)
    cs_word = _codespace_word(words, txt)
    if cs_word is None:
        raise PhoneFlowError("Scope list-e 'codespace' option pawa jayni.")
    log(f"[phone][token] codespace scope found at ({cs_word['cx']:.0f},{cs_word['cy']:.0f})")

    # Checkbox square is at x~42 on the 540-wide frame; verify selection by pixel colour.
    def _is_checked(im):
        try:
            # Sample a few pixels around the checkbox centre.
            px = im.convert("RGB")
            for dx, dy in ((0, 0), (-2, 0), (2, 0), (0, -2), (0, 2)):
                r, g, b = px.getpixel((42 + dx, int(cs_word["cy"]) + dy))
                if b > 150 and b - r > 35:
                    return True
            return False
        except Exception:
            return False

    tapped = False
    for attempt in range(3):
        im0 = ph.screenshot()
        if _is_checked(im0):
            log("[phone][token] codespace checkbox already checked.")
            tapped = True
            break
        # tap the checkbox itself first, then the label if needed
        ph.tap_px(42 if attempt % 2 == 0 else cs_word["cx"], cs_word["cy"], wait=0.7)
        time.sleep(0.3)
        if _is_checked(ph.screenshot()):
            tapped = True
            break
    if not tapped:
        log("[phone][token] warning: checkbox colour verify kora gelo na; agiye jacchi...")

    # --- Generate token ---
    img, words, txt = _scroll_until(
        ph,
        lambda ws, t: bool(_find_line(ws, r"Generate token", regex=True)),
        max_swipes=10,
        amount=0.42,
    )
    gen = _find_line(words, r"Generate token", regex=True)
    if gen is None:
        raise PhoneFlowError("Generate token button pawa jayni.")
    log(f"[phone][token] Generate token at ({gen['cx']:.0f},{gen['cy']:.0f})")
    _tap_line(ph, gen, wait=2.0)

    # New token is displayed on the tokens list page.
    pat, text, img, words = _wait_any(
        ph,
        [r"Make sure to copy your personal access token", r"Personal access tokens \(classic\)", r"Tokens you have generated"],
        timeout=40.0,
        interval=1.8,
        log=log,
    )
    if pat is None:
        raise PhoneFlowError(f"Token generate hoyni mone hocche. OCR: {text[:240]}")
    time.sleep(2.0)
    # Wait a moment until a ghp_ fragment appears in OCR (token box may lazy render).
    t0 = time.time()
    while time.time() - t0 < 20:
        txt = _compact(ph.ocr_text())
        if "ghp_" in txt or "ghp" in txt.lower():
            break
        time.sleep(1.2)
    return ph.screenshot()


# ---------------------------------------------------------------------------
# token reading + validation
# ---------------------------------------------------------------------------
_CONFUSABLE = {
    "0": ("o", "O"),
    "o": ("0", "O"),
    "O": ("0", "o"),
    "1": ("l", "I", "i"),
    "l": ("1", "I", "i"),
    "I": ("l", "1", "i"),
    "i": ("l", "1", "I"),
    "5": ("S", "s"),
    "S": ("5", "s"),
    "s": ("S", "5"),
    "8": ("B",),
    "B": ("8",),
    "2": ("Z", "z"),
    "Z": ("2", "z"),
    "z": ("2", "Z"),
    "6": ("G", "b"),
    "G": ("6",),
    "g": ("q", "9"),
    "q": ("g", "9"),
    "9": ("g", "q"),
    "u": ("v",),
    "v": ("u",),
    "c": ("C",),
    "C": ("c",),
    "w": ("W",),
    "W": ("w",),
    "x": ("X",),
    "X": ("x",),
    "k": ("K",),
    "K": ("k",),
    "p": ("P",),
    "P": ("p",),
    "j": ("J",),
    "J": ("j",),
    "y": ("Y",),
    "Y": ("y",),
}


def _candidate_tokens_from_screenshot(img: Image.Image, log=_DEFAULT_LOG):
    """Read possible ghp_ token strings from the token page screenshot."""
    if pytesseract is None:
        raise PhoneFlowError("pytesseract missing; token OCR kora jabe na.")
    rgb = img.convert("RGB")
    W, H = rgb.size
    # The token row is in the green success card around y=900..1075 (540x1200).
    scale_h = H / 1200.0
    band = rgb.crop(
        (10, int(880 * scale_h), W - 10, min(H, int(1085 * scale_h)))
    )
    crops = [band]
    candidates = []
    seen = set()

    def add(s):
        s = (s or "").strip()
        s = re.sub(r"[^A-Za-z0-9_]", "", s)
        idx = s.find("ghp_")
        if idx >= 0:
            s = s[idx:idx + 40]
        if len(s) == 40 and s.startswith("ghp_") and s not in seen:
            seen.add(s)
            candidates.append(s)

    for crop in crops:
        big = crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS)
        for psm in (6, 11):
            try:
                raw = pytesseract.image_to_string(
                    big,
                    config=f"--psm {psm} -c tessedit_char_whitelist=ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
                )
            except Exception:
                continue
            compact = re.sub(r"\s+", "", raw)
            for m in re.finditer(r"ghp_?[A-Za-z0-9_]{15,}", compact):
                frag = m.group(0)
                if frag.startswith("ghp") and not frag.startswith("ghp_"):
                    frag = "ghp_" + frag[3:]
                add(frag)
            for line in raw.splitlines():
                line = re.sub(r"\s+", "", line)
                if "ghp" in line.lower():
                    if line.lower().startswith("ghp") and not line.startswith("ghp_"):
                        line = "ghp_" + line[3:]
                    add(line)
    log(f"[phone][token] OCR candidates: {[c[:12] + '...' + c[-4:] for c in candidates[:5]]} ({len(candidates)})")
    return candidates


def _api_check_token(token: str, username: Optional[str] = None, timeout: float = 10.0):
    try:
        req = urllib.request.Request(
            "https://api.github.com/user",
            headers={
                "Authorization": f"token {token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "phone-token-check",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            scopes = (resp.headers.get("x-oauth-scopes") or "").lower()
            data = json.loads(resp.read().decode("utf-8", "replace"))
        login = str(data.get("login") or "")
        ok_login = (not username) or login.lower() == str(username).lower()
        scope_set = {s.strip() for s in scopes.split(",") if s.strip()}
        ok_scope = ("codespace" in scope_set) or ("codespace:secrets" in scope_set)
        if status == 200 and ok_login:
            return True, login, scope_set
    except Exception:
        pass
    return False, "", set()


def validate_token_candidates(candidates, username=None, log=_DEFAULT_LOG, budget=3500):
    """Try OCR candidates + confusable variants against GET /user."""
    tried = set()
    tried_lock = __import__("threading").Lock()

    def test(tok):
        with tried_lock:
            if tok in tried:
                return None
            tried.add(tok)
        ok, login, scopes = _api_check_token(tok, username=username)
        if ok:
            return tok, login, scopes
        return None

    def test_batch(batch):
        if not batch:
            return None
        # Small parallel batch; invalid tokens typically don't hit rate limits.
        with ThreadPoolExecutor(max_workers=min(8, len(batch))) as ex:
            futs = [ex.submit(test, t) for t in batch]
            for fut in as_completed(futs):
                try:
                    res = fut.result()
                except Exception:
                    res = None
                if res:
                    for f in futs:
                        f.cancel()
                    return res
        return None

    # 1) direct candidates (usually enough when OCR is clean)
    for tok in candidates:
        res = test(tok)
        if res:
            return res
    if not candidates:
        return None

    bases = [c for c in candidates if len(c) == 40 and c.startswith("ghp_")]
    if not bases:
        return None

    from itertools import combinations, product

    for base in bases[:3]:
        amb_positions = []
        for i, ch in enumerate(base):
            alts = _CONFUSABLE.get(ch)
            if alts:
                amb_positions.append((i, alts))
        max_k = min(4, len(amb_positions), 5)
        count = 0
        for k in range(1, max_k + 1):
            batch = []
            for combo in combinations(amb_positions, k):
                choices = [c[1] for c in combo]
                for repl in product(*choices):
                    chars = list(base)
                    for (idx, _alts), newch in zip(combo, repl):
                        chars[idx] = newch
                    tok = "".join(chars)
                    count += 1
                    if count > budget:
                        break
                    batch.append(tok)
                    if len(batch) >= 24:
                        res = test_batch(batch)
                        if res:
                            return res
                        batch = []
                if count > budget:
                    break
                if batch and len(batch) >= 24:
                    res = test_batch(batch)
                    if res:
                        return res
                    batch = []
            if batch:
                res = test_batch(batch)
                if res:
                    return res
            if count > budget:
                return None
    return None


# ---------------------------------------------------------------------------
# orchestration
# ---------------------------------------------------------------------------
def emulator_github_signup_and_token(
    proton_email: str,
    password: str,
    username: str,
    launch_code_reader: Callable[[], str],
    token_save_callback: Optional[Callable[[str, str, str], None]] = None,
    log=_DEFAULT_LOG,
    cdp_url: str = DEFAULT_CDP_URL,
):
    """Run the phone GitHub signup -> login -> PAT flow.

    ``launch_code_reader`` must return the 8-digit launch code (typically
    ``wait_github_launch_code_in_proton_raw(port, proton_email=...)``).

    Returns dict: username, code, token, note, created_at.
    """
    if not ensure_emulator_browser(cdp_url=cdp_url, log=log):
        raise PhoneFlowError("Emulator Chromium CDP connect kora jayni.")
    ph = VirtualPhone(cdp_url=cdp_url, log=log).connect()
    try:
        _ensure_chrome(ph, log=log)
        log(f"[phone][github] {proton_email}: GitHub signup shuru (virtual Android phone)...")
        _open_url(ph, "github.com/signup", log=log)
        pat, txt, img, words = _wait_any(
            ph,
            [r"Sign up for GitHub", r"Create your free account", r"temporarily restricted"],
            timeout=45.0,
            interval=1.8,
            log=log,
        )
        if pat is None:
            raise PhoneFlowError(f"GitHub signup page load hoyni. OCR: {txt[:240]}")
        if "temporarily restricted" in txt.lower():
            raise PhoneBlockedError("GitHub phone signup restricted.")

        _fill_github_signup_form(ph, proton_email, password, username, log=log)
        _submit_signup_and_wait_code(ph, log=log)

        log("[phone][github] launch code Proton inbox theke nicchi...")
        code = str(launch_code_reader()).strip()
        if not re.fullmatch(r"\d{6,8}", code):
            raise PhoneFlowError(f"Launch code invalid dekhacche: {code!r}")
        log(f"[phone][github] launch code pawa gese: {code}")
        _enter_launch_code(ph, code, log=log)

        # After code: either directly logged in or redirected to login page.
        time.sleep(2.0)
        img = ph.screenshot()
        txt = _compact(ph.ocr_text(img))
        if "Sign in to GitHub" in txt or "Sign in" in txt and "successfully" in txt.lower():
            _phone_login(ph, username, password, log=log)
        elif "Sign in to GitHub" in txt:
            _phone_login(ph, username, password, log=log)

        created_at = time.strftime("%Y-%m-%d %H:%M:%S")
        note = f"codespace-token-{username}-{time.strftime('%m%d%H%M%S')}"
        log(f"[phone][token] classic token create korchi (note={note})...")
        token_img = _create_classic_token(ph, note, log=log)
        # Save debug screenshot without exposing token to stdout.
        try:
            token_img.save(f"/tmp/phone_token_{username}.png")
        except Exception:
            pass
        candidates = _candidate_tokens_from_screenshot(token_img, log=log)
        result = validate_token_candidates(candidates, username=username, log=log)
        if not result:
            raise PhoneFlowError(
                "Token screen theke valid ghp_ token extract/validate kora jayni; "
                f"screenshot: /tmp/phone_token_{username}.png"
            )
        token, login, scopes = result
        if "codespace" not in scopes and "codespace:secrets" not in scopes:
            raise PhoneFlowError(
                f"Token valid ({login}) kintu codespace scope nei: {sorted(scopes)}"
            )
        log(f"[phone][token] token valid: login={login}, scopes={sorted(scopes)}")
        if token_save_callback:
            token_save_callback(proton_email, username, token, note, created_at)
        return {
            "username": username,
            "code": code,
            "token": token,
            "note": note,
            "created_at": created_at,
            "login": login,
            "scopes": sorted(scopes),
        }
    finally:
        try:
            ph.close()
        except Exception:
            pass


if __name__ == "__main__":
    # Quick smoke import / availability print (no destructive action).
    print("phone_github module ready; cdp_available=", emulator_cdp_available())
