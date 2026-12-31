"""Detect the current automation stage from open Opera tabs + state file."""

import json
import re
import time
import urllib.request
from pathlib import Path

PROTON_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@proton\.me", re.I)

STAGES = (
    "FRESH",
    "PROTON_SIGNUP",
    "PROTON_RECOVERY",
    "GITHUB_SIGNUP",
    "GITHUB_SETUP",
    "COMPLETE",
)

STAGE_LABELS = {
    "FRESH": "Notun cycle shuru (kono open flow nei)",
    "PROTON_SIGNUP": "Proton Mail account signup",
    "PROTON_RECOVERY": "Proton recovery email add + verify",
    "GITHUB_SIGNUP": "GitHub account signup (Proton Mail launch code)",
    "GITHUB_SETUP": "GitHub post-signup setup (login/browse/profile/repo/codespace/token)",
    "COMPLETE": "Sompurno account toiri (cleanup baki)",
}

NEXT_STEP = {
    "FRESH": "Cycle start: Opera fresh kore Proton Mail signup shuru korbo.",
    "PROTON_SIGNUP": "Proton Mail signup form/CAPTCHA complete korbo.",
    "PROTON_RECOVERY": "Proton recovery email add + verify kore Back to inbox korbo.",
    "GITHUB_SIGNUP": "GitHub signup tab khule Proton Mail launch code diye account create korbo.",
    "GITHUB_SETUP": "GitHub login -> browse -> profile/repo/file -> codespace -> token complete korbo.",
    "COMPLETE": "Account ready — cycle cleanup (Gmail login rekhe baki data clear) korbo.",
}

RESUME_STAGES = ("PROTON_RECOVERY", "GITHUB_SIGNUP", "GITHUB_SETUP", "COMPLETE")


def find_open_opera_port():
    """Running Opera-er remote-debugging-port khuje reachable port return kore."""
    ports = []
    try:
        import psutil

        for proc in psutil.process_iter(["name", "cmdline"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if not any(
                    k in name
                    for k in ("opera", "chrom", "chrome", "headless_shell")
                ):
                    continue
                cmd = " ".join(proc.info.get("cmdline") or [])
                if "--type=" in cmd:
                    continue
                m = re.search(r"--remote-debugging-port=(\d+)", cmd)
                if m:
                    port = int(m.group(1))
                    if port not in ports:
                        ports.append(port)
            except Exception:
                continue
    except Exception:
        return None
    for port in ports:
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/json/version", method="GET"
            )
            with urllib.request.urlopen(req, timeout=1.8) as r:
                json.loads(r.read().decode("utf-8", "replace"))
            return port
        except Exception:
            continue
    return None


def list_page_tabs(port):
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/json/list", method="GET")
        with urllib.request.urlopen(req, timeout=3.0) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        if not isinstance(data, list):
            return []
        return [
            {
                "id": t.get("id"),
                "url": t.get("url") or "",
                "title": t.get("title") or "",
                "ws": t.get("webSocketDebuggerUrl") or "",
            }
            for t in data
            if t.get("type") == "page"
        ]
    except Exception:
        return []


def read_page_info(core, tab):
    info = {
        "id": tab.get("id"),
        "url": tab.get("url") or "",
        "title": tab.get("title") or "",
        "body": "",
        "ok": False,
    }
    ws = tab.get("ws")
    if not ws:
        return info
    page = None
    try:
        page = core.RawCDP(ws)
        info["url"] = page.eval("location.href || ''") or info["url"]
        info["title"] = page.eval("document.title || ''") or info["title"]
        info["body"] = (
            page.eval("(document.body && document.body.innerText) || ''") or ""
        )[:12000]
        info["ok"] = True
    except Exception:
        pass
    finally:
        if page is not None:
            try:
                page.close()
            except Exception:
                pass
    return info


def _page_looks_loading(info):
    url = (info or {}).get("url") or ""
    body = (info or {}).get("body") or ""
    low = body.lower()
    if "/mail/signup" in url:
        return False
    app_url = ("account.proton.me/" in url or "mail.proton.me/" in url) and (
        "/u/" in url or "/mail/" in url
    )
    if not app_url:
        return False
    return (
        not body.strip()
        or "loading proton account" in low
        or "err_internet_disconnected" in low
        or "err_name_not_resolved" in low
        or "err_connection" in low
        or "check your connection" in low
        or len(body.strip()) < 80
    )


def _refresh_tab_if_loading(core, tab, timeout=28.0):
    """Reload/retry a stuck Proton account skeleton tab (network outage-er por
    page ta 'Loading Proton Account' te atke thakte pare)."""
    ws = tab.get("ws")
    if not ws:
        return None
    info = {
        "id": tab.get("id"),
        "url": tab.get("url") or "",
        "title": tab.get("title") or "",
        "body": "",
        "ok": False,
    }
    page = None
    try:
        page = core.RawCDP(ws)
        try:
            from . import network

            if not network.is_online():
                network.wait_for_online(log_fn=core.log, label="state detection")
        except Exception:
            pass
        try:
            info["url"] = page.eval("location.href || ''") or info["url"]
            info["title"] = page.eval("document.title || ''") or info["title"]
            info["body"] = (
                page.eval("(document.body && document.body.innerText) || ''") or ""
            )[:12000]
            info["ok"] = True
        except Exception:
            pass
        reloads = 0
        t0 = time.time()
        last_reload = 0.0
        while _page_looks_loading(info) and (time.time() - t0) < timeout:
            now = time.time()
            if reloads < 3 and (last_reload == 0.0 or now - last_reload >= 6.0):
                reloads += 1
                last_reload = now
                core.log(
                    f"[flow] Proton tab loading skeleton-e atke ache — reload korchi "
                    f"({reloads}/3)..."
                )
                try:
                    page.send("Page.reload", {})
                except Exception:
                    pass
                time.sleep(2.0)
            try:
                from . import network

                if not network.is_online():
                    network.wait_for_online(log_fn=core.log, label="state detection")
                    last_reload = 0.0
            except Exception:
                pass
            try:
                info["url"] = page.eval("location.href || ''") or info["url"]
                info["title"] = page.eval("document.title || ''") or info["title"]
                info["body"] = (
                    page.eval("(document.body && document.body.innerText) || ''") or ""
                )[:12000]
                info["ok"] = True
            except Exception:
                pass
            time.sleep(0.8)
    except Exception:
        pass
    finally:
        if page is not None:
            try:
                page.close()
            except Exception:
                pass
    return info


def _load_accounts(core, state_path):
    try:
        p = Path(state_path)
        if not p.is_file():
            return {}
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("accounts"), dict):
            return data["accounts"]
    except Exception:
        pass
    # Fallback to core.load_state if available
    try:
        return core.load_state().get("accounts", {})
    except Exception:
        return {}


def _pick_proton_email(proton_body, proton_title, accounts):
    candidates = []
    for em in PROTON_EMAIL_RE.findall((proton_body or "") + " " + (proton_title or "")):
        low = em.lower()
        if low in ("support@proton.me", "contact@proton.me", "abuse@proton.me"):
            continue
        if low not in candidates:
            candidates.append(low)
    if not candidates:
        return ""
    # Prefer an email matching a saved account's proton_username/proton_email.
    saved = set()
    for key, acct in accounts.items():
        for v in (key, acct.get("proton_email"), acct.get("email")):
            if v and "@proton.me" in str(v).lower():
                saved.add(str(v).lower())
    for c in candidates:
        if c in saved:
            return c
    return candidates[-1]


def _find_account(accounts, proton_email=""):
    if not proton_email:
        return None, None
    low = proton_email.lower()
    for key, acct in accounts.items():
        if key.lower() == low or str(acct.get("proton_email", "")).lower() == low:
            return key, acct
    return None, None


def detect_flow_state(core, state_path=None, port=None):
    """Inspect open Opera tabs + state file and return flow info dict."""
    state_path = state_path or getattr(core, "STATE_FILE", None)
    if port is None:
        port = find_open_opera_port()
    accounts = _load_accounts(core, state_path) if state_path else {}
    tabs = list_page_tabs(port) if port else []

    proton_tab = next(
        (
            t
            for t in tabs
            if "account.proton.me" in (t.get("url") or "")
            or "mail.proton.me" in (t.get("url") or "")
        ),
        None,
    )
    github_tab = next(
        (
            t
            for t in tabs
            if "github.com/account_verifications" in (t.get("url") or "")
        ),
        None,
    ) or next(
        (t for t in tabs if "github.com" in (t.get("url") or "")), None
    )
    temp_tab = next(
        (t for t in tabs if "temp-mail" in (t.get("url") or "")), None
    )
    thc_tab = next(
        (t for t in tabs if "mail.thc.org" in (t.get("url") or "")), None
    )

    proton_info = read_page_info(core, proton_tab) if proton_tab else None
    if proton_tab and proton_info and _page_looks_loading(proton_info):
        core.log(
            "[flow] Proton tab loading skeleton-e ache — connection/reload wait kore "
            "state abar detect korchi..."
        )
        refreshed = _refresh_tab_if_loading(core, proton_tab)
        if refreshed and refreshed.get("ok"):
            proton_info = refreshed
    github_info = read_page_info(core, github_tab) if github_tab else None
    github_url = (github_info or {}).get("url", "")
    github_body = (github_info or {}).get("body", "")
    github_body_low = github_body.lower()
    github_code_screen = bool(
        "github.com/account_verifications" in github_url
        and (
            "confirm your email" in github_body_low
            or "sent a code to" in github_body_low
            or "enter code" in github_body_low
            or "launch code" in github_body_low
        )
    )
    github_code_email = ""
    if github_code_screen:
        m = re.search(
            r"sent a code to\s+([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})",
            github_body,
            re.I,
        )
        if m:
            github_code_email = m.group(1).lower()
        else:
            ems = PROTON_EMAIL_RE.findall(github_body)
            if ems:
                github_code_email = ems[0].lower()

    proton_email = ""
    if proton_info:
        proton_email = _pick_proton_email(
            proton_info.get("body", ""), proton_info.get("title", ""), accounts
        )
    account_key, acct = _find_account(accounts, proton_email)
    acct = acct or {}

    # If Proton tab is absent but GitHub tab is present, try to locate the
    # active account from state (latest verified/partial one).
    if not acct and github_tab:
        for key, a in sorted(
            accounts.items(),
            key=lambda kv: kv[1].get("updated_at", ""),
            reverse=True,
        ):
            if a.get("proton_recovery_verified") and (
                a.get("account_created") or a.get("signup_done") or not a.get("account_ready")
            ):
                account_key, acct = key, a
                if not proton_email:
                    proton_email = str(a.get("proton_email") or key).lower()
                break

    proton_url = (proton_info or {}).get("url", "")
    proton_body = (proton_info or {}).get("body", "")

    # Logged-in Proton account page/inbox (not signup form, account email visible)
    proton_on_signup = "/mail/signup" in proton_url or "sign up" in (
        (proton_info or {}).get("title", "").lower()
    )
    proton_signed_in = bool(proton_tab and proton_email and not proton_on_signup)

    recovery_verified = bool(acct.get("proton_recovery_verified")) or bool(
        acct.get("proton_step2_done") and acct.get("proton_recovery_email")
    )

    stage = "FRESH"
    evidence = []
    if proton_signed_in:
        evidence.append(f"Proton tab: {proton_url[:100]}")
        evidence.append(f"Proton account: {proton_email}")
        if not recovery_verified:
            stage = "PROTON_RECOVERY"
            if "/recovery/email" in proton_url:
                evidence.append("Recovery email input page open")
            elif "/recovery" in proton_url:
                evidence.append("Account recovery overview page open")
            elif "mail.proton.me" in proton_url:
                evidence.append("Proton inbox open — recovery email still baki")
            else:
                evidence.append("Proton account page open — recovery verify baki")
        else:
            has_gh_account = bool(
                acct.get("username")
                and (acct.get("account_created") or acct.get("signup_done"))
            )
            if acct.get("account_ready"):
                stage = "COMPLETE"
                evidence.append("account_state: account_ready=true")
            elif has_gh_account:
                stage = "GITHUB_SETUP"
                evidence.append(
                    f"GitHub account created: {acct.get('username')} — setup incomplete"
                )
            else:
                stage = "GITHUB_SIGNUP"
                evidence.append("Proton recovery verified — GitHub signup baki")
                if github_code_screen:
                    evidence.append(
                        "GitHub email verification code screen open"
                        + (
                            f" (code sent to {github_code_email})"
                            if github_code_email
                            else ""
                        )
                    )
    elif github_tab:
        evidence.append(f"GitHub tab: {(github_info or {}).get('url', '')[:100]}")
        if acct.get("account_ready"):
            stage = "COMPLETE"
            evidence.append("account_state: account_ready=true")
        elif acct.get("proton_recovery_verified") and acct.get("account_created"):
            stage = "GITHUB_SETUP"
            evidence.append(
                f"GitHub account created: {acct.get('username')} — setup incomplete"
            )
        elif acct.get("proton_recovery_verified"):
            stage = "GITHUB_SIGNUP"
            evidence.append("Proton recovery verified — GitHub signup baki")
        elif acct.get("proton_step1_done"):
            stage = "PROTON_RECOVERY"
            evidence.append("Proton account created — recovery baki")
    elif proton_tab:
        if proton_on_signup:
            stage = "PROTON_SIGNUP"
            evidence.append(f"Proton signup tab open: {proton_url[:100]}")
        else:
            stage = "FRESH"
            evidence.append(f"Proton tab has no logged-in account: {proton_url[:80]}")

    # Completed / remaining steps based on detected facts + state flags
    done = []
    remaining = []
    proton_done = bool(
        proton_signed_in
        or acct.get("proton_step1_done")
        or acct.get("proton_logged_in")
    )
    if proton_done:
        done.append("Proton account create + login")
    else:
        remaining.append("Proton account create + login")
    if recovery_verified:
        done.append("Proton recovery email verify")
    else:
        remaining.append("Proton recovery email add + verify")
    gh_created = bool(acct.get("account_created") or acct.get("signup_done"))
    if gh_created:
        done.append("GitHub account create")
    else:
        remaining.append("GitHub account create (Proton launch code)")
    if acct.get("account_ready"):
        done.append("GitHub full setup + token")
    else:
        remaining.append("GitHub post-signup setup + token")

    next_step = NEXT_STEP.get(stage, "")
    if stage == "GITHUB_SIGNUP" and github_code_screen:
        next_step = (
            "GitHub email verification code screen open — Proton Mail theke launch "
            "code niye verify kore baki setup complete korbo."
        )

    return {
        "port": port,
        "stage": stage,
        "stage_label": STAGE_LABELS.get(stage, stage),
        "next_step": next_step,
        "proton_email": proton_email,
        "proton_url": proton_url,
        "proton_body_head": " ".join(proton_body.split())[:300],
        "proton_signed_in": proton_signed_in,
        "recovery_verified": recovery_verified,
        "account_key": account_key,
        "account": dict(acct),
        "username": acct.get("username", ""),
        "done_steps": done,
        "remaining_steps": remaining,
        "evidence": evidence,
        "tabs": [
            {"id": t.get("id"), "url": t.get("url"), "title": t.get("title")}
            for t in tabs
        ],
        "has_github_tab": bool(github_tab),
        "github_tab_url": github_url,
        "github_code_screen": github_code_screen,
        "github_code_email": github_code_email,
        "has_proton_tab": bool(proton_tab),
        "has_temp_tab": bool(temp_tab),
        "has_thc_tab": bool(thc_tab),
        "detected_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def log_flow_state(info, log_fn=print):
    port = info.get("port")
    log_fn("[flow] ================= STATE DETECTION =================")
    log_fn(
        f"[flow] Open Opera debug port: {port if port else 'nei'} | "
        f"stage={info.get('stage')} ({info.get('stage_label')})"
    )
    if info.get("proton_email"):
        log_fn(
            f"[flow] Account: {info.get('proton_email')} | "
            f"github username={info.get('username') or '-'} | "
            f"recovery_verified={info.get('recovery_verified')}"
        )
    if info.get("evidence"):
        for ev in info["evidence"]:
            log_fn(f"[flow] evidence: {ev}")
    if info.get("done_steps"):
        log_fn("[flow] Age kora hoyeche : " + "; ".join(info["done_steps"]))
    if info.get("remaining_steps"):
        log_fn("[flow] Baki ache        : " + "; ".join(info["remaining_steps"]))
    if info.get("next_step"):
        log_fn(f"[flow] Ekhon korbo      : {info['next_step']}")
    log_fn("[flow] =================================================")


def opera_process_running():
    """Opera-r main process khola ache kina (debug port chara-o)."""
    try:
        import psutil

        for proc in psutil.process_iter(["name", "cmdline"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if not any(
                    k in name
                    for k in ("opera", "chrom", "chrome", "headless_shell")
                ):
                    continue
                cmd = " ".join(proc.info.get("cmdline") or [])
                if "--type=" in cmd:
                    continue
                return True
            except Exception:
                continue
    except Exception:
        return False
    return False


def resumable(info):
    return bool(info) and info.get("stage") in RESUME_STAGES
