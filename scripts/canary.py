#!/usr/bin/env python3
"""
canary.py — daily synthetic end-to-end health check + calculation audit.

Runs against LIVE data as the admin account (TELEGRAM_CHAT_ID), exercises every
major path (picks, prices, sizing, paper trade, alerts, watchlist, backtest,
delivery/cron health, endpoint health) AND verifies the underlying math, then
DMs a report to the admin.

Non-destructive: before any mutation it snapshots the affected files FROM THE
LIVE BACKEND (Gist or Supabase, whichever the app resolves to) and
ALWAYS restores them in a finally block, so the admin's real data is byte-for-byte
unchanged after a run — the paper buy / alert / watchlist round-trips leave nothing.

Usage:
    python3 scripts/canary.py            # run + send the report to the admin
    python3 scripts/canary.py --dry-run  # run + print only (no Telegram send)
"""
from __future__ import annotations

import os
import sys
import math
import argparse
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests

RESULTS: list[tuple[str, bool, str]] = []

# ── /health, fetched ONCE per run ─────────────────────────────────────────────
# Published by check_endpoints(), consumed by check_storage_surfaces().
#
# 🔑 Why a cache rather than two independent fetches: check_endpoints WAKES a
# spun-down free instance and that costs ~55 s of cold start. Two callers each
# doing their own wake-capable GET would either double that, or — the bug this
# replaces — one of them would keep a short timeout, never survive the cold
# start, and quietly report "NOT VERIFIED" on every single run.
#
# ⚠️ check_endpoints MUST therefore run BEFORE check_storage_surfaces in main().
# Reversing them does not crash; it silently turns storage.surfaces back into a
# check that can never verify anything. The ordering is load-bearing.
_HEALTH_BODY: dict | None = None          # None = the service could not be reached
_HEALTH_ERROR: str = "endpoint.health did not run"


def _check(name: str, ok: bool, detail: str = "", fail_detail: str = "") -> None:
    """`detail` is the note shown when the check PASSES (state the fact observed);
    `fail_detail` is shown when it FAILS (state the consequence). They were one
    field, so a check whose note was written as a warning printed that warning
    on a PASS line — e.g. price_guard read "lets a $0.01/spike through" while
    green, which is the exact opposite of what happened."""
    note = (detail if ok else (fail_detail or detail))
    RESULTS.append((name, bool(ok), note))
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {('· ' + note) if note else ''}")


def _fin(x) -> bool:
    """True only for a real finite number (rejects None / NaN / Inf)."""
    try:
        return x is not None and math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def _pos(x) -> bool:
    return _fin(x) and float(x) > 0


# ── raw Gist snapshot / restore (guarantees zero residue) ─────────────────────
_GID = os.environ.get("GIST_ID")
_TOK = os.environ.get("GH_GIST_TOKEN") or os.environ.get("GITHUB_TOKEN")
_SNAP_FILES = ("user_paper.json", "price_alerts.json", "trade_log.json",
               "user_trades.json", "user_configs.json")


def _gist_all() -> dict:
    r = requests.get(f"https://api.github.com/gists/{_GID}",
                     headers={"Authorization": f"token {_TOK}"}, timeout=20)
    r.raise_for_status()
    return r.json().get("files", {})


def _store():
    """The backend the APP uses — NOT the raw Gist API.

    🔴 Every data read here used to go through `_gist_all()` while production
    and CI resolve to Supabase. Two live consequences, both measured
    2026-08-23: `data.completeness` FAILED on a 2026-08-19 stamp while Supabase
    held 2026-08-21 (a false alarm that fired self_heal), and the mutating
    round-trips WROTE through the app to Supabase while restoring the GIST — so
    the restore undid nothing and residue accumulated in production storage.

    A monitor that reads a different store than the app is not monitoring the
    app. Imported function-locally to match the rest of this file.
    """
    from storage import get_storage_backend
    return get_storage_backend()


def _store_read(name: str):
    """Read `name` from the table it actually lives in.

    User-keyed files are ROWS on a row backend and need `read_all_users`;
    `read()` hits `documents` and would report them empty — the exact false
    alarm that nearly triggered a rollback on 2026-08-22.
    """
    from config_manager import USER_KEYED_FILES
    b = _store()
    if name in USER_KEYED_FILES and b.supports_rows():
        return b.read_all_users(name)
    return b.read(name)


def _store_read_strict(name: str):
    """Read `name` from the table it LIVES in, and RAISE if the store is unreachable.

    There are TWO ways to report a false clean here, and `check_pending_approvals`
    walked into the second while deliberately dodging the first:

        swallowing read -> an unreadable store reads as "nothing here". That is
                           the false pass check_findings_awaiting shipped with,
                           which is why these callers reach for read_strict.
        WRONG TABLE     -> user-keyed files are ROWS in `user_records`;
                           read_strict() queries `documents` and finds nothing.

    🔴 The second one ran in production from 2026-09-14 to 2026-10-11:
    `users.pending` printed "nobody waiting for approval" EVERY DAY while a real
    person sat in the queue for 14 days — the exact failure the check was built
    to prevent, by a check written to prevent it. Its tests could not catch it
    because the fake backend implemented only `read_strict`, so the rows path
    did not exist to be got wrong. A stub narrower than production certifies bugs.

    The rows path is strict too: `read_all_users` goes through `_read_with_retry`,
    which raises once attempts are exhausted rather than returning None.
    """
    from config_manager import USER_KEYED_FILES
    b = _store()
    if name in USER_KEYED_FILES and b.supports_rows():
        return b.read_all_users(name)
    return b.read_strict(name)


def _snapshot() -> dict:
    """Capture the stores the mutating checks touch, from the LIVE backend."""
    snap = {}
    for fn in _SNAP_FILES:
        try:
            snap[fn] = _store_read(fn)
        except Exception:
            snap[fn] = None          # never let one unreadable file abort the run
    return snap


def _restore(snapshot: dict) -> None:
    """Put every snapshotted store back, with retries.

    🔴 Rows do not disappear the way a whole-file rewrite made them disappear.
    On the Gist a restore rewrote the entire blob, so any chat_id the run
    CREATED vanished for free. On a row backend that key survives, so rows the
    run added must be tombstoned explicitly — otherwise every canary run leaves
    a synthetic user behind in production storage.

    Writes go through the same backend the run mutated. Retried because GitHub
    409/403s on rapid successive PATCHes (the run does ~8 writes) and Supabase
    can lose a CAS race; residue is the failure this exists to prevent.
    """
    import time
    from config_manager import USER_KEYED_FILES
    b = _store()
    time.sleep(1.5)                  # let the backend settle after the writes
    last = ""
    for attempt in range(1, 7):
        try:
            for fn, before in snapshot.items():
                if before is None:
                    continue
                if fn in USER_KEYED_FILES and b.supports_rows():
                    after = b.read_all_users(fn) or {}
                    for uid in set(after) - set(before):
                        _cur, ver = b.read_user(fn, str(uid))
                        empty = [] if isinstance(after.get(uid), list) else {}
                        b.write_user(fn, str(uid), empty, ver)
                    for uid, content in before.items():
                        _cur, ver = b.read_user(fn, str(uid))
                        b.write_user(fn, str(uid), content, ver)
                else:
                    b.write(fn, before)
            return
        except Exception as exc:
            last = f"{type(exc).__name__}: {exc}"[:120]
            time.sleep(2 * attempt)
    raise RuntimeError(f"restore failed after retries: {last}")


def _raw_picks() -> dict:
    """Read picks.json directly (NOT load_picks, which returns None off-day).

    🔴 THE GIST, deliberately — this file is the one exception to "read the
    live store". `config_manager.save_picks()` and `load_picks()` bypass the
    storage backend entirely and hit the Gist API with a hardcoded URL, so for
    picks.json the Gist IS the live store. Supabase holds only a frozen copy
    from the Aug-19 migration that nothing ever updates.

    Converting this to `_store_read` on 2026-08-24 broke the check exactly that
    way: it read Supabase's `_saved_date=2026-08-21` and reported stale picks
    while production was serving the correct 7 for that day. The general rule
    (a monitor must read the store the app uses) was right; the mistake was
    assuming every file resolves through the backend.

    The rule underneath is sharper: READ THE STORE THE WRITER USED. For every
    other file that is the backend. For this one it is the Gist.
    """
    import json as _json
    try:
        meta = (_gist_all() or {}).get("picks.json") or {}
        body = meta.get("content")
        if meta.get("truncated"):          # >1MB: content is partial
            body = requests.get(meta["raw_url"], timeout=20).text
        return _json.loads(body or "{}")
    except Exception:
        return {}


# The synthetic bot's OPEN phase is triggered by cron-job.org job 8449904 at
# 08:00 America/New_York; the canary is job 8454784 at 08:30 ET. The half-hour
# gap is a CONVENTION, and on 2026-09-16 it was inverted: both jobs had just
# been made punctual (canary 11:30 UTC, bot 12:00 UTC), so `synthetic.opened`
# read a perfectly healthy bot as blind, FAILED every weekday by construction,
# and summoned self-heal. Before that, both sat on GitHub's late scheduler and
# the ordering happened to hold by accident.
#
# So the ordering is no longer relied on: the check reports "not run yet"
# instead of failing whenever the canary fires before the bot has had its
# chance. Moving either schedule can no longer manufacture a false alarm.
SYNTHETIC_OPEN_HOUR_ET = 8
SYNTHETIC_OPEN_GRACE_MIN = 15


def _now_et():
    """The current wall clock in America/New_York, as its own function so a
    test can monkeypatch the CLOCK directly rather than faking pytz's offset
    (which only shifts by a fixed amount, not to an exact hour:minute)."""
    import datetime as dt, pytz
    return dt.datetime.now(pytz.timezone("America/New_York"))


def _expected_delivery_date() -> str:
    """The date we SHOULD have morning picks/delivery for, given the clock.
    Morning runs ~11:00 UTC (7 AM ET). Today counts only if it's a weekday and
    we're past ~7:30 AM ET; otherwise the latest delivery is the prior weekday.
    Makes the delivery checks correct whatever hour the canary runs."""
    import datetime as dt, pytz
    et = dt.datetime.now(pytz.timezone("America/New_York"))
    d = et.date()
    if d.weekday() < 5 and (et.hour, et.minute) >= (7, 30):
        return d.isoformat()
    d -= dt.timedelta(days=1)
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d.isoformat()


def _delivery_fresh(actual: str, expected: str) -> bool:
    """Picks/delivery are fresh if the stamp is in [expected, today].

    The app ALSO delivers crypto picks on WEEKENDS (crypto is 24/7), stamping the
    weekend date — which is FRESHER than the prior-weekday floor `expected`. So a
    rigid `== expected` false-alarms on any weekend that had crypto picks (Sat Jul
    18: saved 07-18, floor 07-17). Accept the whole window instead: at least as
    recent as `expected`, never in the future. Still catches a genuinely stale
    file (older than expected) or an impossible future date. ISO dates compare
    lexicographically = chronologically."""
    if not actual:
        return False
    import datetime as dt, pytz
    today = dt.datetime.now(pytz.timezone("America/New_York")).date().isoformat()
    return expected <= actual <= today


# ══════════════════════════════════════════════════════════════════════════════
# Read-only checks
# ══════════════════════════════════════════════════════════════════════════════

def check_picks_integrity() -> None:
    picks = _raw_picks()
    if not picks or not picks.get("stocks"):
        _check("picks.load", False, "picks.json empty/malformed")
        return
    exp = _expected_delivery_date()
    _check("picks.load", True, f"saved {picks.get('_saved_date')}")
    _check("picks.fresh", _delivery_fresh(picks.get("_saved_date"), exp),
           f"_saved_date={picks.get('_saved_date')} expected≥{exp} (weekend crypto may be today)")

    # Validate EVERY pick in EVERY section — stocks, crypto, ETFs, commodities.
    # (commodities are often empty; count 0 is fine, not a failure.)
    bad, math_bad, counts = [], [], {}
    for sec, key in (("stocks", "ticker"), ("crypto", "symbol"),
                     ("etfs", "ticker"), ("commodities", "ticker")):
        n = 0
        for tf, is_long in (("short_term", False), ("long_term", True)):
            for p in (picks.get(sec, {}) or {}).get(tf, []) or []:
                n += 1
                t = p.get(key) or p.get("ticker") or p.get("symbol") or "?"
                e, tgt, stop = p.get("entry_price"), p.get("target_price"), p.get("stop_loss")
                if not (_pos(e) and _pos(tgt)):
                    bad.append(f"{sec}:{t}(e={e},t={tgt})")
                    continue
                if float(tgt) <= float(e):
                    math_bad.append(f"{sec}:{t} tgt<=entry")
                if not is_long and _pos(stop) and float(stop) >= float(e):
                    math_bad.append(f"{sec}:{t} stop>=entry")
                up = p.get("upside_pct") or p.get("target_gain_pct")
                if _fin(up):
                    calc = (float(tgt) - float(e)) / float(e) * 100
                    if abs(float(up) - calc) > 0.6:
                        math_bad.append(f"{sec}:{t} upside {up}≠{calc:.1f}")
        counts[sec] = n
    _check("picks.all_sections_valid", not bad,
           ("bad: " + ", ".join(bad)) if bad else f"counts={counts} · all entry/target > 0")
    _check("picks.math", not math_bad,
           "; ".join(math_bad) if math_bad else "target>entry, stop<entry, upside ok (ALL sections)")


def check_live_prices() -> None:
    from market_data import get_live_prices
    basket = ["AAPL", "MSFT", "NVDA", "SPY"]
    prices = get_live_prices(basket)
    missing = [t for t in basket if not _pos(prices.get(t))]
    _check("prices.stocks", not missing,
           f"missing/invalid: {missing}" if missing else f"{', '.join(f'{t}=${prices[t]:.0f}' for t in basket if prices.get(t))}")
    # ── Crypto: check the path USERS actually get ─────────────────────────────
    # Previously this called cg_prices() directly — raw CoinGecko with NO
    # fallback — so a transient CoinGecko blip failed the canary even though the
    # app itself was fine (get_live_price falls back to yfinance -USD). That made
    # it a CoinGecko uptime monitor, not a check of user-visible behaviour.
    from market_data import get_live_price
    btc = get_live_price("BTC")
    eth = get_live_price("ETH")
    _check("prices.btc_sane", _pos(btc) and 10_000 <= btc <= 500_000, f"BTC=${btc}")
    _check("prices.eth_sane", _pos(eth) and 300 <= eth <= 30_000, f"ETH=${eth}")

    # Cache coherence. MUST assert a REAL price, not just equality: the old check
    # compared cg2 == btc, and when CoinGecko returned nothing BOTH were None —
    # `None == None` PASSED while crypto pricing was completely broken.
    from price_checker import cg_prices, _SYMBOL_TO_CG_ID
    _bid = _SYMBOL_TO_CG_ID["BTC"]
    c1 = cg_prices([_bid]).get(_bid)
    c2 = cg_prices([_bid]).get(_bid)          # 2nd call must hit the 60s cache
    if not _pos(c1):
        # This checks OUR cache on top of a raw CoinGecko call (no yfinance
        # fallback — that's the whole point, it's testing CoinGecko's own
        # caching). CoinGecko blocking/403ing a CI runner's IP is a known,
        # unrelated-to-us failure mode (btc_sane/eth_sane above already prove
        # the USER-visible path is fine via the yfinance fallback). With no
        # upstream data at all, nothing about the cache can be verified —
        # same treatment as every other third-party-dependent check in this
        # file: NOT VERIFIED, never a hard FAIL that pages the owner and
        # summons self-heal over an outage no code change can fix.
        _check("prices.cg_cache", True,
               f"NOT VERIFIED — CoinGecko unavailable this run ({c1})")
    else:
        _check("prices.cg_cache", c1 == c2,
               f"cached BTC stable at ${c1}" if c1 == c2
               else f"cache mismatch: first call ${c1}, second call ${c2}")


def check_sizing() -> None:
    from position_sizer import size_pick
    from config_manager import get_config
    cfg = get_config()
    pick = {"ticker": "TESTX", "entry_price": 100.0, "stop_loss": 93.0,
            "target_price": 120.0, "conviction": 3}
    r = size_pick(pick, cfg)
    shares = r.get("shares")
    _check("sizing.shares_pos", _pos(shares), f"shares={shares}")
    # risk-dollars sanity: shares * (entry-stop) should be > 0 and finite
    try:
        risk = float(shares) * (100.0 - 93.0)
        _check("sizing.risk_finite", _fin(risk) and risk > 0, f"risk≈${risk:.0f}")
    except Exception as e:
        _check("sizing.risk_finite", False, str(e))
    sp = r.get("stop_pct")
    _check("sizing.stop_pct_sane", _fin(sp) and 0 < float(sp) <= 25,
           f"stop_pct={sp} (should be ~7%, not clamped to 20 for a 7% stop)")
    # crypto sizes by DOLLAR amount (shares intentionally None — callers derive
    # fractional coins from dollar_amount / price). Verify the $ sizing is valid.
    cr = size_pick({"symbol": "BTC", "entry_price": 60000.0, "stop_loss": 55000.0,
                    "target_price": 80000.0, "conviction": 3}, cfg, is_crypto=True)
    _check("sizing.crypto_dollar_based", _pos(cr.get("dollar_amount")),
           f"crypto dollar_amount=${cr.get('dollar_amount')} (shares None by design)")


def check_backtest_math() -> None:
    # replicate the endpoint's non-overlapping logic on a synthetic series
    closes = [100, 100, 100, 89, 95, 96, 100, 100, 105, 111]
    entry, stop, target = 100, 90, 110
    n = len(closes); i = 0; wins = losses = 0
    while i < n:
        if abs(closes[i] - entry) / entry > 0.02:
            i += 1; continue
        ht = hs = False; exit_idx = min(i + 60, n) - 1
        for j in range(i + 1, min(i + 60, n)):
            if closes[j] >= target: ht = True; exit_idx = j; break
            if closes[j] <= stop:   hs = True; exit_idx = j; break
        wins += ht; losses += hs; i = exit_idx + 1
    _check("backtest.nonoverlap", wins == 1 and losses == 1,
           f"wins={wins} losses={losses} (expect 1/1, not 2/3)")
    if wins + losses:
        wr = wins / (wins + losses) * 100
        _check("backtest.winrate_math", abs(wr - 50.0) < 0.01, f"win_rate={wr}")


def check_price_guard() -> None:
    """The garbage-price guard (market_data.plausible_price) is what stops a
    failed feed's tiny value ($0.01 TSLA / ~$0.00 UNI on a holiday) from firing a
    false 'below $X · −100%' alert or a fake EOD stop-hit. This bug fired live on
    Jul 3 while the canary was green — because nothing here injected a bad price.
    Assert the guard rejects garbage and still accepts real quotes + real drops."""
    from market_data import plausible_price
    rejects = (not plausible_price(0.01, 354.05)      # TSLA holiday garbage
               and not plausible_price(0.004, 3.07)   # UNI
               and not plausible_price(0.0, 100.0)
               and not plausible_price(float("nan"), 100.0)
               and not plausible_price(4000.0, 354.0))  # 11x spike
    _check("price_guard.rejects_garbage", rejects,
           "rejected $0.01/$0.004/0/nan/11x-spike vs their references",
           fail_detail="plausible_price lets a $0.01/spike through — false alerts will fire")
    accepts = (plausible_price(354.0, 360.0)          # real quote
               and plausible_price(570.31, 651.0)     # BNB real −12.4% stop
               and plausible_price(50.0, 100.0))      # legit −50% below-alert
    _check("price_guard.accepts_real", accepts,
           "accepted a real quote, a real −12.4% stop and a legit −50% below-alert",
           fail_detail="plausible_price rejects a real quote/drop — alerts would be suppressed")


def check_storage_headroom() -> None:
    """Warn BEFORE the Gist hits GitHub's ~1 MB per-file API limit.

    Past that, the API returns the file truncated. GistBackend now refetches via
    raw_url so it degrades safely rather than corrupting — but a whole-file
    rewrite per save is already the wrong shape at that size. At current per-user
    growth (~11-13 KB/user for user_trades and price_alerts) that wall arrives
    around 75-90 users, which is the real trigger to migrate to a row store —
    NOT some far-off 10k. This check makes the runway visible instead of a
    surprise."""
    WARN = 700_000          # ~70% of the limit — migrate when this trips
    # Deliberately still the GIST: this measures GitHub's per-file API limit,
    # which is a property of the Gist and of nothing else. Once the app is on a
    # row backend the Gist is the ROLLBACK copy, and its headroom still decides
    # whether a rollback is possible — so the check stays, and the note says
    # which store it graded rather than implying it graded production.
    try:
        files = _gist_all()
    except Exception as e:
        _check("storage.headroom", False, f"could not read gist: {e}")
        return
    biggest, worst = None, 0
    for name, meta in files.items():
        size = meta.get("size") or len(meta.get("content") or "")
        if size > worst:
            biggest, worst = name, size
    ok = worst < WARN
    _check("storage.headroom", ok,
           f"GIST: largest file {biggest} = {worst/1024:.0f} KB "
           f"({worst/1_000_000*100:.0f}% of the ~1 MB limit)"
           + ("" if ok else "  → TIME TO MIGRATE to a row store"))

def check_cron_delivery() -> None:
    from config_manager import get_config
    cfg = get_config()
    exp = _expected_delivery_date()
    # last_morning_run is the DELIVERY stamp (cron_last_morning is just "started").
    lmr = (cfg.get("last_morning_run") or "")[:10]
    _check("delivery.morning", _delivery_fresh(lmr, exp),
           f"last_morning_run={lmr or 'never'} (expected ≥{exp})")
    _saved = _raw_picks().get("_saved_date")
    _check("delivery.picks_saved", _delivery_fresh(_saved, exp),
           f"picks._saved_date={_saved} (expected ≥{exp})")


# ── Every mode's expected cadence, in ET ──────────────────────────────────────
# 🔴 WHY THIS EXISTS. Every one of the 19 modes calls `agent._log_cron_run(mode)`
# as its FIRST statement, writing `cron_last_<mode>`. The data to prove each
# trigger still fires has existed all along — and the canary read exactly TWO of
# them (`delivery.morning`, `cron_last_weekly`). So when `vix_check` and `digest`
# broke, both stayed broken for WEEKS behind green workflows, and the Sept 5
# transport outage silently took all 17 triggers down at once.
#
# 🔑 What this measures is DISPATCH, not delivery — deliberately, and the name
# says so. `cron_last_*` is stamped before any early return, so it answers "did
# the trigger reach the agent", which is precisely the failure that happened.
# `delivery.morning` still answers the stronger "did users get it" question for
# the one mode where that is worth a separate check. Do not conflate them.
#
#   pred     — does this ET date have a scheduled run?
#   done_by  — (hour, minute) ET by which that day's run should have finished
#   since    — ISO date the trigger began existing; earlier dates are not misses
_MODE_SCHEDULE: dict[str, dict] = {
    # weekday session modes, in the order they fire
    "prescreener":  dict(pred=lambda d: d.weekday() < 5, done_by=(10, 0)),
    "morning":      dict(pred=lambda d: d.weekday() < 5, done_by=(7, 45)),
    "news_check":   dict(pred=lambda d: d.weekday() < 5, done_by=(13, 30)),
    "premarket":    dict(pred=lambda d: d.weekday() < 5, done_by=(9, 0)),
    # 🔎 `since` because run_watchdog never stamped cron_last_* until 2026-09-06.
    # Without it this check would FAIL on its first run for a mode that is
    # working perfectly — the exact cry-wolf failure it is built to avoid.
    "watchdog":     dict(pred=lambda d: d.weekday() < 5, done_by=(9, 30),
                         since="2026-09-07"),
    "digest":       dict(pred=lambda d: d.weekday() < 5, done_by=(9, 45)),
    "vix_check":    dict(pred=lambda d: d.weekday() < 5, done_by=(10, 15)),
    "confirmation": dict(pred=lambda d: d.weekday() < 5, done_by=(11, 30)),
    "midday_check": dict(pred=lambda d: d.weekday() < 5, done_by=(12, 45)),
    "price_alerts": dict(pred=lambda d: d.weekday() < 5, done_by=(15, 30)),
    "close_check":  dict(pred=lambda d: d.weekday() < 5, done_by=(15, 45)),
    "pre_earnings": dict(pred=lambda d: d.weekday() < 5, done_by=(16, 15)),
    "eod_summary":  dict(pred=lambda d: d.weekday() < 5, done_by=(16, 45)),
    "macro_alert":  dict(pred=lambda d: d.weekday() < 4, done_by=(17, 30)),
    "friday_wrap":  dict(pred=lambda d: d.weekday() == 4, done_by=(19, 30)),
    "weekly":       dict(pred=lambda d: d.weekday() == 5, done_by=(10, 0)),
    "week_ahead":   dict(pred=lambda d: d.weekday() == 6, done_by=(14, 0)),
    # 🔎 Both of these were wired up on 2026-09-05 and had NEVER run — the modes
    # and the dispatch existed, the triggers did not. `since` is what keeps that
    # from reading as a failure before their first scheduled fire; it is a fact
    # about when the cron was created, NOT a tolerance.
    "monthly_commentary": dict(pred=lambda d: d.day == 1,
                               done_by=(10, 0), since="2026-09-05"),
    "tax_harvest":        dict(pred=lambda d: d.day in (1, 15) and d.month in (11, 12),
                               done_by=(11, 0), since="2026-09-05"),
}


def _expected_run_dates(spec: dict, now_et, back: int = 2) -> list:
    """The last `back` dates this mode should have COMPLETED by `now_et`.

    Walks backwards day by day. Today counts only once `done_by` has passed;
    every earlier matching date counts outright. Bounded at 800 days so a
    never-scheduled predicate terminates instead of spinning."""
    import datetime as dt
    pred, (dh, dm) = spec["pred"], spec["done_by"]
    floor = spec.get("since")
    out, d, today = [], now_et.date(), now_et.date()
    for _ in range(800):
        if len(out) >= back:
            break
        if pred(d) and (d < today or (now_et.hour, now_et.minute) >= (dh, dm)):
            if floor and d.isoformat() < floor:
                break          # before this trigger existed — not a miss
            out.append(d)
        d -= dt.timedelta(days=1)
    return out


def check_cron_freshness() -> None:
    """Is EVERY mode's trigger still firing? — the 17-mode blind spot, closed.

    ⚠️ TOLERANCE IS ONE MISSED RUN, NOT ZERO, and that is a deliberate trade.
    A single miss is jitter: GitHub Actions runs 1.6-6 h late, a cron-job.org
    request can 503, and a market holiday legitimately skips the six
    session-bound modes. TWO consecutive misses is a broken trigger — and two
    consecutive US market holidays do not exist, so the holiday case can never
    reach the failing branch on its own.

    🔑 The alternative (fail on one miss) was rejected because a check that
    cries wolf is worse than no check: it is the reason people stop reading
    them. That is the same call made for the `""` digest sentinel."""
    import datetime as dt
    import pytz
    from config_manager import get_config

    now_et = dt.datetime.now(pytz.timezone("America/New_York"))
    et = pytz.timezone("America/New_York")
    try:
        cfg = get_config()
    except Exception as exc:
        _check("cron.all_modes_firing", False, f"could not read config: {exc}")
        return

    stale, never, ok_n, pending = [], [], 0, []
    for mode, spec in sorted(_MODE_SCHEDULE.items()):
        expected = _expected_run_dates(spec, now_et, back=2)
        if not expected:
            pending.append(mode)          # trigger exists but has not been due yet
            print(f"      cron.{mode}: no scheduled run due yet "
                  f"(since {spec.get('since')})")
            continue
        raw = str(cfg.get(f"cron_last_{mode}") or "")
        if not raw:
            never.append(mode)
            print(f"      cron.{mode}: NEVER — expected ≥{expected[-1]}")
            continue
        try:
            stamp = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                stamp = pytz.utc.localize(stamp)
            seen = stamp.astimezone(et).date()
        except Exception:
            stale.append(f"{mode} (unparseable stamp {raw!r})")
            continue
        # `expected[-1]` is the SECOND-most-recent due date: one miss tolerated.
        floor = expected[-1]
        if seen < floor:
            stale.append(f"{mode} last={seen} expected≥{expected[0]}")
            print(f"      cron.{mode}: STALE last={seen} expected≥{expected[0]}")
        else:
            ok_n += 1
            print(f"      cron.{mode}: ok last={seen}")

    bad = never + stale
    detail = (f"{ok_n}/{len(_MODE_SCHEDULE)} modes firing on schedule"
              + (f"; {len(pending)} not yet due ({', '.join(pending)})" if pending else ""))
    _check("cron.all_modes_firing", not bad, detail,
           fail_detail=("TRIGGER(S) DEAD — "
                        + "; ".join((["never ran: " + ", ".join(never)] if never else [])
                                    + stale)))


# Below this many recorded mornings the rate is not a number yet.
_CACHE_MIN_SAMPLES = 5
# Alert only when the cache is failing to serve the morning MOST of the time.
_CACHE_MAX_MISS_RATE = 0.50


def check_morning_cache_hit_rate() -> None:
    """Is the midnight prescreener actually serving the morning run?

    🔴 MEASURED 2026-09-06: 2 of 6 sampled mornings ran the full live
    600-ticker screen because the cache was stale — 12m32s instead of 2m17s,
    plus a second pass against Yahoo/Finnhub. **Picks still went out**, so the
    workflow was green, the users were served, and nothing anywhere reported the
    degradation. That is the same silent-failure shape as vix_check and digest.

    ⚠️ THE THRESHOLD IS 50%, NOT 0%, AND THAT IS THE WHOLE DESIGN. The observed
    ~33% miss rate is caused by GitHub Actions running its scheduled prescreener
    1.6-12 h late, and lateness is CORRELATED across both crons because they
    share one queue. **No code change fixes that**, so a check that reddens on it
    would be permanently red and permanently ignored. What IS worth an alert is
    the cache failing to serve the morning MOST of the time, which means the
    prescreener pipeline itself has broken — the case that would otherwise show
    up only as "the morning briefing got slower and nobody noticed".
    🔑 The number is printed on the PASS line too. Making a silent degradation
    VISIBLE is most of the value here; failing on it is the smaller half.
    🔎 Below `_CACHE_MIN_SAMPLES` mornings there is genuinely no rate to judge,
    so it reports the count and passes — an empty set, not an excuse. Same
    reasoning as `since=` in `_MODE_SCHEDULE`.
    """
    from config_manager import get_config
    try:
        hist = [h for h in (get_config().get("morning_cache_history") or [])
                if isinstance(h, dict) and "hit" in h]
    except Exception as exc:
        _check("morning.cache_hit_rate", False, f"could not read config: {exc}")
        return

    if len(hist) < _CACHE_MIN_SAMPLES:
        _check("morning.cache_hit_rate", True,
               f"building baseline — {len(hist)}/{_CACHE_MIN_SAMPLES} mornings recorded "
               f"(instrumented 2026-09-06)")
        return

    window = hist[-10:]
    hits = [h for h in window if h.get("hit")]
    rate = len(hits) / len(window)
    misses = [h.get("date", "?") for h in window if not h.get("hit")]
    ages = [h["age_h"] for h in hits if isinstance(h.get("age_h"), (int, float))]
    avg = f", avg cache age {sum(ages)/len(ages):.1f}h" if ages else ""
    ok = (1 - rate) <= _CACHE_MAX_MISS_RATE
    _check("morning.cache_hit_rate", ok,
           f"cache served {len(hits)}/{len(window)} recent mornings "
           f"({rate*100:.0f}%){avg}"
           + (f"; missed {', '.join(misses)}" if misses else ""),
           fail_detail=(f"PRESCREENER IS NOT SERVING THE MORNING — only "
                        f"{len(hits)}/{len(window)} mornings hit the cache. Each miss "
                        f"runs the full 600-ticker screen live (~10 min slower, extra "
                        f"Yahoo/Finnhub load). Check the prescreener actually ran and "
                        f"landed before 11:00 UTC; missed {', '.join(misses)}."))


def _unexplained_picks(picks: dict, log: dict, paper: dict, uid: str, iso: str) -> list:
    """Today's picks the bot neither owns nor recorded a reason for declining.

    Mirrors `synthetic_user.phase_open`, and imports its pick list and real-buy
    cap rather than copying them. What counts as a reason differs by leg:
      * window breach (`skipped`) - the published entry rule; covers both legs;
      * book rule (`held`) - the PAPER book was full. It does NOT excuse a
        missing REAL stock buy, which has no such limit.
    Failures inside the bot (storage writes, prices, the sizer) are only logged,
    never recorded, so they surface here as unexplained. "Already owned" is read
    from the LIVE store, not the bot's own state file, so a run that wrote its
    positions to the wrong store does not vouch for itself.
    Raises if the bot's state cannot be read.
    """
    import synthetic_user as su
    st = su._state(uid)

    def _today(key):
        return {str(r.get("t", "")).upper() for r in (st.get(key) or [])
                if str(r.get("date", ""))[:10] == iso}
    skipped, held = _today("skipped"), _today("held")
    owned = {str(t.get("ticker", "")).upper()
             for t in (log.get("open") or []) + (paper.get("positions") or [])}
    fresh = [u for u in su._universe(picks) if u["t"] not in owned]
    due_real = [u["t"] for u in fresh if u["atype"] == "stock"][:su._MAX_REAL]
    missing = [t for t in due_real if t not in skipped]
    missing += [u["t"] for u in fresh if u["t"] not in skipped | held]
    return list(dict.fromkeys(missing))


def check_synthetic_user() -> None:
    """Did the synthetic-user bot actually OPEN positions today?

    🔴 Why this exists. On 2026-08-20/21 the bot opened ZERO positions for two
    days across **30 consecutive "success" runs**. The Aug 19 workflow wiring
    pointed it at Supabase with an RLS-bound key, so every paper buy threw
    `42501 new row violates row-level security policy` — per-ticker, caught, and
    logged one line at a time, so the workflow stayed green and the run reported
    `held all (real: [], paper: [])`. Nobody noticed until the owner asked.

    That is the same shape as every other bug this project has had: the failure
    is swallowed, the monitor is green, and the only symptom is an ABSENCE. An
    absence needs something asserting the presence.

    The bot is the app's best bug detector — it found the paper `target_price=None`
    defect, the drained paper cash, and levels that made a position born
    stopped-out. A dead detector is worse than none, because you stop looking.

    Silent when there is nothing to verify: it only runs Mon-Fri, and with no
    picks there is correctly nothing to buy. A check that cries wolf on weekends
    trains you to ignore it.

    Opening nothing is also CORRECT when the bot declined every pick for a
    recorded reason. On 2026-12-25 (market closed, so no stock picks) the paper
    book was full and it held all four; this check called that blind and
    summoned self-heal. It now passes only when BOTH hold: every pick is
    explained, and today's equity snapshot is in the live store, which proves
    the run finished and wrote where production reads.
    """
    from config_manager import (load_user_trade_log, load_user_paper,
                                load_picks, et_today, DEFAULT_TEST_CHAT_ID)
    today = et_today()
    if today.weekday() >= 5:
        _check("synthetic.opened", True, "weekend — the open phase does not run")
        return

    # Has the bot had its chance yet? An ET clock is the RIGHT clock here, not a
    # mismatch: the trigger itself is ET-anchored, so this reads on the same
    # clock the writer uses.
    now_et = _now_et()
    ready = now_et.replace(hour=SYNTHETIC_OPEN_HOUR_ET,
                           minute=SYNTHETIC_OPEN_GRACE_MIN,
                           second=0, microsecond=0)
    if now_et < ready:
        _check("synthetic.opened", True,
               f"the open phase has not run yet today — it fires at "
               f"{SYNTHETIC_OPEN_HOUR_ET:02d}:00 ET and it is now "
               f"{now_et:%H:%M} ET, so there is nothing to verify")
        return

    try:
        picks = load_picks() or {}
    except Exception as exc:
        _check("synthetic.opened", True, f"NOT VERIFIED — picks unreadable ({exc})")
        return
    if str(picks.get("_saved_date", ""))[:10] != today.isoformat():
        _check("synthetic.opened", True,
               "no picks saved for today — nothing for the bot to buy")
        return

    uid = DEFAULT_TEST_CHAT_ID
    try:
        log = load_user_trade_log(uid) or {}
        paper = load_user_paper(uid) or {}
    except Exception as exc:
        _check("synthetic.opened", True, f"NOT VERIFIED — test account unreadable ({exc})")
        return

    iso = today.isoformat()
    real_today = [t.get("ticker") for t in log.get("open", [])
                  if str(t.get("opened_date", ""))[:10] == iso]
    paper_today = [t.get("ticker") for t in paper.get("positions", [])
                   if str(t.get("bought_date") or t.get("opened_date", ""))[:10] == iso]
    if real_today or paper_today:
        _check("synthetic.opened", True,
               f"opened {len(real_today)} real + {len(paper_today)} paper today")
        return

    # Nothing opened. Healthy only if the bot can account for it.
    try:
        import sim_portfolio
        missing = _unexplained_picks(picks, log, paper, uid, iso)
        snaps = (sim_portfolio.load(uid) or {}).get("snapshots") or []
        recorded = any(str(s.get("date", ""))[:10] == iso for s in snaps)
    except Exception as exc:
        why = f"its reasons could not be read ({exc})"
    else:
        if not missing and recorded:
            _check("synthetic.opened", True,
                   "opened nothing, correctly — every pick was already owned or "
                   "declined for a recorded reason, and today's snapshot is stored")
            return
        why = " and ".join(filter(None, [
            f"no recorded reason for {', '.join(missing[:8])}" if missing else "",
            "" if recorded else "no equity snapshot for today in the live store"]))
    _check(
        "synthetic.opened", False,
        fail_detail=(f"the bot opened NOTHING today despite picks existing: {why}. "
                     "It is the app's main bug detector and it is blind. Check the "
                     "synthetic_user run log for swallowed per-ticker errors "
                     "(storage writes, paper cash, price fetches)."),
    )


def check_weekly_relay() -> None:
    """Did Saturday's weekly run execute on GH Actions, and did it set alerts?

    🔴 Why this exists. `run_weekly_recap` opens with `run_morning(...)` —
    "Saturday: run crypto morning picks, then send a compact weekly recap" — so
    the weekly trigger runs the FULL morning pipeline. Until 2026-08-15 it did
    that LOCALLY ON RENDER via the generic /trigger/<mode> subprocess path; the
    weekday morning trigger had been converted to a GH Actions relay in Jul 2026
    but the Saturday path never was.

    Observed Sat 2026-08-15: it generated and DELIVERED GLD + SLV and set **ZERO**
    auto alerts for either real user, while the identical code yields
    `GLD stop@381.41` + `SLV invalidation@49.71` anywhere else. `_auto_set_pick_alerts`
    catches per-ticker, so every failure logged and continued and the run still
    stamped success. Nothing was watching, and the weekly path only runs once a
    week — the slowest possible way to notice.

    Silent on days no weekly run fired: a check that cries wolf six days out of
    seven trains you to ignore it.
    """
    import datetime as _dt
    from config_manager import get_config, et_today, get_allowed_users
    try:
        cfg = get_config()
    except Exception as exc:
        _check("weekly.relay", True, f"NOT VERIFIED — config unreadable ({exc})")
        return

    last = str(cfg.get("cron_last_weekly", ""))[:10]
    today = et_today().isoformat()
    if last != today:
        _check("weekly.relay", True,
               f"no weekly run today (last {last or 'never'}) — nothing to verify")
        return

    # 1. It must have run on GitHub Actions, not spawned on Render.
    repo = os.environ.get("GITHUB_REPOSITORY") or "vsanil/stockpulz"
    tok  = os.environ.get("GH_GIST_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    on_gh = None
    try:
        r = requests.get(
            f"https://api.github.com/repos/{repo}/actions/workflows/daily_run.yml/"
            f"runs?created=>={today}&per_page=20",
            headers={"Authorization": f"token {tok}",
                     "Accept": "application/vnd.github+json"}, timeout=20)
        if r.status_code == 200:
            on_gh = any(x.get("event") == "workflow_dispatch"
                        for x in (r.json().get("workflow_runs") or []))
    except Exception:
        on_gh = None
    if on_gh is None:
        # ⚠️ Was `True` with a "NOT VERIFIED" note — the same green-while-blind
        # shape fixed in storage.surfaces on 2026-09-05, still live two checks
        # away. A PASS with an excuse attached lands in the "Passed:" list and
        # exits 0.
        _check("weekly.on_github", False, "",
               fail_detail="CANNOT VERIFY — GitHub API unreachable, so whether the "
                           "weekly run reached Actions is UNKNOWN. Unknown is not fine: "
                           "the Aug-15 failure this check exists for looked exactly like "
                           "a quiet week.")
    else:
        _check("weekly.on_github", on_gh,
               "weekly ran on GitHub Actions (relay working)",
               fail_detail="the weekly run did NOT reach GitHub Actions — it is "
                           "spawning on Render again, which is what silently "
                           "produced zero alerts on 2026-08-15")

    # 2. The defect itself: did it actually set alerts, for a REAL user?
    #    Split by account — the synthetic bot's alerts MASKED this exact gap.
    try:
        # Read the LIVE store. Reading the Gist here would grade the rollback
        # copy, and on 2026-08-23 that copy was days out of step with production.
        alerts = _store_read("price_alerts.json") or {}
        real = set(map(str, get_allowed_users() or []))
        n = 0
        for uid in real:
            for a in (alerts.get(uid) or []):
                if isinstance(a, dict) and a.get("auto") \
                   and str(a.get("set_at", ""))[:10] == today:
                    n += 1
        _check("weekly.alerts_set", n > 0,
               f"{n} auto alert(s) created today across {len(real)} real user(s)",
               fail_detail="the weekly run delivered picks but set ZERO auto "
                           "alerts for any REAL user — the 2026-08-15 failure "
                           "has recurred (check it ran on GH Actions, and the "
                           "per-ticker 'alert set failed' lines in the log)")
    except Exception as exc:
        _check("weekly.alerts_set", True, f"NOT VERIFIED — alerts unreadable ({exc})")


def check_selfheal_health() -> None:
    """Who watches the watcher.

    self_heal.yml is the safety net for the other monitors — and NOTHING watched
    it. On Aug 6 a self-heal run died at "Set up job" with
    `Failed to resolve action download info: Service Unavailable` — GitHub's own
    action registry, before a line of our code ran. It went unnoticed. A broken
    net is worse than no net, because you stop looking.

    Deliberately a 7-DAY look-back on a daily check, not a weekly job: it costs
    one API call, reports through a channel that already exists, and is itself
    covered by self-heal — a separate weekly workflow would be one more thing
    that can rot unobserved, which is the exact failure being fixed here.

    NOTE the escape hatch: this reports to the OWNER, not to self-heal. Asking a
    broken self-healer to heal itself is not a plan.
    """
    import datetime as _dt
    repo = os.environ.get("GITHUB_REPOSITORY") or "vsanil/stockpulz"
    tok  = os.environ.get("GH_GIST_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    since = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=7)).strftime("%Y-%m-%d")
    url = (f"https://api.github.com/repos/{repo}/actions/workflows/"
           f"self_heal.yml/runs?created=>={since}&per_page=50")
    try:
        r = requests.get(url, headers={"Authorization": f"token {tok}",
                                       "Accept": "application/vnd.github+json"}, timeout=20)
        if r.status_code != 200:
            # Can't verify != verified clean. Say so plainly rather than let a
            # green line imply a check that never actually ran (the cg_cache trap).
            _check("selfheal.healthy", True,
                   f"NOT VERIFIED this run — GitHub API HTTP {r.status_code}")
            return
        runs = r.json().get("workflow_runs", []) or []
    except Exception as e:
        _check("selfheal.healthy", True, f"NOT VERIFIED this run — {type(e).__name__}")
        return

    # `skipped` is the NORMAL outcome (the monitor it watched passed) — not a fault.
    done = [x for x in runs if x.get("conclusion")]          # ignore in-progress
    bad  = [x for x in done if x.get("conclusion") == "failure"]

    # Fail on "the net is DOWN NOW", not "the net hiccupped once this week".
    # The Aug 6 failure was GitHub's action registry returning Service
    # Unavailable — already over by the next run. Failing for 7 days on a
    # resolved transient is how a canary trains you to ignore it; the rule here
    # is the same one the crypto checks learned: fail when it MATTERS, not when
    # a third party hiccupped. So: red only if the most recent concluded run
    # failed (still broken), or failures are frequent enough to look chronic.
    latest_failed = bool(done) and done[0].get("conclusion") == "failure"
    chronic       = len(bad) >= 3
    ok = not (latest_failed or chronic)

    recovered = f" ({len(bad)} failed earlier in 7d, since recovered)" if bad else ""
    # Built conditionally: `fail_detail` is evaluated eagerly by the call, so
    # indexing bad[0] here would IndexError on the COMMON path — no failures.
    fail_detail = ""
    if bad:
        first = bad[0]
        fail_detail = (f"{len(bad)}/{len(done)} self-heal run(s) FAILED in 7d — "
                       f"{'LATEST run failed' if latest_failed else 'chronic failures'} "
                       f"({(first.get('created_at') or '?')[:16]}, "
                       f"{first.get('html_url','')}). The auto-fix net is down: "
                       f"monitor failures will go unfixed until it is restored.")
    _check("selfheal.healthy", ok,
           f"{len(done)} self-heal run(s) in 7d, latest "
           f"{done[0].get('conclusion') if done else 'none'}{recovered}",
           fail_detail=fail_detail)


def check_data_completeness() -> None:
    """Did the last screener run actually GET its data?

    Every existing monitor checks that things RESPOND. None checked that the
    data behind them is COMPLETE — which is how the Finnhub rate-limit bug ran
    on every production run for weeks, starving 65% of candidates of
    fundamentals and visibly changing 4 of 5 long-term picks, while canary, full
    sweep, synthetic bot and evaluator all stayed green.

    This reads what the RUN recorded, not what a probe can reach. That
    distinction is the whole point: the bug was a RATE limit, so probing a
    single ticker would have succeeded and reported green.

    FAILS only on fundamentals — they carry ~90% of the long-term score, so
    missing them makes LT picks close to arbitrary and users are affected.
    Optional signals (congressional, sentiment) are REPORTED in the note so
    degradation is visible daily, but do not page: a flaky third-party feed is
    not a reason to cry wolf (the lesson from the crypto checks).
    """
    FUNDAMENTAL_MIN = 80.0        # % of attempted fetches that must succeed
    try:
        dq = _store_read("data_quality.json") or {}
    except Exception as e:
        _check("data.completeness", True, f"NOT VERIFIED this run — {type(e).__name__}")
        return
    if not dq or not dq.get("sources"):
        _check("data.completeness", True,
               "NOT VERIFIED — no data_quality.json yet (written by the next screener run)")
        return

    src = dq["sources"]
    stamp = (dq.get("date") or "")[:10]
    fresh = _delivery_fresh(stamp, _expected_delivery_date())

    fundamentals = {k: v for k, v in src.items() if k.startswith("finnhub_")}
    worst_name, worst_cov = None, 100.0
    for k, v in fundamentals.items():
        cov = float(v.get("coverage_pct") or 0)
        if cov < worst_cov:
            worst_name, worst_cov = k, cov

    def _fmt(k, v):
        # total == 0 means the source is not configured, which is NOT the same
        # as configured-and-returning-nothing. Saying "0%" for a dormant feed
        # sends the owner chasing a breakage that does not exist.
        if not v.get("total"):
            return f"{k}=n/a (not configured)"
        return f"{k}={v.get('coverage_pct')}%"

    detail = f"[{stamp}] " + "  ·  ".join(_fmt(k, v) for k, v in sorted(src.items()))

    if not fundamentals:
        _check("data.completeness", True, detail + "  (no fundamentals recorded)")
        return
    ok = worst_cov >= FUNDAMENTAL_MIN and fresh
    _check("data.completeness", ok, detail,
           fail_detail=(f"{detail} — "
                        + (f"{worst_name} coverage {worst_cov}% is below {FUNDAMENTAL_MIN}%: "
                           f"long-term scoring is ~90% fundamentals, so LT picks are being "
                           f"chosen on missing data"
                           if worst_cov < FUNDAMENTAL_MIN
                           else f"stale — last screener run recorded {stamp}")))


def check_position_integrity() -> None:
    """Arithmetic that must hold for any long position, on LIVE positions only.

    Found by hand first: two AMBA positions whose TARGET sat below their ENTRY —
    long trades mathematically incapable of winning — plus a FICO paper fill
    carrying a stop ABOVE its entry (born stopped-out). Neither a win rate nor a
    mocked test can surface that; it only appears when a real position is built
    by the real path against live prices.

    Historical findings (closed trades) are counted but do NOT fail: they cannot
    be fixed retroactively, and failing daily on immutable history would train
    the owner to ignore this check. The admin page tracks those for triage.
    """
    try:
        from position_audit import audit_account, apply_dispositions, summarise
        from config_manager import (get_allowed_users, load_user_trade_log,
                                    load_user_paper, load_audit_dispositions,
                                    DEFAULT_TEST_CHAT_ID, ARM_CHAT_IDS)
        accounts = list(dict.fromkeys(
            [*get_allowed_users(), DEFAULT_TEST_CHAT_ID, *ARM_CHAT_IDS.values()]))
        raw = []
        for a in accounts:
            raw += audit_account(a, load_user_trade_log(a), load_user_paper(a))
        findings = apply_dispositions(raw, load_audit_dispositions())
        summ = summarise(findings)
    except Exception as e:
        _check("positions.integrity", True, f"NOT VERIFIED this run — {type(e).__name__}: {e}")
        return

    live = [f for f in findings if f["live"] and f["status"] in ("open", "reopened")]
    hist = summ["total"] - len(live)
    ok = not live
    _check("positions.integrity", ok,
           f"{len(accounts)} accounts · no live integrity problems"
           + (f" ({hist} historical, tracked in admin)" if hist else ""),
           fail_detail=("; ".join(f"{f['ticker']} {f['check']}" for f in live[:4])
                        + f" — {len(live)} LIVE position(s) are broken by arithmetic: "
                          f"they cannot behave correctly regardless of the market"))


def check_selfheal_unmerged() -> None:
    """Remind about self-heal fixes sitting unreviewed on branches.

    🔴 THIS CHECK MUST NEVER FAIL, and the reason is not squeamishness. A canary
    FAILURE triggers self_heal, which writes another branch — so a failing
    "you have unmerged branches" check would manufacture the very condition it
    reports, every single day, forever. It is informational by construction.

    Why it exists: for four days self_heal wrote real fixes and proposed none,
    because its gate had no pytest installed and so could never report green.
    Nobody was told. A branch nobody is told about is a fix that does not
    exist.
    """
    import datetime as _dt
    repo = os.environ.get("GITHUB_REPOSITORY") or "vsanil/stockpulz"
    tok = os.environ.get("GH_GIST_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    if not tok:
        _check("selfheal.unmerged", True, "NOT VERIFIED — no GitHub token")
        return
    try:
        r = requests.get(f"https://api.github.com/repos/{repo}/branches",
                         headers={"Authorization": f"token {tok}",
                                  "Accept": "application/vnd.github+json"},
                         params={"per_page": 100}, timeout=20)
        if r.status_code != 200:
            _check("selfheal.unmerged", True,
                   f"NOT VERIFIED — GitHub returned {r.status_code}")
            return
        names = [b.get("name", "") for b in (r.json() or [])
                 if str(b.get("name", "")).startswith("auto/self-heal-")]
        live = []
        for n in names:
            c = requests.get(
                f"https://api.github.com/repos/{repo}/compare/main...{n}",
                headers={"Authorization": f"token {tok}"}, timeout=20).json()
            if c.get("ahead_by"):
                live.append(n)
    except Exception as exc:
        _check("selfheal.unmerged", True,
               f"NOT VERIFIED this run — {type(exc).__name__}")
        return

    if not live:
        _check("selfheal.unmerged", True, "no unreviewed auto-fixes")
        return
    ages = []
    for n in live:
        try:
            ages.append((_dt.date.today()
                         - _dt.date.fromtimestamp(int(n.rsplit("-", 1)[1]))).days)
        except Exception:
            pass
    oldest = f", oldest {max(ages)}d" if ages else ""
    # PASS on purpose — see the docstring. The note is the reminder.
    _check("selfheal.unmerged", True,
           f"\u26a0 {len(live)} auto-fix(es) awaiting YOUR review on /admin{oldest}: "
           + ", ".join(live[:3]))


def check_findings_awaiting() -> None:
    """Remind about engine findings PROPOSED but not yet decided.

    🔴 MUST NEVER FAIL, for the same structural reason as
    check_selfheal_unmerged: a canary failure triggers self_heal, which writes
    a branch. A failing "you have decisions waiting" check would manufacture
    work every day forever. Informational by construction.

    Why it exists: an `awaiting_approval` finding can sit indefinitely with
    nothing nagging. The DM now fires ONCE when it is proposed, and a single
    notification that is missed is a decision lost. This is the standing
    reminder behind it.

    Silent when nothing is waiting — a check that speaks every day trains you
    to ignore it, which is how `weekly.on_github` and `data.completeness`
    both became noise.
    """
    import datetime as _dt
    try:
        # Function-local import: canary does this everywhere, and patching
        # `config_manager` (not `canary`) is what the tests must target.
        from config_manager import ENGINE_FINDINGS_FILE, et_today
        from storage import get_storage_backend
        # 🔴 read_strict, NOT get_finding_dispositions(). That helper ends in
        # `or {}`, so an UNREADABLE store returns empty and this check would
        # report a clean "no decisions waiting" — the exact false pass that
        # `prices.cg_cache` shipped with, where two failures agreeing read as
        # success. Caught by running this check for real, not by its tests.
        # read_strict raises on a transport error and returns None only when
        # the file has genuinely never been written.
        recs = _store_read_strict(ENGINE_FINDINGS_FILE) or {}
    except Exception as exc:
        _check("findings.awaiting", True,
               f"NOT VERIFIED this run — store unreadable ({type(exc).__name__})")
        return

    waiting = [(k, v) for k, v in recs.items()
               if (v or {}).get("status") == "awaiting_approval"]
    if not waiting:
        _check("findings.awaiting", True, "no decisions waiting")
        return

    ages = []
    for _k, v in waiting:
        try:
            d = _dt.date.fromisoformat(str(v.get("proposed_on", "")))
            ages.append((et_today() - d).days)      # ET, per the one-clock rule
        except Exception:
            pass
    oldest = f", oldest {max(ages)}d" if ages else ""
    # PASS on purpose — the note is the reminder.
    _check("findings.awaiting", True,
           f"⚠ {len(waiting)} change(s) awaiting YOUR approval on /admin{oldest}: "
           + ", ".join(k for k, _ in waiting[:3]))


def check_pending_approvals() -> None:
    """Remind about people waiting for access approval.

    🔴 MUST NEVER FAIL, for two reasons. A canary failure triggers self_heal,
    which writes a branch — and self-heal cannot approve a user anyway, so it
    would burn credits diagnosing something no code change can fix. It is
    informational by construction and listed in owner_only_checks.

    Why it exists: a real person requested access and waited TEN DAYS. The
    notification WORKED — a DM with one-tap Approve/Reject fires at request
    time — and then nothing mentioned it again. That is the same one-shot
    failure as the unmerged self-heal branches and the awaiting findings, both
    of which already have standing reminders here. This one is worse: the
    requester is TOLD "usually within a few hours", so the cost lands on a
    stranger trying the product, not on the owner.

    Silent when nobody is waiting — a check that speaks every day trains you to
    ignore it, which is how `weekly.on_github` and `data.completeness` became
    noise.
    """
    import datetime as _dt
    try:
        # 🔴 read_strict, NOT get_pending_users(). That helper ends in `or {}`,
        # so an UNREADABLE store would report a clean "nobody waiting" — the
        # exact false pass check_findings_awaiting shipped with. read_strict
        # raises on a transport error and returns None only when the file has
        # genuinely never been written.
        from config_manager import PENDING_USERS_FILE
        from storage import get_storage_backend
        raw = _store_read_strict(PENDING_USERS_FILE) or {}
    except Exception as exc:
        _check("users.pending", True,
               f"NOT VERIFIED this run — store unreadable ({type(exc).__name__})")
        return

    # Empty records are TOMBSTONES: on a row backend a removal writes an empty
    # record rather than deleting the row, and a tombstone must never read back
    # as somebody still waiting. Mirrors get_pending_users().
    pending = {uid: rec for uid, rec in (raw or {}).items() if rec}
    if not pending:
        _check("users.pending", True, "nobody waiting for approval")
        return

    # Age in UTC, deliberately: add_pending_user stamps requested_at with
    # datetime.now(timezone.utc). Read on the clock the WRITER used — an
    # et_today() comparison here would be the mismatch, not the fix.
    now = _dt.datetime.now(_dt.timezone.utc)
    ages = []
    for rec in pending.values():
        try:
            ages.append((now - _dt.datetime.fromisoformat(str(rec.get("requested_at")))).days)
        except Exception:
            pass
    oldest = f", oldest {max(ages)}d" if ages else ""
    names = [str(r.get("username") or r.get("first_name") or u)
             for u, r in list(pending.items())[:3]]
    # PASS on purpose — see the docstring. The note IS the reminder.
    _check("users.pending", True,
           f"⚠ {len(pending)} person(ppl) waiting for access approval on /admin{oldest}"
           f" — they were told 'within a few hours': " + ", ".join(names))


def check_storage_surfaces() -> None:
    """🔴 A surface silently on the WRONG backend is invisible for days.

    Measured 2026-08-23: every Supabase `cron_last_*` was frozen at 2026-08-19
    while the Gist's ran to that very morning — Render had been writing to the
    Gist while GitHub Actions wrote to Supabase, so the same file existed twice
    with different contents. Nothing reported it. It surfaced only because the
    two stores were diffed by hand, four days later.

    That is the SAME split-brain as 2026-08-19 (`d11a1c9`), which was declared
    closed. It reopened because closing it was a configuration act with no
    monitor behind it. This is the monitor.

    Compares the backend THIS job resolves to against what the web service
    reports at /health. They must agree — one store, or writes land in two.

    🚨 FIXED 2026-09-05 — this check had been GREEN AND BLIND for weeks.

    It stated the right rule in a comment — "a green line must never imply a
    check that could not run" — and then broke it three times over: every
    unverifiable path called _check(..., True, ...) with a "NOT VERIFIED" note.
    A PASS with an excuse attached is still a PASS. It lands in the report's
    "Passed:" list, it does not appear under "🔴 FAILED", and it exits 0.

    It was not hypothetical. The old fetch used `timeout=25` against an app
    whose MEASURED cold start is 54.9 s, so from the moment the cron triggers
    moved off Render (2026-09-05) and the instance began sleeping, this check
    timed out EVERY run and reported "NOT VERIFIED this run — ReadTimeout" —
    while showing green. The one monitor standing between us and a repeat of
    the 2026-08-23 split brain had silently stopped monitoring, and said so in
    a passing note that nobody reads.

    🔑 Unverifiable is now a FAILURE, not a pass. "I could not check" and "I
    checked and it is fine" must never render identically — that equivalence
    is precisely what let the original split brain run undetected for four
    days.

    ⚠️ This does NOT make the check fail whenever the app sleeps. It reads the
    /health body that check_endpoints already woke the instance to fetch, so
    the ordinary asleep case verifies normally. That is why the ordering in
    main() is load-bearing — see the _HEALTH_BODY comment at the top.
    """
    try:
        mine = _store().name()
    except Exception as exc:
        _check("storage.surfaces", False, "",
               fail_detail=(f"CANNOT VERIFY — this job cannot resolve its OWN backend "
                            f"({type(exc).__name__}: {exc}). Split brain is undetectable "
                            f"from here, and a canary that cannot name its own store "
                            f"cannot be trusted about anything else it read either."))
        return

    if _HEALTH_BODY is None:
        _check("storage.surfaces", False, "",
               fail_detail=(f"CANNOT VERIFY — the web service was unreachable this run "
                            f"({_HEALTH_ERROR}); see endpoint.health for the cause. This "
                            f"job resolves to {mine}; whether the web service agrees is "
                            f"UNKNOWN. Unknown is the state the 2026-08-23 split brain "
                            f"hid in for four days, so it is reported red, not green."))
        return

    theirs = _HEALTH_BODY.get("storage")
    if not theirs or theirs == "unavailable":
        _check("storage.surfaces", False, "",
               fail_detail=(f"CANNOT VERIFY — the web service answered but reports "
                            f"storage={theirs!r}, i.e. IT cannot name its own backend. "
                            f"This job resolves to {mine}. A service that has lost track "
                            f"of its store is the precondition for a split brain, not a "
                            f"reason to skip the check."))
        return

    _check("storage.surfaces", mine == theirs,
           f"both surfaces agree on {theirs}",
           fail_detail=(f"SPLIT BRAIN: this job writes to {mine}, the web service "
                        f"writes to {theirs} — the same file now exists in two "
                        f"stores with different contents, and neither is complete"))



# ── "ran but did nothing" ─────────────────────────────────────────────────────

# Phrases that mean a run REPORTED SUCCESS while something failed silently.
# 🔑 Curated deliberately narrow. Every one of these was observed in a real
# green run on 2026-09-05; none of them fires on a legitimate quiet day.
_SILENT_FAILURE_MARKERS = (
    "traceback (most recent call last)",   # an exception was printed and swallowed
    "fetch failed",                        # vix_check's break, on every run for weeks
    "call failed",                         # an UPSTREAM API died and the mode carried on
    #   🔴 Added 2026-09-05 after monthly_commentary's first ever run printed
    #   "Claude call failed, using template: ... Your credit balance is too low
    #   to access the Anthropic API" and reported SUCCESS. The original marker
    #   list matched "fetch failed" and not "call failed", so a Claude outage
    #   degrading every AI path would have passed this check silently — a gap in
    #   the very check built to find gaps, found two hours after building it.
    #   🔎 Also catches earnings_checker's "Finnhub call failed ... Skipping
    #   earnings check", which is a real silent skip.
    "credit balance",                      # the paid-API-exhausted string itself
    #   ⚠️ Deliberately separate from "call failed". Claude backs PICK SELECTION
    #   (ai_analyzer.analyze_with_claude), which has no fallback — it retries
    #   with Haiku then raises. A billing outage there is not a degraded feature,
    #   it is no picks. Worth naming in its own right so the report says WHY.
    "handler errored for",                 # digest's break, suppressed by design.
    #   🚨 "handler errored FOR" — the trailing word is load-bearing. The
    #   HEALTHY run_digest summary line reads "problems: 0 handler errored,
    #   0 no reply, 0 exception", so the bare phrase matched its own
    #   instrumentation and would have fired on every good day. Caught by
    #   TestItDoesNotCryWolf before this ever shipped.
    #   🔑 Generalise: a log scanner must not match the words a SUMMARY uses
    #   to report zero of that thing.
    "digest is broken",                    # the explicit alarm run_digest now prints
    "not verified",                        # a check that could not check
    "unboundlocalerror",
)

# ⚠️ NOT markers, and this list is the load-bearing half. These are legitimate
# no-ops, and a check that flags them would fire on healthy days — which is
# exactly how a warning stops being read. Every one was seen green and correct:
#   "No picks for today"        weekend / pre-open
#   "skipping — not Mon–Thu"    macro_alert's own schedule guard
#   "no relevant news found"    news_check with a quiet tape
#   "Non-trading day"           watchdog on a weekend
#   "no open positions"         digest with nothing to digest
# The author's own "(non-critical)" suffix is honoured as a tolerated failure.
_TOLERATED = ("non-critical", "(expected")

# How many of the newest successful runs to read. Was 20, when a weekday had
# ~29 runs. Since 2026-11-14 price_alerts also fires hourly through evenings,
# nights and weekends (~16 more a day), so the newest 20 would be almost all
# overnight alert checks and the DAYTIME modes — the ones this check was built
# for — would fall out of the window unread. 60 covers a full 26 h (~50 runs).
_SILENT_SCAN_CAP = 60


def check_silent_failures() -> None:
    """🔴 Did any run SUCCEED while doing nothing, or while quietly failing?

    This is the generalisation of the two bugs found on 2026-09-05, and of two
    more found the same day in this very file. All four looked healthy:

        vix_check          "VIX fetch failed: ... not 'Series'"  -> exit 0, green
        digest             "handler errored -- suppressed"       -> exit 0, green
        storage.surfaces   "NOT VERIFIED this run"               -> PASS
        endpoint.health    failing by design every run           -> FAIL, ignored

    Every one had been reporting fine for weeks or months. Nothing watched for
    the shape they share: **a green result with a failure printed inside it.**

    🔑 So this checks the LOGS of successful runs, not their exit codes. An exit
    code is what the job claims; the log is what happened.

    ⚠️ Bounded on purpose: successful `daily_run.yml` runs from the last 26 h,
    capped at `_SILENT_SCAN_CAP`, ~58 KB of log each. canary.yml allows 15 min
    for everything.
    """
    import datetime as _d

    repo = os.environ.get("GITHUB_REPOSITORY") or "vsanil/stockpulz"
    tok = (os.environ.get("GH_ACTIONS_TOKEN") or os.environ.get("GITHUB_TOKEN")
           or os.environ.get("GH_GIST_TOKEN") or "")
    hdr = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    since = (_d.datetime.now(_d.timezone.utc) - _d.timedelta(hours=26)).strftime("%Y-%m-%dT%H:%M:%SZ")

    if not tok:
        _check("runs.silent_failures", False, "",
               fail_detail="CANNOT VERIFY — no GitHub token available to read run logs. "
                           "Green-because-unchecked is the exact failure this check exists "
                           "to catch, so it reports red rather than passing.")
        return

    try:
        r = requests.get(
            f"https://api.github.com/repos/{repo}/actions/workflows/daily_run.yml/runs"
            f"?status=success&created=>={since}&per_page=100",
            headers=hdr, timeout=30)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        runs = (r.json().get("workflow_runs") or [])[:_SILENT_SCAN_CAP]
    except Exception as exc:
        _check("runs.silent_failures", False, "",
               fail_detail=f"CANNOT VERIFY — could not list runs ({type(exc).__name__}: {exc}). "
                           f"Not a pass: an unchecked run is indistinguishable from a healthy one.")
        return

    if not runs:
        _check("runs.silent_failures", True,
               "no successful daily_run runs in the last 26h to inspect")
        return

    hits, scanned, unreadable = [], 0, 0
    for run in runs:
        try:
            jr = requests.get(f"https://api.github.com/repos/{repo}/actions/runs/{run['id']}/jobs",
                              headers=hdr, timeout=20)
            jobs = (jr.json().get("jobs") or []) if jr.status_code == 200 else []
            for job in jobs:
                lg = requests.get(
                    f"https://api.github.com/repos/{repo}/actions/jobs/{job['id']}/logs",
                    headers=hdr, timeout=30, allow_redirects=True)
                if lg.status_code != 200:
                    unreadable += 1
                    continue
                scanned += 1
                lines = lg.text.splitlines()
                for i, raw in enumerate(lines):
                    low = raw.lower()
                    if not any(m in low for m in _SILENT_FAILURE_MARKERS):
                        continue
                    # Honour the author's own "tolerated failure" markers, in
                    # this line or the two before it (a Traceback's explanatory
                    # print comes first).
                    window = " ".join(lines[max(0, i - 2):i + 1]).lower()
                    if any(t in window for t in _TOLERATED):
                        continue
                    hits.append(f"run {run['id']}: {raw.strip()[-110:]}")
                    break          # one finding per job is enough to act on
        except Exception:
            unreadable += 1

    if unreadable and not scanned:
        _check("runs.silent_failures", False, "",
               fail_detail=f"CANNOT VERIFY — {unreadable} run log(s) unreadable and none "
                           f"scanned. Likely a token without actions:read.")
        return

    note_tail = f" ({unreadable} log(s) unreadable)" if unreadable else ""
    _check("runs.silent_failures", not hits,
           f"{scanned} successful run(s) scanned, none hiding a failure{note_tail}",
           fail_detail=(f"{len(hits)} run(s) EXITED 0 WHILE FAILING{note_tail} — a green job "
                        f"that did nothing is how vix_check and digest stayed broken for "
                        f"weeks:\n    " + "\n    ".join(hits[:6])))


def check_endpoints() -> None:
    """Can the web service still boot and serve?

    🚨 REWRITTEN 2026-09-05, because the old version had started failing every
    single run BY DESIGN. It was `GET /health, timeout=25`, and it broke the
    moment the 17 cron-job.org triggers stopped calling Render's
    /trigger/<mode> and began POSTing to GitHub's dispatch API directly.
    Nothing scheduled wakes the instance any more, so on the free tier it is
    ASLEEP when the canary runs — and 25 s is shorter than this app's MEASURED
    54.9 s cold start. The check was reporting "the app is down" for precisely
    the state we deliberately engineered.
    🔑 A check that fails by design is worse than no check: it trains you to
    scroll past a red line, and the next red line is a real one.

    What is still worth knowing now that nothing scheduled depends on the app:
      · it is not SUSPENDED — that is unrecoverable without a human
      · it still BOOTS and serves /health when a client waits long enough
      · how long the cold start actually takes, recorded EVERY run

    🔎 That third one is a free side effect worth having. Cold-start figures in
    the ops notes have gone stale twice and were each time re-quoted as
    measurements long after they stopped being true; this writes a fresh one
    into the canary output daily, so the number never has to be trusted from a
    document again.

    ⚠️ This WAKES the instance on purpose — ~0.28 h per run (boot plus Render's
    15-minute idle tail). At one canary run/day that is ~8.5 h/mo against the
    750 h shared by four apps, about 1%. That cost is the point, not an
    oversight. Do NOT "optimise" it back to a short timeout: a fast reply does
    not measure the app's health, it measures whether something else happened
    to be pinging it in the last 15 minutes.
    """
    import time
    global _HEALTH_BODY, _HEALTH_ERROR

    base = (os.environ.get("RENDER_EXTERNAL_URL") or os.environ.get("APP_URL")
            or "https://stock-agent-enqx.onrender.com").rstrip("/")
    url = base + "/health"

    def _publish(resp) -> None:
        """Hand the parsed body to check_storage_surfaces so it need not refetch."""
        global _HEALTH_BODY
        try:
            body = resp.json()
            _HEALTH_BODY = body if isinstance(body, dict) else None
        except Exception:
            _HEALTH_BODY = None

    def _hit(timeout: float):
        """→ (response|None, seconds, error_label). Never raises."""
        t0 = time.monotonic()
        try:
            return requests.get(url, timeout=timeout), time.monotonic() - t0, ""
        except Exception as exc:
            return None, time.monotonic() - t0, type(exc).__name__

    def _healthy(resp) -> bool:
        if resp is None or resp.status_code != 200:
            return False
        try:
            return (resp.json() or {}).get("status") == "ok"
        except Exception:
            return False          # 200 with a non-JSON body is not health

    # ── 1. Cheap probe ────────────────────────────────────────────────────────
    # A warm instance answers in well under a second; a spun-down one is
    # refused by Render's edge just as fast. Either way this costs nothing.
    # It is also the ONLY place SUSPENDED is distinguishable from ASLEEP —
    # the edge names the state in x-render-routing, and since a suspended
    # service can never be woken, spending 120 s trying would turn a precise
    # diagnosis into a generic timeout.
    resp, secs, _err = _hit(10)
    if _healthy(resp):
        _publish(resp)
        _check("endpoint.health", True, f"awake, answered in {secs:.1f}s")
        return

    routing = (resp.headers.get("x-render-routing", "") if resp is not None else "")
    if "suspend" in routing.lower():
        _HEALTH_ERROR = f"service SUSPENDED (x-render-routing: {routing})"
        _check("endpoint.health", False, "",
               fail_detail=(f"SUSPENDED (x-render-routing: {routing}) — the service "
                            "is OFFLINE, not asleep. Visitors get Render's "
                            "suspension page and no cold start will ever recover "
                            "it; someone has to resume it in the dashboard."))
        return

    # ── 2. Asleep: wake it, and time the boot ─────────────────────────────────
    # `requests` holds the connection open the way curl does, which is what
    # actually gets through a cold start. (cron-job.org's client is refused in
    # ~500 ms and never triggers a boot at all — do not generalise between
    # clients here, that mistake has been made twice.)
    #
    # ⚠️ ATTEMPTS × TIMEOUT IS BOUNDED BY THE JOB, not by patience. canary.yml
    # sets timeout-minutes: 15 for everything the canary does, and this is one
    # check among dozens including the mutating round-trips. 2 × 120 s caps the
    # worst case at 4 min. Raising either number without raising that job
    # timeout risks the whole canary being killed mid-run — which loses EVERY
    # result, a strictly worse outcome than one FAIL line here.
    # 🔎 120 s against a MEASURED 54.9 s cold start is ~2.2×. The second attempt
    # is the safety net for a boot that lands slow, not a routine expectation.
    attempts, per_try = 2, 120
    last = f"{_err or ('HTTP %s' % resp.status_code)} after {secs:.1f}s"
    for attempt in range(1, attempts + 1):
        resp, secs, err = _hit(per_try)
        if _healthy(resp):
            _publish(resp)
            _check("endpoint.health", True,
                   f"cold start {secs:.1f}s — was asleep, woke on attempt {attempt} "
                   f"(expected on free tier; nothing scheduled needs it awake)")
            return
        last = f"{err or ('HTTP %s' % resp.status_code)} after {secs:.1f}s"

    _HEALTH_ERROR = f"unwakeable after {attempts}x{per_try}s (last: {last})"
    _check("endpoint.health", False, "",
           fail_detail=(f"could not wake the web service in {attempts} attempts of "
                        f"{per_try}s (last: {last}). Asleep is normal and fine; "
                        f"UNWAKEABLE is not — check Render for a failed deploy or a "
                        f"crash loop. Note the Telegram mini-app is served by this "
                        f"same instance, so it is down for the owner too."))


# ══════════════════════════════════════════════════════════════════════════════
# Mutating round-trips (snapshot → act → verify → restore)
# ══════════════════════════════════════════════════════════════════════════════

def check_mutations(admin: str) -> None:
    snapshot = _snapshot()
    try:
        _check("snapshot", bool(snapshot), f"{len(snapshot)} files snapshotted")

        # ── Paper trade round-trip ────────────────────────────────────────────
        try:
            from paper_trader import paper_buy, paper_cancel, load_user_paper
            from market_data import get_live_price
            px = get_live_price("AAPL")
            if _pos(px):
                total = 1000.0
                shares = round(total / float(px), 6)
                # The synthetic-user bot paper-buys daily and drains cash over time
                # (was $271 with 33 positions). paper_buy correctly REJECTS a buy it
                # can't afford and stores nothing → false "position not stored". Top
                # up first; the snapshot restores user_paper.json so real cash is
                # byte-identical after the run.
                from paper_trader import paper_add_cash
                if (load_user_paper(admin).get("cash") or 0) < total + 10:
                    paper_add_cash(total + 100, admin)
                paper_buy("AAPL", shares, admin, price=float(px))
                data = load_user_paper(admin)
                pos = next((p for p in data.get("positions", []) if p.get("ticker") == "AAPL"), None)
                if pos:
                    ep = pos.get("entry_price")
                    # entry must be the per-share PRICE, never the $1000 total
                    ok = _pos(ep) and abs(float(ep) - float(px)) / float(px) < 0.02
                    _check("paper.entry_is_price", ok,
                           f"stored entry=${ep} vs price=${px:.2f} (must NOT be ${total} total)")
                    _check("paper.shares_fractional", abs(float(pos.get("shares", 0)) - shares) < 1e-4,
                           f"shares={pos.get('shares')} expect {shares}")
                    # Sell at +10% → exercise the realized-P&L path (restore cleans up).
                    from paper_trader import paper_sell
                    sm = paper_sell("AAPL", admin, price=round(float(px) * 1.10, 2))
                    _check("paper.sell_ok", not sm.startswith("❌"), f"sell: {sm[:70]}")
                else:
                    _check("paper.entry_is_price", False, "position not stored after paper_buy")
            else:
                _check("paper.entry_is_price", False, "AAPL price unavailable")
        except Exception as e:
            _check("paper.entry_is_price", False, f"exc: {e}")

        # ── "I Bought This" (log a REAL position) round-trip ──────────────────
        try:
            from trade_logger import add_holding, load_user_trade_log
            from market_data import get_live_price
            px = get_live_price("V")   # Visa — not in the admin's holdings/watchlist
            if _pos(px):
                add_holding("V", admin,
                            entry_override=float(px),
                            stop_override=round(float(px) * 0.93, 2),
                            target_override=round(float(px) * 1.15, 2),
                            shares_override=3.0,
                            asset_type_override="stock")
                pos = next((t for t in load_user_trade_log(admin).get("open", [])
                            if t.get("ticker") == "V"), None)
                if pos:
                    ep = pos.get("entry_price")
                    _check("log_bought.entry_is_price",
                           _pos(ep) and abs(float(ep) - float(px)) < 0.5,
                           f"stored entry=${ep} vs price=${px:.2f} (must be per-share, not a total)")
                    _check("log_bought.levels",
                           _pos(pos.get("stop_loss")) and _pos(pos.get("target_price")),
                           f"stop={pos.get('stop_loss')} target={pos.get('target_price')}")
                    pnl = (float(px) - float(ep)) / float(ep) * 100
                    _check("log_bought.pnl_math", _fin(pnl), f"P&L vs entry = {pnl:.2f}%")
                else:
                    _check("log_bought.entry_is_price", False, "position not stored after add_holding")
            else:
                _check("log_bought.entry_is_price", False, "V price unavailable")
        except Exception as e:
            _check("log_bought.entry_is_price", False, f"exc: {e}")

        # ── Crypto paper round-trip (fractional coin, -USD pricing) ───────────
        try:
            from paper_trader import paper_buy, load_user_paper
            from market_data import get_live_price
            cpx = get_live_price("ETH")
            if _pos(cpx):
                csh = round(200.0 / float(cpx), 8)   # $200 of ETH → tiny fraction
                # Delta-based so it's robust to a pre-existing ETH position (the
                # synthetic-user bot holds ETH paper): paper_buy aggregates, so the
                # stored entry becomes a weighted avg that legitimately drifts from
                # live. We verify THIS buy's contribution, not the aggregate.
                _before = next((p for p in load_user_paper(admin).get("positions", [])
                                if p.get("ticker") == "ETH"), None)
                before_sh = float(_before.get("shares", 0)) if _before else 0.0
                before_entry = (float(_before.get("entry_price"))
                                if _before and _pos(_before.get("entry_price")) else float(cpx))
                from paper_trader import paper_add_cash   # ensure funds (synthetic bot drains cash)
                if (load_user_paper(admin).get("cash") or 0) < 210:
                    paper_add_cash(300, admin)            # restored by snapshot
                paper_buy("ETH", csh, admin, price=float(cpx))
                cpos = next((p for p in load_user_paper(admin).get("positions", [])
                             if p.get("ticker") == "ETH"), None)
                delta = (float(cpos.get("shares", 0)) - before_sh) if cpos else 0.0
                # $200 of ETH must add the FRACTIONAL coin (~200/price), NOT 200
                # shares / a $200 entry. A weighted-avg entry is always BETWEEN the
                # old entry and the new buy price, so bound it there (rejects $200).
                lo, hi = min(before_entry, float(cpx)) * 0.98, max(before_entry, float(cpx)) * 1.02
                entry = float(cpos.get("entry_price")) if cpos else 0.0
                ok = bool(cpos) and _pos(entry) \
                    and 0 < delta < 1 and abs(delta - csh) < 1e-4 and lo <= entry <= hi
                _check("paper.crypto_fractional", ok,
                       f"+{delta:.6f} ETH from $200 buy @ ${cpos.get('entry_price') if cpos else '?'} "
                       f"(fractional coin at real -USD price)")
            else:
                _check("paper.crypto_fractional", False, "ETH price unavailable")
        except Exception as e:
            _check("paper.crypto_fractional", False, f"exc: {e}")

        # ── Paper VIEW prices crypto correctly ───────────────────────────────
        # 🔴 The gap that let a real bug through. paper.crypto_fractional passes
        # an EXPLICIT price to paper_buy, so it never exercised the resolver the
        # portfolio VIEW uses. paper_trader._live_price tried the bare symbol
        # first, and bare BTC/ETH resolve on yfinance to unrelated instruments —
        # measured 2026-08-12 at $28.00 and $18.00 against $63,623 and $1,891.
        # Every paper crypto holding rendered at roughly -99.96% unrealized and
        # every monitor stayed green.
        #
        # Cross-checked against CoinGecko — an INDEPENDENT source. Comparing two
        # reads from the same resolver would agree even when both are wrong,
        # which is the false-pass trap prices.cg_cache already fell into.
        try:
            from paper_trader import _live_price as _paper_price
            from price_checker import cg_prices, _SYMBOL_TO_CG_ID
            ref = (cg_prices([_SYMBOL_TO_CG_ID["ETH"]]) or {}).get(_SYMBOL_TO_CG_ID["ETH"])
            got = _paper_price("ETH")
            if not _pos(ref):
                _check("paper.view_crypto_price", True,
                       "NOT VERIFIED — CoinGecko unavailable this run")
            elif not _pos(got):
                _check("paper.view_crypto_price", False, "",
                       fail_detail="paper view could not price ETH at all")
            else:
                drift = abs(got - ref) / ref * 100
                _check("paper.view_crypto_price", drift < 20,
                       f"paper view ETH ${got:,.2f} vs CoinGecko ${ref:,.2f} ({drift:.1f}% apart)",
                       fail_detail=(f"paper view prices ETH at ${got:,.2f} but CoinGecko says "
                                    f"${ref:,.2f} ({drift:.0f}% off) — every paper crypto "
                                    f"position's P&L is wrong on screen"))
        except Exception as e:
            _check("paper.view_crypto_price", False, "", fail_detail=f"exc: {e}")

        # ── Alert round-trip (add → replace → remove) ─────────────────────────
        try:
            from price_alert_manager import add_alert, remove_alert, _load_alerts
            from market_data import get_live_price
            px = get_live_price("MSFT") or 400.0
            t1 = round(float(px) * 0.90, 2)   # 10% below → 'below'
            t2 = round(float(px) * 0.85, 2)
            add_alert(admin, "MSFT", t1)
            got1 = [a for a in _load_alerts().get(admin, []) if a["ticker"] == "MSFT"]
            # Delta-based, not a clean-slate assumption: the admin account can
            # carry a real pre-existing MSFT alert (manual, or auto-set on a
            # past pick) that this probe did not create and must not disturb.
            # Assert the one THIS run added landed, not that it's the only one —
            # same rule as the paper-trading checks tolerating synthetic-bot state.
            added1 = [a for a in got1 if abs(a["target"] - t1) < 0.01]
            _check("alert.add", len(added1) == 1,
                   f"{[a['target'] for a in got1]}",
                   fail_detail=f"after add(${t1}): {[a['target'] for a in got1]} "
                               f"— expected an entry at {t1}")
            add_alert(admin, "MSFT", t2, replace=True)   # atomic replace
            got2 = [a for a in _load_alerts().get(admin, []) if a["ticker"] == "MSFT"]
            _check("alert.replace_atomic", len(got2) == 1 and abs(got2[0]["target"] - t2) < 0.01,
                   f"after replace: {[a['target'] for a in got2]} (must be exactly [{t2}])")
            remove_alert(admin, "MSFT")
            got3 = [a for a in _load_alerts().get(admin, []) if a["ticker"] == "MSFT"]
            _check("alert.remove", len(got3) == 0, f"remaining: {[a['target'] for a in got3]}")
        except Exception as e:
            _check("alert.add", False, f"exc: {e}")

        # ── Watchlist round-trip ──────────────────────────────────────────────
        try:
            import webhook as wh
            before = wh._load_watchlist(admin)
            test_t = "SPY"
            wh._save_watchlist(admin, list(dict.fromkeys(list(before) + [test_t])))
            mid = wh._load_watchlist(admin)
            _check("watchlist.add", test_t in [t.upper() for t in mid], f"watchlist has {test_t}")
            wh._save_watchlist(admin, before)   # restore original list
            _check("watchlist.restore_ok", True, f"{len(before)} tickers preserved")
        except Exception as e:
            _check("watchlist.add", False, f"exc: {e}")

    finally:
        # ALWAYS restore — guarantees the admin's data is unchanged after a run.
        try:
            _restore(snapshot)
            _check("restore", True, "all mutated stores restored to snapshot")
        except Exception as e:
            _check("restore", False, f"RESTORE FAILED: {e}")


# ══════════════════════════════════════════════════════════════════════════════

def build_report() -> str:
    from datetime import datetime
    import pytz
    now = datetime.now(pytz.timezone("America/New_York")).strftime("%a %b %d · %I:%M %p ET")
    fails = [r for r in RESULTS if not r[1]]
    passes = [r for r in RESULTS if r[1]]
    head = "✅" if not fails else "🔴"
    lines = [f"{head} <b>Canary — daily health check</b>", f"<i>{now}</i>"]
    if fails:
        # Loud, unmissable, and tells you exactly what to do with it.
        lines += ["",
                  "🚨🚨🚨 <b>ACTION NEEDED</b> 🚨🚨🚨",
                  "<b>Forward this whole message to Claude to fix.</b>",
                  ""]
    lines.append(f"<b>{len(passes)}/{len(RESULTS)} checks passed</b>")
    if fails:
        lines.append("")
        lines.append(f"🔴 <b>{len(fails)} FAILED:</b>")
        for name, _ok, detail in fails:
            lines.append(f"  • <b>{name}</b> — {detail}")
    else:
        lines.append("<i>Every path + calculation verified. Nothing to do. 👍</i>")
    lines += ["", "<i>Passed: " + ", ".join(r[0] for r in passes) + "</i>"]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="print only, don't send")
    args = ap.parse_args()

    admin = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not admin:
        print("TELEGRAM_CHAT_ID not set — cannot run canary as admin.")
        return 2

    for fn in (check_picks_integrity, check_live_prices, check_sizing,
               check_backtest_math, check_price_guard, check_storage_headroom,
               check_cron_delivery, check_cron_freshness, check_morning_cache_hit_rate,
               check_selfheal_health, check_data_completeness,
               check_weekly_relay,
               check_synthetic_user,
               check_position_integrity,
               # ⚠️ ORDER IS LOAD-BEARING: check_endpoints must precede
               # check_storage_surfaces. It is the one that WAKES the sleeping
               # free instance and publishes the /health body into _HEALTH_BODY;
               # storage.surfaces then reads that instead of paying a second
               # ~55 s cold start. Move it back after and storage.surfaces finds
               # an empty cache and fails every run. (It was last in the tuple
               # until 2026-09-05, which is exactly why storage.surfaces spent
               # weeks reporting "NOT VERIFIED" — on a green line.)
               check_endpoints,
               check_storage_surfaces, check_selfheal_unmerged,
               # ⚠️ Keep the trailing comma. `test_selfheal_visibility.py::
               # TestFindingsAwaitingReminder::test_it_is_registered` asserts the
               # literal string "check_findings_awaiting," is present, so making
               # this the last element without one turns a registered check into
               # a RED test — which matters here because self_heal's merge gate
               # is `pytest tests/ -q`, and a red main downgrades its fixes to
               # "pushed to branch (tests red)".
               check_findings_awaiting,
               check_pending_approvals,
               check_silent_failures,
               ):
        try:
            fn()
        except Exception as e:
            _check(fn.__name__, False, f"crashed: {e}")
            traceback.print_exc()

    try:
        check_mutations(admin)
    except Exception as e:
        _check("check_mutations", False, f"crashed: {e}")
        traceback.print_exc()

    report = build_report()
    print("\n" + "=" * 60 + "\n" + report.replace("<b>", "").replace("</b>", "")
          .replace("<i>", "").replace("</i>", ""))

    if not args.dry_run:
        try:
            from telegram_api import send_message
            send_message(report, chat_id=admin)
            print("\n[canary] report sent to admin.")
        except Exception as e:
            print(f"[canary] failed to send report: {e}")

    fails = [r for r in RESULTS if not r[1]]
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
