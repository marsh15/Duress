"""Regression tests for defects found in the December 2026 code audit."""
from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from duress import dna as dna_module
from duress import orchestrator
from duress.api import OperationGate, Settings, create_app
from duress.external import services as external_services
from duress.external import web as external_web
from duress.external.onboarding import initialize
from duress.external.storage import ProjectStore
from duress.models import FailureSignature


# A non-ASCII header value made hmac.compare_digest raise TypeError (HTTP 500).
@pytest.mark.parametrize(
    "path,body",
    [
        ("/api/dna/abc/replay", None),
        ("/api/investigations", {"target_id": "razorpay-vulnerable", "mode": "exhaustive"}),
    ],
)
def test_non_ascii_token_is_rejected_not_crashed(tmp_path: Path, path: str, body) -> None:
    client = TestClient(create_app(Settings(token="secret", root=tmp_path)))
    response = client.post(path, json=body, headers={"X-Duress-Token": b"\xc3\xa9"})
    assert response.status_code == 401
    assert response.json()["detail"] == "token_required"


def _result(status: str) -> SimpleNamespace:
    return SimpleNamespace(result=SimpleNamespace(status=status))


def test_skipped_scenarios_cannot_produce_pass() -> None:
    assert orchestrator._overall([_result("PASS")]) == "PASS"
    assert orchestrator._overall([_result("PASS")], skipped=True) == "INCONCLUSIVE"
    assert orchestrator._overall([_result("PASS"), _result("FAIL")], skipped=True) == "FAIL"


def test_p0_counts_only_the_recorded_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    primary = FailureSignature(check="INV-1@1", kind="duplicate_fulfilment", roles=["order:A"])
    other = FailureSignature(check="INV-4@1", kind="invalid_state", roles=["order:A"])
    signatures = [primary] * 4 + [other] * 6
    verdicts = [SimpleNamespace(status="FAIL", signature=item) for item in signatures]
    observations = [SimpleNamespace(stub=SimpleNamespace(released_by="parties")) for _ in signatures]
    fake = SimpleNamespace(
        result=SimpleNamespace(
            status="FAIL", signature=primary, valid=10, fail=10, reasons=[],
            signature_counts={primary.key: 4, other.key: 6},
        ),
        verdicts=verdicts,
        observations=observations,
    )

    async def run_scenario(config, *, wall_deadline=None):
        return fake

    monkeypatch.setattr(dna_module, "run_scenario", run_scenario)
    found = asyncio.run(dna_module.characterise(
        SimpleNamespace(), SimpleNamespace(), SimpleNamespace(), workdir_root=Path("."),
    ))
    assert (found.fail, found.signature_fail, found.p0) == (10, 4, 0.4)


@pytest.mark.parametrize("ending", ["timeout", "cancel"])
def test_doctor_keeps_gate_until_its_thread_exits(monkeypatch: pytest.MonkeyPatch, ending: str) -> None:
    release = threading.Event()

    async def blocked_doctor(config):
        release.wait(5)  # blocking work, as a stalled database probe would be
        return {}

    monkeypatch.setattr(external_web, "doctor", blocked_doctor)
    monkeypatch.setattr(external_web, "_OPERATION_TIMEOUT_SECONDS", 0.05 if ending == "timeout" else 60)
    saved: list[dict] = []
    monkeypatch.setattr(external_web, "_save_operation", lambda project, op, payload: saved.append(dict(payload)))
    gate = OperationGate()
    assert gate.acquire()
    app = SimpleNamespace(state=SimpleNamespace(gate=gate))

    async def main() -> tuple[bool, bool]:
        task = asyncio.create_task(external_web._run_operation(
            app=app, project_id="p", operation_id="op-1", operation="doctor", config=Path("x"),
        ))
        await asyncio.sleep(0.1)
        if ending == "cancel":
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        held_while_running = gate.busy
        release.set()
        for _ in range(100):
            if not gate.busy:
                break
            await asyncio.sleep(0.02)
        return held_while_running, gate.busy

    assert asyncio.run(main()) == (True, False)
    assert saved[-1]["status"] == ("timed_out" if ending == "timeout" else "interrupted")


def test_rejected_external_investigation_leaves_no_running_record(tmp_path: Path) -> None:
    config = initialize(tmp_path / "owned", "owned-example")
    with pytest.raises(ValueError, match="unknown scenario"):
        asyncio.run(external_services.investigate(config, scenario_id="missing", home=tmp_path / "home"))
    store = ProjectStore("owned-example", home=tmp_path / "home")
    assert store.list("investigations") == []


def test_hosted_refusal_precedes_the_local_only_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi import FastAPI

    monkeypatch.delenv("DURESS_HOSTED", raising=False)
    app = FastAPI()
    gate = OperationGate()
    external_web.install_external(app, SimpleNamespace(hosted=True), lambda: None, lambda request: None, gate)
    client = TestClient(app, client=("192.0.2.4", 43123))
    response = client.post("/api/projects/any-project/doctor", headers={"Origin": "https://duress.example"})
    assert response.status_code == 403
    assert response.json()["detail"] == "external_execution_disabled"
