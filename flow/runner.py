"""Run or resume an automation cycle.

The runner inspects the currently open Opera browser + account_state.json,
understands which flow stage the program is at, and continues from the next
requirement (Proton recovery -> GitHub signup -> GitHub setup -> cleanup).
Network drops are waited out and the stage is retried instead of aborting.
"""

import re
import time

from . import detector, network


def _log(core, msg):
    core.log(msg)


def _ts():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _flow_fields(
    stage,
    next_step,
    evidence=None,
    extra=None,
    done_steps=None,
    remaining_steps=None,
):
    data = {
        "flow_stage": stage,
        "flow_next_step": next_step,
        "flow_detected_at": _ts(),
    }
    if evidence:
        data["flow_evidence"] = " | ".join(str(x) for x in evidence[:4])
    if done_steps:
        data["flow_done_steps"] = "; ".join(str(x) for x in done_steps)
    if remaining_steps:
        data["flow_remaining_steps"] = "; ".join(str(x) for x in remaining_steps)
    if extra:
        data.update(extra)
    return data


def _activate_tab(core, port, tab_id):
    try:
        core._cdp_http_json(port, f"/json/activate/{tab_id}")
    except Exception:
        pass


def _attach_proton_page(core, port):
    targets = []
    try:
        targets = core._cdp_http_json(port, "/json/list")
    except Exception:
        targets = []
    tab = None
    for pref in ("account.proton.me", "mail.proton.me"):
        for t in targets:
            if t.get("type") == "page" and pref in (t.get("url") or ""):
                tab = t
                break
        if tab:
            break
    if not tab:
        return None, None
    _activate_tab(core, port, tab.get("id"))
    time.sleep(0.5)
    page = core.RawCDP(tab["webSocketDebuggerUrl"])
    try:
        page.send("Page.bringToFront", {})
    except Exception:
        pass
    return page, tab


def _page_ready_or_reload(core, page, timeout=35):
    """Wait for Proton account page skeleton loading to finish; if stuck (or
    offline error page) wait for internet and reload (up to 3 times)."""
    end = time.time() + timeout
    reloads = 0
    last_reload = 0.0
    while time.time() < end:
        try:
            body = (page.eval("(document.body && document.body.innerText) || ''") or "").strip()
        except Exception:
            body = ""
        low = body.lower()
        loading = (
            not body
            or "loading proton account" in low
            or "err_internet_disconnected" in low
            or "err_name_not_resolved" in low
            or "err_connection" in low
            or "check your connection" in low
            or (len(body) < 120 and "proton" in low)
        )
        if not loading:
            return True
        if not network.is_online():
            network.wait_for_online(log_fn=core.log, label="Proton account page")
            end = time.time() + timeout
            last_reload = 0.0
        now = time.time()
        if reloads < 3 and (last_reload == 0.0 or (now - last_reload) >= 7.0):
            reloads += 1
            last_reload = now
            core.log(
                f"[flow] Proton account page skeleton/error-e atke ache; reload korchi "
                f"({reloads}/3)..."
            )
            try:
                page.send("Page.reload", {})
            except Exception:
                pass
            time.sleep(2.0)
        time.sleep(0.7)
    return False


_RECOVERY_ROW_FIND_JS = (
    "(()=>{const vis=e=>{try{const r=e.getBoundingClientRect(); const cs=getComputedStyle(e);"
    " return r.width>0&&r.height>0&&cs.visibility!=='hidden'&&cs.display!=='none'&&cs.opacity!=='0';}catch(x){return false;}};"
    " let els=[...document.querySelectorAll('button,[role=\"button\"],a,li,div,span,h3,h4,p')].filter(e=>{"
    "  const t=(e.innerText||'').trim(); return vis(e) && t.length<200 && /email verification/i.test(t) && !/sms/i.test(t);});"
    " els.sort((a,b)=>((a.innerText||'').length-(b.innerText||'').length));"
    " let e=els.find(x=>/^email verification$/i.test((x.innerText||'').trim())) || els[0];"
    " if(!e){ els=[...document.querySelectorAll('button,[role=\"button\"],a,div,span')].filter(e=>{"
    "  const t=(e.innerText||'').trim(); return vis(e) && t.length<120 && /add an email address/i.test(t);});"
    "  e=els[0]; }"
    " if(!e) return null; const c=e.closest('button,[role=\"button\"],a,li') || e;"
    " const r=c.getBoundingClientRect(); if(r.width<=0||r.height<=0) return null;"
    " return c;})()"
)

_RECOVERY_INPUT_JS = "!!document.querySelector('#recovery-email-input')"


def _ensure_recovery_email_page(core, page, port, proton_email=""):
    """On Account recovery overview page, click 'Email verification' row so the
    recovery email input page opens (needed for finish_proton_recovery_raw
    resume mode). Returns True if input field is visible."""
    if core._raw_eval_truthy(page, _RECOVERY_INPUT_JS):
        return True
    try:
        url = page.eval("location.href || ''") or ""
    except Exception:
        url = ""
    body = ""
    try:
        body = (page.eval("(document.body && document.body.innerText) || ''") or "")
    except Exception:
        pass
    low = body.lower()
    on_recovery_overview = (
        "/recovery" in url
        and (
            "email verification" in low
            or "add recovery options" in low
            or "password reset options" in low
        )
    )
    if not on_recovery_overview:
        return False
    core.log(
        "[flow] Account recovery overview page detected — 'Email verification' row click korchi..."
    )
    try:
        core._raw_click_element(
            page,
            _RECOVERY_ROW_FIND_JS,
            "Email verification row (resume)",
            wait=0.8,
            verify_js=_RECOVERY_INPUT_JS,
            verify_timeout=10.0,
            attempts=3,
        )
        if core._raw_eval_truthy(page, _RECOVERY_INPUT_JS):
            return True
    except Exception as e:
        core.log(f"[flow] Email verification row click warning: {e}")
    # Direct URL fallback: /u/N/mail/recovery/email
    try:
        m = re.search(r"/u/(\d+)/", url)
        u = m.group(1) if m else "1"
        target = f"https://account.proton.me/u/{u}/mail/recovery/email"
        core.log(f"[flow] Recovery email page-e direct navigate korchi: {target}")
        page.send("Page.navigate", {"url": target})
        if core._raw_wait_js(page, _RECOVERY_INPUT_JS, timeout=25.0):
            return True
    except Exception as e:
        core.log(f"[flow] recovery email direct navigate warning: {e}")
    return core._raw_eval_truthy(page, _RECOVERY_INPUT_JS)


def _dump_signup_debug(core, port, label="error_github_signup_resume"):
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=30000)
            ctx = br.contexts[0] if br.contexts else None
            if ctx:
                pg = next(
                    (x for x in ctx.pages if "github.com" in (x.url or "")), None
                )
                if pg is not None:
                    core.dump_debug(pg, label)
    except Exception:
        pass


def _handle_proton_recovery_stage(core, port, info):
    proton_email = info.get("proton_email") or ""
    if not proton_email:
        raise RuntimeError("Proton recovery stage-e account email detect kora jayni.")
    acct = info.get("account") or {}
    proton_username = acct.get("proton_username") or proton_email.split("@", 1)[0]
    core.log(
        f"[flow] PROTON_RECOVERY stage: account={proton_email}; recovery email add/verify korchi..."
    )
    # State save early — jate recovery fail korleo account info state-e thake.
    core.save_state(
        proton_email,
        password=core.PASSWORD,
        proton_username=proton_username,
        proton_email=proton_email,
        proton_step1_done=True,
        proton_captcha_done=True,
        proton_logged_in=True,
        proton_recovery_verified=bool(acct.get("proton_recovery_verified")),
        **_flow_fields(
            "PROTON_RECOVERY",
            "Recovery email add + verify -> Back to inbox",
            evidence=info.get("evidence"),
            done_steps=info.get("done_steps"),
            remaining_steps=info.get("remaining_steps"),
        ),
    )
    page, tab = _attach_proton_page(core, port)
    if page is None:
        raise RuntimeError("Proton tab pawa jayni (recovery resume).")
    try:
        _page_ready_or_reload(core, page, timeout=35)
        url = page.eval("location.href || ''") or ""
        body = ""
        try:
            body = (page.eval("(document.body && document.body.innerText) || ''") or "")
        except Exception:
            pass
        low = body.lower()
        # Recovery overview page hole Email verification row click kore input page khuli
        if "/recovery" in url and "mail.proton.me" not in url:
            if not core._raw_eval_truthy(page, _RECOVERY_INPUT_JS):
                _ensure_recovery_email_page(core, page, port, proton_email)
        # Recovery email page already open (resume mode) hole account match verify
        if core._raw_eval_truthy(page, _RECOVERY_INPUT_JS):
            if proton_email.lower() not in low:
                core._raw_wait_js(
                    page,
                    "((document.body&&document.body.innerText)||'').toLowerCase().includes("
                    + repr(proton_email.lower())
                    + ")",
                    timeout=15.0,
                )
        recovery_email = core.finish_proton_recovery_raw(
            page, port, core.PROTON_PASSWORD, proton_email
        )
        try:
            inbox_url = page.eval("location.href || ''") or ""
        except Exception:
            inbox_url = "https://mail.proton.me/u/1/inbox#category=primary"
        core.log(
            f"[verify] Proton recovery COMPLETE: recovery={recovery_email} | inbox={inbox_url}"
        )
        core.save_state(
            proton_email,
            password=core.PASSWORD,
            proton_username=proton_username,
            proton_email=proton_email,
            proton_step1_done=True,
            proton_captcha_done=True,
            proton_logged_in=True,
            proton_recovery_email=recovery_email,
            proton_recovery_verified=True,
            proton_inbox_url=inbox_url,
            proton_step2_done=True,
            **_flow_fields(
                "GITHUB_SIGNUP",
                "GitHub signup tab khule Proton Mail launch code diye account create",
                evidence=["Proton recovery email verified", f"inbox={inbox_url[:80]}"],
                done_steps=[
                    "Proton account create + login",
                    "Proton recovery email verify",
                ],
                remaining_steps=[
                    "GitHub account create (Proton launch code)",
                    "GitHub post-signup setup + token",
                ],
            ),
        )
    finally:
        try:
            page.close()
        except Exception:
            pass


def _resume_github_code_verification(core, port, proton_email):
    """Existing GitHub email-verification tab theke launch code verify kore
    username resolve kore return kore. Notun signup tab khole na."""
    core.log(
        "[flow] GitHub email verification code screen detect hoyeche — notun signup "
        "tab na khule existing tab-e Proton Mail-er launch code verify korchi..."
    )
    code = core.wait_github_launch_code_in_proton_raw(
        port, timeout=core.GMAIL_CODE_TIMEOUT, proton_email=proton_email
    )
    core.log(
        f"[verify] GitHub launch code pawa gese ({len(code)} chars); existing "
        "verification tab-e bosachchi..."
    )
    time.sleep(0.6)
    with core.sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(
            f"http://127.0.0.1:{port}", timeout=60000
        )
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        verify_pages = [
            pg
            for pg in context.pages
            if "github.com/account_verifications" in (pg.url or "")
        ]
        if not verify_pages:
            verify_pages = [
                pg for pg in context.pages if "github.com" in (pg.url or "")
            ]
        if not verify_pages:
            raise RuntimeError("GitHub verification tab pawa jayni (resume).")
        gh_page = verify_pages[0]
        gh_page.bring_to_front()
        time.sleep(0.5)
        if not core.enter_launch_code(gh_page, code):
            raise RuntimeError(
                "GitHub launch code verify kora jayni (code expired/invalid hote pare)."
            )
        username = ""
        t0 = time.time()
        while time.time() - t0 < 22:
            try:
                u = gh_page.url or ""
                if "account_verifications" not in u:
                    username = (core.get_logged_in_user(gh_page) or "").strip()
                    if username:
                        break
            except Exception:
                pass
            time.sleep(0.8)
        if not username:
            try:
                core.log(
                    "[flow] code verify-er por username page-e dekha jayni; "
                    "github.com home theke check korchi..."
                )
                gh_page.goto(
                    "https://github.com/", wait_until="domcontentloaded", timeout=60000
                )
                time.sleep(1.8)
                username = (core.get_logged_in_user(gh_page) or "").strip()
            except Exception as ge:
                core.log(f"[flow] GitHub home check warning: {ge}")
        if not username:
            try:
                core.log(
                    "[flow] code verify-er por auto-login dhora jayni; Proton email + "
                    "password diye login chesta korchi..."
                )
                core.github_login(
                    gh_page, proton_email, core.PASSWORD, username=None
                )
                username = (core.get_logged_in_user(gh_page) or "").strip()
            except Exception as le:
                core.log(f"[flow] fallback login warning: {type(le).__name__}: {le}")
        if not username:
            raise RuntimeError(
                "GitHub launch code verify-er por username detect kora jayni."
            )
        core.log(
            f"[verify] GitHub launch code accepted; username resolved: {username}"
        )
        return username, code


def _handle_github_signup_stage(core, port, info, opera_exe=None, profile_dir=None, launch_fresh_after=True):
    proton_email = info.get("proton_email") or ""
    if not proton_email:
        acct = info.get("account") or {}
        proton_email = (acct.get("proton_email") or acct.get("email") or "").strip()
    if not proton_email:
        raise RuntimeError("GitHub signup stage-e Proton account email detect kora jayni.")
    resume_code_screen = bool(info.get("github_code_screen"))
    emulator_used = False
    if resume_code_screen:
        code_email = (info.get("github_code_email") or "").strip().lower()
        if code_email and code_email != proton_email.lower():
            raise RuntimeError(
                f"GitHub verification tab-e onno email ({code_email}) dekha jacche, "
                f"expected {proton_email}."
            )
        core.log(
            f"[flow] GITHUB_SIGNUP stage (resume): {proton_email} — existing GitHub "
            "email verification tab theke launch code verify korchi..."
        )
        gh_username = None
        try:
            gh_username, _gh_code = _resume_github_code_verification(
                core, port, proton_email
            )
            core.log(
                f"[verify] GitHub account create COMPLETE: username={gh_username} | "
                f"email={proton_email}"
            )
        except Exception as e:
            core.log(
                f"[error] GitHub signup resume failed: {type(e).__name__}: {e}"
            )
            _dump_signup_debug(core, port)
            raise
    else:
        core.log(f"[flow] GITHUB_SIGNUP stage: {proton_email} diye GitHub account create korchi...")
        try:
            gh_tab = core._cdp_http_json(
                port,
                f"/json/new?{core.urllib.parse.quote(core.GITHUB_HOME_URL, safe='')}",
                method="PUT",
            )
            if gh_tab and gh_tab.get("id"):
                _activate_tab(core, port, gh_tab["id"])
            time.sleep(1.2)
        except Exception as te:
            core.log(f"[github] GitHub signup tab open warning: {te}")
        try:
            core.enforce_single_maximized_opera(port)
        except Exception as e:
            core.log(f"[opera] window enforce warning: {e}")
        core.log(
            "[stage] Proton signup + login COMPLETE. Ekhon Proton Mail-er code diye "
            "GitHub account create korchi..."
        )
        gh_username = None
        try:
            signup_fn = getattr(core, "run_github_signup_with_proton_or_emulator", None)
            if signup_fn is not None:
                gh_username, _gh_code, emulator_used = signup_fn(
                    port, proton_email, core.PASSWORD
                )
            else:
                gh_username, _gh_code = core.run_github_signup_with_proton_phase(
                    port, proton_email, core.PASSWORD
                )
            core.log(
                f"[verify] GitHub account create COMPLETE: username={gh_username} | email={proton_email}"
                + (" (virtual Android phone)" if emulator_used else "")
            )
        except Exception as e:
            core.log(f"[error] GitHub account create failed: {type(e).__name__}: {e}")
            _dump_signup_debug(core, port)
            raise
    if emulator_used:
        token_rec = core.find_saved_token(proton_email, gh_username) or {}
        token_note = token_rec.get("note") or ""
        core.save_state(
            proton_email,
            username=gh_username,
            code=_gh_code,
            password=core.PASSWORD,
            account_created=True,
            signup_done=True,
            logged_in=True,
            token_done=True,
            token_note=token_note,
            token_created_at=token_rec.get("created_at") or "",
            token_file=str(core.TOKEN_FILE),
            token_scope=core.TOKEN_SCOPE,
            token_verified=True,
            token_pushed_public=False,
            account_ready=True,
            account_partial=False,
            last_error="",
            last_done_at=_ts(),
            **_flow_fields(
                "COMPLETE",
                "Cycle complete — cleanup",
                evidence=[f"GitHub username={gh_username}"],
                done_steps=[
                    "Proton account create + login",
                    "Proton recovery email verify",
                    "GitHub account create + classic codespace PAT (phone emulator)",
                ],
                remaining_steps=[],
            ),
        )
        core.log("")
        core.log("=" * 64)
        core.log("ALL DONE (virtual Android phone GitHub + PAT flow)")
        core.log(f"  account email : {proton_email}")
        core.log(f"  username      : {gh_username}")
        core.log("  password      : (hidden)")
        core.log(
            f"  token         : {token_note} (scope=codespace, No expiration, "
            f"saved in {core.TOKEN_FILE.name}, value hidden)"
        )
        core.log("=" * 64)
        if opera_exe is not None and profile_dir is not None:
            return core._cycle_end_cleanup(
                opera_exe, profile_dir, True, False, launch_fresh_after
            )
        return None
    core.save_state(
        proton_email,
        username=gh_username,
        code=_gh_code,
        password=core.PASSWORD,
        account_created=True,
        signup_done=True,
        logged_in=True,
        **_flow_fields(
            "GITHUB_SETUP",
            "GitHub login/browse/profile/repo/codespace/token setup",
            evidence=[f"GitHub username={gh_username}"],
            done_steps=[
                "Proton account create + login",
                "Proton recovery email verify",
                "GitHub account create",
            ],
            remaining_steps=["GitHub post-signup setup + token"],
        ),
    )
    return gh_username


def _handle_github_setup_stage(core, port, info, opera_exe, profile_dir, launch_fresh_after):
    proton_email = info.get("proton_email") or ""
    acct = info.get("account") or {}
    if not proton_email:
        proton_email = (acct.get("proton_email") or acct.get("email") or "").strip()
    gh_username = info.get("username") or acct.get("username") or ""
    if not (proton_email and gh_username):
        raise RuntimeError(
            "GitHub setup stage-er jonno Proton email / GitHub username state-e nei."
        )
    core.log(
        f"[flow] GITHUB_SETUP stage: account={proton_email} | github={gh_username} — "
        "baki setup continue korchi..."
    )
    try:
        (
            repo_url,
            blob_url,
            display_name,
            bio,
            codespace_name,
            token_note,
        ) = core.run_github_post_signup_setup(
            port, gh_username, proton_email, core.PASSWORD
        )
    except Exception as setup_err:
        if network.looks_like_network_error(setup_err, core) or not network.is_online():
            raise
        setup_err_text = f"{type(setup_err).__name__}: {setup_err}"
        core.log(
            f"[error] GitHub account ({proton_email} / {gh_username}) toiri hoyeche, "
            f"kintu baki setup sompurno hoyni: {setup_err_text}"
        )
        core.log(
            "[skip] GitHub account-e somoshya dhore niye baki sob step skip korchi; "
            "ekhon browser data clear program-e jump korchi..."
        )
        try:
            _dump_signup_debug(core, port, "error_after_signup_github")
        except Exception:
            pass
        try:
            core.save_state(
                proton_email,
                username=gh_username,
                password=core.PASSWORD,
                account_created=True,
                signup_done=True,
                account_partial=True,
                account_ready=False,
                last_error=setup_err_text,
                last_failed_at=_ts(),
                **_flow_fields(
                    "GITHUB_SETUP",
                    "Setup aborted — cleanup kore next loop",
                    evidence=[setup_err_text[:120]],
                ),
            )
        except Exception:
            pass
        return core._cycle_end_cleanup(
            opera_exe, profile_dir, False, True, launch_fresh_after
        )
    core.save_state(
        proton_email,
        username=gh_username,
        password=core.PASSWORD,
        account_created=True,
        signup_done=True,
        account_ready=True,
        account_partial=False,
        last_error="",
        last_done_at=_ts(),
        **_flow_fields(
            "COMPLETE",
            "Cycle complete — cleanup",
            evidence=[f"repo={repo_url}"],
            done_steps=[
                "Proton account create + login",
                "Proton recovery email verify",
                "GitHub account create",
                "GitHub post-signup setup + token",
            ],
            remaining_steps=[],
        ),
    )
    profile_url = f"https://github.com/{gh_username}"
    core.log("")
    core.log("=" * 64)
    core.log("ALL DONE")
    core.log(f"  account email : {proton_email}")
    core.log(f"  proton inbox  : {acct.get('proton_inbox_url') or '-'}")
    core.log(f"  username      : {gh_username}")
    core.log("  password      : (hidden)")
    core.log(f"  name          : {display_name}")
    core.log(f"  bio           : {bio}")
    core.log(f"  profile       : {profile_url}")
    core.log(f"  repository    : {repo_url}")
    core.log(f"  program file  : {blob_url}")
    core.log(f"  codespace     : {codespace_name}")
    core.log(
        f"  token         : {token_note} (scope=codespace, No expiration, "
        f"saved in {core.TOKEN_FILE.name}, value hidden)"
    )
    core.log("=" * 64)
    core.log(
        "Cycle complete. Opera browser data clear kore fresh kora hocche "
        "(Gmail login rakha hobe)..."
    )
    return core._cycle_end_cleanup(
        opera_exe, profile_dir, True, False, launch_fresh_after
    )


def resume_cycle(core, port, info, opera_exe, profile_dir, launch_fresh_after=True):
    """Resume from detected stage until cleanup/failure.

    Network drop hole connection wait kore stage abar try kore; protiti
    attempt-er age open Opera theke state abar detect kore."""
    net_failures = 0
    stage_fail_counts = {}
    while True:
        info = detector.detect_flow_state(core, core.STATE_FILE, port=port)
        detector.log_flow_state(info, core.log)
        stage = info.get("stage")
        if not detector.resumable(info):
            core.log(
                f"[flow] Resume kora jay emon stage pawa jayni (stage={stage}); "
                "Opera khola rekhe diyechi."
            )
            return 1
        try:
            stage_started = time.time()
            if stage == "PROTON_RECOVERY":
                _handle_proton_recovery_stage(core, port, info)
            elif stage == "GITHUB_SIGNUP":
                _signup_rc = _handle_github_signup_stage(
                    core,
                    port,
                    info,
                    opera_exe=opera_exe,
                    profile_dir=profile_dir,
                    launch_fresh_after=launch_fresh_after,
                )
                if isinstance(_signup_rc, int):
                    return _signup_rc
            elif stage == "GITHUB_SETUP":
                return _handle_github_setup_stage(
                    core, port, info, opera_exe, profile_dir, launch_fresh_after
                )
            elif stage == "COMPLETE":
                acct = info.get("account") or {}
                proton_email = info.get("proton_email") or acct.get("proton_email") or ""
                if proton_email:
                    try:
                        core.save_state(
                            proton_email,
                            account_ready=True,
                            account_partial=False,
                            last_error="",
                            last_done_at=_ts(),
                            **_flow_fields(
                                "COMPLETE",
                                "Cycle complete — cleanup",
                                done_steps=info.get("done_steps"),
                                remaining_steps=[],
                            ),
                        )
                    except Exception:
                        pass
                return core._cycle_end_cleanup(
                    opera_exe, profile_dir, True, False, launch_fresh_after
                )
            net_failures = 0
            stage_fail_counts.pop(stage, None)
        except Exception as e:
            offline = False
            try:
                offline = not network.is_online(force=True)
            except Exception:
                offline = False
            had_outage = network.offline_detected_since(stage_started)
            if offline or had_outage or network.looks_like_network_error(e, core):
                net_failures += 1
                core.log(
                    f"[net] {stage} stage-e network problem: {type(e).__name__}: {e}; "
                    "connection asha porjonto wait kore abar chesta korchi..."
                )
                try:
                    network.wait_for_online(log_fn=core.log, label=stage)
                except Exception as ne:
                    core.log(f"[error] {ne}")
                    return 1
                if net_failures > 12:
                    core.log(
                        f"[error] {stage} stage-e bar bar network/timeout problem "
                        f"({net_failures} bar); Opera khola rekhe thamchi."
                    )
                    return 1
                time.sleep(2.0)
                continue
            fail_n = stage_fail_counts.get(stage, 0) + 1
            stage_fail_counts[stage] = fail_n
            if fail_n <= 2:
                core.log(
                    f"[flow] {stage} stage-e transient somoshya: {type(e).__name__}: {e}; "
                    f"page/state abar detect kore retry korchi ({fail_n}/2)..."
                )
                try:
                    core._raw_activate_page(port, "account.proton.me")
                    targets = core._cdp_http_json(port, "/json/list") or []
                    t = next(
                        (
                            x
                            for x in targets
                            if x.get("type") == "page"
                            and (
                                "account.proton.me" in (x.get("url") or "")
                                or "mail.proton.me" in (x.get("url") or "")
                            )
                        ),
                        None,
                    )
                    if t and t.get("webSocketDebuggerUrl") and stage == "PROTON_RECOVERY":
                        pg = core.RawCDP(t["webSocketDebuggerUrl"])
                        try:
                            core.log(
                                "[flow] Proton recovery page reload kore abar chesta korchi..."
                            )
                            pg.send("Page.reload", {})
                            time.sleep(2.5)
                        finally:
                            try:
                                pg.close()
                            except Exception:
                                pass
                except Exception:
                    pass
                time.sleep(2.0)
                continue
            core.log(f"[error] {stage} resume failed: {type(e).__name__}: {e}")
            core.log(
                "Opera window khola rakha hoyeche; abar run korle ei state theke resume korbe."
            )
            return 1


def run_cycle_with_resume(core, opera_exe, profile_dir, launch_fresh_after=True):
    """Entry used by the CLI loop for each cycle.

    - Open Opera-te resumable flow thakle browser clear na kore resume kore.
    - Na thakle normal fresh cycle chaliye.
    - Internet break-er karone fresh cycle fail korle connection wait kore
      open state theke resume kore (ba fresh cycle abar chesta kore)."""
    fresh_retries = 0
    while True:
        port = detector.find_open_opera_port()
        info = detector.detect_flow_state(core, core.STATE_FILE, port=port) if port else None
        if port and detector.resumable(info):
            core.log(
                "[flow] Open Opera-te choloman automation flow dhora porlo — "
                "browser data clear na kore ekhane theke resume korchi."
            )
            detector.log_flow_state(info, core.log)
            return resume_cycle(
                core, port, info, opera_exe, profile_dir, launch_fresh_after
            )

        t_start = time.time()
        try:
            rc = core.run_one_cycle(opera_exe, profile_dir, launch_fresh_after)
        except Exception as e:
            offline = False
            try:
                offline = not network.is_online(force=True)
            except Exception:
                offline = False
            if not (offline or network.looks_like_network_error(e, core)):
                raise
            core.log(
                f"[net] Cycle cholte giye network problem: {type(e).__name__}: {e}; "
                "connection wait kore abar chesta korbo..."
            )
            network.wait_for_online(log_fn=core.log, label="cycle")
            rc = 1

        if rc == 1:
            offline_now = False
            try:
                offline_now = not network.is_online(force=True)
            except Exception:
                offline_now = False
            err_text = str(getattr(core, "LAST_CYCLE_ERROR", "") or "")
            was_net = (
                offline_now
                or network.offline_detected_since(t_start)
                or network.looks_like_network_error(Exception(err_text), core)
            )
            if was_net:
                core.log(
                    "[net] Cycle fail-er karon internet connection mone hocche; "
                    "connection asha porjonto wait kore open Opera state theke resume korbo..."
                )
                try:
                    network.wait_for_online(log_fn=core.log, label="cycle-recovery")
                except Exception as e:
                    core.log(f"[error] {e}")
                    return 1
                p2 = detector.find_open_opera_port()
                if p2:
                    info2 = detector.detect_flow_state(core, core.STATE_FILE, port=p2)
                    detector.log_flow_state(info2, core.log)
                    if detector.resumable(info2):
                        return resume_cycle(
                            core, p2, info2, opera_exe, profile_dir, launch_fresh_after
                        )
                fresh_retries += 1
                if fresh_retries <= 2:
                    core.log(
                        "[net] Open Opera-te resumable stage nei — connection abar ache, "
                        f"notun fresh cycle abar chesta korchi ({fresh_retries}/2)..."
                    )
                    time.sleep(2.0)
                    continue
        return rc
