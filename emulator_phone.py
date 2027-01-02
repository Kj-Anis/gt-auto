#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Virtual Android phone driver for the Google AI Studio applet emulator.

The AI Studio app embeds Google's Omni Device Lab ("dda.omnidevicelab.google")
streaming Android emulator.  The emulator video is a <video> element inside the
iframe; this module connects over CDP to a Chromium that has the applet open,
captures the native 540x1200 frame via canvas, runs OCR, and sends taps /
swipes / keyboard input through Playwright mouse & keyboard events.

Env:
    GT_EMULATOR_CDP_URL   Chromium remote-debugging URL (default http://127.0.0.1:9222)
    GT_EMULATOR_APPLET_ID AI Studio app id (default the project applet)
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import time
import urllib.request
import itertools
from typing import Optional, Tuple

from PIL import Image
from playwright.sync_api import sync_playwright

try:
    import pytesseract
    from pytesseract import Output as _TessOutput
except Exception:  # pragma: no cover
    pytesseract = None
    _TessOutput = None

DEFAULT_CDP_URL = os.environ.get("GT_EMULATOR_CDP_URL", "http://127.0.0.1:9222").strip()
DEFAULT_APPLET_ID = os.environ.get(
    "GT_EMULATOR_APPLET_ID", "85458b3c-1640-4e81-b66b-decf35ef5151"
).strip()
DEFAULT_APPLET_URL = (
    f"https://aistudio.google.com/apps/{DEFAULT_APPLET_ID}"
    "?fullscreenApplet=true&showAssistant=true&showPreview=true"
)
DDA_HOST = "omnidevicelab"

# Normalized coordinates in the 540x1200 Android screen.
ADDRESS_BAR = (0.44, 0.055)      # Chrome omnibox pill
CHROME_ICON = (0.591, 0.823)     # Chrome icon on the launcher dock
HOME_BUTTON = "home"             # DDA toolbar button aria-label


def _norm_to_px(rect: dict, fx: float, fy: float) -> Tuple[float, float]:
    return rect["x"] + fx * rect["width"], rect["y"] + fy * rect["height"]


class _WsFrame:
    """Direct CDP websocket client for the DDA OOPIF target, used as a
    fallback when Playwright does not expose the cross-origin iframe in
    page.frames (happens intermittently with the AI Studio preview)."""

    def __init__(self, ws_url: str, main_page, log=print):
        from websockets.sync.client import connect
        self.ws = connect(ws_url, max_size=50_000_000, open_timeout=15)
        self.main_page = main_page
        self.log = log
        self._id = itertools.count(1)
        self.url = self.eval("() => location.href") or ""

    def send(self, method: str, params: dict | None = None):
        i = next(self._id)
        self.ws.send(json.dumps({"id": i, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == i:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method} error: {msg['error']}")
                return msg.get("result", {})

    def eval(self, expr: str):
        r = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
        res = r.get("result", {})
        if res.get("subtype") == "error":
            raise RuntimeError(f"JS error: {res.get('description','')[:300]}")
        return res.get("value")

    def evaluate(self, script: str, arg=None):
        script = script.strip()
        is_fn = ("=>" in script[:80]) or script.startswith("function") or script.startswith("async")
        if arg is not None:
            expr = f"({script})({json.dumps(arg)})" if is_fn else script
        else:
            expr = f"({script})()" if is_fn else script
        v = self.eval(expr)
        return v

    def bounding_box(self):
        try:
            return self.main_page.locator("iframe[src*='omnidevicelab']").first.bounding_box(timeout=5000)
        except Exception:
            return None

    def frame_element(self):
        class _FE:
            def __init__(self, outer):
                self.outer = outer
            def bounding_box(self_inner):
                return self_inner.outer.bounding_box()
        return _FE(self)

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


class VirtualPhone:
    """Control the AI Studio virtual Android device via its DDA iframe."""

    def __init__(
        self,
        cdp_url: str = DEFAULT_CDP_URL,
        applet_id: str = DEFAULT_APPLET_ID,
        applet_url: str = DEFAULT_APPLET_URL,
        log=None,
        keep_open: bool = True,
    ):
        self.cdp_url = cdp_url
        self.applet_id = applet_id
        self.applet_url = applet_url
        self.log = log or (lambda *a, **k: print(*a, flush=True))
        self.keep_open = keep_open
        self._pw = None
        self.browser = None
        self.page = None
        self.frame = None
        self.frame_direct = None

    # ------------------------------------------------------------------
    # connection
    # ------------------------------------------------------------------
    def connect(self, timeout_ms: int = 60000):
        if self.browser is not None:
            return self
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.connect_over_cdp(self.cdp_url, timeout=timeout_ms)
        self._find_page(open_if_missing=True)
        return self

    def _all_pages(self):
        pages = []
        for ctx in self.browser.contexts:
            pages.extend(ctx.pages)
        return pages

    def _page_has_dda(self, pg) -> bool:
        try:
            return any(DDA_HOST in (f.url or "") for f in pg.frames)
        except Exception:
            return False

    def _find_page(self, open_if_missing: bool = True):
        pages = self._all_pages()
        page = None
        for pg in pages:
            try:
                if self.applet_id in (pg.url or "") or self._page_has_dda(pg):
                    page = pg
                    break
            except Exception:
                continue
        if page is None and open_if_missing:
            ctx = self.browser.contexts[0] if self.browser.contexts else self.browser.new_context()
            page = ctx.new_page()
            self.log(f"[phone] opening AI Studio applet tab: {self.applet_url}")
            page.goto(self.applet_url, wait_until="domcontentloaded", timeout=60000)
            for _ in range(40):
                time.sleep(1)
                if self._page_has_dda(page):
                    break
        if page is None:
            raise RuntimeError(
                "AI Studio virtual-device page not found in Chromium. "
                f"Open {self.applet_url} in the CDP browser ({self.cdp_url}) first."
            )
        self.page = page
        try:
            page.bring_to_front()
        except Exception:
            pass
        self._refresh_frame(wait=True)

    def _refresh_frame(self, wait: bool = True):
        frame = None
        t0 = time.time()
        while True:
            for f in self.page.frames:
                if DDA_HOST in (f.url or ""):
                    frame = f
                    break
            if frame is not None or not wait or time.time() - t0 > 30:
                break
            time.sleep(0.5)
        if frame is None:
            # Fallback: connect directly to the OOPIF CDP target
            try:
                targets = json.load(urllib.request.urlopen(self.cdp_url.rstrip("/") + "/json", timeout=10))
                t = next((x for x in targets if x.get("type") == "iframe" and DDA_HOST in (x.get("url") or "")), None)
                if t and t.get("webSocketDebuggerUrl"):
                    if self.frame_direct is not None:
                        try: self.frame_direct.close()
                        except Exception: pass
                    self.frame_direct = _WsFrame(t["webSocketDebuggerUrl"], self.page, self.log)
                    frame = self.frame_direct
            except Exception as e:
                self.log(f"[phone] direct DDA CDP fallback failed: {e}")
        if frame is None:
            raise RuntimeError("Virtual device iframe (omnidevicelab) not found")
        self.frame = frame
        return frame

    def close(self):
        if self._pw is not None:
            try:
                self._pw.stop()
            except Exception:
                pass
        self._pw = None
        self.browser = None
        self.page = None
        self.frame = None
        self.frame_direct = None

    # ------------------------------------------------------------------
    # screen capture / OCR
    # ------------------------------------------------------------------
    def wait_stream(self, timeout: float = 45) -> bool:
        """Wait until the WebRTC video stream is live and has a frame."""
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                ok = self.frame.evaluate(
                    "() => {const v=document.querySelector('video');"
                    " return !!(v && v.readyState >= 2 && v.videoWidth > 0);}"
                )
                if ok:
                    return True
            except Exception:
                try:
                    self._refresh_frame(wait=False)
                except Exception:
                    pass
            time.sleep(0.5)
        return False

    def screenshot(self) -> Image.Image:
        """Capture the native emulator frame (540x1200) as a PIL image."""
        self.wait_stream(timeout=10)
        b64 = self.frame.evaluate(
            """() => {
                const v = document.querySelector('video');
                if (!v || !v.videoWidth) return null;
                const c = document.createElement('canvas');
                c.width = v.videoWidth; c.height = v.videoHeight;
                c.getContext('2d').drawImage(v, 0, 0);
                return c.toDataURL('image/png').split(',')[1];
            }"""
        )
        if not b64:
            raise RuntimeError("Emulator frame capture failed (no video frame)")
        return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")

    def save_screenshot(self, path: str) -> Image.Image:
        img = self.screenshot()
        img.save(path)
        return img

    def ocr_text(self, img: Optional[Image.Image] = None, upscale: int = 2, psm: int = 6) -> str:
        if pytesseract is None:
            raise RuntimeError("pytesseract missing (pip install pytesseract + tesseract-ocr)")
        img = img or self.screenshot()
        if upscale > 1:
            img = img.resize((img.width * upscale, img.height * upscale), Image.LANCZOS)
        try:
            return pytesseract.image_to_string(img, config=f"--psm {psm}") or ""
        except Exception as e:
            self.log(f"[phone] OCR warning: {e}")
            return ""

    def ocr_words(self, img: Optional[Image.Image] = None, upscale: int = 2, psm: int = 11):
        """Return list of word dicts in native (540x1200) coordinates:
        {text, x, y, w, h, cx, cy, conf, line}."""
        if pytesseract is None:
            raise RuntimeError("pytesseract missing (pip install pytesseract + tesseract-ocr)")
        img = img or self.screenshot()
        if upscale > 1:
            img = img.resize((img.width * upscale, img.height * upscale), Image.LANCZOS)
        try:
            d = pytesseract.image_to_data(img, config=f"--psm {psm}", output_type=_TessOutput.DICT)
        except Exception as e:
            self.log(f"[phone] OCR warning: {e}")
            return []
        words = []
        n = len(d.get("text", []))
        for i in range(n):
            txt = (d["text"][i] or "").strip()
            try:
                conf = float(d["conf"][i])
            except Exception:
                conf = -1
            if not txt or conf < 0:
                continue
            x = d["left"][i] / upscale
            y = d["top"][i] / upscale
            w = d["width"][i] / upscale
            h = d["height"][i] / upscale
            words.append(
                {
                    "text": txt,
                    "x": x, "y": y, "w": w, "h": h,
                    "cx": x + w / 2, "cy": y + h / 2,
                    "conf": conf,
                    "line": (d["block_num"][i], d["par_num"][i], d["line_num"][i]),
                }
            )
        return words

    def find_text(self, pattern: str, img: Optional[Image.Image] = None, regex: bool = False,
                  words=None, min_conf: float = 20.0):
        """Locate a text pattern on screen.  Matches per OCR line (words merged)
        and also per single word.  Returns dict in native pixels or None:
        {text, cx, cy, x, y, w, h}."""
        words = words if words is not None else self.ocr_words(img)
        if not words:
            return None
        rx = re.compile(pattern, re.I) if regex else None

        def _match(txt: str) -> bool:
            if regex:
                return bool(rx.search(txt))
            return pattern.lower() in txt.lower()

        # 1) merged lines
        lines = {}
        for wd in words:
            lines.setdefault(wd["line"], []).append(wd)
        for _, ws in sorted(lines.items(), key=lambda kv: kv[1][0]["cy"]):
            ws = [w for w in ws if w["conf"] >= min_conf]
            if not ws:
                continue
            txt = " ".join(w["text"] for w in ws)
            if _match(txt):
                x0 = min(w["x"] for w in ws)
                y0 = min(w["y"] for w in ws)
                x1 = max(w["x"] + w["w"] for w in ws)
                y1 = max(w["y"] + w["h"] for w in ws)
                return {
                    "text": txt, "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0,
                    "cx": (x0 + x1) / 2, "cy": (y0 + y1) / 2,
                }
        # 2) individual word
        for wd in words:
            if wd["conf"] >= min_conf and _match(wd["text"]):
                return {
                    "text": wd["text"], "x": wd["x"], "y": wd["y"],
                    "w": wd["w"], "h": wd["h"], "cx": wd["cx"], "cy": wd["cy"],
                }
        return None

    def find_all_text(self, pattern: str, img: Optional[Image.Image] = None, regex: bool = False,
                      words=None, min_conf: float = 20.0):
        """All matching OCR lines (top-to-bottom)."""
        words = words if words is not None else self.ocr_words(img)
        out = []
        lines = {}
        for wd in words:
            lines.setdefault(wd["line"], []).append(wd)
        for _, ws in sorted(lines.items(), key=lambda kv: kv[1][0]["cy"]):
            ws = [w for w in ws if w["conf"] >= min_conf]
            if not ws:
                continue
            txt = " ".join(w["text"] for w in ws)
            hit = bool(re.search(pattern, txt, re.I)) if regex else (pattern.lower() in txt.lower())
            if hit:
                x0 = min(w["x"] for w in ws); y0 = min(w["y"] for w in ws)
                x1 = max(w["x"] + w["w"] for w in ws); y1 = max(w["y"] + w["h"] for w in ws)
                out.append({
                    "text": txt, "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0,
                    "cx": (x0 + x1) / 2, "cy": (y0 + y1) / 2,
                })
        return out

    def wait_text(self, pattern: str, timeout: float = 40.0, interval: float = 1.0,
                  regex: bool = False, img_out: Optional[str] = None):
        """Wait until OCR text matches pattern.  Returns (match_dict, img, words)."""
        t0 = time.time()
        last_txt = ""
        while time.time() - t0 < timeout:
            img = self.screenshot()
            words = self.ocr_words(img)
            m = self.find_text(pattern, words=words, regex=regex)
            if m:
                if img_out:
                    try:
                        img.save(img_out)
                    except Exception:
                        pass
                return m, img, words
            last_txt = " ".join(w["text"] for w in words)[:300]
            time.sleep(interval)
        raise TimeoutError(
            f"Emulator screen me '{pattern}' text pawa jayni ({timeout}s). Last OCR: {last_txt!r}"
        )

    # ------------------------------------------------------------------
    # input
    # ------------------------------------------------------------------
    def _page_point(self, px: float, py: float) -> Tuple[float, float]:
        """Map native emulator pixel (540x1200 coordinate space) -> Chromium
        page coordinates, respecting object-fit: contain letterboxing of the
        video inside its element."""
        fe = self.frame.frame_element().bounding_box()
        if not fe:
            raise RuntimeError("DDA iframe bounding box missing")
        v = self.frame.evaluate(
            """() => {
                const v = document.querySelector('video');
                const r = v.getBoundingClientRect();
                const vw = v.videoWidth || 540, vh = v.videoHeight || 1200;
                const elAsp = r.width / r.height, vAsp = vw / vh;
                let cw, ch, cx, cy;
                if (elAsp > vAsp) { ch = r.height; cw = ch * vAsp; cx = r.x + (r.width - cw) / 2; cy = r.y; }
                else { cw = r.width; ch = cw / vAsp; cx = r.x; cy = r.y + (r.height - ch) / 2; }
                return {x: cx, y: cy, w: cw, h: ch};
            }"""
        )
        return (
            fe["x"] + v["x"] + (px / 540.0) * v["w"],
            fe["y"] + v["y"] + (py / 1200.0) * v["h"],
        )

    def tap_norm(self, fx: float, fy: float, wait: float = 0.8):
        x, y = self._page_point(fx * 540.0, fy * 1200.0)
        # NOTE: a quick single mouse.click() registers reliably through the DDA
        # canvas; manual move/down/sleep/up frequently gets dropped.
        self.page.mouse.click(x, y)
        time.sleep(wait)

    def tap_px(self, x: float, y: float, wait: float = 0.8):
        self.tap_norm(x / 540.0, y / 1200.0, wait=wait)

    def tap_text(self, pattern: str, img: Optional[Image.Image] = None, regex: bool = False,
                 wait: float = 0.8, tap: bool = True, words=None, min_conf: float = 20.0):
        m = self.find_text(pattern, img=img, regex=regex, words=words, min_conf=min_conf)
        if m is None:
            raise RuntimeError(f"OCR text not found to tap: {pattern!r}")
        if tap:
            self.tap_px(m["cx"], m["cy"], wait=wait)
        return m

    def tap_xy_ocr(self, x: float, y: float, wait: float = 0.8):
        """Tap native pixel coordinates (alias)."""
        self.tap_px(x, y, wait=wait)

    def type_text(self, text: str, delay_ms: int = 35):
        self.page.keyboard.type(text, delay=delay_ms)
        time.sleep(0.25)

    def insert_text(self, text: str):
        """Faster path: Input.insertText (works where keydown insertion is not needed)."""
        self.page.keyboard.insert_text(text)
        time.sleep(0.25)

    def press(self, key: str, wait: float = 0.35):
        self.page.keyboard.press(key)
        time.sleep(wait)

    def key_combo(self, *keys, wait: float = 0.35):
        """e.g. key_combo('Control','a') or key_combo('Shift','Tab')."""
        self.page.keyboard.press("+".join(keys))
        time.sleep(wait)

    def clear_field(self, wait: float = 0.2):
        """Select-all + delete in the focused field (hardware keyboard)."""
        self.key_combo("Control", "a", wait=0.15)
        self.press("Backspace", wait=wait)

    def hide_keyboard(self, wait: float = 0.5):
        """Dismiss Android soft keyboard: try Escape, then tap a neutral area."""
        self.press("Escape", wait=wait)

    def swipe_norm(self, x1: float, y1: float, x2: float, y2: float,
                   duration: float = 0.5, steps: int = 25, wait: float = 0.6):
        """Drag/swipe in normalized screen coords."""
        ax, ay = self._page_point(x1 * 540.0, y1 * 1200.0)
        bx, by = self._page_point(x2 * 540.0, y2 * 1200.0)
        self.page.mouse.move(ax, ay)
        time.sleep(0.1)
        self.page.mouse.down()
        for i in range(1, steps + 1):
            t = i / steps
            self.page.mouse.move(ax + (bx - ax) * t, ay + (by - ay) * t)
            time.sleep(duration / steps)
        time.sleep(0.12)
        self.page.mouse.up()
        time.sleep(wait)

    def swipe_px(self, x1: float, y1: float, x2: float, y2: float, **kw):
        self.swipe_norm(x1 / 540.0, y1 / 1200.0, x2 / 540.0, y2 / 1200.0, **kw)

    def scroll_down(self, amount: float = 0.55, wait: float = 0.8):
        self.swipe_norm(0.5, 0.75, 0.5, 0.75 - amount, duration=0.35, wait=wait)

    def scroll_up(self, amount: float = 0.55, wait: float = 0.8):
        self.swipe_norm(0.5, 0.35, 0.5, 0.35 + amount, duration=0.35, wait=wait)

    # ------------------------------------------------------------------
    # DDA toolbar + Android Chrome helpers
    # ------------------------------------------------------------------
    def toolbar(self, label: str):
        """Click a DDA toolbar button: back / home / rotate / volume up / ...
        (does not require OCR; uses the iframe DOM)."""
        done = False
        if hasattr(self.frame, "locator"):
            btn = self.frame.locator(f"button[aria-label='{label}']")
            if btn.count():
                btn.first.click()
                done = True
        if not done:
            # match aria-label case-insensitively via evaluate
            ok = self.frame.evaluate(
                """(lab) => {const b=[...document.querySelectorAll('button')]
                    .find(x=>(x.getAttribute('aria-label')||'').toLowerCase()===lab.toLowerCase());
                    if(!b) return false; b.click(); return true;}""",
                label,
            )
            if not ok:
                raise RuntimeError(f"DDA toolbar button not found: {label}")
        time.sleep(0.9)

    def go_home(self):
        self.toolbar("home")
        time.sleep(1.0)

    def android_back(self):
        self.toolbar("back")
        time.sleep(0.8)

    def open_chrome_from_home(self, wait: float = 2.5):
        """Assuming the launcher is visible (call go_home first), tap Chrome."""
        self.go_home()
        # If Chrome already restored by tapping dock icon, it may give last tab.
        self.tap_norm(*CHROME_ICON, wait=wait)
        time.sleep(0.8)

    def focus_address_bar(self, wait: float = 0.8):
        self.tap_norm(*ADDRESS_BAR, wait=wait)

    def open_url(self, url: str, wait_after: float = 3.0, clear: bool = True):
        """Open a URL in the Android Chrome currently in foreground via omnibox."""
        self.focus_address_bar()
        if clear:
            self.clear_field()
        self.type_text(url)
        self.press("Enter", wait=wait_after)
        time.sleep(0.5)

    def ensure_chrome(self, url: Optional[str] = None):
        """Make sure Android Chrome is in the foreground (from launcher or current app)."""
        self.open_chrome_from_home()
        # If launcher tap did not open Chrome (e.g. icon moved), try OCR for Chrome
        # only when URL bar is expected; caller can verify via screenshot.
        if url:
            self.open_url(url)

    def describe(self, img: Optional[Image.Image] = None) -> str:
        return self.ocr_text(img)


if __name__ == "__main__":
    # tiny CLI:  emulator_phone.py shot [path] | text | tap fx fy | type text | url URL
    import sys

    cmd = sys.argv[1] if len(sys.argv) > 1 else "shot"
    ph = VirtualPhone().connect()
    try:
        if cmd == "shot":
            out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/phone.png"
            ph.save_screenshot(out)
            print("saved", out)
        elif cmd == "text":
            print(ph.ocr_text())
        elif cmd == "tap":
            ph.tap_norm(float(sys.argv[2]), float(sys.argv[3]))
            print("tapped")
        elif cmd == "type":
            ph.type_text(sys.argv[2])
            print("typed")
        elif cmd == "url":
            ph.open_url(sys.argv[2])
            print("opened")
        else:
            print("unknown command", cmd)
    finally:
        ph.close()
