# Decisions

Decisions are recorded here with the milestone that introduced them. Revision 4 of
`plan.md` is the frozen contract; this file records milestone implementations and why.

## M0 — reference integration and concurrency reproduction

### D-M0-1 — Target launcher suppresses uvicorn's post-drain signal re-raise

**Status:** implemented.

**Context.** Target contract C.1 requires SIGTERM to stop accepting, finish
in-flight requests and exit 0. uvicorn ≥0.4x gracefully shuts down but then
re-raises the captured signal, so the OS reports exit status `-15`.

**Decision.** The reference target launches through `python -m razorpay_ref.serve`,
a thin `uvicorn.Server` subclass that keeps uvicorn's drain and omits the re-raise.
The harness never treats `-15` as success.

**Consequence.** The gate asserts exit 0 as written. Duress M1 must launch targets
through the profile's `serve` command (or reproduce this wrapper) rather than
`python -m uvicorn`.

### D-M0-2 — Variants are separate ASGI packages; the profile declares both

**Status:** implemented.

`razorpay_ref.vulnerable.app:app` and `razorpay_ref.fixed.app:app` each satisfy the
`<pkg>.app:app` contract with the variant as part of the package. `init-db` takes
`--variant`, and `profile.toml` records the init and serve commands for both. This
keeps the intentional defect confined to `vulnerable/handler.py` and prevents a
runtime flag from switching behaviour inside one code path.

### D-M0-3 — SQLite transaction discipline (rule R-TX)

**Status:** implemented.

One connection per request (`isolation_level=None`, `timeout=5`, closed in
`finally`), `foreign_keys=ON`, `busy_timeout=5000`, WAL set once at `init-db`.
No `await` occurs between `BEGIN` and `COMMIT`/`ROLLBACK` in either handler. The
provider call is the only await and sits outside every transaction.

### D-M0-4 — The vulnerable defect is preserved, not simulated

**Status:** implemented.

The vulnerable handler is a genuine read-then-write across an awaited provider
call, with no UNIQUE constraint on `fulfilments`. No sleeps, hooks or test-only
branches widen the window. The rendezvous is in the provider stub, which is the
controlled dependency named by the plan.

### D-M0-5 — Fixed handler: pre-check plus database guarantees

**Status:** implemented.

`BEGIN IMMEDIATE` holds the write lock across the fulfilment pre-check, the
conditional capture UPDATE, the fulfilment INSERT and the order UPDATE. The
UNIQUE constraints on `fulfilments.order_id` and `fulfilments.payment_id` remain
the guarantee for every path, including a second worker (tested in M1).

Integrity errors are classified by `sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE"`
**and** the exact message for one of the two named constraints. Everything else
(the other UNIQUE tables, FK, CHECK, NOT NULL) rolls back and returns
`500 integrity_error`. The classifier is tested against real in-memory SQLite
errors, and the handler's 500 path is tested by raising a real CHECK error from
inside its transaction.

### D-M0-6 — M0 harness is independent of the engine

**Status:** implemented.

`tests/m0` contains no Duress engine code. Each trial allocates its own process
group, database, port, webhook secret and provider namespace. State is counted
only from a copy of `-wal`/`-shm` taken after `killpg(pgid, 0)` confirms the whole
group is gone. Readiness must return the matching `DURESS_INSTANCE`.

Valid trials require: instance-matched readiness, every attempt answered, exit 0
within 10 s, and a confirmed-gone group. Up to two replacements are allowed per
gate. Invalid trials are reported, never silently dropped.

### D-M0-7 — Provider stub is one process with per-trial namespaces

**Status:** implemented.

`tests/m0/stub.py` serves `/t/{trial}/v1/payments/{id}` from an in-process uvicorn
thread. Latency and a party-count rendezvous are per namespace; a retired
namespace answers 410 and increments `stale_calls`. This matches the plan's
isolation intent while keeping the stub small.

### D-M0-8 — Gate and measurements are separate, and evidence is generated

**Status:** implemented.

`scripts/m0_gate.sh` asserts exactly four collected gate tests (E1, E2[2/2],
E2[5/5], E3), runs the target suite and the gate suites, and only then runs E4–E6
as measurements. `scripts/m0_evidence.py` renders `docs/EVIDENCE.md` from
`docs/measurements/*.json` written by those runs. Missing measurements render as
"not run"; nothing is hand-entered.

### D-M0-9 — Explicitly out of scope

The invariant pack, oracle, DNA, scenario registry, investigator, UI, `naive_fix`
and reduction are M1–M6. M0 does not import or pre-build them.
## M1 — trusted execution, oracle and isolation

### D-M1-1 — Profiles declare the real launch command (F1)

**Status:** implemented and tested.

`profile.toml` now carries `init` and `serve` commands with `{db}`, `{seed}`,
`{host}`, `{port}` and `{workers}` placeholders. The supervisor formats and
executes that command. For the reference target it is
`python -m razorpay_ref.serve ...`, the launcher that suppresses uvicorn's
post-drain signal re-raise; no engine component invokes stock `uvicorn`.
`tests/integration/test_declared_launch.py` wraps the declared command in a
recorder and proves the supervisor ran it, exited 0, and settled cleanly.
`fixed_2w` declares two workers for E8.

### D-M1-2 — E1 asserts the linked payment (F2)

**Status:** implemented.

E1 now requires both duplicate fulfilment rows to reference `pay_A1`, the
delivery's payment, in addition to the count, party release and arrival checks.
`pay_A2` exists in the seed, so a row linked to the wrong payment can no longer
pass the gate.

### D-M1-3 — exec@1 is a document, not prose

**Status:** implemented.

`src/duress/semantics/exec_v1.json` is the versioned contract; its identity is
`exec@1#sha256(canonical spec)`. The runner implements ordered steps, a build
barrier before group release, planned attempt timeouts, retries with the same
body/event id and a regenerated signature, and a deadline that cancels and
records `cancelled_attempts` / `undispatched`. `tests/unit/test_exec_semantics.py`
has one conformance test per clause, including live stub latency and rendezvous
behaviour.

### D-M1-4 — Phased supervisor and settlement

**Status:** implemented.

P1–P6 have independent timeouts and a 65 s watchdog. A trial starts only if its
operation has the 65 s margin (the operation loop enforces this when a wall
deadline is supplied). `unconfirmed` kills leave the pidfile in place, return no
snapshot, and abort the operation; the CLI sweeps pidfiles before a run, and
`duress sweep` does it on demand. A mismatched recorded start time is never
killed, because the pid may have been reused. The supervisor refuses any host
other than `127.0.0.1`.

### D-M1-5 — Oracle precedence and the S8 control ordering

**Status:** implemented.

`evaluate_trial` follows C.6 steps 1–10. Independent violations FAIL even with
the deadline flag or a forced settlement. A deadline without an independent
violation is `trial_timeout`, never PASS. Required evidence precedes other
findings. One deliberate refinement: when S8's positive control did not execute
(`control_failed_to_execute`), the result is INCONCLUSIVE even though the
expected effect on B is also missing. That follows C.5's named S8 outcome; the
scenario FAIL would otherwise mask a control failure. `test_evaluate_trial`
covers this path and every other precedence step.

### D-M1-6 — Invariant pack is SQL plus explicit intent checks

**Status:** implemented.

Each member carries its SQL/flags, an evaluator-source hash and a canonical
definition hash. `payments-ref-v1` identity is the digest of the sorted member
identities. INV-5 joins the delivery's effect intent with the baseline and the
committed rows; every 2xx is checked, so a duplicate acknowledgement of a
first capture cannot pass. MP-1, MP-2 and MP-3 are fixture-tested at the
database level, and the matrix exercises them end to end.

### D-M1-7 — Stale calls are attributed to the trial window

**Status:** implemented.

The stub keeps per-namespace counters plus a global stale counter. Each trial
records the global value at construction and reports the delta at the end, so a
call to a retired namespace during the trial is `harness:isolation` even though
the namespace it touches belongs to an earlier trial.

### D-M1-8 — Fixture modes are controls, not targets

**Status:** implemented.

`targets/fixture_modes` implements the eight modes from C.1 using the vulnerable
schema. `hang_on_shutdown` ignores SIGTERM until SIGKILL, `dup_then_hang`
commits two fulfilments first, and `spawn_orphan` starts a child in the trial's
process group that writes only after its parent dies. These modes exist to prove
the oracle can see behaviour, not as examples of integrations.

### D-M1-9 — Not in M1

**Status:** deferred by plan.

S5/S6/S9 templates, Failure DNA, preflight, replay, verify-fix, reduction, the
investigator and the web UI are M2–M5. `EXHAUSTIVE_SET` is intentionally empty
until M2 adds the registry entries. The M1 lets the DL-3 test build an S6-shaped
schedule directly; it is not a registry template yet.

## M1 recovery — process termination is read from the process table

### D-M1-10 — `EPERM` from `killpg` is never evidence of termination

**Status:** implemented and tested.

**Context.** The first M1 verification run failed `test_wal_copy_after_sigkill_is_readable`
with `PermissionError` from `killpg`. The immediate fix was to treat `EPERM` as
"already exited", in both `TrialSupervisor._signal_group` and `group_exists`.
A direct probe of this host showed that assumption is wrong in the dangerous
direction: macOS returns `EPERM` from `killpg(pgid, 0)` while members are
zombies, and `killpg(pgid, SIGKILL)` has been observed to return `EPERM` even
though the signal landed. A zombie-only group is not reachable by a signal
probe, but a group with a live member can also report `EPERM` in the middle of
teardown.

**Decision.** Liveness is never inferred from a signal's return code.
`store.group_exists` reads the process table: `/proc` on Linux, `ps -o
pid=,pgid=,stat=` on macOS. A member counts as alive only when its state is not
`Z`; a zombie cannot run user code or write. `EPERM`/`ESRCH` from `killpg` are
only failed signal attempts. `force_kill_members` escalates to a direct
`os.kill(pid, SIGKILL)` for live members, which closes the case where a group
signal is refused while the target is alive; it refuses to signal Duress's own
process group. `_confirm_group_gone` waits, escalates, then waits again, and a
group that survives both stays `unconfirmed` — state is not read and the trial
does not become a verdict.

**Consequence.** The pidfile sweep no longer deletes a record on `EPERM`; a group
that survives escalation is reported as `unresolved` and its pidfile is kept so
the next sweep retries. `tests/unit/test_group_liveness.py` pins every case:
a refused signal over a live group, a zombie-only group, per-pid escalation,
own-group refusal, and a sweep that must not claim an undead group was killed.

### D-M1-11 — A flaky exec@1 retry test is fixed at its cause, not its margin

**Status:** implemented.

**Context.** `test_c4_retry_reuses_body_and_event_id_and_regenerates_signature`
failed once in a full verification run with `["timeout", "timeout"]`, then
passed repeatedly with the same parameters (10/10 on a quiet host). The test
designed its own sub-100 ms round-trip budget: a 100 ms planned attempt timeout
for a retry whose second attempt needed some of that budget for the socket
round trip. The subject of the test is retry semantics — same body, same event
id, fresh signature, backoff — not a scheduler-latency bound.

**Decision.** The first handler now sleeps 2 s against a 1000 ms planned
timeout, so the first attempt times out by design and the second attempt has a
1 s budget for an immediate response. No assertion was removed or weakened:
outcomes, backoff ordering, body equality and both signatures are still
checked. The timing-only margins in C2/C3 were widened for the same reason and
are documented in the test comments.

**Consequence.** The retry path is exercised with roughly an order of magnitude
more headroom, and a failure now means a real regression rather than a loaded
host. The historical interrupted measurement is superseded in EVIDENCE.md.

## M2 — Failure DNA, replay, verify-fix and the API

### D-M2-1 — The registry has scenario *specs*, not just template names

**Status:** implemented.

`EXHAUSTIVE_SET` must contain S3 twice (rendezvous and 200 ms latency) while
`TEMPLATES` contains each template once. `ScenarioSpec(template_id, params)`
carries both, and `scenario_id_for` produces a stable human-legible id
(`S3[copies=3,fault=rendezvous,latency_ms=200]`). The exhaustive fallback in M3
therefore iterates the same registry objects the investigator selects from, not
a parallel list.

### D-M2-2 — The DNA hashes the loaded mapping, not a re-serialised model

**Status:** implemented.

`DnaDocument.reproducer` is `dict[str, Any]`. If it were a typed model, checking
the digest after a Pydantic round trip would hash a normalised shape and could
either accept a mutation or reject an untouched artifact. Preflight therefore
parses the payload, checks `canonical_sha256(payload["reproducer"])` against the
stored digest, and only then validates the schedule and expectation into models
for execution.

**Consequence.** A mutation to any embedded field without recomputing the outer
digest is `tampered:digest`. `tampered:expectation` and
`tampered:invariant_pack` are the honest outcomes when the outer digest is
recomputed but an inner definition hash is stale, which is how the acceptance
tests reach those branches.

### D-M2-3 — The fixture control target declares the reference contract

**Status:** implemented.

The verify-fix truth table includes `reject_all` and `crash_on_boot`, which are
fixture modes. Preflight step 6 compares the artifact's `target_contract.profile`
with the runtime profile, so the fixture target would otherwise be rejected as
`incompatible:target_contract` before producing the intended outcome. The
fixture target implements the same schema and webhook contract as the reference
integration, so its profile id is `razorpay-ref`; its *target ids* stay
`fixture-*`, and README continues to say it is a control, not an integration.

### D-M2-4 — Candidate sizing uses the observed control rate

**Status:** implemented.

`n_c = max(20, ceil(ln 0.01 / ln(1 - p_a)))` with `p_a = min(p_hat, 0.99)`. The
direction matters and is easy to misread: a *high* observed control failure rate
makes a candidate failure easy to rule out (2 trials at p_a = 0.9), while a rare
failure needs many trials. If the formula needs more than 44 candidate trials,
the operation is INCONCLUSIVE `reproduction_too_unreliable` rather than a weak
VERIFIED. `tests/unit/test_verify_decisions.py` pins p_a = 0.1 -> 44 and
p_a = 0.09 -> too unreliable.

The candidate run stops at the first same-signature failure. A FAIL outcome
therefore takes precedence over an incomplete run, and verification does not
spend the remaining budget after the answer is known.

### D-M2-5 — Secret resolution for managed replay

**Status:** implemented, with one explicit interpretation.

The DNA stores `secret_ref` and never a secret. A managed trial lets Duress
provision the webhook secret: the supervisor generates one, injects it into the
target environment and signs with it. Absence of the environment variable is
therefore not an error in normal operation. Preflight accepts `env:NAME` and
returns no fixed value, meaning "provision at trial time"; an unknown scheme
always fails with `secret_unresolved`, and a caller that requires the environment
value (`secret_required=True`) also fails when it is unset. Both branches are
tested. A replay under a completely different environment secret still
reproduces, which is the property that matters: signatures are regenerated, not
stored.

### D-M2-6 — API admission is explicit, not incidental

**Status:** implemented.

Write routes require a token when `DURESS_DEMO_TOKEN` is set; without one the
service is a local development server and allows the caller. Admission is
ordered: token (401), rate limit (429), single-operation gate (409), then target
and artifact lookup (404). Unknown target ids and unknown DNA ids are refused;
there is no path or command parameter anywhere in the API. Request bodies are
capped at 1 MB. A refused admission is checked before the gate is acquired.

### D-M2-7 — The container's only public bind is the web service

**Status:** implemented.

The Dockerfile's default command is `duress serve --host 0.0.0.0 --port $PORT`.
The trial supervisor still refuses any managed target host other than
`127.0.0.1` (M1 test), and preflight's `init-db` runs with `127.0.0.1`. The
container smoke test observes the public API answering on `0.0.0.0` while the
trial targets remain loopback-only.

## M3 — bounded investigations and evidence-based hypotheses

### D-M3-1 — Model text selects experiments; execution resolves predictions

**Status:** implemented.

The investigator builds an allowlisted, bounded source bundle, validates exact
file/line citations, checks check/await/write structure with AST inspection, and
links predictions to a closed scenario registry. Normalized built scenario IDs
connect model picks, selected experiments and results. S1/S2 are controls;
selection is capped at seven. Only a FAIL trial with the predicted check, kind
and role confirms a hypothesis. A different observed failure stays distinct.
Every linked experiment must have passed to refute a prediction; a missing or
inconclusive experiment cannot establish refutation. Finding attribution checks
the predicted check, kind and role too: confirmation elsewhere does not link a
hypothesis to a different failure from another selected experiment. Rejected hypotheses remain
visible. The fixed target may refute a usable hypothesis whose structure check
already reported a transactional recheck.

### D-M3-2 — Explicit authored cache provenance and bounded HTTP inference

**Status:** client and fixture paths verified; genuine hosted inference unverified.

The live client sends OpenAI-compatible JSON-mode requests. It permits one
output repair, with shared call/input-token budgets and a total request timeout
capped at 60 seconds. Both estimated and reported input usage are charged;
over-budget responses are refused before recording. Errors redact the key
before truncation. Cached mode reads model/prompt-addressed fixtures and never
contacts the provider. Authored fixtures use `duress-authored-fixture` and
`authored_fixture` provenance so they cannot be reported as observed model
output. Missing/invalid/unusable model responses fall back to the seven real
registry scenarios. HTTP fixtures exercise the protocol without credentials.
The five-run hosted live-versus-exhaustive experiment remains pending.

### D-M3-3 — No-provider-network checks must permit the managed target network

**Status:** diagnosed and corrected.

The interrupted E2E fixture patched `httpx.AsyncClient` globally. Readiness and
webhook execution use that same client, so all trials became INCONCLUSIVE with
`harness_error:AssertionError`. This caused both reported failures and let the
fixed-target test pass without executing a valid trial. The fixture now blocks
model inference and non-loopback HTTP while allowing the managed synthetic
target traffic. Outcome assertions are retained; the fixed target must PASS.
No verdict, oracle, aggregation or process-liveness rule was weakened.

### D-M3-4 — Characterization failures still consume trials

**Status:** implemented and regression-tested.

A failed characterization now carries its executed ScenarioResult on DnaError,
so the investigation accounts for its trials and exhausted budget even when no
DNA is produced. A characterization that reproduces a different signature is
not attached as the original finding's DNA. This metadata does not change
preflight's digest calculation, the reproducer identity or M2 replay behavior.

### D-M3-5 — Persisted records are shared across API and CLI

**Status:** implemented; frontend merge requires route reconciliation.

Investigations persist atomic progress records and expose queued/running/
completed/failed separately from PASS/FAIL/INCONCLUSIVE. `api_backend.py`
registers the M3/M4 routes once inside the existing application, sharing its
workspace, rate limiter and operation gate. M2 replay and verify-fix endpoints
retain their contracts. The upstream web checkout also defines read-only investigation record routes.
For this merge, `api_backend.install_backend_routes()` owns the investigation
list/start/detail, hypothesis/findings, reduction and differential APIs. Keep the
upstream web pages and templates plus `GET /api/operations/{operation_id}`; do not
register the upstream `GET /api/investigations` or
`GET /api/investigations/{investigation_id}` handlers alongside the backend
handlers. The web pages use those backend-owned investigation reads; saved-result
pages retain the upstream `GET /api/operations/{operation_id}` lookup.
`BACKEND_HANDOFF.md` records the route reconciliation details. This decision
records route ownership; the in-progress API integration is not claimed as
complete here.

## M4 — bounded reduction and differential evidence

### D-M4-1 — Reduction preserves the experiment, not just its failure label

**Status:** implemented and tested against fake executors and managed targets.

Reduction removes one delivery and drops newly empty steps. It preserves the
exact surviving step order/concurrency, retained deliveries/intents, business
roles, faults, retry policy, fixtures, seed, expectation, invariant pack and
execution semantics. Required-evidence/pass-condition deliveries are pinned.
Party-released DNA cannot lose matching arrivals below the original party count.
The runtime predicate requires three valid same-signature failures with the
original release; incomplete or contradictory trial summaries remain unknown.
Non-finite p0 and inconsistent original release metadata cannot qualify.

Reverse-order greedy search is bounded to ten admissible candidates, restarting
after acceptance. Claims describe only admissible single-delivery removal under
this predicate. With no accepted deletion and incomplete evidence, the honest
claim is "not reduced; 1-minimality not established". Global minimality is never
claimed. Investigation-triggered reduction shares the investigation deadline;
its search, independent revalidation and required black-box characterization all
use the same runner start-margin rule. Trial accounting includes all stages.

### D-M4-2 — Failed revalidation retains the original primary artifact

**Status:** implemented.

A reduced schedule gets a new reproducer digest and must pass unchanged
preflight. Replay revalidation requires at least ten valid trials, p >= 0.9 for
the original signature and the original uniform release. A failed check yields
INCONCLUSIVE and keeps the original primary; the proposed artifact may remain
for inspection. Accepted reduced DNA embeds the full experiment and is tested
with artifact-only independent replay. Neither the preflight digest calculation
nor the process-table group-liveness rules changed.

### D-M4-3 — Event identity is intentionally insufficient business deduplication

**Status:** implemented in the synthetic naive_fix target.

`naive_fix` adds an event-ID table in front of the unchanged vulnerable handler.
It passes same-event S3 deliveries and sequential S9, but distinct S5 event IDs
for the same payment retain the actual check/await/write race. Differential
cells report observed verdicts beside expectations; inconclusive cells are not
agreement and use CLI exit code 2. Verify-fix against S5 DNA must reject this
candidate as NOT_VERIFIED, still_reproduces.

### D-M4-4 — Accepted API work must leave a pollable terminal record

**Status:** implemented and contract-tested.

Reduction starts queued, advances to running, and records completed or failed.
Unexpected failures before a service writes its own record are recorded by the
API wrapper for investigations and differentials too. Differential picks are
validated against the same closed parameter library before admission; explicit
empty lists are refused instead of silently running defaults. Busy refusals no
longer consume the start quota: admission checks rate eligibility, acquires the
shared gate, then charges the accepted operation without an intervening await.
This retains 401/429/409 behavior and prevents an unrelated busy request from
exhausting a caller's quota.


### D-M4-5 — Final review closed affected-role and lifecycle gaps

**Status:** implemented and regression-tested.

Concurrent-group admissibility counts deliveries per affected signature role;
unrelated deliveries cannot preserve that role's race, and unrelated groups do
not pin otherwise removable deliveries. Two negative regressions cover both
directions. Fault-free characterization is now part of the public reduction
path by default, including investigations; the API refuses an explicit opt-out.
Its observed rate is stored on the original's unhashed characterization metadata
and on the reduction summary. Investigations reserve all 62 possible trials
(40 candidate + 11 replay + 11 fault-free), preserving the 130-trial cap.

The backend composes the app lifespan: shutdown cancels owned tasks and awaits
cleanup, recording CancelledError before re-raising it. Cancellation before the
runner starts also releases admission and closes the unstarted coroutine. On
startup, stale queued/running records become failed with interrupted_by_restart.
Completed records stay unchanged. Lifecycle tests cover all three operation
types and startup reconciliation. Durable resumption is outside these milestones.

## Web application release (M6 snapshot at upstream commit 4743a5e)

The following decisions describe the frontend release snapshot before the M3/M4 backend branch was integrated. Statements that investigation creation or reduction were pending are historical release-scope statements; the backend decisions above document their later implementation and acceptance.


### D-WEB-1 — Presentation uses the existing execution boundary

The web application renders evidence and calls the existing replay and verification API. It adds read-only record endpoints and stores returned operation results for permalinks. It does not introduce another execution path. Autonomous investigation creation and reduction remain unavailable, with explicit pending states, because those backends are not part of this release.

### D-WEB-2 — A showcase retains the granularity of its source evidence

The M2 DNA and measurement output contain a characterization aggregate and representative observations, not a complete saved investigation stream. The showcase therefore displays those aggregates, delivery observations and a labelled historical comparison. It supplies no invented trial rows, hypothesis citations or model findings. The packaging script validates the artifact identity and checks that the retained verification output supports the comparison counts.

### D-WEB-3 — Local assets and autoescaped records

Jinja and vendored HTMX fit the frozen architecture. A small JavaScript file submits JSON to the existing API and creates text nodes for returned values. Fonts use the system stack. CSS, JavaScript and HTMX are local, so browsing recorded evidence has no external asset dependency. Jinja autoescaping and its JSON encoder protect presentation of record strings. Browser testing found insufficient muted-text contrast; the palette was corrected and is checked with vendored, test-only axe-core.

### D-WEB-4 — Saved results are observations, not another verdict model

An operation record retains the exact response from the existing service together with a timestamp, operation kind and target context. Result pages display that payload without recalculating PASS, FAIL or VERIFIED. These records share the runtime filesystem and its ephemeral-hosting limitation. Exported DNA remains the portable reproducer; an operation permalink is local to its workspace.

### D-WEB-5 — UI labels never become portable artifact fields

Final inspection caught a showcase label being attached to the DNA mapping used by the page. Although downloads remained unchanged, copying the displayed JSON could include an unsupported extra field. The label now lives exclusively in the view context. A regression compares embedded JSON with the actual download and validates the document schema. The reproducer and existing preflight logic were not changed.

## Final integrated product delivery

### D-RELEASE-1 — Forms use the existing asynchronous admission contract

Investigation, reduction, and differential creation call their backend-owned routes. A 202 is admission only. Persisted records are the progress source; lifecycle completion does not override FAIL or INCONCLUSIVE. There is still one engine, one in-process operation gate, and one API worker. Visible polling errors distinguish an unavailable record from an unresolved experiment.

### D-RELEASE-2 — Retain schedules rather than reconstructing history

Investigation persistence now includes the actual built schedule and control level for each exact parameterized scenario ID. This is additive presentation evidence, not a change to execution semantics. Older records say their schedule was not retained. Authored fixtures remain labelled, and unexecuted/rejected hypotheses never become confirmed findings through presentation.

### D-RELEASE-3 — Expose only settled business snapshots

The UI reads the supervisor's copied SQLite snapshot in read-only mode and renders only orders, payments, and fulfilments. It refuses symlinks and missing/corrupt snapshots and computes no new verdict. Passing-trial evidence is normally removed. This preserves the execution boundary while making the committed effects inspectable.

### D-RELEASE-4 — Consistent record reads and honest reduction claims

Reduction and differential records now share the constrained, object-only, symlink-refusing JSON reader. Malformed records return unavailable rather than a response-validation crash. Reduction pages distinguish candidate search claims, replay revalidation, and the retained primary artifact. NOT_REDUCED does not imply that revalidation failed: there may have been no admissible candidate to test.

### D-RELEASE-5 — Container shutdown reaches the application

The Docker shell command uses `exec` to pass stop signals directly to the single API process. Its lifespan cancels and drains owned operations through the existing cleanup path. Registered targets remain bound to loopback. No replacement queue, frontend framework, or arbitrary execution interface was introduced.

### D-RELEASE-6 — Test accessibility with populated records

The initial static-page axe checks missed low-contrast hypothesis markers, an analysis status band whose generic content class overrode its dark background, and keyboard-inaccessible scrolling tables. Actual completed records also exposed a long parameterized scenario ID overflowing the mobile viewport. The final changes retain dark status backgrounds, darken the numerical markers, wrap technical prose without changing its value, and make table/JSON scrolling keyboard-focusable. The real browser journey now checks populated investigation, snapshot, reduction, and differential pages with axe and narrow viewports. This is a presentation correction; experiment and artifact contents are unchanged.

### D-RELEASE-7 — Bundled targets receive an allowlisted environment

Bundled targets used to inherit the whole server environment through `os.environ.copy()` in `target.py`. On a hosted instance that passed `DURESS_DEMO_TOKEN` and any provider key to synthetic target processes that never need them. `_base_env` now copies only locale, path, home and temporary-directory variables, then adds the values each launch sets explicitly (`PYTHONPATH`, `PATH`, `PYTHONUNBUFFERED`, database path, provider stub URL, webhook secret, instance ID). External targets already used an allowlist. `target.py` is part of the trust core: the change alters which variables a target can read. It does not alter scheduling, termination, observation or any verdict rule. The hash was re-pinned in `core-freeze.json`, and `tests/unit/test_profiles.py` checks that server credentials are not passed through. The same change set runs the container image as an unprivileged user.

### D-RELEASE-8 — Audit fixes to verdict-adjacent code (December 2026)

A code audit found defects in files pinned by `core-freeze.json`. Each fix has a regression test in `tests/unit/test_audit_regressions.py`, `test_invariants.py` or `test_reduce.py`, and the changed hashes were re-pinned.

- `preflight.py` (trust core): `build_document` records `release_condition: "mixed"` when characterization trials released both by party count and by timeout, but preflight accepted only `parties`, `timeout` and `none`, so Duress rejected replay and verify-fix of its own artifact as `invalid:schedule`. Replay re-runs the recorded schedule and never reads this label, so preflight now accepts `mixed`. Reduction still skips such artifacts as `mixed_release`.
- `dna.py`: p0 was the rate of all failures, while verify-fix compares its control run against p0 using only the recorded signature. Failures with other signatures inflated p0 and could mark a healthy control `control_degraded`. p0 is now the recorded signature's failure rate, and `characterization.signature_fail` stores the count (reduced DNA records it too). The CLI and investigation events report the same count. Earlier artifacts keep their stored values.
- `orchestrator.py`: scenarios skipped by the trial cap were left out of the overall verdict, so a capped run could report PASS. Any skipped scenario now makes a non-failing result INCONCLUSIVE; FAIL still takes precedence. The default cap never skips, so this affects only reduced caps.
- `models.py`: a target row with a NULL reference made the invariant pack raise a validation error instead of reporting `missing_reference`. NULL identifiers are now recorded as `"<null>"`. No verdict rule changed.
- `api.py`, `api_backend.py`: a non-ASCII token header made `hmac.compare_digest` raise (HTTP 500). Tokens are now compared as bytes and such requests receive 401.
- `external/web.py`: hosted mode now refuses external execution before checking that the request is local, so a hosted client sees `external_execution_disabled`. Doctor runs its blocking probes in a thread that cannot be cancelled, so after a timeout or a cancellation the execution gate stays held until that thread exits.
- `external/services.py`: scenario and trial-cap validation now happens before the investigation record is saved, so a rejected request no longer leaves a `running` record.
- `web/__init__.py`: the Jinja environment is cached, so templates are no longer recompiled on every request.

### D-RELEASE-9 — Hosted token fails closed; baseline security headers (December 2026)

A security review of the HTTP surface found two gaps in `api.py` and `api_backend.py`, both hash-pinned. Each has a regression test in `tests/unit/test_security_hardening.py`, and both hashes were re-pinned.

- With `DURESS_HOSTED=true` and no `DURESS_DEMO_TOKEN`, the token check returned early, so replay, verify-fix, DNA payload replay, reduce, differential and live or exhaustive investigations were open to anonymous callers. `render.yaml` generates a token, so the published deployment was not affected, but a misconfigured instance failed open. A hosted instance without a token now refuses protected routes with `503 token_not_configured`, and live and exhaustive investigations with `401 token_required`. Anonymous cached investigations are unchanged, and `/api/health` reports `token_required: true`. Local instances without a token keep open access.
- Responses carried no browser security headers. Every response, including 404 and 413, now sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin` and a Content-Security-Policy of `frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'self'`. The policy does not restrict scripts or styles, because the reports and htmx use inline code. `same-origin` is used instead of `no-referrer` because `no-referrer` makes browsers send `Origin: null` on same-origin POSTs, which the external workbench's origin check would reject.

No verdict, scheduling or evidence rule changed.

### D-RELEASE-10 — Local instances refuse non-loopback Host headers (December 2026)

A local instance relied on the browser's same-origin policy to keep other web pages away from its unauthenticated routes. DNS rebinding defeats that: a page on an attacker's domain re-resolves that domain to `127.0.0.1`, becomes same-origin with the API, and can then read DNA and investigation records and start cached runs. A token does not help, because read routes and cached investigations are anonymous by design. The external workbench already checked `Host`; the rest of the app did not.

`LocalHostOnly` in `api.py` now wraps the whole app when `DURESS_HOSTED` is off. A request whose `Host` is not `localhost` or a loopback IP gets `400 host_not_allowed`, and a websocket is closed with code 1008. Rebinding cannot forge `Host`, because the browser sets it from the attacker's hostname. Operators who serve a local instance on a LAN name or address list those hostnames in `DURESS_ALLOWED_HOSTS` (comma-separated, no ports). Hosted instances are public by design and are not restricted.

The Host parsing helpers moved from `external/web.py` to `hosts.py` so both checks use the same parser; the workbench's behaviour is unchanged. `api.py` and `external/web.py` were re-pinned and `hosts.py` was added to `core-freeze.json`. None of these are verdict files. The test suite's `TestClient` now defaults to `http://localhost` (`tests/conftest.py`), because Starlette's default `testserver` host is refused. Regression tests are in `tests/unit/test_security_hardening.py`.

No verdict, scheduling or evidence rule changed.

### D-RELEASE-11 — Stability audit of execution, shutdown and shared state (December 2026)

An audit reproduced the defects below before changing any code. `tests/unit/test_stability_regressions.py` covers the fixes below unless noted. An independent review of the first version found further cancellation, redaction and logging gaps; the fixes and their tests are included.

Trust-core files (`preflight.py`, `replay.py`, `runner.py`, `target.py`), re-pinned in `core-freeze.json`:

- Loopback requests to bundled targets and to the provider stub honoured `HTTP_PROXY`. With a proxy set and no `NO_PROXY`, the stub never became ready and the command crashed. These clients now ignore the environment, as the external path already did.
- A cancelled trial left its work directory in `<home>/tmp` and, when settlement was interrupted too, its pidfile. The supervisor now waits for settlement to finish even if it is cancelled again, removes both once every process group of the trial is gone, and closes the target log on every path.
- Preflight ran `init-db` with a blocking call on the event loop. It now runs in a thread. Cancelling the operation waits for that thread, so the next operation is not admitted while the work continues.
- `runner.resolved_policy`, `runner.json_body` and the `public_key` argument of `replay_document` had no callers and were removed.

Other files:

- `verify.py`: a `NOT_VERIFIED` or `INCONCLUSIVE` result still carried the sentence saying the failure "was not observed" in the candidate. Only `VERIFIED` results carry the statement now. The outcomes themselves were correct and are unchanged.
- `provider_stub.py`: starting the stub inside `duress serve` reconfigured uvicorn's process-wide loggers, so the server stopped logging requests after its first operation. The stub's own request lines stay out of the server's log.
- `cli.py`: `duress serve` waited without limit for a running replay or verify-fix, longer than the ten seconds `docker stop` allows before it kills the process. It now cancels them after three seconds and settles the target. An unhandled crash exited with Python's default code 1, which means FAIL; it now exits 3. `dna build` with invalid parameters exits 3 instead of 2.
- `services.py`: an interrupted differential stayed `running` until the next server start; it is now recorded as `failed`. The pidfile sweep runs in a thread, with the same rule.
- `store.py`: on macOS, process identity depended on the `TZ` and locale of the reader, so a live owner could look like a dead one. `ps` now runs with a fixed locale and UTC. A record written by an earlier version on macOS no longer matches its process, so stop running instances before upgrading. Failure DNA files are flushed to disk before they replace the old file; no test simulates a power loss.
- `external/storage.py`: credential detection matched the `auth` in `author_id` and `authorized_at` and refused contracts with such columns. Words where `auth` starts `author…` are now exempt, apart from `authorization` and `authorisation`. Every other match is unchanged.
- `web/__init__.py`: page handlers run in the threadpool instead of on the event loop that times trials.

State with more than one definition now has one: hosted mode (`hosts.hosted_mode`), token acceptance (`Settings.accepts_token`), record ids and active lifecycle states (`records.RECORD_ID`, `records.ACTIVE_STATUSES`), and the DNA index row (`store.dna_summary`). `DURESS_HOSTED` also accepts `on`.

No verdict, scheduling or evidence rule changed. External DNA records the package's source hash, so external artifacts created before this change must be recreated, as after any source change.

### D-RELEASE-12 — Full-project audit: verdict inputs, staging, reduction claims (December 2026)

A whole-project audit reproduced every defect below before changing code. The regressions are in `tests/unit/test_external_audit.py`, `tests/unit/test_core_audit.py`, `tests/integration/test_external_audit.py`, `tests/browser/test_audit_regressions.py`, `tests/unit/test_reduce.py` and the web unit tests; most were also run against the previous source to confirm that they fail there. Two independent reviews of the finished change found further gaps in signals, pipes, staging and output; those fixes are included.

Wrong or missing verdicts for external projects:

- `external/contract.py`: values were compared by storage type. SQLite stores a BOOLEAN as 1, and a TEXT reference can name an INTEGER identity, so `count_at_most` could count nothing and a `paid = true` selector could match nothing. Both reported PASS for a broken application. Selectors, transitions, scopes and references now use one equality, described in `CONTRACT.md`. Text is still compared exactly. This corrects the evaluator to the documented rules, so the contract format version is unchanged; external DNA records the package's source hash and must be recreated, as after any source change.
- `external/manifest.py`: a scenario could declare effects, transitions, scopes or acknowledgements that no invariant reads, and `require_overlap` without a concurrent step. Both looked like checks and never failed. They are now configuration errors. So are `invalid_signature` on unsigned deliveries and an `ack_delivery_id` with nothing to bind.
- `external/services.py`: a staging investigation ran five trials against remote state that Duress cannot reset, so a correct idempotent application failed from the second trial on. Staging now runs one trial per scenario, sends nothing when the baseline is unreadable, and refuses `verify-fix` and `reduce`, which compare repeated trials.
- `external/services.py`, `external/artifacts.py`: a FAIL became exit 3 when its Failure DNA could not be exported. The verdict now stands and `dna_error` says why. Names that evidence redaction would erase are refused before a run.
- `external/artifacts.py`: `reduce` on an application that never started reported NOT_REDUCED. It is INCONCLUSIVE when no candidate produced a verdict.

Trust-core files (`runner.py`, `target.py`), re-pinned in `core-freeze.json`:

- The attempt timeout applied to each network read, so a reply that trickled in never timed out and was never retried. Clause C3 of `exec_v1.json` specifies a total timeout, and the runner now enforces one.
- A JSON reply whose `status` or `scope` is not a string made the trial a harness error. Such fields are now ignored as evidence; the status code and the persisted state decide.
- A failed snapshot copy (for example a full disk) aborted the whole operation. It is now one INCONCLUSIVE trial.

Bundled engine:

- `reduce.py`, `services.py`: when every removal passed, the result claimed 1-minimality without checking that the original schedule still failed on that target, and it replaced an accepted reduction. The original now runs once more under the same policy. The result is INCONCLUSIVE when the failure is absent, and minimality is claimed only when the original satisfies the policy. The pointer in the original artifact changes only for its own target and never from REDUCED to a weaker outcome.
- `llm.py`, `investigator.py`: some provider and configuration failures (unusable key characters, an invalid URL, a lone surrogate, deeply nested JSON) ended the investigation instead of falling back to exhaustive execution. A key that cannot be an HTTP header is refused before any request.
- `dna.py`, `orchestrator.py`: release conditions count only trials with a verdict, and findings count only the signature they name.
- `operations.py`: the work directory is kept when copying its evidence fails.

Operation and interface: `SIGTERM` and `SIGHUP` now cancel a CLI run like Ctrl-C, because their default action orphaned the application and left its schema. The server treats a closed terminal like `SIGTERM`. Text and JUnit output explain the first trial that decided a verdict. Report files are written before terminal output, and a reader that closes the pipe early no longer turns the exit code into 1 (FAIL). `duress replay` accepts a downloaded bundled artifact. The external project page no longer fails while an operation has no result, live progress keeps what the reader opened, Back restores usable forms, and reports embed all their fonts and print in dark ink.

Considered and not changed:

- INV-6 does not report a payment that a target re-points into an order it was allowed to change. The pack's digest is part of every published DNA, so changing the rule would invalidate them; no bundled target does this. It belongs in a future pack version.
- Three or more stop signals in quick succession can still interrupt cleanup and leave a work directory. The application is stopped in every case; the guide says to send the signal once.
- An application ended by SIGTERM instead of exiting 0 stays INCONCLUSIVE, as target contract C.1 requires. The external guide now says so and shows how to start uvicorn.
- API quotas are charged before an artifact is looked up. This order is tested and keeps unknown ids from being free to probe.

### D-RELEASE-13 — Overlapping trials (December 2026)

A trial takes about a second, and the deliveries account for under a tenth of it; the rest is process start and drain. Trials already have their own process group, port, database, secret and provider namespace, so `operations.py` now keeps up to four in flight for bundled targets.

- Results are read in start order and only trials a serial loop would also need are started, so the trials, their order and their count do not change. `verify-fix` still stops at the first matching failure; the trials behind it are cancelled and clean up before the operation returns.
- After an unconfirmed kill no further trial starts, and the ones in flight are cancelled before the sweep. A serial run would not have started those.
- Trials now share the machine's cores while they run. Rendezvous scenarios are unaffected because the provider controls the interleaving. Black-box rates describe the machine and its load, as before; set `DURESS_TRIAL_CONCURRENCY=1` to measure them on an otherwise idle machine.
- Hosted instances, external projects and staging targets stay serial by default.
- No trust-core file changed. External DNA records the package's source hash and must be recreated, as after any source change.
