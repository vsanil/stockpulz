"""Three bugs found 2026-12-24 by reading the logs of green runs.

1. A NaN in the screener cache made its Supabase write fail, so the morning run
   found no fresh cache and screened live (2026-12-23, ~11 min instead of ~2).
2. Four send_message() calls passed parse_mode=, which send_message does not
   accept: the midday Portfolio Insights digest and the Position News alert never
   reached anyone, and two bot replies raised instead of answering.
3. The Alpaca snapshot call sent BRK-B with a hyphen; Alpaca rejects the whole
   500-symbol request over one unknown symbol, so every snapshot in that chunk
   was lost on every screen.
"""
import ast
import inspect
import math
from pathlib import Path

import pytest

import storage
import telegram_api

ROOT = Path(__file__).resolve().parent.parent


# ── 1. NaN never reaches a Supabase write ─────────────────────────────────────

def test_json_safe_replaces_non_finite_numbers_everywhere():
    import numpy as np
    data = {"a": float("nan"), "b": [1.5, float("inf"), {"c": -float("inf")}],
            "d": np.float64("nan"), "e": "nan", "f": 3, "g": None, "h": True}
    out = storage.json_safe(data)
    assert out == {"a": None, "b": [1.5, None, {"c": None}], "d": None,
                   "e": "nan", "f": 3, "g": None, "h": True}


def test_json_safe_leaves_finite_numbers_untouched():
    data = {"x": 0.1, "y": [2.0, -3.25], "z": 0}
    assert storage.json_safe(data) == data


class _Table:
    def __init__(self, sink):
        self.sink = sink

    def upsert(self, row, on_conflict=None):
        self.sink.append(row)
        return self

    def execute(self):
        return None


class _Client:
    def __init__(self):
        self.rows, self.rpcs = [], []

    def table(self, name):
        return _Table(self.rows)

    def rpc(self, name, params):
        self.rpcs.append(params)
        return _Table([])


def _backend():
    b = object.__new__(storage.SupabaseBackend)
    b._client = _Client()
    return b


def _no_nan(obj):
    if isinstance(obj, float):
        return math.isfinite(obj)
    if isinstance(obj, dict):
        return all(_no_nan(v) for v in obj.values())
    if isinstance(obj, list):
        return all(_no_nan(v) for v in obj)
    return True


def test_a_document_write_sends_no_nan():
    b = _backend()
    b.write("screener_cache.json", {"stocks": {"short_term": [{"rs_vs_spy": float("nan")}]}})
    (row,) = b._client.rows
    assert _no_nan(row["content"])
    assert row["content"]["stocks"]["short_term"][0]["rs_vs_spy"] is None


def test_a_row_write_sends_no_nan():
    b = _backend()
    b.write_user("user_trades.json", "1", {"open": [{"entry_price": float("inf")}]}, 3)
    (params,) = b._client.rpcs
    assert _no_nan(params["p_content"])


# ── 2. every Telegram send call matches the function's real signature ────────

_SEND_FUNCS = ("send_message", "send_inline_keyboard", "send_photo")


def _accepted(name):
    sig = inspect.signature(getattr(telegram_api, name))
    if any(p.kind is p.VAR_KEYWORD for p in sig.parameters.values()):
        return None
    return {p.name for p in sig.parameters.values()}


def _project_files():
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith((".venv/", "tests/", "graphify-out/")) or "/site-packages/" in rel:
            continue
        yield p


def _bad_send_kwargs(src, fname="<src>"):
    bad = []
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
        if name not in _SEND_FUNCS:
            continue
        ok = _accepted(name)
        if ok is None:
            continue
        for kw in node.keywords:
            if kw.arg is not None and kw.arg not in ok:
                bad.append(f"{fname}:{node.lineno} {name}({kw.arg}=)")
    return bad


def test_no_send_call_passes_an_argument_the_function_does_not_take():
    bad = []
    for p in _project_files():
        bad += _bad_send_kwargs(p.read_text(encoding="utf-8"), p.relative_to(ROOT).as_posix())
    assert not bad, "send calls with arguments the function rejects:\n" + "\n".join(bad)


def test_the_scan_can_see_an_offender():
    assert _bad_send_kwargs('send_message("x", chat_id=1, parse_mode="HTML")')


# ── 3. Alpaca snapshots survive class-share tickers ──────────────────────────

class _Resp:
    def __init__(self, code, data=None):
        self.status_code, self._data = code, data or {}

    def json(self):
        return self._data


def test_snapshots_keep_every_ticker_when_a_class_share_is_in_the_chunk(monkeypatch):
    import screener
    monkeypatch.setenv("ALPACA_KEY_ID", "k")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "s")
    sent = []

    def fake_get(url, headers=None, params=None, timeout=None):
        syms = params["symbols"].split(",")
        sent.append(syms)
        if any("-" in s for s in syms):          # what Alpaca does
            return _Resp(400)
        return _Resp(200, {s: {"latestTrade": {"p": 100.0}} for s in syms})

    monkeypatch.setattr(screener.requests, "get", fake_get)
    prices = screener._get_alpaca_snapshots(["AAPL", "BRK-B", "MSFT"])
    assert prices == {"AAPL": 100.0, "BRK-B": 100.0, "MSFT": 100.0}
    assert "BRK.B" in sent[0]
