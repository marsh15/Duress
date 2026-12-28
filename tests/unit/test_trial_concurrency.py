"""Overlapping trials must report exactly what a serial loop would."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from duress import concurrency, operations
from duress import limits as limits_module
from duress.concurrency import TrialWindow, bundled_width
from duress.models import FailureSignature, TrialObservation, TrialVerdict
from duress.operations import OperationConfig, run_scenario

POLICY = limits_module.Policy("test", 5, 7)
SIGNATURE = FailureSignature(check="INV-1", kind="double", roles=[])


@pytest.fixture
def fake_trials(monkeypatch, registry, tmp_path):
    """Replace the engine with scripted trials; later trials finish first."""
    log = SimpleNamespace(started=0, cancelled=[], live=0, peak=0, swept=0)

    def run(script, *, width, settlement=None, **config):
        profile = registry.get("razorpay-fixed")

        async def fake_trial(_config):
            index = log.started
            log.started += 1
            log.live += 1
            log.peak = max(log.peak, log.live)
            try:
                await asyncio.sleep(0.02 * (len(script) - index))
            except asyncio.CancelledError:
                log.cancelled.append(index)
                raise
            finally:
                log.live -= 1
            return TrialObservation(
                trial_id=f"t{index}", target_id=profile.target_id, scenario_id="S1",
                started_at="2026-01-01T00:00:00+00:00", workdir="",
                settlement=(settlement or {}).get(index, "clean"),
            )

        def verdict(observation, **_kwargs):
            status = script[int(observation.trial_id[1:])]
            return TrialVerdict(status=status, signature=SIGNATURE if status == "FAIL" else None)

        def fake_sweep(_home):
            assert log.live == 0, "swept while a trial was still running"
            log.swept += 1

        monkeypatch.setattr(operations, "run_trial", fake_trial)
        monkeypatch.setattr(operations, "evaluate_trial", verdict)
        monkeypatch.setattr(operations, "sweep", fake_sweep)
        scenario = SimpleNamespace(
            template_id="S1", scenario_id="S1", params={}, roles={}, expectation=None,
            schedule=SimpleNamespace(deliveries=[]),
        )
        wall_deadline = config.pop("wall_deadline", None)
        result = asyncio.run(run_scenario(
            OperationConfig(profile=profile, scenario=scenario, stub=None, workdir_root=tmp_path,
                            policy=POLICY, home=tmp_path, concurrency=width, **config),
            wall_deadline=wall_deadline,
        ))
        return [item.trial_id for item in result.observations], result.result, log

    return run


@pytest.mark.parametrize("script", [
    ["PASS"] * 7,
    ["PASS", "INCONCLUSIVE", "FAIL", "PASS", "PASS", "PASS", "PASS"],
    ["INCONCLUSIVE"] * 7,
    ["PASS", "PASS", "INCONCLUSIVE", "PASS", "INCONCLUSIVE", "INCONCLUSIVE", "PASS"],
])
def test_every_width_reports_the_serial_trials_and_starts_no_extra(fake_trials, script):
    serial_ids, serial_result, log = fake_trials(script, width=1)
    serial_started, log.started = log.started, 0
    ids, result, log = fake_trials(script, width=4)
    assert (ids, result) == (serial_ids, serial_result)
    assert log.started == serial_started
    assert log.peak > 1


def test_stopping_on_a_signature_cancels_the_trials_behind_it(fake_trials):
    ids, result, log = fake_trials(
        ["PASS", "FAIL"] + ["PASS"] * 5, width=4, stop_on_signature=SIGNATURE.key
    )
    assert ids == ["t0", "t1"]
    assert log.live == 0 and log.started <= 5


def test_an_unconfirmed_kill_sweeps_only_after_the_other_trials_have_gone(fake_trials):
    ids, _result, log = fake_trials(["INCONCLUSIVE"] * 7, width=4, settlement={0: "unconfirmed"})
    assert ids == ["t0"]
    assert log.swept == 1


def test_an_exhausted_wall_budget_starts_nothing(fake_trials):
    ids, result, log = fake_trials(["PASS"] * 7, width=4, wall_deadline=0.0)
    assert (ids, log.started, result.status) == ([], 0, "INCONCLUSIVE")


def test_a_crashing_trial_waits_for_the_others_to_clean_up():
    cleaned = []

    async def scenario():
        started = 0

        async def trial():
            nonlocal started
            started += 1
            index = started
            if index == 1:
                raise RuntimeError("harness bug")
            try:
                await asyncio.sleep(10)
            finally:
                await asyncio.sleep(0.01)
                cleaned.append(index)

        async with TrialWindow(trial, 3) as window:
            window.fill(3)
            await asyncio.sleep(0)
            await window.next()

    with pytest.raises(RuntimeError, match="harness bug"):
        asyncio.run(scenario())
    assert cleaned == [2, 3]


def test_width_comes_from_the_environment_the_cores_and_hosted_mode(monkeypatch):
    monkeypatch.delenv("DURESS_TRIAL_CONCURRENCY", raising=False)
    monkeypatch.delenv("DURESS_HOSTED", raising=False)
    for cores, width in ((1, 1), (2, 2), (64, 4)):
        monkeypatch.setattr(concurrency, "_usable_cores", lambda cores=cores: cores)
        assert bundled_width() == width
    monkeypatch.setenv("DURESS_HOSTED", "true")
    assert bundled_width() == 1
    monkeypatch.setenv("DURESS_TRIAL_CONCURRENCY", "8")
    assert bundled_width() == 8
    for bad in ("0", "17", "-1", "two"):
        monkeypatch.setenv("DURESS_TRIAL_CONCURRENCY", bad)
        with pytest.raises(ValueError, match="1 to 16"):
            bundled_width()
