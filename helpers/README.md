# Platform helpers

`run.sh` / `run.bat` delegate to one helper per environment so OS/cloud
differences stay out of `github_signup.py` and `phone_github.py`.

| Environment | Helper | Used by |
|---|---|---|
| Windows | `helpers/windows.ps1` | `run.bat` (or call directly in PowerShell) |
| Local Linux desktop / Xvfb | `helpers/linux.sh` | `run.sh` on Linux |
| InstaBox cloud sandbox | `helpers/instabox_railway.sh` | `run.sh` when InstaBox markers found |
| Railway Linux container | `helpers/instabox_railway.sh` | `run.sh` when `RAILWAY*` / `/opt/railway` found |

Each helper:
1. ensures Python `.venv` + dependencies,
2. ensures Chromium/Chrome (and on Linux/cloud tesseract + Xvfb),
3. launches the AI Studio applet browser with CDP `9222` and the right
   per-environment profile directory,
4. runs `github_signup.py` with `GT_USE_EMULATOR=auto`.

## Examples

```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File helpers\windows.ps1
powershell -ExecutionPolicy Bypass -File helpers\windows.ps1 -Loop 1 -Headless
powershell -ExecutionPolicy Bypass -File helpers\windows.ps1 -SetupOnly
```

```bash
# Local Linux
./helpers/linux.sh --loop 1
./helpers/linux.sh --headless --rest 0

# InstaBox or Railway
./helpers/instabox_railway.sh --loop 1
./run.sh --loop 1        # auto-detects InstaBox/Railway and delegates
```

## Profile directories

| Environment | Default emulator profile |
|---|---|
| Windows | `%LOCALAPPDATA%\gt-auto\aist_profile` |
| Local Linux | `~/.gt-auto/aist_profile` |
| InstaBox | `/tmp/aist_profile` (keeps existing Google login) |
| Railway | `/opt/gt-auto/.aist_profile` if writable, else `/tmp/aist_profile` |

Override with `GT_EMULATOR_PROFILE_DIR=/path/to/profile`.

## Overrides

- `GT_EMULATOR_CDP_URL` — default `http://127.0.0.1:9222`
- `GT_EMULATOR_BROWSER` / `GT_BROWSER_BIN` — explicit browser binary
- `GT_EMULATOR_APPLET_ID` / `GT_EMULATOR_APPLET_URL` — AI Studio applet
- `GT_USE_EMULATOR=auto|1|0` — enable/disable phone fallback
