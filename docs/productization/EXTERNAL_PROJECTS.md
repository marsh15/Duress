# External projects and local operation

Duress observes business effects under controlled delivery conditions. HTTP success alone is insufficient. External execution is local-first and requires an owned isolated application or an explicitly authorized staging destination. The hosted demonstration accepts neither external commands nor destination URLs.

## Install and first run

Download `duress-0.2.0-py3-none-any.whl` from [GitHub Releases](https://github.com/marsh15/Duress/releases/tag/v0.2.0) and check it against `SHA256SUMS`, or build one with `uv build --wheel`. Install it into Python 3.12 (`python -m pip install /absolute/path/to/duress-0.2.0-py3-none-any.whl`). Add `[postgresql]` to the wheel requirement for PostgreSQL support. No checkout or current-directory resource assumption is required at runtime. A package index release has not been published.

```bash
mkdir owned-integration
cd owned-integration
duress init --project owned-integration
duress doctor --config duress.toml --json
duress targets --config duress.toml --json
duress investigate --config duress.toml --mode exhaustive --json
duress check --config duress.toml --output result.json --junit result.xml --artifacts artifacts/
duress register --config duress.toml
duress serve --host 127.0.0.1 --port 8000
```

The starter is a separate, runnable SQLite resource-activation service. `init` refuses existing files. Replace its application, manifest, event fixtures and contract with your own configuration. `doctor` validates configuration and read-only PostgreSQL connectivity; it never initializes an application, starts a process, or delivers an event. Managed readiness and per-trial tables are checked only after explicit execution. External investigations currently use registered deterministic scenarios; live/cached AI proposal selection remains supported for bundled payment targets only.

## Manifest v1

The generated starter and `examples/ticketing/` are executable examples. TOML is strict: unknown fields, kinds, versions and ambiguous references are errors. Paths are resolved relative to the manifest; `target.cwd` approves the application directory. Commands are explicit argv arrays with no shell interpolation. A first argument of `python` resolves to the interpreter running Duress. Install the application's dependencies into that environment or configure its interpreter explicitly.

```toml
[duress]
schema_version = 1
project = "my-project"
[target]
id = "my-local-target"
mode = "managed"
cwd = ".."
init = ["python", "-m", "myapp", "init"]
serve = ["python", "-m", "myapp", "serve"]
readiness_path = "/healthz"
max_processes = 8
memory_mb = 1024
isolated_test_database = true
[target.env]
APP_ENV = "test"
[target.env_refs]
OWNED_TEST_TOKEN = "MY_TEST_TOKEN"
[delivery]
adapter = "http-json@1"
endpoint = "/webhooks"
method = "POST"
signature = "hmac-sha256"
signature_header = "X-Signature"
event_id_header = "X-Event-Id"
[delivery.header_refs]
Authorization = "MY_AUTHORIZATION_HEADER"
[observation]
adapter = "postgresql@1"
database_ref = "OWNED_TEST_DATABASE"
# Optional restricted observation login; omitted means the dedicated test login
# is used in a transaction forced read-only by the observer.
observer_ref = "READ_ONLY_TEST_DATABASE"
[contract]
file = "contract.json"
[fixtures]
file = "seed.json"
events_file = "events.json"
[[scenarios]]
id = "duplicate-event"
deliveries = [{id="first", fixture="paid", event_id="e1"}, {id="again", fixture="paid", event_id="e1"}]
steps = [{deliveries=["first","again"]}]
require_overlap = true
expected_status = {first="2xx", again="2xx"}
# Context declares expected effects, required transitions and scope; see CONTRACT.md.
```

`project` is a lowercase local storage identifier. More than one project is supported; candidate projects may use a different project id while sharing identical contract/fixtures/delivery semantics. Managed targets have no configured URL: Duress chooses an ephemeral loopback port. `env` contains non-secret constants; `env_refs` resolves named environment variables. Reserved runtime variables cannot be overridden. Sensitive fields and literal authentication headers are refused; use references. Because saved evidence is redacted by field name, a delivery, entity, event or header whose name looks like a credential (`authorization`, `access_token`) is also refused before a run; give the entity another name and keep the table name in `table`. Values of `env_refs` are replaced wherever they appear in evidence, except values of three characters or fewer. Put non-secret settings in `env`: if the value of a reference also occurs in the fixtures, a failure is still reported but its Failure DNA is not exported (`dna_error`).

SQLite uses `adapter="sqlite@1"` and a fresh database file, with no DSN. PostgreSQL requires `isolated_test_database=true` and an explicit `database_ref`. Use a dedicated test database, never production. The application initializes a fresh `duress_<trial>` schema; the observer reads only declared tables/columns through a repeatable read-only transaction. A separate SELECT-only login is supported through `observer_ref`; grant it usage/select privileges on trial schemas during your trusted init operation. Schema cleanup uses only Duress-generated schema identifiers after confirmed process termination. A failed cleanup makes the trial inconclusive and retains a diagnostic.

The seed file is application-owned JSON. `events_file` independently supplies `{"events":{"name":{"payload":{...}}}}`; omit it only when the application fixture itself also contains that event mapping. An event may use `raw_json` instead of `payload` to preserve exact UTF-8 bytes, whitespace and newlines. Credential-like fixture fields, including inside raw JSON, and credential-like observation columns are rejected before execution. Returned/CI records are redacted before export as well as before persistence. `headers` contains literal non-secret HTTP headers; `header_refs` supplies complete secret header values. HMAC-SHA256 signs exact raw bytes with a new managed secret each trial. Signatures are regenerated for retries.

## What the application under test must do

- **Initialize within five seconds.** `init` creates a fresh database or schema for every trial and must exit 0. A slow migration makes every trial INCONCLUSIVE with `prepare_timeout`; prepare a template database or a schema dump that loads quickly.
- **Become ready within ten seconds.** `GET <readiness_path>` must return status 200 and a JSON object whose `instance` equals `DURESS_INSTANCE`. Any other reply means not ready (`target_unavailable`).
- **Handle SIGTERM by finishing in-flight work and exiting 0** within ten seconds. A process that the signal kills, or that exits with another code, cannot show that its writes completed, so the trial is INCONCLUSIVE with `settlement:crashed` (or `settlement:forced` after the timeout). Check this first when every trial is INCONCLUSIVE: `python -m uvicorn` drains correctly but then ends itself with the same signal (exit status 143), and a server without a handler is simply killed. For uvicorn, start the application from a small script:

  ```python
  import os, signal, sys, uvicorn

  signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # uvicorn drains, then runs this
  uvicorn.run("myapp:app", host=os.environ["DURESS_HOST"], port=int(os.environ["DURESS_PORT"]))
  ```

- **Listen on `DURESS_HOST`:`DURESS_PORT`** and use `DURESS_DB` (and `DURESS_SCHEMA` for PostgreSQL). `DURESS_SECRET` verifies the signatures and `DURESS_FIXTURES` names the seed file.

These limits are fixed. On a heavily loaded machine they can turn a correct application INCONCLUSIVE, never PASS or FAIL. The reason is printed and saved with each trial.

## Scenario and contract semantics

Each delivery has `id`, `fixture`, `event_id`, optional `attempt_timeout_ms`, `max_attempts`, and `invalid_signature`. Every delivery appears exactly once in `steps`; deliveries in one step share a release gate. Steps may declare `delay_before_ms`. `delivery_policy` declares `attempt_timeout_ms`, `max_attempts`, `retry_on` (`timeout`, `connect_error`, `response`, `cancelled`) and `backoff_ms`. Retry-on-response applies to any HTTP response. `expected_status` evaluates the **terminal received response** per delivery. Missing required responses remain inconclusive.

Every declaration must be checked. `expected_effects`, `required_transitions`, `scopes` and `acknowledgements` are refused when the contract has no invariant that reads them, because they could never fail.

`require_overlap` requires measured request interval overlap for concurrent groups, and is refused when no step has at least two deliveries; it does not establish a server-side critical-section rendezvous. `require_retry` requires an actual second attempt. `settle_ms` is a bounded post-delivery wait (0–2000ms); only the subsequent verified process drain establishes managed settlement. Test-only application delay controls are declared fixture data and labelled separately from normal processing.

`acknowledgements` maps a **delivery id** to `{intent, entity, match}`. It consumes that delivery's actual responses, including responses before a retry. Another delivery's 2xx cannot supply its evidence. Effects are compared across the declared scenario's independently observed before/final state; the result does not claim causal attribution to one concurrent handler. `create` means an effect became present within this scenario, not one new write for every 2xx. `duplicate` requires an existing unchanged effect. A non-success acknowledgement makes no success-effect claim; expected-effect and response checks still run. Legacy `context.acknowledgement` requires `ack_delivery_id` when more than one delivery exists. See [CONTRACT.md](CONTRACT.md) for all seven invariant families and typed context.

Bounds preserve the existing execution envelope: 10 deliveries, groups of at most 10, at most three attempts and 10-second attempt timeouts, a 25-second planned execution budget and 30-second dispatch deadline, phased settlement and 65-second watchdog. An investigation has at most 130 trials. Observer rows, contract bytes/entities/invariants/columns and input files are bounded. Managed process groups have count and memory monitoring, CPU/file/descriptor limits, and Linux address-space limits. macOS memory enforcement is periodic RSS monitoring, not a kernel reservation; local process groups are supervision, not a security sandbox for malicious code.

## Staging

Staging declares `mode="staging"`, a `base_url` containing an exact origin, matching `allowed_origins`, and `staging_authorized=true`. It cannot declare init/serve commands. It requires independently observed PostgreSQL and local secret references for signing. Redirects are not followed. Staging authorization is a declaration by the local operator, not an inference of ownership.

The staging adapter records before/final state and real delivery attempts. Without a configured quiescence probe it always returns INCONCLUSIVE (`staging_quiescence_unverified`), because remote writer quiescence is unverified. A successful HTTP response is never treated as process termination or as quiescence. Duress sends no event when it cannot read the baseline or a declared table or column is missing (`baseline_unavailable`).

**Duress cannot reset a remote database, so a staging scenario runs exactly one trial.** Repeating it would resend the same events to state the first trial had changed. The same applies between runs and between scenarios of one run: reset or reseed the staging data before each `check`, and give scenarios separate events and entities. A `check` against leftover state reports what it sees, for example an expected effect that was already there. `verify-fix` and `reduce` compare repeated trials, so they are REJECTED for staging targets. `replay` runs one trial after the baseline schema check and also needs reset data.

Do not interpret this workflow as verified managed execution or portable staging replay. Managed local targets provide the stronger acceptance path.

### Opt-in quiescence probe

A staging target may declare `[target.quiescence]`. It is rejected for managed targets. The owned application must answer `GET <base_url><path>?nonce=N` (default `path = "/duress/quiescence"`) with exactly `{"quiescent": true, "nonce": N}`, echoing the fresh nonce, when it has no in-flight writes. Defaults are `stable_reads = 3` (range 2 to 10), `interval_ms = 200` (20 to 5000) and `timeout_ms = 5000` (100 to 10000); the stable window must fit inside `timeout_ms`. Size `timeout_ms` for your database: the 600 ms in-memory window is too tight for real PostgreSQL reads (the integration test uses 8 s), and a window that cannot settle ends INCONCLUSIVE with `quiescence_state_unstable`.

Duress establishes quiescence only when, inside the bound, an attestation succeeds before and after each of `stable_reads` consecutive reads of the observed PostgreSQL state, and that state is identical across those reads. The baseline is read only after the pre-probe succeeds. If the pre-probe fails, no event is sent and the verdict stays INCONCLUSIVE. When both probes are established, the trial may reach PASS or FAIL, with reason `remote_quiescence_attested` added. Otherwise the INCONCLUSIVE verdict stands. HTTP 2xx alone, a missing endpoint, a replayed nonce, a busy writer and drifting state all keep the verdict INCONCLUSIVE. The probe evidence records counts and reasons only, never the nonce, headers or body.

Caveats:

- Duress cannot verify from outside that the attestation is truthful. The probe is cooperative. It establishes that the owned application attested and that the observed state stayed stable, not that no other writer exists.
- The probe does not establish process termination. The default drain disclosure is replaced only by the attested quiescence reason.
- The unit tests patch observation. The real PostgreSQL staging tests use a local test application and cover repeatable-read snapshots, bracketed reads, duplicate effects, writer drift and an unreachable database. Set `DURESS_TEST_PG_ADMIN_DSN` to require the `postgresql` extra, a reachable PostgreSQL server and a role with `CREATEDB`. With no explicit DSN, the tests try libpq defaults and skip if local setup is unavailable. [PostgreSQL staging tests](../../tests/integration/test_staging_postgres.py)

## Failure DNA, replay and verification

```bash
duress dna list --config duress.toml --json
duress dna export DNA_ID --config duress.toml --output failure.json
duress replay failure.json --config duress.toml --json
duress verify-fix failure.json --config flawed.toml --candidate-config fixed.toml --json
duress reduce failure.json --config flawed.toml --json
duress report INVESTIGATION_ID --config duress.toml --output report.html
```

`external-dna@1` is a separate additive artifact contract. Existing payment DNA is unchanged. External artifacts contain the full declarative contract, seed/event fixtures, exact event bytes, schedule, expectations, adapter versions, implementation digest, observed type-aware schema fingerprint, measured sample for the exported failure signature, and the signature itself. They contain no executable commands, working directories, live signing keys, database credentials or destination origins. The receiving operator provides an independently authorized local manifest. Changed contract, fixtures, signing/delivery definitions, package code or adapter versions are refused before business delivery. The code digest includes inherited settlement, aggregation, process helpers and versioned semantics, and excludes bundled application resources from the package-code identity. The prepared baseline must match the observed schema fingerprint before any event is sent. Implementation identity intentionally requires the same release build; upgrading replay semantics requires explicit compatibility work rather than silent reinterpretation.

Managed replay uses fresh processes, state, and credentials. Staging replay checks the remote baseline's schema fingerprint before delivery. When staging quiescence is configured, both the attestations and the stable, schema-aware reads must fit inside the configured window. The probe expects an uncompressed response of at most 4,096 bytes and stops reading when that cap is exceeded. Fix verification re-establishes the vulnerable signature, then uses the control-calibrated sample-size function (20–44 candidate trials, bounded total budget). A candidate that exposes any violation stays unverified. Reduction preserves the contract, intent, schedule, required responses, and concurrency. Accepted changes receive independent replay revalidation, and the original artifacts remain available. A no-removal result is valid.

## Records, recovery and privacy

External records default to `~/.local/share/duress/projects/PROJECT/`; `DURESS_HOME` selects a common alternative root. Project identity and integrity are checked at every load. Atomic writes use unique temporary names; corrupt/partial records do not hide intact history. CLI-only registration stores the approved manifest path locally. Source credentials are environment references, never portable values. Logs and whole databases are discarded after normalized allowlisted evidence collection. No external source code is submitted to a model by the deterministic workflow.

```bash
duress project-store --config duress.toml --action diagnostics
duress project-store --config duress.toml --action reconcile
duress project-store --config duress.toml --action cleanup --retain-days 30
# Add --apply to execute the displayed retention plan.
duress project-store --config duress.toml --action export --destination project-export.json
```

The local workbench reconciles orphaned queued/running records when it starts using the owner PID and process start time. Ctrl-C, `SIGTERM` and a closed terminal cancel a run cleanly: the application is stopped and its directory and schema are removed. This applies to CLI commands and to `duress serve`. Send the signal once and wait: a third signal can interrupt the cleanup itself. After that, `SIGKILL` or a power failure, nothing has run the cleanup. For external orphan recovery, run `duress project-store ... --action reconcile`, then `DURESS_HOME=/absolute/project/store/home duress sweep`. Sweep stops leftover processes only. When no Duress run is active, delete leftover `duress-t*` directories in the project store and drop leftover `duress_t*` schemas in the test database by hand. Sweep preserves groups with live supervisors and reaps identifiable abandoned groups. Legacy pidfiles lack supervisor identity, so stop any Duress process from an older build that shares the workspace before sweeping. Imports require an explicit source and destination and preserve project identity and record integrity. Runtime project registration stays local.

The web workbench at `/projects` displays registered projects and real saved evidence. Registration/configuration remains a local CLI operation. Execution routes require loopback client/Host, same-origin browser requests, existing token authorization when configured, operation admission and quotas; hosted mode rejects execution. Local state reads also require loopback. This is a single-user local tool, not multi-tenant hosted SaaS. See [WEB.md](WEB.md), [STORAGE.md](STORAGE.md) and [CI.md](CI.md).

Ambient `HTTP(S)_PROXY` and `SSL_CERT_FILE` environment is still ignored by default, for managed and staging delivery alike. Staging targets may opt in to network settings:

- `proxy`, a literal http or https origin, or `proxy_ref`, an environment reference to one. Set at most one. Paths, queries and fragments are refused. Credentials in the proxy URL are refused in both forms, so authenticated proxies are not supported.
- `ca_bundle`, a PEM file path resolved relative to the manifest, at most 1 MB. It replaces the default trust store for that target, so only the declared certificates are trusted. Include every CA the endpoint chain needs.

Settings are validated during precheck, before any delivery. Managed targets reject them.

Tested locally: HTTPS probe and delivery through a CONNECT tunnel with a declared self-signed CA bundle (`tests/unit/test_external_network.py`, `tests/unit/test_external_staging_trial.py`), certificate verification still enforced through the tunnel, and an unreachable proxy or a proxy that cannot reach the origin both stay INCONCLUSIVE. Not tested: authenticated proxies (refused by design), proxy auto-configuration, TLS-intercepting proxies, or any real organisational proxy or private CA. Failed connectivity remains INCONCLUSIVE. This is an explicit beta limitation, not evidence about the integration's business behavior.
