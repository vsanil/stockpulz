"""
alert_dedup.py — the "already alerted" memory, shared between scheduled runs.

🔴 WHY THIS EXISTS. Every scheduled run is a separate GitHub Actions process, and
the "already alerted" keys used to live in cache_layer, which is process memory
unless Upstash is configured — and no workflow ever passed the Upstash secrets.
So every run started with an empty memory and every cooldown (24 h, 72 h, 7 d,
30 d) lasted exactly one run. MEASURED from run logs: `price_alerts` alone sent
140 messages on 2026-12-21 and 142 on 12-22, up to 13 per half-hour run, for
alerts documented as once per day.

WHERE KEYS LIVE: `user_records` in Supabase, one ROW per key
(filename=ALERT_DEDUP_FILE, chat_id=<key>, content={"exp": <UTC time>}).
No new table and no new service: every workflow that runs agent.py already has
the Supabase secrets, and `upsert_user_record` with no expected version is an
atomic insert-if-absent, so two runs racing for one key cannot both win it.
Upstash was not used: its free plan is one database, shared with PiQValet.

COST: one read per run, plus one write per NEW alert. A suppressed repeat costs
nothing. Expired rows are deleted on each load, so the table does not grow.

🔑 IF THE STORE CANNOT BE READ OR WRITTEN, WE SEND. A missed stop alert can cost
the user money; a repeated one is an annoyance. The run still de-duplicates
within itself, and it prints a `::error` line, which GitHub shows on the run page.
Do not turn this into "suppress on error" without re-deciding that trade.

TEST RUNS (dry_run, mock_data, owner_only) use memory only. Some keys are shared
by all users, so a stored key from a test run would silence the real alert.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

ALERT_DEDUP_FILE = "alert_dedup"

_TRUE = ("1", "true", "yes")

# None = not loaded yet. {key: expiry} afterwards.
_live: dict[str, str] | None = None
_backend = None          # row-capable storage backend, or None = memory only


def _stamp(when: datetime) -> str:
    """Fixed-width UTC, so text order IS time order (the store compares text)."""
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _shout(what: str, exc) -> None:
    detail = " ".join(str(exc).split())[:200]
    print(f"::error title=Alert de-duplication degraded::{what}: {detail} "
          f"— alerts are still SENT and may repeat on the next run.")


def _pick_backend():
    for var in ("DRY_RUN", "MOCK_DATA", "OWNER_ONLY"):
        if os.environ.get(var, "").strip().lower() in _TRUE:
            print(f"[dedup] {var} is set — alert keys stay in memory for this run.")
            return None
    if not (os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_KEY")):
        print("[dedup] Supabase not configured — alert keys stay in memory for this run.")
        return None
    from storage import get_storage_backend
    backend = get_storage_backend()
    if not backend.supports_rows():
        raise RuntimeError(f"Supabase is configured but storage fell back to {backend.name()}")
    return backend


def _load() -> dict[str, str]:
    global _live, _backend
    if _live is not None:
        return _live
    _live = {}
    try:
        _backend = _pick_backend()
        if _backend is not None:
            _live = _backend.read_live_keys(ALERT_DEDUP_FILE, _stamp(_now()))
            print(f"[dedup] {len(_live)} live alert key(s) loaded from {_backend.name()}.")
    except Exception as exc:
        _shout("could not read earlier alerts", exc)
        return _live
    if _backend is not None:
        try:
            _backend.delete_expired_keys(ALERT_DEDUP_FILE, _stamp(_now()))
        except Exception as exc:      # housekeeping only; next run retries it
            print(f"[dedup] could not delete expired keys (non-critical): {exc}")
    return _live


def seen(key: str) -> bool:
    """Has this alert already gone out, in this run or an earlier one?"""
    exp = _load().get(key)
    return exp is not None and exp > _stamp(_now())


def claim(key: str, ttl_seconds: int) -> bool:
    """Record the alert. False only when ANOTHER run already holds the key."""
    live = _load()
    now = _stamp(_now())
    content = {"exp": _stamp(_now() + timedelta(seconds=ttl_seconds))}
    mine = live.get(key)
    live[key] = content["exp"]
    if _backend is None:
        return True
    try:
        # Not ours yet: atomic insert. None back means the row already exists.
        if mine is None and _backend.write_user(ALERT_DEDUP_FILE, key, content, None) is not None:
            return True
        row, version = _backend.read_user(ALERT_DEDUP_FILE, key)
        if row is None:                         # deleted in between
            return _backend.write_user(ALERT_DEDUP_FILE, key, content, None) is not None
        if mine is None and str(row.get("exp", "")) > now:
            live[key] = row["exp"]
            return False
        # Expired row, or our own key being extended: compare-and-swap.
        return _backend.write_user(ALERT_DEDUP_FILE, key, content, version) is not None
    except Exception as exc:
        _shout(f"could not save alert key {key.split(':')[0].split('_')[0]}", exc)
        return True


def release(key: str) -> None:
    """Forget the key, so the alert can go out again."""
    if _load().pop(key, None) is None or _backend is None:
        return      # nothing recorded, so nothing to delete (and no request made)
    try:
        _backend.delete_user(ALERT_DEDUP_FILE, key)
    except Exception as exc:
        # The opposite risk to the rest of this file: the key stays, so the NEXT
        # alert for it is silenced until it expires.
        detail = " ".join(str(exc).split())[:200]
        print(f"::error title=Alert key not cleared::the next alert for one key may be "
              f"suppressed until it expires: {detail}")


def reset() -> None:
    """Drop in-process state, as a new process would (tests)."""
    global _live, _backend
    _live, _backend = None, None
