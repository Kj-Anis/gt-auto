"""Modular flow control for the Proton/GitHub signup automation.

Modules:
    network  - internet connectivity probe + wait/retry helpers
    detector - detect current stage from open Opera tabs + account_state.json
    runner   - resume an interrupted flow or run a normal fresh cycle
    cli      - loop/CLI entry point (called by github_signup.main)
"""
