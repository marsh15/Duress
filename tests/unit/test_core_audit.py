"""Regressions for the bundled engine: total timeouts, model failures, reduction records, evidence."""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from typer.testing import CliRunner

from duress import cli, services
from duress.dna import _release_conditions
from duress.external.manifest import Scenario
from duress.investigator import OutputInvalid, parse_model_output, template_explanation
from duress.limits import DEFAULT_LIMITS
from duress.llm import LlmConfig, LlmError
from duress.models import ReplayOutcome, VerifyOutcome
from duress.runner import run_schedule
from duress.store import list_dna
from tests.unit.test_llm import MESSAGES, SECRET, _config, _envelope, _live
from tests.unit.test_reduce import OTHER, SIGNATURE, make_result, trial

runner = CliRunner()


# --- C3: the attempt timeout covers the whole reply --------------------------------------

class Trickle(httpx.AsyncBaseTransport):
    """Sends headers at once, then one byte at a time, each well inside the read timeout."""

    async def handle_async_request(self, request):
        async def body():
            for _ in range(40):
                await asyncio.sleep(0.05)
                yield b" "
        return httpx.Response(200, content=body())


@pytest.mark.asyncio
async def test_a_reply_that_trickles_in_times_out_and_is_retried():
    scenario = Scenario.model_validate({
        "id": "slow", "deliveries": [{"id": "one", "fixture": "f", "event_id": "e"}],
        "steps": [{"deliveries": ["one"]}],
        "delivery_policy": {"attempt_timeout_ms": 200, "max_attempts": 2, "retry_on": ["timeout"]}})
    result = await run_schedule(scenario, base_url="http://target.invalid", secret="", roles={}, limits=DEFAULT_LIMITS,
                                transport=Trickle(), request_builder=lambda *_: ("POST", "http://target.invalid/", b"", {}))
    assert result.error is None
    assert [(item.attempt, item.outcome) for item in result.attempts] == [(1, "timeout"), (2, "timeout")]
    assert all(item.ended_s - item.started_s < 1 for item in result.attempts)


@pytest.mark.asyncio
async def test_a_deeply_nested_reply_is_still_a_reply():
    scenario = Scenario.model_validate({"id": "deep", "deliveries": [{"id": "one", "fixture": "f", "event_id": "e"}],
                                        "steps": [{"deliveries": ["one"]}]})
    result = await run_schedule(scenario, base_url="http://target.invalid", secret="", roles={}, limits=DEFAULT_LIMITS,
                                transport=httpx.MockTransport(lambda _: httpx.Response(200, content=b"[" * 200_000)),
                                request_builder=lambda *_: ("POST", "http://target.invalid/", b"", {}))
    assert result.error is None
    assert [item.status_code for item in result.attempts] == [200]


# --- Model failures end in a recorded fallback, not in a failed investigation --------------

@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["\u201csk-pasted\u201d", "sk-first\nsk-second"])
async def test_a_key_that_cannot_be_a_header_is_refused_without_being_shown(tmp_path, key):
    client, recorder = _live(tmp_path, httpx.Response(200, json=_envelope()), config=_config(api_key=key))
    with pytest.raises(LlmError) as error:
        await client.complete(MESSAGES)
    assert error.value.reason == "not_configured"
    assert "sk-" not in str(error.value)
    assert recorder.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize("content", [
    json.dumps(_envelope("\ud800")).encode(), b"[" * 100_000, b'{"choices": [{"message": "text"}]}', b"[]"])
async def test_an_unusable_envelope_is_a_transport_error(tmp_path, content):
    client, _ = _live(tmp_path, httpx.Response(200, content=content))
    with pytest.raises(LlmError) as error:
        await client.complete(MESSAGES)
    assert (error.value.reason, error.value.detail) == ("transport_error", "malformed_envelope")


@pytest.mark.asyncio
async def test_an_invalid_base_url_is_a_transport_error_and_still_describable(tmp_path):
    config = _config(base_url="http://[::1")
    assert config.redacted()["base_url_host"] == ""
    client, _ = _live(tmp_path, httpx.Response(200, json=_envelope()), config=config)
    with pytest.raises(LlmError) as error:
        await client.complete(MESSAGES)
    assert error.value.reason == "transport_error" and SECRET not in str(error.value)


def test_deeply_nested_model_output_is_invalid_output():
    with pytest.raises(OutputInvalid):
        parse_model_output("[" * 100_000)


# --- Statistics count only what they name --------------------------------------------------

def test_a_trial_without_a_verdict_does_not_change_the_release_condition():
    result = make_result([trial("FAIL", released_by="parties")] * 3 + [trial("INCONCLUSIVE")])
    assert _release_conditions(result) == {"parties": 3}


def test_the_explanation_counts_the_signature_it_names():
    result = make_result([trial("FAIL")] * 3 + [trial("FAIL", OTHER)] * 2)
    assert "INV-1@1 duplicate_fulfilment on order:A in 3/5 valid trials" in template_explanation([result])


# --- Stored artifacts ----------------------------------------------------------------------

def stored(home, name, **document):
    (home / "dna").mkdir(parents=True, exist_ok=True)
    (home / "dna" / f"{name}.json").write_text(json.dumps({"dna_id": name, **document}))


def test_one_malformed_artifact_does_not_hide_the_others(tmp_path, monkeypatch):
    signature = SIGNATURE.model_dump(mode="json")
    stored(tmp_path, "bad", reproducer={"failure_signature": "INV-1"})
    stored(tmp_path, "kept", reproducer={"failure_signature": signature}, reduction={"outcome": "NOT_REDUCED"})
    stored(tmp_path, "smaller", reproducer={"failure_signature": signature}, reduction={"outcome": "REDUCED"})
    assert [item["dna_id"] for item in list_dna(tmp_path)] == ["kept", "smaller"]
    monkeypatch.setattr(cli, "_workspace", lambda: None)
    monkeypatch.setattr(cli, "dna_index", lambda _: list_dna(tmp_path))
    lines = runner.invoke(cli.app, ["dna", "list"]).output.splitlines()
    assert lines[1].startswith("kept") and lines[1].endswith("no")
    assert lines[2].startswith("smaller") and lines[2].endswith("yes")


@pytest.mark.asyncio
@pytest.mark.parametrize("target, outcome, kept", [
    ("razorpay-vulnerable", "NOT_REDUCED", True),
    ("razorpay-fixed", "REDUCED", True),
    ("razorpay-vulnerable", "REDUCED", False),
])
async def test_an_accepted_reduction_is_replaced_only_by_a_better_one_on_its_own_target(
        tmp_path, monkeypatch, target, outcome, kept):
    accepted = {"outcome": "REDUCED", "reduced_dna_id": "first"}
    stored(tmp_path, "original", provenance={"target_id": "razorpay-vulnerable"}, characterization={}, reduction=accepted)
    run = SimpleNamespace(outcome=outcome, reason=None, original_dna_id="original", reduced_document=None,
                          primary_dna_id="original", black_box={"rate": "0/10"}, revalidation=None)
    run.to_json = lambda: {"outcome": outcome, "result": None}

    async def reduce_document(*args, **kwargs):
        return run

    monkeypatch.setattr("duress.reduce.reduce_document", reduce_document)
    workspace = SimpleNamespace(home=tmp_path, workdir=tmp_path, limits=None)
    payload = json.loads((tmp_path / "dna/original.json").read_text())
    await services._reduce_payload(workspace, payload=payload, profile=SimpleNamespace(target_id=target),
                                   stub=None, black_box=True, reduction_id="red-1")
    saved = json.loads((tmp_path / "dna/original.json").read_text())
    assert (saved["reduction"] == accepted) is kept
    assert ("black_box_rate" in saved["characterization"]) is not kept
    assert json.loads((tmp_path / "reductions/red-1.json").read_text())["outcome"] == outcome


# --- CLI results ---------------------------------------------------------------------------

@pytest.fixture
def workspace(tmp_path, monkeypatch):
    store = SimpleNamespace(home=tmp_path)
    monkeypatch.setattr(cli, "_workspace", lambda: store)
    stored(tmp_path, "abc", schema_version=99, provenance={"target_id": "recorded-target"})
    return store


@pytest.mark.parametrize("outcome, code", [
    ("REPRODUCED", 1), ("DIFFERENT_FAILURE", 1), ("NOT_REPRODUCED", 0), ("INCONCLUSIVE", 2), ("REJECTED", 4)])
def test_replay_exit_codes_and_an_unsupported_artifact_reaches_preflight(workspace, monkeypatch, outcome, code):
    seen = {}

    async def replay(_, **kwargs):
        seen.update(kwargs)
        return SimpleNamespace(preflight=None, outcome=ReplayOutcome(outcome=outcome, dna_id="abc", target_id="t"))

    monkeypatch.setattr(cli, "replay", replay)
    result = runner.invoke(cli.app, ["replay", "abc"])
    assert result.exit_code == code, result.output
    assert seen["target_id"] == "recorded-target"
    assert runner.invoke(cli.app, ["replay", "absent"]).exit_code == 3


def test_replay_accepts_a_downloaded_file(workspace, tmp_path, monkeypatch):
    seen = {}

    async def replay_payload(_, **kwargs):
        seen.update(kwargs)
        return SimpleNamespace(preflight=None, outcome=ReplayOutcome(outcome="REPRODUCED", dna_id="x", target_id="t"))

    monkeypatch.setattr(cli, "replay_payload", replay_payload)
    document = {"dna_id": "elsewhere", "provenance": {"target_id": "recorded-target"}}
    path = tmp_path / "downloaded.json"
    path.write_text(json.dumps(document))
    assert runner.invoke(cli.app, ["replay", str(path)]).exit_code == 1
    assert (seen["payload"], seen["dna_id"], seen["target_id"]) == (document, "elsewhere", "recorded-target")
    path.write_text("[1]")
    refused = runner.invoke(cli.app, ["replay", str(path)])
    assert refused.exit_code == 3 and "not a Failure DNA document" in refused.output


@pytest.mark.parametrize("outcome, code", [
    ("VERIFIED", 0), ("NOT_VERIFIED", 1), ("INCONCLUSIVE", 2), ("REJECTED", 4)])
def test_verify_fix_exit_codes(workspace, monkeypatch, outcome, code):
    async def verify(*_, **__):
        return SimpleNamespace(outcome=VerifyOutcome(outcome=outcome, dna_id="abc", vulnerable_target_id="v",
                                                     candidate_target_id="c"))

    monkeypatch.setattr(cli, "verify_fix", verify)
    assert runner.invoke(cli.app, ["verify-fix", "abc"]).exit_code == code


def test_a_report_to_an_unusable_path_is_an_operational_error(tmp_path):
    result = runner.invoke(cli.app, ["report", "showcase", "--output", str(tmp_path)])
    assert result.exit_code == 3 and result.output.startswith("error:"), result.output


def test_a_failed_investigation_says_why(monkeypatch):
    async def investigate(*args, **kwargs):
        return {"investigation_id": "i", "status": "failed", "mode_requested": "live", "mode_effective": None,
                "verdict": None, "errors": ["OSError: disk full"]}

    monkeypatch.setattr(services, "investigate", investigate)
    monkeypatch.setattr(cli, "_workspace", lambda: SimpleNamespace(registry=SimpleNamespace(get=lambda _: None)))
    result = runner.invoke(cli.app, ["investigate", "razorpay-vulnerable"])
    assert result.exit_code == 2 and "OSError: disk full" in result.output


# --- Evidence survives a full disk ---------------------------------------------------------

@pytest.mark.asyncio
async def test_a_failed_snapshot_copy_is_one_inconclusive_trial(tmp_path, monkeypatch):
    from duress import target

    supervisor = object.__new__(target.TrialSupervisor)
    supervisor.workdir, supervisor.db_path = tmp_path, tmp_path / "app.db"
    supervisor.db_path.write_bytes(b"")
    supervisor.phase_timings, supervisor.pidfile_written, supervisor.log_handle = {}, False, None
    supervisor.limits = DEFAULT_LIMITS
    supervisor.observation = SimpleNamespace(harness_errors=[], snapshot="stale")

    def full(*_):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(target.shutil, "copy2", full)
    await supervisor._evaluate()
    assert supervisor.observation.harness_errors == ["state_unreadable"]
    assert supervisor.observation.snapshot is None


def test_config_from_env_keeps_cached_mode_working_with_a_bad_url():
    config = LlmConfig.from_env({"DURESS_LLM_BASE_URL": "http://[::1", "DURESS_LLM_MODEL": "m"})
    assert config is not None and config.redacted()["api_key"] == "unset"
