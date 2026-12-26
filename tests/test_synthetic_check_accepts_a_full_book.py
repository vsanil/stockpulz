"""Opening nothing is correct when the bot can account for every pick.

2026-12-25: the market was closed, so the only picks were HYPE, TRX, GDX and
GLD. The bot's paper book was at its 8-position limit, so it declined all four
and recorded why. The canary called it blind and summoned self-heal.

The other half matters more: every real failure must still go red. So the pass
needs a recorded reason for EVERY pick and today's snapshot in the live store.
"""
import datetime as dt
import os
import sys

import pytest
import pytz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.join(ROOT, "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import canary  # noqa: E402
import config_manager as cm  # noqa: E402
import sim_portfolio  # noqa: E402
import synthetic_user as su  # noqa: E402

DAY = dt.date(2026, 12, 25)
ISO = DAY.isoformat()
ET = pytz.timezone("America/New_York")
HOLIDAY = {"crypto": {"short_term": [{"symbol": "HYPE"}, {"symbol": "TRX"}]},
           "commodities": {"short_term": [{"ticker": "GDX"}], "long_term": [{"ticker": "GLD"}]}}
FULL = "max_positions (8 open)"


def _rows(*tickers, date=ISO):
    return [{"t": t, "date": date, "why": FULL} for t in tickers]


def _run(monkeypatch, picks, state=None, snapshot=ISO, open_=(), paper=()):
    out = []
    monkeypatch.setattr(canary, "_check", lambda name, ok, detail="", fail_detail="":
                        out.append((ok, detail if ok else (fail_detail or detail))))
    monkeypatch.setattr(canary, "_now_et", lambda: ET.localize(dt.datetime(2026, 12, 25, 8, 30)))
    monkeypatch.setattr(cm, "et_today", lambda: DAY)
    monkeypatch.setattr(cm, "load_picks", lambda: {"_saved_date": ISO, **picks})
    old = "2026-12-01"
    monkeypatch.setattr(cm, "load_user_trade_log", lambda uid: {
        "open": [{"ticker": t, "opened_date": old} for t in open_]})
    monkeypatch.setattr(cm, "load_user_paper", lambda uid: {
        "positions": [{"ticker": t, "bought_date": old} for t in paper]})

    def _state(uid):
        if isinstance(state, Exception):
            raise state
        return state or {}
    monkeypatch.setattr(su, "_state", _state)
    monkeypatch.setattr(sim_portfolio, "load", lambda uid: {
        "snapshots": [{"date": snapshot}] if snapshot else []})
    canary.check_synthetic_user()
    assert len(out) == 1, "the check must report exactly once"
    return out[0]


def test_christmas_a_full_book_that_declined_every_pick_passes(monkeypatch):
    ok, note = _run(monkeypatch, HOLIDAY, {"held": _rows("HYPE", "TRX", "GDX", "GLD")})
    assert ok, note
    assert "opened nothing, correctly" in note


def test_picks_it_already_owns_need_no_reason(monkeypatch):
    ok, note = _run(monkeypatch, HOLIDAY, {"held": _rows("HYPE", "TRX")},
                    open_=("GDX",), paper=("GLD",))
    assert ok, note


def test_one_pick_without_a_reason_fails_and_is_named(monkeypatch):
    """A swallowed per-ticker error leaves no record - the Aug 2026 outage."""
    ok, note = _run(monkeypatch, HOLIDAY, {"held": _rows("HYPE", "TRX", "GDX")})
    assert not ok
    assert "GLD" in note and "GDX" not in note


def test_yesterdays_reasons_do_not_count(monkeypatch):
    ok, _ = _run(monkeypatch, HOLIDAY,
                 {"held": _rows("HYPE", "TRX", "GDX", "GLD", date="2026-12-24")})
    assert not ok


@pytest.mark.parametrize("snapshot", [None, "2026-12-24"])
def test_reasons_without_todays_snapshot_fail(monkeypatch, snapshot):
    """2026-10-01: the run traded against the rollback store. Its reasons looked
    fine and the live store never heard from it."""
    ok, note = _run(monkeypatch, HOLIDAY, {"held": _rows("HYPE", "TRX", "GDX", "GLD")},
                    snapshot=snapshot)
    assert not ok and "snapshot" in note


def test_a_full_paper_book_does_not_excuse_a_missing_REAL_stock_buy(monkeypatch):
    picks = {"stocks": {"short_term": [{"ticker": "BSX"}]}}
    ok, note = _run(monkeypatch, picks, {"held": _rows("BSX")})
    assert not ok and "BSX" in note


def test_a_stock_past_its_entry_window_is_explained_for_both_legs(monkeypatch):
    picks = {"stocks": {"short_term": [{"ticker": "BSX"}]}}
    ok, note = _run(monkeypatch, picks, {"skipped": _rows("BSX")})
    assert ok, note


def test_stocks_beyond_the_real_buy_cap_need_only_the_paper_reason(monkeypatch):
    names = [f"S{i}" for i in range(su._MAX_REAL + 1)]
    picks = {"stocks": {"short_term": [{"ticker": n} for n in names]}}
    ok, note = _run(monkeypatch, picks,
                    {"skipped": _rows(*names[:su._MAX_REAL]), "held": _rows(names[-1])})
    assert ok, note


def test_unreadable_reasons_fail_rather_than_pass(monkeypatch):
    ok, note = _run(monkeypatch, HOLIDAY, su.StateUnreadable("gist down"))
    assert not ok and "gist down" in note


def test_the_bot_still_writes_the_records_this_reads(monkeypatch):
    """Drive the REAL buy phase with a full book and read back what it saved."""
    import market_data
    import paper_trader
    import trade_logger
    saved = {}
    monkeypatch.setattr(cm, "et_today", lambda: DAY)
    monkeypatch.setattr(su, "_state", lambda uid: {})
    monkeypatch.setattr(su, "_save_state", lambda uid, st: saved.update(st) or True)
    monkeypatch.setattr(market_data, "get_live_price", lambda t: 100.0)
    monkeypatch.setattr(trade_logger, "load_user_trade_log", lambda uid: {"open": []})
    monkeypatch.setattr(paper_trader, "load_user_paper", lambda uid: {
        "cash": 5000.0, "starting_cash": 10000.0,
        "positions": [{"ticker": f"P{i}", "shares": 1, "entry_price": 100.0} for i in range(8)]})
    monkeypatch.setattr(sim_portfolio, "update", lambda acct, fn: fn(None))
    picks = {"crypto": {"short_term": [{"symbol": "HYPE", "entry_price": 100.0, "stop_loss": 95.0,
                                        "target_price": 110.0, "conviction": 4}]}}
    su.phase_open("900000001", dry=False, picks=picks)
    assert [(h["t"], h["date"]) for h in saved["held"]] == [("HYPE", ISO)]
