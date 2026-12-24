"""Real-process regressions for external projects: cancellation, replies and undecided operations."""
from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from duress.external import artifacts, services
from duress.external.manifest import load_project
from duress.external.onboarding import initialize
from duress.store import group_exists


def wait_for(condition, seconds=30):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = condition()
        if found:
            return found
        time.sleep(0.05)
    raise AssertionError("condition was not reached")


@pytest.mark.parametrize("signum, background", [(signal.SIGTERM, False), (signal.SIGTERM, True), (signal.SIGHUP, False)])
def test_a_terminated_check_stops_the_application_and_removes_its_files(tmp_path, signum, background):
    config = initialize(tmp_path / "owned", "owned")
    application = config.with_name("app.py")
    application.write_text(application.read_text().replace(
        "        event = json.loads(body)", "        import time; time.sleep(8)\n        event = json.loads(body)"))
    home = tmp_path / "home"
    # A shell script starts its background jobs with SIGINT ignored.
    interrupt = signal.SIG_IGN if background else signal.default_int_handler
    run = subprocess.Popen([sys.executable, "-m", "duress.cli", "check", "--config", str(config)],
                           env={**os.environ, "DURESS_HOME": str(home)}, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, start_new_session=True,
                           preexec_fn=lambda: (signal.signal(signal.SIGINT, interrupt),
                                               signal.signal(signal.SIGHUP, signal.SIG_DFL)))
    store = home / "projects" / "owned"
    try:
        [pidfile] = wait_for(lambda: [p for p in (store / "run").glob("*.pid*") if "-init" not in p.name])
        group = json.loads(pidfile.read_text())["pgid"]
        time.sleep(0.5)  # let the first delivery reach the slow handler
        run.send_signal(signum)
        output, _ = run.communicate(timeout=25)
    finally:
        if run.poll() is None:
            run.kill()
            run.communicate()
    assert run.returncode == 130, output.decode()
    assert not group_exists(group)
    assert not list((store / "run").glob("*.pid*"))
    assert not list(store.glob("duress-*"))
    [record] = (store / "investigations").glob("*.json")
    assert json.loads(record.read_text())["payload"]["status"] == "interrupted"


@pytest.mark.asyncio
@pytest.mark.parametrize("reply", ['{"status":200,"scope":["a"]}', '"accepted"'])
async def test_any_json_reply_reaches_a_business_verdict(tmp_path, reply):
    config = initialize(tmp_path / "owned", "owned")
    application = config.with_name("app.py")
    application.write_text(application.read_text().replace('{"status":"accepted"}', reply))
    project = load_project(config)
    record = await services.trial(project, project.manifest.scenarios[0], tmp_path / "home")
    assert record["verdict"]["status"] == "PASS", record["verdict"]


@pytest.mark.asyncio
async def test_a_health_reply_that_is_not_an_object_means_not_ready(tmp_path):
    config = initialize(tmp_path / "owned", "owned")
    application = config.with_name("app.py")
    application.write_text(application.read_text().replace(
        'json.dumps({"instance":os.environ["DURESS_INSTANCE"]}).encode()', 'b\'"ok"\''))
    project = load_project(config)
    record = await services.trial(project, project.manifest.scenarios[0], tmp_path / "home")
    reasons = record["verdict"]["reasons"]
    assert record["verdict"]["status"] == "INCONCLUSIVE" and "target_not_ready" in reasons
    assert not any(reason.startswith("harness_error") for reason in reasons)


@pytest.fixture
def undecided(tmp_path, monkeypatch):
    """An operation on an application that never starts, after a compatible artifact."""
    config = initialize(tmp_path / "owned", "owned")
    config.write_text(config.read_text().replace('"serve"]', '"absent"]').replace(
        'first="2xx", duplicate="2xx"', 'first="2xx"'))
    application = config.with_name("app.py")
    application.write_text(application.read_text().replace("class Handler", "if sys.argv[1] == 'absent': sys.exit(3)\nclass Handler"))
    monkeypatch.setattr(artifacts, "preflight", lambda payload, project: project.manifest.scenarios[0])
    payload = {"dna_id": "a" * 64, "characterization": {"p0": 1.0},
               "reproducer": {"failure_signature": {"check": "x@1", "kind": "k", "roles": []}}}
    return config, payload, tmp_path / "home"


@pytest.mark.asyncio
async def test_reduction_of_an_application_that_never_starts_is_inconclusive(undecided):
    config, payload, home = undecided
    result = await artifacts.reduce(config, payload, home=home)
    assert result["candidates"], "the starter must offer at least one removal"
    assert result["outcome"] == "INCONCLUSIVE" and "target_not_ready" in result["reason"]


@pytest.mark.asyncio
async def test_verification_says_why_the_control_was_not_reestablished(undecided):
    config, payload, home = undecided
    result = await artifacts.verify(config, config, payload, home=home)
    assert result["outcome"] == "INCONCLUSIVE" and "target_not_ready" in result["reason"]


def test_reports_and_exit_code_survive_a_closed_terminal_pipe(tmp_path):
    config = initialize(tmp_path / "owned", "owned")
    reader, writer = os.pipe()
    os.close(reader)
    run = subprocess.run([sys.executable, "-m", "duress.cli", "check", "--config", str(config), "--json",
                          "--output", str(tmp_path / "result.json"), "--junit", str(tmp_path / "result.xml")],
                         env={**os.environ, "DURESS_HOME": str(tmp_path / "home")}, stdout=writer,
                         stderr=subprocess.PIPE, timeout=110)
    os.close(writer)
    verdict = json.loads((tmp_path / "result.json").read_text())["verdict"]
    assert (tmp_path / "result.xml").exists()
    # A loaded machine can make the run INCONCLUSIVE; the exit code must say the same thing.
    assert run.returncode == {"PASS": 0, "INCONCLUSIVE": 2}[verdict], run.stderr.decode()


@pytest.mark.parametrize("signum", [signal.SIGTERM, signal.SIGHUP])
def test_a_terminated_server_stops_the_application_it_runs(tmp_path, signum):
    root = Path(__file__).resolve().parents[2]
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-m", "duress.cli", "serve", "--port", str(port)], cwd=root,
                              env={**os.environ, "DURESS_HOME": str(tmp_path)}, stdout=subprocess.DEVNULL,
                              stderr=subprocess.STDOUT, start_new_session=True,
                              preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_DFL))
    url = f"http://127.0.0.1:{port}"

    def healthy():
        try:
            return httpx.get(url + "/api/health", timeout=2, trust_env=False).status_code == 200
        except httpx.HTTPError:
            return False

    try:
        wait_for(healthy, 60)
        started = httpx.post(url + "/api/investigations", json={"target_id": "razorpay-vulnerable", "mode": "exhaustive"},
                             trust_env=False, timeout=30)
        assert started.status_code == 202, started.text
        [pidfile] = wait_for(lambda: list((tmp_path / "run").glob("*.pid*")), 60)
        group = json.loads(pidfile.read_text())["pgid"]
        server.send_signal(signum)
        server.wait(timeout=60)
    finally:
        if server.poll() is None:
            server.kill()
            server.wait()
    assert not group_exists(group)
    [record] = (tmp_path / "investigations").glob("*.json")
    assert json.loads(record.read_text())["status"] == "failed"
