"""
earnings_checker.py — Fetch upcoming earnings dates for S&P 500 candidates.

One Finnhub API call covers all tickers for the next N days.
Returns a dict so the screener and analyzer can flag high-risk picks.
"""

import os
import time
import requests
from datetime import date, timedelta
from datefmt import strftime_portable

FINNHUB_BASE = "https://finnhub.io/api/v1"

# A read timeout/dropped connection is worth one retry before giving up for
# the day — same transient/permanent split as ai_analyzer._call_claude_with_retry.
_RETRY_SLEEPS = (1.0, 2.0)


def _is_transient(exc: Exception) -> bool:
    return isinstance(exc, (requests.exceptions.Timeout, requests.exceptions.ConnectionError))


def get_upcoming_earnings(tickers: list[str], days_ahead: int = 5) -> dict[str, str]:
    """
    Returns {ticker: "Thu May 1"} for stocks in `tickers` that report earnings
    within the next `days_ahead` calendar days.

    Uses Finnhub calendar/earnings (one API call — free tier supports it).
    Returns {} gracefully if the API key is missing or the call fails.
    """
    api_key = os.environ.get("FINNHUB_API_KEY", "")
    if not api_key:
        print("[earnings_checker] No FINNHUB_API_KEY — skipping earnings check.")
        return {}

    today    = date.today()
    end_date = today + timedelta(days=days_ahead)

    attempts = len(_RETRY_SLEEPS) + 1
    events = None
    for i in range(attempts):
        try:
            resp = requests.get(
                f"{FINNHUB_BASE}/calendar/earnings",
                params={
                    "from":  today.isoformat(),
                    "to":    end_date.isoformat(),
                    "token": api_key,
                },
                timeout=10,
            )
            resp.raise_for_status()
            events = resp.json().get("earningsCalendar", [])
            break
        except Exception as exc:
            if i == attempts - 1 or not _is_transient(exc):
                print(f"[earnings_checker] Finnhub call failed ({exc}). Skipping earnings check.")
                return {}
            nap = _RETRY_SLEEPS[i]
            print(f"[earnings_checker] Finnhub {type(exc).__name__} on attempt "
                  f"{i + 1}/{attempts} — transient, retrying in {nap:.0f}s")
            time.sleep(nap)

    ticker_set = set(tickers)
    result: dict[str, str] = {}

    for event in events:
        sym = event.get("symbol", "")
        dt  = event.get("date", "")
        if sym not in ticker_set or not dt:
            continue
        try:
            d = date.fromisoformat(dt)
            result[sym] = strftime_portable(d, "%a %b %-d")   # e.g. "Thu May 1"
        except ValueError:
            pass

    print(f"[earnings_checker] {len(result)} ticker(s) report earnings in next {days_ahead} days: "
          f"{list(result.keys())[:10]}{'...' if len(result) > 10 else ''}")
    return result
