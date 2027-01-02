#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Proton CAPTCHA drag-puzzle solver for the virtual Android phone emulator.

Ported from the desktop flow in github_signup.py (`solve_proton_captcha_raw`):
OpenCV shape-matching finds the puzzle piece and the matching hole, then a
human-like hold-drag moves the piece onto the hole (here through the DDA
video surface with real mouse events), and finally the "Next" button is tapped.

Works on the native 540x1200 emulator frame (VirtualPhone.screenshot()).
"""

from __future__ import annotations

import math
import random
import time
from typing import Optional, Tuple

import cv2
import numpy as np
from PIL import Image

from emulator_phone import VirtualPhone


# ---------------------------------------------------------------------------
# detection
# ---------------------------------------------------------------------------
def _find_dialog_image_bounds(img_bgr: np.ndarray) -> Tuple[int, int, int, int]:
    """Return (x0, x1, top, bottom) of the main puzzle picture in the dialog."""
    H, W = img_bgr.shape[:2]
    xs0, xs1 = int(W * 0.07), int(W * 0.93)
    top = None
    run = 0
    for y in range(int(H * 0.28), int(H * 0.80)):
        row = img_bgr[y, xs0:xs1]
        nonwhite = int((np.any(row < 245, axis=1)).sum())
        if nonwhite > (xs1 - xs0) * 0.68:
            run += 1
            if run >= 6:
                top = y - 5
                break
        else:
            run = 0
    if top is None:
        raise RuntimeError("puzzle image top not found")
    bottom = top
    white_run = 0
    width_px = max(1, xs1 - xs0)
    for y in range(top, min(H, top + int(H * 0.55))):
        row = img_bgr[y, xs0:xs1]
        nonwhite = int((np.any(row < 245, axis=1)).sum())
        frac = nonwhite / float(width_px)
        if frac > 0.65:
            bottom = y
            white_run = 0
        elif frac < 0.20:
            white_run += 1
            if white_run >= 8 and y > top + 30 and y > bottom + 5:
                break
        else:
            white_run = 0
    return xs0, xs1, top, bottom


def _detect_piece_and_hole(img: Image.Image):
    """Detect the draggable piece and the best matching hole.

    Returns dict with piece center, hole center, piece mask, boxes, and debug
    info; raises RuntimeError when nothing is found."""
    rgb = np.array(img.convert("RGB"))
    bgr = rgb[:, :, ::-1].copy()
    H, W = bgr.shape[:2]
    S = W / 540.0  # resolution scale relative to the 540x1200 HD frame
    xs0, xs1, top, bottom = _find_dialog_image_bounds(bgr)

    # ---- piece (above the picture, overlapping its top edge) ----
    y0 = max(0, top - int(78 * S))
    y1 = top - max(2, int(4 * S))
    x1 = int(W * 0.62)
    pa = bgr[y0:y1, 0:x1]
    pmask = (np.any(pa < 235, axis=2)).astype(np.uint8) * 255
    # open to drop 1-2px noise / anti-aliased text edges
    pmask = cv2.morphologyEx(pmask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    cnts = cv2.findContours(pmask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    best_pc = None
    for c in cnts:
        x, y, w, h = cv2.boundingRect(c)
        area = cv2.contourArea(c)
        if w < 32 * S or h < 30 * S or w > 110 * S or h > 110 * S:
            continue
        ar = w / float(h)
        if not (0.45 < ar < 2.0):
            continue
        if area < 900 * S * S:
            continue
        # must sit near the picture top (piece bottom is within ~15px of top)
        if (y0 + y + h) < top - 14 * S:
            continue
        if best_pc is None or area > best_pc[0]:
            best_pc = (area, c, (x, y, w, h))
    if best_pc is None:
        raise RuntimeError("puzzle piece contour not found")
    _area, pc, (px, py, pw, ph) = best_pc
    piece_crop = pmask[py:py + ph, px:px + pw]
    p_cx = px + pw / 2.0
    p_cy = y0 + py + ph / 2.0

    # ---- holes inside the main picture ----
    mx0, mx1 = 0, W
    main = bgr[top:bottom, mx0:mx1]
    mgray = cv2.cvtColor(main, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mean = cv2.blur(mgray, (9, 9))
    sq = cv2.blur(mgray * mgray, (9, 9))
    lstd = np.sqrt(np.maximum(sq - mean * mean, 0))
    masks = []
    for thr in (100, 85, 70, 60, 55, 45):
        masks.append((mgray < thr))
    for gt, st in ((50, 20), (60, 25), (70, 30), (80, 20), (90, 25), (100, 20)):
        m = ((mgray < gt) & (lstd < st)).astype(np.uint8) * 255
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        masks.append(m > 0)
    results = []
    seen = set()
    for mask in masks:
        dm = mask.astype(np.uint8) * 255
        n, labels, stats, _cents = cv2.connectedComponentsWithStats(dm, connectivity=8)
        for i in range(1, n):
            x, y, bw, bh, area = [int(v) for v in stats[i]]
            if not (500 * S * S < area < 7000 * S * S and 28 * S <= bw <= 110 * S and 28 * S <= bh <= 110 * S):
                continue
            ar = bw / float(bh)
            if not (0.5 < ar < 1.8):
                continue
            key = (x // 6, y // 6, bw // 6, bh // 6)
            if key in seen:
                continue
            seen.add(key)
            hole_crop = (labels[y:y + bh, x:x + bw] == i).astype(np.uint8) * 255
            piece_res = cv2.resize(piece_crop, (bw, bh), interpolation=cv2.INTER_NEAREST)
            inter = np.logical_and(piece_res > 0, hole_crop > 0).sum()
            union = np.logical_or(piece_res > 0, hole_crop > 0).sum()
            iou = float(inter) / float(union) if union else 0.0
            g = mgray[y:y + bh, x:x + bw]
            dil = cv2.dilate(hole_crop, np.ones((max(3, int(5 * S)), max(3, int(5 * S))), np.uint8)) > 0
            ring = dil & ~(hole_crop > 0)
            bright = float((g[ring] > 160).mean()) if ring.any() else 0.0
            results.append({
                "iou": iou, "thr": float(np.median(g[hole_crop > 0])),
                "box": (x, top + y, bw, bh),
                "area": area, "bright": bright,
                "cx": x + bw / 2.0, "cy": top + y + bh / 2.0,
                "score": iou * (0.6 + 0.4 * min(1.0, bright / 0.5)),
            })
    if not results:
        raise RuntimeError("puzzle hole candidates not found")
    results.sort(key=lambda r: r["score"], reverse=True)
    best = results[0]
    return {
        "piece_center": (p_cx, p_cy),
        "piece_box": (px, y0 + py, pw, ph),
        "hole_center": (best["cx"], best["cy"]),
        "hole_box": best["box"],
        "hole": best,
        "candidates": results[:6],
        "image_bounds": (xs0, xs1, top, bottom),
        "piece_mask": piece_crop,
        "img_bgr": bgr,
    }


# ---------------------------------------------------------------------------
# human-like drag through the page (DDA video surface)
# ---------------------------------------------------------------------------
def _drag_plan(sx, sy, ex, ey):
    """Human-like drag trajectory points [(x, y, sleep_after), ...]."""
    dx, dy = ex - sx, ey - sy
    dist = max(1.0, math.hypot(dx, dy))
    style = random.choice(["natural", "slow_start", "slow_end", "two_phase", "overshoot_back", "arc"])
    duration = random.uniform(1.0, 1.8)
    if style in ("slow_start", "two_phase"):
        duration *= 1.15
    arc_amp = random.uniform(4.0, 10.0) * random.choice([-1, 1]) if style == "arc" else 0.0
    pause_at = sorted(random.uniform(0.25, 0.8) for _ in range(random.randint(1, 2)))
    pause_done = set()
    jitter = random.uniform(0.6, 1.6)

    def smooth(p):
        return p * p * (3 - 2 * p)

    def prog(p):
        if style == "slow_start":
            return 0.35 * smooth(p) + 0.65 * (p ** 2.0)
        if style == "slow_end":
            return 0.35 * smooth(p) + 0.65 * (1 - (1 - p) ** 2.0)
        if style == "two_phase":
            if p < 0.45:
                return 0.42 * smooth(p / 0.45)
            return 0.42 + 0.58 * smooth((p - 0.45) / 0.55)
        if style == "overshoot_back":
            if p < 0.8:
                return 1.04 * smooth(p / 0.8)
            return 1.04 - 0.04 * smooth((p - 0.8) / 0.2)
        return smooth(p)

    pts = []
    p = 0.0
    guard = 0
    # start hold
    pts.append((sx, sy, 0.18))
    while p < 1.0 and guard < 600:
        guard += 1
        dt = random.uniform(0.012, 0.028)
        for i, pp in enumerate(pause_at):
            if i not in pause_done and p >= pp:
                pause_done.add(i)
                dt += random.uniform(0.04, 0.10)
        p = min(1.0, p + dt / duration)
        pr = prog(p)
        x = sx + dx * pr
        y = sy + dy * pr
        if arc_amp:
            env = math.sin(math.pi * p)
            nx, ny = -dy / dist, dx / dist
            x += nx * arc_amp * env
            y += ny * arc_amp * env
        if p < 0.98:
            x += random.uniform(-jitter, jitter)
            y += random.uniform(-jitter, jitter)
        pts.append((x, y, dt))
    # settle exactly on target
    pts.append((ex, ey, 0.22))
    return pts


def drag_on_phone(ph: VirtualPhone, sx: float, sy: float, ex: float, ey: float,
                  log=print, use_pyautogui: bool = False, mode: str = "touch"):
    """Drag in native emulator coordinates (540x1200). mode='touch' dispatches
    synthetic TouchEvents on the DDA video (recommended); 'mouse' uses
    Playwright mouse; 'pyauto' uses real OS mouse."""
    if mode == "touch":
        return drag_touch_on_phone(ph, sx, sy, ex, ey, log=log)
    s_page = ph._page_point(sx, sy)
    e_page = ph._page_point(ex, ey)
    pts = _drag_plan(sx, sy, ex, ey)

    if use_pyautogui:
        # real OS mouse path: page coords -> screen coords via screenshot match
        import pyautogui
        pyautogui.FAILSAFE = False
        pyautogui.PAUSE = 0.01
        scr = pyautogui.screenshot()
        scr_bgr = np.array(scr)[:, :, ::-1]
        page_png = ph.page.screenshot()
        tpl = cv2.imdecode(np.frombuffer(page_png, np.uint8), cv2.IMREAD_COLOR)
        res = cv2.matchTemplate(scr_bgr, tpl, cv2.TM_CCOEFF_NORMED)
        _, maxv, _, maxloc = cv2.minMaxLoc(res)
        ox, oy = maxloc
        log(f"[drag] pyautogui offset=({ox},{oy}) match={maxv:.2f}")
        pyautogui.moveTo(ox + s_page[0], oy + s_page[1], _pause=False)
        time.sleep(0.2)
        pyautogui.mouseDown(button="left")
        for x, y, sl in pts:
            # convert native coords directly to screen coords
            px = ox + ph._page_point(x, y)[0]
            py = oy + ph._page_point(x, y)[1]
            pyautogui.moveTo(px, py, _pause=False)
            time.sleep(sl)
        pyautogui.mouseUp(button="left")
        return "pyautogui"

    ph.page.mouse.move(s_page[0], s_page[1])
    time.sleep(0.15)
    ph.page.mouse.down()
    time.sleep(0.18)
    for x, y, sl in pts:
        px, py = ph._page_point(x, y)
        ph.page.mouse.move(px, py)
        if sl > 0:
            time.sleep(sl)
    ph.page.mouse.up()
    return "page-mouse"


JS_TOUCH_DISPATCH = """(arg) => {
    const v = document.querySelector('video');
    if (!v) return 'no video';
    const r = v.getBoundingClientRect();
    const vw = v.videoWidth || 540, vh = v.videoHeight || 1200;
    // DDA computes native = (clientX - video.left - clientLeft) / (clientWidth / videoWidth)
    const cs = v.clientWidth / vw;
    const pt = {x: r.left + v.clientLeft + arg.p[0] * cs, y: r.top + v.clientTop + arg.p[1] * cs};
    const mk = () => new Touch({identifier: 7, target: v, clientX: pt.x, clientY: pt.y,
        pageX: pt.x, pageY: pt.y, screenX: pt.x, screenY: pt.y,
        radiusX: 6, radiusY: 6, rotationAngle: 0, force: 1});
    const t = mk();
    const type = arg.type === 'start' ? 'touchstart' : (arg.type === 'move' ? 'touchmove' : 'touchend');
    const active = arg.type !== 'end';
    const ev = new TouchEvent(type, {bubbles: true, cancelable: true, composed: true,
        touches: active ? [t] : [], targetTouches: active ? [t] : [], changedTouches: [t]});
    v.dispatchEvent(ev);
    return 'ok';
}"""


def drag_touch_on_phone(ph, sx: float, sy: float, ex: float, ey: float, log=print):
    """Drag via synthetic TouchEvents on the DDA video element (Android touch,
    unlike mouse events which Android Chrome treats as text selection)."""
    plan = _drag_plan(sx, sy, ex, ey)
    log(f"[drag] touch drag ({sx:.1f},{sy:.1f}) -> ({ex:.1f},{ey:.1f}) points={len(plan)}")
    # start at exact piece center; move quickly (no long-press delay)
    ph.frame.evaluate(JS_TOUCH_DISPATCH, {"type": "start", "p": [sx, sy]})
    time.sleep(0.03)
    for (x, y, sl) in plan:
        if math.hypot(x - sx, y - sy) < 1.0:
            continue
        ph.frame.evaluate(JS_TOUCH_DISPATCH, {"type": "move", "p": [x, y]})
        if sl > 0:
            time.sleep(max(0.006, sl * 0.75))
    ph.frame.evaluate(JS_TOUCH_DISPATCH, {"type": "move", "p": [ex, ey]})
    time.sleep(0.05)
    ph.frame.evaluate(JS_TOUCH_DISPATCH, {"type": "end", "p": [ex, ey]})
    return "touch"


# ---------------------------------------------------------------------------
# full solve loop
# ---------------------------------------------------------------------------
def solve_captcha(ph: VirtualPhone, max_attempts: int = 4, log=print,
                  use_pyautogui: bool = False, tap_next: bool = True):
    for attempt in range(1, max_attempts + 1):
        img = ph.screenshot()
        img.save(f"/tmp/captcha_try{attempt}.png")
        try:
            det = _detect_piece_and_hole(img)
        except Exception as e:
            log(f"[captcha] attempt {attempt}: detection error: {e}")
            time.sleep(1.5)
            continue
        p_cx, p_cy = det["piece_center"]
        hx, hy = det["hole_center"]
        log(
            f"[captcha] attempt {attempt}: piece=({p_cx:.1f},{p_cy:.1f}) "
            f"hole=({hx:.1f},{hy:.1f}) iou={det['hole']['iou']:.2f} "
            f"bright={det['hole']['bright']:.2f} cands="
            f"{[(round(c['cx']), round(c['cy']), round(c['iou'], 2), round(c['bright'], 2)) for c in det['candidates']]}"
        )
        # annotated debug image
        vis = det["img_bgr"].copy()
        cv2.circle(vis, (int(p_cx), int(p_cy)), 9, (0, 0, 255), 2)
        cv2.circle(vis, (int(hx), int(hy)), 9, (0, 255, 0), 2)
        cv2.imwrite(f"/tmp/captcha_vis{attempt}.png", vis)

        how = drag_on_phone(ph, p_cx, p_cy, hx, hy, log=log, use_pyautogui=use_pyautogui)
        log(f"[captcha] drag done via {how}")
        time.sleep(0.8)
        img2 = ph.screenshot()
        img2.save(f"/tmp/captcha_after_drag{attempt}.png")

        if tap_next:
            # locate Next button via OCR (fallback: fixed geometry below dialog)
            words = ph.ocr_words(img2)
            match = None
            for w in words:
                if w["text"].strip().lower() in ("next", "nex"):
                    match = w
                    break
            iw, ih = img2.size
            if match:
                log(f"[captcha] tapping Next at ({match['cx']:.0f},{match['cy']:.0f})")
                ph.tap_norm(match["cx"] / iw, match["cy"] / ih, wait=0.5)
            else:
                # dialog Next button sits below picture ~40px (at 540 scale), centered
                S = iw / 540.0
                x0, x1, top, bottom = det["image_bounds"]
                nx = (x0 + x1) / 2.0
                ny = bottom + int(40 * S)
                log(f"[captcha] Next OCR not found; tapping fallback ({nx:.0f},{ny})")
                ph.tap_norm(nx / iw, ny / ih, wait=0.5)
            time.sleep(3.0)
            img3 = ph.screenshot()
            img3.save(f"/tmp/captcha_after_next{attempt}.png")

        # check result: is the captcha dialog still present?
        txt = " ".join(
            l.strip() for l in ph.ocr_text(ph.screenshot()).splitlines() if l.strip()
        ).lower()
        if "human verification" not in txt and "captcha" not in txt:
            log("[captcha] dialog gone -> verification likely passed")
            return True
        # error / retry text?
        if any(k in txt for k in ("did not pass", "try again", "expired", "incorrect", "failed")):
            log(f"[captcha] attempt {attempt} failed; UI: {txt[:220]}")
            time.sleep(1.2)
            continue
        log(f"[captcha] attempt {attempt}: dialog still present; continuing loop. UI: {txt[:160]}")
        time.sleep(1.0)
    return False


if __name__ == "__main__":
    import sys

    ph = VirtualPhone().connect()
    try:
        mode = sys.argv[1] if len(sys.argv) > 1 else "detect"
        if mode == "detect":
            img = ph.screenshot()
            img.save("/tmp/captcha_detect.png")
            det = _detect_piece_and_hole(img)
            print("piece:", det["piece_center"], det["piece_box"])
            print("hole :", det["hole_center"], det["hole_box"])
            print("cands:", [(round(c["cx"]), round(c["cy"]), round(c["iou"], 2), round(c["bright"], 2)) for c in det["candidates"]])
        elif mode == "solve":
            ok = solve_captcha(ph, use_pyautogui=("--pyauto" in sys.argv))
            print("SOLVED" if ok else "NOT SOLVED")
        elif mode == "shot":
            img = ph.screenshot()
            out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/captcha_now.png"
            img.save(out)
            print("saved", out, img.size)
    finally:
        ph.close()
