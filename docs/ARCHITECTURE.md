# Duress architecture

Duress is a single Python application with a Typer CLI and a FastAPI API. Jinja renders the workbench, HTMX refreshes investigation progress, and bundled JavaScript connects actions to the JSON endpoints. The CLI and API use the same execution services.

![Duress execution and evidence flow](architecture/duress-architecture.png)

[Editable Excalidraw scene](architecture/duress-architecture.excalidraw) · [SVG export](architecture/duress-architecture.svg)

## Entry points and execution paths

| Path | Inputs | Execution and verdict |
| --- | --- | --- |
| Bundled benchmark | Target profile, seed, scenario template, optional validated model proposals | `services.py` and `orchestrator.py` build bounded schedules. The target supervisor, payment-provider stub, SQLite oracle, and payment invariant pack evaluate fresh synthetic trials. |
| Managed external project | Approved local manifest, fixtures, scenarios, declarative invariant contract | `external/services.py` and `external/lifecycle.py` run declared initialization and serving commands in process groups. The target binds to loopback. A read-only observer reads SQLite or a fresh PostgreSQL trial schema. |
| Authorized staging | Approved manifest, declared staging origin, PostgreSQL connection references, optional quiescence settings | The staging adapter dispatches HTTP without launching the application. A conclusive trial requires cooperative nonce-bound attestations bracketing stable reads before and after delivery. |

The execution paths share the [`exec@1` dispatcher](../src/duress/runner.py), which handles delivery ordering, concurrency, attempt deadlines, and retries. The bundled and managed external paths share the process supervisor. Snapshot evaluation follows confirmed termination, including direct process-table confirmation after signalling. Force-killed descendants make an otherwise clean trial forced. Automatic and explicit sweeps preserve process groups owned by live supervisors. A staging replay checks its baseline schema fingerprint before sending business events.

Model-backed bundled investigations validate citation locations and select from registered scenarios. The model supplies hypotheses. Business verdicts come from independently observed state and deterministic evaluation. Cached and exhaustive investigations can run offline.

## Records and artifacts

The bundled workspace persists investigation, DNA, replay and verification operation, reduction, and differential records under `DURESS_HOME` or `.duress/`. Installed wheels keep their default workspace in the working directory. History pages use lightweight cached summaries and load full evidence only on detail pages and for recent findings. It may retain a supervisor SQLite snapshot for nonpassing trials. The workbench evidence route exposes allowlisted business tables through a read-only connection. The historical showcase is assembled from archived evidence and starts no execution when browsed.

External records default to `~/.local/share/duress/projects/<project>/`, with an alternate root available through `DURESS_HOME`. The store validates project IDs and record checksums. Observers retain normalized, allowlisted evidence. External operation results can be reported as JSON, JUnit XML, or saved HTML depending on the entry point.

Failure DNA holds the versioned reproducer and observed failure signature. Bundled and external artifacts have separate schemas and compatibility checks. Replay, fix verification, and reduction use existing execution paths after preflight. Confirmed reductions retain a link to their original evidence. Investigation, reduction, and differential APIs persist job lifecycle, while the run result carries its own business outcome.

## Deployment boundaries

The workbench uses a single API worker with an in-memory admission gate. The local `/projects` workbench uses registration and loopback access. Hosted mode disables external-project execution. Protected writes in the public synthetic demo use its configured token. The demo shares public evidence in an ephemeral workspace.

[Operations guide](OPERATIONS.md) · [Backend and API contract](BACKEND_HANDOFF.md) · [External-project guide](productization/EXTERNAL_PROJECTS.md) · [Failure DNA reference](FAILURE_DNA.md)
