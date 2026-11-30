# Duress

**Put your integrations under pressure. Keep the proof.**

Duress is a local-first reliability tester for developer-owned webhook integrations. It delivers events under bounded retry, concurrency, and fault conditions, then checks persisted business effects in SQLite or PostgreSQL. An HTTP acknowledgement can coexist with duplicate fulfilments, missing tickets, and invalid state transitions. Duress records the observed failure as portable **Failure DNA** for replay and fix verification.

[Public synthetic demo](https://duress.onrender.com) · [External-project guide](docs/productization/EXTERNAL_PROJECTS.md) · [CI integration](docs/productization/CI.md) · [Operations guide](docs/OPERATIONS.md)

## Quickstart

Use Python 3.12 and [uv](https://docs.astral.sh/uv/) on macOS or Linux.

```bash
git clone https://github.com/marsh15/Duress.git
cd Duress
uv sync --locked --python 3.12
uv run --locked duress serve --port 8000
```

Open **http://127.0.0.1:8000**, choose **New investigation**, and select `razorpay-vulnerable` in **Cached** mode. Open the resulting Failure DNA to replay it, verify `razorpay-fixed`, or try a bounded reduction. **Compare fixes** runs S3, S5, and S9 against the vulnerable, naive-fix, and corrected variants.

```bash
uv run --locked duress run razorpay-fixed --scenario S1 --json
uv run --locked duress investigate razorpay-vulnerable --mode cached --json
uv run --locked duress dna list --json
uv run --locked duress replay <dna_id> --json
uv run --locked duress verify-fix <dna_id> --candidate razorpay-fixed --json
uv run --locked duress report <investigation_id> --output report.html
```

The synthetic payment example first checks for an existing fulfilment and then makes an asynchronous provider call before inserting it. Concurrent deliveries can both pass that check. The corrected variant uses a transaction and uniqueness constraints. The naive fix deduplicates event IDs but can still fulfil the same order twice through different events. The example represents a synthetic integration, and makes no claim about Razorpay’s systems.

| Bundled investigation mode | How scenarios are selected |
| --- | --- |
| Cached | Validates citations and uses scenario selections from matching authored fixtures. A cache miss falls back to exhaustive execution. |
| Exhaustive | Runs the seven registered investigation scenarios without a model call. |
| Live | Requests proposals from a configured OpenAI-compatible provider and validates them before execution. The retained live-path checks used a local mock provider. |

Cached and exhaustive modes require no provider credentials. An HTTP `202` means admission. Follow the saved operation to completion and read its business verdict separately. In the CLI, a deliberately reproduced defect returns exit `1`.

## Use your own integration

The installable beta is `0.2.0b1`. Build a wheel with `uv build --wheel`, then install it into an activated Python 3.12 environment. Add the `postgresql` extra to enable PostgreSQL observation. Start Duress from the folder where you want to keep the bundled workspace, or set `DURESS_HOME` explicitly.

```bash
duress init ./owned-integration --project owned-integration
cd owned-integration
duress doctor --config duress.toml --json
duress check --config duress.toml --output result.json --junit result.xml --artifacts artifacts/
duress register --config duress.toml
```

`init` creates a runnable starter. Replace the manifest, contract, fixtures, and scenario declarations with your own. Start `duress serve` and open `/projects` to run approved local projects and inspect their evidence. The same declarations work from CI. [External-project guide](docs/productization/EXTERNAL_PROJECTS.md) · [Invariant contract](docs/productization/CONTRACT.md) · [Independent PostgreSQL ticketing example](examples/ticketing/README.md) · [Reusable GitHub Actions workflow](docs/productization/CI.md)

Managed applications run in fresh process groups on loopback with isolated test state. Explicitly authorized staging uses a declared endpoint and a PostgreSQL observer. To obtain a conclusive staging result, configure a cooperative quiescence probe and stable, bracketed reads. A remote application supplies the attestation. Proxy and custom CA settings are opt-in. Registered external scenarios execute deterministically.

`duress check` returns `0` for PASS, `1` for FAIL, `2` for INCONCLUSIVE, and `3` for configuration or operational errors. Artifact operations can return `4` for REJECTED. Parameter errors can also return `2`. See the structured result and the operation-specific rules. [Backend and CLI contract](docs/BACKEND_HANDOFF.md)

## Architecture

![Duress architecture. CLI and web entry points invoke bundled or external workflows. The dispatcher delivers events to owned targets, read-only observers supply business state to the oracle, and results feed records, Failure DNA, replay, and fix verification.](docs/architecture/duress-architecture.png)

[Editable Excalidraw scene](docs/architecture/duress-architecture.excalidraw) · [SVG export](docs/architecture/duress-architecture.svg) · [Architecture details](docs/ARCHITECTURE.md)

The CLI and FastAPI application delegate to the same bundled and external services. The runner dispatches versioned schedules. The managed supervisor drains and confirms that the target group has exited before reading state. The staging adapter uses remote attestation and PostgreSQL reads. Observers and business invariants establish PASS, FAIL, or INCONCLUSIVE. Model proposals can influence scenario selection in bundled investigations.

Failure DNA carries the scenario, fixtures, compatibility metadata, and observed failure signature. Preflight checks integrity and compatibility before delivery. Replay looks for the same failure. Fix verification first re-establishes the vulnerable control and then tests the candidate with a sample sized from the observed control rate. A reduced schedule becomes primary after independent replay. These claims are bounded to the recorded experiment. [Failure DNA reference](docs/FAILURE_DNA.md)

| Location | Responsibility |
| --- | --- |
| [`src/duress/`](src/duress/) | CLI, API, services, dispatcher, supervisor, invariants, and artifact workflows |
| [`src/duress/external/`](src/duress/external/) | Manifest-driven managed and staging adapters, SQL observers, and project records |
| [`src/duress/web/`](src/duress/web/) | Jinja templates, HTMX updates, and local browser assets |
| [`targets/`](targets/) and [`examples/`](examples/) | Bundled synthetic controls and an independent ticketing integration |
| [`tests/`](tests/), [`scripts/`](scripts/), and [`.github/workflows/`](.github/workflows/) | Unit, integration, browser, packaging, and CI checks |
| [`fixtures/llm/`](fixtures/llm/) and [`showcase/`](showcase/) | Authored proposal fixtures and historical evidence |
| [`docs/`](docs/) | API and operational handoffs, release evidence, decisions, and design records |

## Verify and package

```bash
DURESS_RECORD_MEASUREMENTS=0 uv run --locked pytest -q -m 'not slow and not browser'
uv run --locked playwright install chromium
DURESS_BROWSER_TESTS=1 uv run --locked pytest -q tests/browser
uv audit --locked
uv build
```

For the real staging observer tests, install the `postgresql` extra and provide a PostgreSQL test server. The tests create and remove throwaway databases. `scripts/check_install.sh` checks a clean installation outside the checkout. `scripts/smoke.sh http://127.0.0.1:8000` checks a running local instance. CI runs the locked audit, distribution checks, clean-wheel smoke test, PostgreSQL acceptance tests, Chromium tests, and a read-only Docker smoke check. [CI details](docs/productization/CI.md) · [November local journey](docs/release/2026-11-22-local/README.md) · [Integrated beta evidence](docs/release/2026-10-27-integrated/README.md)

## Docker and hosted mode

```bash
docker build -t duress:web .
docker run --rm -p 127.0.0.1:8000:8000 -e DURESS_HOSTED=true duress:web
```

The container listens on `$PORT` (default `8000`). Managed targets stay on loopback inside the container. Hosted mode disables external-project execution and keeps the bundled synthetic workflows available. Use one API worker. Public evidence is served from the demo workspace, which is ephemeral on Render. Export artifacts to retain them. [Render blueprint](render.yaml) · [Public deployment acceptance](docs/release/2026-10-27-public/README.md)

| Setting | Purpose |
| --- | --- |
| `DURESS_ROOT` | Override bundled profile and resource discovery. |
| `DURESS_HOME` | Override the runtime storage root. Bundled runs default to `.duress/` in the checkout or, for an installed wheel, the working directory. External project records default to `~/.local/share/duress/projects/`. |
| `DURESS_HOSTED` | Enable hosted metadata and disable external-project execution. |
| `FORWARDED_ALLOW_IPS` | Opt in to forwarded client addresses from explicitly trusted reverse proxies. |
| `DURESS_DEMO_TOKEN` | Require `X-Duress-Token` or bearer authorization on protected API writes. Cached investigations retain anonymous admission. |
| `DURESS_LLM_BASE_URL`, `DURESS_LLM_MODEL`, `DURESS_LLM_API_KEY` | Configure the optional OpenAI-compatible live provider. |
| `DURESS_LLM_CACHE` | Search an additional read-only directory before the bundled proposal fixtures. |

## Demos and project history

https://github.com/user-attachments/assets/8eb5c659-1bb2-4bcd-810b-168102aee653

https://github.com/user-attachments/assets/8afda2de-64f6-4ed1-9231-547dfeabce54

[Browser player](https://marsh15.github.io/Duress/openfire/demo.html) · [22-second MP4](docs/openfire/duress-brag-22s.mp4) · [90-second MP4](docs/openfire/duress-openfire-90s.mp4) · [Demo script and provenance](docs/openfire/demo-script.md) · [Executed evidence](docs/EVIDENCE.md)

![Saved bundled investigation showing a business-state failure in the Duress workspace](docs/openfire/screenshots/overview-dark.png)

Alan Code using Alan-served DeepSeek V4.1 Flash contributed the reference integration, execution engine, and Failure DNA foundation. Later work added external projects, the redesigned web workspace, and release checks. [Alan session and commit history](docs/openfire/alan.md) · [Alan reliability-check skill](skills/duress-reliability-check/SKILL.md) · [Implementation log](docs/IMPLEMENTATION_LOG.md) · [Decisions](docs/DECISIONS.md) · [MIT License](LICENSE)
