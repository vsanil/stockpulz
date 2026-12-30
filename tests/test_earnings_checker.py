"""🔴 2026-12-30: a single Finnhub read timeout (10s) silently dropped the
WHOLE earnings-check feature for every caller that run — one network blip,
no retry at all. The canary's `runs.silent_failures` caught it exactly as
designed (see tests/test_silent_failures_check.py, which pins that message
shape as one it must NOT tolerate), but there was nothing to fix the next
timeout from recurring.

Fix mirrors ai_analyzer._call_claude_with_retry: retry ONLY a transient
network failure (timeout / dropped connection), never a non-transient one
(bad response, auth, parse error) — those are a different problem a retry
cannot cure.
"""
import requests

import earnings_checker as ec


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _payload(events):
    return {"earningsCalendar": events}


def test_no_api_key_skips_without_any_network_call(monkeypatch):
    monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
    calls = []
    monkeypatch.setattr(requests, "get", lambda *a, **k: calls.append(1) or _Resp(_payload([])))
    assert ec.get_upcoming_earnings(["AAPL"]) == {}
    assert calls == []


def test_happy_path_no_retry_needed(monkeypatch):
    monkeypatch.setenv("FINNHUB_API_KEY", "x")
    calls = []

    def _get(*a, **k):
        calls.append(1)
        return _Resp(_payload([{"symbol": "AAPL", "date": "2026-05-01"}]))

    monkeypatch.setattr(requests, "get", _get)
    result = ec.get_upcoming_earnings(["AAPL"])
    assert result == {"AAPL": "Fri May 1"}
    assert len(calls) == 1


def test_a_transient_timeout_is_retried_then_succeeds(monkeypatch, capsys):
    monkeypatch.setenv("FINNHUB_API_KEY", "x")
    sleeps = []
    monkeypatch.setattr(ec.time, "sleep", lambda s: sleeps.append(s))

    attempts = {"n": 0}

    def _get(*a, **k):
        attempts["n"] += 1
        if attempts["n"] < 2:
            raise requests.exceptions.Timeout("read timeout=10")
        return _Resp(_payload([{"symbol": "AAPL", "date": "2026-05-01"}]))

    monkeypatch.setattr(requests, "get", _get)
    result = ec.get_upcoming_earnings(["AAPL"])

    assert result == {"AAPL": "Fri May 1"}
    assert attempts["n"] == 2
    assert sleeps == [1.0]
    assert "transient, retrying" in capsys.readouterr().out


def test_a_connection_error_is_also_retried(monkeypatch):
    monkeypatch.setenv("FINNHUB_API_KEY", "x")
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    attempts = {"n": 0}

    def _get(*a, **k):
        attempts["n"] += 1
        if attempts["n"] < 2:
            raise requests.exceptions.ConnectionError("dropped")
        return _Resp(_payload([]))

    monkeypatch.setattr(requests, "get", _get)
    assert ec.get_upcoming_earnings(["AAPL"]) == {}
    assert attempts["n"] == 2


def test_persistent_timeout_exhausts_retries_and_degrades_to_empty(monkeypatch, capsys):
    monkeypatch.setenv("FINNHUB_API_KEY", "x")
    sleeps = []
    monkeypatch.setattr(ec.time, "sleep", lambda s: sleeps.append(s))
    attempts = {"n": 0}

    def _get(*a, **k):
        attempts["n"] += 1
        raise requests.exceptions.Timeout("read timeout=10")

    monkeypatch.setattr(requests, "get", _get)
    result = ec.get_upcoming_earnings(["AAPL"])

    assert result == {}
    # len(_RETRY_SLEEPS) + 1 total attempts, one sleep between each pair.
    assert attempts["n"] == len(ec._RETRY_SLEEPS) + 1
    assert len(sleeps) == len(ec._RETRY_SLEEPS)
    out = capsys.readouterr().out
    assert "Finnhub call failed" in out and "Skipping earnings check" in out


def test_a_non_transient_failure_is_never_retried(monkeypatch):
    """A bad response (e.g. auth/JSON error) is a different problem than a
    network blip — retrying it just delays the same inevitable failure."""
    monkeypatch.setenv("FINNHUB_API_KEY", "x")
    sleeps = []
    monkeypatch.setattr(ec.time, "sleep", lambda s: sleeps.append(s))
    attempts = {"n": 0}

    def _get(*a, **k):
        attempts["n"] += 1
        raise ValueError("not json")

    monkeypatch.setattr(requests, "get", _get)
    result = ec.get_upcoming_earnings(["AAPL"])

    assert result == {}
    assert attempts["n"] == 1
    assert sleeps == []
