"""Regressions for the stability audit (docs/DECISIONS.md, D-RELEASE-11)."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import threading
import time
from types import SimpleNamespace

import pytest
import uvicorn
from typer.testing import CliRunner

from duress import cli, preflight, services, verify
from duress.dna import DnaError
from duress.external.storage import _key_is_sensitive
from duress.hosts import hosted_mode
from duress.limits import Limits
from duress.models import AggregateVerdict, FailureSignature, ScenarioResult, TrialVerdict
from duress.provider_stub import StubServer
from duress.store import current_process_owner, process_is_same_owner, run_in_thread
from duress.target import TrialConfig, TrialSupervisor, run_trial

from ..engine import built

# A loaded host may miss the product's start-up budgets; these tests are not about them.
PATIENT = Limits().with_phase("prepare", 40.0).with_phase("readiness", 40.0)
SIGNATURE = FailureSignature(check="INV-1@1", kind="duplicate_fulfilment", roles=["order:A"])


# --- verify-fix never states something the candidate run contradicted -------- #
def _aggregate(status: str, valid: int, fail: int, inconclusive: int = 0) -> ScenarioResult:
    return ScenarioResult(
        template_id="S3", scenario_id="S3", params={}, observations=[],
        verdicts=[TrialVerdict(status="FAIL", signature=SIGNATURE)] * fail,
        result=AggregateVerdict(
            status=status, valid=valid, fail=fail, inconclusive=inconclusive,
            trials=valid + inconclusive, signature=SIGNATURE if fail else None,
            signature_counts={SIGNATURE.key: fail} if fail else {},
            reasons=[], budget_exhausted=False,
        ),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("candidate", "outcome"),
    [
        (_aggregate("PASS", 20, 0), "VERIFIED"),
        (_aggregate("FAIL", 4, 1), "NOT_VERIFIED"),
        (_aggregate("INCONCLUSIVE", 3, 0, 9), "INCONCLUSIVE"),
    ],
)
async def test_only_a_verified_outcome_states_the_failure_was_not_observed(
    monkeypatch, tmp_path, candidate, outcome
):
    results = iter([_aggregate("FAIL", 10, 10), candidate])

    async def accepted(*args, **kwargs):
        document = SimpleNamespace(signature=lambda: SIGNATURE, characterization={"p0": 1.0})
        return SimpleNamespace(rejected=None, document=document, scenario=object())

    async def fake_run(config):
        return next(results)

    monkeypatch.setattr(verify, "preflight_async", accepted)
    monkeypatch.setattr(verify, "run_scenario", fake_run)
    monkeypatch.setattr(verify, "OperationConfig", lambda **kwargs: kwargs)
    run = await verify.verify_document(
        {}, dna_id="d", vulnerable_profile=SimpleNamespace(target_id="bad"),
        candidate_profile=SimpleNamespace(target_id="candidate"), stub=None, workdir_root=tmp_path,
    )
    assert run.outcome.outcome == outcome
    assert ("was not observed" in run.outcome.statement) is (outcome == "VERIFIED")


# --- an ambient proxy never sees loopback traffic ---------------------------- #
@pytest.mark.asyncio
async def test_bundled_trial_ignores_an_ambient_proxy(registry, tmp_path, monkeypatch):
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    with StubServer() as stub:
        observation = await run_trial(TrialConfig(
            profile=registry.get("razorpay-fixed"), scenario=built(registry, "razorpay-fixed", "S1"),
            stub=stub, workdir_root=tmp_path, home=tmp_path,
            limits=PATIENT,
        ))
    assert observation.target_ready, observation.harness_errors
    assert [item.status_code for item in observation.attempts] == [200]


# --- cancellation leaves nothing behind -------------------------------------- #
@pytest.mark.asyncio
@pytest.mark.parametrize("cancels", [1, 2])
async def test_cancelled_trial_removes_its_workdir_pidfile_and_log(
    registry, stub, tmp_path, cancels
):
    work, home = tmp_path / "work", tmp_path / "home"
    work.mkdir()
    supervisor = TrialSupervisor(TrialConfig(
        profile=registry.get("razorpay-fixed"), scenario=built(registry, "razorpay-fixed", "S1"),
        stub=stub, workdir_root=work, home=home, limits=PATIENT,
    ))
    task = asyncio.create_task(supervisor.run())
    deadline = time.monotonic() + 60
    while not supervisor.pidfile_written and time.monotonic() < deadline:
        await asyncio.sleep(0.01)
    assert supervisor.pidfile_written
    for _ in range(cancels):  # the second one interrupts settlement, as shutdown does
        task.cancel()
        await asyncio.sleep(0.01)
    with pytest.raises(asyncio.CancelledError):
        await task
    assert list(work.iterdir()) == []
    assert list((home / "run").glob("*.pid")) == []
    assert supervisor.log_handle is None


def test_an_undeletable_pidfile_does_not_replace_the_result(monkeypatch):
    from duress import target

    def refuse(home, trial_id):
        raise PermissionError(trial_id)

    monkeypatch.setattr(target, "remove_pidfile", refuse)
    supervisor = object.__new__(TrialSupervisor)
    supervisor.home, supervisor.trial_id, supervisor.pidfile_written = None, "t", True
    supervisor._drop_pidfile()
    assert supervisor.pidfile_written  # left for the next sweep


@pytest.mark.asyncio
async def test_cancelled_differential_is_recorded_as_failed(registry, tmp_path, monkeypatch):
    async def interrupted(config):
        raise asyncio.CancelledError

    monkeypatch.setenv("DURESS_HOME", str(tmp_path))
    monkeypatch.setattr(services, "run_scenario", interrupted)
    with pytest.raises(asyncio.CancelledError):
        await services.differential(services.Workspace.discover(), differential_id="diff-x")
    record = json.loads((tmp_path / "differentials" / "diff-x.json").read_text())
    assert record["status"] == "failed"
    assert record["error"].startswith("CancelledError")


# --- the server stays observable and stoppable ------------------------------- #
def test_starting_the_stub_leaves_server_logging_alone():
    names = ("uvicorn", "uvicorn.error", "uvicorn.access")
    loggers = [logging.getLogger(name) for name in names]
    saved = [(item.level, item.handlers[:], item.propagate) for item in loggers]
    try:
        uvicorn.Config(lambda: None, log_level="info")
        before = [(item.level, item.handlers[:], item.propagate) for item in loggers]
        with StubServer():
            pass
        assert [(item.level, item.handlers[:], item.propagate) for item in loggers] == before
    finally:
        for item, (level, handlers, propagate) in zip(loggers, saved, strict=True):
            item.setLevel(level)
            item.handlers[:] = handlers
            item.propagate = propagate


def test_serve_bounds_graceful_shutdown(monkeypatch):
    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: seen.update(kwargs))
    assert CliRunner().invoke(cli.app, ["serve"]).exit_code == 0
    # Settling a target takes a few more seconds; ``docker stop`` allows ten.
    assert 0 < seen["timeout_graceful_shutdown"] <= 5


@pytest.mark.asyncio
async def test_preflight_runs_init_db_off_the_event_loop(monkeypatch):
    seen = []
    monkeypatch.setattr(preflight, "preflight_payload",
                        lambda *a, **k: preflight.PreflightOutcome(None, document=object(), scenario=object()))
    monkeypatch.setattr(preflight, "_check_target_contract",
                        lambda *a: seen.append(threading.current_thread()))
    await preflight.preflight_async({}, profile=None)
    assert seen and seen[0] is not threading.main_thread()


# --- identities and shared settings ------------------------------------------ #
@pytest.mark.skipif(sys.platform == "linux", reason="Linux reads /proc, not ps")
def test_process_identity_survives_a_timezone_change(monkeypatch):
    monkeypatch.setenv("TZ", "Asia/Kolkata")
    owner = current_process_owner()
    monkeypatch.setenv("TZ", "America/New_York")
    assert process_is_same_owner(owner["pid"], owner["start_time"]) is True


@pytest.mark.parametrize(("value", "expected"), [
    ("1", True), ("true", True), (" YES ", True), ("on", True),
    ("", False), ("0", False), ("false", False), ("off", False),
])
def test_hosted_mode_has_one_reading(monkeypatch, value, expected):
    from duress.api import Settings

    monkeypatch.setenv("DURESS_HOSTED", value)
    assert hosted_mode() is expected
    assert Settings.from_env().hosted is expected


@pytest.mark.parametrize("key", ["author_id", "authorized_at", "authorized_amount", "authority"])
def test_business_columns_are_not_mistaken_for_credentials(key):
    assert not _key_is_sensitive(key)


@pytest.mark.parametrize("key", [
    "auth", "x-auth", "authHeader", "authkey", "oauth", "oauth2", "OAuth2", "basicauth", "authcode",
    "Authorization", "authorisation", "auth_token", "auth_order", "dsn", "dbdsn", "database_dsn", "client_secret", "apiKey",
])
def test_credential_keys_are_still_recognised(key):
    assert _key_is_sensitive(key)


# --- exit codes: 1 is reserved for an observed failure ------------------------ #
@pytest.mark.parametrize(("error", "code"), [
    (ValueError("bad parameters"), 3), (KeyError("no-such-target"), 3), (DnaError("not failing"), 2),
])
def test_dna_build_separates_bad_input_from_missing_evidence(monkeypatch, error, code):
    async def build(*args, **kwargs):
        raise error

    monkeypatch.setattr(cli, "build_dna", build)
    assert CliRunner().invoke(cli.app, ["dna", "build", "razorpay-fixed"]).exit_code == code


def test_an_unexpected_crash_does_not_exit_with_the_fail_code(monkeypatch, capsys):
    def crash():
        raise TimeoutError("stub did not start")

    monkeypatch.setattr(cli, "app", crash)
    with pytest.raises(SystemExit) as stopped:
        cli.main()
    assert stopped.value.code == 3
    assert "stub did not start" in capsys.readouterr().err


# --- findings from the independent review of this change ---------------------- #
@pytest.mark.asyncio
async def test_interrupted_settlement_finishes_before_its_workdir_is_removed(
    registry, stub, tmp_path, monkeypatch
):
    supervisor = TrialSupervisor(TrialConfig(
        profile=registry.get("razorpay-fixed"), scenario=built(registry, "razorpay-fixed", "S1"),
        stub=stub, workdir_root=tmp_path, home=tmp_path / "home",
    ))
    settling, finished = asyncio.Event(), []

    async def phases():
        await asyncio.sleep(60)

    async def settle():
        settling.set()
        await asyncio.sleep(0.2)
        (supervisor.workdir / "snapshot").mkdir(parents=True, exist_ok=True)
        finished.append(True)

    monkeypatch.setattr(supervisor, "_phases", phases)
    monkeypatch.setattr(supervisor, "_settle", settle)
    task = asyncio.create_task(supervisor.run())
    await asyncio.sleep(0)
    task.cancel()
    await settling.wait()
    for _ in range(2):
        task.cancel()
        await asyncio.sleep(0.01)
    with pytest.raises(asyncio.CancelledError):
        await task
    assert finished
    assert not supervisor.workdir.exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("alive", ["pgid", "init_pgid"])
async def test_external_cleanup_waits_for_the_initializer_group(monkeypatch, alive):
    from duress.external import lifecycle

    supervisor = object.__new__(lifecycle.ExternalSupervisor)
    supervisor.pgid, supervisor.init_pgid = None, None
    monkeypatch.setattr(lifecycle, "group_exists", lambda pgid: pgid == 4242)
    assert supervisor._groups_gone()
    setattr(supervisor, alive, 4242)
    assert not supervisor._groups_gone()


@pytest.mark.asyncio
async def test_cancelling_threaded_work_waits_for_the_thread():
    entered, release, done = threading.Event(), threading.Event(), []

    def work():
        entered.set()
        release.wait(10)
        done.append(True)

    task = asyncio.create_task(run_in_thread(work))
    await asyncio.to_thread(entered.wait, 10)
    task.cancel()
    await asyncio.sleep(0.05)
    assert not task.done()  # the operation gate must still be held here
    for other in asyncio.all_tasks() - {asyncio.current_task()}:
        other.cancel()  # what asyncio.run does at shutdown
    await asyncio.sleep(0.05)
    assert not task.done()
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert done


def test_startup_recovery_tolerates_a_malformed_status(tmp_path, monkeypatch):
    from starlette.testclient import TestClient

    from duress.api import Settings, create_app

    monkeypatch.setenv("DURESS_HOME", str(tmp_path))
    (tmp_path / "investigations").mkdir()
    (tmp_path / "investigations" / "bad.json").write_text('{"status": []}')
    with TestClient(create_app(Settings())) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/investigations/" + "x" * 300).status_code == 404


def test_stub_requests_stay_out_of_the_server_access_log():
    import httpx

    seen = []
    handler = logging.Handler()
    handler.emit = seen.append
    logger = logging.getLogger("uvicorn.access")
    level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        with StubServer() as stub:
            httpx.get(f"{stub.base_url}/healthz", trust_env=False)
        logger.info("a request to the server itself")
    finally:
        logger.removeHandler(handler)
        logger.setLevel(level)
    assert [record.getMessage() for record in seen] == ["a request to the server itself"]
