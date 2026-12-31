"""Internet connectivity helpers.

When the connection drops mid-run, the automation should wait until it is
back instead of failing/stopping.  All helpers only use the standard library.
"""

import socket
import time

# How long wait_for_online waits before giving up. None/0 = wait forever
# (internet connection asha porjonto script auto-stop korbe na).
DEFAULT_WAIT_TIMEOUT = None
PROBE_TIMEOUT = 1.8
CACHE_SECONDS = 1.0

_last_probe_at = 0.0
_last_probe_result = None
_offline_events = []
_watcher_started = False


def start_offline_watcher(interval=5.0):
    """Background-e periodically internet probe kore offline event record kore.

    Ete main flow-er kono wait loop network check na korleo, internet break
    hoyechilo kina script bujhte pare ebong connection asha porjonto wait kore
    resume korte pare."""
    global _watcher_started
    if _watcher_started:
        return
    _watcher_started = True
    import threading

    def _loop():
        while True:
            try:
                is_online(force=True)
            except Exception:
                pass
            time.sleep(max(1.0, float(interval)))

    threading.Thread(target=_loop, name="net-watcher", daemon=True).start()


def _probe_once():
    """Return True if at least one reliable TCP endpoint is reachable."""
    endpoints = (
        ("1.1.1.1", 443),
        ("8.8.8.8", 53),
        ("account.proton.me", 443),
        ("github.com", 443),
    )
    for host, port in endpoints:
        try:
            with socket.create_connection((host, port), timeout=PROBE_TIMEOUT):
                return True
        except Exception:
            continue
    return False


def is_online(force=False):
    """Cached internet check (True/False). Also records offline events."""
    global _last_probe_at, _last_probe_result
    now = time.time()
    if not force and _last_probe_result is not None and (now - _last_probe_at) < CACHE_SECONDS:
        return _last_probe_result
    ok = _probe_once()
    _last_probe_at = time.time()
    _last_probe_result = ok
    if not ok:
        _offline_events.append(_last_probe_at)
        # keep list bounded
        if len(_offline_events) > 100:
            del _offline_events[:-50]
    return ok


def offline_detected_since(ts):
    return any(t >= float(ts) for t in list(_offline_events))


def wait_for_online(log_fn=None, timeout=None, label="network", poll=3.0):
    """Block until the internet connection is available again.

    Returns True when online; raises RuntimeError only if ``timeout`` is a
    positive number and expires.  ``timeout=None`` or ``0`` waits forever.
    """
    log_fn = log_fn or (lambda msg: print(msg, flush=True))
    if timeout is None:
        timeout = DEFAULT_WAIT_TIMEOUT
    t0 = time.time()
    last_log = 0.0
    was_offline_logged = False
    while True:
        if is_online(force=True):
            if was_offline_logged:
                log_fn(
                    f"[net] Internet connection abar esheche "
                    f"({time.time() - t0:.1f}s wait-er por). {label} continue korchi..."
                )
            return True
        now = time.time()
        if not was_offline_logged:
            was_offline_logged = True
            last_log = now
            log_fn(
                f"[net] Internet connection nei ({label}) — connection asha porjonto "
                "wait korchi (auto stop korbe na)..."
            )
        elif now - last_log >= 15.0:
            last_log = now
            log_fn(
                f"[net] Ekhono internet connection-er jonno wait korchi "
                f"({int(now - t0)}s)..."
            )
        if timeout and (now - t0) >= float(timeout):
            raise RuntimeError(
                f"Internet connection {int(timeout)}s wait korar poro asheni ({label})."
            )
        time.sleep(poll)


def looks_like_network_error(exc, core=None):
    """Heuristic: does this exception look like a network/connectivity error?"""
    try:
        if not is_online():
            return True
    except Exception:
        pass
    text = f"{type(exc).__name__}: {exc}" if exc is not None else ""
    # NOTE: core.LAST_CYCLE_ERROR append kora hoy na — seta purono cycle-er
    # stale error hote pare ebong notun non-network error-ke vul network
    # hisebe classify korte pare. Caller chaile err_text alada pass kore.
    low = text.lower()
    markers = (
        "err_internet_disconnected",
        "err_name_not_resolved",
        "err_connection",
        "err_timed_out",
        "err_network",
        "err_proxy",
        "err_tunnel",
        "err_address_unreachable",
        "net::err",
        "ns_error_net",
        "failed to fetch",
        "max retries exceeded",
        "connection refused",
        "connection reset",
        "connection aborted",
        "getaddrinfo",
        "name or service not known",
        "temporary failure in name resolution",
        "remote end closed connection",
        "read timed out",
        "connect timeout",
        "econnreset",
        "enetunreach",
        "ehostunreach",
    )
    return any(m in low for m in markers)
