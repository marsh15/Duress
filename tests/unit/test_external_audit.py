"""Regressions for external-project defects that hid, changed or lost a verdict."""
from __future__ import annotations

import json
from decimal import Decimal

import pytest
from typer.testing import CliRunner

from duress.cli import app
from duress.external.artifacts import build_dna, reduce, verify
from duress.external.commands import emit
from duress.external.contract import Contract, Snapshot, evaluate
from duress.external.lifecycle import ExternalSupervisor
from duress.external.manifest import load_project
from duress.external.onboarding import initialize
from duress.external.reporting import explain, junit
from duress.external.services import investigate, redact
from duress.external.storage import ProjectStore, UnsafeStoragePath, _key_is_sensitive
from duress.runner import _text_field
from tests.unit.staging_support import QUIESCENCE_TABLE, FakeStaging, write_manifest


def snapshot(**entities):
    return Snapshot(entities=entities, available=True, valid=True, settled=True)


def outcome(entities, invariant, before, after, context=None):
    contract = Contract.model_validate({"id": "c", "entities": entities,
                                        "invariants": [{"id": "check", **invariant}]})
    [result] = evaluate(contract, snapshot(**before), snapshot(**after), context=context)
    return result.status


# --- Declared expectations are always checked -------------------------------------------

def starter(tmp_path, *, contract=None, manifest=lambda text: text, project="owned"):
    config = initialize(tmp_path / "owned", project)
    if contract is not None:
        path = config.with_name("contract.json")
        document = json.loads(path.read_text())
        contract(document)
        path.write_text(json.dumps(document))
    config.write_text(manifest(config.read_text()))
    return config


@pytest.mark.parametrize("extra, message", [
    ("", "expected_effects for 'activations' needs the expected_effect invariant"),
    ('scopes = [{entity="activations", identities=[1]}]', "needs the scope_ownership invariant"),
    ('required_transitions = [{entity="activations", identity=1, from_state="a", to_state="b"}]',
     "needs the state_transition invariant"),
])
def test_an_expectation_no_invariant_reads_is_refused(tmp_path, extra, message):
    config = starter(tmp_path, contract=lambda c: c["invariants"].pop(), manifest=lambda t: t + extra)
    with pytest.raises(ValueError, match=message):
        load_project(config)


def test_an_acknowledgement_without_its_invariant_is_refused(tmp_path):
    intent = 'acknowledgements = {first={intent="delete", entity="activations", match={resource="resource-a"}}}\n'
    config = starter(tmp_path, manifest=lambda t: t.replace("[scenarios.context]", intent + "[scenarios.context]"))
    with pytest.raises(ValueError, match="acknowledgement_consistency"):
        load_project(config)


def test_require_overlap_without_a_concurrent_step_is_refused(tmp_path):
    config = starter(tmp_path, manifest=lambda t: t.replace("[scenarios.context]",
                                                            "require_overlap = true\n[scenarios.context]"))
    with pytest.raises(ValueError, match="at least two deliveries"):
        load_project(config)


@pytest.mark.parametrize("change, message", [
    (lambda t: t.replace('signature = "hmac-sha256"', 'signature = "none"').replace(
        'event_id="activation-a"}, {', 'event_id="activation-a", invalid_signature=true}, {'), "invalid_signature needs"),
    (lambda t: t.replace("[scenarios.context]", 'ack_delivery_id = "first"\n[scenarios.context]'), "ack_delivery_id applies"),
])
def test_a_setting_without_effect_is_refused(tmp_path, change, message):
    with pytest.raises(ValueError, match=message):
        load_project(starter(tmp_path, manifest=change))


# --- Observed and declared values of different database types --------------------------

EVENTS = {"table": "events", "key": "id", "columns": ["id", "capacity"]}
TICKETS = {"table": "tickets", "key": "id", "columns": ["id", "event_id"]}


@pytest.mark.parametrize("event, reference", [(1, "1"), ("1", 1), (1, 1), ("e1", "e1")])
def test_capacity_counts_references_stored_with_another_type(event, reference):
    rows = {"events": [{"id": event, "capacity": 1}],
            "tickets": [{"id": n, "event_id": reference} for n in (1, 2)]}
    invariant = {"kind": "value_consistency", "mode": "count_at_most", "entity": "events", "field": "capacity",
                 "related_entity": "tickets", "reference": "event_id", "related_key": "id"}
    assert outcome({"events": EVENTS, "tickets": TICKETS}, invariant, rows, rows) == "violated"


@pytest.mark.parametrize("reference, status", [
    ("1", "satisfied"), (1, "satisfied"), ("2", "violated"), (None, "violated"), (True, "satisfied")])
def test_references_resolve_across_types_and_null_is_a_missing_reference(reference, status):
    rows = {"events": [{"id": 1, "capacity": 1}], "tickets": [{"id": 1, "event_id": reference}]}
    invariant = {"kind": "reference_exists", "entity": "tickets", "reference": "event_id",
                 "target_entity": "events", "target_key": "id"}
    assert outcome({"events": EVENTS, "tickets": TICKETS}, invariant, rows, rows) == status


def test_text_identities_that_only_look_equal_stay_distinct():
    rows = {"events": [{"id": "01", "capacity": 1}], "tickets": [{"id": 1, "event_id": "1"}]}
    invariant = {"kind": "reference_exists", "entity": "tickets", "reference": "event_id",
                 "target_entity": "events", "target_key": "id"}
    assert outcome({"events": EVENTS, "tickets": TICKETS}, invariant, rows, rows) == "violated"


@pytest.mark.parametrize("stored, declared", [
    (1, True), (True, True), (True, 1), (Decimal("10.50"), "10.50"), (Decimal("10.50"), "10.5"),
    (Decimal("10.50"), 10.5), (Decimal("10.00"), "10.00")])
def test_selectors_match_the_stored_business_value(stored, declared):
    payments = {"payments": {"table": "payments", "key": "id", "columns": ["id", "value"]}}
    context = {"expected_effects": [{"entity": "payments", "match": {"value": declared},
                                     "min_delta": 0, "max_delta": 0}]}
    after = {"payments": [{"id": 1, "value": stored}]}
    invariant = {"kind": "expected_effect", "entity": "payments"}
    assert outcome(payments, invariant, {"payments": []}, after, context) == "violated"


@pytest.mark.parametrize("stored, declared", [(0, True), (2, True), ("1", True), ("10.5", "10.50"), (False, 1)])
def test_selectors_do_not_match_a_different_value(stored, declared):
    payments = {"payments": {"table": "payments", "key": "id", "columns": ["id", "value"]}}
    context = {"expected_effects": [{"entity": "payments", "match": {"value": declared},
                                     "min_delta": 0, "max_delta": 0}]}
    after = {"payments": [{"id": 1, "value": stored}]}
    assert outcome(payments, {"kind": "expected_effect", "entity": "payments"},
                   {"payments": []}, after, context) == "satisfied"


def test_transitions_and_scopes_use_the_same_equality():
    orders = {"orders": {"table": "orders", "key": "id", "columns": ["id", "paid"]}}
    before, after = {"orders": [{"id": 7, "paid": 0}]}, {"orders": [{"id": 7, "paid": 1}]}
    transition = {"kind": "state_transition", "entity": "orders", "field": "paid",
                  "allowed": [{"from_state": False, "to_state": True}]}
    required = {"required_transitions": [{"entity": "orders", "identity": "7", "from_state": False, "to_state": True}]}
    assert outcome(orders, transition, before, after, required) == "satisfied"
    assert outcome(orders, transition, after, before) == "violated"
    scope = {"kind": "scope_ownership", "entity": "orders"}
    assert outcome(orders, scope, before, after, {"scopes": [{"entity": "orders", "identities": ["7"]}]}) == "satisfied"
    assert outcome(orders, scope, before, after, {"scopes": [{"entity": "orders", "identities": ["8"]}]}) == "violated"


# --- Staging ---------------------------------------------------------------------------

@pytest.fixture
def staging(monkeypatch, tmp_path):
    """An idempotent staging app: a repeated event has no second effect."""
    from duress.external import observers

    class Once(list):
        def append(self, row):
            if row["entity"] not in [item["entity"] for item in self]:
                super().append(row)

    monkeypatch.setenv("DURESS_TEST_DB", "postgresql://observer.invalid/duress")
    with FakeStaging("honest") as server:
        server.effects = Once()
        state = {"available": True}

        def fake_observe(contract, *, kind, database, schema, settled):
            return Snapshot(entities={"effects": server.snapshot_rows()} if state["available"] else {},
                            available=state["available"], valid=state["available"], settled=settled,
                            provenance={"adapter": "postgresql", "version": observers.OBSERVER_VERSION,
                                        "read_only": True, "schema_fingerprint": "a" * 64})

        monkeypatch.setattr(observers, "observe", fake_observe)

        def configure(quiescence=QUIESCENCE_TABLE):
            config = write_manifest(tmp_path / "project", server.origin, quiescence=quiescence)
            contract = config.with_name("contract.json")
            document = json.loads(contract.read_text())
            document["invariants"].append({"id": "effect-exists", "kind": "expected_effect", "entity": "effects"})
            contract.write_text(json.dumps(document))
            config.write_text(config.read_text() + '[scenarios.context]\nexpected_effects = '
                              '[{entity="effects", match={entity="owned"}, min_delta=1, max_delta=1}]\n')
            return config

        yield server, state, configure


@pytest.mark.asyncio
async def test_staging_sends_each_event_once_because_remote_state_cannot_be_reset(staging, tmp_path):
    server, _, configure = staging
    record = await investigate(configure(), home=tmp_path / "home")
    assert record["verdict"] == "PASS", record["scenarios"][0]["result"]
    assert server.posts == ["/webhooks"]
    assert record["scenarios"][0]["result"]["trials"] == 1


@pytest.mark.asyncio
async def test_staging_sends_no_event_when_the_database_is_unreadable(staging, tmp_path):
    server, state, configure = staging
    state["available"] = False
    record = await investigate(configure(quiescence=""), home=tmp_path / "home")
    assert record["verdict"] == "INCONCLUSIVE"
    assert "baseline_unavailable" in record["scenarios"][0]["trials"][0]["verdict"]["reasons"]
    assert server.posts == []


@pytest.mark.asyncio
@pytest.mark.parametrize("quiescence", ["", QUIESCENCE_TABLE])
async def test_staging_sends_no_event_when_a_declared_table_is_missing(staging, tmp_path, monkeypatch, quiescence):
    from duress.external import observers
    server, _, configure = staging

    def without_table(contract, *, settled, **_):
        return Snapshot(entities={}, available=True, valid=True, settled=settled,
                        provenance={"missing_entities": [{"entity": "effects"}]})

    monkeypatch.setattr(observers, "observe", without_table)
    record = await investigate(configure(quiescence=quiescence), home=tmp_path / "home")
    assert record["verdict"] == "INCONCLUSIVE"
    assert "baseline_unavailable" in record["scenarios"][0]["trials"][0]["verdict"]["reasons"]
    assert server.posts == []


@pytest.mark.asyncio
async def test_staging_refuses_operations_that_compare_repeated_trials(staging, tmp_path):
    server, _, configure = staging
    config = configure()
    for result in (await verify(config, config, {}, home=tmp_path / "home"),
                   await reduce(config, {}, home=tmp_path / "home")):
        assert result["outcome"] == "REJECTED" and "managed target" in result["reason"]
    assert server.posts == []


# --- Evidence survives an artifact that cannot be exported ------------------------------

def failed_series(project):
    scenario = project.manifest.scenarios[0]
    signature = {"check": "one-activation-per-resource@1", "kind": "duplicate_key", "roles": []}
    provenance = {"adapter": "sqlite", "version": "2", "read_only": True, "schema_fingerprint": "a" * 64}
    trial = {"trial_id": "t1", "invariants": [], "before": {"provenance": provenance},
             "verdict": {"status": "FAIL", "signature": signature, "reasons": ["one-activation-per-resource@1"]}}
    return {"scenario_id": scenario.id, "trials": [trial],
            "result": {"status": "FAIL", "signature": signature, "valid": 1, "fail": 1}}


@pytest.mark.asyncio
async def test_a_failure_stays_a_failure_when_its_artifact_is_refused(tmp_path, monkeypatch):
    config = starter(tmp_path, manifest=lambda t: t.replace("[delivery]", '[target.env_refs]\nMODE = "APP_MODE"\n[delivery]'))
    monkeypatch.setenv("APP_MODE", "resource-a")

    async def series(project, *args):
        return failed_series(project)

    monkeypatch.setattr("duress.external.services.run_series", series)
    record = await investigate(config, home=tmp_path / "home")
    assert (record["verdict"], record["status"], record["dna"]) == ("FAIL", "completed", [])
    assert "environment reference" in record["scenarios"][0]["dna_error"]
    assert "resource-a" not in record["scenarios"][0]["dna_error"]
    assert "environment reference" in junit(record)


def test_short_or_boilerplate_reference_values_do_not_block_evidence(tmp_path, monkeypatch):
    config = starter(tmp_path, manifest=lambda t: t.replace(
        "[delivery]", '[target.env_refs]\nMODE = "APP_MODE"\nFLAG = "APP_FLAG"\n[delivery]'))
    monkeypatch.setenv("APP_MODE", "test")  # appears in Duress's own assumptions text
    monkeypatch.setenv("APP_FLAG", "1")
    project = load_project(config)
    assert build_dna(project, project.manifest.scenarios[0], failed_series(project))["dna_id"]
    assert redact(project, {"id": "row-1", "note": "a test value"}) == {"id": "row-1", "note": "a [REDACTED] value"}


@pytest.mark.parametrize("change, where", [
    (lambda t: t.replace('"first"', '"authorization"').replace("{first=", "{authorization="),
     "scenarios.duplicate-activation.expected_status.authorization"),
    (lambda t: t.replace('endpoint = "/webhooks"', 'endpoint = "/webhooks?token=abc"'), "delivery.endpoint"),
])
def test_names_that_evidence_redaction_would_erase_are_refused_before_a_run(tmp_path, change, where):
    config = starter(tmp_path, manifest=change)
    with pytest.raises(ValueError, match="looks like a credential") as error:
        load_project(config)
    assert where in str(error.value)


def test_a_credential_like_entity_name_is_refused_before_a_run(tmp_path):
    def rename(contract):
        contract["entities"]["authorizations"] = contract["entities"].pop("activations")
        for invariant in contract["invariants"]:
            invariant["entity"] = "authorizations"

    config = starter(tmp_path, contract=rename, manifest=lambda t: t.replace('entity="activations"', 'entity="authorizations"'))
    with pytest.raises(ValueError, match="contract.entities.authorizations looks like a credential"):
        load_project(config)


@pytest.mark.parametrize("name", ["refunds_net", "cards_number", "fundsnet"])
def test_dsn_is_not_found_across_word_boundaries(name):
    assert not _key_is_sensitive(name)


@pytest.mark.parametrize("name", ["dsn", "db_dsn", "dbdsn", "dsnvalue", "DATABASE_DSN"])
def test_real_dsn_names_are_still_sensitive(name):
    assert _key_is_sensitive(name)


# --- Responses, headers and configuration errors ---------------------------------------

@pytest.mark.parametrize("body, expected", [
    ({"status": "ok"}, "ok"), ({"status": 200}, None), ({"status": True}, None), ([1], None), ("ok", None), (None, None)])
def test_any_json_reply_is_recordable(body, expected):
    assert _text_field(body, "status") == expected


def test_a_configured_content_type_replaces_the_default(tmp_path):
    config = starter(tmp_path, manifest=lambda t: t.replace(
        '[delivery]', '[delivery]\nheaders = {content-type = "application/cloudevents+json"}'))
    project = load_project(config)
    supervisor = ExternalSupervisor(project, project.manifest.scenarios[0], tmp_path / "home")
    _, _, _, headers = supervisor.request(project.manifest.scenarios[0].deliveries[0], 1)
    supervisor.workdir.rmdir()
    assert [value for name, value in headers.items() if name.lower() == "content-type"] == ["application/cloudevents+json"]


@pytest.mark.parametrize("name, content, message", [
    ("duress.toml", "[duress", "duress.toml is not valid TOML"),
    ("events.json", "{", "events.json is not valid JSON"),
    ("events.json", '{"events": {"activate": {"raw_json": {"resource": "a"}}}}', "raw_json must be a string"),
])
def test_malformed_files_are_named(tmp_path, name, content, message):
    config = starter(tmp_path)
    config.with_name(name).write_text(content)
    result = CliRunner().invoke(app, ["doctor", "--config", str(config)])
    assert result.exit_code == 3
    assert message in result.output


def test_the_longest_project_name_makes_a_valid_starter(tmp_path):
    assert load_project(starter(tmp_path, project="p" * 63)).manifest.duress.project == "p" * 63


def test_a_symlinked_store_is_an_operational_error_not_a_traceback(tmp_path, monkeypatch):
    config = starter(tmp_path)
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real")
    monkeypatch.setenv("DURESS_HOME", str(tmp_path / "link"))
    result = CliRunner().invoke(app, ["project-store", "--config", str(config)])
    assert result.exit_code == 3 and "symlink" in result.output
    with pytest.raises(UnsafeStoragePath):
        ProjectStore("owned")


def test_export_accepts_a_destination_below_a_symlinked_directory(tmp_path):
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real")
    ProjectStore("owned", tmp_path / "home").export_to(tmp_path / "link" / "export.json")
    assert json.loads((tmp_path / "real" / "export.json").read_text())["project"] == "owned"


def test_an_unusable_output_path_is_refused_before_the_run(tmp_path, monkeypatch):
    config = starter(tmp_path)

    async def never(*args, **kwargs):
        raise AssertionError("the investigation must not start")

    monkeypatch.setattr("duress.external.services.investigate", never)
    for command in (["check"], ["investigate", "--mode", "exhaustive"]):
        result = CliRunner().invoke(app, [*command, "--config", str(config), "--output", str(tmp_path)])
        assert result.exit_code == 3 and "cannot write output file" in result.output


def test_a_missing_artifact_file_is_reported_as_one(tmp_path):
    result = CliRunner().invoke(app, ["replay", "out/missing.json", "--config", str(starter(tmp_path))])
    assert result.exit_code == 3 and "artifact file not found: out/missing.json" in result.output


def test_missing_postgresql_support_says_what_to_install(tmp_path, monkeypatch):
    config = starter(tmp_path, manifest=lambda t: t.replace(
        'adapter = "sqlite@1"', 'adapter = "postgresql@1"\ndatabase_ref = "APP_DB"').replace(
        'cwd = "."', 'cwd = "."\nisolated_test_database = true'))
    monkeypatch.setenv("APP_DB", "postgresql://127.0.0.1:1/absent")
    monkeypatch.setattr("importlib.util.find_spec", lambda name: None)
    result = CliRunner().invoke(app, ["doctor", "--config", str(config)])
    assert result.exit_code == 3 and "postgresql extra" in result.output


def test_operation_output_shows_what_was_measured(capsys):
    counts = {"valid": 10, "fail": 3, "inconclusive": 1}
    emit({"outcome": "REPRODUCED", "result": {"result": counts}}, json_output=False)
    emit({"outcome": "INCONCLUSIVE", "control": {"result": counts}}, json_output=False)
    printed = capsys.readouterr().out
    assert "trials       valid=10 fail=3 inconclusive=1" in printed
    assert "control      valid=10 fail=3 inconclusive=1" in printed


# --- Explanations ----------------------------------------------------------------------

def series(status, *trials):
    return {"scenario_id": "s", "result": {"status": status}, "trials": [
        {"trial_id": f"t{n}", "invariants": invariants, "verdict": {"status": trial, "reasons": reasons}}
        for n, (trial, reasons, invariants) in enumerate(trials)]}


def test_the_explanation_comes_from_the_trial_that_decided_the_verdict():
    violated = {"id": "one", "version": 1, "status": "violated", "reason": "duplicate_key", "identities": [{"id": 1}]}
    passed = ("PASS", ["all_declared_invariants_satisfied"], [])
    assert explain(series("FAIL", passed, ("FAIL", ["one@1"], [violated]))) == ["one: duplicate_key [{'id': 1}]"]
    assert explain(series("FAIL", passed, ("FAIL", ["unexpected_response:first"], []))) == ["unexpected_response:first"]
    crashed = ("INCONCLUSIVE", ["state_unsettled", "target_not_ready"], [])
    assert explain(series("INCONCLUSIVE", crashed)) == ["state_unsettled", "target_not_ready"]
    assert "target_not_ready" in junit({"project": "p", "scenarios": [series("INCONCLUSIVE", crashed)]})
    assert explain(series("PASS", passed)) == []


def test_an_application_ended_by_the_stop_signal_gets_a_hint():
    ended = series("INCONCLUSIVE", ("INCONCLUSIVE", ["settlement:crashed"], []))
    ended["trials"][0]["execution"] = {"exit_code": -15}
    assert explain(ended)[-1].endswith("it must finish in-flight work and exit 0")
    ended["trials"][0]["execution"] = {"exit_code": 3}
    assert explain(ended) == ["settlement:crashed"]
