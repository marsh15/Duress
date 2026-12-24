# Engineering walkthrough

For an engineer who will change this code. It follows real execution through the source and says why each part is the way it is. Reference documents: [Architecture](ARCHITECTURE.md), [Decisions](DECISIONS.md), [Failure DNA](FAILURE_DNA.md), [External projects](productization/EXTERNAL_PROJECTS.md).

## 1. How the application starts

There are two entry points and one set of services.

- **CLI.** `pyproject.toml` maps `duress` to `main()` in [`cli.py`](../src/duress/cli.py). `main()` makes `SIGTERM` and `SIGHUP` behave like Ctrl-C, runs the Typer `app`, and turns an unhandled exception into exit code 3, because Python's default of 1 would read as FAIL. Commands taking `--config` go to `external/`; the others build a `Workspace` ([`services.py`](../src/duress/services.py)).
- **Server.** `duress serve` calls `create_app()` in [`api.py`](../src/duress/api.py). It builds `Settings` from the environment, adds middleware (`LimitRequestBody`, `LocalHostOnly`, security headers), registers the synchronous replay and verify routes, then calls `install_backend_routes()` ([`api_backend.py`](../src/duress/api_backend.py)) for background jobs, `install_web()` ([`web/__init__.py`](../src/duress/web/__init__.py)) for pages, and `install_external()` ([`external/web.py`](../src/duress/external/web.py)) for the local `/projects` workbench.

`Workspace.discover()` finds the target profiles and the runtime home. `workspace.prepare()` creates the directories. `_finish()` sweeps process groups abandoned by an earlier crash before anything new runs.

## 2. The most important workflow: one trial

A *trial* is one run of one scenario against a fresh copy of the target. Everything else repeats trials and counts their verdicts.

`run_scenario()` in [`operations.py`](../src/duress/operations.py) loops over trials. For each one, `TrialSupervisor.run()` in [`target.py`](../src/duress/target.py) goes through these phases, each with its own time limit in [`limits.py`](../src/duress/limits.py):

1. `_prepare()` creates a new database, loads the seed and checks that the baseline equals it.
2. `_start()` launches the target in its own process group on a free loopback port, writes a pidfile, and polls `/healthz` until it returns this trial's instance id. A leftover process on the same port cannot be mistaken for the target.
3. `_execute()` calls `run_schedule()` in [`runner.py`](../src/duress/runner.py). Deliveries in one step wait on a shared `asyncio.Event` gate and are released together. Each attempt has a total timeout. Retries follow the declared policy and are signed again.
4. `_settle()` sends `SIGTERM`, waits for exit 0, and confirms from the process table that the whole group is gone. **Only then is the database read.** A live process could still be writing.
5. `_evaluate()` copies the database and reads the business tables.

`evaluate_trial()` in [`oracle.py`](../src/duress/oracle.py) turns the observation into PASS, FAIL or INCONCLUSIVE. The order of its ten steps is the core of the product:

- A broken harness, an unready target or unreadable state is INCONCLUSIVE.
- A violation that an interrupted process cannot cause (two fulfilments for one order) is FAIL even when settlement was not clean.
- Every other violation needs a clean settlement and the declared evidence, such as overlapping requests.
- PASS is what remains.

`aggregate()` in [`aggregation.py`](../src/duress/aggregation.py) combines trials. One FAIL decides the scenario. PASS needs the full quota of valid trials and at most a small allowance of inconclusive ones.

## 3. Where the business logic lives

| Question | Code |
| --- | --- |
| Which events are sent, in which order? | [`scenarios.py`](../src/duress/scenarios.py) (S1–S9 templates), validated by [`schedule.py`](../src/duress/schedule.py) |
| What must be true of the stored payments? | [`invariants/payments_ref_v1.py`](../src/duress/invariants/payments_ref_v1.py): INV-1 to INV-6 |
| What must this scenario have caused? | [`expectations.py`](../src/duress/expectations.py): effects, evidence, pass conditions |
| What must be true of *your* data? | [`external/contract.py`](../src/duress/external/contract.py): seven declarative invariant kinds, no code or SQL |
| Is an artifact safe and compatible to run? | [`preflight.py`](../src/duress/preflight.py), `external/artifacts.py::preflight` |
| Is a fix verified? | [`verify.py`](../src/duress/verify.py): `candidate_size`, `control_decision`, `candidate_decision` |

[`targets/razorpay_ref/`](../targets/razorpay_ref/) holds the demonstration defect. `vulnerable/handler.py` checks for a fulfilment, awaits the provider, then inserts. `naive_fix/handler.py` records event ids first, which stops redelivery of one event and not two events for one order. `fixed/handler.py` repeats the check inside `BEGIN IMMEDIATE` and relies on uniqueness constraints.

## 4. How data moves

```
scenario template + roles ──build_scenario()──► BuiltScenario (schedule, expectation, fixtures)
      │ run_scenario()                                    ▲
      ▼                                                   │ scenario_from_document()
TrialObservation (attempts, tables, settlement)           │
      │ evaluate_trial()                                  │
      ▼                                                   │
TrialVerdict ──aggregate()──► AggregateVerdict ──build_dna()──► DnaDocument (JSON)
                                                          └─► replay, verify-fix, reduce
```

Scenarios name *roles* (`order:A`), not row ids, so a failure signature is the check, the kind and the roles. That is why the same failure is recognised in another database. All these types are strict Pydantic models in [`models.py`](../src/duress/models.py); unknown fields are errors.

`run_investigation()` in [`orchestrator.py`](../src/duress/orchestrator.py) sits above this. It gets hypotheses (cached, live, or none in exhaustive mode), selects registered scenarios, runs them, characterises failures into DNA, and saves its record after every step so the page can show progress. A model only influences which registered scenarios run. It never decides a verdict.

External projects take a parallel path with the same runner and supervisor: `load_project()` ([`external/manifest.py`](../src/duress/external/manifest.py)) → `trial()` ([`external/services.py`](../src/duress/external/services.py)) → `ExternalSupervisor` ([`external/lifecycle.py`](../src/duress/external/lifecycle.py)) → `observe()` ([`external/observers.py`](../src/duress/external/observers.py)) → `evaluate()` ([`external/contract.py`](../src/duress/external/contract.py)).

## 5. How persistence works

There is no application database. Records are JSON files, because each is written by one process, read whole, and useful to copy elsewhere.

- Bundled records live under `DURESS_HOME` or `.duress/`: `investigations/`, `dna/`, `operations/`, `reductions/`, `differentials/`, `evidence/`. `atomic_write_text()` in [`store.py`](../src/duress/store.py) writes a temporary file and renames it, so a reader never sees half a record.
- `reproducer_sha256` is the hash of the canonical JSON of the `reproducer` section, and `dna_id` is its first 16 characters. Characterisation and reduction links are outside it, so they can be added without changing the identity.
- External records ([`external/storage.py`](../src/duress/external/storage.py)) add a checksum, owner process, redaction, symlink refusal and `0600` files, because they may describe a private application.
- PostgreSQL trials use one schema per trial, named by Duress and dropped after the process group is gone.

## 6. How failures are handled

- **Of the target:** a crash, a hang, a full disk or an orphaned child is a fact about the trial. It makes the trial INCONCLUSIVE with a reason, never PASS.
- **Of Duress:** `TrialSupervisor.run()` finishes settlement even when it is cancelled twice (`outlast_cancellation`), then removes its files. After `SIGKILL`, the pidfile lets `sweep()` find the group. It compares the process start time first, so a reused pid is never killed.
- **Of a job:** background tasks end in a terminal record. At startup, records whose owner process is gone become `failed`.
- **Of the model:** `LlmError` and `OutputInvalid` lead to exhaustive execution, with the reason in `fallback_reason`.
- **Of an operator:** configuration errors exit 3 with one line and never look like a verdict.

## 7. Why it is structured this way

One Python process with files is enough for a tool that runs one operation at a time on one machine. The admission gate (`OperationGate` in `api.py`) is a deliberate limit: two concurrent operations would disturb each other's timing, which is what is being measured. Targets are separate processes, because a verdict needs proof that all writers have stopped, and only process exit gives it.

## 8. The decisions that matter most

1. **Three outcomes.** INCONCLUSIVE keeps missing evidence from becoming a PASS.
2. **Read state only after confirmed exit.** Managed trials do this; staging, which has no process to stop, needs a cooperative quiescence probe instead ([`external/quiescence.py`](../src/duress/external/quiescence.py)).
3. **A signature, not a stack trace,** identifies a failure, so replay and verification compare meaning.
4. **Verification needs a control.** `verify-fix` must first reproduce the failure on the vulnerable target. Otherwise "no failure" could mean "nothing was tested".
5. **Pinned trust core.** [`tests/unit/test_core_freeze.py`](../tests/unit/test_core_freeze.py) fails when a verdict-deciding file changes without a recorded re-pin.

## 9. Alternatives that were considered

- *Mock the database or trust the response.* This is the gap the project exists to show: the handler returns 200 in both cases.
- *Inspect a live database.* Rejected for managed targets; a stable read does not prove that nothing is in flight.
- *Random stress instead of controlled release.* The provider rendezvous in [`provider_stub.py`](../src/duress/provider_stub.py) holds concurrent handlers at the await, so the race is repeatable. Fault-free `black_box` rates are recorded separately, so controlled timing is never presented as natural frequency.
- *Custom Python checks for external projects.* Declarative contracts were chosen because a DNA artifact must be portable without carrying executable code.

## 10. Limitations

- The evidence covers the schedules that ran. There is no claim about other timings, loads or environments.
- External applications must initialise in 5 s, be ready in 10 s, and exit 0 on `SIGTERM`. The limits are fixed.
- Staging runs one trial per scenario and depends on an attestation that Duress cannot verify. `verify-fix` and `reduce` need a managed target.
- External DNA is tied to the exact Duress source, so upgrading means recording it again.
- INV-6 does not notice a payment re-pointed *into* an order the scenario may change.
- One operation at a time, one API worker, and quotas held in memory.
- `memory_mb` is polling on macOS and an address-space limit on Linux, where runtimes that reserve large virtual ranges (Node.js, Java, Go) may need a higher value. This was not tested.

## 11. How to extend it safely

- **A new external check:** add a model to the `Invariant` union, validate its columns in `Contract.validate_references`, evaluate it in `_evaluate_one`, list its entities in `_required_entities`. If it reads scenario context, add it to `unchecked_declarations`, or a forgotten invariant becomes a silent PASS. Compare values with `_values_equal` or `_ValueIndex`, never with `==`.
- **A new bundled scenario:** add a builder in `scenarios.py`, its expected verdicts, and a matrix test. Changing an existing template needs a new template version.
- **A trust-core change:** write the failing test first, make the change, update the hash in [`core-freeze.json`](productization/core-freeze.json), and add an entry to `DECISIONS.md`. Changing the invariant pack changes its digest and makes existing DNA incompatible.
- **Before finishing:** `uv run --locked ruff check src targets scripts tests`, then the non-browser and browser suites from the README. The integration tests start real processes and are sensitive to machine load. A timeout under load is a reason to run the test again alone, not to raise its limit.

## 12. What the December 2026 audit changed

[D-RELEASE-12](DECISIONS.md) lists every change. By area:

- **External verdicts:** one equality for observed and declared values; unchecked declarations are errors; staging runs once and refuses comparisons; a FAIL survives an artifact that cannot be exported.
- **Runner and supervisor:** total attempt timeouts; replies with any JSON type; a failed state copy costs one trial.
- **Reduction and model handling:** no minimality claim without a reproducing original; more provider failures fall back.
- **CLI and web:** clean cancellation on `SIGTERM`; explanations from the deciding trial; the project page, live progress, Back, small screens and printing.
- **Documentation and packaging:** requirements for external applications, the hosted token, a smaller container image.

## 13. Why those changes were necessary

Three of the defects reported PASS for a broken application or FAIL for a correct one. For this tool that is worse than a crash, because its only product is the verdict. They had one cause in common: a check that silently had nothing to look at. A reference of another type matched no rows, a declaration had no invariant, and a second staging trial measured the first one's leftovers. The rule to keep is: **when a check cannot observe its subject, say so. Never let it pass.**
