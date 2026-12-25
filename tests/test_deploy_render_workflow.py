"""deploy_render.yml: an on-demand Render deploy through the repo secret.

It runs against production, so the guards are about what it must never do:
run on a schedule or a push, print the key, or change a service setting.
"""
from pathlib import Path

import yaml

WF = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "deploy_render.yml"


def _wf():
    return yaml.safe_load(WF.read_text(encoding="utf-8"))


def _run_script():
    return "\n".join(s.get("run", "") for s in _wf()["jobs"]["deploy"]["steps"])


def test_it_only_runs_when_dispatched_by_hand():
    on = _wf()[True]          # PyYAML reads the `on:` key as True
    assert set(on) == {"workflow_dispatch"}


def test_the_key_comes_from_the_secret_and_is_never_echoed():
    step = _wf()["jobs"]["deploy"]["steps"][0]
    assert step["env"]["RENDER_API_KEY"] == "${{ secrets.RENDER_API_KEY }}"
    for line in _run_script().splitlines():
        if line.strip().startswith(("echo", "printf")):
            assert "RENDER_API_KEY" not in line, line


def test_it_never_changes_a_service_setting():
    script = _run_script()
    assert "-X PATCH" not in script and "-X DELETE" not in script and "-X PUT" not in script
    posts = [l for l in script.splitlines() if "-X POST" in l]
    assert len(posts) == 1, posts        # the deploy request, nothing else
    assert "/deploys" in script.split("-X POST", 1)[1].split("\n\n", 1)[0]


def test_done_means_health_reports_the_deployed_commit():
    script = _run_script()
    assert 'if [ "$GOT" = "$WANT" ]' in script
    assert "exit 1" in script.split('if [ "$GOT" = "$WANT" ]', 1)[1]


def test_the_service_is_chosen_by_the_url_it_serves_not_the_name_alone():
    # Two services named stock-agent existed in Dec 2026; deploying the wrong
    # one would report success while the app kept serving old code.
    script = _run_script()
    assert "netloc == host" in script
    assert "expected exactly one" in script
