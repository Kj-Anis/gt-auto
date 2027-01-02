#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""End-to-end Proton Mail signup on the AI Studio virtual Android phone.

Steps: ensure Chrome open -> account.proton.me/signup -> Free plan -> fill
username / password / confirm -> submit -> solve drag captcha -> report state.
"""

from __future__ import annotations

import json
import re
import sys
import time

from emulator_phone import VirtualPhone
import emulator_captcha as ec

USERNAME = "paulsorav7611"
PASSWORD = "wasridpub1@"
SIGNUP_URL = "account.proton.me/signup"


def log(*a):
    print(*a, flush=True)


def get_text(ph, img=None):
    img = img or ph.screenshot()
    return img, ph.ocr_words(img)


def find(words, pattern, regex=False, min_conf=25):
    rx = re.compile(pattern, re.I) if regex else None
    lines = {}
    for w in words:
        if w["conf"] >= min_conf:
            lines.setdefault(w["line"], []).append(w)
    # merge lines and search
    for key in sorted(lines.keys(), key=lambda k: min(x["cy"] for x in lines[k])):
        ws = sorted(lines[key], key=lambda x: x["cx"])
        txt = " ".join(x["text"] for x in ws)
        hit = bool(rx.search(txt)) if regex else (pattern.lower() in txt.lower())
        if hit:
            x0 = min(x["x"] for x in ws); x1 = max(x["x"] + x["w"] for x in ws)
            y0 = min(x["y"] for x in ws); y1 = max(x["y"] + x["h"] for x in ws)
            return {"text": txt, "cx": (x0 + x1) / 2, "cy": (y0 + y1) / 2,
                    "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "words": ws}
    # single word fallback
    for w in words:
        if w["conf"] >= min_conf:
            hit = bool(rx.search(w["text"])) if regex else (pattern.lower() in w["text"].lower())
            if hit:
                return {"text": w["text"], "cx": w["cx"], "cy": w["cy"],
                        "x": w["x"], "y": w["y"], "w": w["w"], "h": w["h"], "words": [w]}
    return None


def tap_word(ph, img, words, pattern, regex=False, dy=0.0):
    m = find(words, pattern, regex=regex)
    if not m:
        return None
    ph.tap_norm(m["cx"] / img.width, (m["cy"] + dy) / img.height, wait=0.6)
    return m


def wait_text(ph, patterns, timeout=25, interval=1.8):
    """Poll screenshots until OCR text matches any pattern; returns (img, words, text)."""
    t0 = time.time()
    last = ("", [])
    while time.time() - t0 < timeout:
        img = ph.screenshot()
        words = ph.ocr_words(img)
        txt = " ".join(w["text"] for w in words)
        last = (txt, img, words)
        for p in patterns:
            if re.search(p, txt, re.I):
                return img, words, txt
        time.sleep(interval)
    return last[1], last[2], last[0]


def open_proton_signup(ph):
    """From wherever Chrome is, open account.proton.me/signup."""
    # Check current state first
    img = ph.screenshot()
    words = ph.ocr_words(img)
    txt = " ".join(w["text"] for w in words)
    log("[nav] current OCR:", txt[:140])

    # If Chrome is not in foreground or a chrome first-run dialog is present:
    if any(k in txt for k in ("Use without an account", "Welcome to Chrome", "No thanks",
                              "Hello, World", "Gmail", "Photos", "YouTube")):
        # Chrome welcome dialogs?
        if "Use without an account" in txt:
            m = find(words, "Use without an account")
            ph.tap_norm(m["cx"] / img.width, m["cy"] / img.height, wait=2.0)
            time.sleep(1.2)
            img = ph.screenshot(); words = ph.ocr_words(img)
            txt = " ".join(w["text"] for w in words)
        if "No thanks" in txt:
            m = find(words, "No thanks")
            ph.tap_norm(m["cx"] / img.width, m["cy"] / img.height, wait=2.0)
            time.sleep(1.2)
            img = ph.screenshot(); words = ph.ocr_words(img)
            txt = " ".join(w["text"] for w in words)
        # If still launcher (Hello, World app / Gmail icons), go home then tap Chrome icon
        if any(k in txt for k in ("Hello, World", "Gmail", "Photos", "YouTube")) and "Chrome" not in txt:
            ph.go_home()
            time.sleep(1.5)
            img = ph.screenshot(); words = ph.ocr_words(img)
            txt = " ".join(w["text"] for w in words)
            log("[nav] home OCR:", txt[:120])
            # if launcher -> tap chrome icon bottom dock (0.591, 0.823)
            if find(words, "Hello, World") or "Gmail" in txt or "Photos" in txt or "YouTube" in txt:
                ph.tap_norm(0.591, 0.823, wait=3.0)
                time.sleep(1.5)
                img = ph.screenshot(); words = ph.ocr_words(img)
                txt = " ".join(w["text"] for w in words)
                log("[nav] after chrome icon:", txt[:140])
                if "Use without an account" in txt:
                    m = find(words, "Use without an account")
                    ph.tap_norm(m["cx"] / img.width, m["cy"] / img.height, wait=2.0)
                    time.sleep(1.2)
                    img = ph.screenshot(); words = ph.ocr_words(img)
                    txt = " ".join(w["text"] for w in words)
                    log("[nav] after use-without-account:", txt[:140])
                if "No thanks" in txt:
                    m = find(words, "No thanks")
                    ph.tap_norm(m["cx"] / img.width, m["cy"] / img.height, wait=1.5)
                    time.sleep(1.2)
                    img = ph.screenshot(); words = ph.ocr_words(img)
                    txt = " ".join(w["text"] for w in words)
                # sometimes a second dialog appears
                if "No thanks" in txt:
                    m = find(words, "No thanks")
                    ph.tap_norm(m["cx"] / img.width, m["cy"] / img.height, wait=1.5)
                    time.sleep(1.2)
                    img = ph.screenshot(); words = ph.ocr_words(img)
                    txt = " ".join(w["text"] for w in words)

    # If we're already on a proton page, done
    if "account.proton.me" in txt and ("Select your plan" in txt or "Create your Proton account" in txt or "Proton" in txt):
        return img, words, txt

    # Focus address bar / search pill and type URL
    if "Google" in txt and ("Search or type URL" in txt or "Discover" in txt):
        ph.tap_norm(0.5, 0.228, wait=1.5)
    else:
        # address bar at top when a page is open
        ph.tap_norm(0.44, 0.055, wait=1.2)
    ph.type_text(SIGNUP_URL, delay_ms=45)
    time.sleep(0.5)
    ph.press("Enter", wait=0.5)
    img, words, txt = wait_text(ph, [r"Select your plan", r"Create your Proton account", r"For individuals"], timeout=25)
    log("[nav] proton page OCR:", txt[:160])
    return img, words, txt


def main():
    ph = VirtualPhone().connect()
    try:
        img, words, txt = open_proton_signup(ph)
        if "Select your plan" not in txt:
            log("!! plan page not reached; OCR:", txt[:200])
            return 1
        # select Free plan and scroll down to form
        ph.tap_norm(0.24, 0.70, wait=1.2)
        for _ in range(3):
            ph.scroll_down(amount=0.7, wait=1.1)
        img = ph.screenshot(); words = ph.ocr_words(img); txt = " ".join(w["text"] for w in words)
        log("[form] OCR:", txt[-160:])
        if "Create your Proton" not in txt:
            for _ in range(2):
                ph.scroll_down(amount=0.6, wait=1.0)
            img = ph.screenshot(); words = ph.ocr_words(img); txt = " ".join(w["text"] for w in words)
            log("[form] OCR2:", txt[-160:])

        # username field: fixed geometry (known-good from earlier runs)
        ph.tap_norm(150 / 540.0, 531 / 1200.0, wait=1.5)
        ph.type_text(USERNAME, delay_ms=170)
        time.sleep(2.0)
        img = ph.screenshot(); img.save("/tmp/emu_username.png")
        # hide keyboard and re-check via OCR
        ph.press("Escape", wait=1.2)
        time.sleep(0.6)
        img = ph.screenshot(); img.save("/tmp/emu_form1.png")
        words = ph.ocr_words(img); txt = " ".join(w["text"] for w in words)
        log("[form] after username OCR:", txt[:260])

        # password field: find label 'Password' and tap below it
        img, words = ph.screenshot(), None
        words = ph.ocr_words(img)
        m = find(words, r"^Password$", regex=True) or find(words, "Password")
        if m:
            # field center is ~38px (at 540 scale) below label center
            S = img.height / 1200.0
            tap_y = m["cy"] + 38 * S
            log(f"[form] Password label at y={m['cy']:.0f}; tapping field y={tap_y:.0f}")
            ph.tap_norm(0.5, tap_y / img.height, wait=1.8)
        else:
            log("[form] Password label not found; fixed tap")
            ph.tap_norm(270 / 540.0, 716 / 1200.0, wait=1.8)
        ph.type_text(PASSWORD, delay_ms=170)
        time.sleep(1.2)
        img = ph.screenshot(); img.save("/tmp/emu_pw1.png")
        words = ph.ocr_words(img)

        # confirm field
        mc = find(words, "Confirm")
        if mc:
            S = img.height / 1200.0
            tap_y = mc["cy"] + 32 * S
            log(f"[form] Confirm label at y={mc['cy']:.0f}; tapping y={tap_y:.0f}")
            ph.tap_norm(0.5, tap_y / img.height, wait=1.8)
        else:
            log("[form] Confirm label not found; fixed tap")
            ph.tap_norm(270 / 540.0, 534 / 1200.0, wait=1.8)
        ph.type_text(PASSWORD, delay_ms=170)
        time.sleep(1.2)
        img = ph.screenshot(); img.save("/tmp/emu_pw2.png")
        words = ph.ocr_words(img)

        # start button
        mb = find(words, "Start using")
        if mb:
            log(f"[form] Start button at ({mb['cx']:.0f},{mb['cy']:.0f})")
            ph.tap_norm(mb["cx"] / img.width, mb["cy"] / img.height, wait=0.8)
        else:
            log("[form] Start button not found; fixed tap")
            ph.tap_norm(270 / 540.0, 632 / 1200.0, wait=0.8)
        time.sleep(4.0)
        img = ph.screenshot(); img.save("/tmp/emu_captcha0.png")
        words = ph.ocr_words(img); txt = " ".join(w["text"] for w in words)
        log("[captcha] after submit OCR:", txt[:260])
        if "Human Verification" not in txt and "CAPTCHA" not in txt:
            log("!! captcha dialog not visible; stopping")
            return 2

        # solve the puzzle (fresh challenge -> do everything fast)
        ok = ec.solve_captcha(ph, max_attempts=3)
        img = ph.screenshot(); img.save("/tmp/emu_after_captcha.png")
        words = ph.ocr_words(img); txt = " ".join(w["text"] for w in words)
        log("[after captcha] OCR:", txt[:300])
        log("[after captcha] SOLVED flag:", ok)
        if ok or "Human Verification" not in txt:
            info = {"email": f"{USERNAME}@proton.me", "password": PASSWORD, "username": USERNAME}
            open("/tmp/proton_new.json", "w").write(json.dumps(info))
            log("SAVED /tmp/proton_new.json", info)
            return 0
        return 3
    finally:
        ph.close()


if __name__ == "__main__":
    sys.exit(main() or 0)
