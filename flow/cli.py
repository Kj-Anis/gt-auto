"""CLI loop for the automation (moved out of the monolithic script)."""

from . import detector, runner


def main(core):
    log = core.log
    try:
        from . import network

        network.start_offline_watcher()
    except Exception:
        pass
    log("=" * 64)
    log("GitHub account setup automation (Opera + temp-mail + mail.thc.org)")
    log("=" * 64)

    # Start menu: setup/resume chalu kora ba sudhu browser data clear kora
    # (Gmail/Google login rekhe). Default (Enter) = 1 = setup/resume.
    print("", flush=True)
    print("Ki korte chan?", flush=True)
    print("  1 = GitHub account setup / resume chalu korun", flush=True)
    print("  2 = Opera browser-er sob data clear korun (Gmail login rekhe)", flush=True)
    print("  0 = Exit", flush=True)
    menu_choice = ""
    while True:
        try:
            raw = input("Menu choice [1/2/0] (default 1): ").strip().lower()
        except EOFError:
            raw = ""
        if raw == "":
            menu_choice = "1"
            break
        if raw in ("1", "setup", "start"):
            menu_choice = "1"
            break
        if raw in ("2", "c", "clean", "clear", "cleanup"):
            menu_choice = "2"
            break
        if raw in ("0", "q", "quit", "exit"):
            menu_choice = "0"
            break
        print("Sothik option din: 1 = setup/resume, 2 = browser data clear, 0 = exit.", flush=True)

    if menu_choice == "0":
        log("[menu] Exit kora holo.")
        return 0

    if menu_choice == "2":
        log("[menu] Opera browser-er sob data clear korchi (Gmail/Google login rekhe)...")
        opera_exe = core.find_opera()
        if opera_exe is None:
            log("[error] Opera install kora paini. Opera install kore abar run korun.")
            return 1
        profile_dir = core.find_opera_profile(opera_exe)
        if profile_dir is None:
            log("[error] Opera profile folder pawa jayni. Opera ekbar open kore abar try korun.")
            return 1
        log(f"[menu] Opera exe     : {opera_exe}")
        log(f"[menu] Opera profile : {profile_dir}")
        try:
            rc = core._cycle_end_cleanup(opera_exe, profile_dir, True, False, True)
            log(
                f"[menu] Browser data clear complete (rc={rc}) — Gmail/Google login "
                "rakha hoyeche ebong fresh Opera open kora hoyeche."
            )
            return 0
        except Exception as e:
            log(f"[error] Browser data clear fail: {type(e).__name__}: {e}")
            return 1

    if not (
        getattr(core, "PASSWORD", "")
        and getattr(core, "PROTON_PASSWORD", "")
        and getattr(core, "GMAIL_VERIFY_BASE", "")
    ):
        log(
            "[error] PASSWORD / PROTON_PASSWORD / GMAIL_VERIFY_BASE set nei — "
            "github_signup.py-er pashe config_local.py (gitignored) banan "
            "othoba GITHUB_PASSWORD / PROTON_PASSWORD / GMAIL_VERIFY_BASE "
            "environment variable set korun."
        )
        return 1

    # Shuru-tei open Opera-er flow state detect kore dekhi (resume possible?)
    open_port = detector.find_open_opera_port()
    open_info = (
        detector.detect_flow_state(core, core.STATE_FILE, port=open_port)
        if open_port
        else None
    )
    if open_port and detector.resumable(open_info):
        log(
            "[flow] Open Opera-te choloman flow pawa gyeche — notun cycle clear na kore "
            "ekhane theke resume kora hobe."
        )
        detector.log_flow_state(open_info, log)
        # Detected state + done/remaining/next account_state.json-e-o save kori
        # (jate pore script/insan dujonei current obostha dekhote pare).
        try:
            if open_info.get("proton_email"):
                core.save_state(
                    open_info["proton_email"],
                    flow_stage=open_info.get("stage") or "",
                    flow_next_step=open_info.get("next_step") or "",
                    flow_done_steps="; ".join(open_info.get("done_steps") or []),
                    flow_remaining_steps="; ".join(
                        open_info.get("remaining_steps") or []
                    ),
                    flow_evidence=" | ".join((open_info.get("evidence") or [])[:4]),
                    flow_detected_at=open_info.get("detected_at") or "",
                )
        except Exception as e:
            log(f"[flow] state file update warning: {e}")
    else:
        opera_open = detector.opera_process_running()
        if opera_open and not open_port:
            log(
                "[flow] Opera process khola ache kintu automation debug port/CDP pawa jacche na — "
                "tai tab state detect kora jacche na."
            )
            log(
                "[flow] Ei obosthay resume kora jabe na; notun fresh cycle shuru hobe "
                "(fresh cycle shuru-te Opera bondho kore browser data clear kore)."
            )
        elif open_port:
            log(
                f"[flow] Open Opera ache (port {open_port}) kintu resumable stage nei "
                f"(stage={(open_info or {}).get('stage')}); notun fresh cycle shuru hobe."
            )
        else:
            log(
                "[flow] Open Opera nei — tai adha-kaj porjonto kono somvobona nei; "
                "notun fresh cycle shuru hobe."
            )

    resume_ready = bool(open_port and detector.resumable(open_info))
    if resume_ready:
        log(
            "[loop] Open Opera-te resumable state ache — loop count 0 ba 1 jei number-i din, "
            "prothome ei open state theke resume hobe; browser data clear hobe na."
        )

    loop_count = core.ask_loop_count()
    if loop_count == 0:
        log("[loop] ENDLESS mode selected (0): jotokhon na stop korchen cholbe.")
    else:
        log(f"[loop] Total {loop_count} bar ei sompurno cycle loop korbe.")
    if resume_ready:
        log(
            "[loop] Prothome current open Opera state resume hobe (data clear chara), "
            "tarpor loop rule onujayi porer cycle cholbe."
        )

    opera_exe = core.find_opera()
    if opera_exe is None:
        log("[error] Opera install kora paini. Opera install kore abar run korun.")
        return 1

    profile_dir = core.find_opera_profile(opera_exe)
    if profile_dir is None:
        log("[error] Opera profile folder pawa jayni. Opera ekbar open kore abar try korun.")
        return 1

    log(f"[opera] exe     : {opera_exe}")
    log(f"[opera] profile : {profile_dir}")

    run_no = 0
    while True:
        run_no += 1
        if loop_count == 0:
            log("")
            log("#" * 64)
            log(f"# LOOP CYCLE {run_no} / ENDLESS shuru hocche...")
            log("#" * 64)
        else:
            log("")
            log("#" * 64)
            log(f"# LOOP CYCLE {run_no} / {loop_count} shuru hocche...")
            log("#" * 64)

        more_cycles_after = (loop_count == 0) or (run_no < loop_count)
        rc = runner.run_cycle_with_resume(
            core, opera_exe, profile_dir, launch_fresh_after=not more_cycles_after
        )
        if rc == 3:
            log(
                "[loop] Proton Mail signup-er first step porjonto complete. "
                "Porer step gulo add kora porjonto program ekhanei thamche (Opera khola ache)."
            )
            return 0
        if rc not in (0, 2, 4):
            log(
                f"[loop] Cycle {run_no} sothik vabe shesh hoyni (rc={rc}); "
                "loop bondho korchi. Opera debug-er jonno khola rakha hoyeche."
            )
            return rc
        if rc == 2:
            log(
                f"[loop] Cycle {run_no}: GitHub account toiri hoyeche kintu porer kono step-e "
                "somoshya hoyeche; baki sob skip kore browser data clear kora hoyeche. "
                "Loop rule onujayi continue korchi..."
            )
        if rc == 4:
            log(
                f"[loop] Cycle {run_no}: Proton Mail IP block dekhiyechhe — baki sob step skip "
                "kore browser data clear kora hoyeche. "
                f"{core.PROTON_BLOCK_REST_MINUTES} minute rest niye abar chesta korbo..."
            )

        rest_minutes = (
            core.PROTON_BLOCK_REST_MINUTES
            if rc == 4
            else core.pick_cycle_rest_minutes()
        )

        if loop_count != 0 and run_no >= loop_count:
            log("=" * 64)
            if rc == 2:
                log(
                    f"[loop] Sob {loop_count} cycle shesh (kono cycle GitHub account somoshya-r "
                    "karone abort hoyeche, browser data clear done)"
                )
            elif rc == 4:
                log(
                    f"[loop] Sob {loop_count} cycle shesh (Proton IP block-er karone kono cycle "
                    "abort hoyeche, browser data clear done)"
                )
            else:
                log(f"[loop] Sob {loop_count} cycle sothik vabe shesh hoyeche: DONE")
            log("=" * 64)
            return 0

        log("=" * 64)
        if loop_count == 0:
            log(
                f"[loop] Cycle {run_no} (endless) shesh. Opera bondho; "
                f"{rest_minutes} minute rest er por Opera abar open kore next cycle shuru hobe."
            )
        else:
            log(
                f"[loop] Cycle {run_no}/{loop_count} shesh. Opera bondho; "
                f"{rest_minutes} minute rest er por Opera abar open kore next cycle shuru hobe."
            )
        log("=" * 64)
        core.rest_between_cycles(rest_minutes)
