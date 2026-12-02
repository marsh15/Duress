# Completion audit

Branch `complete/finish-20261109`, started from `main` at `0f36abe`. Every row states what was found, the evidence, and its disposition. "Fixed" names the commit. "Documented limitation" means the behaviour is real, was not changed, and the documentation now says so. "Human-only" means it needs an account, key, token or network action that was not available or not authorized. Results of the verification runs are in the section appended to [EVIDENCE.md](../EVIDENCE.md).

Trust core: no hash of `runner`, `oracle`, `preflight`, `replay`, `target`, `limits`, `aggregation`, `expectations`, `signing`, the invariants or the semantics module changed. Two application files (`src/duress/cli.py`, `src/duress/external/commands.py`; the only `src/` files changed) were edited and re-frozen in `core-freeze.json`. No execution semantics or verdict rule changed.

## Gaps

| # | Gap | Evidence | Severity | Disposition |
|---|---|---|---|---|
| 1 | `verify-fix` with a mistyped DNA id exited **1** with a traceback, the same code as `NOT_VERIFIED`. Unknown `--vulnerable`/`--candidate`, `replay --target`, and unreadable `--config` manifests (`targets`, `dna list/export`, `report`, `project-store`) also escaped as tracebacks | `duress verify-fix nosuchdna` exit 1 `FileNotFoundError`; `replay`, `reduce`, `report` already exited 3 | High (a CI gate cannot tell a typo from a failed fix) | Fixed `2a2d895` (tests in `tests/unit/test_cli_outcomes.py`) |
| 2 | HTTPS through an HTTP proxy (CONNECT) was untested | README / EXTERNAL_PROJECTS said so | Medium | Fixed `f6a5d78`: CONNECT tunnel fixture, declared CA bundle, certificate verification still enforced, unreachable proxy and unreachable origin stay INCONCLUSIVE. Real organisational proxies and private CAs remain untested (documented) |
| 3 | The real PostgreSQL staging path was only covered with a patched observer | `tests/unit/test_external_staging_trial.py` patches `observers.observe` | Medium | Fixed `f6a5d78`: `tests/integration/test_staging_postgres.py` creates and drops a throwaway database; PASS, duplicate-effect FAIL, drifting-writer INCONCLUSIVE, unreachable-database INCONCLUSIVE. Skips cleanly without psycopg or a server. Writing it exposed that the in-memory 600 ms stable window is too tight for real reads (first run INCONCLUSIVE `quiescence_state_unstable`); the test uses an 8 s window. Not a product defect, but operators should size `timeout_ms` for their database |
| 4 | Invalid public trial (`harness:target_unavailable`) | `docs/investigations/INVALID_TRIAL.md`; no readiness distribution exists | Medium | Documented limitation plus tooling `9e2bb8a`: `scripts/measure_readiness.py` reports per-phase timings and headroom against the 10 s budget, from fresh local trials or an exported investigation record. **No budget was changed** (no measurement from the slow host). The Free-tier measurement is human-only (see checklist) |
| 5 | Live-LLM failure paths | `tests/integration/test_live_mock_server.py`, `tests/unit/test_llm.py` | Low | Reviewed: timeout, malformed JSON, truncated JSON, citation rejection, schema violation, model-declared outcome, 429/5xx, malformed envelope, null content, repair failure were already covered. Empty/whitespace content was only parser-tested; end-to-end test added in `bd753f4`. A real provider has still never been called (human-only) |
| 6 | `core-freeze.json` was only checked by hand | No test referenced it | Medium | Verified 46/46 hashes matched at the start. Fixed `414631e`: `tests/unit/test_core_freeze.py` gates the trust-core subset |
| 7 | `.dockerignore` patterns were root-anchored: `.claude/worktrees` (613 MB, with nested `.duress` homes) would be copied by `COPY . .`. `.gitignore` lacked `.env*`, `*.db` | CI/Docker review | Medium | Fixed `15e1070` |
| 8 | `productization.yml` cancelled the run validating the previous `main` commit on a quick second push | `cancel-in-progress: true` with a `push: main` trigger | Low | Fixed `2419602` |
| 9 | Docs drift: handoff said usage errors exit 3 (Typer exits 2), omitted 401/413; OPERATIONS omitted `/guide`, `/design-system`, `/projects`; README omitted `DURESS_LLM_CACHE` and the full effect of `DURESS_HOSTED`; CI.md overstated artifact upload | Re-derived from `cli.py`, `api.py`, `web/`, `external/web.py` | Low | Fixed `781586a` (and `2419602` for CI.md) |
| 10 | Secret scan | 196 commits and the working tree: no real credential; all hits are test placeholders, env-var names or runtime-generated values | n/a | Clean (coverage limits in the EVIDENCE section) |
| 11 | Quota key is the first `X-Forwarded-For` entry with no trusted-proxy check, so a client can pick its own key and avoid the 3/hour, 30/day quota | `api.py` `client_key` | Medium | Documented limitation (OPERATIONS). Whether Render's edge overwrites or appends the header was not verified, so the safe fix cannot be chosen from here. The single-operation gate, token and loopback-only targets still apply |
| 12 | Bundled managed targets inherit the full parent environment, including `DURESS_DEMO_TOKEN` and `DURESS_LLM_API_KEY` | `target.py` copies `os.environ` | Low (bundled targets are repository code; external targets already get an allow-listed environment) | Documented limitation. `target.py` is trust core; changing it needs a proven verdict bug |
| 13 | Container runs as root; base images and `postgres:16-alpine` are tag- not digest-pinned; `setup-uv` has no `version:` | `Dockerfile`, workflows | Low | Documented limitation, not changed (cannot validate CI changes locally) |
| 14 | CI runs the full suite including `slow`, not the README fast filter; the browser suite, `smoke.sh` and `portability.sh` run in no workflow | `productization.yml` | Low | Documented limitation |
| 15 | `sweep` exited 0 even when a recorded process group was still alive | `cli.py` | Low | Fixed: `duress sweep` now exits 3 when any group is unresolved (tests in `tests/unit/test_cli_outcomes.py`); `cli.py` re-frozen |
| 16 | `tests/integration/test_reduce.py` skips when the latency DNA is not reduced | data-dependent `pytest.skip` | Low | Justified: reduction outcome is empirical; the sibling test asserts the log for either outcome. Not changed |
| 17 | `limits.VERIFY_FIX_CANDIDATE_TRIALS = 48` versus `verify.MAX_CANDIDATE_TRIALS = 44` | both in code | Low | Not a defect: 48 is the budget ceiling, 44 the cap on the computed sample. Both are trust core |
| 18 | `duress targets` table columns run together for long variant names | Clean-wheel output | Cosmetic | Fixed `b2bb4f6` |

## Human-only

See the final report checklist: live provider run, authenticated public replay/verify, Render billing and credit review, fresh Alan-skill import, package-index and GitHub publication, and the Free-tier readiness measurement.

## Local journey revalidation — 2026-11-21/22

The scoped local-first demonstration was revalidated from `main` `4ae98f1`.
A background-shell SIGINT disposition caused two full acceptance runs to time out in
`test_sigint_cleanup`; an explicit ignored-SIGINT reproduction confirmed the cause.
Only the test launcher and its failure cleanup changed: the child establishes normal
foreground Python SIGINT handling, both inherited signal dispositions are covered, and
failed-test cleanup uses the existing per-member kill fallback with liveness confirmation.
No application, target, verdict or frozen source bytes changed.

Post-edit results: **848 passed, 1 PostgreSQL-extra skip, 33 deselected** in the main
gate; **26 passed** in the separate PostgreSQL/network/staging gate; **30 passed** in
the browser suite. The installed wheel independently replayed the exported investigation
DNA in **10/10 valid trials**, then verified the fixed candidate with **5/5 failing
controls and 20 zero-failure candidate trials**. These remain bounded empirical claims.
Commands, prior failures, raw records and exact scope are in the
[dated acceptance report](release/2026-11-22-local/README.md). No push, publication or
deployment is part of this pass; the owner-only and hosted limitations above remain.

## Packaging and CI follow-up — 2026-11-26/27

- A source build from the working checkout included `.claude/worktrees/`. The
  wheel's forced directory mappings also included an ignored `fixtures/.env`
  marker. The source archive now selects contributor paths explicitly, and the
  wheel applies ignore rules to the bundled resources. A Git export with both
  markers added produced a source archive containing all 511 tracked files plus
  `PKG-INFO`. Its wheel matched a direct wheel build, and all 121 installed
  package files matched the previous clean wheel byte for byte.
- The productization workflow now runs the non-browser suite with its PostgreSQL
  container and runs Chromium and a loopback Docker smoke check in the `web`
  job. An explicit staging-test DSN makes PostgreSQL setup errors fail the
  tests. Each push to `main` gets an independent run group. The standalone
  `scripts/portability.sh` check remains manual. [CI workflow](../productization/CI.md)
- A fresh install from the source-built wheel found the bundled targets and
  passed `duress init` and `duress doctor` outside the checkout. The read-only
  smoke script passed against a local server in hosted mode. The local Docker
  build reached locked dependency installation, but no image or container smoke
  result was produced. The workspace volume had 826 MiB free at the final check.
- The focused Python run passed 12 tests, including all four real PostgreSQL
  staging cases and the package-resource and core-freeze checks. A probe with an
  explicitly unreachable PostgreSQL server failed the fixture as intended.
  `actionlint`, `uv lock --check`, and `git diff --check` passed.
- A Chromium run on a busy local host passed 28 tests and timed out in two
  end-to-end assertions while waiting for verification and investigation results.
  The nine reported failures from an interrupted unit run all passed when those
  cases ran by themselves.
- The November 27 serial reruns passed all 30 Chromium tests and all 614 unit
  tests. `UV_PYTHON=3.12 scripts/check_install.sh` verified bundled resources in
  a fresh environment and returned PASS in all five fixed-reference S1 trials.
  The full non-browser invocation was interrupted, and the updated GitHub Actions
  workflow has yet to run on a GitHub runner.

## Repository review follow-up

- Bundled fix verification now counts control failures against the signature
  recorded in the Failure DNA. A run that reproduces only a different failure
  stops with INCONCLUSIVE before candidate execution.
- Managed pidfiles record the supervisor's process identity. Sweeps preserve
  live supervisors' groups and keep unresolved records when a live group's
  leader cannot be verified. If settlement requires force-killing descendants,
  the trial records forced settlement even when the leader exited normally.
- Staging replay checks the prepared schema fingerprint before delivery.
  Quiescence includes the schema in the stable observation and applies one
  deadline to the attestations, state reads, and intervals.
- The API applies its write-body limit before JSON parsing. Simultaneous
  record writers use distinct temporary files before atomic replacement.

The freeze manifest includes the refreshed implementation hashes. The
bundled DNA format and `exec@1` dispatcher remain compatible with the retained
showcase. External Failure DNA records the exact implementation digest, so
replay uses the originating build or a fresh artifact from the corrected build.

## Repository review closure

Bundled preflight now validates nested Failure DNA fields before using them. External DNA measures the reproduced signature using its matching observations. The staging quiescence reader stops at the response-byte limit. These checks change the runtime implementation fingerprint without changing the bundled digest format or dispatcher.

Bundled startup recovery checks job ownership, investigation history pages cached summaries, and wheel resources are separate from writable state. API quotas use the server-resolved peer address and expire inactive keys.
