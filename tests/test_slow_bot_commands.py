"""/positions and /bestsetup look up each ticker concurrently (2026-12-24).

Measured on the full sweep: /bestsetup took 7.0 s and /positions 4.0 s, because
each made one slow Yahoo lookup per ticker (per TRADE for /bestsetup), one after
another. These tests do not time anything (a timing test measures the CI box);
they assert the lookups OVERLAP, that each ticker is asked for once, and that the
reply still carries the same facts.
"""
import threading
import time

import pytest

import cmd_trades


class _Tracker:
    def __init__(self, delay=0.05):
        self.delay = delay
        self.lock = threading.Lock()
        self.in_flight = 0
        self.peak = 0
        self.info_calls = []

    def enter(self):
        with self.lock:
            self.in_flight += 1
            self.peak = max(self.peak, self.in_flight)

    def leave(self):
        with self.lock:
            self.in_flight -= 1


def _fake_yf(monkeypatch, tracker, sector_for=lambda t: "Technology"):
    import yfinance

    class _FastInfo:
        last_price = 50.0
        regular_market_price = None

    class _Ticker:
        def __init__(self, sym):
            self.sym = sym

        @property
        def info(self):
            tracker.enter()
            try:
                with tracker.lock:
                    tracker.info_calls.append(self.sym)
                time.sleep(tracker.delay)
                return {"currentPrice": 100.0, "sector": sector_for(self.sym),
                        "shortName": f"{self.sym} Inc."}
            finally:
                tracker.leave()

        @property
        def fast_info(self):
            tracker.enter()
            try:
                time.sleep(tracker.delay)
                return _FastInfo()
            finally:
                tracker.leave()

    monkeypatch.setattr(yfinance, "Ticker", _Ticker)


def _quiet_io(monkeypatch, log):
    """Stub storage, Telegram and Claude. Returns the list of texts sent."""
    sent = []
    monkeypatch.setattr(cmd_trades, "load_user_trade_log", lambda cid: log)
    monkeypatch.setattr(cmd_trades, "send_typing_action", lambda *a, **k: None)
    monkeypatch.setattr(cmd_trades, "send_message", lambda text, *a, **k: sent.append(text) or True)
    monkeypatch.setattr(cmd_trades, "send_inline_keyboard",
                        lambda text, *a, **k: sent.append(text) or True)

    def _no_claude():
        raise RuntimeError("no Claude call in tests")
    import llm_client
    monkeypatch.setattr(llm_client, "_get_client", _no_claude)
    if hasattr(cmd_trades, "_get_client"):
        monkeypatch.setattr(cmd_trades, "_get_client", _no_claude)
    import earnings_checker
    monkeypatch.setattr(earnings_checker, "get_upcoming_earnings", lambda *a, **k: {})
    return sent


def _pos(t, kind="stock"):
    return {"ticker": t, "asset_type": kind, "entry_price": 90.0, "shares": 1,
            "stop_loss": 80.0, "target_price": 120.0, "opened_date": "2026-12-01"}


def test_positions_lookups_overlap_and_the_reply_keeps_every_holding(monkeypatch):
    tr = _Tracker()
    _fake_yf(monkeypatch, tr)
    stocks = ["AAPL", "MSFT", "NVDA", "AMZN", "META"]
    sent = _quiet_io(monkeypatch, {"open": [_pos(t) for t in stocks] + [_pos("BTC", "crypto")],
                                   "closed": []})
    out = (cmd_trades._cmd_trades("POSITIONS", "/positions", "1") or "") + "".join(sent)
    assert tr.peak >= 2, "lookups ran one after another"
    assert sorted(tr.info_calls) == sorted(stocks)
    for t in stocks + ["BTC"]:
        assert t in out


def test_positions_with_no_holdings_does_no_lookup(monkeypatch):
    tr = _Tracker()
    _fake_yf(monkeypatch, tr)
    _quiet_io(monkeypatch, {"open": [], "closed": []})
    out = cmd_trades._cmd_trades("POSITIONS", "/positions", "1") or ""
    assert "No holdings" in out and tr.info_calls == []


def _closed(t, ret, kind="stock"):
    return {"ticker": t, "asset_type": kind, "return_pct": ret, "timeframe": "short_term"}


def test_bestsetup_asks_once_per_ticker_concurrently_and_never_for_a_coin(monkeypatch):
    tr = _Tracker()
    sectors = {"AAPL": "Technology", "MSFT": "Technology", "XOM": "Energy", "CVX": "Energy"}
    _fake_yf(monkeypatch, tr, sector_for=lambda t: sectors.get(t, "Unknown"))
    closed = ([_closed("AAPL", 5)] * 3 + [_closed("MSFT", 4)] * 2 +
              [_closed("XOM", -3)] * 3 + [_closed("CVX", -2)] +
              [_closed("BTC", 9, "crypto")] * 2)
    _quiet_io(monkeypatch, {"open": [], "closed": closed})
    out = cmd_trades._cmd_trades("BESTSETUP", "/bestsetup", "1")
    assert sorted(tr.info_calls) == ["AAPL", "CVX", "MSFT", "XOM"], tr.info_calls
    assert tr.peak >= 2, "lookups ran one after another"
    assert "Technology" in out and "Energy" in out


def test_bestsetup_reuses_a_sector_already_on_the_record(monkeypatch):
    tr = _Tracker()
    _fake_yf(monkeypatch, tr)
    closed = [dict(_closed("AAPL", 5), _sector="Technology")] * 6
    _quiet_io(monkeypatch, {"open": [], "closed": closed})
    cmd_trades._cmd_trades("BESTSETUP", "/bestsetup", "1")
    assert tr.info_calls == []
