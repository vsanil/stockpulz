"""
webhook.py — Flask app to receive Telegram bot updates via webhook.
Deploy to Render.com free tier. After deploying, register the webhook URL once:

    python webhook.py --set-webhook https://your-render-url.onrender.com/webhook

Or call the /register endpoint manually.
"""
from __future__ import annotations

import os
import re
import sys
import time
import hmac
import hashlib
import threading
import secrets as _sec
from datetime import datetime as _dt, timedelta as _td, timezone as _tz
from functools import wraps as _wraps

import requests
from flask import Flask, request, jsonify, session, redirect, send_from_directory

import sentry_sdk
from sentry_sdk.integrations.flask import FlaskIntegration

_sentry_dsn = os.environ.get("SENTRY_DSN", "")
if _sentry_dsn:
    # Error reporting must never stop the app from starting. sentry-sdk 3.x
    # removed the `send_default_pii` option (no personal data is its default),
    # and passing it raised TypeError at import: every Render deploy from
    # 2026-12-24 crashed here and Render kept serving old code.
    try:
        sentry_sdk.init(
            dsn=_sentry_dsn,
            integrations=[FlaskIntegration()],
            traces_sample_rate=0.1,
            environment=os.environ.get("RENDER_EXTERNAL_URL", "development"),
        )
    except Exception as _sentry_exc:
        print(f"[webhook] Sentry init failed, continuing without it: {_sentry_exc}")

from config_manager import get_config, get_allowed_users, et_today
from datefmt import strftime_portable
import formatters
from telegram_notifier import handle_incoming_command, handle_callback_query, set_webhook, send_typing_action, typing_until_done, send_message

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or _sec.token_hex(32)


def _clean_nan(obj):
    """
    Recursively replace NaN/Infinity floats with None. Flask's default JSON
    serializer emits the literal `NaN`/`Infinity` (Python json allows them), but
    those are INVALID JSON — the browser's response.json() throws on them and the
    tab silently shows "Couldn't load data". Used by the JSON provider below so
    EVERY jsonify response is safe, not just the ones we remember to guard.
    """
    import math
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _clean_nan(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean_nan(v) for v in obj]
    return obj


from flask.json.provider import DefaultJSONProvider as _DefaultJSONProvider


class _NanSafeJSONProvider(_DefaultJSONProvider):
    """App-wide guard: sanitize NaN/Inf → null before serializing any response."""
    def dumps(self, obj, **kwargs):
        return super().dumps(_clean_nan(obj), **kwargs)


app.json = _NanSafeJSONProvider(app)


# ── Traffic telemetry ─────────────────────────────────────────────────────────
# Counts REAL user interactions per UTC hour so the "should I pay Render $7/mo"
# question can be answered with data instead of a guess. See traffic_tracker.py
# for why cold hits flush immediately.
#
# 🔴 /health is excluded and that exclusion is load-bearing: it is the keep-warm
# ping itself, firing 4x an hour around the clock. Counting it would make every
# hour look busy and destroy the entire measurement. /trigger/* is excluded for
# the same reason — those are crons, not people.
_TRAFFIC_SKIP_PREFIXES = ("/health", "/trigger/", "/static/", "/favicon",
                          "/admin", "/register", "/metrics")


def _traffic_chat_id():
    """Best-effort user id for the counter.

    Telegram-supplied ids (webhook updates) are trustworthy. The mini-app param
    is not verified here — re-running the initData HMAC on every request just to
    label a counter is not worth it, and a forged id can only skew the owner's
    own usage histogram, never grant access. Anything unidentified counts as
    'anon' rather than being dropped, because a hit at 3 AM matters even when we
    cannot say whose it was.
    """
    try:
        if request.path.rstrip("/").endswith("/webhook"):
            upd = request.get_json(silent=True) or {}
            for key in ("message", "edited_message", "callback_query"):
                frm = (upd.get(key) or {}).get("from") or {}
                if frm.get("id"):
                    return str(frm["id"])
            return None
        return request.args.get("chat_id") or None
    except Exception:
        return None


def _is_user_traffic(path: str, method: str = "GET") -> bool:
    """Is this request a person using the app?

    🔴 The bare root address is NOT a user surface — the bot is /webhook and the
    mini-app is /miniapp. Measured 2026-11-15: the card's hits lined up
    one-for-one with deploys (9 deploys in four hours, 9 new hits), because
    every boot is probed at `/`, and a probe of a just-booted process is by
    definition a "cold start". The same goes for scanners. With that counted,
    November read as 13 cold-start interactions when no real user had been
    recorded at all. HEAD and OPTIONS are never a person either.
    """
    path = path or ""
    if (method or "GET").upper() in ("HEAD", "OPTIONS"):
        return False
    if path in ("", "/"):
        return False
    return not any(path.startswith(p) for p in _TRAFFIC_SKIP_PREFIXES)


@app.before_request
def _count_traffic():
    try:
        path = request.path or ""
        if not _is_user_traffic(path, request.method):
            return None
        import traffic_tracker
        traffic_tracker.record(_traffic_chat_id())
    except Exception:
        pass          # telemetry must never break a request
    return None


def _build_traffic() -> dict:
    """Hourly usage for the admin card. Never raises — the dashboard must render
    even when this file is missing or unreadable."""
    try:
        from config_manager import _load_gist_file
        import traffic_tracker
        return traffic_tracker.summarise(_load_gist_file(traffic_tracker.TRAFFIC_FILE) or {})
    except Exception as exc:
        print(f"[admin] traffic build failed: {exc}")
        return {"error": str(exc)[:120]}


@app.errorhandler(Exception)
def _json_error_handler(e):
    """
    Always return JSON, never Flask's default 500 HTML — the mini-app does
    response.json() on every call and chokes on an HTML body ("Couldn't load
    data"). HTTP errors keep their status; unhandled errors are 500 + logged.
    """
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return jsonify({"ok": False, "error": e.name, "code": e.code}), e.code
    import traceback
    print(f"[webhook] unhandled exception: {e}\n{traceback.format_exc()}")
    return jsonify({"ok": False, "error": "server_error"}), 500

# ── Admin magic-link token store (Gist-backed, survives Render restarts) ──────
_ADMIN_TOKEN_FILE = "admin_tokens.json"

def _load_admin_tokens() -> dict:
    """Load {token: expiry_ts} dict from Gist/storage. Returns {} on any error."""
    try:
        from config_manager import _load_gist_file
        data = _load_gist_file(_ADMIN_TOKEN_FILE)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}

def _save_admin_tokens(tokens: dict) -> None:
    """Persist token dict to Gist/storage."""
    try:
        from config_manager import _write_gist_file
        _write_gist_file(_ADMIN_TOKEN_FILE, tokens)
    except Exception as e:
        print(f"[admin] WARNING: Could not save admin tokens: {e}")


# ── Keep-alive (prevents Render free tier cold starts) ────────────────────────

# 🔴 The window, as ET hours. This is the THIRD place a keep-warm schedule lives
# (cron-job.org job 7746621 is the first, keepwarm.yml the second) and it is the
# only one running INSIDE the process — which makes it the one that actually
# decides the bill, because it cannot be throttled or lagged. If the
# cron-job.org window moves, move this too.
# 🔴 KEEP-ALIVE IS DISABLED, AND ON THE CURRENT PLAN IT MUST STAY THAT WAY.
# This comment used to say "StockPulz runs on STARTER, the service never spins
# down, so a ping wakes something already awake". That was true in August and is
# FALSE now — the service has been on Render FREE since 2026-09-02 22:04, and it
# does sleep: measured 2026-09-14, awake 31 h of 168, waking 2-3 times a day.
# Verify with `GET /v1/services` before quoting a plan; do not trust this line.
#
# The conclusion survived the plan change, for a DIFFERENT reason. Sleeping is
# now free of consequence: all 17 triggers POST to GitHub's API directly, so
# nothing scheduled touches this service at all (measured: zero /trigger/*
# requests in seven days of retained logs). A 24/7 warm instance costs ~744 h/mo
# of a 750 h ACCOUNT pool shared with three other apps — 99% of the cap.
#
# DISABLED, NOT DELETED: the cost of sleeping is a ~45 s cold start on the first
# interactive hit (the bot webhook and the mini-app DO land here), which is what
# makes the bot look broken to a new user. That is the trade to re-open if the
# account ever has the hours, and it is an OWNER decision with a budget attached
# — not a switch to flip because a log line suggested it.
#   would re-enable:  KEEPALIVE_ENABLED=1
#   MUST narrow it:   KEEPWARM_HOURS_ET=6,7,8,9,10,11,12,13   (defaults to all
#                     24 hours; must cover the 7 AM ET morning relay)
_KEEPALIVE_ENABLED = (os.environ.get("KEEPALIVE_ENABLED", "").strip().lower()
                      in ("1", "true", "yes", "on"))

_KEEPWARM_HOURS_ET = {int(h) for h in
                      os.environ.get("KEEPWARM_HOURS_ET",
                                     ",".join(str(h) for h in range(24))).split(",")
                      if h.strip().isdigit()}


def _in_keepwarm_window(now=None) -> bool:
    """True if self-pinging is allowed right now (US/Eastern hour).

    ET, not UTC: the morning relay fires at 7 AM ET, so an ET-anchored window
    cannot drift against it at a DST change. Fails OPEN — a clock error costing
    a few instance-hours is recoverable; a bot that silently stops answering is
    not.
    """
    try:
        import pytz
        now = now or _dt.now(pytz.timezone("America/New_York"))
        return now.hour in _KEEPWARM_HOURS_ET
    except Exception:
        return True


def _keep_alive_loop():
    """
    Ping /health every 14 minutes DURING THE KEEP-WARM WINDOW so Render doesn't
    spin the service down while people are using it.

    🔴 This ran unconditionally 24/7 until 2026-08-11 while its comment claimed
    "zero extra cost". It was not: Render's free plan allows 750 instance hours
    per ACCOUNT, and a service that never idles costs ~744 h/month — 99% of the
    allowance for one app, on an account running three. Worse, because it pings
    from inside the process at a cadence nothing can throttle, it silently
    OVERRODE every external schedule: narrowing the cron-job.org job and
    keepwarm.yml changed nothing while this thread was alive. It was caught only
    because /health answered in 0.15s at 01:42 ET, hours outside the window the
    service was supposed to be asleep in.

    Requires RENDER_EXTERNAL_URL (set automatically by Render).
    """
    if not _KEEPALIVE_ENABLED:
        print("[webhook] Keep-alive DISABLED — this service is MEANT to sleep. "
              "Its 17 triggers dispatch GitHub directly, so nothing scheduled "
              "needs a warm instance. A 24/7 self-ping costs ~744 h/mo of the "
              "750 h ACCOUNT pool shared with three other services. Do not "
              "re-enable without budgeting those hours.")
        return
    url = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not url:
        print("[webhook] RENDER_EXTERNAL_URL not set — keep-alive disabled.")
        return
    ping_url = f"{url}/health"
    print(f"[webhook] Keep-alive started — pinging {ping_url} every 14 min "
          f"during ET hours {sorted(_KEEPWARM_HOURS_ET)}.")
    while True:
        time.sleep(14 * 60)
        if not _in_keepwarm_window():
            # Outside the window we deliberately stop pinging and let Render spin
            # the service down. The thread dying with the process is the intended
            # outcome, not a failure.
            continue
        try:
            resp = requests.get(ping_url, timeout=10)
            print(f"[webhook] Keep-alive ping → {resp.status_code}")
        except Exception as exc:
            print(f"[webhook] Keep-alive ping failed: {exc}")

threading.Thread(target=_keep_alive_loop, daemon=True).start()


# ── External cron trigger (cron-job.org → Render) ────────────────────────────

@app.route("/trigger/morning", methods=["POST", "GET"])
def trigger_morning():
    """
    Called by cron-job.org at 11:00 AM UTC (7 AM ET) on weekdays.
    Relays to GitHub Actions via workflow dispatch — the morning run (cache load +
    ETF screen + Claude analysis + personalised send) exceeds Render's 512MB
    (proven OOM 2026-06-30/07-01: cron_last_morning updated but delivery never
    completed and picks weren't saved). GH's 7GB runners handle it. Mirrors
    /trigger/prescreener. Protected by CRON_SECRET env var (?secret=XXX).
    """
    secret   = os.environ.get("CRON_SECRET", "")
    provided = request.args.get("secret", "") or (request.get_json(silent=True) or {}).get("secret", "")
    if not secret or not hmac.compare_digest(str(provided), str(secret)):
        return jsonify({"error": "unauthorized"}), 403

    # Duplicate-run guard — skip if morning already ran today (ET)
    # Pass ?force=true to bypass (admin/testing only — secret still required)
    force = request.args.get("force", "").lower() in ("1", "true")
    if not force:
        try:
            import pytz as _tz
            from datetime import datetime as _dt
            from config_manager import get_config as _gcfg
            _cfg     = _gcfg()
            _last    = _cfg.get("cron_last_morning", "")
            _today   = _dt.now(_tz.timezone("America/New_York")).date().isoformat()
            if _last and _last[:10] >= _today:
                print(f"[trigger_morning] Already ran today ({_last[:16]}) — skipping.")
                return jsonify({"ok": True, "skipped": True, "reason": "already ran today"}), 200
        except Exception as _e:
            print(f"[trigger_morning] Duplicate check failed (non-critical): {_e}")

    # Relay to GitHub Actions (7GB) — running the morning delivery locally on
    # Render's 512MB OOM-kills it mid-run (sets cron_last_morning but never
    # delivers, and the per-day guard then blocks retries). Same pattern as the
    # prescreener. ?force=true propagates so a recovery run bypasses the GH guard.
    gh_token = os.environ.get("GITHUB_TOKEN", "")
    if not gh_token:
        print("[trigger_morning] GITHUB_TOKEN not set — cannot dispatch workflow.")
        return jsonify({"ok": False, "error": "GITHUB_TOKEN not configured"}), 500
    try:
        import requests as _rq
        resp = _rq.post(
            f"https://api.github.com/repos/{GITHUB_REPO}/actions/workflows/daily_run.yml/dispatches",
            headers={
                "Authorization": f"Bearer {gh_token}",
                "Accept": "application/vnd.github+json",
            },
            json={"ref": "main",
                  "inputs": {"run_mode": "morning", "force": "true" if force else "false"}},
            timeout=10,
        )
        if resp.status_code == 204:
            print("[trigger_morning] GitHub Actions morning run dispatched.")
            return jsonify({"ok": True, "dispatched": True}), 200
        print(f"[trigger_morning] Dispatch failed: {resp.status_code} {resp.text[:200]}")
        return jsonify({"ok": False, "error": f"dispatch returned {resp.status_code}"}), 502
    except Exception as exc:
        print(f"[trigger_morning] Dispatch error: {exc}")
        return jsonify({"ok": False, "error": str(exc)}), 502


GITHUB_REPO = os.environ.get("GITHUB_REPO", "vsanil/stockpulz")


def _relay_to_github(mode: str, force: bool = False, tag: str = "",
                     owner_only: bool = False, mock: bool = False) -> tuple:
    """Dispatch daily_run.yml on GitHub Actions instead of spawning agent.py here.

    🔴 The rule this enforces: any run that does screening, Claude analysis or
    ETF work must execute on GH Actions (7GB) — never on Render. Render's
    instance OOM-kills those runs mid-flight, which sets the cron_last_* stamp
    while never delivering, and the per-day guard then blocks the retry.

    Returns (flask_response, status).
    """
    gh_token = os.environ.get("GITHUB_TOKEN", "")
    if not gh_token:
        print(f"[{tag or mode}] GITHUB_TOKEN not set — cannot dispatch workflow.")
        return jsonify({"ok": False, "error": "GITHUB_TOKEN not configured"}), 500
    try:
        import requests as _rq
        resp = _rq.post(
            f"https://api.github.com/repos/{GITHUB_REPO}/actions/workflows/daily_run.yml/dispatches",
            headers={"Authorization": f"Bearer {gh_token}",
                     "Accept": "application/vnd.github+json"},
            json={"ref": "main",
                  "inputs": {"run_mode": mode,
                           "force": "true" if force else "false",
                           # Carried so a manual ?owner_only=1 test trigger still
                           # reaches ONLY the owner. Dropping it here would
                           # broadcast a test run to every user.
                           "owner_only": "1" if owner_only else "",
                           "mock_data": "true" if mock else "false"}},
            timeout=10,
        )
        if resp.status_code == 204:
            print(f"[{tag or mode}] GitHub Actions {mode} run dispatched.")
            return jsonify({"ok": True, "dispatched": True}), 200
        print(f"[{tag or mode}] Dispatch failed: {resp.status_code} {resp.text[:200]}")
        return jsonify({"ok": False, "error": f"dispatch returned {resp.status_code}"}), 502
    except Exception as exc:
        print(f"[{tag or mode}] Dispatch error: {exc}")
        return jsonify({"ok": False, "error": str(exc)}), 502


@app.route("/trigger/weekly", methods=["POST", "GET"])
def trigger_weekly():
    """Saturday recap — RELAYS to GitHub Actions. Takes priority over /trigger/<mode>.

    🔴 Why this exists (Aug 15 2026). `run_weekly_recap` opens with
    `run_morning(config, now_et)` — "Saturday: run crypto morning picks, then
    send a compact weekly recap" — so the weekly trigger was running the FULL
    morning pipeline (screener + Claude + personalised send) locally on Render
    via the generic /trigger/<mode> subprocess path. The weekday morning trigger
    was converted to a relay in Jul 2026 for exactly this reason; the Saturday
    path was never converted and kept spawning on Render.

    Measured on Sat 2026-08-15: the run generated and delivered GLD + SLV, but
    set ZERO auto alerts for either real user — while the identical code produces
    `GLD stop@381.41` and `SLV invalidation@49.71` when run anywhere else. The
    per-ticker `except` in _auto_set_pick_alerts logged and continued, so the run
    "succeeded". Weekday mornings, which run on GH Actions, alert correctly.
    """
    secret   = os.environ.get("CRON_SECRET", "")
    provided = request.args.get("secret", "") or (request.get_json(silent=True) or {}).get("secret", "")
    if not secret or not hmac.compare_digest(str(provided), str(secret)):
        return jsonify({"error": "unauthorized"}), 403

    force = request.args.get("force", "").lower() in ("1", "true")
    if not force:
        try:
            import pytz as _tz
            from datetime import datetime as _dt
            from config_manager import get_config as _gcfg
            _last  = _gcfg().get("cron_last_weekly", "")
            _today = _dt.now(_tz.timezone("America/New_York")).date().isoformat()
            if _last and _last[:10] >= _today:
                print(f"[trigger_weekly] Already ran today ({_last[:16]}) — skipping.")
                return jsonify({"ok": True, "skipped": True, "reason": "already ran today"}), 200
        except Exception as _e:
            print(f"[trigger_weekly] Duplicate check failed (non-critical): {_e}")

    return _relay_to_github("weekly", force=force, tag="trigger_weekly")


@app.route("/trigger/prescreener", methods=["POST", "GET"])
def trigger_prescreener():
    """
    Called by cron-job.org at 3:00 AM UTC (11 PM EDT) on weekdays.
    Relays to GitHub Actions via workflow dispatch — the 600-ticker screener
    needs more RAM than this 512MB instance (proven OOM; never run it here).
    GH's own 03:00/07:00 UTC schedules are the primary; this relay is a
    redundant trigger and the manual recovery path.
    Protected by CRON_SECRET env var.
    """
    secret   = os.environ.get("CRON_SECRET", "")
    provided = request.args.get("secret", "") or (request.get_json(silent=True) or {}).get("secret", "")
    if not secret or not hmac.compare_digest(str(provided), str(secret)):
        return jsonify({"error": "unauthorized"}), 403

    # Duplicate guard — skip if prescreener already ran tonight
    # (bypass with ?force=true for manual recovery)
    force = request.args.get("force", "").lower() == "true"
    if not force:
        try:
            import pytz as _tz
            from datetime import datetime as _dt
            from config_manager import get_config as _gcfg
            _cfg   = _gcfg()
            _last  = _cfg.get("cron_last_prescreener", "")
            _today = _dt.now(_tz.timezone("America/New_York")).date().isoformat()
            if _last and _last[:10] >= _today:
                print(f"[trigger_prescreener] Already ran today ({_last[:16]}) — skipping.")
                return jsonify({"ok": True, "skipped": True, "reason": "already ran today"}), 200
        except Exception as _e:
            print(f"[trigger_prescreener] Duplicate check failed (non-critical): {_e}")

    gh_token = os.environ.get("GITHUB_TOKEN", "")
    if not gh_token:
        print("[trigger_prescreener] GITHUB_TOKEN not set — cannot dispatch workflow.")
        return jsonify({"ok": False, "error": "GITHUB_TOKEN not configured"}), 500

    try:
        import requests as _rq
        resp = _rq.post(
            f"https://api.github.com/repos/{GITHUB_REPO}/actions/workflows/daily_run.yml/dispatches",
            headers={
                "Authorization": f"Bearer {gh_token}",
                "Accept": "application/vnd.github+json",
            },
            json={"ref": "main", "inputs": {"run_mode": "prescreener"}},
            timeout=10,
        )
        if resp.status_code == 204:
            print("[trigger_prescreener] GitHub Actions prescreener dispatched.")
            return jsonify({"ok": True, "dispatched": True}), 200
        print(f"[trigger_prescreener] Dispatch failed: {resp.status_code} {resp.text[:200]}")
        return jsonify({"ok": False, "error": f"dispatch returned {resp.status_code}"}), 502
    except Exception as exc:
        print(f"[trigger_prescreener] Dispatch error: {exc}")
        return jsonify({"ok": False, "error": str(exc)}), 502


@app.route("/trigger/<mode>", methods=["POST", "GET"])
def trigger_mode(mode: str):
    """
    Generic trigger endpoint for any agent run mode.
    Called by cron-job.org for all scheduled jobs.
    Protected by CRON_SECRET env var.

    Supported modes: confirmation, weekly, close_check, eod_summary,
    week_ahead, premarket, digest, friday_wrap, macro_alert, midday_check,
    vix_check, news_check, pre_earnings, monthly_commentary, watchdog, tax_harvest.

    ?owner_only=true  — send only to admin (for testing)
    ?secret=XXX       — required
    """
    # Single source of truth — see run_modes.py. This list used to be
    # written out here AND in agent.detect_run_mode, and they drifted:
    # tax_harvest was allowed here and rejected there.
    from run_modes import VALID_MODES as _VALID_MODES
    if mode not in _VALID_MODES:
        return jsonify({"error": f"unknown mode: {mode}"}), 400

    secret   = os.environ.get("CRON_SECRET", "")
    provided = request.args.get("secret", "") or (request.get_json(silent=True) or {}).get("secret", "")
    if not secret or not hmac.compare_digest(str(provided), str(secret)):
        return jsonify({"error": "unauthorized"}), 403

    # Per-mode duplicate guard — skip if this mode already ran today (ET).
    # price_alerts runs every 30 min during market hours — skip the daily guard for it.
    _MULTI_RUN_MODES = {"price_alerts"}
    if mode not in _MULTI_RUN_MODES:
        try:
            import pytz as _tz
            from datetime import datetime as _dt
            from config_manager import get_config as _gcfg
            _cfg   = _gcfg()
            _key   = f"cron_last_{mode}"
            _last  = _cfg.get(_key, "")
            _today = _dt.now(_tz.timezone("America/New_York")).date().isoformat()
            if _last and _last[:10] >= _today:
                print(f"[trigger/{mode}] Already ran today ({_last[:16]}) — skipping.")
                return jsonify({"ok": True, "skipped": True, "reason": "already ran today"}), 200
        except Exception as _e:
            print(f"[trigger/{mode}] Duplicate check failed (non-critical): {_e}")

    owner_only = request.args.get("owner_only", "").lower() in ("1", "true")

    # 🔴 RELAY, never spawn. This route used to `subprocess.Popen(agent.py)` ON
    # RENDER for every mode except morning/weekly/prescreener — 16 of 19. That
    # is the documented OOM class: importing agent.py alone costs ~121 MB
    # (it pulls screener/ai_analyzer/etf_screener/chart_generator, and with them
    # pandas, numpy, yfinance, matplotlib) on top of gunicorn's own copy of
    # pandas, before the mode does a single unit of work. Render OOM-kills the
    # run mid-flight, which sets cron_last_<mode> while never delivering, and
    # the per-day guard above then blocks the retry — a silent miss.
    #
    # The rule this completes: any run doing screening, Claude analysis or ETF
    # work executes on GH Actions (7GB); Render only relays and serves the web
    # API. morning (Jul 2026) and weekly (Aug 2026) were converted after exactly
    # this failure; the other 16 modes were left behind and kept OOM-ing.
    return _relay_to_github(mode, tag=f"trigger/{mode}", owner_only=owner_only)


# ── Telegram webhook receiver ─────────────────────────────────────────────────

_SEEN_UPDATES: dict = {}          # update_id -> None, insertion-ordered (LRU-ish)
_SEEN_UPDATES_MAX = 1000
_SEEN_UPDATES_LOCK = threading.Lock()


def _is_duplicate_update(update_id) -> bool:
    """
    True if this Telegram update_id was already handled. Telegram retries the
    webhook when a handler is slow to ack (e.g. an LLM command), which would
    otherwise process the command twice — a double position log, a double reply.
    In-process is authoritative under gunicorn --workers 1.
    """
    if update_id is None:
        return False
    with _SEEN_UPDATES_LOCK:
        if update_id in _SEEN_UPDATES:
            return True
        _SEEN_UPDATES[update_id] = None
        if len(_SEEN_UPDATES) > _SEEN_UPDATES_MAX:
            # Drop the oldest (dict preserves insertion order in 3.7+)
            del _SEEN_UPDATES[next(iter(_SEEN_UPDATES))]
        return False


@app.route("/webhook", methods=["POST"])
def webhook():
    """Receive Telegram update (message from user to bot)."""
    # Verify Telegram's secret token so randoms can't POST forged updates and act
    # as any user. Opt-in: enforced only when TELEGRAM_WEBHOOK_SECRET is set AND
    # the webhook was (re-)registered with it via /register — so enabling it is a
    # deliberate, zero-downtime step (no secret env → no enforcement).
    _wh_secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    if _wh_secret:
        _hdr = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not hmac.compare_digest(_hdr, _wh_secret):
            print("[webhook] rejected — bad/missing secret token")
            return jsonify({"status": "forbidden"}), 403

    data = request.get_json(silent=True) or {}

    # Ignore Telegram retries of an update we've already handled (slow handlers
    # otherwise get processed twice — duplicate logs/replies).
    if _is_duplicate_update(data.get("update_id")):
        return jsonify({"status": "ok", "dedup": True}), 200

    # Extract message text and chat_id from Telegram update format
    # ── Inline keyboard button tap ────────────────────────────────────────────
    callback_query = data.get("callback_query")
    if callback_query:
        cq_chat_id = str(callback_query.get("message", {}).get("chat", {}).get("id", ""))
        if cq_chat_id and cq_chat_id not in get_allowed_users():
            return jsonify({"status": "ok", "access": "denied"}), 200
        with typing_until_done(cq_chat_id or None):
            handle_callback_query(callback_query)
        return jsonify({"status": "ok", "type": "callback_query"}), 200

    # ── Regular message ───────────────────────────────────────────────────────
    message = data.get("message") or data.get("edited_message", {})
    if not message:
        return jsonify({"status": "ignored", "reason": "no message"}), 200

    text       = message.get("text", "").strip()
    chat_id    = str(message.get("chat", {}).get("id", ""))
    _from      = message.get("from", {})
    first_name = _from.get("first_name", "")
    username   = _from.get("username", "")

    if not text or not chat_id:
        return jsonify({"status": "ignored", "reason": "empty text or chat_id"}), 200

    print(f"[webhook] Received from {chat_id}: {text!r}")

    # Persist display name so morning picks can greet the user by name
    if first_name or username:
        def _persist_name():
            try:
                from config_manager import update_user_config_multi, get_user_config
                cur = get_user_config(chat_id)
                updates = {}
                if first_name and cur.get("first_name") != first_name:
                    updates["first_name"] = first_name
                if username and cur.get("username") != username:
                    updates["username"] = username
                if updates:
                    update_user_config_multi(chat_id, updates)
            except Exception:
                pass
        threading.Thread(target=_persist_name, daemon=True).start()

    # ── Access control ────────────────────────────────────────────────────────
    owner   = os.environ.get("TELEGRAM_CHAT_ID", "")
    allowed = get_allowed_users()   # always includes owner

    # Any /start message (plain or with deep-link param like /start adminref_xxx)
    # must reach handle_incoming_command — it contains the HMAC verification logic
    # for admin invite links. Matching on the prefix covers all variants.
    text_lower = text.strip().lower()
    is_start = text_lower.startswith("/start") or text_lower == "start"

    if chat_id not in allowed:
        if is_start:
            # Let handle_incoming_command deal with it — it handles pending flow,
            # admin invite auto-approval, and welcome messages.
            try:
                with typing_until_done(chat_id):
                    handle_incoming_command(text, chat_id=chat_id)
            except Exception as exc:
                print(f"[webhook] Error handling /start for {chat_id}: {exc}")
                send_message("⚠️ Something went wrong — please try again.", chat_id=chat_id)
        else:
            send_message(
                "🔒 You don't have access yet. Send /start to request access.",
                chat_id=chat_id,
            )
        return jsonify({"status": "ok", "access": "denied"}), 200

    try:
        with typing_until_done(chat_id):
            reply = handle_incoming_command(text, chat_id=chat_id)
    except Exception as exc:
        print(f"[webhook] Error handling {text!r}: {exc}")
        send_message("⚠️ Something went wrong — please try again.", chat_id=chat_id)
        return jsonify({"status": "error", "detail": str(exc)}), 200

    if reply:
        pass   # handle_incoming_command already sent via send_message for inline flows
    return jsonify({"status": "ok", "reply": reply}), 200


# ── Health check ──────────────────────────────────────────────────────────────

@app.route("/health", methods=["GET"])
def health():
    """Health check — unauthenticated, so it must NOT leak the config dict
    (allowlist, admin chat_id, operational internals).

    Reports the running COMMIT alongside liveness. Without it a service running
    today's code and one running last week's are indistinguishable from outside,
    so "did my fix deploy?" is unanswerable — which is how the Aug 11 keep-warm
    gate was believed live for hours while the old self-ping was still serving,
    and how PiQValet once served hours-old code behind a healthy 200 after a
    duplicate service quietly took over its auto-deploys.

    The SHA is safe here: the repo is public and it reveals nothing about users
    or configuration. RENDER_GIT_COMMIT is set automatically by Render.
    """
    # `storage` is the BACKEND NAME only — "gist" | "supabase" | "unavailable".
    # Never an id, url or token. It is here for the same reason as `commit`:
    # on 2026-08-21 Render, the workflows and the synthetic bot were each on a
    # different backend and the only way to tell was reading service logs. A
    # half-live migration is invisible from outside without this.
    try:
        from storage import get_storage_backend
        _store = get_storage_backend().name()
    except Exception:
        _store = "unavailable"
    return jsonify({
        "status": "ok",
        "commit": (os.environ.get("RENDER_GIT_COMMIT") or "unknown")[:7],
        "branch": os.environ.get("RENDER_GIT_BRANCH") or "unknown",
        "storage": _store,
    }), 200


# ── One-time webhook registration ─────────────────────────────────────────────

@app.route("/register", methods=["GET"])
def register():
    """
    Call this once after deploying to Render to register the Telegram webhook.
    e.g. https://your-app.onrender.com/register?url=https://your-app.onrender.com/webhook
    """
    webhook_url = request.args.get("url", "")
    if not webhook_url:
        host = request.host_url.rstrip("/")
        webhook_url = f"{host}/webhook"
    ok = set_webhook(webhook_url)
    return jsonify({"registered": ok, "webhook_url": webhook_url}), 200 if ok else 500


@app.route("/", methods=["GET"])
def index():
    return jsonify({"service": "Stock Agent Telegram Webhook", "status": "running"}), 200


# ── Admin auth helpers ────────────────────────────────────────────────────────

def _require_admin(f):
    """Decorator: redirect to login if no valid admin session."""
    @_wraps(f)
    def _inner(*a, **kw):
        if not session.get("admin"):
            return redirect("/admin/login")
        return f(*a, **kw)
    return _inner


# ── Admin login page ──────────────────────────────────────────────────────────

_ADMIN_LOGIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>StockPulz Admin</title>
<style>
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Inter',sans-serif;background:#080a0f;color:#eef0f5;display:flex;align-items:center;justify-content:center;min-height:100vh}
.card{background:#0f1117;border:1px solid rgba(255,255,255,0.08);border-radius:16px;padding:40px 36px;width:100%;max-width:380px;text-align:center}
h1{font-size:22px;font-weight:700;margin-bottom:8px}
.sub{color:#7c8899;font-size:14px;margin-bottom:28px}
.gh-btn{display:flex;align-items:center;justify-content:center;gap:10px;background:#238636;color:#fff;border:none;border-radius:10px;padding:13px 24px;font-size:15px;font-weight:600;cursor:pointer;width:100%;text-decoration:none;transition:opacity .15s}
.gh-btn:hover{opacity:.88}
.gh-btn svg{flex-shrink:0}
.msg{margin-top:16px;font-size:13px;color:#f87171;min-height:20px}
</style>
</head>
<body>
<div class="card">
  <h1>📈 StockPulz Admin</h1>
  <p class="sub">Sign in with your GitHub account.</p>
  <a class="gh-btn" href="/admin/github">
    <svg width="20" height="20" viewBox="0 0 24 24" fill="white"><path d="M12 0C5.37 0 0 5.37 0 12c0 5.31 3.435 9.795 8.205 11.385.6.105.825-.255.825-.57 0-.285-.015-1.23-.015-2.235-3.015.555-3.795-.735-4.035-1.41-.135-.345-.72-1.41-1.23-1.695-.42-.225-1.02-.78-.015-.795.945-.015 1.62.87 1.845 1.23 1.08 1.815 2.805 1.305 3.495.99.105-.78.42-1.305.765-1.605-2.67-.3-5.46-1.335-5.46-5.925 0-1.305.465-2.385 1.23-3.225-.12-.3-.54-1.53.12-3.18 0 0 1.005-.315 3.3 1.23.96-.27 1.98-.405 3-.405s2.04.135 3 .405c2.295-1.56 3.3-1.23 3.3-1.23.66 1.65.24 2.88.12 3.18.765.84 1.23 1.905 1.23 3.225 0 4.605-2.805 5.625-5.475 5.925.435.375.81 1.095.81 2.22 0 1.605-.015 2.895-.015 3.3 0 .315.225.69.825.57A12.02 12.02 0 0 0 24 12c0-6.63-5.37-12-12-12z"/></svg>
    Login with GitHub
  </a>
  <p class="msg" id="msg"></p>
</div>
<script>
const p=new URLSearchParams(location.search);
if(p.get('error')){
  document.getElementById('msg').textContent=
    p.get('error')==='forbidden'?'Access denied — wrong GitHub account.':'Authentication failed — try again.';
}
</script>
</body>
</html>"""


# ── Admin dashboard HTML ──────────────────────────────────────────────────────

_ADMIN_DASH_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>StockPulz Admin</title>
<style>
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
:root{
  --bg:#080a0f;--bg2:#0f1117;--bg3:#161b26;--bg4:#1c2233;
  --border:rgba(255,255,255,0.07);--border2:rgba(255,255,255,0.12);
  --text:#eef0f5;--muted:#7c8899;--muted2:#a0aab8;
  --accent:#4f8ef7;--green:#34d399;--amber:#fbbf24;--red:#f87171;--purple:#a78bfa;
  --r:12px;
}
body{font-family:-apple-system,BlinkMacSystemFont,'Inter',sans-serif;background:var(--bg);color:var(--text);line-height:1.5;padding:20px 24px;-webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none}
.topbar{display:flex;align-items:center;justify-content:space-between;margin-bottom:20px;padding-bottom:14px;border-bottom:1px solid var(--border)}
.topbar-title{font-size:18px;font-weight:700;display:flex;align-items:center;gap:8px}
.live{width:8px;height:8px;border-radius:50%;background:var(--green);display:inline-block}
.topbar-right{display:flex;align-items:center;gap:12px;font-size:12px;color:var(--muted)}
.btn-sm{background:var(--bg3);border:1px solid var(--border2);color:var(--muted2);padding:5px 12px;border-radius:8px;cursor:pointer;font-size:12px;font-family:inherit}
.btn-sm:hover{border-color:var(--accent);color:var(--accent)}
.btn-danger{background:rgba(248,113,113,.12);border:1px solid rgba(248,113,113,.3);color:var(--red);padding:5px 12px;border-radius:8px;cursor:pointer;font-size:12px;font-family:inherit}
.btn-danger:hover{background:rgba(248,113,113,.2)}
.btn-success{background:rgba(52,211,153,.12);border:1px solid rgba(52,211,153,.3);color:var(--green);padding:5px 12px;border-radius:8px;cursor:pointer;font-size:12px;font-family:inherit}
.btn-success:hover{background:rgba(52,211,153,.2)}
.metrics{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin-bottom:14px}
.metric{background:var(--bg2);border:1px solid var(--border);border-radius:var(--r);padding:16px 18px}
.m-label{font-size:11px;color:var(--muted);margin-bottom:5px;text-transform:uppercase;letter-spacing:.04em}
.m-val{font-size:28px;font-weight:700}
.m-sub{font-size:11px;color:var(--muted);margin-top:3px}
.m-pending .m-val{color:var(--amber)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px}
.card{background:var(--bg2);border:1px solid var(--border);border-radius:var(--r);padding:16px 18px}
.card-title{font-size:11px;font-weight:600;color:var(--muted);margin-bottom:12px;text-transform:uppercase;letter-spacing:.06em;display:flex;align-items:center;justify-content:space-between}
.row{display:flex;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid var(--border);font-size:13px;cursor:pointer;transition:background .1s;border-radius:6px;padding:8px 6px}
.row:last-child{border-bottom:none}
.row:hover{background:var(--bg3)}
.avatar{width:32px;height:32px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;flex-shrink:0}
.av-blue{background:#1c2e4a;color:var(--accent)}
.av-green{background:#1a2e1a;color:var(--green)}
.av-red{background:#2e1a1a;color:var(--red)}
.u-info{flex:1;min-width:0}
.u-name{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.u-meta{font-size:11px;color:var(--muted);margin-top:1px}
.pill{font-size:10px;padding:2px 8px;border-radius:20px;font-weight:600;flex-shrink:0}
.p-active{background:rgba(52,211,153,.12);color:var(--green)}
.p-paused{background:rgba(251,191,36,.12);color:var(--amber)}
.p-idle{background:rgba(124,136,153,.12);color:var(--muted)}
.p-banned{background:rgba(248,113,113,.12);color:var(--red)}
.p-pending{background:rgba(167,139,250,.12);color:var(--purple)}
.cron-row{display:flex;align-items:center;justify-content:space-between;padding:7px 0;border-bottom:1px solid var(--border);font-size:12px}
.cron-row:last-child{border-bottom:none}
.cron-left{display:flex;align-items:center;gap:8px}
.dot{width:7px;height:7px;border-radius:50%;flex-shrink:0}
.d-green{background:var(--green)}.d-amber{background:var(--amber)}.d-muted{background:var(--muted);opacity:.4}
.cron-time{color:var(--muted);font-size:11px;text-align:right}
.tabs{display:flex;gap:4px;margin-bottom:10px;flex-wrap:wrap}
.tab{padding:4px 10px;border-radius:6px;font-size:11px;cursor:pointer;border:1px solid var(--border);color:var(--muted);background:transparent;font-family:inherit}
.tab.on{background:var(--bg4);border-color:var(--border2);color:var(--text)}
.pick-row{display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid var(--border);font-size:12px}
.pick-row:last-child{border-bottom:none}
.ticker{font-weight:700;font-size:13px;min-width:52px;color:var(--text)}
.detail{color:var(--muted);flex:1;font-size:11px}
.fb-row{padding:8px 0;border-bottom:1px solid var(--border)}
.fb-row:last-child{border-bottom:none}
.fb-meta{font-size:11px;color:var(--muted);margin-bottom:3px}
/* The technical detail disclosure. It must READ as a control: the Analysis
   toggle in the mini-app was styled as a label and the owner said it did not
   even look clickable. Surface + edge + a declared min-height, so a later
   font tweak cannot quietly shrink the touch target below 44px. */
.fchip{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.02em;padding:3px 9px;border-radius:999px;margin:2px 0 6px}
.fbug{background:rgba(96,165,250,.14);color:#93c5fd;border:1px solid rgba(96,165,250,.35)}
/* Amber, not green: an engine change is the one that needs a closer look. */
.feng{background:rgba(251,191,36,.14);color:#fcd34d;border:1px solid rgba(251,191,36,.4)}
.func{background:rgba(148,163,184,.14);color:#cbd5e1;border:1px solid rgba(148,163,184,.35)}
.fdet{margin-top:8px}
.fdet>summary{display:flex;align-items:center;gap:6px;min-height:44px;padding:0 12px;cursor:pointer;list-style:none;font-size:13px;font-weight:600;color:var(--muted);background:var(--card-hover);border:1px solid var(--border);border-radius:12px;user-select:none}
.fdet>summary::-webkit-details-marker{display:none}
/* The chevron is an HTML ENTITY in the markup, never a CSS backslash escape:
   this whole page is a Python triple-quoted string, so Python eats the escape
   first and a backslash-25 sequence is read as OCTAL, rendering the literal
   text 'B8'. Same family as the lone-surrogate trap.
   This comment carries NO backslash of its own, deliberately -- the version
   that explained the rule with a literal one emitted an invalid-escape
   DeprecationWarning on every boot, i.e. it committed the very error it
   warns about. A future Python turns that into a SyntaxError, which would
   take the whole app down at import. */
.fchev{display:inline-block;transition:transform .15s}
.fdet[open] .fchev{transform:rotate(90deg)}
.fdet[open]>summary{border-color:var(--accent,#4ade80)}
.fdet>summary:active{transform:scale(.98)}
.fdet>*:not(summary){padding:8px 2px 0}
.fb-text{font-size:12px;color:var(--text);line-height:1.45}
.unread{display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--accent);margin-right:5px;vertical-align:middle}
.empty{color:var(--muted);font-size:12px;text-align:center;padding:20px 0}
.loading{color:var(--muted);font-size:13px;text-align:center;padding:60px 0}
.pending-banner{background:rgba(167,139,250,.08);border:1px solid rgba(167,139,250,.2);border-radius:var(--r);padding:12px 16px;margin-bottom:12px}
.pending-title{font-size:12px;font-weight:600;color:var(--purple);margin-bottom:8px}
.pending-row{display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid rgba(255,255,255,.05);font-size:12px}
.pending-row:last-child{border-bottom:none}
.broadcast-bar{background:var(--bg2);border:1px solid var(--border);border-radius:var(--r);padding:12px 16px;margin-bottom:12px;display:flex;gap:8px;align-items:center}
.broadcast-bar input{flex:1;background:var(--bg3);border:1px solid var(--border2);border-radius:8px;padding:7px 12px;color:var(--text);font-size:13px;font-family:inherit;outline:none}
.broadcast-bar input:focus{border-color:var(--accent)}
/* ── User detail drawer ── */
#drawer{position:fixed;top:0;right:-480px;width:480px;height:100vh;background:var(--bg2);border-left:1px solid var(--border2);z-index:1000;transition:right .25s ease;overflow-y:auto;display:flex;flex-direction:column}
#drawer.open{right:0}
#overlay{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:999;display:none}
#overlay.open{display:block}
.drawer-head{padding:16px 20px;border-bottom:1px solid var(--border);display:flex;align-items:center;gap:12px;flex-shrink:0}
.drawer-body{flex:1;overflow-y:auto;padding:16px 20px}
.drawer-close{margin-left:auto;background:none;border:none;color:var(--muted);font-size:20px;cursor:pointer;line-height:1}
.drawer-close:hover{color:var(--text)}
.d-tabs{display:flex;gap:4px;margin-bottom:14px;border-bottom:1px solid var(--border);padding-bottom:8px}
.d-tab{padding:4px 10px;border-radius:6px;font-size:12px;cursor:pointer;border:none;background:transparent;color:var(--muted);font-family:inherit}
.d-tab.on{background:var(--bg4);color:var(--text)}
.kv-row{display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid var(--border);font-size:12px}
.kv-row:last-child{border-bottom:none}
.kv-key{color:var(--muted)}
.kv-val{font-weight:500;text-align:right;max-width:60%}
.pos-row{padding:6px 0;border-bottom:1px solid var(--border);font-size:12px}
.pos-row:last-child{border-bottom:none}
.log-row{padding:5px 0;border-bottom:1px solid rgba(255,255,255,.04);font-size:11px;display:flex;gap:8px}
.log-row:last-child{border-bottom:none}
.log-ts{color:var(--muted);flex-shrink:0;font-size:10px;padding-top:1px}
.log-type{flex-shrink:0;width:60px;font-weight:600;font-size:10px;text-transform:uppercase}
.lt-command{color:var(--accent)}.lt-error{color:var(--red)}.lt-alert{color:var(--amber)}.lt-position{color:var(--green)}.lt-system{color:var(--muted)}.lt-settings{color:var(--purple)}
.log-detail{color:var(--muted2);word-break:break-word}
.action-row{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;padding-top:12px;border-top:1px solid var(--border)}
.msg-area{width:100%;background:var(--bg3);border:1px solid var(--border2);border-radius:8px;padding:8px 12px;color:var(--text);font-size:13px;font-family:inherit;outline:none;resize:vertical;min-height:60px;margin-top:10px}
.msg-area:focus{border-color:var(--accent)}
.section-hd{font-size:11px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.06em;margin:14px 0 6px}
</style>
</head>
<body>
<div id="overlay" onclick="closeDrawer()"></div>
<div id="drawer">
  <div class="drawer-head">
    <div class="avatar av-blue" id="dav">??</div>
    <div><div id="dname" style="font-weight:700;font-size:15px"></div><div id="dmeta" style="font-size:11px;color:var(--muted);margin-top:2px"></div></div>
    <button class="drawer-close" onclick="closeDrawer()">✕</button>
  </div>
  <div class="drawer-body">
    <div class="d-tabs">
      <button class="d-tab on" onclick="dTab('overview')">Overview</button>
      <button class="d-tab" onclick="dTab('positions')">Positions</button>
      <button class="d-tab" onclick="dTab('alerts')">Alerts</button>
      <button class="d-tab" onclick="dTab('logs')">Logs</button>
      <button class="d-tab" onclick="dTab('actions')">Actions</button>
    </div>
    <div id="dpanel"><p class="loading">Loading…</p></div>
  </div>
</div>
<div class="topbar">
  <div class="topbar-title">📈 StockPulz Admin <span class="live"></span></div>
  <div class="topbar-right">
    <span id="ts"></span>
    <button class="btn-sm" onclick="load()">↻ Refresh</button>
    <a href="/admin/logout" class="btn-sm">Logout</a>
  </div>
</div>
<div id="root"><p class="loading">Loading…</p></div>
<script>
var picks={},activeTab='',_dData=null,_dTab='overview';

function age(iso){
  if(!iso)return'—';
  try{
    // A naive timestamp is UTC and needs the Z. But Supabase returns an
    // OFFSET (...+00:00), and appending Z to that makes an INVALID date —
    // which does not throw, so the catch never fires and NaN falls through
    // every comparison below to render "NaNd ago". Only add Z when there is
    // no zone at all.
    var s=String(iso),zoned=/(Z|[+-]\\d{2}:?\\d{2})$/.test(s);
    var d=new Date(zoned?s:s+'Z'),now=new Date();
    var m=Math.round((now-d)/60000);
    // Never let a bad date render as a number. Show the raw stamp instead.
    if(!isFinite(m))return s.slice(0,16).replace('T',' ');
    if(m<2)return'just now';if(m<60)return m+'m ago';
    if(m<1440)return Math.round(m/60)+'h ago';return Math.round(m/1440)+'d ago';
  }catch(e){return iso.slice(0,16).replace('T',' ');}
}
function ini(a,b){return((a||b||'??').slice(0,2)).toUpperCase();}
function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}

function metrics(s){
  var pend=s.pending_count||0;
  var pendCls=pend?'m-pending':'';
  return'<div class="metrics">'
    +'<div class="metric"><div class="m-label">Total users</div><div class="m-val">'+s.total_users+'</div><div class="m-sub">'+s.active_today+' active today</div></div>'
    +'<div class="metric '+pendCls+'"><div class="m-label">Pending</div><div class="m-val">'+pend+'</div><div class="m-sub">awaiting approval</div></div>'
    +'<div class="metric"><div class="m-label">Picks today</div><div class="m-val">'+s.total_picks+'</div><div class="m-sub">stocks · crypto · ETFs</div></div>'
    +'<div class="metric"><div class="m-label">Open positions</div><div class="m-val">'+s.open_positions+'</div><div class="m-sub">across all users</div></div>'
    +'<div class="metric"><div class="m-label">Unread feedback</div><div class="m-val">'+s.unread_feedback+'</div><div class="m-sub">&nbsp;</div></div>'
    +'</div>';
}

function pendingSection(list){
  if(!list||!list.length)return'';
  var rows=list.map(function(p){
    var name=p.first_name||(p.username?'@'+p.username:'')||('user_'+String(p.chat_id).slice(-4));
    return'<div class="pending-row">'
      +'<div style="flex:1"><b>'+esc(name)+'</b>'+(p.username?' <span style="color:var(--muted)">@'+esc(p.username)+'</span>':'')
      +'<span style="font-size:10px;color:var(--muted);margin-left:6px">requested '+age(p.requested_at)+'</span></div>'
      +'<button class="btn-success" style="padding:3px 10px;font-size:11px" onclick="approve(\\''+p.chat_id+'\\',this)">Approve</button>'
      +' <button class="btn-danger" style="padding:3px 10px;font-size:11px" onclick="reject(\\''+p.chat_id+'\\',this)">Reject</button>'
      +'</div>';
  }).join('');
  return'<div class="pending-banner"><div class="pending-title">⏳ '+list.length+' pending approval</div>'+rows+'</div>';
}

function broadcastBar(){
  return'<div class="broadcast-bar">'
    +'<input id="bcmsg" placeholder="Broadcast to all users…" onkeydown="if(event.key===\\'Enter\\')broadcast()">'
    +'<button class="btn-sm" onclick="broadcast()">Send all</button>'
    +'</div>';
}

function usersList(list){
  if(!list.length)return'<p class="empty">No users yet</p>';
  return list.map(function(u){
    var name=u.first_name||u.username||('user_'+u.id.slice(-4));
    var tag=u.is_admin?' <span style="color:var(--muted);font-weight:400;font-size:11px">(admin)</span>':'';
    var pill=u.paused?'<span class="pill p-paused">paused</span>':u.is_active?'<span class="pill p-active">active</span>':'<span class="pill p-idle">idle</span>';
    var avcls=u.is_admin?'av-green':'av-blue';
    return'<div class="row" onclick="openUser(\\''+u.id+'\\')">'+
      '<div class="avatar '+avcls+'">'+ini(u.first_name,u.username)+'</div>'
      +'<div class="u-info"><div class="u-name">'+esc(name)+tag+'</div>'
      +'<div class="u-meta">'+u.open_positions+' pos &middot; last seen '+age(u.last_seen)+'</div></div>'
      +pill+'<span style="color:var(--muted);font-size:14px;margin-left:2px">›</span></div>';
  }).join('');
}

var SCHED={morning:'7:00 AM ET',premarket:'8:45 AM ET',confirmation:'10:30 AM ET',
  close_check:'3:30 PM ET',eod_summary:'4:15 PM ET',prescreener:'11:00 PM ET',
  price_alerts:'every 30 min',weekly:'Sat 8AM',week_ahead:'Sun 8AM'};

function cron(c,lastMorning){
  return Object.keys(SCHED).map(function(k){
    var last=c[k]||(k==='morning'?lastMorning:'');
    var dc=last?'d-green':'d-muted';
    var runBtn='<button class="btn-sm" style="padding:2px 8px;font-size:11px" data-mode="'+k+'" data-label="&#9654; Run" onclick="runAgent(this,false)">&#9654; Run</button>';
    var mockBtn=(k==='morning'||k==='weekly')?'<button class="btn-sm" style="padding:2px 8px;font-size:11px;margin-left:4px" data-mode="'+k+'" data-label="&#9654; Mock" onclick="runAgent(this,true)">&#9654; Mock</button>':'';
    return'<div class="cron-row"><span class="cron-left"><span class="dot '+dc+'"></span>'+k.replace(/_/g,' ')+'</span>'
      +'<span class="cron-time">'+(last?age(last):'not yet')+' &middot; '+SCHED[k]+'</span>'
      +'<span style="margin-left:8px">'+runBtn+mockBtn+'</span></div>';
  }).join('');
}

async function runAgent(btn,mock){
  var mode=btn.dataset.mode;
  if(!confirm((mock?'[MOCK] ':'')+'Run '+mode+' now?'))return;
  // Disable all run buttons while in progress
  var allBtns=document.querySelectorAll('[data-mode]');
  allBtns.forEach(function(b){b.disabled=true;b.style.opacity='0.45';});
  var secs=mock?30:180;
  var iv=setInterval(function(){
    secs--;
    btn.textContent='⏳ '+secs+'s';
    if(secs<=0){
      clearInterval(iv);
      allBtns.forEach(function(b){b.disabled=false;b.style.opacity='';b.textContent=b.dataset.label;});
    }
  },1000);
  try{
    var r=await fetch('/admin/run_agent',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:mode,mock:mock})});
    var d=await r.json();
    if(!d.ok){clearInterval(iv);allBtns.forEach(function(b){b.disabled=false;b.style.opacity='';b.textContent=b.dataset.label;});alert('Error: '+(d.error||'unknown'));}
  }catch(e){clearInterval(iv);allBtns.forEach(function(b){b.disabled=false;b.style.opacity='';b.textContent=b.dataset.label;});alert('Request failed: '+e);}
}

function pickRows(arr,isCrypto){
  if(!arr||!arr.length)return'<p class="empty">No picks</p>';
  return arr.map(function(p){
    var sym=isCrypto?(p.symbol||p.ticker||''):(p.ticker||p.symbol||'');
    var det='entry $'+(p.entry_price||'—')+' &middot; tgt $'+(p.target_price||'—')+(p.stop_loss?' &middot; stop $'+p.stop_loss:'');
    return'<div class="pick-row"><span class="ticker">'+esc(sym)+'</span><span class="detail">'+det+'</span></div>';
  }).join('');
}

var TABS=[['stocks_st','ST Stocks',false],['stocks_lt','LT Stocks',false],
  ['crypto_st','Crypto ST',true],['crypto_lt','Crypto LT',true],['etfs_st','ETF ST',false],['etfs_lt','ETF LT',false]];

function picksPanel(p){
  picks=p;
  var avail=TABS.filter(function(t){return p[t[0]]&&p[t[0]].length;});
  if(!avail.length)return'<p class="empty">No picks today</p>';
  if(!avail.find(function(t){return t[0]===activeTab;}))activeTab=avail[0][0];
  var tabsHtml=avail.map(function(t){
    return'<button class="tab'+(t[0]===activeTab?' on':'')+'" onclick="switchTab(\\''+t[0]+'\\')">'
      +t[1]+' ('+p[t[0]].length+')</button>';
  }).join('');
  return'<div class="tabs">'+tabsHtml+'</div><div id="pcontent">'+pickRows(picks[activeTab],activeTab.startsWith('crypto'))+'</div>';
}

function switchTab(k){
  activeTab=k;
  document.querySelectorAll('.tab').forEach(function(b){
    var m=b.getAttribute('onclick').match(/'([^']+)'/);
    b.className='tab'+(m&&m[1]===k?' on':'');
  });
  document.getElementById('pcontent').innerHTML=pickRows(picks[k],k.startsWith('crypto'));
}

function feedback(list){
  if(!list.length)return'<p class="empty">No feedback yet</p>';
  return list.slice(0,15).map(function(f){
    var name=f.first_name||(f.username?'@'+f.username:'')||('user_'+String(f.chat_id).slice(-4));
    var dot=f.read?'':'<span class="unread"></span>';
    var plat=f.platform?'<span style="font-size:10px;background:rgba(255,255,255,.08);padding:1px 5px;border-radius:4px;margin-left:4px">'+esc(f.platform)+'</span>':'';
    var pg=f.page?'<span style="font-size:10px;color:var(--muted)"> · on '+esc(f.page)+'</span>':'';
    var cid=f.chat_id||'';
    var copyBtn='<button onclick="navigator.clipboard.writeText(\\''+cid+'\\');this.textContent=\\'✓\\';setTimeout(()=>this.textContent=\\''+cid+'\\',1200)" '
      +'style="font-size:10px;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);color:inherit;border-radius:4px;padding:2px 6px;cursor:pointer;margin-top:4px">'+cid+'</button>';
    return'<div class="fb-row">'
      +'<div class="fb-meta">'+dot+'<b onclick="openUser(\\''+cid+'\\')" style="cursor:pointer;text-decoration:underline">'+esc(name)+'</b>'+plat+pg+' &middot; '+age(f.submitted_at)+'</div>'
      +'<div class="fb-text">'+esc(f.text)+'</div>'
      +'<div>'+copyBtn+' <span style="font-size:10px;color:var(--muted)">↑ Render log filter</span></div>'
      +'</div>';
  }).join('');
}

/* ── Pending actions ── */
async function approve(cid,btn){
  btn.disabled=true;btn.textContent='…';
  await fetch('/admin/user/'+cid+'/approve',{method:'POST'});
  load();
}
async function reject(cid,btn){
  btn.disabled=true;btn.textContent='…';
  await fetch('/admin/user/'+cid+'/reject',{method:'POST'});
  load();
}
async function broadcast(){
  var t=document.getElementById('bcmsg');
  var msg=t.value.trim();if(!msg)return;
  t.disabled=true;
  var r=await fetch('/admin/broadcast',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:msg})});
  var d=await r.json();
  t.value='';t.disabled=false;
  alert('Sent to '+d.sent+' users'+(d.failed?' ('+d.failed+' failed)':'')+'.');
}

/* ── User detail drawer ── */
async function openUser(cid){
  _dTab='overview';
  document.getElementById('overlay').className='open';
  document.getElementById('drawer').className='open';
  document.getElementById('dname').textContent='Loading…';
  document.getElementById('dmeta').textContent='';
  document.getElementById('dpanel').innerHTML='<p class="loading">Loading…</p>';
  var r=await fetch('/admin/user/'+cid);
  if(!r.ok){document.getElementById('dpanel').innerHTML='<p class="empty">Error loading user</p>';return;}
  _dData=await r.json();
  renderDrawerHead();
  renderDrawerTab('overview');
}

function renderDrawerHead(){
  var d=_dData;
  var name=(d.first_name||d.username||('user_'+String(d.chat_id).slice(-4)));
  document.getElementById('dav').textContent=ini(d.first_name,d.username);
  document.getElementById('dname').textContent=name+(d.is_admin?' (admin)':'')+(d.is_banned?' 🚫':'');
  document.getElementById('dmeta').textContent=(d.username?'@'+d.username+' · ':'')+d.chat_id+' · last seen '+age(d.last_seen);
}

function dTab(t){
  _dTab=t;
  document.querySelectorAll('.d-tab').forEach(function(b){
    b.className='d-tab'+(b.getAttribute('onclick').includes("'"+t+"'")?' on':'');
  });
  renderDrawerTab(t);
}

function renderDrawerTab(t){
  var d=_dData;
  if(!d){return;}
  var h='';
  if(t==='overview'){
    var cfg=d.config||{};
    h='<div class="section-hd">Config</div>'
      +'<div class="kv-row"><span class="kv-key">Risk profile</span><span class="kv-val">'+esc(cfg.risk_profile||'—')+'</span></div>'
      +'<div class="kv-row"><span class="kv-key">Budget</span><span class="kv-val">$'+esc(cfg.budget||0)+'</span></div>'
      +'<div class="kv-row"><span class="kv-key">Goal return</span><span class="kv-val">'+esc(cfg.goal_pct||0)+'%</span></div>'
      +'<div class="kv-row"><span class="kv-key">Paused</span><span class="kv-val">'+esc(cfg.paused?'Yes':'No')+'</span></div>'
      +'<div class="kv-row"><span class="kv-key">Referral code</span><span class="kv-val">'+esc(cfg.referral_code||'—')+'</span></div>'
      +'<div class="section-hd">Summary</div>'
      +'<div class="kv-row"><span class="kv-key">Open positions</span><span class="kv-val">'+d.open_positions.length+'</span></div>'
      +'<div class="kv-row"><span class="kv-key">Closed trades</span><span class="kv-val">'+d.closed_positions_count+'</span></div>'
      +'<div class="kv-row"><span class="kv-key">Active alerts</span><span class="kv-val">'+d.alerts.length+'</span></div>'
      +'<div class="kv-row"><span class="kv-key">Watchlist items</span><span class="kv-val">'+d.watchlist.length+'</span></div>';
    if(d.watchlist.length){
      h+='<div class="section-hd">Watchlist</div><div style="font-size:12px;color:var(--muted2)">'+d.watchlist.map(function(w){return esc(w.ticker||w);}).join(', ')+'</div>';
    }
  }else if(t==='positions'){
    if(!d.open_positions.length){h='<p class="empty">No open positions</p>';}
    else{h=d.open_positions.map(function(p){
      var ticker=p.ticker||p.symbol||'?';
      var pnl=p.pnl_pct!=null?' · P&L: '+(p.pnl_pct>0?'+':'')+p.pnl_pct.toFixed(1)+'%':'';
      return'<div class="pos-row"><b>'+esc(ticker)+'</b>'+pnl
        +'<br><span style="color:var(--muted)">entry $'+(p.entry_price||'—')+' · stop $'+(p.stop_loss||'—')+' · tgt $'+(p.target_price||'—')+'</span></div>';
    }).join('');}
  }else if(t==='alerts'){
    if(!d.alerts.length){h='<p class="empty">No active alerts</p>';}
    else{h=d.alerts.map(function(a){
      var dir=a.direction==='above'?'↑':'↓';
      return'<div class="pos-row">'+dir+' <b>'+esc(a.ticker)+'</b> @ $'+a.price
        +(a.auto?'<span style="font-size:10px;background:rgba(255,255,255,.08);padding:1px 5px;border-radius:4px;margin-left:6px">auto</span>':'')+'</div>';
    }).join('');}
  }else if(t==='logs'){
    if(!d.logs.length){h='<p class="empty">No activity logged yet</p>';}
    else{
      h='<div style="font-size:11px;color:var(--muted);margin-bottom:8px">'+d.logs.length+' events (newest first)</div>';
      h+=d.logs.map(function(l){
        var lvlColor=l.level==='error'?'color:var(--red)':l.level==='warn'?'color:var(--amber)':'';
        var typeCls='lt-'+(l.type||'command');
        return'<div class="log-row" style="'+lvlColor+'">'
          +'<span class="log-ts">'+age(l.ts)+'</span>'
          +'<span class="log-type '+typeCls+'">'+esc(l.type||'')+'</span>'
          +'<span class="log-detail">'+esc(l.detail)+'</span>'
          +'</div>';
      }).join('');
    }
    if(d.feedback.length){
      h+='<div class="section-hd">Their feedback</div>';
      h+=d.feedback.map(function(f){
        return'<div class="fb-row"><div class="fb-meta">'+age(f.submitted_at)+'</div><div class="fb-text">'+esc(f.text)+'</div></div>';
      }).join('');
    }
  }else if(t==='actions'){
    var banBtn=d.is_banned
      ?'<button class="btn-success" onclick="doAction(\\'unban\\')">Unban user</button>'
      :'<button class="btn-danger" onclick="doAction(\\'ban\\')">Ban user</button>';
    h='<div class="section-hd">Send message</div>'
      +'<textarea class="msg-area" id="dmsg" placeholder="Type a message to this user…"></textarea>'
      +'<div class="action-row"><button class="btn-sm" onclick="doAction(\\'message\\')">Send message</button>'+banBtn+'</div>'
      +'<div id="daction-status" style="font-size:12px;color:var(--green);margin-top:8px"></div>'
      +'<div class="section-hd" style="margin-top:16px">User IDs</div>'
      +'<div class="kv-row"><span class="kv-key">chat_id</span>'
      +'<button onclick="navigator.clipboard.writeText(\\''+d.chat_id+'\\');this.textContent=\\'✓ Copied\\';setTimeout(()=>this.textContent=\\''+d.chat_id+'\\',2000)" '
      +'style="font-size:11px;background:rgba(255,255,255,.07);border:1px solid var(--border2);color:var(--text);border-radius:6px;padding:3px 8px;cursor:pointer">'+d.chat_id+'</button></div>';
  }
  document.getElementById('dpanel').innerHTML=h;
}

async function doAction(act){
  var cid=_dData.chat_id;
  var status=document.getElementById('daction-status');
  if(act==='message'){
    var txt=document.getElementById('dmsg').value.trim();
    if(!txt){status.style.color='var(--red)';status.textContent='Enter a message first.';return;}
    var r=await fetch('/admin/user/'+cid+'/message',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:txt})});
    status.style.color='var(--green)';status.textContent='Message sent!';
    document.getElementById('dmsg').value='';
  }else if(act==='ban'||act==='unban'){
    if(!confirm((act==='ban'?'Ban':'Unban')+' this user?'))return;
    await fetch('/admin/user/'+cid+'/'+act,{method:'POST'});
    status.style.color='var(--amber)';status.textContent='Done — reload to refresh.';
    openUser(cid);
  }
}

function closeDrawer(){
  document.getElementById('drawer').className='';
  document.getElementById('overlay').className='';
  _dData=null;
}

// ── Actionability ──────────────────────────────────────────────────────────
// "Could a user have acted on this at the price we published?" — separate from
// whether the pick was RIGHT (that is the evaluator, and it needs ~1,500 obs).
// These are descriptive, so a few dozen fills already say something. Every
// figure carries its n, because a percentage over 20 rows still misleads.
// ── The synthetic trader's book vs its SPY twin ──────────────────────────
// Phase-1 headline of the tournament (2026-09-19). A METRIC, deliberately not
// a finding: a curve is something you read, not something you rule on, so it
// lives here beside the other bot measurements and never on the findings card.
function bookSection(p){
  if(!p || p.error) return '';
  var head='<div class="card" id="book-card"><div class="card-title">Synthetic trader &middot; book vs SPY twin';
  var why='<div class="fb-meta" style="margin-bottom:8px">The bot sizes every paper buy with the app&rsquo;s own sizer, '
    +'obeys the portfolio rules, and exits at target, stop or the time stop. The twin puts the SAME dollars into SPY '
    +'on the SAME days, so the only difference between the two curves is what was bought.</div>';
  if(!p.active){ return head+'</div>'+why+'<div class="fb-meta">'+esc(p.note||'No curve yet.')+'</div></div>'; }
  var a=p.alpha_pct, cls = (a==null) ? '' : (a>=0 ? 'p-active' : 'p-pending');
  var pill = (a==null) ? '' : ' <span class="pill '+cls+'">'+(a>0?'+':'')+a+' pts vs twin</span>';
  var fmt=function(v){ return v==null ? '&mdash;' : '$'+Number(v).toLocaleString(undefined,{maximumFractionDigits:0}); };
  var pct=function(v){ return v==null ? '&mdash;' : (v>0?'+':'')+v+'%'; };
  var line='<div class="fb-text">Bot <b>'+fmt(p.bot_equity)+'</b> ('+pct(p.bot_ret_pct)+') &middot; SPY twin <b>'
    +fmt(p.twin_equity)+'</b> ('+pct(p.twin_ret_pct)+') &middot; since '+esc(p.start_date)+' &middot; '
    +p.days+' trading day'+(p.days==1?'':'s')+'</div>';
  var dd='<div class="fb-meta">max drawdown: bot <b>'+pct(p.max_drawdown_pct==null?null:-p.max_drawdown_pct)
    +'</b> &middot; twin <b>'+pct(p.twin_max_drawdown_pct==null?null:-p.twin_max_drawdown_pct)+'</b> &middot; '
    +p.open_positions+' open &middot; '+p.buys+' buys / '+p.sells+' sells</div>';
  var warn = p.sample_warning ? '<div class="fb-meta" style="margin-top:6px">&#9888; '+esc(p.sample_warning)+'</div>' : '';
  return head+pill+'</div>'+why+line+dd+sparkPair(p.curve)+warn+'</div>';
}
function sparkPair(curve){
  if(!curve || curve.length<2) return '';
  var W=300, H=60, vals=[];
  curve.forEach(function(c){ if(c[1]!=null) vals.push(c[1]); if(c[2]!=null) vals.push(c[2]); });
  if(vals.length<2) return '';
  var lo=Math.min.apply(null,vals), hi=Math.max.apply(null,vals); if(hi===lo){ hi=lo+1; }
  var pts=function(i){
    return curve.map(function(c,k){ var v=c[i]; if(v==null) return null;
      var x=(k/(curve.length-1))*W, y=H-((v-lo)/(hi-lo))*(H-4)-2; return x.toFixed(1)+','+y.toFixed(1); })
      .filter(function(s){ return s!==null; }).join(' ');
  };
  return '<svg viewBox="0 0 '+W+' '+H+'" preserveAspectRatio="none" style="width:100%;height:60px;margin-top:6px;display:block">'
    +'<polyline fill="none" stroke="#f59e0b" stroke-width="1.5" points="'+pts(2)+'"></polyline>'
    +'<polyline fill="none" stroke="#3b82f6" stroke-width="1.5" points="'+pts(1)+'"></polyline></svg>'
    +'<div class="fb-meta"><span style="color:#3b82f6">&#9644;</span> bot &nbsp; '
    +'<span style="color:#f59e0b">&#9644;</span> SPY twin</div>';
}

// ── The tournament standings ─────────────────────────────────────────────
// Phase 2. Every arm trades the same days through the same trader, so the
// difference between them is the strategy. A METRIC: it is read, never ruled
// on, so it never appears on the Engine findings card.
function tournamentSection(t){
  if(!t || t.error) return '';
  var rows = t.rows || [];
  if(!rows.length) return '';
  var any = rows.some(function(r){ return r.active; });
  var pct=function(v){ return v==null ? '&mdash;' : (v>0?'+':'')+v+'%'; };
  var money=function(v){ return v==null ? '&mdash;' : '$'+Number(v).toLocaleString(undefined,{maximumFractionDigits:0}); };
  var body = rows.map(function(r,i){
    if(!r.active){
      return '<div class="fb-row"><div class="fb-meta"><b>'+esc(r.arm)+'</b></div>'
        +'<div class="fb-text fb-meta">no curve yet &mdash; this arm has not traded</div></div>';
    }
    var medal = i===0 ? '&#129351; ' : '';
    return '<div class="fb-row"><div class="fb-meta">'+medal+'<b>'+esc(r.arm)+'</b> &middot; '
      +r.days+' day'+(r.days==1?'':'s')+'</div>'
      +'<div class="fb-text">'+money(r.bot_equity)+' &middot; <b>'+pct(r.bot_ret_pct)+'</b>'
      +' &middot; own twin '+pct(r.twin_ret_pct)
      +' &middot; max drawdown '+pct(r.max_drawdown_pct==null?null:-r.max_drawdown_pct)+'</div></div>';
  }).join('');
  var note = any
    ? '<div class="fb-meta" style="margin-top:8px">Ranked by RETURN over the same days. '
      +'Alpha is per-arm (each twin gets that arm&rsquo;s own cash flows), so it compares timing '
      +'WITHIN an arm and not across them. Below 30 trading days this is a direction, not a verdict.</div>'
    : '<div class="fb-meta">No arm has traded yet.</div>';
  return '<div class="card" id="tourney-card"><div class="card-title">Tournament standings</div>'
    +'<div class="fb-meta" style="margin-bottom:8px">Engine variants traded side by side on the '
    +'same days, through the same trader, paper only. <b>spy_hold</b> is the index doing nothing &mdash; '
    +'the alternative every other arm has to beat.</div>'
    +body+note+'</div>';
}

function actionSection(a){
  if(!a || a.error) return '';
  var e=a.entry||{}, st=a.stops||{}, oc=a.outcomes||{};
  if(!e.n) return '';
  var breach = e.outside_pct||0;
  var pill = breach>10 ? '<span class="pill p-pending">'+breach+'% unreachable</span>'
                       : '<span class="pill p-active">'+breach+'% unreachable</span>';
  var rows = (e.examples||[]).map(function(x){
    return '<div class="fb-row"><div class="fb-meta"><b>'+x.ticker+'</b> · '+x.date+'</div>'
      +'<div class="fb-text">published $'+x.pick_entry+' → filled $'+x.fill
      +' &nbsp;<b>'+(x.slippage_pct>0?'+':'')+x.slippage_pct+'%</b>'
      +' &nbsp;<span class="fb-meta">promised within '+x.window_pct+'%</span></div></div>';
  }).join('');

  var warn = a.sample_warning
    ? '<div class="fb-meta" style="margin-top:6px">⚠️ '+a.sample_warning+'</div>' : '';
  var ocline = oc.usable
    ? '<div class="fb-meta">exits: '+JSON.stringify(oc.counts)+'</div>'
    : '<div class="fb-meta">exit reason: <b>not recorded</b> — '+(oc.note||'')+'</div>';

  return '<div class="card"><div class="card-title">Actionability '+pill+'</div>'
    +'<div class="fb-meta" style="margin-bottom:8px">Did our own fills land inside the entry window the '
    +'morning message promised? A pick that filled above it could not be taken by a user who followed '
    +'the instruction.</div>'
    +'<div class="fb-text"><b>'+e.outside_window+' of '+e.n+'</b> picks filled outside their window'
    +' · median slippage <b>'+e.median_slippage_pct+'%</b>'
    +' · worst <b>+'+e.worst_pct+'%</b></div>'
    +'<div class="fb-meta">includes <b>'+(e.closed_n||0)+'</b> closed position(s) — a breach stays counted '
    +'after the trade ends'
    +((e.undated||0) ? ' · <b>'+e.undated+'</b> older fill(s) have no open date and cannot be matched to a pick' : '')
    +'</div>'
    +rows
    +'<div class="fb-text" style="margin-top:8px">Stops: median <b>'+st.median_stop_pct+'%</b> below entry'
    +' · n='+st.n+'</div>'
    +'<div class="fb-meta">'+(st.assessed
        ? '<b>'+st.assessed+'</b> of '+st.n+' could be checked against the stock&#39;s own daily range'
          +' · <b>'+st.tight+'</b> sat inside it'
          +' (measured from the fill) · of <b>'+(st.engine_assessed_open||0)+'</b> open position(s) whose published stop could be judged, <b>'+(st.tight_open_engine||0)+'</b> were published that tight'
        : 'none of the '+st.n+' could be checked against the stock&#39;s daily range (no volatility on record)')
    +'</div>'
    +ocline+warn+'</div>';
}

// ── Traffic by hour ────────────────────────────────────────────────────────
// Evidence for the Render upgrade decision. The bar chart is UTC hours; bars
// outside the keep-warm window are the ones that argue for paying, and only
// then if somebody actually hit them.
function trafficSection(t){
  if(!t || t.error) return '';
  if(t.no_data){
    return '<div class="card"><div class="card-title">Traffic by hour</div>'
      +'<div class="fb-meta">No interactions counted yet this month. Counting started when '
      +'this build deployed — an empty chart means <b>no data</b>, not "nobody uses it at night".</div></div>';
  }
  var max = 1;
  (t.hours||[]).forEach(function(h){ if(h.hits>max) max=h.hits; });

  var bars = (t.hours||[]).map(function(h){
    var pct = Math.round(h.hits/max*100);
    var col = h.warm ? '#3b82f6' : (h.hits ? '#f59e0b' : '#334155');
    var lbl = h.hits ? h.hits + ' hit' + (h.hits==1?'':'s') : 'none';
    if(h.cold) lbl += ' · ' + h.cold + ' cold start' + (h.cold==1?'':'s');
    return '<div title="' + String(h.hour).padStart(2,'0') + ':00 UTC — ' + lbl
      + (h.warm ? ' (server warm)' : ' (server asleep)') + '" style="flex:1;display:flex;'
      + 'flex-direction:column;justify-content:flex-end;align-items:center;height:70px">'
      + '<div style="width:80%;height:' + Math.max(pct,2) + '%;background:' + col
      + ';border-radius:2px 2px 0 0"></div>'
      + '<div style="font-size:8px;color:#64748b;margin-top:2px">' + h.hour + '</div></div>';
  }).join('');

  var urows = (t.users||[]).slice(0,8).map(function(u){
    return '<div class="fb-row"><div class="fb-meta"><b>' + u.chat_id + '</b></div>'
      + '<div class="fb-text">' + u.hits + ' interaction' + (u.hits==1?'':'s')
      + (u.cold_window ? ' · <b>' + u.cold_window + '</b> while the server was scheduled asleep'
                       : ' · none outside the warm window') + '</div></div>';
  }).join('');

  var verdict = t.outside_window
    ? '<b>' + t.outside_window + '</b> interaction' + (t.outside_window==1?'':'s')
      + ' landed in the cold window'
      + (t.outside_window_cold ? ', <b>' + t.outside_window_cold + '</b> of which paid a cold start (30-60s wait)'
                               : ', none of which hit a cold server — they were covered by traffic already keeping it up')
    : 'Nothing landed in the cold window. On this month so far, the narrowed schedule costs users nothing.';

  var pill = t.outside_window_cold
    ? '<span class="pill p-pending">' + t.outside_window_cold + ' cold start(s)</span>'
    : '<span class="pill p-active">no cold starts</span>';

  return '<div class="card"><div class="card-title">Traffic by hour ' + pill + '</div>'
    +'<div class="fb-meta" style="margin-bottom:8px">Interactions per UTC hour, ' + t.month + '. '
    +'Blue = keep-warm window, amber = server scheduled asleep. Upgrading Render is only worth it '
    +'if the amber bars carry real cold starts.</div>'
    +'<div style="display:flex;gap:1px;align-items:flex-end;margin:10px 0">' + bars + '</div>'
    +'<div class="fb-text">' + verdict + '</div>'
    +'<div class="fb-text" style="margin-top:6px">' + t.total + ' total this month · '
    +t.cold_starts + ' cold start(s) overall · busiest hour <b>'
    +(t.peak_hour===null?'—':String(t.peak_hour).padStart(2,'0')+':00 UTC')+'</b></div>'
    +urows
    +'<div class="fb-meta" style="margin-top:8px">⚠️ This is a <b>floor, not a total</b>: if a cold '
    +'/start is dropped before Flask handles it, there is no request to count. Treat it as '
    +'"at least this many".</div></div>';
}

// ── Position audit ─────────────────────────────────────────────────────────
// Arithmetic integrity of stored positions. This is where the synthetic bot
// earns its keep: it has surfaced three defects (paper targets stored as null,
// drained paper cash, inverted levels) that no win-rate would ever have shown,
// because each only appears when a real position is built by the real path.
// Uses the existing card/pill/fb-row styles — no new CSS to drift.
function auditSection(a){
  if(!a) return '';
  var f=a.findings||[], s=a.summary||{};
  var badge = s.live_open
    ? '<span class="pill p-pending">'+s.live_open+' live</span>'
    : '<span class="pill p-active">clean</span>';
  var reop = s.reopened ? ' <span class="pill p-pending">'+s.reopened+' reopened</span>' : '';
  var head='<div class="card-title">Position audit '+badge+reop+'</div>';
  if(!f.length)
    return '<div class="card">'+head+'<p class="empty">No integrity problems found.</p></div>';

  var rows=f.map(function(x){
    var handled = (x.status==='resolved'||x.status==='ignored');
    var acts = handled
      ? '<button class="btn-sm" onclick="setAudit(\\''+x.id+'\\',\\'open\\')">reopen</button>'
      : '<button class="btn-success" onclick="setAudit(\\''+x.id+'\\',\\'resolved\\')">resolved</button> '
        +'<button class="btn-sm" onclick="setAudit(\\''+x.id+'\\',\\'ignored\\')">ignore</button>';
    var tag = x.status==='reopened'
        ? '<span class="pill p-pending">reopened</span>'
        : (handled ? '<span class="pill p-idle">'+x.status+'</span>'
                   : (x.live ? '<span class="pill p-pending">live</span>'
                             : '<span class="pill p-idle">historical</span>'));
    return '<div class="fb-row">'
      +'<div class="fb-meta"><b>'+x.ticker+'</b> · '+x.check+' · '+(x.opened||'')+' '+tag+'</div>'
      +'<div class="fb-text">'+x.detail+'</div>'
      +'<div style="margin-top:6px">'+acts+'</div>'
      +'</div>';
  }).join('');

  return '<div class="card">'+head
    +'<div class="fb-meta" style="margin-bottom:8px">Derived fresh on every load &mdash; only your '
    +'resolved/ignored marks are stored. A <b>live</b> finding you resolve that is still present '
    +'next load returns as <b>reopened</b>.</div>'
    +rows+'</div>';
}

function selfhealCard(rows){
  rows = rows||[];
  var head='<h2>Self-heal fixes awaiting review</h2>';
  // Always renders. An invisible card is indistinguishable from a broken one —
  // and the whole reason this exists is that fixes sat on branches for four
  // days with nobody told.
  if(!rows.length){
    return '<div class="card">'+head
      +'<div class="fb-meta">Nothing waiting. Automatic fixes appear here when a '
      +'monitor fails and the fix passes every test.</div></div>';
  }
  var body=rows.map(function(x){
    var age='';
    if(x.when){ try{ age=' &middot; '+age_(x.when); }catch(e){} }
    var d=x.diff||[];
    var stat=d.map(function(f){
      return '<div class="fb-meta"><code>'+esc(f.path)+'</code> +'+f.add+' &minus;'+f['del']+'</div>';
    }).join('');
    var patches=d.map(function(f){
      return '<div style="margin-top:10px"><div class="fb-meta"><code>'+esc(f.path)+'</code></div>'
        +'<pre style="overflow-x:auto;font-size:12px;line-height:1.45;margin:4px 0">'
        +diffHtml(f.patch)+'</pre>'
        +(f.clipped?'<div class="fb-meta">&#9888; diff truncated here &mdash; open on GitHub for the rest</div>':'')
        +'</div>';
    }).join('');
    var more=x.more_files?('<div class="fb-meta">+'+x.more_files+' more file(s) not shown</div>'):'';
    return '<div class="fb">'
      +'<div class="fb-meta">'+esc(x.branch)+age+'</div>'
      +'<div class="fb-text" style="font-size:15px">Automatic fix touching <code>'
        +esc(x.files)+'</code></div>'
      +'<div class="fb-meta">'+x.ahead+' commit(s) ahead of main'
        +(x.behind?(' &middot; '+x.behind+' behind &mdash; may be stale'):'')+'</div>'
      +stat
      +'<details class="fdet"><summary><span class="fchev">&#9656;</span>Read the diff</summary>'
        +patches+more
        +'<div class="fb-meta" style="margin-top:8px"><a target="_blank" rel="noopener" href="'
        +x.url+'">Open on GitHub &rarr;</a></div>'
      +'</details>'
      +'<div style="margin-top:8px">'
        +'<button class="btn-success" onclick="selfhealAct(this,\\''+x.branch+'\\',\\'merge\\')">Merge &amp; deploy</button> '
        +'<button class="btn-sm" onclick="selfhealAct(this,\\''+x.branch+'\\',\\'discard\\')">Discard</button>'
      +'</div>'
      +'</div>';
  }).join('');
  return '<div class="card">'+head
    +'<div class="fb-meta" style="margin-bottom:10px">Written by an LLM with no human '
    +'in the loop, and gated on the full test suite. <b>Read the diff before merging</b> '
    +'&mdash; merging goes straight to main and Render deploys it to real users.</div>'
    +body+'</div>';
}

// Newline via fromCharCode, NOT a backslash escape: this JS lives inside a
// Python triple-quoted string, so Python would consume the escape and emit a
// real newline into a JS string literal — a syntax error that kills the whole
// script. Same family as the lone-surrogate emoji that 500'd the page.
function diffHtml(p){
  var NL=String.fromCharCode(10);
  return esc(p||'').split(NL).map(function(l){
    var c=l.charAt(0), col='';
    if(c==='+') col='color:#2ea043';
    else if(c==='-') col='color:#f85149';
    else if(c==='@') col='color:#8b949e;font-weight:600';
    return '<div style="'+col+'">'+(l===''?'&nbsp;':l)+'</div>';
  }).join('');
}

function _shMsg(el, text, bad){
  // IN-PAGE result, not alert(). A suppressed alert would hide a GitHub 403
  // just as silently as the suppressed confirm hid the whole action.
  var box = el.parentNode.querySelector('.shmsg');
  if(!box){ box = document.createElement('div'); box.className = 'shmsg fb-meta';
            box.style.marginTop = '6px'; el.parentNode.appendChild(box); }
  box.textContent = text;
  box.style.color = bad ? 'var(--loss, #f85149)' : '';
}

function _shDisarm(el){
  if(el._t){ clearTimeout(el._t); el._t = null; }
  if(el.dataset.armed === '1'){
    el.dataset.armed = '0';
    if(el.dataset.label) el.innerHTML = el.dataset.label;
  }
}

async function selfhealAct(el, branch, action){
  // 🔴 TWO-STEP IN-PAGE CONFIRMATION, never confirm().
  // The original gate was `if(!confirm(msg)) return;` — a SILENT failure
  // path. A browser that suppresses dialogs (Chrome offers exactly that after
  // repeated ones) or Telegram's in-app browser, where confirm is blocked
  // outright, makes it return false, so the handler returned with no fetch,
  // no error and no trace. On 2026-09-13 the owner clicked Merge and NOTHING
  // happened: main unchanged, branch still there, merge provably clean. The
  // acknowledge path worked the same evening precisely because it has no
  // confirm. Arming in the page cannot be suppressed by the browser.
  if(el.dataset.armed !== '1'){
    el.dataset.armed = '1';
    el.dataset.label = el.innerHTML;
    el.innerHTML = (action === 'merge') ? 'Confirm &mdash; deploys now' : 'Confirm delete';
    _shMsg(el, action === 'merge'
      ? 'Click again to merge ' + branch + ' into main. Render deploys it to real users.'
      : 'Click again to delete ' + branch + '. The SHA is recorded so it can be restored.');
    el._t = setTimeout(function(){ _shDisarm(el); _shMsg(el, ''); }, 8000);
    return;
  }
  _shDisarm(el);
  el.disabled = true;
  _shMsg(el, action === 'merge' ? 'Merging…' : 'Deleting…');
  try{
    var r = await fetch('/admin/selfheal/' + branch + '/' + action, {method:'POST'});
    var j = {};
    try{ j = await r.json(); }catch(e){}
    // A 403 from GitHub must be LOUD. The token dispatches workflows, which
    // implies merge scope but does not prove it — a silent no-op here would
    // read as success and the branch would sit unmerged.
    if(!r.ok){
      el.disabled = false;
      _shMsg(el, 'FAILED (HTTP ' + r.status + '): ' + (j.error || '') + ' ' + (j.detail || ''), true);
      return;
    }
    _shMsg(el, j.note || 'Done.');
    load();
  }catch(e){ el.disabled = false; _shMsg(el, 'Network error: ' + e, true); }
}

function age_(iso){ return age(iso); }

function findingsCard(rows,decidedN){
  rows = rows||[];
  var head='<h2>Engine findings</h2>';
  // Renders even with nothing pending. An invisible card reads as a broken
  // feature — the whole point is that you can come here and SEE there is
  // nothing waiting on you, rather than wondering where it went.
  if(!rows.length){
    return '<div class="card">'+head
      +'<div class="fb-meta">Nothing waiting on you. '
      +(decidedN?(decidedN+' already decided.'):'')
      +'</div></div>';
  }
  // Plain words, not the internal status string. The owner reads this to
  // decide; `awaiting_approval` and `resolved_UNAPPROVED` are my vocabulary.
  var LABEL={open:'Needs your decision',
             awaiting_approval:'Waiting for your decision',
             approved:'You approved this &mdash; I can build it',
             resolved_UNAPPROVED:'Built WITHOUT your approval'};
  var body=rows.map(function(x,i){
    var bad = x.status==='resolved_UNAPPROVED';
    // An OPEN finding that now carries a concrete proposed change is
    // approvable: the daily analysis attaches one to TECHNICAL BUGS, where a
    // single instance is enough to act on. Without a proposal there is still
    // nothing to consent to, so the verbs stay Acknowledge / Won't fix.
    var hasPlan = !!x.proposed_change;
    var acts = bad
      ? '<span class="fb-meta">This was implemented without your approval. Check the commit history.</span>'
      : ((x.status==='awaiting_approval' || (x.status==='open' && hasPlan))
          ? '<button class=\"btn-success\" onclick=\"setFinding(\\''+x.id+'\\',\\'approved\\')\">Approve &amp; build</button> '
            +'<button class=\"btn-sm\" onclick=\"setFinding(\\''+x.id+'\\',\\'wont_fix\\')\">Decline</button>'
          : x.status==='open'
            // NOT "Approve" — this branch is the one with NO plan attached, so
            // there is no concrete change to consent to and the endpoint
            // returns 409 for exactly that case. (It used to read "nothing has
            // been proposed for an OPEN finding", which stopped being true when
            // the daily analysis began proposing fixes for technical bugs; the
            // rule it stood for did not change, only the proxy.) "Acknowledge"
            // is the right verb for a HISTORICAL finding that cannot be un-made
            // — a past fill — and it leaves the worklist without claiming a
            // change was sanctioned.
            ? '<button class=\"btn-sm\" onclick=\"setFinding(\\''+x.id+'\\',\\'acknowledged\\')\">Acknowledge</button> '
              +'<button class=\"btn-sm\" onclick=\"setFinding(\\''+x.id+'\\',\\'wont_fix\\')\">Won&#39;t fix</button>'
            : '<span class="fb-meta">Approved '+(x.approved_on||'')+'.</span>');
    // 🔴 The PLAIN sentence leads. The technical text is written for an
    // engineer — it names functions and bug classes — and rendering it as the
    // whole card made the proposal unreadable, which turns approving into a
    // rubber stamp. Detail stays one tap away, never in the way.
    // The two things the owner is judging are NOT alike. A technical bug
    // restores intended behaviour and changes no strategy. A decision-engine
    // change alters what real users are told to buy, so it needs outcome
    // evidence over time — the n>=30 gate — and never the bot's win rate.
    // Unclassified renders as engine: fail toward the closer look.
    // 🔴 THREE states, not two. A record proposed before the category field
    // existed has none, and defaulting it to 'engine' made the card assert
    // "Changes how picks are chosen" about a STORAGE CLEANUP — a claim the
    // data does not support. Fail-safe means demanding a closer look, never
    // inventing a fact. Unclassified says so and claims nothing.
    var cat = (x.category === 'bug' || x.category === 'engine') ? x.category : '';
    var CHIP = {bug:['fbug','Technical bug'],
                engine:['feng','Decision-engine change'],
                '':['func','Not yet classified']};
    var chip = '<span class="fchip '+CHIP[cat][0]+'">'+CHIP[cat][1]+'</span>';
    var basis = '';
    if(cat==='bug'){
      basis = '<div class="fb-meta">Fixes broken behaviour. Does not change how picks are chosen.</div>';
    } else if(cat==='engine'){
      basis = '<div class="fb-meta">Changes how picks are chosen or levelled &mdash; '
        + (x.n ? ('based on '+x.n+' observation(s)'
                  + (x.n < 30 ? '. <b>Below the 30 needed to be conclusive.</b>'
                              : '.'))
               : 'no outcome sample recorded yet.')
        + '</div>';
    }
    // x.title is what makes an OPEN finding readable: nothing is proposed for
    // it, so the first three are empty and every worklist item would render
    // "(no description recorded)" — the unreadable-proposal failure, one step
    // earlier in the flow.
    var plain = x.proposed_summary || x.proposed_change || x.note || x.title
              || '(no description recorded)';
    var tech  = x.proposed_summary ? (x.proposed_change||'') : '';
    // Say who wrote the proposal. The owner must read an automatic one with
    // the right prior: these are the finding's OWN fix text, and one of them
    // was wrong for five days (the entry-window findings recommended widening
    // the published window, a fix this project had investigated and rejected).
    // A proposal is a hypothesis, which is exactly why it is proposed and not
    // implemented.
    var origin = (x.proposed_by === 'auto')
      ? '<div class="fb-meta">Proposed automatically from the finding&rsquo;s own suggested fix &mdash; '
        + 'no human reviewed it. Read the detail before approving.</div>'
      : '';
    var det = '';
    if(tech || x.proposed_files){
      det = '<details class="fdet"><summary><span class="fchev">&#9656;</span>Technical detail</summary>'
          + (tech?'<div class="fb-text">'+tech+'</div>':'')
          + (x.proposed_files?'<div class="fb-meta">files: <code>'+x.proposed_files+'</code></div>':'')
          + '<div class="fb-meta">id: <code>'+x.id+'</code></div>'
          + '</details>';
    }
    return '<div class="fb">'
      // Emoji here must be an HTML ENTITY. A surrogate-pair escape is correct
      // in JS source but this JS lives inside a Python triple-quoted
      // string, and Python reads that as two LONE SURROGATES rather than an
      // emoji — the response then dies with UnicodeEncodeError and the WHOLE
      // /admin page 500s. Use an HTML entity, which is inert to Python.
      +'<div class="fb-meta">'+(bad?'&#128680; ':'')+(LABEL[x.status]||x.status)+'</div>'
      +chip
      +'<div class="fb-text" style="font-size:15px;line-height:1.5">'+plain+'</div>'
      +basis
      +origin
      +det
      +'<div style="margin-top:8px">'+acts+'</div>'
      +'</div>';
  }).join('');
  return '<div class="card">'+head
    +'<div class="fb-meta" style="margin-bottom:10px">Changes I want to make to the app. '
    +'<b>Approve &amp; build</b> starts an agent that writes the fix and opens it for review on the '
    +'self-heal card &mdash; it does <b>not</b> put anything live.</div>'
    +'<div id="find-msg" class="fb-meta" style="margin-bottom:8px"></div>'
    +body+'</div>';
}
// 🔴 Results render IN THE PAGE, never through alert(). A browser can
// suppress dialogs and Telegram's in-app browser blocks them outright, so a
// suppressed alert is indistinguishable from a click that did nothing — the
// exact defect that made the merge button look broken for weeks. That matters
// more here than it used to: approving now SPENDS a model call and writes
// code, so a silent failure would leave the owner believing a fix was on its
// way when nothing had started.
function _findMsg(html, bad){
  var el=document.getElementById('find-msg');
  if(!el){ return; }
  el.innerHTML=html;
  el.style.color = bad ? '#f87171' : 'var(--muted)';
}
async function setFinding(id,status){
  _findMsg('Saving&hellip;');
  var r, d;
  try{
    r=await fetch('/admin/findings/'+encodeURIComponent(id),
      {method:'POST',headers:{'Content-Type':'application/json'},
       body:JSON.stringify({status:status})});
  }catch(e){ _findMsg('Network error &mdash; nothing was saved.', true); return; }
  try{ d=await r.json(); }catch(e){ d={}; }
  if(!r.ok){
    _findMsg('FAILED (HTTP '+r.status+'): '+esc((d&&d.error)||'no detail'), true);
    return;
  }
  // The decision is saved either way; the BUILD is reported separately,
  // because a failed dispatch must never look like a fix on its way.
  var b=d.build;
  if(status==='approved'){
    if(b && b.ok){ _findMsg('Approved. A build was started &mdash; the fix will appear on the self-heal card for review.'); }
    else if(b){ _findMsg('Approved and saved, but the build did NOT start: '+esc(b.error||'unknown'), true); }
    else { _findMsg('Approved.'); }
  } else {
    _findMsg('Saved: '+esc(status)+'.');
  }
  load();
}

// Same reasoning as setFinding: a suppressed dialog is indistinguishable from
// a click that did nothing. Found by the guard on setFinding, whose byte-window
// reached into this function — worth keeping as the reason this one changed.
async function setAudit(id,status){
  _findMsg('Saving&hellip;');
  var r;
  try{
    r=await fetch('/admin/audit/'+encodeURIComponent(id),
      {method:'POST',headers:{'Content-Type':'application/json'},
       body:JSON.stringify({status:status})});
  }catch(e){ _findMsg('Network error &mdash; nothing was saved.', true); return; }
  if(!r.ok){ _findMsg('FAILED (HTTP '+r.status+') saving the audit decision.', true); return; }
  _findMsg('Saved: '+esc(status)+'.');
  load();
}

async function load(){
  var r;
  try{r=await fetch('/admin/data');}
  catch(e){document.getElementById('root').innerHTML='<p class="empty">Network error</p>';return;}
  if(r.status===302||r.status===401){window.location='/admin/login';return;}
  if(!r.ok){document.getElementById('root').innerHTML='<p class="empty">Error '+r.status+'</p>';return;}
  var d=await r.json();
  document.getElementById('root').innerHTML=
    selfhealCard(d.selfheal)+
    findingsCard(d.findings, d.findings_decided)+
    metrics(d.stats)
    +pendingSection(d.pending)
    +broadcastBar()
    +'<div class="grid2">'
      +'<div class="card"><div class="card-title">Users <span style="font-weight:400;color:var(--muted)">(click to inspect)</span></div>'+usersList(d.users)+'</div>'
      +'<div class="card"><div class="card-title">Cron health</div>'+cron(d.cron,d.last_morning_run)+'</div>'
    +'</div>'
    +'<div class="grid2">'
      +'<div class="card"><div class="card-title">Today&rsquo;s picks</div>'+picksPanel(d.picks)+'</div>'
      +'<div class="card"><div class="card-title">Feedback</div>'+feedback(d.feedback)+'</div>'
    +'</div>'
    +auditSection(d.audit)
    +bookSection(d.sim_portfolio)
    +tournamentSection(d.tournament)
    +actionSection(d.actionability)
    +trafficSection(d.traffic);
  document.getElementById('ts').textContent='Updated '+new Date().toLocaleTimeString();
}

/* Poll ONLY while the tab is visible.
   This service is on Render FREE and is meant to sleep (nothing scheduled
   touches it any more). A 60s poll defeats the 15-min idle timer outright, so
   ONE forgotten /admin tab pins the instance awake around the clock -- ~744
   h/mo against a 750 h ACCOUNT pool shared with three other apps. It also
   MASKS every sleep bug, because while it polls the service never goes cold.
   A hidden tab is nobody looking, so it must not keep the dashboard warm.
   Coming back refreshes at once when the data is already a cycle old, so the
   card is never stale on return -- a paused poll must not become stale data. */
/* ...and stop when nobody is actually LOOKING, not merely when hidden.
   document.hidden catches a backgrounded tab. It does NOT catch the case that
   actually happened: /admin left open and VISIBLE on a second monitor
   overnight, polling once a minute for 4.5 hours straight and pinning the
   instance awake right through the hours the keep-warm window deliberately
   leaves cold. Slowing the poll would not help -- any request inside Render's
   15-min idle timer resets it, so only STOPPING lets the service sleep. */
var _lastLoad=Date.now();
var _lastActive=Date.now();
var _paused=false;
var IDLE_MS=30*60*1000;

function _idle(){ return Date.now()-_lastActive>IDLE_MS; }

/* A paused poll MUST announce itself. Silently freezing would leave a stale
   dashboard that looks live -- the same failure as an empty card that does not
   say it is empty, or a bad date rendering as a number. */
function _pause(){
  if(_paused) return;
  _paused=true;
  var el=document.getElementById('ts');
  if(el) el.textContent='Paused (idle) — last updated '
                        +new Date(_lastLoad).toLocaleTimeString();
}

function _wake(){
  _lastActive=Date.now();
  if(!_paused) return;          /* active tabs: just refresh the activity stamp */
  _paused=false;                /* MUST reset, or a later idle never re-announces */
  _tick();                      /* we were paused, so the data is >= IDLE_MS old */
}

function _tick(){
  if(document.hidden) return;
  if(_idle()){ _pause(); return; }
  _lastLoad=Date.now(); load();
}

load();
setInterval(_tick,60000);
['mousemove','keydown','click','scroll','touchstart','wheel'].forEach(function(ev){
  document.addEventListener(ev,_wake,{passive:true});
});
document.addEventListener('visibilitychange',function(){
  if(document.hidden) return;
  _wake();
  if(Date.now()-_lastLoad>60000) _tick();
});
</script>
</body>
</html>"""


# ── Admin routes ──────────────────────────────────────────────────────────────

@app.route("/admin/login")
def admin_login():
    return _ADMIN_LOGIN_HTML, 200


@app.route("/admin/github")
def admin_github_redirect():
    """Kick off GitHub OAuth — redirect browser to GitHub authorization page."""
    client_id = os.environ.get("GITHUB_CLIENT_ID", "")
    if not client_id:
        return "GITHUB_CLIENT_ID not configured", 500
    # state token prevents CSRF
    state = _sec.token_urlsafe(16)
    session["oauth_state"] = state
    params = f"client_id={client_id}&scope=read:user&state={state}"
    return redirect(f"https://github.com/login/oauth/authorize?{params}")


@app.route("/admin/callback")
def admin_github_callback():
    """GitHub redirects here after user authorizes. Exchange code → token → verify username."""
    error = request.args.get("error")
    if error:
        return redirect("/admin/login?error=oauth")

    code  = request.args.get("code", "")
    state = request.args.get("state", "")

    # CSRF check
    if not state or state != session.pop("oauth_state", None):
        return redirect("/admin/login?error=oauth")

    client_id     = os.environ.get("GITHUB_CLIENT_ID", "")
    client_secret = os.environ.get("GITHUB_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        return "GitHub OAuth not configured", 500

    # Exchange code for access token
    import requests as _req
    token_resp = _req.post(
        "https://github.com/login/oauth/access_token",
        json={"client_id": client_id, "client_secret": client_secret, "code": code},
        headers={"Accept": "application/json"},
        timeout=10,
    )
    access_token = token_resp.json().get("access_token", "")
    if not access_token:
        return redirect("/admin/login?error=oauth")

    # Fetch GitHub user info
    user_resp = _req.get(
        "https://api.github.com/user",
        headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        timeout=10,
    )
    github_username = user_resp.json().get("login", "")

    # Check against allowed admin username
    allowed = os.environ.get("GITHUB_ADMIN_USERNAME", "")
    if not allowed or github_username.lower() != allowed.lower():
        return redirect("/admin/login?error=forbidden")

    session["admin"] = True
    session.permanent = False
    return redirect("/admin")


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin", None)
    return redirect("/admin/login")


@app.route("/admin")
@_require_admin
def admin_dashboard():
    return _ADMIN_DASH_HTML, 200


_SELFHEAL_CACHE: dict = {"at": 0.0, "rows": []}


def _build_selfheal_prs() -> list:
    """Self-heal fixes awaiting review — the ones nobody was told about.

    🔴 Why this card exists: for four days self_heal wrote real fixes to
    branches and never proposed them, because its test gate had no pytest and
    so could never report green. The DMs that should have flagged it were
    unverifiable by construction. A branch nobody is told about is a fix that
    does not exist, so the dashboard now shows them whether or not a DM landed.

    Carries the full PATCH, not just filenames. The card offers Merge and
    Discard, and a merge button beside a one-line summary is a rubber stamp —
    the diff is what makes it a review. That was the same defect the findings
    card had when it rendered raw function names at the owner.
    """
    import time as _t
    if _t.time() - _SELFHEAL_CACHE["at"] < 120:      # don't hammer GitHub per load
        return _SELFHEAL_CACHE["rows"]
    tok = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "vsanil/stockpulz")
    if not tok:
        return []
    h = {"Authorization": f"token {tok}", "Accept": "application/vnd.github+json"}
    rows = []
    try:
        br = requests.get(f"https://api.github.com/repos/{repo}/branches",
                          headers=h, params={"per_page": 100}, timeout=8)
        if br.status_code != 200:
            return _SELFHEAL_CACHE["rows"]
        for b in br.json() or []:
            name = b.get("name", "")
            if not name.startswith("auto/self-heal-"):
                continue
            try:
                cmp_ = requests.get(
                    f"https://api.github.com/repos/{repo}/compare/main...{name}",
                    headers=h, timeout=8).json()
            except Exception:
                continue
            # ahead_by 0 means it is already in main — merged or superseded.
            if not cmp_.get("ahead_by"):
                continue
            raw_files = cmp_.get("files") or []
            files = [f.get("filename") for f in raw_files][:6]
            # The reviewable payload. Capped so one enormous refactor cannot
            # blow up the page or the 120s cache: 20 files, 4k chars each.
            # A truncated hunk SAYS it was truncated — silently showing a
            # partial diff beside a Merge button would be worse than none.
            diff = []
            for f in raw_files[:20]:
                patch = f.get("patch") or ""
                clipped = len(patch) > 4000
                diff.append({
                    "path": f.get("filename", "?"),
                    "add": f.get("additions", 0),
                    "del": f.get("deletions", 0),
                    "patch": patch[:4000],
                    "clipped": clipped,
                })
            commits = cmp_.get("commits") or []
            when = (commits[-1].get("commit", {}).get("author", {}).get("date")
                    if commits else None)
            rows.append({
                "branch": name,
                "files": ", ".join(files) or "(no files)",
                "ahead": cmp_.get("ahead_by"),
                "behind": cmp_.get("behind_by"),
                "when": when,
                "diff": diff,
                "more_files": max(0, len(raw_files) - 20),
                "url": f"https://github.com/{repo}/compare/main...{name}?expand=1",
            })
    except Exception as exc:
        print(f"[admin] self-heal branches unreadable (non-critical): {exc}")
        return _SELFHEAL_CACHE["rows"]
    rows.sort(key=lambda r: r.get("when") or "")
    _SELFHEAL_CACHE.update({"at": _t.time(), "rows": rows})
    return rows


def _build_audit_findings() -> dict:
    """Arithmetic integrity of every stored position, across real users AND the
    synthetic/arm accounts.

    The synthetic bot's data has only ever been useful as a BUG DETECTOR — this
    turns what used to be "Claude noticed it in a session" into a standing
    worklist the owner can act on and mark off. Findings are derived fresh each
    call; only dispositions persist.
    """
    from config_manager import (get_allowed_users, load_user_trade_log,
                                load_user_paper, load_audit_dispositions,
                                DEFAULT_TEST_CHAT_ID, ARM_CHAT_IDS)
    from position_audit import audit_account, apply_dispositions, summarise
    try:
        accounts = list(dict.fromkeys(
            [*get_allowed_users(), DEFAULT_TEST_CHAT_ID, *ARM_CHAT_IDS.values()]))
        raw = []
        for a in accounts:
            try:
                raw += audit_account(a, load_user_trade_log(a), load_user_paper(a))
            except Exception as exc:      # one bad account never hides the rest
                print(f"[admin] audit failed for {a}: {exc}")
        findings = apply_dispositions(raw, load_audit_dispositions())
        return {"findings": findings, "summary": summarise(findings)}
    except Exception as exc:
        print(f"[admin] audit build failed: {exc}")
        return {"findings": [], "summary": {"total": 0, "live_open": 0, "reopened": 0},
                "error": str(exc)[:120]}


def _build_actionability() -> dict:
    """Could a user have ACTED on our picks at the price we published?

    Deliberately separate from the evaluator, which asks whether picks were
    RIGHT and needs ~1,500 observations. These are descriptive, so a few dozen
    fills already say something — and they separate "the engine chose badly"
    from "the stop was too tight", which a win rate conflates.
    """
    from config_manager import (_load_gist_file, load_user_trade_log,
                                load_user_paper, DEFAULT_TEST_CHAT_ID)
    from actionability import analyse
    try:
        # 🔴 Through pick_ledger, never by file name. This used to read
        # pick_ledger*.json through the storage backend — which on Render is
        # Supabase, holding only the frozen copy from the 2026-08-19 migration,
        # while the evaluator kept writing the Gist. The card was grading
        # three-month-old picks. Read the store the WRITER uses.
        import pick_ledger
        rows = pick_ledger.load_rows()
        log   = load_user_trade_log(DEFAULT_TEST_CHAT_ID)
        paper = load_user_paper(DEFAULT_TEST_CHAT_ID)
        # Closed PAPER trades must be in here too. Real closes always were —
        # they keep opened_date + entry_price — but a sold paper position moves
        # to `history`, and leaving that out meant a pick's reachability record
        # was erased the moment the bot sold it. Reachability is a fact about
        # the pick; it does not stop being true when the trade ends.
        positions = (log.get("open") or []) + (log.get("closed") or []) \
                    + (paper.get("positions") or []) + (paper.get("history") or [])
        # Picks the bot DECLINED because they breached the published window.
        # Without these the metric gets quieter every time the bot correctly
        # obeys the rule — see the note in actionability.entry_slippage.
        # Read the TEST account's state file, matching the positions above.
        skipped = (_load_gist_file(f"synthetic_state_{DEFAULT_TEST_CHAT_ID}.json")
                   or {}).get("skipped") or []
        return analyse(rows, positions, log.get("closed") or [], skipped)
    except Exception as exc:
        print(f"[admin] actionability build failed: {exc}")
        return {"error": str(exc)[:120]}


def _build_tournament() -> dict:
    """The arms' books side by side — Phase 2's read.

    A METRIC, like the synthetic trader's own curve: a standing is something
    you read, not something you rule on, so it never reaches the Engine
    findings card. Never raises; the dashboard must render without it.
    """
    try:
        import sim_portfolio as sp
        from config_manager import ARM_CHAT_IDS
        if not ARM_CHAT_IDS:
            return {"rows": []}
        labels = {cid: name for name, cid in ARM_CHAT_IDS.items()}
        return {"rows": sp.standings(sp.all_books(), labels)}
    except Exception as exc:
        print(f"[admin] tournament build failed: {exc}")
        return {"error": str(exc)[:120]}


def _build_sim_portfolio() -> dict:
    """The synthetic trader's book against its SPY twin — the Phase-1 headline
    of the tournament. A METRIC, so it renders beside actionability and never
    on the Engine findings card: a curve is read, not ruled on. Never raises."""
    try:
        import sim_portfolio as sp
        return sp.summary(sp.load(_TEST_CHAT_ID))
    except Exception as exc:
        print(f"[admin] sim portfolio build failed: {exc}")
        return {"error": str(exc)[:120]}


def _enrich_feedback(entries: list, users: list) -> list:
    """Merge live user stats into feedback entries for admin triage."""
    user_map = {str(u["id"]): u for u in users}
    result = []
    for f in entries:
        u = user_map.get(str(f.get("chat_id", "")), {})
        result.append({
            **f,
            "open_positions": u.get("open_positions", "?"),
            "last_seen":      u.get("last_seen", ""),
            "is_active":      u.get("is_active", False),
        })
    return result


@app.route("/admin/audit/<finding_id>", methods=["POST"])
@_require_admin
def admin_audit_disposition(finding_id):
    """Mark a finding resolved / ignored / open.

    Note what 'resolved' does NOT mean: a LIVE finding marked resolved that is
    still present next load comes back as REOPENED (see position_audit), because
    otherwise resolving would just hide a defect that is still in production.
    """
    from config_manager import set_audit_disposition
    body   = request.get_json(silent=True) or {}
    status = str(body.get("status", "")).strip().lower()
    if status not in ("resolved", "ignored", "open"):
        return jsonify({"error": "status must be resolved|ignored|open"}), 400
    rec = set_audit_disposition(finding_id, status, body.get("note", ""))
    return jsonify({"ok": True, "status": status, "record": rec})


@app.route("/admin/findings/<path:finding_id>", methods=["POST"])
@_require_admin
def admin_finding_disposition(finding_id):
    """Approve / decline / reopen an engine finding.

    `approve` is the consent gate: a finding must have been PROPOSED first
    (status awaiting_approval), so approval always attaches to a concrete
    change and set of files rather than to a title. Approving something that
    was never proposed is refused — otherwise "approved" would mean nothing.
    """
    from config_manager import (get_finding_dispositions, set_finding_disposition,
                                et_today)
    body   = request.get_json(silent=True) or {}
    status = str(body.get("status", "")).strip().lower()
    if status not in ("approved", "wont_fix", "acknowledged", "open"):
        return jsonify({"error": "status must be approved|wont_fix|acknowledged|open"}), 400

    cur = (get_finding_dispositions() or {}).get(finding_id) or {}
    # 🔴 The gate is "does a CONCRETE CHANGE exist", which is what the rule
    # actually says — not "is the status the string awaiting_approval". Those
    # were the same thing while only a human could propose; the daily analysis
    # now attaches a proposed fix to open TECHNICAL BUG findings, and testing
    # the status string would refuse approval for a finding that carries a
    # perfectly concrete plan. Approval still cannot attach to a bare title.
    proposed = bool(cur.get("proposed_change")) or cur.get("status") == "awaiting_approval"
    if status == "approved" and not proposed:
        return jsonify({"error": "nothing proposed for this finding — approval "
                                 "must attach to a concrete change"}), 409

    extra = {}
    if status == "approved":
        extra["approved_on"] = et_today().isoformat()   # ET, per the one-clock rule
    rec = set_finding_disposition(finding_id, status, body.get("note", ""), extra=extra)

    # ── Approval is what BUYS the work ───────────────────────────────────────
    # Recording the decision comes FIRST and is never conditional on the
    # dispatch: a failed dispatch must not lose the owner's ruling. The build
    # is reported separately, and loudly — a silent failure here would leave
    # the owner believing a fix was on its way when nothing had started, which
    # is the exact defect the merge button had.
    build = None
    if status == "approved":
        build = _dispatch_finding_fix(finding_id, rec)
    return jsonify({"ok": True, "status": status, "record": rec, "build": build})


def _dispatch_finding_fix(finding_id: str, rec: dict) -> dict:
    """Ask self-heal to implement an APPROVED finding and open a PR for review.

    🔴 Approval gates the SPEND, deliberately. A headless agent is this app's
    largest discretionary Anthropic line, so no model call happens until a
    human has said the change is worth making. Nothing merges or deploys from
    here either — the agent pushes a branch and opens a PR, which lands on the
    dashboard's self-heal card for a second, explicit decision.
    """
    gh_token = os.environ.get("GITHUB_TOKEN", "")
    if not gh_token:
        return {"ok": False, "error": "GITHUB_TOKEN not configured — approved, "
                                      "but no build was started"}
    try:
        import requests as _rq
        resp = _rq.post(
            f"https://api.github.com/repos/{GITHUB_REPO}/actions/workflows/self_heal.yml/dispatches",
            headers={"Authorization": f"Bearer {gh_token}",
                     "Accept": "application/vnd.github+json"},
            # The change travels WITH the dispatch. self_heal has no storage
            # credentials, and giving the workflow that writes code read access
            # to production storage to fetch four strings is the wrong trade.
            # GitHub caps an input at 1000 chars, so these are truncated rather
            # than silently rejected — the agent re-reads the real finding text
            # in the report anyway.
            json={"ref": "main", "inputs": {
                "finding_id": finding_id[:1000],
                "finding_summary": str(rec.get("proposed_summary") or "")[:1000],
                "finding_change": str(rec.get("proposed_change") or "")[:1000],
                "finding_files": str(rec.get("proposed_files") or "")[:1000],
            }},
            timeout=10)
        if resp.status_code == 204:
            print(f"[finding] build dispatched for {finding_id}")
            return {"ok": True, "dispatched": True}
        print(f"[finding] build dispatch failed: {resp.status_code} {resp.text[:200]}")
        return {"ok": False, "error": f"GitHub refused the build "
                                      f"(HTTP {resp.status_code}) {resp.text[:160]}"}
    except Exception as exc:
        print(f"[finding] build dispatch error: {exc}")
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:160]}


@app.route("/admin/selfheal/<path:branch>/<action>", methods=["POST"])
@_require_admin
def admin_selfheal_action(branch, action):
    """Merge or discard a self-heal branch from the dashboard.

    🔴 MERGING DEPLOYS. main is what Render auto-deploys, so this is a
    production button, not a staging one — the card labels it that way.

    🔴 The branch prefix is enforced SERVER-SIDE. `<path:branch>` accepts
    slashes (branches are `auto/self-heal-*`), which also means it accepts
    `main` — without this guard the endpoint would merge or DELETE any ref in
    the repo. The allowlist is the control; the UI only ever offers self-heal
    branches, but a UI is not a permission check.

    Failures are returned verbatim. GITHUB_TOKEN dispatches workflows today,
    which IMPLIES merge scope but does not prove it — the Supabase RLS key
    passed every read probe while every write was denied. A 403 here must be
    visible, never a silent no-op.
    """
    if action not in ("merge", "discard"):
        return jsonify({"error": "action must be merge|discard"}), 400
    if not branch.startswith("auto/self-heal-"):
        return jsonify({"error": "refusing: only auto/self-heal-* branches "
                                 "may be merged or deleted here"}), 403
    tok = os.environ.get("GITHUB_TOKEN", "")
    if not tok:
        return jsonify({"error": "GITHUB_TOKEN not configured"}), 500
    repo = os.environ.get("GITHUB_REPOSITORY", "vsanil/stockpulz")
    h = {"Authorization": f"token {tok}", "Accept": "application/vnd.github+json"}

    try:
        if action == "merge":
            r = requests.post(f"https://api.github.com/repos/{repo}/merges",
                              headers=h, timeout=15,
                              json={"base": "main", "head": branch,
                                    "commit_message":
                                        f"Merge self-heal fix {branch} (approved on /admin)"})
            if r.status_code in (200, 201):
                sha = (r.json() or {}).get("sha", "")
                _SELFHEAL_CACHE["at"] = 0          # card must not show it as pending
                return jsonify({"ok": True, "merged": True, "sha": sha,
                                "note": "Merged to main. Render auto-deploys in ~2 min; "
                                        "confirm via /health."})
            if r.status_code == 204:
                _SELFHEAL_CACHE["at"] = 0
                return jsonify({"ok": True, "merged": False,
                                "note": "Already in main — nothing to merge."})
            # 409 conflict, 403 permission, 422 bad ref — say which, plainly.
            return jsonify({"error": f"GitHub refused the merge (HTTP {r.status_code})",
                            "detail": (r.text or "")[:300]}), 502

        # discard — record the SHA first so it is restorable
        ref = requests.get(
            f"https://api.github.com/repos/{repo}/git/refs/heads/{branch}",
            headers=h, timeout=10)
        sha = ((ref.json() or {}).get("object") or {}).get("sha", "") if ref.status_code == 200 else ""
        d = requests.delete(
            f"https://api.github.com/repos/{repo}/git/refs/heads/{branch}",
            headers=h, timeout=10)
        if d.status_code in (204, 200):
            _SELFHEAL_CACHE["at"] = 0
            return jsonify({"ok": True, "deleted": True, "sha": sha,
                            "note": f"Branch deleted. Restore with: "
                                    f"git push origin {sha}:refs/heads/{branch}"})
        return jsonify({"error": f"GitHub refused the delete (HTTP {d.status_code})",
                        "detail": (d.text or "")[:300]}), 502
    except Exception as exc:
        return jsonify({"error": f"GitHub unreachable: {exc}"}), 502


from config_manager import DEFAULT_TEST_CHAT_ID as _TEST_CHAT_ID, SIM_PORTFOLIO_FILE as _SIM_FILE

# Every storage file /admin/data touches. Kept as a tuple the guard can
# diff against real reads, so a new builder that reads a new file fails a
# test instead of silently reintroducing a serial round trip.
_ADMIN_PREFETCH = (
    "user_trades.json", "user_paper.json", "user_configs.json", "feedback.json",
    "audit_dispositions.json",
    # (the pick ledger is read through pick_ledger.load_rows, not this funnel)
    "pending_users.json", "engine_findings_state.json", "traffic_hours.json",
    # Derived, never hardcoded — the account id has ONE definition. Carries the
    # bot's recorded entry-window SKIPS, which actionability counts as
    # observations (see actionability.entry_slippage).
    f"synthetic_state_{_TEST_CHAT_ID}.json",
    # The synthetic trader's equity curve + SPY twin (sim_portfolio.py).
    _SIM_FILE,
)


def _prefetch_admin_reads(files=_ADMIN_PREFETCH) -> None:
    """Warm config_manager's 20s read cache for every file /admin/data reads —
    CONCURRENTLY — so the builders below hit memory instead of each paying a
    serial Supabase round trip.

    Why this and not a per-request memo: the memo already exists
    (`_gist_read_cache`, 20s, invalidated by every write path). Duplicate
    reads within one request were never the cost. The cost is that ~10
    DISTINCT files were fetched one after another, ~100 ms each from Render's
    region, on every open after 20 s idle. Measured 2026-09-13: the server was
    warm the whole time (unsandboxed /health 0.12-0.23 s) — the "not warmed
    up" feeling was this endpoint's own serial I/O.

    Must run AFTER mark_feedback_read(): that write invalidates feedback.json,
    and prefetching first would cache the pre-write copy.

    Each fetch is isolated — a failing file must not take the dashboard down,
    and _load_gist_file already swallows its own errors; this guards the pool.
    """
    from concurrent.futures import ThreadPoolExecutor
    from config_manager import _load_gist_file

    def _one(fn):
        try:
            _load_gist_file(fn)
        except Exception as exc:                       # never break /admin
            print(f"[admin] prefetch {fn} failed (non-critical): {exc}")

    with ThreadPoolExecutor(max_workers=len(files)) as ex:
        list(ex.map(_one, files))


@app.route("/admin/data")
@_require_admin
def admin_data():
    """Return JSON payload for the dashboard."""
    from config_manager import (
        get_allowed_users, get_user_config, load_picks,
        load_user_trade_log, load_feedback, get_config,
        count_unread_feedback, mark_feedback_read,
    )
    # Viewing the admin panel counts as reading — clear unread flag
    try:
        mark_feedback_read()
    except Exception:
        pass

    _prefetch_admin_reads()      # warm the read cache concurrently; see docstring
    cfg     = get_config()
    owner   = os.environ.get("TELEGRAM_CHAT_ID", "")
    audit   = _build_audit_findings()
    action  = _build_actionability()
    book    = _build_sim_portfolio()
    tourney = _build_tournament()
    now_utc = _dt.now(_tz.utc)
    users   = []
    total_open   = 0
    active_today = 0

    for uid in get_allowed_users():
        try:
            ucfg = get_user_config(uid)
            log  = load_user_trade_log(uid)
            open_pos  = len(log.get("open", []))
            total_open += open_pos
            last_seen  = ucfg.get("last_seen", "")
            is_active  = False
            if last_seen:
                try:
                    delta = (now_utc - _dt.fromisoformat(last_seen)).total_seconds()
                    is_active = delta < 86400
                except Exception:
                    pass
            if is_active:
                active_today += 1
            users.append({
                "id":            uid,
                "first_name":    ucfg.get("first_name", ""),
                "username":      ucfg.get("username", ""),
                "last_seen":     last_seen,
                "paused":        bool(ucfg.get("paused")),
                "open_positions": open_pos,
                "is_admin":      uid == owner,
                "is_active":     is_active,
            })
        except Exception as exc:
            print(f"[admin/data] user {uid} failed: {exc}")

    picks_raw = load_picks() or {}
    stocks = picks_raw.get("stocks",      {})
    crypto = picks_raw.get("crypto",      {})
    etfs   = picks_raw.get("etfs",        {})
    comms  = picks_raw.get("commodities", {})
    st      = stocks.get("short_term", [])
    lt      = stocks.get("long_term",  [])
    cst     = crypto.get("short_term", [])
    clt     = crypto.get("long_term",  [])
    est     = etfs.get("short_term",   [])
    elt     = etfs.get("long_term",    [])
    comm_st = comms.get("short_term",  [])
    comm_lt = comms.get("long_term",   [])
    # Same strike gate as the bot message — bot and mini-app must never disagree
    # about what is shippable. formatters.is_citable_option is the one definition.
    opts    = [o for o in (picks_raw.get("options_plays") or [])
               if formatters.is_citable_option(o)]
    total_picks = len(st) + len(lt) + len(cst) + len(clt) + len(est) + len(elt) + len(comm_st) + len(comm_lt)

    cron_keys = [
        "prescreener", "premarket", "morning", "confirmation",
        "close_check", "eod_summary", "weekly", "week_ahead", "price_alerts",
    ]
    cron = {k: cfg.get(f"cron_last_{k}", "") for k in cron_keys}

    # Pending users awaiting approval
    from config_manager import get_pending_users
    pending_raw = get_pending_users()
    pending = [
        {"chat_id": cid, **info}
        for cid, info in pending_raw.items()
    ]

        # Engine findings awaiting a decision. Per-call try/except so an unreadable
    # store can never take the dashboard down — same rule as the audit card.
    try:
        from config_manager import get_finding_dispositions
        _disp = get_finding_dispositions() or {}
        # "open" is DELIBERATE. These ARE the worklist — the items needing a
        # decision — and omitting them meant the owner was told to "acknowledge
        # them on /admin" while the card could not render them at all. They do
        # have a record (written by _apply_state) whose status is "open".
        # A control that cannot show the thing it decides is the same failure
        # as a card that renders nothing. Decided items stay hidden: that is
        # the cry-wolf rule, unchanged.
        _pending = ("open", "awaiting_approval", "approved", "resolved_UNAPPROVED")
        _findings = [dict(v, id=k) for k, v in sorted(_disp.items())
                     if v.get("status") in _pending]
        # Decided items are NOT listed (that is the cry-wolf failure) but the
        # count is, so an empty card reads as "nothing waiting" rather than
        # "this feature is broken".
        _decided = sum(1 for v in _disp.values()
                       if v.get("status") not in _pending)
    except Exception as _f_exc:
        print(f"[admin] findings unreadable (non-critical): {_f_exc}")
        _findings, _decided = [], 0

    # Per-call try/except: an unreachable GitHub must never take the dashboard
    # down — same rule as the audit card.
    try:
        _prs = _build_selfheal_prs()
    except Exception as _p_exc:
        print(f"[admin] self-heal card unavailable (non-critical): {_p_exc}")
        _prs = []

    return jsonify({
        "selfheal": _prs,
        "findings": _findings,
        "findings_decided": _decided,
        "stats": {
            "total_users":      len(users),
            "active_today":     active_today,
            "total_picks":      total_picks,
            "open_positions":   total_open,
            "unread_feedback":  count_unread_feedback(),
            "pending_count":    len(pending),
        },
        "users":   users,
        "pending": pending,
        "picks": {
            "stocks_st":      st,      "stocks_lt": lt,
            "crypto_st":      cst,     "crypto_lt": clt,
            "etfs_st":        est,     "etfs_lt":   elt,
            "commodities_st": comm_st, "commodities_lt": comm_lt,
            "options_plays":  opts,
        },
        "feedback":         _enrich_feedback(load_feedback()[:20], users),
        "audit":            audit,
        "actionability":    action,
        "sim_portfolio":    book,
        "tournament":       tourney,
        "traffic":          _build_traffic(),
        "cron":             cron,
        "last_morning_run": cfg.get("last_morning_run", ""),
    })


# ── Admin action routes ───────────────────────────────────────────────────────

@app.route("/admin/user/<chat_id>")
@_require_admin
def admin_user_detail(chat_id):
    """Full user snapshot for the detail drawer."""
    from config_manager import (
        get_user_config, load_user_trade_log, get_user_logs,
        load_feedback, get_allowed_users, get_banned_users,
    )
    ucfg  = get_user_config(chat_id)
    log   = load_user_trade_log(chat_id)
    owner = os.environ.get("TELEGRAM_CHAT_ID", "")

    # 🔴 This imported `PriceAlertManager`, a class that has never existed, and
    # swallowed the ImportError — so the drawer showed "No active alerts" for
    # every user, always (found 2026-11-15). The drawer reads `price`; the store
    # calls it `target`.
    alerts = []
    try:
        from price_alert_manager import _load_alerts
        alerts = [{**a, "price": a.get("target")}
                  for a in (_load_alerts().get(str(chat_id)) or []) if isinstance(a, dict)]
    except Exception as exc:
        print(f"[admin] alerts for {chat_id} unavailable: {exc}")

    all_fb   = load_feedback()
    user_fb  = [f for f in all_fb if str(f.get("chat_id", "")) == str(chat_id)]
    user_logs = get_user_logs(chat_id, limit=100)

    return jsonify({
        "chat_id":    chat_id,
        "first_name": ucfg.get("first_name", ""),
        "username":   ucfg.get("username", ""),
        "last_seen":  ucfg.get("last_seen", ""),
        "is_admin":   chat_id == owner,
        "is_banned":  chat_id in get_banned_users(),
        "is_allowed": chat_id in get_allowed_users(),
        "config": {
            "risk_profile":  ucfg.get("risk_profile", "moderate"),
            "budget":        ucfg.get("budget", 0),
            "paused":        bool(ucfg.get("paused")),
            "notifications": ucfg.get("notifications", {}),
            "goal_pct":      ucfg.get("goal_pct", 0),
            "referral_code": ucfg.get("referral_code", ""),
        },
        "open_positions":        log.get("open", []),
        "closed_positions_count": len(log.get("closed", [])),
        "alerts":    alerts,
        "watchlist": _load_watchlist(chat_id),   # unified store (trade_log ∪ config)
        "feedback":  user_fb[:10],
        "logs":      user_logs,
    })


@app.route("/admin/user/<chat_id>/approve", methods=["POST"])
@_require_admin
def admin_approve_user(chat_id):
    from config_manager import add_allowed_user, remove_pending_user
    add_allowed_user(chat_id)
    remove_pending_user(chat_id)
    send_message(
        "✅ <b>Access approved!</b>\n\nWelcome to StockPulz. Send /start to begin.",
        chat_id=chat_id,
    )
    return jsonify({"ok": True})


@app.route("/admin/user/<chat_id>/reject", methods=["POST"])
@_require_admin
def admin_reject_user(chat_id):
    from config_manager import remove_pending_user
    remove_pending_user(chat_id)
    send_message(
        "Sorry, your access request was not approved at this time.",
        chat_id=chat_id,
    )
    return jsonify({"ok": True})


@app.route("/admin/user/<chat_id>/ban", methods=["POST"])
@_require_admin
def admin_ban_user(chat_id):
    from config_manager import ban_user
    try:
        ban_user(chat_id)
        return jsonify({"ok": True})
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/admin/user/<chat_id>/unban", methods=["POST"])
@_require_admin
def admin_unban_user(chat_id):
    from config_manager import unban_user, add_allowed_user
    unban_user(chat_id)
    add_allowed_user(chat_id)
    return jsonify({"ok": True})


@app.route("/admin/user/<chat_id>/message", methods=["POST"])
@_require_admin
def admin_message_user(chat_id):
    text = (request.json or {}).get("text", "").strip()
    if not text:
        return jsonify({"ok": False, "error": "No message text"}), 400
    send_message(f"📣 <b>Message from admin:</b>\n\n{text}", chat_id=chat_id)
    return jsonify({"ok": True})


@app.route("/admin/broadcast", methods=["POST"])
@_require_admin
def admin_broadcast():
    from config_manager import get_allowed_users
    text = (request.json or {}).get("text", "").strip()
    if not text:
        return jsonify({"ok": False, "error": "No message text"}), 400
    sent, failed = 0, 0
    for uid in get_allowed_users():
        try:
            send_message(f"📣 <b>Announcement:</b>\n\n{text}", chat_id=uid)
            sent += 1
        except Exception:
            failed += 1
    return jsonify({"ok": True, "sent": sent, "failed": failed})


@app.route("/admin/run_agent", methods=["POST"])
@_require_admin
def admin_run_agent():
    """Trigger any agent run mode on demand from the admin dashboard.

    🔴 RELAYS to GH Actions — it used to run `agent.py` in a THREAD on Render.
    That is the same OOM class as the generic /trigger/<mode> route: importing
    agent.py costs ~121 MB before any work, on a box already holding gunicorn's
    pandas. Worse than the cron path, because this one fires whenever the owner
    clicks a button on the dashboard, so an OOM here looks like "the dashboard
    killed the service" with no cron entry to correlate against.
    """
    body = request.get_json(silent=True) or {}
    mode = str(body.get("mode", "morning")).strip()
    mock = bool(body.get("mock", False))
    valid = {"morning","confirmation","close_check","eod_summary","prescreener",
             "premarket","digest","weekly","week_ahead","price_alerts",
             "vix_check","news_check","macro_alert","midday_check","watchdog"}
    if mode not in valid:
        return jsonify({"error": f"unknown mode: {mode}"}), 400
    return _relay_to_github(mode, tag=f"admin_run_agent/{mode}", mock=mock)


@app.route("/admin/fix_ticker", methods=["POST"])
@_require_admin
def admin_fix_ticker():
    """Rename a ticker across all users' open + closed trade logs.
    Body: {"from": "AVERY", "to": "AVY"}
    One-time migration tool — idempotent if run again."""
    from config_manager import get_allowed_users, load_user_trade_log
    body    = request.get_json(silent=True) or {}
    old_t   = str(body.get("from", "")).upper().strip()
    new_t   = str(body.get("to",   "")).upper().strip()
    if not old_t or not new_t:
        return jsonify({"error": "both 'from' and 'to' are required"}), 400

    # Include owner (TELEGRAM_CHAT_ID) who may not be in allowed_users list
    owner    = os.environ.get("TELEGRAM_CHAT_ID", "")
    all_uids = list({*get_allowed_users(), *([ owner] if owner else [])})

    from config_manager import mutate_user_trade_log, NO_WRITE

    def _rename(log):
        log = log or {"open": [], "closed": [], "watchlist": []}
        changed = 0
        for trade in log.get("open", []) + log.get("closed", []):
            if trade.get("ticker") == old_t:
                trade["ticker"] = new_t
                changed += 1
        if not changed:
            return NO_WRITE, 0
        return log, changed

    total = 0
    for uid in all_uids:
        total += mutate_user_trade_log(uid, _rename)

    return jsonify({"ok": True, "renamed": total, "from": old_t, "to": new_t})


# Only `tab:<name>` and `sheet:<name>` keys are recorded — see miniapp_usage.
_USAGE_KEY_RE = re.compile(r"^(tab|sheet):[a-z0-9_-]{1,30}$")

# ── Mini App routes ───────────────────────────────────────────────────────────

_MINIAPP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "miniapp")


@app.route("/miniapp")
def miniapp_index():
    """Serve the Telegram Mini App HTML."""
    return send_from_directory(_MINIAPP_DIR, "index.html")


@app.route("/miniapp/manifest.json")
def miniapp_manifest():
    """Serve the PWA web app manifest."""
    return send_from_directory(_MINIAPP_DIR, "manifest.json",
                               mimetype="application/manifest+json")


def _verify_init_data(init_data: str, bot_token: str) -> str | None:
    """
    Cryptographically verify Telegram WebApp initData and return the signed
    user id, or None if the signature is missing/invalid.

    Per Telegram's spec: secret = HMAC_SHA256("WebAppData", bot_token);
    expected = HMAC_SHA256(secret, data_check_string) where data_check_string is
    the URL-decoded "key=value" pairs (minus `hash`) sorted and joined by "\n".
    This is what makes the chat_id trustworthy — without it, a client can claim
    to be any user.
    """
    if not init_data or not bot_token:
        return None
    try:
        from urllib.parse import parse_qsl
        import json as _json
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        recv_hash = pairs.pop("hash", "")
        if not recv_hash:
            return None
        data_check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
        secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
        calc   = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, recv_hash):
            return None
        user = _json.loads(pairs.get("user", "{}"))
        uid  = str(user.get("id", "")).strip()
        return uid or None
    except Exception as exc:
        print(f"[miniapp_auth] init_data verify error: {exc}")
        return None


def _miniapp_auth() -> str | None:
    """
    Return the authenticated chat_id, or None.

    Security: in production (TELEGRAM_BOT_TOKEN set), identity comes ONLY from a
    cryptographically verified Telegram initData signature — never a client-
    supplied chat_id param (which was forgeable → cross-user account takeover).
    The chat_id param is honored only in local dev / tests where no bot token is
    configured.
    """
    if request.method == "POST":
        body      = request.get_json(silent=True) or {}
        chat_id   = str(body.get("chat_id", "") or request.args.get("chat_id", "")).strip()
        init_data = body.get("init_data", "") or request.args.get("init_data", "")
    else:
        chat_id   = str(request.args.get("chat_id", "")).strip()
        init_data = request.args.get("init_data", "")

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    # Emergency valve: set MINIAPP_AUTH_DISABLED=1 on Render to instantly fall
    # back to param-based auth WITHOUT a redeploy, if HMAC verification ever
    # wrongly locks out real users. Leave UNSET in normal operation — it disables
    # the cross-user-takeover protection.
    if bot_token and not os.environ.get("MINIAPP_AUTH_DISABLED"):
        # Production: require a valid signature; trust ONLY the verified id.
        verified = _verify_init_data(init_data, bot_token)
        if not verified:
            print("[miniapp_auth] rejected — missing/invalid initData signature")
            return None
        chat_id = verified
    # else: local dev / tests (no bot token) — fall back to the chat_id param.

    if not chat_id or chat_id == "0":
        return None

    allowed = get_allowed_users()
    owner   = os.environ.get("TELEGRAM_CHAT_ID", "")
    if chat_id not in allowed and chat_id != owner:
        print(f"[miniapp_auth] {chat_id} not in allowed list {allowed}")
        return None
    return chat_id


_picks_mem_cache = {"data": None, "ts": 0}
_PICKS_CACHE_TTL = 300  # 5 minutes — picks only change once per day
_bot_username_cache = os.environ.get("TELEGRAM_BOT_USERNAME", "")  # set in Render env to skip API call

@app.route("/api/miniapp/picks")
def miniapp_picks():
    """Return today's picks for the Mini App."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    try:
        import time as _time
        import pytz
        from datetime import datetime as _dt
        from config_manager import load_picks, get_user_config

        # Serve from in-process memory cache if fresh (avoids Gist/Supabase round-trip)
        now_mono = _time.monotonic()
        if _picks_mem_cache["data"] is not None and (now_mono - _picks_mem_cache["ts"]) < _PICKS_CACHE_TTL:
            picks = {k: v for k, v in _picks_mem_cache["data"].items() if k != "_meta"}
        else:
            picks = load_picks() or {}
            _picks_mem_cache["data"] = picks
            _picks_mem_cache["ts"]   = now_mono

        ucfg  = get_user_config(chat_id)

        # Filter assets based on user preference — same resolver the broadcast
        # uses, so the app and the morning message always agree.
        from config_manager import shows_crypto as _sc, shows_etfs as _se
        if not _sc(ucfg):
            picks.pop("crypto", None)
        if not _se(ucfg):
            picks.pop("etfs", None)
        if ucfg.get("assets") == "crypto":
            picks.pop("stocks", None)

        # Attach meta so the frontend can distinguish weekends/no-picks from errors
        now_et     = _dt.now(pytz.timezone("US/Eastern"))
        is_weekend = now_et.weekday() >= 5
        has_picks  = any(picks.get(k) for k in ("stocks", "crypto", "etfs"))

        # Determine picks date from nested entry timestamps (used for stale banner)
        picks_date = None
        try:
            for section_key in ("stocks", "crypto", "etfs"):
                section = picks.get(section_key, {})
                for tf in ("short_term", "long_term"):
                    for p in (section.get(tf) or []):
                        ts = p.get("generated_at") or p.get("date") or p.get("created_at")
                        if ts and (picks_date is None or ts > picks_date):
                            picks_date = ts[:10]  # keep YYYY-MM-DD only
        except Exception:
            pass

        # Include bought tickers so the frontend can restore boughtSet across sessions
        try:
            from config_manager import load_user_trade_log
            _log = load_user_trade_log(chat_id)
            bought_tickers = [t["ticker"] for t in _log.get("open", []) if t.get("ticker")]
        except Exception:
            bought_tickers = []

        picks["_meta"] = {
            "weekend":        is_weekend,
            "has_picks":      has_picks,
            "day":            now_et.strftime("%A"),
            "picks_date":     picks_date,       # ISO date string or None
            "today":          now_et.strftime("%Y-%m-%d"),
            "bought_tickers": bought_tickers,   # open positions — restores boughtSet on reload
            # Canonical crypto set, served so the frontend isCryptoTicker() stays
            # in sync with price_checker.CRYPTO_SYMBOLS without a hand-copied list.
            "crypto_symbols": sorted(_CHART_CRYPTO),
        }

        return jsonify(picks)

    except Exception as exc:
        import traceback
        print(f"[miniapp_picks] ERROR: {exc}")
        traceback.print_exc()
        return jsonify({"error": "server_error", "detail": str(exc), "_meta": {"weekend": False, "has_picks": False}}), 500


@app.route("/api/miniapp/picks/history")
def miniapp_picks_history():
    """Return this week's past picks keyed by date, excluding today."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403
    try:
        from datetime import date
        from config_manager import load_weekly_picks
        weekly = load_weekly_picks()
        today  = date.today().isoformat()
        # Exclude today (served by /api/miniapp/picks) and return sorted newest-first
        history = {k: v for k, v in weekly.items() if k != today}
        sorted_history = dict(sorted(history.items(), reverse=True))
        return jsonify({"history": sorted_history})
    except Exception as exc:
        import traceback
        traceback.print_exc()
        return jsonify({"error": "server_error", "detail": str(exc)}), 500


@app.route("/api/miniapp/positions")
def miniapp_positions():
    """Return open positions with live P&L for the Mini App.

    Prices are fetched in a single batch call (one HTTP round-trip to Alpaca
    regardless of position count) instead of a sequential per-ticker loop.
    Response shape is identical to the previous implementation.
    """
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    from config_manager import load_user_trade_log
    from datetime import date as _date
    from market_data import get_live_prices as _prices_batch

    log      = load_user_trade_log(chat_id)
    open_pos = log.get("open", [])

    # One batch call for all tickers — O(1) network round-trips regardless of count.
    # Fail-safe: a price-fetch error must not 500 the whole portfolio tab — render
    # the positions (structure) and let live prices overlay separately.
    all_syms = [t["ticker"] for t in open_pos]
    try:
        live = _prices_batch(all_syms) if all_syms else {}
    except Exception as exc:
        print(f"[webhook] /positions live price fetch failed (non-critical): {exc}")
        live = {}

    result = []
    today  = _date.today()
    for t in open_pos:
        sym   = t["ticker"]
        entry = t.get("entry_price")
        cur   = live.get(sym)
        pnl   = None
        if entry and cur:
            pnl = round((cur - float(entry)) / float(entry) * 100, 2)
        days = None
        try:
            days = (today - _date.fromisoformat(t.get("opened_date", ""))).days
        except Exception:
            pass
        shares  = t.get("shares")
        pnl_usd = None
        if pnl is not None and entry and shares:
            pnl_usd = round(float(shares) * float(entry) * pnl / 100, 2)
        result.append({
            "ticker":        sym,
            "symbol":        sym,
            "asset_type":    t.get("asset_type", "stock"),
            "timeframe":     t.get("timeframe"),
            "entry_price":   entry,
            "current_price": round(cur, 4) if cur else None,
            "target_price":  t.get("target_price"),
            "stop_loss":     t.get("stop_loss"),
            "pnl_pct":       pnl,
            "pnl_usd":       pnl_usd,
            "shares":        float(shares) if shares is not None else None,
            "days_held":     days,
            "notes":         t.get("notes") or "",
        })

    return jsonify({"positions": result})


@app.route("/api/miniapp/seed_backtest", methods=["POST"])
def miniapp_seed_backtest():
    """
    Admin endpoint: run the backtest and seed simulated trades for a user.
    Runs in a background thread — returns immediately.
    POST body: {"chat_id": "optional — defaults to caller", "days_back": 60}
    """
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    # IDOR fix: always seed the AUTHENTICATED user — never a client-supplied
    # chat_id, which let any caller pollute another user's performance history.
    body      = request.get_json(silent=True) or {}
    target_id = str(chat_id)
    days_back = int(body.get("days_back", 60))

    def _run():
        try:
            from backtester import generate_dated_trades
            from config_manager import save_backtest_trades
            trades = generate_dated_trades(days_back=days_back, picks_per_period=3)
            if trades:
                save_backtest_trades(target_id, trades)
                print(f"[webhook] Seeded {len(trades)} backtest trades for {target_id}.")
            else:
                print(f"[webhook] Backtest generated no trades for {target_id}.")
        except Exception as exc:
            print(f"[webhook] seed_backtest error: {exc}")

    import threading
    threading.Thread(target=_run, daemon=True).start()
    return jsonify({"ok": True, "message": f"Backtest seeding started for {target_id} ({days_back}d). Check Performance tab in ~2 minutes."})


@app.route("/api/miniapp/log_bought", methods=["POST"])
def miniapp_log_bought():
    """Log that the user bought a pick (same as /bought command)."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    body       = request.get_json(silent=True) or {}
    ticker     = str(body.get("ticker", "")).upper().strip()
    if not ticker:
        return jsonify({"error": "missing ticker"}), 400

    from market_data import validate_ticker
    if not validate_ticker(ticker):
        return jsonify({"error": f"'{ticker}' is not a recognised ticker — check the symbol and try again"}), 400

    entry_override     = body.get("entry_price")
    stop_override      = body.get("stop_loss")
    target_override    = body.get("target_price")
    shares_override    = body.get("shares")
    timeframe_override = body.get("timeframe")  # 'short_term' | 'long_term' | None
    asset_type_override = body.get("asset_type")  # 'stock'|'crypto'|'etf'|'commodity'

    from trade_logger import add_holding
    from config_manager import load_picks
    picks = load_picks() or {}
    trade, existed = add_holding(ticker, chat_id, picks=picks,
                                 entry_override=entry_override,
                                 stop_override=stop_override,
                                 target_override=target_override,
                                 shares_override=shares_override,
                                 timeframe_override=timeframe_override,
                                 asset_type_override=asset_type_override)

    # Auto-create a stop-loss alert if a stop is set on the new position
    if not existed:
        stop_for_alert = trade.get("stop_loss")
        if stop_for_alert:
            try:
                from price_alert_manager import add_alert
                add_alert(str(chat_id), ticker, float(stop_for_alert), direction="below", auto=True)
            except ValueError:
                pass  # alert already exists — skip silently
            except Exception as exc:
                print(f"[webhook] auto-stop alert failed (non-critical): {exc}")

    return jsonify({"ok": True, "existed": existed, "trade": trade})


@app.route("/api/miniapp/unlog_bought", methods=["POST"])
def miniapp_unlog_bought():
    """Remove a ticker from the user's bought list / open positions."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    body   = request.get_json(silent=True) or {}
    ticker = str(body.get("ticker", "")).upper().strip()
    if not ticker:
        return jsonify({"error": "missing ticker"}), 400

    from trade_logger import remove_holding
    removed = remove_holding(ticker, chat_id)
    return jsonify({"ok": True, "removed": removed})


@app.route("/api/miniapp/settings")
def miniapp_settings():
    """Return the user's settings for the Mini App."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    from config_manager import get_user_config
    ucfg = get_user_config(chat_id)
    # Notification preference defaults (all on except auto_stop_alerts)
    _notif_defaults = {
        "notif_target_hit":       True,
        "notif_target_approach":  True,
        "notif_watchlist_move":   True,
        "notif_weekly_recap":     True,
        "notif_morning_picks":    True,
        "auto_stop_alerts":       False,
    }
    notif_prefs = {k: ucfg.get(k, v) for k, v in _notif_defaults.items()}
    return jsonify({"settings": {
        "risk_profile":    ucfg.get("risk_profile", "moderate"),
        "assets":          ucfg.get("assets", "both"),
        "stock_budget":    ucfg.get("stock_budget"),
        "crypto_budget":   ucfg.get("crypto_budget"),
        "paused":          ucfg.get("paused", False),
        "stop_loss_pct":   ucfg.get("stop_loss_pct"),
        "target_gain_pct": ucfg.get("target_gain_pct"),
        "watchlist":       _load_watchlist(chat_id),   # unified store (trade_log ∪ config)
        "excluded_sectors": ucfg.get("excluded_sectors", []),
        "onboarded":       ucfg.get("onboarded", False),
        **notif_prefs,
    }})


@app.route("/api/miniapp/settings/update", methods=["POST"])
def miniapp_settings_update():
    """Update a single user config key from the Mini App settings panel."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403
    from config_manager import update_user_config
    body  = request.get_json(silent=True) or {}
    key   = (body.get("key") or "").strip()
    value = body.get("value")
    # Allowlist of keys the Mini App is allowed to set. Superset of the bulk
    # /update_settings endpoint so a single setting is reachable from either
    # path (the two used to diverge — e.g. `assets` was rejected here).
    _allowed = {
        "notif_target_hit", "notif_target_approach", "notif_watchlist_move",
        "notif_weekly_recap", "notif_morning_picks", "auto_stop_alerts",
        "risk_profile", "stock_budget", "crypto_budget",
        "stop_loss_pct", "target_gain_pct",
        "quiet_hours_enabled", "quiet_from", "quiet_to",
        "display_name",
        "assets", "show_crypto", "show_etfs", "min_conviction", "pick_mode",
    }
    if not key or key not in _allowed:
        return jsonify({"error": f"key '{key}' not allowed"}), 400
    if key == "assets" and value not in ("stocks", "crypto", "both"):
        return jsonify({"error": "assets must be stocks|crypto|both"}), 400
    if key in ("show_crypto", "show_etfs"):
        value = bool(value)
    update_user_config(chat_id, key, value)
    return jsonify({"ok": True, "key": key, "value": value})


# Canonical crypto set — single source of truth (was a local hardcoded list).
from price_checker import CRYPTO_SYMBOLS as _CHART_CRYPTO


@app.route("/api/miniapp/chart/<ticker>")
def miniapp_chart(ticker):
    """Return daily OHLCV data for the Mini App chart overlay. period: 5d|1mo|3mo|1y"""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    ticker     = ticker.upper()
    asset_type = request.args.get("asset_type", "")
    period     = request.args.get("period", "3mo")
    days_map   = {"5d": 7, "1mo": 35, "3mo": 92, "1y": 370}
    days       = days_map.get(period, 92)
    is_crypto  = asset_type == "crypto" or ticker in _CHART_CRYPTO

    try:
        from market_data import get_ohlcv
        data = get_ohlcv(ticker, days=days)

        # No data — try resolving company name (e.g. "AMAZON" → "AMZN")
        if not data and not is_crypto:
            try:
                from cmd_helpers import _resolve_ticker_candidates
                candidates = _resolve_ticker_candidates(ticker)
                if candidates:
                    resolved = candidates[0]["ticker"].upper()
                    if resolved != ticker:
                        data   = get_ohlcv(resolved)
                        ticker = resolved
            except Exception:
                pass

        if not data:
            return jsonify({"error": "no data", "ticker": ticker}), 404

        # Fetch live intraday price separately so the chart footer shows today's
        # real price, not yesterday's close (daily bars lag by one session).
        live_price = None
        try:
            from market_data import get_live_price as _glp
            live_price = _glp(ticker)
        except Exception:
            pass

        return jsonify({"ticker": ticker, "data": data, "live_price": live_price})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


_RATE_BUCKETS: dict[tuple, list] = {}
_RATE_LOCK = threading.Lock()


def _rate_limited(chat_id: str, bucket: str, max_calls: int, window_sec: int) -> bool:
    """
    Per-user sliding-window limiter. Returns True if this call is OVER the limit
    and should be blocked. In-process state is authoritative because Render runs
    a single gunicorn worker (--workers 1). Guards cost-bearing LLM endpoints so
    a public user can't drain the Anthropic key by scripting requests.
    """
    now = time.time()
    key = (str(chat_id), bucket)
    with _RATE_LOCK:
        hits = _RATE_BUCKETS.setdefault(key, [])
        cutoff = now - window_sec
        hits[:] = [t for t in hits if t > cutoff]
        if len(hits) >= max_calls:
            return True
        hits.append(now)
        return False


@app.route("/api/miniapp/define")
def miniapp_define():
    """Plain-English definition of a financial term via Haiku."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    # 20 definitions/minute is generous for a human, blocks scripted key-drain.
    if _rate_limited(chat_id, "define", max_calls=20, window_sec=60):
        return jsonify({"error": "rate_limited",
                        "message": "Too many requests — give it a minute."}), 429

    term = request.args.get("term", "").strip()
    if not term or len(term) > 80:
        return jsonify({"error": "invalid term"}), 400

    try:
        import anthropic as _ant
        client = _ant.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"],
                                timeout=30.0, max_retries=2)
        resp   = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=200,
            system=(
                "You are a friendly financial educator. Explain the term in 2-3 short "
                "sentences of plain English — zero jargon, zero disclaimers. "
                "First sentence = one-line definition. "
                "Second sentence = why it matters for trading. "
                "Third sentence (optional) = a simple real-world example with numbers. "
                "End with one short line starting 'StockPulz uses this to:'"
            ),
            messages=[{"role": "user", "content": f"Explain this financial term: {term}"}],
        )
        return jsonify({"term": term, "explanation": resp.content[0].text.strip()})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/miniapp/close_position", methods=["POST"])
def miniapp_close_position():
    """Close (sell) an open position from the Mini App, recording P&L."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    body   = request.get_json(silent=True) or {}
    ticker = str(body.get("ticker", "")).upper().strip()
    price  = body.get("price")
    if not ticker:
        return jsonify({"error": "missing ticker"}), 400

    exit_price = float(price) if price else None

    from trade_logger import close_trade
    result = close_trade(ticker, chat_id, exit_price=exit_price)
    if result is None:
        return jsonify({"ok": False, "error": "position not found"}), 404
    return jsonify({"ok": True, "trade": result})


@app.route("/api/miniapp/remove_position", methods=["POST"])
def miniapp_remove_position():
    """Remove a position without recording a trade (for test entries, mistakes, etc.)."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403
    body   = request.get_json(silent=True) or {}
    ticker = str(body.get("ticker", "")).upper().strip()
    if not ticker:
        return jsonify({"error": "missing ticker"}), 400
    from trade_logger import remove_holding
    ok = remove_holding(ticker, chat_id)
    return jsonify({"ok": ok})


@app.route("/api/miniapp/toggle_paused", methods=["POST"])
def miniapp_toggle_paused():
    """Toggle the user's paused state from the Mini App."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    from config_manager import get_user_config, save_user_config
    body   = request.get_json(silent=True) or {}
    paused = bool(body.get("paused", False))
    ucfg   = get_user_config(chat_id)
    ucfg["paused"] = paused
    save_user_config(chat_id, ucfg)
    return jsonify({"ok": True, "paused": paused})


@app.route("/api/miniapp/usage", methods=["POST"])
def miniapp_usage():
    """Record which tabs/sheets were actually opened.

    Why this exists: the mini-app has 5 tabs and ~20 overlays, and there is no
    way to know which are used. Deleting features on taste is how you remove the
    one thing somebody relied on — same discipline as the pick evaluator, which
    refuses to tune without evidence. This is the evidence.

    Design constraints (all deliberate):
      - The client BATCHES into localStorage and flushes once per app open, so
        this is ~1 write per session, not one per tap. Gist writes are rate
        limited and that limit has cost this project data before.
      - Counts are aggregate per month, never per-event and never timestamped —
        enough to answer "is this touched?", not enough to reconstruct a user's
        session.
      - Failure is silent on both sides: telemetry must never degrade the app.
    """
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403
    if _rate_limited(chat_id, "usage", 12, 60):
        return jsonify({"ok": True}), 200          # drop quietly, never surface

    counts = (request.get_json(silent=True) or {}).get("counts") or {}
    if not isinstance(counts, dict) or not counts:
        return jsonify({"ok": True})

    # Allowlist the keys we record — a client can't invent unbounded keys and
    # grow the file without limit.
    clean = {}
    for k, v in list(counts.items())[:60]:
        k = str(k)[:40]
        if not _USAGE_KEY_RE.match(k):
            continue
        try:
            n = int(v)
        except (TypeError, ValueError):
            continue
        if 0 < n <= 500:
            clean[k] = n
    if not clean:
        return jsonify({"ok": True})

    month = et_today().strftime("%Y-%m")

    def _mut(data):
        data = data or {}
        bucket = data.setdefault(month, {})
        for k, n in clean.items():
            bucket[k] = bucket.get(k, 0) + n
        return data, None

    try:
        from config_manager import mutate_gist_file
        mutate_gist_file("usage_counts.json", _mut, default={})
    except Exception as exc:
        print(f"[webhook] usage record failed (non-critical): {exc}")
    return jsonify({"ok": True})


@app.route("/api/miniapp/feedback", methods=["POST"])
def miniapp_feedback():
    """Submit feedback from the Mini App."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    body = request.get_json(silent=True) or {}
    text = (body.get("text") or "").strip()
    if not text:
        return jsonify({"error": "empty feedback"}), 400

    platform = (body.get("platform") or "").strip()[:32]   # e.g. "ios", "android", "tdesktop"
    page     = (body.get("page")     or "").strip()[:64]   # mini app tab active at send time

    from config_manager import add_feedback
    # Fetch user profile for context
    username, first_name = "", ""
    try:
        import requests as _req
        r = _req.get(
            f"{os.environ.get('TELEGRAM_API_BASE', 'https://api.telegram.org')}/bot{os.environ.get('TELEGRAM_BOT_TOKEN', '')}/getChat",
            params={"chat_id": chat_id}, timeout=5,
        )
        result     = r.json().get("result", {})
        first_name = result.get("first_name", "")
        username   = result.get("username", "")
    except Exception:
        pass

    add_feedback(chat_id, text, username=username, first_name=first_name,
                 platform=platform, page=page)
    # Feedback is stored and surfaced in the admin mini app inbox — no Telegram alert sent.

    return jsonify({"ok": True})


@app.route("/api/miniapp/history")
def miniapp_history():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from config_manager import load_user_trade_log, load_backtest_trades
    log    = load_user_trade_log(chat_id)
    from config_manager import human_trades
    closed = sorted(human_trades(log.get("closed", [])),
                    key=lambda t: t.get("closed_date", ""), reverse=True)

    # Merge simulated backtest trades when user has fewer than 5 real trades
    has_simulated = False
    if len(closed) < 5:
        bt = load_backtest_trades(chat_id)
        if bt:
            merged = sorted(closed + bt, key=lambda t: t.get("closed_date",""), reverse=True)
            has_simulated = True
            return jsonify({"ok": True, "trades": merged, "has_simulated": True})

    return jsonify({"ok": True, "trades": closed, "has_simulated": False})


@app.route("/api/miniapp/pnl_history")
def miniapp_pnl_history():
    """Return daily cumulative P&L from closed trades for portfolio chart."""
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from config_manager import load_user_trade_log, load_backtest_trades
    log    = load_user_trade_log(chat_id)
    from config_manager import human_trades
    closed = human_trades(log.get("closed", []))

    # Merge backtest if few real trades
    if len(closed) < 5:
        bt = load_backtest_trades(chat_id)
        if bt:
            closed = sorted(closed + bt, key=lambda t: t.get("closed_date", ""))

    # Build daily cumulative P&L (sum gain_usd by close date)
    from collections import defaultdict
    daily = defaultdict(float)
    for t in closed:
        d = t.get("closed_date", "")
        g = float(t.get("gain_usd") or t.get("return_pct") or 0)
        if d:
            daily[d] += g

    # Build sorted cumulative series
    points = []
    cum = 0.0
    for d in sorted(daily.keys()):
        cum += round(daily[d], 2)
        points.append({"date": d, "cumulative": round(cum, 2), "daily": round(daily[d], 2)})

    total_pnl  = round(cum, 2)
    total_trades = len(closed)
    wins = len([t for t in closed if float(t.get("return_pct") or 0) > 0])
    win_rate = round(wins / total_trades * 100) if total_trades else 0

    # Compute current win/loss streak from most recent trades
    current_streak = 0
    if closed:
        sorted_closed = sorted(closed, key=lambda t: t.get("closed_date", ""))
        last_outcome = None
        for t in reversed(sorted_closed):
            is_win = float(t.get("return_pct") or 0) > 0
            if last_outcome is None:
                last_outcome = is_win
                current_streak = 1 if is_win else -1
            elif is_win == last_outcome:
                current_streak = current_streak + 1 if is_win else current_streak - 1
            else:
                break

    return jsonify({"ok": True, "points": points, "total_pnl": total_pnl,
                    "total_trades": total_trades, "win_rate": win_rate,
                    "current_streak": current_streak})


@app.route("/api/miniapp/alerts")
def miniapp_alerts():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from price_alert_manager import _load_alerts
    all_alerts = _load_alerts()
    alerts  = all_alerts.get(str(chat_id), [])
    history = all_alerts.get(f"_history_{chat_id}", [])
    return jsonify({"ok": True, "alerts": alerts, "triggered_history": history})


@app.route("/api/miniapp/alerts", methods=["POST"])
def miniapp_alerts_post():
    """Add or remove a price alert from the Mini App watchlist."""
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    body   = request.get_json(silent=True) or {}
    action = body.get("action", "add")   # "add" | "remove"
    ticker = str(body.get("ticker", "")).strip().upper()
    if not ticker:
        return jsonify({"error": "ticker required"}), 400
    try:
        if action == "remove":
            from price_alert_manager import remove_alert
            target_raw = body.get("target")
            target     = float(target_raw) if target_raw is not None else None
            msg = remove_alert(str(chat_id), ticker, target_price=target)
            return jsonify({"ok": True, "message": msg})
        else:
            from price_alert_manager import add_alert
            target_raw = body.get("target")
            if target_raw is None:
                return jsonify({"error": "target price required"}), 400
            direction = body.get("direction", "auto")
            recurring = bool(body.get("recurring", False))
            replace   = bool(body.get("replace", False))
            msg = add_alert(str(chat_id), ticker, float(target_raw),
                            direction=direction, recurring=recurring, replace=replace)
            return jsonify({"ok": True, "message": msg})
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


# ── Quote cache: 60-second TTL, avoids double yfinance round-trips ────────────
_quote_cache: dict = {}   # ticker → {"price", "change_pct", "ts"}
_QUOTE_TTL = 60           # seconds

def _fast_quote(ticker: str, crypto_set) -> tuple[float | None, float | None]:
    """Single yfinance fast_info call that returns (price, change_pct).
    Cached for _QUOTE_TTL seconds to avoid repeated slow lookups."""
    now = time.time()
    hit = _quote_cache.get(ticker)
    if hit and now - hit["ts"] < _QUOTE_TTL:
        return hit["price"], hit["change_pct"]
    is_crypto = ticker in crypto_set

    # ── Crypto: always use CoinGecko (better coverage than yfinance) ──────────
    if is_crypto:
        try:
            sr = requests.get("https://api.coingecko.com/api/v3/search",
                              params={"query": ticker}, timeout=8)
            if sr.ok:
                coins = sr.json().get("coins", [])
                coin  = next((c for c in coins[:10] if c.get("symbol", "").upper() == ticker), None)
                if coin:
                    pr = requests.get("https://api.coingecko.com/api/v3/simple/price",
                                      params={"ids": coin["id"], "vs_currencies": "usd",
                                              "include_24hr_change": "true"}, timeout=8)
                    if pr.ok:
                        data   = pr.json().get(coin["id"], {})
                        price  = data.get("usd")
                        change = data.get("usd_24h_change")
                        if price:
                            price  = float(price)
                            change = round(float(change), 2) if change else None
                            _quote_cache[ticker] = {"price": price, "change_pct": change, "ts": now}
                            return price, change
        except Exception:
            pass
        return None, None

    # ── Stocks/ETFs/commodities: use yfinance ─────────────────────────────────
    try:
        import yfinance as _yf
        fi    = _yf.Ticker(ticker).fast_info
        price = getattr(fi, "last_price", None)
        prev  = getattr(fi, "previous_close", None)
        if price:
            price  = float(price)
            change = round((price - float(prev)) / float(prev) * 100, 2) if prev and float(prev) > 0 else None
            _quote_cache[ticker] = {"price": price, "change_pct": change, "ts": now}
            return price, change
    except Exception:
        pass
    # Unknown ticker — try CoinGecko as last resort (catches exotic crypto not in crypto_set)
    try:
        sr = requests.get("https://api.coingecko.com/api/v3/search",
                          params={"query": ticker}, timeout=8)
        if sr.ok:
            coins = sr.json().get("coins", [])
            coin  = next((c for c in coins[:10] if c.get("symbol", "").upper() == ticker), None)
            if coin:
                pr = requests.get("https://api.coingecko.com/api/v3/simple/price",
                                  params={"ids": coin["id"], "vs_currencies": "usd",
                                          "include_24hr_change": "true"}, timeout=8)
                if pr.ok:
                    data   = pr.json().get(coin["id"], {})
                    price  = data.get("usd")
                    change = data.get("usd_24h_change")
                    if price:
                        price  = float(price)
                        change = round(float(change), 2) if change else None
                        _quote_cache[ticker] = {"price": price, "change_pct": change, "ts": now}
                        return price, change
    except Exception:
        pass
    return None, None


@app.route("/api/miniapp/names")
def miniapp_names():
    """Batch company name lookup. ?tickers=AMZN,BNB,FE  → {AMZN: "Amazon.com", BNB: "Binance Coin", ...}
    Uses market_data.get_company_names which handles crypto via static dict (instant)
    and stocks via yfinance with a process-level cache (no repeated HTTP calls).
    """
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    raw     = request.args.get("tickers", "")
    tickers = [t.strip().upper() for t in raw.split(",") if t.strip()][:25]
    if not tickers: return jsonify({}), 200

    from market_data import get_company_names
    result = get_company_names(tickers)
    return jsonify(result)


@app.route("/api/miniapp/quote")
def miniapp_quote():
    """Return current price for a single ticker — used by the New Alert form.
    If the raw input isn't a valid ticker (e.g. 'AMAZON'), resolves via Haiku
    and returns the resolved ticker so the frontend can update the input field.
    Single yfinance call with 60-second cache avoids the previous double-fetch lag.
    """
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    ticker = request.args.get("ticker", "").strip().upper()
    if not ticker: return jsonify({"error": "ticker required"}), 400
    try:
        from price_alert_manager import _CRYPTO_SYMBOLS as _ALERT_CRYPTO
        def _get_name(sym):
            """Return shortName for a ticker, with a short cache.
            Uses fast_info (no .info call — avoids 401s on cloud IPs)."""
            hit = _quote_cache.get(f"__name_{sym}")
            if hit and time.time() - hit["ts"] < 3600:
                return hit["v"]
            try:
                import yfinance as _yf2
                fi = _yf2.Ticker(sym).fast_info
                # fast_info doesn't have shortName; use display_name or fall back to sym
                n = getattr(fi, "display_name", None) or ""
                _quote_cache[f"__name_{sym}"] = {"v": n, "ts": time.time()}
                return n
            except Exception:
                return ""

        # Static name→ticker fast path — works offline, covers most common inputs
        _COMMON_NAMES: dict[str, str] = {
            "TESLA": "TSLA", "APPLE": "AAPL", "AMAZON": "AMZN", "GOOGLE": "GOOGL",
            "ALPHABET": "GOOGL", "MICROSOFT": "MSFT", "META": "META", "FACEBOOK": "META",
            "NVIDIA": "NVDA", "NETFLIX": "NFLX", "DISNEY": "DIS", "UBER": "UBER",
            "LYFT": "LYFT", "COINBASE": "COIN", "PALANTIR": "PLTR", "SNOWFLAKE": "SNOW",
            "SALESFORCE": "CRM", "SHOPIFY": "SHOP", "SQUARE": "SQ", "BLOCK": "SQ",
            "TWITTER": "X", "PAYPAL": "PYPL", "ROBINHOOD": "HOOD", "ROBLOX": "RBLX",
            "AMD": "AMD", "INTEL": "INTC", "QUALCOMM": "QCOM", "BROADCOM": "AVGO",
            "TSMC": "TSM", "SAMSUNG": "005930.KS", "SONY": "SONY", "TOYOTA": "TM",
            "ALIBABA": "BABA", "BAIDU": "BIDU", "TENCENT": "TCEHY",
            "BITCOIN": "BTC", "ETHEREUM": "ETH", "SOLANA": "SOL", "CARDANO": "ADA",
            "DOGECOIN": "DOGE", "RIPPLE": "XRP", "POLKADOT": "DOT", "AVALANCHE": "AVAX",
            "CHAINLINK": "LINK", "LITECOIN": "LTC", "BINANCE": "BNB", "UNISWAP": "UNI",
            "SHIBA": "SHIB", "SHIBAINUTOKEN": "SHIB",
            "GOLD": "GLD", "SILVER": "SLV", "OIL": "USO", "SPY": "SPY", "QQQ": "QQQ",
            "JPMORGAN": "JPM", "BANKOFAMERICA": "BAC", "WELLSFARGO": "WFC",
            "GOLDMAN": "GS", "MORGAN": "MS", "VISA": "V", "MASTERCARD": "MA",
            "JOHNSON": "JNJ", "PFIZER": "PFE", "MODERNA": "MRNA", "ABBVIE": "ABBV",
            "EXXON": "XOM", "CHEVRON": "CVX", "BOEING": "BA", "CATERPILLAR": "CAT",
        }
        # Normalise: strip spaces so "BANK OF AMERICA" → "BANKOFAMERICA"
        _normalised = ticker.replace(" ", "").replace(".", "").replace("&", "")
        if _normalised in _COMMON_NAMES:
            ticker = _COMMON_NAMES[_normalised]

        price, change_pct = _fast_quote(ticker, _ALERT_CRYPTO)
        if price is not None:
            return jsonify({"ticker": ticker, "price": round(price, 6),
                            "change_pct": change_pct, "name": _get_name(ticker)})
        # No price — try resolving as a company name via Haiku
        try:
            from cmd_helpers import _resolve_ticker_candidates
            candidates = _resolve_ticker_candidates(ticker)
            if candidates:
                resolved = candidates[0]["ticker"].upper()
                if resolved != ticker:
                    price, change_pct = _fast_quote(resolved, _ALERT_CRYPTO)
                    if price is not None:
                        return jsonify({"ticker": resolved, "price": round(price, 6),
                                        "change_pct": change_pct, "name": _get_name(resolved)})
        except Exception:
            pass
        return jsonify({"error": f"No price found for {ticker}"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/miniapp/news/<ticker>")
def miniapp_news(ticker: str):
    """Return up to 5 recent news headlines for a ticker via yfinance."""
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    ticker = ticker.strip().upper()
    if not ticker: return jsonify({"error": "ticker required"}), 400
    try:
        import yfinance as _yf
        from price_checker import yf_symbol
        yf_sym = yf_symbol(ticker)
        raw    = _yf.Ticker(yf_sym).news or []
        items  = []
        for n in raw[:5]:
            title = n.get("title") or n.get("content", {}).get("title", "")
            url   = n.get("link") or n.get("content", {}).get("canonicalUrl", {}).get("url", "")
            pub   = n.get("providerPublishTime") or n.get("content", {}).get("pubDate", "")
            src   = n.get("publisher") or n.get("content", {}).get("provider", {}).get("displayName", "")
            if title and url:
                items.append({"title": title, "url": url, "published": pub, "source": src})
        return jsonify({"ticker": ticker, "news": items})
    except Exception as e:
        # News is decorative and yfinance/Yahoo outages are transient (e.g. "Yahoo!
        # Finance is currently down") — degrade to an empty list like the sparkline
        # endpoint does, rather than a 500. The mini-app already renders this as
        # "No recent news found." either way.
        print(f"[miniapp_news] yfinance fetch failed for {ticker}: {e}")
        return jsonify({"ticker": ticker, "news": [], "error": str(e)}), 200


@app.route("/api/miniapp/add_alert", methods=["POST"])
def miniapp_add_alert():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from price_alert_manager import add_alert
    body = request.get_json(silent=True) or {}
    ticker    = (body.get("ticker") or "").strip().upper()
    target    = body.get("target")
    direction = body.get("direction", "auto")
    recurring = bool(body.get("recurring", False))
    if not ticker or target is None:
        return jsonify({"error": "ticker and target required"}), 400
    try:
        msg = add_alert(chat_id, ticker, float(target), direction, recurring=recurring)
        return jsonify({"ok": True, "message": msg})
    except ValueError as e:
        # add_alert raises ValueError for invalid ticker or duplicate — return 400
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/miniapp/remove_alert", methods=["POST"])
def miniapp_remove_alert():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from price_alert_manager import remove_alert
    body = request.get_json(silent=True) or {}
    ticker = (body.get("ticker") or "").strip().upper()
    target = body.get("target")
    if not ticker: return jsonify({"error": "ticker required"}), 400
    try:
        msg = remove_alert(chat_id, ticker, float(target) if target is not None else None)
        return jsonify({"ok": True, "message": msg})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/miniapp/clear_alerts", methods=["POST"])
def miniapp_clear_alerts():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from price_alert_manager import clear_alerts
    count = clear_alerts(chat_id)
    return jsonify({"ok": True, "removed": count})


@app.route("/api/miniapp/paper")
def miniapp_paper():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from config_manager import load_user_paper
    data = load_user_paper(chat_id)
    # Enrich positions with live prices
    from market_data import get_live_prices
    positions = data.get("positions", [])
    tickers   = list({p["ticker"] for p in positions})
    prices    = get_live_prices(tickers) if tickers else {}
    for p in positions:
        p["live_price"] = prices.get(p["ticker"])
        if p.get("live_price") and p.get("entry_price"):
            p["pnl_pct"] = round((p["live_price"] - p["entry_price"]) / p["entry_price"] * 100, 2)
        else:
            p["pnl_pct"] = None
    history = sorted(data.get("history", []), key=lambda t: t.get("closed_date",""), reverse=True)
    return jsonify({
        "ok": True,
        "positions": positions,
        "history":   history,
        "cash":      data.get("cash", 0),
        "starting_cash": data.get("starting_cash", 10000),
    })


@app.route("/api/miniapp/update_settings", methods=["POST"])
def miniapp_update_settings():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from config_manager import get_user_config, save_user_config
    body = request.get_json(silent=True) or {}
    ucfg = get_user_config(chat_id)
    allowed_risk = ("conservative", "moderate", "aggressive", "degen")
    allowed_assets = ("stocks", "crypto", "both")
    if "risk_profile" in body and body["risk_profile"] in allowed_risk:
        ucfg["risk_profile"] = body["risk_profile"]
    if "assets" in body and body["assets"] in allowed_assets:
        ucfg["assets"] = body["assets"]
    # Tolerant money parse so "$500", "5%", "1.5k" all save (float() rejected
    # them and the old bare-except silently dropped the value while still
    # returning ok:true — the setting looked saved but wasn't). Report any field
    # we couldn't parse instead of lying.
    from cmd_helpers import parse_money
    invalid = []
    for key in ("stock_budget", "crypto_budget", "stop_loss_pct", "target_gain_pct"):
        if key in body:
            val = parse_money(body[key])
            if val is None:
                invalid.append(key)
            else:
                ucfg[key] = val
    if "onboarded" in body:
        ucfg["onboarded"] = bool(body["onboarded"])
    save_user_config(chat_id, ucfg)
    resp = {"ok": True}
    if invalid:
        resp["warning"] = "Couldn't read: " + ", ".join(invalid)
    return jsonify(resp)


@app.route("/api/miniapp/live_prices")
def miniapp_live_prices():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403

    # When ?tickers= is provided (e.g. from watchlist chips), fetch those
    # specific tickers and return a plain {TICKER: price} dict so the
    # frontend can do direct key lookups without parsing a list.
    raw_tickers = request.args.get("tickers", "").strip()
    if raw_tickers:
        from market_data import get_live_prices
        tickers = [t.strip().upper() for t in raw_tickers.split(",") if t.strip()]
        prices  = get_live_prices(tickers)
        return jsonify({"ok": True, "prices": prices})

    from config_manager import load_picks
    picks_data = load_picks()
    if not picks_data:
        return jsonify({"ok": True, "prices": []})

    # Collect all tickers from st_picks, lt_picks, crypto_picks, etf_picks, commodities
    all_picks = []
    stocks = picks_data.get("stocks", {})
    for p in stocks.get("short_term", []):
        ticker = (p.get("ticker") or p.get("symbol", "")).upper()
        if ticker:
            all_picks.append({"ticker": ticker, "entry": p.get("entry_price") or p.get("price"), "type": "st_picks"})
    for p in stocks.get("long_term", []):
        ticker = (p.get("ticker") or p.get("symbol", "")).upper()
        if ticker:
            all_picks.append({"ticker": ticker, "entry": p.get("entry_price") or p.get("price"), "type": "lt_picks"})
    etfs = picks_data.get("etfs", {})
    for p in etfs.get("short_term", []) + etfs.get("long_term", []):
        ticker = (p.get("ticker") or p.get("symbol", "")).upper()
        if ticker:
            all_picks.append({"ticker": ticker, "entry": p.get("entry_price") or p.get("price"), "type": "etf_picks"})
    comms = picks_data.get("commodities", {})
    for p in comms.get("short_term", []) + comms.get("long_term", []):
        ticker = (p.get("ticker") or p.get("symbol", "")).upper()
        if ticker:
            all_picks.append({"ticker": ticker, "entry": p.get("entry_price") or p.get("price"), "type": "commodities"})
    crypto = picks_data.get("crypto", {})
    for p in crypto.get("short_term", []) + crypto.get("long_term", []):
        ticker = (p.get("ticker") or p.get("symbol", "")).upper()
        if ticker:
            all_picks.append({"ticker": ticker, "entry": p.get("entry_price") or p.get("price"), "type": "crypto"})

    if not all_picks:
        return jsonify({"ok": True, "prices": []})

    tickers = [p["ticker"] for p in all_picks]
    from market_data import get_live_prices
    prices  = get_live_prices(tickers)

    result = []
    for p in all_picks:
        t = p["ticker"]
        live = prices.get(t)
        entry = p.get("entry")
        pct = None
        if live and entry:
            try: pct = round((live - float(entry)) / float(entry) * 100, 2)
            except: pass
        result.append({"ticker": t, "entry": entry, "live": live, "pct": pct, "type": p["type"]})

    return jsonify({"ok": True, "prices": result})


_MARKETS_CACHE: dict = {}          # {"data": {...}, "ts": float}
_MARKETS_TTL  = 5 * 60            # 5-minute server-side cache

# All instruments the front-end knows about, grouped by section.
# yf_sym  = symbol passed to yfinance;  label = what the UI sees
_MARKETS_INSTRUMENTS = [
    # ── Indices ────────────────────────────────────────────────────
    ("SPY",   "indices",     "SPY"),
    ("QQQ",   "indices",     "QQQ"),
    ("IWM",   "indices",     "IWM"),
    ("DIA",   "indices",     "DIA"),
    # ── Crypto ────────────────────────────────────────────────────
    ("BTC-USD", "crypto",   "BTC"),
    ("ETH-USD", "crypto",   "ETH"),
    ("BNB-USD", "crypto",   "BNB"),
    ("SOL-USD", "crypto",   "SOL"),
    ("XRP-USD", "crypto",   "XRP"),
    # ── Commodities & Bonds ────────────────────────────────────────
    ("GLD",   "commodities", "GLD"),
    ("SLV",   "commodities", "SLV"),
    ("USO",   "commodities", "USO"),
    ("UNG",   "commodities", "UNG"),
    ("WEAT",  "commodities", "WEAT"),
    ("CORN",  "commodities", "CORN"),
    ("TLT",   "commodities", "TLT"),
    # ── Macro indicators ──────────────────────────────────────────
    # Yahoo's symbol for the US Dollar Index is DX-Y.NYB. "^DXY" does not exist
    # there (404 on every request), so this row never loaded — found 2026-11-15.
    ("DX-Y.NYB", "macro",    "DXY"),
    ("^VIX",  "macro",       "VIX"),
]


@app.route("/api/miniapp/markets")
def miniapp_markets():
    """Markets overview: indices + crypto + commodities prices with daily %,
    plus Fear & Greed, rates, and sector rotation from the cached regime.
    Results are cached server-side for 5 minutes to avoid hammering yfinance."""
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403

    import time as _time
    import yfinance as yf
    from market_regime import get_market_regime

    # ── Serve from cache if fresh ────────────────────────────────────────────
    cached = _MARKETS_CACHE.get("data")
    if cached and (_time.time() - _MARKETS_CACHE.get("ts", 0)) < _MARKETS_TTL:
        return jsonify(cached)

    # ── Regime (fast — reads from existing Gist cache) ───────────────────────
    try:
        regime = get_market_regime()
    except Exception:
        regime = {}

    # ── Fetch all prices in one yf.download() call ───────────────────────────
    yf_syms = [yf_sym for yf_sym, _, _ in _MARKETS_INSTRUMENTS]
    prices: dict = {}
    try:
        raw    = yf.download(yf_syms, period="5d", interval="1d",
                             auto_adjust=True, progress=False, threads=True)
        closes = raw["Close"] if "Close" in raw.columns else raw
        for sym in yf_syms:
            try:
                col  = closes[sym] if hasattr(closes, "columns") and sym in closes.columns else closes
                vals = col.dropna()
                if len(vals) >= 2:
                    p    = float(vals.iloc[-1])
                    prev = float(vals.iloc[-2])
                    prices[sym] = {"price": round(p, 4),
                                   "chg_pct": round((p - prev) / prev * 100, 2)}
                elif len(vals) == 1:
                    prices[sym] = {"price": round(float(vals.iloc[-1]), 4), "chg_pct": None}
            except Exception:
                pass
    except Exception:
        pass

    def _row(yf_sym: str, label: str) -> dict:
        d = prices.get(yf_sym, {})
        p = d.get("price")
        # Round prices appropriately: crypto can be very small or very large
        if p is not None:
            p = round(p, 2) if p >= 1 else round(p, 6)
        return {"ticker": label, "price": p, "chg_pct": d.get("chg_pct")}

    # Group rows by section
    sections: dict = {"indices": [], "crypto": [], "commodities": [], "macro": []}
    for yf_sym, section, label in _MARKETS_INSTRUMENTS:
        sections.setdefault(section, []).append(_row(yf_sym, label))

    result = {
        "ok":          True,
        "regime":      regime,
        "indices":     sections["indices"],
        "crypto":      sections["crypto"],
        "commodities": sections["commodities"],
        "macro":       sections["macro"],
    }

    _MARKETS_CACHE["data"] = result
    _MARKETS_CACHE["ts"]   = _time.time()

    return jsonify(result)


_regime_cache: dict = {}
_REGIME_TTL = 900  # 15 minutes

@app.route("/api/miniapp/regime")
def miniapp_regime():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    now = time.time()
    if _regime_cache.get("ts") and now - _regime_cache["ts"] < _REGIME_TTL:
        return jsonify({"ok": True, "regime": _regime_cache["data"]})
    from market_regime import get_market_regime
    try:
        r = get_market_regime()
        _regime_cache["data"] = r
        _regime_cache["ts"]   = now
        return jsonify({"ok": True, "regime": r})
    except Exception as e:
        # Return stale cache rather than error if available
        if _regime_cache.get("data"):
            return jsonify({"ok": True, "regime": _regime_cache["data"]})
        return jsonify({"ok": False, "error": str(e)})


@app.route("/api/miniapp/update_position", methods=["POST"])
def miniapp_update_position():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from config_manager import mutate_user_trade_log, NO_WRITE
    body = request.get_json(silent=True) or {}
    ticker = (body.get("ticker") or "").strip().upper()
    if not ticker: return jsonify({"error": "ticker required"}), 400

    def _mut(log):
        log = log or {"open": [], "closed": [], "watchlist": []}
        for t in log.get("open", []):
            if t.get("ticker") == ticker:
                if "stop_loss" in body:
                    val = body["stop_loss"]
                    t["stop_loss"] = float(val) if val not in (None, "", "null") else None
                if "target_price" in body:
                    val = body["target_price"]
                    t["target_price"] = float(val) if val not in (None, "", "null") else None
                if "entry_price" in body:
                    val = body["entry_price"]
                    t["entry_price"] = float(val) if val not in (None, "", "null") else None
                if "notes" in body:
                    t["notes"] = str(body["notes"]).strip()[:500]  # cap at 500 chars
                if "shares" in body:
                    val = body["shares"]
                    t["shares"] = float(val) if val not in (None, "", "null") else None
                return log, True
        return NO_WRITE, False

    if not mutate_user_trade_log(chat_id, _mut):
        return jsonify({"error": "position not found"}), 404
    return jsonify({"ok": True})


@app.route("/api/miniapp/community")
def miniapp_community():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from config_manager import get_allowed_users, load_user_trade_log
    from performance_tracker import build_community_stats
    users = get_allowed_users()
    owner = str(os.environ.get("TELEGRAM_CHAT_ID", ""))
    if owner and owner not in users:
        users = list(users) + [owner]
    logs = [load_user_trade_log(uid) for uid in users]
    try:
        stats = build_community_stats(logs)
        return jsonify({"ok": True, "stats": stats})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


@app.route("/api/miniapp/my_performance")
def miniapp_my_performance():
    """Return the user's REAL closed trade performance — no simulated data."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    from config_manager import load_user_trade_log
    from config_manager import human_trades
    log    = load_user_trade_log(chat_id)
    # "REAL closed trade performance" per this endpoint's own docstring — a
    # robot's mechanical fills are not the human's track record.
    closed = [t for t in human_trades(log.get("closed", []))
              if t.get("source") != "backtest"]

    if not closed:
        return jsonify({"ok": True, "trades": [], "summary": {}})

    # ── Per-trade enrichment ────────────────────────────────────────────────
    trades_out = []
    total_usd  = 0.0
    peak_cum   = 0.0
    max_dd     = 0.0
    cum        = 0.0
    wins = losses = 0

    for t in sorted(closed, key=lambda x: x.get("closed_date", "")):
        ret_pct  = float(t.get("return_pct") or 0)
        gain_usd = float(t.get("gain_usd") or 0)
        entry    = float(t.get("entry_price") or 0)
        exit_p   = float(t.get("exit_price") or t.get("sell_price") or 0)
        shares   = float(t.get("shares") or 0)

        # Infer gain_usd if not stored but we have entry/exit/shares
        if gain_usd == 0 and entry > 0 and exit_p > 0 and shares > 0:
            gain_usd = round((exit_p - entry) * shares, 2)

        if ret_pct > 0:
            wins += 1
        else:
            losses += 1

        total_usd += gain_usd
        cum       += gain_usd
        if cum > peak_cum:
            peak_cum = cum
        dd = peak_cum - cum
        if dd > max_dd:
            max_dd = dd

        trades_out.append({
            "ticker":      t.get("ticker", ""),
            "closed_date": t.get("closed_date", t.get("sold_date", "")),
            "entry_price": round(entry, 2) if entry else None,
            "exit_price":  round(exit_p, 2) if exit_p else None,
            "shares":      shares if shares else None,
            "return_pct":  round(ret_pct, 2),
            "gain_usd":    round(gain_usd, 2),
            "outcome":     t.get("outcome", ""),
        })

    trades_out.reverse()  # most recent first for display
    total_trades = len(closed)
    win_rate     = round(wins / total_trades * 100) if total_trades else 0
    avg_ret      = round(sum(t["return_pct"] for t in trades_out) / total_trades, 2) if total_trades else 0
    best  = max(trades_out, key=lambda t: t["return_pct"], default=None)
    worst = min(trades_out, key=lambda t: t["return_pct"], default=None)

    return jsonify({
        "ok":     True,
        "trades": trades_out,
        "summary": {
            "total_trades":  total_trades,
            "wins":          wins,
            "losses":        losses,
            "win_rate":      win_rate,
            "avg_return":    avg_ret,
            "total_pnl_usd": round(total_usd, 2),
            "max_drawdown":  round(max_dd, 2),
            "best":  {"ticker": best["ticker"],  "return_pct": best["return_pct"],  "gain_usd": best["gain_usd"]}  if best  else None,
            "worst": {"ticker": worst["ticker"], "return_pct": worst["return_pct"], "gain_usd": worst["gain_usd"]} if worst else None,
        },
    })


@app.route("/api/miniapp/economic_calendar")
def miniapp_economic_calendar():
    """Upcoming high-impact macro events — Fed, CPI, jobs, GDP, PCE."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    import requests as _req
    finnhub_key = os.environ.get("FINNHUB_API_KEY", "")
    from datetime import date, timedelta
    today   = date.today()
    end     = today + timedelta(days=60)
    events  = []

    if finnhub_key:
        try:
            r = _req.get(
                "https://finnhub.io/api/v1/calendar/economic",
                params={"from": today.isoformat(), "to": end.isoformat(), "token": finnhub_key},
                timeout=8,
            )
            if r.ok:
                HIGH_IMPACT = {"fomc", "fed", "cpi", "nonfarm", "payroll", "gdp", "pce",
                               "unemployment", "pmi", "retail", "inflation", "interest rate"}
                for ev in r.json().get("economicCalendar", []):
                    name_lc = (ev.get("event") or "").lower()
                    impact  = (ev.get("impact") or "").lower()
                    if impact not in ("high", "medium") and not any(k in name_lc for k in HIGH_IMPACT):
                        continue
                    ev_date = ev.get("time", ev.get("date", ""))[:10]
                    if not ev_date:
                        continue
                    days_until = (date.fromisoformat(ev_date) - today).days
                    if days_until < 0:
                        continue
                    events.append({
                        "date":       ev_date,
                        "days_until": days_until,
                        "event":      ev.get("event", ""),
                        "country":    ev.get("country", "US"),
                        "impact":     impact or "medium",
                        "actual":     ev.get("actual"),
                        "estimate":   ev.get("estimate"),
                        "previous":   ev.get("prev"),
                    })
        except Exception as exc:
            print(f"[econ_cal] {exc}")

    # Fallback: hardcoded major upcoming US events (always shown if Finnhub fails)
    if not events:
        hardcoded = [
            {"event": "FOMC Meeting",              "impact": "high"},
            {"event": "CPI (Consumer Price Index)","impact": "high"},
            {"event": "Nonfarm Payrolls",           "impact": "high"},
            {"event": "GDP (Preliminary)",          "impact": "high"},
            {"event": "PCE Price Index",            "impact": "high"},
        ]
        events = [{"date": "", "days_until": None, "country": "US",
                   "actual": None, "estimate": None, "previous": None, **e}
                  for e in hardcoded]

    events.sort(key=lambda e: e.get("days_until") or 999)
    return jsonify({"ok": True, "events": events[:20]})


@app.route("/api/miniapp/analyst_ratings")
def miniapp_analyst_ratings():
    """Recent analyst upgrades/downgrades for watchlist tickers."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    raw     = request.args.get("tickers", "")
    tickers = [t.strip().upper() for t in raw.split(",") if t.strip()][:20]
    if not tickers:
        return jsonify({"ok": True, "ratings": []})

    finnhub_key = os.environ.get("FINNHUB_API_KEY", "")
    from datetime import date, timedelta
    import requests as _req
    since = (date.today() - timedelta(days=90)).isoformat()
    results = []

    def _fetch_ratings(sym):
        if not finnhub_key:
            return []
        try:
            r = _req.get(
                "https://finnhub.io/api/v1/stock/recommendation",
                params={"symbol": sym, "token": finnhub_key},
                timeout=6,
            )
            if not r.ok:
                return []
            recs = r.json() or []
            # Finnhub returns monthly aggregates; show latest 2
            return [{"ticker": sym, "period": rec.get("period",""),
                     "buy": rec.get("buy",0), "hold": rec.get("hold",0),
                     "sell": rec.get("sell",0), "strongBuy": rec.get("strongBuy",0),
                     "strongSell": rec.get("strongSell",0)} for rec in recs[:2]]
        except Exception:
            return []

    import concurrent.futures as _cf
    with _cf.ThreadPoolExecutor(max_workers=6) as pool:
        for sym_results in pool.map(_fetch_ratings, tickers):
            results.extend(sym_results)

    return jsonify({"ok": True, "ratings": results})


@app.route("/api/miniapp/volume_spikes")
def miniapp_volume_spikes():
    """Detect unusual volume vs 20-day avg for given tickers."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    raw     = request.args.get("tickers", "")
    tickers = [t.strip().upper() for t in raw.split(",") if t.strip()][:20]
    if not tickers:
        return jsonify({"ok": True, "spikes": []})

    import yfinance as _yf
    import concurrent.futures as _cf
    from price_checker import yf_symbol

    def _check_volume(sym):
        try:
            # Crypto needs its Yahoo symbol or yfinance returns a wrong instrument.
            yf_sym = yf_symbol(sym)
            hist = _yf.Ticker(yf_sym).history(period="1mo", interval="1d", auto_adjust=True)
            if hist.empty or len(hist) < 5:
                return None
            avg_vol  = float(hist["Volume"].iloc[:-1].mean())
            today_vol = float(hist["Volume"].iloc[-1])
            ratio     = today_vol / avg_vol if avg_vol > 0 else 0
            if ratio >= 1.5:
                return {"ticker": sym, "today_volume": int(today_vol),
                        "avg_volume": int(avg_vol), "ratio": round(ratio, 1)}
            return None
        except Exception:
            return None

    spikes = []
    with _cf.ThreadPoolExecutor(max_workers=8) as pool:
        for result in pool.map(_check_volume, tickers):
            if result:
                spikes.append(result)

    spikes.sort(key=lambda x: x["ratio"], reverse=True)
    return jsonify({"ok": True, "spikes": spikes})


# Performance endpoint cache — closed trade stats are historical and can't change
# mid-session, so recomputing them (+ a live SPY yfinance call) on every tab visit
# is pure waste. 5-minute TTL; cache is per-user so everyone gets their own data.
_PERF_CACHE: dict = {}         # chat_id → {"payload": dict, "ts": float}
_PERF_CACHE_TTL = 5 * 60       # 5 minutes


@app.route("/api/miniapp/performance")
def miniapp_performance():
    """Return bot track record for the Mini App performance tab.

    Cached per-user for 5 minutes — closed trade P&L is historical and can't
    change while the user is in-session. Response shape is unchanged.
    """
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403

    now = time.time()
    cached = _PERF_CACHE.get(chat_id)
    if cached and now - cached["ts"] < _PERF_CACHE_TTL:
        return jsonify(cached["payload"])

    from config_manager import get_allowed_users, load_user_trade_log
    from performance_tracker import build_community_stats
    from performance_context import get_performance_context, get_performance_stats
    try:
        users = get_allowed_users()
        owner = str(os.environ.get("TELEGRAM_CHAT_ID", ""))
        if owner and owner not in users:
            users = list(users) + [owner]
        logs  = [load_user_trade_log(uid) for uid in users]
        stats = build_community_stats(logs) or {}
        ctx30 = get_performance_context(lookback_days=30)
        period_stats = {
            "30d": get_performance_stats(30),
            "60d": get_performance_stats(60),
            "90d": get_performance_stats(90),
        }
        payload = {
            "ok":           True,
            "stats":        stats,
            "context_30d":  ctx30,
            "period_stats": period_stats,
        }
        _PERF_CACHE[chat_id] = {"payload": payload, "ts": now}
        return jsonify(payload)   # NaN sanitized app-wide by _NanSafeJSONProvider
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


@app.route("/api/miniapp/dividends")
def miniapp_dividends():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from config_manager import load_user_trade_log
    from dividends_checker import get_dividend_info
    log = load_user_trade_log(chat_id)
    stock_tickers = [
        t["ticker"] for t in log.get("open", [])
        if t.get("asset_type", "stock") == "stock"
    ]
    if not stock_tickers:
        return jsonify({"ok": True, "dividends": []})
    try:
        divs = get_dividend_info(list(set(stock_tickers)))
        paying = [d for d in divs if d.get("pays_dividend")]
        return jsonify({"ok": True, "dividends": paying})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


@app.route("/api/miniapp/tax_lots")
def miniapp_tax_lots():
    """Tax lot summary — realized ST vs LT P&L breakdown + FIFO/LIFO guidance for open positions."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    from config_manager import load_user_trade_log
    from datetime import date
    from collections import defaultdict

    from config_manager import (human_trades, is_long_term_hold,
                                days_until_long_term, et_today)
    log    = load_user_trade_log(chat_id)
    # human_trades() drops synthetic-bot fills: a robot's mechanical trades
    # carry no real tax liability and must not enter a tax figure.
    closed = [t for t in human_trades(log.get("closed", []))
              if t.get("source") != "backtest"]
    opens  = log.get("open", [])
    # 🔴 ONE clock. `date.today()` is UTC on Render and rolls over at 7-8 PM ET,
    # so mixing it with the helpers' et_today() default made days_held and
    # is_lt/days_to_lt disagree by a day for hours every night.
    today  = et_today()

    # ── Realized ST vs LT gains ────────────────────────────────────────────────
    st_gain = lt_gain = 0.0
    st_count = lt_count = 0
    realized_lots = []

    for t in sorted(closed, key=lambda x: x.get("closed_date", ""), reverse=True):
        opened_s   = t.get("opened_date") or t.get("bought_date", "")
        closed_s   = t.get("closed_date") or t.get("sold_date", "")
        days_held  = None
        is_lt      = False
        if opened_s and closed_s:
            try:
                days_held = (date.fromisoformat(closed_s) - date.fromisoformat(opened_s)).days
            except Exception:
                pass
            # The IRS test is "more than one year" measured on the calendar, not
            # a >= 365 day count — see config_manager.is_long_term_hold.
            is_lt = bool(is_long_term_hold(opened_s, closed_s))

        gain = float(t.get("gain_usd") or 0)
        entry  = float(t.get("entry_price") or 0)
        exit_p = float(t.get("exit_price") or t.get("sell_price") or 0)
        shares = float(t.get("shares") or 0)
        if gain == 0 and entry > 0 and exit_p > 0 and shares > 0:
            gain = round((exit_p - entry) * shares, 2)

        if is_lt:
            lt_gain  += gain
            lt_count += 1
        else:
            st_gain  += gain
            st_count += 1

        realized_lots.append({
            "ticker":      t.get("ticker", ""),
            "closed_date": closed_s,
            "days_held":   days_held,
            "is_lt":       is_lt,
            "gain_usd":    round(gain, 2),
        })

    # ── Open positions — FIFO / LIFO guidance ─────────────────────────────────
    open_lots = []
    for t in sorted(opens, key=lambda x: x.get("opened_date", "")):
        opened = t.get("opened_date", "")
        days_held = None
        is_lt     = False
        if opened:
            try:
                days_held = (today - date.fromisoformat(opened)).days
            except Exception:
                pass
            is_lt = bool(is_long_term_hold(opened, today))
        days_to_lt = days_until_long_term(opened, today) if opened else None
        open_lots.append({
            "ticker":       t.get("ticker", ""),
            "opened_date":  opened,
            "shares":       float(t.get("shares") or 0),
            "entry_price":  float(t.get("entry_price") or 0),
            "days_held":    days_held,
            "is_lt":        is_lt,
            "days_to_lt":   days_to_lt,
        })

    # Group by ticker for per-ticker FIFO/LIFO tip
    by_ticker = defaultdict(list)
    for lot in open_lots:
        by_ticker[lot["ticker"]].append(lot)

    fifo_lifo = []
    for ticker, lots in by_ticker.items():
        lt_lots = [l for l in lots if l["is_lt"]]
        st_lots = [l for l in lots if not l["is_lt"]]
        tax_tip = ""
        if lt_lots:
            tax_tip = f"{len(lt_lots)} LT lot(s) — sell LT first for lower rate"
        elif st_lots:
            nearest = min(st_lots, key=lambda l: l.get("days_to_lt") or 999)
            d2lt = nearest.get("days_to_lt")
            if d2lt and d2lt <= 60:
                tax_tip = f"Turns LT in {d2lt}d — consider waiting"
        fifo_lifo.append({
            "ticker":   ticker,
            "lots":     lots,
            "lt_count": len(lt_lots),
            "st_count": len(st_lots),
            "tax_tip":  tax_tip,
        })

    # Rough federal tax estimates (guidance only, ~35% ST / ~15% LT)
    st_tax_est = round(st_gain * 0.35, 2) if st_gain > 0 else 0.0
    lt_tax_est = round(lt_gain * 0.15, 2) if lt_gain > 0 else 0.0

    return jsonify({
        "ok": True,
        "realized": {
            "st_gain":    round(st_gain, 2),
            "lt_gain":    round(lt_gain, 2),
            "st_count":   st_count,
            "lt_count":   lt_count,
            "st_tax_est": st_tax_est,
            "lt_tax_est": lt_tax_est,
            "total_gain": round(st_gain + lt_gain, 2),
        },
        "lots":           realized_lots[:20],
        "open_fifo_lifo": fifo_lifo,
    })


@app.route("/api/miniapp/screener_data")
def miniapp_screener_data():
    """Return current screener candidates (from overnight cache) for Mini App filter UI."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    from config_manager import load_screener_cache
    cache = load_screener_cache()
    if not cache:
        return jsonify({"ok": True, "candidates": [], "sectors": [],
                        "total": 0, "cached_at": "", "stale": True})

    candidates = []
    stocks = cache.get("stocks", {})
    for c in stocks.get("short_term", []):
        candidates.append({
            "ticker":     c.get("ticker", ""),
            "name":       c.get("company", c.get("name", "")),
            "sector":     c.get("sector", ""),
            "price":      c.get("current_price"),
            "score":      c.get("score"),
            "rs_vs_spy":  c.get("rs_vs_spy"),
            "pct_below_52w_high": c.get("pct_below_52w_high"),
            "pattern":    c.get("pattern", ""),
            "type":       "ST",
        })
    for c in stocks.get("long_term", []):
        candidates.append({
            "ticker":      c.get("ticker", ""),
            "name":        c.get("company", c.get("name", "")),
            "sector":      c.get("sector", ""),
            "price":       c.get("current_price"),
            "score":       c.get("score"),
            "pe_ratio":    c.get("pe_ratio"),
            "eps_surprise":c.get("eps_surprise_pct"),
            "rs_vs_spy":   c.get("rs_vs_spy"),
            "type":        "LT",
        })

    crypto = cache.get("crypto", {})
    for c in list(crypto.get("short_term", [])) + list(crypto.get("long_term", [])):
        candidates.append({
            "ticker": c.get("ticker", ""),
            "name":   c.get("company", c.get("name", c.get("ticker", ""))),
            "sector": "Crypto",
            "price":  c.get("current_price"),
            "score":  c.get("score"),
            "type":   "Crypto",
        })

    # Deduplicate by ticker — prefer ST entry
    seen: set = set()
    deduped = []
    for c in candidates:
        if c["ticker"] not in seen:
            seen.add(c["ticker"])
            deduped.append(c)

    sectors = sorted({c["sector"] for c in deduped if c.get("sector")})

    return jsonify({
        "ok":        True,
        "candidates": deduped,
        "sectors":   sectors,
        "total":     len(deduped),
        "cached_at": cache.get("cached_at", ""),
    })


@app.route("/api/miniapp/earnings_surprise")
def miniapp_earnings_surprise():
    """Return recent earnings surprises for the user's watchlist tickers.

    Checks yfinance quarterly earnings data and returns actual vs estimate
    for the most recent quarter. Designed for display on the Watch tab.
    """
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    raw     = request.args.get("tickers", "")
    tickers = [t.strip().upper() for t in raw.split(",") if t.strip()]
    if not tickers:
        return jsonify({"ok": True, "surprises": []})

    import yfinance as _yf
    from concurrent.futures import ThreadPoolExecutor

    def _get_surprise(ticker: str) -> dict | None:
        try:
            tk   = _yf.Ticker(ticker)
            hist = tk.earnings_history
            if hist is None or (hasattr(hist, "empty") and hist.empty):
                return None
            # earnings_history is a DataFrame with columns EPS Estimate, Reported EPS, Surprise(%)
            # Most recent row first (or last) — sort by index descending
            if hasattr(hist, "sort_index"):
                hist = hist.sort_index(ascending=False)
            row = hist.iloc[0]
            est  = row.get("EPS Estimate")
            rep  = row.get("Reported EPS")
            surp = row.get("Surprise(%)")
            if est is None and rep is None:
                return None
            quarter = str(hist.index[0])[:7] if len(hist) > 0 else ""
            beat    = None
            if surp is not None:
                beat = float(surp) > 0
            elif rep is not None and est is not None:
                try:
                    beat = float(rep) > float(est)
                except Exception:
                    pass
            return {
                "ticker":   ticker,
                "quarter":  quarter,
                "est_eps":  round(float(est), 2) if est is not None else None,
                "rep_eps":  round(float(rep), 2) if rep is not None else None,
                "surprise_pct": round(float(surp), 1) if surp is not None else None,
                "beat":     beat,
            }
        except Exception:
            return None

    stock_tickers = [t for t in tickers if "/" not in t][:12]  # cap at 12
    with ThreadPoolExecutor(max_workers=min(len(stock_tickers), 6)) as ex:
        results = list(ex.map(_get_surprise, stock_tickers))

    surprises = [r for r in results if r is not None]
    # Sort: beats first, then by |surprise_pct| desc
    surprises.sort(key=lambda r: (
        0 if r.get("beat") else 1,
        -abs(r.get("surprise_pct") or 0),
    ))

    return jsonify({"ok": True, "surprises": surprises})


@app.route("/api/miniapp/run_command", methods=["POST"])
def miniapp_run_command():
    """Execute a bot command from the Mini App and return the reply inline.

    Runs the command in a thread and waits up to 22 seconds for it to
    finish so the result can be shown directly in the Mini App UI.
    If the command takes longer (e.g. /today on a cold start) it falls
    back to Telegram delivery and returns async=True.
    """
    import threading

    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    body    = request.get_json(silent=True) or {}
    command = (body.get("command") or "").strip()
    if not command:
        return jsonify({"error": "missing command"}), 400

    if not command.startswith("/"):
        command = "/" + command

    result_box = {"reply": None, "error": None}

    def _run():
        try:
            result_box["reply"] = handle_incoming_command(command, chat_id=chat_id) or ""
        except Exception as exc:
            result_box["error"] = str(exc)
            print(f"[run_command] error running {command}: {exc}")

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(timeout=22)

    if t.is_alive():
        # Still running — result will arrive via Telegram
        return jsonify({"ok": True, "async": True,
                        "message": "This one takes a moment — result sent to your Telegram chat."})

    if result_box["error"]:
        return jsonify({"error": result_box["error"]}), 500

    return jsonify({"ok": True, "reply": result_box["reply"]})


@app.route("/api/miniapp/share_link")
def miniapp_share_link():
    """Return a shareable invite link for the current user."""
    global _bot_username_cache
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    bot_username = _bot_username_cache
    if not bot_username:
        try:
            import requests as _req
            r = _req.get(
                f"{os.environ.get('TELEGRAM_API_BASE', 'https://api.telegram.org')}/bot{os.environ.get('TELEGRAM_BOT_TOKEN', '')}/getMe",
                timeout=5,
            )
            bot_username = r.json().get("result", {}).get("username", "")
            if bot_username:
                _bot_username_cache = bot_username  # cache for all future requests
        except Exception:
            pass

    if not bot_username:
        return jsonify({"error": "could not fetch bot username"}), 500

    deep_link = f"ref_{chat_id}"
    bot_link  = f"https://t.me/{bot_username}?start={deep_link}"
    share_text = (
        "Hey! I'm using StockPulz — a personal AI stock advisor that sends daily stock & crypto picks, "
        "price alerts, and weekly performance recaps.\n\nJoin here 👇\n" + bot_link
    )
    return jsonify({"ok": True, "url": bot_link, "text": share_text})


_earnings_cache: dict = {"data": None, "date": ""}   # process-lifetime date-keyed cache


@app.route("/api/miniapp/earnings")
def miniapp_earnings():
    """Return upcoming earnings for the user's watchlist tickers.

    Uses a single bulk Finnhub calendar call (one HTTP request for all tickers)
    and caches the full calendar per calendar-date so repeat loads are instant.
    """
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    raw = request.args.get("tickers", "")
    tickers = [t.strip().upper() for t in raw.split(",") if t.strip()]
    if not tickers:
        return jsonify({"ok": True, "earnings": []})

    from datetime import date, timedelta
    import requests as _req
    finnhub_key = os.environ.get("FINNHUB_API_KEY", "")
    today    = date.today()
    today_s  = today.isoformat()
    end_date = today + timedelta(days=90)

    # ── Serve from cache if same calendar day ────────────────────────────────
    if _earnings_cache["date"] == today_s and _earnings_cache["data"] is not None:
        calendar = _earnings_cache["data"]
    else:
        calendar = {}   # symbol → event dict
        if finnhub_key:
            try:
                # ONE bulk call — no symbol filter, returns every company's next event
                r = _req.get(
                    "https://finnhub.io/api/v1/calendar/earnings",
                    params={"from": today_s, "to": end_date.isoformat(), "token": finnhub_key},
                    timeout=10,
                )
                if r.ok:
                    for ev in r.json().get("earningsCalendar", []):
                        sym = (ev.get("symbol") or "").upper()
                        if not sym:
                            continue
                        # Keep only the earliest event per ticker
                        if sym not in calendar:
                            calendar[sym] = ev
            except Exception as exc:
                print(f"[earnings] Finnhub bulk fetch failed: {exc}")
        _earnings_cache["data"] = calendar
        _earnings_cache["date"] = today_s

    # ── Filter down to the user's tickers ────────────────────────────────────
    results = []
    ticker_set = set(tickers[:20])
    for ticker in ticker_set:
        try:
            ev = calendar.get(ticker)
            if ev:
                ed_str = ev.get("date", "")
                if not ed_str:
                    continue
                ed_date    = date.fromisoformat(ed_str)
                days_until = (ed_date - today).days
                if days_until < -1 or days_until > 90:
                    continue
                hour       = (ev.get("hour") or "").lower()
                timing_str = "Before open" if hour == "bmo" else "After close" if hour == "amc" else ""
                eps_est    = ev.get("epsEstimate")
                eps_act    = ev.get("epsActual")
                rev_est    = ev.get("revenueEstimate")
                results.append({
                    "ticker":       ticker,
                    "date":         ed_date.strftime("%b %d"),
                    "days_until":   max(0, days_until),
                    "timing":       timing_str,
                    "eps_estimate": round(eps_est, 2) if eps_est is not None else None,
                    "eps_actual":   round(eps_act, 2) if eps_act is not None else None,
                    "rev_estimate": int(rev_est) if rev_est else None,
                })
                continue

            # Finnhub returned nothing for this ticker — yfinance fallback
            import yfinance as yf
            from datetime import datetime as _dt
            info = yf.Ticker(ticker).fast_info
            ed   = getattr(info, "earnings_date", None)
            if ed is None:
                full_info = yf.Ticker(ticker).info
                ed = full_info.get("earningsTimestamp") or full_info.get("earningsDate")
            if ed:
                ed_date = _dt.utcfromtimestamp(ed).date() if isinstance(ed, (int, float)) \
                          else _dt.fromisoformat(str(ed)).date()
                days_until = (ed_date - today).days
                if -1 <= days_until <= 90:
                    results.append({
                        "ticker": ticker, "date": ed_date.strftime("%b %d"),
                        "days_until": max(0, days_until), "timing": "",
                        "eps_estimate": None, "eps_actual": None, "rev_estimate": None,
                    })
        except Exception:
            pass

    results.sort(key=lambda x: x["days_until"])

    # ── Enrich with analyst consensus (parallel yfinance, small set) ─────────
    if results:
        import yfinance as _yf_e
        import concurrent.futures as _cf_e

        def _fetch_analyst(sym):
            try:
                inf = _yf_e.Ticker(sym).info or {}
                rating = inf.get("recommendationKey") or ""
                target = inf.get("targetMeanPrice")
                count  = inf.get("numberOfAnalystOpinions")
                name   = inf.get("shortName") or ""
                # cache name while we have it
                _quote_cache[f"__name_{sym}"] = {"v": name, "ts": time.time()}
                return sym, {
                    "analyst_rating": rating,
                    "analyst_target": round(target, 2) if target else None,
                    "analyst_count":  int(count) if count else None,
                    "name":           name,
                }
            except Exception:
                return sym, {}

        analyst_map = {}
        with _cf_e.ThreadPoolExecutor(max_workers=5) as pool:
            for sym, ad in pool.map(_fetch_analyst, [r["ticker"] for r in results]):
                analyst_map[sym] = ad

        for r in results:
            ad = analyst_map.get(r["ticker"], {})
            r["analyst_rating"] = ad.get("analyst_rating", "")
            r["analyst_target"] = ad.get("analyst_target")
            r["analyst_count"]  = ad.get("analyst_count")
            r["name"]           = ad.get("name", "")

    return jsonify({"ok": True, "earnings": results})


def _load_watchlist(chat_id) -> list:
    """
    Single source of truth for a user's watchlist. Returns the de-duped union of
    the trade-log store (the one the big-move monitor reads) and any legacy
    user_config entries — so a ticker added via the Settings tab (config) and one
    added via the Watch tab (trade_log) both appear everywhere. Order-preserving.
    """
    from config_manager import load_user_trade_log, get_user_config
    seen, out = set(), []
    try:
        sources = [load_user_trade_log(chat_id).get("watchlist", []) or [],
                   get_user_config(chat_id).get("watchlist", []) or []]
    except Exception:
        sources = [load_user_trade_log(chat_id).get("watchlist", []) or []]
    for src in sources:
        for t in src:
            u = (t or "").upper()
            if u and u not in seen:
                seen.add(u); out.append(u)
    return out


def _save_watchlist(chat_id, tickers: list) -> list:
    """
    Write the watchlist to BOTH stores so the Watch tab (trade_log) and the
    Settings tab (user_config) never diverge. trade_log is the monitored source;
    user_config is mirrored so legacy readers stay consistent. Returns the
    cleaned list actually stored.
    """
    from config_manager import (mutate_user_trade_log,
                                 get_user_config, save_user_config)
    clean, seen = [], set()
    for t in tickers:
        u = (t or "").upper()
        if u and u not in seen:
            seen.add(u); clean.append(u)

    def _mut(log):
        log = log or {"open": [], "closed": [], "watchlist": []}
        log["watchlist"] = clean
        return log, None

    mutate_user_trade_log(chat_id, _mut)
    try:
        ucfg = get_user_config(chat_id)
        ucfg["watchlist"] = clean
        save_user_config(chat_id, ucfg)
    except Exception as exc:
        print(f"[webhook] watchlist config mirror failed (non-critical): {exc}")
    return clean


@app.route("/api/miniapp/watchlist")
def miniapp_watchlist():
    """Return user's watchlist tickers with asset_type classification."""
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from price_checker import _SYMBOL_TO_CG_ID
    tickers = _load_watchlist(chat_id)
    _crypto_syms = {s.upper() for s in _SYMBOL_TO_CG_ID}
    asset_types  = {t: ("crypto" if t.upper() in _crypto_syms else "stock") for t in tickers}
    return jsonify({"ok": True, "tickers": tickers, "asset_types": asset_types})


@app.route("/api/miniapp/sparkline/<ticker>")
def miniapp_sparkline(ticker: str):
    """Return closing prices for a sparkline chart. period query param: 7d (default) or 30d."""
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    ticker = ticker.strip().upper()
    from flask import request as _req
    period = _req.args.get("period", "7d")
    if period not in ("7d", "1mo", "3mo"):
        period = "7d"
    max_bars = {"7d": 7, "1mo": 30, "3mo": 90}.get(period, 7)
    try:
        import yfinance as _yf
        from price_checker import yf_symbol
        yf_sym = yf_symbol(ticker)
        hist = _yf.Ticker(yf_sym).history(period=period, interval="1d", auto_adjust=True)
        closes = [round(float(v), 4) for v in hist["Close"].dropna().tolist()[-max_bars:]]
        return jsonify({"ticker": ticker, "closes": closes, "period": period})
    except Exception as exc:
        return jsonify({"error": str(exc), "closes": []}), 200


@app.route("/api/miniapp/watchlist/add", methods=["POST"])
def miniapp_watchlist_add():
    """Add a ticker to the user's watchlist.
    Resolves company names (e.g. 'AMAZON' → 'AMZN') before storing.
    """
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from config_manager import load_user_trade_log
    body   = request.get_json(silent=True) or {}
    ticker = (body.get("ticker") or "").strip().upper()
    if not ticker: return jsonify({"error": "ticker required"}), 400

    # Resolve company names → ticker symbol.
    # Heuristic: tickers are 1–5 uppercase chars; anything longer is likely a
    # company name (e.g. "AMAZON" → "AMZN", "COSTCO" → "COST") even if yfinance
    # accidentally returns a price for it from some other symbol.
    from price_alert_manager import _current_price, _CRYPTO_SYMBOLS as _ALERT_CRYPTO_SET
    likely_name = len(ticker) > 5
    if likely_name or _current_price(ticker) is None:
        # 1. Try stock name resolver
        try:
            from cmd_helpers import _resolve_ticker_candidates
            candidates = _resolve_ticker_candidates(ticker)
            if candidates:
                resolved = candidates[0]["ticker"].upper()
                if resolved != ticker and _current_price(resolved) is not None:
                    ticker = resolved
        except Exception:
            pass
    if _current_price(ticker) is None:
        # 2. Try dynamic crypto name resolution via CoinGecko search
        crypto_sym = _resolve_crypto_name_dynamic(ticker)
        if crypto_sym and _current_price(crypto_sym) is not None:
            ticker = crypto_sym

    watchlist = _load_watchlist(chat_id)
    if ticker in watchlist:
        return jsonify({"ok": False, "error": f"{ticker} already on watchlist"}), 200
    watchlist = _save_watchlist(chat_id, watchlist + [ticker])
    return jsonify({"ok": True, "ticker": ticker, "count": len(watchlist)})


@app.route("/api/miniapp/watchlist/remove", methods=["POST"])
def miniapp_watchlist_remove():
    """Remove a ticker from the user's watchlist."""
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from config_manager import load_user_trade_log
    body   = request.get_json(silent=True) or {}
    ticker = (body.get("ticker") or "").strip().upper()
    if not ticker: return jsonify({"error": "ticker required"}), 400
    watchlist = _save_watchlist(chat_id, [t for t in _load_watchlist(chat_id) if t != ticker])
    return jsonify({"ok": True, "ticker": ticker, "count": len(watchlist)})


@app.route("/api/miniapp/status")
def miniapp_status():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from config_manager import get_config, get_user_config
    import pytz
    from datetime import datetime, timedelta

    global_cfg = get_config()
    user_cfg   = get_user_config(chat_id)

    bot_active  = bool(global_cfg.get("enabled", True))
    pick_active = not bool(user_cfg.get("paused", False))

    # Compute next scheduled event (ET)
    ET  = pytz.timezone("America/New_York")
    now = datetime.now(ET)
    schedule = [
        ("Morning picks",         7,  0),   # 7:00 AM ET (11:00 UTC cron) — matches SCHED
        ("10:30 AM confirmation", 10, 30),
        ("3:30 PM close check",   15, 30),
    ]
    next_event = None
    min_mins   = None
    for name, h, m in schedule:
        candidate = now.replace(hour=h, minute=m, second=0, microsecond=0)
        for days in range(8):
            t = candidate + timedelta(days=days)
            if t > now and t.weekday() < 5:
                mins = int((t - now).total_seconds() / 60)
                if min_mins is None or mins < min_mins:
                    min_mins   = mins
                    next_event = {"name": name, "time": strftime_portable(t, "%-I:%M %p ET"), "mins": mins}
                break

    return jsonify({
        "ok":          True,
        "bot_active":  bot_active,
        "pick_active": pick_active,
        "next_event":  next_event,
    })


# Fast company-name → ticker map (no Haiku needed)
# In-memory cache for dynamically resolved crypto names (lives until restart)
_resolved_crypto_cache: dict = {}


def _resolve_crypto_name_dynamic(query: str) -> str | None:
    """Search CoinGecko for a crypto name/symbol and return the ticker symbol.
    Results are cached in _resolved_crypto_cache for the process lifetime."""
    key = query.upper().strip()
    if key in _resolved_crypto_cache:
        return _resolved_crypto_cache[key]
    try:
        import requests as _req
        resp = _req.get(
            "https://api.coingecko.com/api/v3/search",
            params={"query": query},
            timeout=5,
        )
        resp.raise_for_status()
        coins = resp.json().get("coins", [])
        if coins:
            symbol = coins[0]["symbol"].upper()
            _resolved_crypto_cache[key] = symbol
            return symbol
    except Exception:
        pass
    return None


_NAME_TO_TICKER = {
    "NVIDIA": "NVDA", "NVIDEA": "NVDA", "NVDIA": "NVDA",
    "APPLE": "AAPL",
    "MICROSOFT": "MSFT",
    "AMAZON": "AMZN",
    "GOOGLE": "GOOGL", "ALPHABET": "GOOGL",
    "META": "META", "FACEBOOK": "META",
    "TESLA": "TSLA",
    "COSTCO": "COST",
    "WALMART": "WMT",
    "NETFLIX": "NFLX",
    "BERKSHIRE": "BRK-B",
    "JPMORGAN": "JPM", "JP MORGAN": "JPM",
    "VISA": "V",
    "MASTERCARD": "MA",
    "JOHNSON": "JNJ",
    "UNITEDHEALTH": "UNH",
    "EXXON": "XOM", "EXXONMOBIL": "XOM",
    "CHEVRON": "CVX",
    "PROCTER": "PG", "PROCTERGAMBLE": "PG",
    "HOME DEPOT": "HD", "HOMEDEPOT": "HD",
    "ABBVIE": "ABBV",
    "BROADCOM": "AVGO",
    "SALESFORCE": "CRM",
    "ORACLE": "ORCL",
    "AMD": "AMD", "ADVANCED MICRO": "AMD",
    "INTEL": "INTC",
    "QUALCOMM": "QCOM",
    "ADOBE": "ADBE",
    "PAYPAL": "PYPL",
    "COINBASE": "COIN",
    "PALANTIR": "PLTR",
    "SNOWFLAKE": "SNOW",
    "UBER": "UBER",
    "AIRBNB": "ABNB",
    "SHOPIFY": "SHOP",
    "SPOTIFY": "SPOT",
    "PINTEREST": "PINS",
    "SNAP": "SNAP",
    "TWITTER": "X",
    "ROBINHOOD": "HOOD",
    "RIVIAN": "RIVN",
    "LUCID": "LCID",
    "NIO": "NIO",
    "BAIDU": "BIDU",
    "ALIBABA": "BABA",
    # Crypto name aliases
    "BITCOIN": "BTC",
    "ETHEREUM": "ETH", "ETHER": "ETH",
    "SOLANA": "SOL",
    "DOGECOIN": "DOGE", "DOGE COIN": "DOGE",
    "SHIBA": "SHIB", "SHIBAINUOIN": "SHIB", "SHIBAINU": "SHIB",
    "CARDANO": "ADA",
    "RIPPLE": "XRP",
    "POLKADOT": "DOT",
    "AVALANCHE": "AVAX",
    "CHAINLINK": "LINK",
    "POLYGON": "MATIC", "MATIC": "MATIC",
    "PEPE": "PEPE",
    "BONK": "BONK",
    "WORLDCOIN": "WLD",
}

def _resolve_watchlist_ticker(raw: str) -> str:
    """Resolve company names to tickers without Haiku. Returns uppercased ticker."""
    upper = raw.strip().upper().replace(" ", "").replace(".", "").replace("-", "")
    # Direct name lookup
    if upper in _NAME_TO_TICKER:
        return _NAME_TO_TICKER[upper]
    # Already looks like a ticker (≤6 chars, all alphanum) — trust it
    return raw.strip().upper()


@app.route("/api/miniapp/update_watchlist", methods=["POST"])
def miniapp_update_watchlist():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    body    = request.get_json(silent=True) or {}
    # action: "add" | "remove" | "set"
    action  = body.get("action", "set")
    ticker  = (body.get("ticker") or "").strip().upper()
    tickers = body.get("tickers")   # for "set" action

    added_as = ticker
    current = _load_watchlist(chat_id)   # unified store (trade_log ∪ config)
    if action == "add" and ticker:
        # Resolve company name → ticker (e.g. COSTCO → COST, NVIDEA → NVDA)
        resolved = _resolve_watchlist_ticker(ticker)
        added_as = resolved
        if resolved not in current:
            current = current + [resolved]
    elif action == "remove" and ticker:
        current = [t for t in current if t != ticker]
    elif action == "set" and isinstance(tickers, list):
        current = [_resolve_watchlist_ticker(t) for t in tickers if t.strip()]

    current = _save_watchlist(chat_id, current)
    return jsonify({"ok": True, "watchlist": current, "added_as": added_as})


@app.route("/api/miniapp/update_exclusions", methods=["POST"])
def miniapp_update_exclusions():
    chat_id = _miniapp_auth()
    if not chat_id: return jsonify({"error": "unauthorised"}), 403
    from config_manager import get_user_config, save_user_config
    body    = request.get_json(silent=True) or {}
    ucfg    = get_user_config(chat_id)
    action  = body.get("action", "set")
    sector  = (body.get("sector") or "").strip()
    sectors = body.get("sectors")

    current = ucfg.get("excluded_sectors", [])
    if action == "add" and sector:
        if sector not in current:
            current = current + [sector]
    elif action == "remove" and sector:
        current = [s for s in current if s != sector]
    elif action == "set" and isinstance(sectors, list):
        current = sectors

    ucfg["excluded_sectors"] = current
    save_user_config(chat_id, ucfg)
    return jsonify({"ok": True, "excluded_sectors": current})


@app.route("/api/miniapp/paper_buy", methods=["POST"])
def miniapp_paper_buy():
    """Buy a paper position from the mini app."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403
    body   = request.get_json(silent=True) or {}
    ticker = (body.get("ticker") or "").strip().upper()
    shares = body.get("shares")
    price  = body.get("price")        # optional override; None = use live price
    stop_loss    = body.get("stop_loss")
    target_price = body.get("target_price")
    if not ticker:
        return jsonify({"error": "ticker required"}), 400
    if shares is not None:
        try:
            shares = float(shares)
            if shares <= 0:
                raise ValueError
        except (TypeError, ValueError):
            return jsonify({"error": "shares must be a positive number"}), 400
    else:
        shares = 1.0  # default to 1 unit when not provided
    if price is not None:
        try:   price = float(price)
        except (TypeError, ValueError): price = None
    if stop_loss is not None:
        try:   stop_loss = float(stop_loss)
        except (TypeError, ValueError): stop_loss = None
    if target_price is not None:
        try:   target_price = float(target_price)
        except (TypeError, ValueError): target_price = None
    from paper_trader import paper_buy
    try:
        msg = paper_buy(ticker, shares, chat_id, price=price,
                        stop_loss=stop_loss, target_price=target_price)
        ok  = not msg.startswith("❌")
        return jsonify({"ok": ok, "message": msg})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/miniapp/paper_sell", methods=["POST"])
def miniapp_paper_sell():
    """Sell (close) a paper position from the mini app."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403
    body   = request.get_json(silent=True) or {}
    ticker = (body.get("ticker") or "").strip().upper()
    shares = body.get("shares")   # None = sell all
    if not ticker:
        return jsonify({"error": "ticker required"}), 400
    if shares is not None:
        try:
            shares = float(shares)
            if shares <= 0:
                raise ValueError
        except (TypeError, ValueError):
            return jsonify({"error": "shares must be a positive number"}), 400
    from paper_trader import paper_sell
    try:
        msg = paper_sell(ticker, chat_id, shares=shares)
        ok  = not msg.startswith("❌")
        return jsonify({"ok": ok, "message": msg})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/miniapp/paper_cancel", methods=["POST"])
def miniapp_paper_cancel():
    """Remove a paper position without recording it as a sale (cash refunded)."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403
    body   = request.get_json(silent=True) or {}
    ticker = (body.get("ticker") or "").strip().upper()
    if not ticker:
        return jsonify({"error": "ticker required"}), 400
    from paper_trader import paper_cancel
    try:
        msg = paper_cancel(ticker, chat_id)
        return jsonify({"ok": True, "message": msg})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/miniapp/paper_add_cash", methods=["POST"])
def miniapp_paper_add_cash():
    """Add cash to the user's paper portfolio."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403
    body   = request.get_json(silent=True) or {}
    amount = body.get("amount")
    if amount is None:
        return jsonify({"error": "amount required"}), 400
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return jsonify({"error": "invalid amount"}), 400
    if amount <= 0:
        return jsonify({"error": "amount must be > 0"}), 400
    from paper_trader import paper_add_cash
    try:
        msg = paper_add_cash(amount, chat_id)
        return jsonify({"ok": True, "message": msg})
    except Exception as e:
        return jsonify({"error": str(e)}), 500




@app.route("/api/miniapp/paper_reset", methods=["POST"])
def miniapp_paper_reset():
    """Reset the user's paper portfolio to $10,000 with no positions."""
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403
    from paper_trader import paper_reset
    try:
        paper_reset(chat_id)
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def _backtest_fetch_prices(ticker: str) -> tuple[list, list]:
    """
    Fetch 1-year daily price history for a ticker.
    Tries yfinance first; falls back to CoinGecko for crypto tickers
    that yfinance doesn't cover (e.g. HYPE, ASTER, LAB).
    Returns (dates, closes) — both empty lists if nothing found.
    """
    import yfinance as yf

    # ── Try yfinance (stocks + major crypto like BTC-USD) ─────────────────────
    # 🔴 This used to try the BARE symbol first. Bare "BTC" IS a Yahoo symbol —
    # an unrelated instrument at ~$30 (measured 2026-11-15) — so it "succeeded",
    # and the past-date Log Position path (close_on_date) priced a BTC buy about
    # 2,000x too low, as did the crypto pick backtest. A known coin now asks for
    # its own Yahoo symbol ONLY; anything else keeps bare-then-`-USD`.
    from price_checker import CRYPTO_SYMBOLS as _CRYPTO, yf_symbol
    syms = ([yf_symbol(ticker)] if ticker.upper() in _CRYPTO
            else [ticker, yf_symbol(ticker, crypto=True)])
    for sym in syms:
        try:
            hist = yf.Ticker(sym).history(period="1y")
            if not hist.empty:
                prices = hist["Close"].dropna()
                dates  = [d.strftime("%Y-%m-%d") for d in prices.index]
                closes = [round(float(p), 4) for p in prices.values]
                if dates:
                    return dates, closes
        except Exception:
            pass

    # ── Fall back to CoinGecko for exotic crypto ──────────────────────────────
    try:
        # Step 1: search for the coin ID by symbol
        search_url = "https://api.coingecko.com/api/v3/search"
        sr = requests.get(search_url, params={"query": ticker}, timeout=10)
        if sr.ok:
            coins = sr.json().get("coins", [])
            # Find best match: symbol matches exactly (case-insensitive)
            coin_id = None
            for c in coins[:10]:
                if c.get("symbol", "").upper() == ticker:
                    coin_id = c["id"]
                    break
            if coin_id:
                # Step 2: fetch 365 days of daily prices
                chart_url = f"https://api.coingecko.com/api/v3/coins/{coin_id}/market_chart"
                cr = requests.get(chart_url,
                                  params={"vs_currency": "usd", "days": "365", "interval": "daily"},
                                  timeout=15)
                if cr.ok:
                    pts = cr.json().get("prices", [])  # [[timestamp_ms, price], ...]
                    if pts:
                        from datetime import datetime as _dt
                        dates  = [_dt.utcfromtimestamp(p[0] / 1000).strftime("%Y-%m-%d") for p in pts]
                        closes = [round(float(p[1]), 6) for p in pts]
                        return dates, closes
    except Exception:
        pass

    return [], []


@app.route("/api/miniapp/close_on_date", methods=["GET"])
def miniapp_close_on_date():
    """
    Return the closing price for a ticker on a given date — or the nearest
    prior trading day for weekends/holidays/gaps.

    Robinhood does dollar-based investing, so users remember the *total* they
    invested and roughly *when* — not the per-share price or fractional share
    count. Given total + date the Log Position sheet recovers
    entry_price = close(date) and shares = total / close, which powers all the
    %-based P&L and price alerts.

    Query: ?ticker=LRCX&date=YYYY-MM-DD
    Returns: {ok, ticker, price, actual_date, requested_date, is_estimate}
      is_estimate is True when the close came from a prior trading day (weekend/
      holiday) or the requested date predates our 1-year history window.
    """
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    ticker   = (request.args.get("ticker") or "").strip().upper()
    date_str = (request.args.get("date") or "").strip()
    if not ticker:
        return jsonify({"error": "ticker required"}), 400
    if not date_str:
        return jsonify({"error": "date required"}), 400

    from datetime import datetime as _dt, timezone as _tz
    try:
        target = _dt.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return jsonify({"error": "date must be YYYY-MM-DD"}), 400

    if target > _dt.now(_tz.utc).date():
        return jsonify({"error": "date cannot be in the future"}), 400

    dates, closes = _backtest_fetch_prices(ticker)
    if not dates:
        return jsonify({"error": f"No price history for {ticker}"}), 404

    # dates are ascending — walk to the last trading day on or before the target
    chosen_date = chosen_price = None
    for d, c in zip(dates, closes):
        if d <= date_str:
            chosen_date, chosen_price = d, c
        else:
            break

    if chosen_price is None:
        # target predates our 1-year window → use the earliest close we have
        chosen_date, chosen_price = dates[0], closes[0]

    return jsonify({
        "ok": True,
        "ticker": ticker,
        "price": chosen_price,
        "actual_date": chosen_date,
        "requested_date": date_str,
        "is_estimate": chosen_date != date_str,
    })


@app.route("/api/miniapp/backtest_pick", methods=["GET"])
def miniapp_backtest_pick():
    """
    Backtest a specific pick: given ticker + entry/stop/target,
    simulate how it would have performed over the past year.
    Returns win/loss stats + daily price history for charting.
    """
    chat_id = _miniapp_auth()
    if not chat_id:
        return jsonify({"error": "unauthorised"}), 403

    ticker = (request.args.get("ticker") or "").strip().upper()
    if not ticker:
        return jsonify({"error": "ticker required"}), 400

    try:
        entry  = float(request.args.get("entry",  0) or 0)
        stop   = float(request.args.get("stop",   0) or 0)
        target = float(request.args.get("target", 0) or 0)
    except (TypeError, ValueError):
        return jsonify({"error": "invalid levels"}), 400

    try:
        dates, closes = _backtest_fetch_prices(ticker)
        if not dates:
            return jsonify({"error": f"No historical data found for {ticker}"}), 404

        # Simulate entries: for each day in the past year where price was
        # within 2% of the entry, measure whether target or stop was hit first.
        wins = losses = skipped = 0
        avg_days_to_exit = []

        if entry > 0 and (stop > 0 or target > 0):
            prices_list = closes
            n = len(prices_list)
            i = 0
            # NON-OVERLAPPING trades: each entry near the level starts ONE trade,
            # then we skip past its exit so consecutive days of the SAME setup
            # aren't re-counted. Previously every day within 2% of entry started a
            # separate sim, so a stock that hovered near entry for 10 days inflated
            # N ~10x — making win rates look far more statistically robust than the
            # handful of independent setups behind them (e.g. AMBA showed 0/21 that
            # was really ~5 distinct episodes).
            while i < n:
                if abs(prices_list[i] - entry) / entry > 0.02:
                    i += 1
                    continue
                hit_target = hit_stop = False
                exit_idx = min(i + 60, n) - 1     # default: no exit within window
                for j in range(i + 1, min(i + 60, n)):
                    fwd = prices_list[j]
                    if target > 0 and fwd >= target:
                        hit_target = True; exit_idx = j; break
                    if stop > 0 and fwd <= stop:
                        hit_stop = True; exit_idx = j; break
                days_held = exit_idx - i
                if hit_target:
                    wins += 1
                    avg_days_to_exit.append(days_held)
                elif hit_stop:
                    losses += 1
                    avg_days_to_exit.append(days_held)
                else:
                    skipped += 1
                i = exit_idx + 1                  # resume after this trade's exit

        total_sims = wins + losses
        win_rate   = round(wins / total_sims * 100, 1) if total_sims > 0 else None
        avg_hold   = round(sum(avg_days_to_exit) / len(avg_days_to_exit), 1) if avg_days_to_exit else None

        # Risk/reward ratio
        rr = round((target - entry) / (entry - stop), 2) if (entry > 0 and stop > 0 and target > 0 and entry > stop) else None

        return jsonify({
            "ticker":      ticker,
            "entry":       entry,
            "stop":        stop,
            "target":      target,
            "wins":        wins,
            "losses":      losses,
            "skipped":     skipped,
            "win_rate":    win_rate,
            "avg_hold_days": avg_hold,
            "risk_reward": rr,
            "prices":      closes,
            "dates":       dates,
            "current_price": closes[-1] if closes else None,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── CLI webhook registration ──────────────────────────────────────────────────

if __name__ == "__main__":
    if "--set-webhook" in sys.argv:
        idx = sys.argv.index("--set-webhook")
        url = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else ""
        if not url:
            print("Usage: python webhook.py --set-webhook https://your-app.onrender.com/webhook")
            sys.exit(1)
        success = set_webhook(url)
        sys.exit(0 if success else 1)

    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
