# flow package

`github_signup.py`-এর flow control আলাদা module-এ ভাগ করা হয়েছে, যাতে পুরো
program safe থাকে আর ভবিষ্যতে সহজে modify করা যায়।

| Module | Kaj |
|---|---|
| `flow/network.py` | Internet connectivity probe, offline event record + background watcher, `wait_for_online()` (connection না আসা পর্যন্ত wait, auto-stop নয়), network error heuristic |
| `flow/detector.py` | Open Opera-র port/tabs + `account_state.json` দেখে বর্তমান stage detect করা (`FRESH` / `PROTON_SIGNUP` / `PROTON_RECOVERY` / `GITHUB_SIGNUP` / `GITHUB_SETUP` / `COMPLETE`), কোন কাজ আগে হয়েছে / বাকি আছে / এখন কী করতে হবে তা log + return করা; GitHub `/account_verifications` code screen (`github_code_screen`) detect করা; loading skeleton tab hole online wait + reload |
| `flow/runner.py` | Detected stage থেকে resume করা (`run_cycle_with_resume`, `resume_cycle`), stage handler গুলো (`PROTON_RECOVERY`, `GITHUB_SIGNUP`, `GITHUB_SETUP`, `COMPLETE`), existing GitHub code screen-এ Proton Mail launch code verify করা, unverified recovery email থাকলে নতুন alias না বানিয়ে সেটাই verify করা, recovery email field fill (raw typing → insertText → DOM fallback) + `Add and verify` hybrid click verify, network drop hole connection wait করে stage abar try করা |
| `flow/cli.py` | Loop/CLI entry — start-এ open Opera state detect+log করে, তারপর fresh cycle বা resume চালায়; loop/rest rule `github_signup.py`-এর config মানে |

## Kivabe modify korben

- Connectivity probe endpoint/interval: `flow/network.py` (`_probe_once`, `start_offline_watcher`, `CACHE_SECONDS`)।
- নতুন stage বা stage detection rule: `flow/detector.py` (`STAGES`, `STAGE_LABELS`, `NEXT_STEP`, `detect_flow_state`)।
- Stage handler / resume behavior: `flow/runner.py` (`resume_cycle`, `_handle_*_stage`, `run_cycle_with_resume`)।
- CLI loop/rest/prompt: `flow/cli.py`।

মূল `github_signup.py`-এর `main()` এখন শুধু `flow.cli.main(sys.modules[__name__])` call করে;
core helper/config (`PASSWORD`, `PROTON_PASSWORD`, `RawCDP`, `finish_proton_recovery_raw`,
`run_github_signup_with_proton_phase`, `run_github_post_signup_setup`, `run_one_cycle`,
`_cycle_end_cleanup`, `STATE_FILE`, `log`, ...) আগের জায়গাতেই আছে এবং flow module
সেগুলো `core` parameter দিয়ে access করে।
