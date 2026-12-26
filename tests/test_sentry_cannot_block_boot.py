"""Error reporting must never stop the app from starting (2026-12-25).

sentry-sdk 3.x removed the `send_default_pii` option. webhook.py passed it, so
the app raised TypeError at import and every Render deploy from 12-24 failed at
start-up, leaving old code live. The boot check missed it because it ran without
SENTRY_DSN, which skips the set-up code entirely.
"""
import ast
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def _init_calls(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "init"
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "sentry_sdk"):
            yield node, parents


def _project_files():
    for p in ROOT.glob("*.py"):
        yield p
    yield from (ROOT / "scripts").glob("*.py")


def test_no_sentry_init_passes_an_option_sentry_3_removed():
    bad = [f"{p.name}:{n.lineno}" for p in _project_files() for n, _ in _init_calls(p)
           if any(k.arg == "send_default_pii" for k in n.keywords)]
    assert not bad, bad


def test_every_sentry_init_is_inside_a_try():
    unguarded = []
    for p in _project_files():
        for node, parents in _init_calls(p):
            cur, guarded = node, False
            while cur in parents:
                cur = parents[cur]
                if isinstance(cur, ast.Try):
                    guarded = True
                    break
            if not guarded:
                unguarded.append(f"{p.name}:{node.lineno}")
    assert not unguarded, unguarded
    assert any(True for p in _project_files() for _ in _init_calls(p)), "scan found no init call at all"


def test_the_boot_check_runs_the_sentry_path_on_renders_python():
    wf = yaml.safe_load((ROOT / ".github/workflows/boot_check.yml").read_text(encoding="utf-8"))
    job = wf["jobs"]["boot"]
    assert "3.14" in job["strategy"]["matrix"]["python"]
    start = [s for s in job["steps"] if s.get("name", "").startswith("Start with")][0]
    assert start["env"].get("SENTRY_DSN"), "without a DSN the Sentry set-up code never runs"


def _boot_wf():
    return yaml.safe_load((ROOT / ".github/workflows/boot_check.yml").read_text(encoding="utf-8"))


def test_the_boot_check_runs_daily_and_by_hand():
    on = _boot_wf()[True]          # PyYAML reads `on:` as True
    assert "workflow_dispatch" in on
    assert len(on["schedule"]) == 1
    minute, hour, dom, mon, dow = on["schedule"][0]["cron"].split()
    assert (dom, mon, dow) == ("*", "*", "*"), "must run every day"


def test_a_failed_scheduled_run_tells_the_owner():
    steps = _boot_wf()["jobs"]["boot"]["steps"]
    notify = [s for s in steps if "sendMessage" in s.get("run", "")]
    assert len(notify) == 1
    assert "failure()" in notify[0]["if"] and "schedule" in notify[0]["if"]
    assert "parse_mode" not in notify[0]["run"]
    assert '[ "$CODE" = "200" ]' in notify[0]["run"], "a failed DM must not pass silently"


def test_telegram_secrets_never_reach_the_app_start_step():
    for step in _boot_wf()["jobs"]["boot"]["steps"]:
        if "sendMessage" in step.get("run", ""):
            continue
        blob = yaml.safe_dump(step)
        assert "TELEGRAM" not in blob, step.get("name")
