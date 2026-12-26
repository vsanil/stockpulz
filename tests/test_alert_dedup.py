"""Alert de-duplication across SEPARATE scheduled runs.

🔴 Until 2026-12-26 the keys lived in process memory, and every scheduled run is a
new process, so no cooldown outlived its run: 140 price-alert messages went out on
2026-12-21 for alerts documented as once per day. Every older dedup test passed,
because each one stayed inside a single process. `new_run()` is what they lacked.
"""
import json
import os
import subprocess
import sys
import textwrap
from datetime import datetime, timedelta, timezone

import pytest

import agent
import alert_dedup
import storage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Table:
    """The user_records rules that matter: atomic insert, version check."""

    def __init__(self):
        self.rows = {}
        self.calls = []
        self.fail = set()

    def _do(self, op):
        self.calls.append(op)
        if op in self.fail:
            raise RuntimeError("store is down")

    def supports_rows(self):
        return True

    def name(self):
        return "supabase"

    def read_live_keys(self, fn, now):
        self._do("load")
        return {k: c["exp"] for k, (c, _) in self.rows.items() if c["exp"] > now}

    def delete_expired_keys(self, fn, now):
        self._do("prune")
        self.rows = {k: r for k, r in self.rows.items() if r[0]["exp"] > now}

    def read_user(self, fn, key):
        self._do("read")
        return self.rows.get(key, (None, None))

    def write_user(self, fn, key, content, version):
        self._do("write")
        have = self.rows.get(key)
        if (have[1] if have else None) != version:
            return None
        self.rows[key] = (content, (version or 0) + 1)
        return self.rows[key][1]

    def delete_user(self, fn, key):
        self._do("delete")
        self.rows.pop(key, None)
        return True


@pytest.fixture
def table(monkeypatch):
    t = Table()
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("SUPABASE_KEY", "test")
    for var in ("DRY_RUN", "MOCK_DATA", "OWNER_ONLY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(storage, "get_storage_backend", lambda: t)
    return t


def new_run():
    """What a new GitHub Actions process starts with: no memory at all."""
    alert_dedup.reset()
    agent._marked_keys.clear()


@pytest.fixture
def clock(monkeypatch):
    class Clock:
        now = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)

        def advance(self, **kw):
            self.now += timedelta(**kw)
    c = Clock()
    monkeypatch.setattr(alert_dedup, "_now", lambda: c.now)
    return c


class TestAKeyOutlivesItsRun:
    def test_the_next_run_sees_it(self, table):
        agent._mark_alerted("k")
        new_run()
        assert agent._is_alerted("k")

    @pytest.mark.parametrize("hours", [None, 24, 72, 168, 720])
    def test_each_cooldown_lasts_its_full_length_and_then_ends(self, table, clock, hours):
        agent._mark_alerted("k", ttl_hours=hours)
        clock.advance(hours=(hours or 28) - 1)
        new_run()
        assert agent._is_alerted("k")
        clock.advance(hours=2)
        new_run()
        assert not agent._is_alerted("k")
        assert agent._mark_alerted("k") is True, "an expired key must be claimable again"

    def test_expired_rows_are_removed(self, table, clock):
        agent._mark_alerted("old", ttl_hours=1)
        clock.advance(hours=2)
        new_run()
        agent._is_alerted("anything")
        assert table.rows == {}

    def test_an_expired_row_that_was_not_pruned_is_taken_over(self, table, clock):
        table.fail.add("prune")
        agent._mark_alerted("k", ttl_hours=1)
        clock.advance(hours=2)
        new_run()
        assert agent._mark_alerted("k") is True
        new_run()
        assert agent._is_alerted("k")

    def test_clearing_re_arms_the_next_run(self, table):
        agent._mark_alerted("k")
        new_run()
        agent._clear_alerted("k")
        new_run()
        assert not agent._is_alerted("k")

    def test_clearing_a_key_nobody_set_makes_no_request(self, table):
        """Hold/fold clears a key for every healthy position on every run."""
        agent._is_alerted("warm up")
        table.calls.clear()
        agent._clear_alerted("never set")
        assert table.calls == []

    def test_a_suppressed_repeat_costs_no_request(self, table):
        agent._mark_alerted("k")
        new_run()
        agent._is_alerted("k")
        table.calls.clear()
        for _ in range(50):
            assert agent._is_alerted("k")
        assert table.calls == []


class TestTwoRunsAtTheSameMoment:
    def test_only_one_wins_the_key(self, table):
        assert not agent._is_alerted("k")                  # run A loads: nothing there
        table.rows["k"] = ({"exp": "2999-01-01T00:00:00Z"}, 1)   # run B gets in first
        assert agent._mark_alerted("k") is False

    def test_the_loser_does_not_send_the_stop_alert(self, table, monkeypatch):
        """close_check and price_alerts both start at 15:30 and share this key."""
        sent = []
        monkeypatch.setattr(agent, "send_message", lambda *a, **k: sent.append(a[0]) or True)
        picks = {"stocks": {"short_term": [
            {"ticker": "AAA", "entry_price": 100.0, "stop_loss": 95.0}]}}
        agent._is_alerted("warm up")
        key = f"U1:AAA:{agent.et_today().isoformat()}"
        table.rows[key] = ({"exp": "2999-01-01T00:00:00Z"}, 1)
        agent._check_picks_stop_loss({"AAA": 90.0}, picks, "U1")
        assert sent == []


class TestWhenTheStoreIsDown:
    """Decided: send. A missed stop alert can cost money, a repeat cannot."""

    def test_unreadable_store_sends_and_says_so(self, table, capsys):
        table.fail |= {"load", "read", "write"}
        assert not agent._is_alerted("k")
        assert agent._mark_alerted("k") is True
        assert "::error title=Alert de-duplication degraded::" in capsys.readouterr().out

    def test_the_run_still_deduplicates_within_itself(self, table):
        table.fail |= {"load", "read", "write"}
        agent._mark_alerted("k")
        assert agent._is_alerted("k")

    def test_a_failed_save_is_loud(self, table, capsys):
        table.fail.add("write")
        assert agent._mark_alerted("k") is True
        assert "::error title=Alert de-duplication degraded::" in capsys.readouterr().out

    def test_falling_back_to_the_gist_is_loud(self, table, monkeypatch, capsys):
        monkeypatch.setattr(table, "supports_rows", lambda: False)
        assert not agent._is_alerted("k")
        assert "::error title=" in capsys.readouterr().out

    def test_the_log_does_not_name_the_user(self, table, capsys):
        """Run logs are public."""
        table.fail.add("write")
        agent._mark_alerted("stophit_123456789_AAPL")
        assert "123456789" not in capsys.readouterr().out


class TestTestRunsNeverSilenceRealAlerts:
    @pytest.mark.parametrize("var,val", [("DRY_RUN", "true"), ("MOCK_DATA", "true"),
                                         ("OWNER_ONLY", "1")])
    def test_a_test_run_does_not_touch_the_store(self, table, monkeypatch, var, val):
        monkeypatch.setenv(var, val)
        agent._mark_alerted("vix_high_2026-12-21")
        assert agent._is_alerted("vix_high_2026-12-21")
        assert table.calls == []

    def test_the_workflow_default_false_is_not_a_test_run(self, table, monkeypatch):
        monkeypatch.setenv("DRY_RUN", "false")
        monkeypatch.setenv("OWNER_ONLY", "")
        agent._mark_alerted("k")
        assert "k" in table.rows


class TestTheRealAlerts:
    """The two alerts behind the repeats measured on 2026-12-21, end to end."""

    @pytest.fixture
    def price_run(self, table, monkeypatch):
        out = []
        monkeypatch.setattr(agent, "_log_cron_run", lambda m: None)
        monkeypatch.setattr(agent, "_stock_session_open", lambda now: True)
        monkeypatch.setattr(agent, "check_all_alerts", lambda **k: 0)
        monkeypatch.setattr(agent, "load_picks", lambda: None)
        monkeypatch.setattr(agent, "_all_recipients", lambda: ["U1"])
        monkeypatch.setattr(agent, "load_user_trade_log", lambda uid: {
            "open": [{"ticker": "AAA", "entry_price": 80.0, "target_price": 100.0}],
            "watchlist": ["BBB"]})
        monkeypatch.setattr(agent, "_download_prices", lambda *a, **k: {"AAA": 97.0})
        monkeypatch.setattr(agent, "_watch_move_quote", lambda t: (104.0, 100.0))
        ok = {"U1": True}

        def _broadcast(payloads):
            assert all("dedup_keys" not in p for p in payloads)
            out.extend(p["text"] for p in payloads)
            return {p["chat_id"]: ok["U1"] for p in payloads}
        monkeypatch.setattr(agent, "broadcast_all", _broadcast)

        def _run():
            new_run()
            before = len(out)
            agent.run_price_alerts()
            return out[before:]
        _run.ok = ok
        return _run

    def test_the_second_run_of_the_day_sends_nothing(self, price_run):
        first = price_run()
        assert len(first) == 2, first
        assert price_run() == []
        assert price_run() == []

    def test_a_failed_send_is_retried_by_the_next_run(self, price_run):
        price_run.ok["U1"] = False
        assert len(price_run()) == 2
        price_run.ok["U1"] = True
        assert len(price_run()) == 2
        assert price_run() == []

    def test_a_stop_hit_is_sent_once_and_a_failed_one_again(self, table, monkeypatch):
        sent, ok = [], [False]
        monkeypatch.setattr(agent, "load_user_trade_log", lambda uid: {
            "open": [{"ticker": "BNB", "entry_price": 651.0, "stop_loss": 645.0}]})
        monkeypatch.setattr(agent, "send_inline_keyboard",
                            lambda *a, **k: sent.append(a[0]) or ok[0])
        for expected, delivered in ((1, False), (2, True), (2, True), (2, True)):
            ok[0] = delivered
            new_run()
            agent._check_hold_or_fold("U1", {"BNB": 570.0})
            assert len(sent) == expected

    def test_the_weekly_cash_note_is_weekly(self, table, clock):
        """Its key names the week, but it was stored for only 28 hours."""
        args = ("U1", {"portfolio": {"portfolio_size": 1000}},
                [{"ticker": "AAA", "entry_price": 100.0, "shares": 9.5}], {"AAA": 100.0})
        assert agent._check_cash_position(*args)
        for _ in range(3):
            clock.advance(days=2)
            new_run()
            assert not agent._check_cash_position(*args)


class TestEveryHolderIsTold:
    """🔴 These keys once named only the ticker, so the first user in the loop
    used the key up and every other holder of that ticker was told nothing."""

    @pytest.fixture
    def two_holders(self, table, monkeypatch):
        import time
        import types
        now = time.time()
        ticker = types.SimpleNamespace(
            news=[{"title": "AAA beats earnings and raises guidance", "publisher": "P",
                   "link": "", "providerPublishTime": now - 60}],
            info={"earningsTimestamp": now + 30 * 3600})
        monkeypatch.setitem(sys.modules, "yfinance",
                            types.SimpleNamespace(Ticker=lambda s: ticker))
        monkeypatch.setattr(agent, "_log_cron_run", lambda m: None)
        monkeypatch.setattr(agent, "_all_recipients", lambda: ["U1", "U2"])
        monkeypatch.setattr(agent, "_is_quiet_hours", lambda uid: False)
        monkeypatch.setattr(agent, "get_user_config", lambda uid: {})
        monkeypatch.setattr(agent, "load_user_trade_log",
                            lambda uid: {"open": [{"ticker": "AAA"}]})
        got = []
        monkeypatch.setattr(agent, "send_message",
                            lambda text, chat_id=None: got.append(chat_id) or True)
        monkeypatch.setattr(agent, "broadcast_all", lambda ps: (
            got.extend(p["chat_id"] for p in ps), {p["chat_id"]: True for p in ps})[1])
        return got

    @pytest.mark.parametrize("job", ["run_news_check", "run_pre_earnings_guidance"])
    def test_both_get_it_once(self, two_holders, job):
        getattr(agent, job)()
        assert sorted(two_holders) == ["U1", "U2"]
        new_run()
        getattr(agent, job)()
        assert sorted(two_holders) == ["U1", "U2"], "the next run must not repeat it"


def test_a_news_story_is_recognised_by_a_really_separate_process(tmp_path):
    """Two real interpreters with different hash seeds: hash(title) differs
    between them, which is why the news key could never match across runs."""
    script = tmp_path / "run.py"
    script.write_text(textwrap.dedent("""
        import json, os, sys, time, types
        sys.path.insert(0, sys.argv[1]); db = sys.argv[2]
        os.environ.update(SUPABASE_URL="x", SUPABASE_KEY="x", GIST_ID="x",
                          TELEGRAM_BOT_TOKEN="x", TELEGRAM_CHAT_ID="1")
        import agent, storage
        from tests.test_alert_dedup import Table
        t = Table()
        if os.path.exists(db):
            t.rows = {k: tuple(v) for k, v in json.load(open(db)).items()}
        storage.get_storage_backend = lambda: t
        agent._log_cron_run = lambda m: None
        agent._all_recipients = lambda: ["U1"]
        agent._is_quiet_hours = lambda uid: False
        agent.get_user_config = lambda uid: {}
        agent.load_user_trade_log = lambda uid: {"open": [{"ticker": "AAA"}]}
        sent = []
        agent.send_message = lambda *a, **k: sent.append(a[0]) or True
        story = {"title": "AAA beats earnings and raises guidance", "publisher": "P",
                 "link": "", "providerPublishTime": time.time() - 60}
        sys.modules["yfinance"] = types.SimpleNamespace(
            Ticker=lambda s: types.SimpleNamespace(news=[story]))
        agent.run_news_check()
        json.dump(t.rows, open(db, "w"))
        print("SENT", len(sent))
    """), encoding="utf-8")
    counts = []
    for seed in ("1", "2"):
        env = {k: v for k, v in os.environ.items()
               if k not in ("DRY_RUN", "MOCK_DATA", "OWNER_ONLY")}
        env.update(PYTHONHASHSEED=seed, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        p = subprocess.run([sys.executable, str(script), ROOT, str(tmp_path / "db.json")],
                           capture_output=True, text=True, encoding="utf-8",
                           env=env, timeout=180)
        assert p.returncode == 0, p.stderr[-2000:]
        counts.append(p.stdout.strip().splitlines()[-1])
    assert counts == ["SENT 1", "SENT 0"]


class TestSupabaseQueries:
    class Client:
        """Records the PostgREST calls and serves rows one page at a time."""

        def __init__(self, n):
            self.rows = [{"chat_id": f"k{i:05d}", "content": {"exp": "2999"}} for i in range(n)]
            self.log = []

        def __getattr__(self, op):
            def _call(*a, **k):
                self.log.append((op, *a))
                if op == "range":
                    self.page = self.rows[a[0]:a[1] + 1]
                if op == "execute":
                    return type("R", (), {"data": self.page})()
                return self
            return _call

    @pytest.mark.parametrize("n", [0, 1, 999, 1000, 2500])
    def test_every_page_is_read(self, n):
        """The API caps a response at 1000 rows; stopping there forgets alerts."""
        sb = object.__new__(storage.SupabaseBackend)
        sb._client = self.Client(n)
        assert len(sb.read_live_keys("alert_dedup", "2026")) == n
        assert ("gt", "content->>exp", "2026") in sb._client.log

    def test_pruning_only_touches_expired_rows_of_this_file(self):
        sb = object.__new__(storage.SupabaseBackend)
        sb._client = self.Client(0)
        sb._client.page = []
        sb.delete_expired_keys("alert_dedup", "2026")
        assert ("eq", "filename", "alert_dedup") in sb._client.log
        assert ("lte", "content->>exp", "2026") in sb._client.log
