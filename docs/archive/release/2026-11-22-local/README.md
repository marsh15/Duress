# Local journey revalidation — 21–22 November 2026

Starting checkout: `main` at `4ae98f139ed59e89f3eeee5bd64997c0d2e22617`, matching
freshly fetched `origin/main`. Python 3.12.12, SQLite 3.53.4, macOS 27 arm64.
Setup: `uv sync --locked --python 3.12`. See [environment.json](environment.json).
These are local observations of bundled synthetic targets, not real payment providers.
Cached proposals are authored fixtures (`duress-authored-fixture`).

## Demonstrated journey

The retained commands ran during the same acceptance session, before the test-harness
correction below. No application, target, execution or verdict code changed afterwards.
The first three commands used `DURESS_HOME=/tmp/duress-journey-home` and
`uv run --python 3.12 duress`:

1. `investigate razorpay-vulnerable --mode cached --json`: exit **1**, lifecycle
   `completed`, business verdict **FAIL**, 32 trials. S1 and S2 each passed 5/5.
   S3 and S5 each failed 4/4 valid trials with two additional inconclusive trials each.
   The finding was `INV-1@1 / duplicate_fulfilment / order:A`; DNA
   `0edb63c480dbc29b` was generated. [Actual investigation](journey/investigation.json).
2. `replay 0edb63c480dbc29b --json`: exit **1**, **REPRODUCED**, 9/9 valid matching
   failures and two inconclusive trials (11 total). It overlapped the original gate;
   those inconclusive observations remain in the [result](journey/replay-overlapped.json).
   Load is not established as their cause.
3. `verify-fix 0edb63c480dbc29b --candidate razorpay-fixed --json`: exit **0**,
   **VERIFIED**, control 5/5 matching failures, candidate 20 valid trials with no
   failures or inconclusive trials. [Complete bounded statement](journey/verify-fix.json).

The [unchanged DNA bytes](journey/dna.json) retain the reproducer digest, schedule,
invariant definitions and observed violation. A read-only query of that trial's retained
supervisor SQLite snapshot showed **three fulfilments for `order_A` / `pay_A1`**;
[the extracted business rows](journey/observed-state.json) preserve the independent state.

Exit 1 denotes a reproduced business defect here. Lifecycle completion does not imply
PASS. VERIFIED is bounded empirical evidence for this reproducer and its stated
independence assumption; it is not universal correctness.

## Cleanup diagnosis and correction

Two complete gates before the correction each returned **846 passed, 1 failed,
1 skipped, 33 deselected**. Both failed only `test_sigint_cleanup` at its 20-second
communication timeout. The first overlapped other checks; the second did not.
[First output](gate-before-fix-overlapped.log.gz), [isolated output](gate-before-fix-isolated.log.gz).
Twenty-five foreground passes under CPU load did not explain these background failures.

The minimized reproduction was:

```bash
trap '' INT
DURESS_RECORD_MEASUREMENTS=0 uv run --locked --python 3.12 pytest -q tests/integration/test_isolation.py::test_sigint_cleanup
```

Before the correction: **1 failed in 21.82 s**, the same timeout. Background shells can
pass an ignored SIGINT disposition through exec; a Python CLI inheriting that disposition
does not install normal Ctrl-C handling. The test now explicitly establishes normal
foreground Python SIGINT handling before running the real CLI module, and covers parent
dispositions for both foreground and background launches. Its timeout, exit-code,
process-group and pidfile assertions remain intact. The minimized command then returned
**1 passed in 1.88 s** before parametrization was added.

The test's failure cleanup also uses the existing `force_kill_members` fallback and
confirms disappearance, rather than trusting group signalling on macOS. The two orphaned
`hang_on_shutdown` fixture processes from failed test runs were individually identified,
killed and confirmed gone. No application signal policy or supervisor semantics changed.

Focused post-edit command:

```bash
DURESS_RECORD_MEASUREMENTS=0 uv run --locked --python 3.12 pytest -q tests/integration/test_isolation.py tests/unit/test_cli_outcomes.py tests/unit/test_core_freeze.py --junitxml=/tmp/duress-cleanup-20261122.xml
```

Result: **19 passed in 24.98 s**, including both SIGINT dispositions, cancellation,
orphan cleanup, pidfile sweep, WAL snapshots and CLI outcomes. [JUnit](cleanup.xml).

## Complete post-edit gate

```bash
DURESS_HOME=$(mktemp -d /tmp/duress-acceptance-20261122.XXXXXX) DURESS_RECORD_MEASUREMENTS=0 uv run --locked --python 3.12 pytest -q -m 'not slow and not browser' --junitxml=docs/release/2026-11-22-local/gate.xml
```

Result: exit **0**, **848 passed, 1 skipped, 33 deselected** in **951.65 s**.
[Output](gate.log), [JUnit](gate.xml). The skip is the PostgreSQL module because the
default environment lacks psycopg. Both SIGINT parent dispositions passed in this complete
run. The existing Starlette/httpx deprecation warning remains. This gate includes the
replay/preflight, verification truth table, invariants, isolation and sweep regressions.

The PostgreSQL path was then exercised separately:

```bash
UV_PROJECT_ENVIRONMENT=/tmp/duress-pg-20261122 uv sync --locked --python 3.12 --extra postgresql
DURESS_RECORD_MEASUREMENTS=0 UV_PROJECT_ENVIRONMENT=/tmp/duress-pg-20261122 uv run --locked --python 3.12 --extra postgresql pytest -q tests/integration/test_staging_postgres.py tests/unit/test_external_network.py tests/unit/test_external_staging_trial.py --junitxml=docs/release/2026-11-22-local/postgres.xml
```

Result: exit **0**, **26 passed in 40.31 s**, no skips. [Output](postgres.log),
[JUnit](postgres.xml). PostgreSQL 14.21 and psycopg 3.3.6 were available locally.
The real PostgreSQL cases covered attested PASS, duplicate-effect FAIL, continuously
changing state INCONCLUSIVE, and unreachable database INCONCLUSIVE. No `duress_it_*`
database remained afterwards. This does not establish managed/staging-server support
beyond these local controls. [Exact subprocess commands and runtimes](checks.json).

The repository's documented Playwright suite then ran against its disposable local
server, using the installed Chromium browser:

```bash
DURESS_RECORD_MEASUREMENTS=0 DURESS_BROWSER_TESTS=1 DURESS_HOME=<disposable-directory> uv run --locked --python 3.12 pytest -q tests/browser --junitxml=docs/release/2026-11-22-local/browser.xml
```

Result: exit **0**, **30 passed in 183.14 s**, no skips. [Output](browser.log),
[JUnit](browser.xml). This includes actual investigation, retained state, DNA download,
replay, verification, reduction, differential, tamper rejection, keyboard navigation,
responsive layout and axe checks. The exact temporary home is retained in `checks.json`.

## Packaging already exercised

`uv build --wheel --out-dir /tmp/duress-wheel-20261121/dist` succeeded. The wheel was
installed with `uv pip install` into a fresh `uv venv --python 3.12` outside the checkout.
From that directory, the installed `duress targets` resolved bundled resources and
`duress run razorpay-fixed --scenario S1 --json` returned exit **0**, **5/5 PASS**.
[Actual S1 result](journey/installed-wheel-s1.json).

The installed executable also built S3 DNA `e8007dd56adae8ae`, reproduced it in
10/10 valid trials, and returned VERIFIED for the fixed target. The wheel has 126 members;
its SHA-256 and byte-for-byte package Python comparison are in the environment record.

## Independent installed-wheel artifact-only check

After all suites completed, a new directory outside the checkout initially contained
only `home/dna/0edb63c480dbc29b.json`, copied byte-for-byte from the investigation's DNA.
`DURESS_ROOT` and `PYTHONPATH` were removed from the subprocess environment.
The wheel interpreter's [import check](installed-import.log) confirmed `duress` loaded
from that venv's `site-packages`. The installed CLI ran these commands with
`DURESS_HOME` set to the new home:

- `duress replay 0edb63c480dbc29b --json`: exit **1**, **REPRODUCED**, **10/10 valid
  matching failures**, zero inconclusive. [Actual JSON](portable-replay.log).
- `duress verify-fix 0edb63c480dbc29b --candidate razorpay-fixed --json`: exit **0**,
  **VERIFIED**, **5/5 failing controls**, **20 valid candidate trials, zero failures**,
  zero inconclusive. [Actual JSON and conditional statement](portable-verify.log).
- `duress sweep`: exit **0**, `nothing to sweep`; no pidfiles remained.
  [Output](portable-sweep.log).

The exact executable paths, argv, working directory, environment overrides, exit codes
and wall times are in [checks.json](checks.json). Final process-table inspection found
no bundled target or local browser-test API process remaining. The acceptance checks
ran sequentially after the full gate to keep their evidence independent of overlapping
test load.

## Scope

All 46 source hashes in `docs/productization/core-freeze.json` match. The only executable
edit is the isolation test harness. Historical files under `docs/measurements/` and prior
release directories are unchanged. New logs and records are kept in this dated directory.

No live model provider, public service, package index, deployment or payment provider was
called. Slow experiments, real organizational proxies/private CAs, managed PostgreSQL,
fresh Alan skill import and public authenticated operations are outside this local pass.
Hosted single-worker/ephemeral storage and the documented courtesy-quota limitation remain.
