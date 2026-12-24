"""Trusted local configuration for external@1. Never load manifests from HTTP bodies."""
from __future__ import annotations

import json
import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import Field, ValidationError, model_validator

from ..models import AttemptPolicy, Step, StrictModel

IDENTIFIER = r"^[A-Za-z][A-Za-z0-9_-]{0,63}$"
ENVIRONMENT = r"^[A-Z][A-Z0-9_]{0,79}$"


class Project(StrictModel):
    schema_version: Literal[1] = 1
    project: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,62}$")


def proxy_error(value: str) -> str | None:
    """Explain why a proxy URL is refused. Never echoes the value itself."""
    try:
        parts = urlsplit(value)
        parts.port  # noqa: B018 - raises ValueError for an invalid port
    except ValueError:
        return "proxy must be a valid http or https URL"
    if (parts.scheme not in {"http", "https"} or not parts.hostname
            or parts.username is not None or parts.password is not None
            or parts.path not in {"", "/"} or parts.query or parts.fragment):
        return "proxy must be an http or https origin without credentials (authenticated proxies are not supported)"
    return None


class Quiescence(StrictModel):
    """Opt-in cooperative quiescence attestation for a staging application.

    The owned application answers GET ``path?nonce=N`` with exactly
    ``{"quiescent": true, "nonce": N}`` when it has no in-flight writes. Duress
    also requires the observed state to stay identical across ``stable_reads``
    bracketed reads spaced ``interval_ms`` apart, all inside ``timeout_ms``.
    """

    path: str = "/duress/quiescence"
    stable_reads: int = Field(default=3, ge=2, le=10)
    interval_ms: int = Field(default=200, ge=20, le=5000)
    timeout_ms: int = Field(default=5000, ge=100, le=10000)

    @model_validator(mode="after")
    def bounded(self):
        if (not self.path.startswith("/") or self.path.startswith("//")
                or any(c in self.path for c in "?# \r\n\t")):
            raise ValueError("quiescence path must be a local absolute path without query or fragment")
        if (self.stable_reads - 1) * self.interval_ms > self.timeout_ms:
            raise ValueError("quiescence stable window exceeds timeout_ms")
        return self


class Target(StrictModel):
    id: str = Field(pattern=IDENTIFIER)
    mode: Literal["managed", "staging"] = "managed"
    cwd: str = "."
    init: list[str] = Field(default_factory=list)
    serve: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    env_refs: dict[str, str] = Field(default_factory=dict)
    readiness_path: str = "/healthz"
    base_url: str | None = None
    allowed_origins: list[str] = Field(default_factory=list)
    staging_authorized: bool = False
    isolated_test_database: bool = False
    max_processes: int = Field(default=8, ge=1, le=32)
    memory_mb: int = Field(default=1024, ge=128, le=4096)
    # Staging-only, opt-in network settings. Absent means direct connection
    # and the default certificate trust store; ambient proxy/CA env is ignored.
    proxy: str | None = None
    proxy_ref: str | None = Field(default=None, pattern=ENVIRONMENT)
    ca_bundle: str | None = None
    quiescence: Quiescence | None = None

    @model_validator(mode="after")
    def boundary(self):
        if self.mode == "managed":
            if not self.init or not self.serve or self.base_url or self.allowed_origins:
                raise ValueError("managed targets require init/serve argv; URLs are assigned at runtime")
            if self.proxy or self.proxy_ref or self.ca_bundle or self.quiescence:
                raise ValueError("proxy, CA bundle and quiescence settings apply only to staging targets")
        else:
            if self.init or self.serve or not self.staging_authorized:
                raise ValueError("staging requires explicit authorization and cannot launch commands")
            parsed = urlsplit(self.base_url or "")
            origin = f"{parsed.scheme}://{parsed.netloc}"
            if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                    or parsed.username or parsed.password or parsed.query or parsed.fragment
                    or parsed.path not in {"", "/"} or origin not in self.allowed_origins):
                raise ValueError("staging base_url must be an exact authorized origin without credentials")
            if self.proxy and self.proxy_ref:
                raise ValueError("choose proxy or proxy_ref, not both")
            if self.proxy is not None and proxy_error(self.proxy):
                raise ValueError(proxy_error(self.proxy))
            if self.ca_bundle is not None and (not self.ca_bundle.strip() or any(c in self.ca_bundle for c in "\r\n\0")):
                raise ValueError("ca_bundle must be a file path")
        if not self.readiness_path.startswith("/") or self.readiness_path.startswith("//"):
            raise ValueError("readiness_path must be an absolute local path")
        for name in [*self.env, *self.env_refs, *self.env_refs.values()]:
            if not re.fullmatch(ENVIRONMENT, name):
                raise ValueError("environment names must be uppercase identifiers")
        reserved = {"DURESS_DB", "DURESS_SCHEMA", "DURESS_HOST", "DURESS_PORT", "DURESS_INSTANCE",
                    "DURESS_SECRET", "DURESS_FIXTURES", "DURESS_HOSTED", "DURESS_HOME"}
        if any(k in reserved for k in [*self.env, *self.env_refs]):
            raise ValueError("DURESS runtime variables are reserved")
        if any(re.search(r"SECRET|PASSWORD|TOKEN|API_KEY|CREDENTIAL", k) for k in self.env):
            raise ValueError("sensitive environment values must use env_refs")
        for command in (self.init, self.serve):
            if len(command) > 64 or any(not part or len(part) > 4096 for part in command):
                raise ValueError("command argv exceeds bounds or contains empty arguments")
        return self


class Delivery(StrictModel):
    adapter: Literal["http-json@1"] = "http-json@1"
    endpoint: str = "/webhooks"
    method: Literal["POST", "PUT", "PATCH"] = "POST"
    signature: Literal["hmac-sha256", "none"] = "hmac-sha256"
    signature_header: str = "X-Signature"
    event_id_header: str = "X-Event-Id"
    secret_ref: str | None = Field(default=None, pattern=ENVIRONMENT)
    headers: dict[str, str] = Field(default_factory=dict)
    header_refs: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_headers(self):
        if not self.endpoint.startswith("/") or self.endpoint.startswith("//") or "#" in self.endpoint:
            raise ValueError("delivery endpoint must be a local absolute path")
        for name, value in [*self.headers.items(), *self.header_refs.items(),
                            (self.signature_header, ""), (self.event_id_header, "")]:
            if not re.fullmatch(r"[A-Za-z0-9-]+", name) or "\r" in value or "\n" in value:
                raise ValueError("invalid HTTP header")
            if name.lower() in {"host", "content-length", "transfer-encoding"}:
                raise ValueError("transport framing headers cannot be configured")
        from .storage import _key_is_sensitive
        if any(_key_is_sensitive(name) for name in self.headers):
            raise ValueError("authentication headers must use header_refs")
        if any(not re.fullmatch(ENVIRONMENT, ref) for ref in self.header_refs.values()):
            raise ValueError("header_refs values must name environment variables")
        return self


class Observation(StrictModel):
    adapter: Literal["sqlite@1", "postgresql@1"] = "sqlite@1"
    database_ref: str | None = Field(default=None, pattern=ENVIRONMENT)
    observer_ref: str | None = Field(default=None, pattern=ENVIRONMENT)
    schema_name: str = Field(default="public", alias="schema", pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")


class FileReference(StrictModel):
    file: str


class FixturesReference(FileReference):
    events_file: str | None = None


class ExternalDelivery(StrictModel):
    id: str = Field(pattern=IDENTIFIER)
    fixture: str = Field(pattern=IDENTIFIER)
    event_id: str
    attempt_timeout_ms: int | None = Field(default=None, ge=1, le=10000)
    max_attempts: int | None = Field(default=None, ge=1, le=3)
    invalid_signature: bool = False


class AckIntent(StrictModel):
    intent: Literal["create", "update", "delete", "duplicate", "no_effect"]
    entity: str
    match: dict[str, str | int | float | bool | None] = Field(min_length=1)


class Scenario(StrictModel):
    id: str = Field(pattern=IDENTIFIER)
    deliveries: list[ExternalDelivery] = Field(min_length=1, max_length=10)
    steps: list[Step] = Field(min_length=1, max_length=10)
    delivery_policy: AttemptPolicy = Field(default_factory=AttemptPolicy)
    context: dict[str, Any] = Field(default_factory=dict)
    acknowledgements: dict[str, AckIntent] = Field(default_factory=dict)
    ack_delivery_id: str | None = None
    expected_status: dict[str, Literal["2xx", "4xx"]] = Field(default_factory=dict)
    require_overlap: bool = False
    require_retry: bool = False
    settle_ms: int = Field(default=0, ge=0, le=2000)

    def delivery(self, delivery_id: str) -> ExternalDelivery:
        return next(item for item in self.deliveries if item.id == delivery_id)

    def resolve_attempts(self, delivery: ExternalDelivery) -> tuple[int, int, list[int]]:
        return (delivery.attempt_timeout_ms or self.delivery_policy.attempt_timeout_ms,
                delivery.max_attempts or self.delivery_policy.max_attempts,
                self.delivery_policy.backoff_ms)

    @model_validator(mode="after")
    def validate_schedule(self):
        ids = [d.id for d in self.deliveries]
        dispatched = [name for step in self.steps for name in step.deliveries]
        if len(set(ids)) != len(ids) or sorted(dispatched) != sorted(ids):
            raise ValueError("deliveries must have unique ids and occur in exactly one step")
        if set(self.expected_status) - set(ids):
            raise ValueError("expected_status references an unknown delivery")
        if set(self.acknowledgements) - set(ids) or (self.ack_delivery_id and self.ack_delivery_id not in ids):
            raise ValueError("acknowledgement references an unknown delivery")
        if self.ack_delivery_id and self.context.get("acknowledgement") is None:
            raise ValueError("ack_delivery_id applies only to context.acknowledgement")
        if self.context.get("acknowledgement") is not None:
            if self.acknowledgements or (len(ids) > 1 and not self.ack_delivery_id):
                raise ValueError("scenario acknowledgement requires an explicit delivery binding")
        budget = sum(s.delay_before_ms for s in self.steps) + self.settle_ms
        for step in self.steps:
            if len(step.deliveries) > 10:
                raise ValueError("concurrent group exceeds 10 deliveries")
            costs = []
            for name in step.deliveries:
                timeout, attempts, backoff = self.resolve_attempts(self.delivery(name))
                if timeout > 10000 or attempts > 3 or any(x < 0 for x in backoff):
                    raise ValueError("attempt policy exceeds exec@1 limits")
                costs.append(timeout * attempts + sum(backoff[:attempts-1]))
            budget += max(costs)
        if budget > 25000:
            raise ValueError("planned execution exceeds the 25000ms budget")
        if self.require_overlap and not any(len(step.deliveries) > 1 for step in self.steps):
            raise ValueError("require_overlap needs a step with at least two deliveries")
        return self


class Manifest(StrictModel):
    duress: Project
    target: Target
    delivery: Delivery = Field(default_factory=Delivery)
    observation: Observation
    contract: FileReference
    fixtures: FixturesReference
    scenarios: list[Scenario] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def compatible(self):
        if len({s.id for s in self.scenarios}) != len(self.scenarios):
            raise ValueError("scenario ids must be unique")
        if self.observation.adapter == "postgresql@1":
            if not self.observation.database_ref or not self.target.isolated_test_database:
                raise ValueError("PostgreSQL requires database_ref and isolated_test_database=true")
        if self.delivery.signature == "none" and any(d.invalid_signature for s in self.scenarios for d in s.deliveries):
            raise ValueError("invalid_signature needs a signed delivery; signature is none")
        if self.target.mode == "staging" and self.observation.adapter != "postgresql@1":
            raise ValueError("staging currently requires independent PostgreSQL observation")
        if self.target.mode == "staging" and self.delivery.signature != "none" and not self.delivery.secret_ref:
            raise ValueError("staging signatures require a local secret_ref")
        return self


@dataclass
class LoadedProject:
    path: Path
    manifest: Manifest
    cwd: Path
    fixtures_path: Path
    fixtures: dict[str, Any]
    contract: Any
    payloads: dict[str, bytes]
    expected_schema: str | None = None
    ca_bundle_path: Path | None = None

    def scenario(self, name: str) -> Scenario:
        for scenario in self.manifest.scenarios:
            if scenario.id == name:
                return scenario
        raise ValueError(f"unknown scenario {name!r}")

    def resolve(self, ref: str | None) -> str:
        if not ref or not os.environ.get(ref):
            raise ValueError(f"required environment reference is unavailable: {ref or '(not configured)'}")
        return os.environ[ref]


def _load_json(path: Path, label: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(f"{label} {path} is not valid JSON: {exc}") from None


def _credential_path(value: Any, path: str) -> str | None:
    """Locate the first name or text that record redaction would replace.

    Saved evidence and Failure DNA are redacted by field name. A delivery or
    entity named like a credential would lose its evidence after a run, so the
    manifest is refused before one.
    """
    from .storage import _key_is_sensitive, _redact_text
    if isinstance(value, dict):
        for key, item in value.items():
            where = f"{path}.{key}"
            found = where if _key_is_sensitive(str(key)) else _credential_path(item, where)
            if found:
                return found
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            found = _credential_path(item, f"{path}[{index}]")
            if found:
                return found
    elif isinstance(value, str) and _redact_text(value) != value:
        return path
    return None


def load_project(path: Path) -> LoadedProject:
    from .contract import EvaluationContext, Snapshot, evaluate, load_contract, unchecked_declarations

    path = path.expanduser().resolve(strict=True)
    if path.stat().st_size > 256_000:
        raise ValueError("manifest exceeds 256KB")
    try:
        manifest = Manifest.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"manifest {path} is not valid TOML: {exc}") from None
    except ValidationError as exc:
        details = "; ".join(".".join(map(str,e["loc"])) + ": " + e["msg"]
                            for e in exc.errors(include_input=False))
        raise ValueError("invalid manifest: " + details) from None
    cwd = (path.parent / manifest.target.cwd).resolve(strict=True)
    if not cwd.is_dir():
        raise ValueError("target cwd must be an existing approved directory")
    fixtures_path = (path.parent / manifest.fixtures.file).resolve(strict=True)
    if fixtures_path.stat().st_size > 1_000_000:
        raise ValueError("fixtures exceed 1MB")
    fixtures = _load_json(fixtures_path, "fixtures file")
    from .storage import _redact
    if _redact(fixtures) != fixtures:
        raise ValueError("fixture credential fields are forbidden; use environment references for secrets")
    event_fixtures = fixtures
    if manifest.fixtures.events_file:
        events_path = (path.parent / manifest.fixtures.events_file).resolve(strict=True)
        if events_path.stat().st_size > 1_000_000:
            raise ValueError("event fixtures exceed 1MB")
        event_fixtures = _load_json(events_path, "event fixtures file")
    if not isinstance(event_fixtures, dict) or not isinstance(event_fixtures.get("events"), dict):
        raise ValueError("fixtures must contain an events object")
    payloads = {}
    for name, event in event_fixtures["events"].items():
        if not isinstance(event, dict) or set(event) not in ({"payload"}, {"raw_json"}):
            raise ValueError("event fixtures require exactly payload or raw_json")
        if "raw_json" in event and not isinstance(event["raw_json"], str):
            raise ValueError(f"event fixture {name!r}: raw_json must be a string; use payload for a JSON object")
        body = (event["raw_json"].encode() if "raw_json" in event
                else json.dumps(event["payload"], separators=(",", ":")).encode())
        try:
            decoded = json.loads(body)
        except ValueError as exc:
            raise ValueError(f"event fixture {name!r}: raw_json is not valid JSON: {exc}") from None
        if not isinstance(decoded, dict):
            raise ValueError("event payloads must be JSON objects")
        if _redact(decoded) != decoded:
            raise ValueError("event fixture credential fields are forbidden; use environment references for secrets")
        payloads[name] = body
    for scenario in manifest.scenarios:
        if any(d.fixture not in payloads for d in scenario.deliveries):
            raise ValueError(f"{scenario.id}: unknown event fixture")
    contract = load_contract((path.parent / manifest.contract.file).resolve(strict=True))
    delivery = manifest.delivery.model_dump(mode="json", exclude={"secret_ref", "header_refs"})
    found = (_credential_path(contract.model_dump(mode="json"), "contract")
             or _credential_path({name: None for name in payloads}, "events")
             or _credential_path(delivery, "delivery"))
    for scenario in manifest.scenarios:
        found = found or _credential_path(scenario.model_dump(mode="json"), f"scenarios.{scenario.id}")
    if found:
        raise ValueError(f"{found} looks like a credential and would be redacted from the evidence; "
                         "rename it, or supply a secret through an environment reference")
    for scenario in manifest.scenarios:
        unchecked = unchecked_declarations(contract, EvaluationContext.model_validate(scenario.context),
                                           acknowledged=bool(scenario.acknowledgements))
        if unchecked:
            raise ValueError(f"{scenario.id}: declared but never checked by the contract: " + "; ".join(unchecked))
        missing = Snapshot(entities={}, available=False, valid=False, settled=False)
        invalid = [r for r in evaluate(contract, missing, missing, context=scenario.context)
                   if r.status == "invalid"]
        if invalid:
            raise ValueError(f"{scenario.id}: invalid context: {invalid[0].explanation}")
        for intent in scenario.acknowledgements.values():
            ack_context={**scenario.context,"acknowledgement":{
                **intent.model_dump(mode="json"),"successful":False,"status_code":None}}
            invalid=[r for r in evaluate(contract,missing,missing,context=ack_context) if r.status=="invalid"]
            if invalid:
                raise ValueError(f"{scenario.id}: invalid acknowledgement: {invalid[0].explanation}")
    ca_bundle_path = None
    if manifest.target.ca_bundle is not None:
        # Relative paths resolve from the manifest, like every other file reference.
        ca_bundle_path = (path.parent / manifest.target.ca_bundle).resolve()
        if not ca_bundle_path.is_file():
            raise ValueError("ca_bundle must name an existing file")
        if ca_bundle_path.stat().st_size > 1_000_000:
            raise ValueError("ca_bundle exceeds 1MB")
    return LoadedProject(path, manifest, cwd, fixtures_path,
                         {"seed":fixtures,"events":event_fixtures["events"]}, contract, payloads,
                         ca_bundle_path=ca_bundle_path)
