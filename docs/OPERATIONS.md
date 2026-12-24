# Running and releasing the web application

## Local

From a checkout with Python 3.12+, run `uv sync --locked`, then `uv run --locked duress serve --host 127.0.0.1 --port 8000`. The default bind is loopback. `GET /api/health` reports version, hosted mode, token requirement and whether the operation gate is busy. Stop with Ctrl-C. `duress sweep` preserves live supervisors' groups, reaps identifiable abandoned groups, and exits 3 if a live group remains unresolved.

The public web pages are `/`, `/targets`, `/investigations`, `/investigations/{id}`, `/dna`, `/dna/{id}`, `/operations/{id}`, `/reductions/{id}`, `/differential`, `/differential/{id}`, and retained `/evidence/{trial_id}` snapshots. The workspace also serves `/guide`, `/design-system`, the local-only `/projects` workbench (`/api/projects/...` for its API) and `/dna/{id}/download`. API documentation is at `/docs`.

## Container

Build with `docker build -t duress:web .`. Start with `docker run --rm -p 127.0.0.1:8000:8000 -e PORT=8000 duress:web`. Keep the loopback address: this example has no token, and a plain `-p 8000:8000` would let anyone on the network start operations. To publish it, set `DURESS_HOSTED=true` and `DURESS_DEMO_TOKEN`. The container command expands `$PORT` and binds the public service to `0.0.0.0`; trial processes still use the existing loopback-only manager. The image runs as the unprivileged `duress` user (UID 10001). The application tree is read-only to it, and runtime data goes to `/tmp/duress`.

Run `scripts/smoke.sh http://127.0.0.1:8000` for read-only API and page checks. Add `--dna showcase/dna/e8007dd56adae8ae.json` to exercise the existing portable replay and verification endpoints with the bundled artifact. Verification requires the artifact's ID to be present in the server's workspace. Those operations consume the existing operation quota. If the server has a token configured, pass it through the `DURESS_DEMO_TOKEN` environment variable. Enter the same token in the web action panel when using the browser.

## Browser verification

Run `uv run playwright install chromium` once, then `DURESS_BROWSER_TESTS=1 uv run pytest -q tests/browser`. Tests start a local application against a temporary runtime home. The GitHub Actions `web` job enables the browser suite and checks the Docker image over loopback. Local browser tests remain opt-in. axe-core 4.10.3 is vendored under `tests/browser/vendor/` with its license, solely for test-time checks. HTMX is vendored separately with its license under the web static assets.

## Evidence and release checks

`uv run python scripts/measure.py --run fast` executes a test suite and preserves raw JUnit in ignored runtime storage. With `DURESS_RECORD_MEASUREMENTS=1`, it additionally writes a uniquely named JSON/JUnit record under `docs/measurements/`. `--render` renders retained evidence and runs no tests. Use a temporary output file when reviewing generated Markdown.

Before a GitHub checkpoint, inspect `git diff --check`, execute focused page/API/browser checks, and review any execution-layer diff explicitly. The productization workflow covers the non-browser regression suite, PostgreSQL staging, Chromium, container smoke and package installation. Record exact observed release commands and results in `docs/EVIDENCE.md`. [CI workflow details](productization/CI.md)

## Render

The repository contains `render.yaml` for a Docker Free service with `/api/health` as its health check. Render generates the demo token. Free compute does not cap all workspace/bandwidth/build charges; follow the [$0 deployment handoff](archive/openfire/RENDER_HANDOFF.md), inspect account billing, and do not upgrade without explicit approval. Provider credentials are unnecessary for cached or exhaustive investigation, replay and verification. Live investigation uses `DURESS_LLM_BASE_URL`, `DURESS_LLM_MODEL` and optional `DURESS_LLM_API_KEY`; genuine hosted inference remains unverified. Bind `DURESS_ROOT=/app` and use `/tmp/duress` as ephemeral runtime storage. Logs go to the existing uvicorn stdout/stderr stream; generated evidence stays in the runtime home, outside Git.

The public Free deployment is claimed only for the scope recorded in the [public release record](archive/release/2026-10-27-public/README.md). The local Docker checks do not establish hosted capacity, performance or availability.

## Data and access

This is one workspace. Reads are public if you expose the server; the token protects the existing write operations. JSON exports may include source-independent synthetic entity identifiers and observations. Keep production credentials and data out of runtime records and Git. The browser uses text nodes for API-provided strings, Jinja autoescapes records, and embedded JSON uses the Jinja JSON encoder.

The API keys its quotas on the client address resolved by the ASGI server. Duress ignores forwarded addresses by default. Behind a reverse proxy, set `FORWARDED_ALLOW_IPS` to a comma-separated list of trusted proxy IP addresses or networks after confirming that the proxy supplies the forwarding headers correctly. Keep the allowlist specific to the deployment. Until a proxy is trusted, its connections share the quota assigned to that peer. Expired client entries are removed during admission. Use one application worker for the public demo so all writes share the same gate.

The Render Free demo deliberately leaves `FORWARDED_ALLOW_IPS` unset. [Render forwards client addresses](https://render.com/articles/how-render-handles-ddos-attacks) through its proxy chain. We have no verified allowlist for this service, so visitors reaching the same proxy peer share its limits. A 429 means the operation was refused. Wait for quota to expire or use the local workbench. Changing a forwarded header does not grant a new quota.

## Investigation and analysis actions

Open `/investigations` to choose a registered target and mode. Cached mode can be admitted anonymously; configured tokens protect exhaustive/live mode and other writes. Missing provider configuration disables live selection in the page. Cached responses may be authored fixtures and are labelled. Exhaustive mode executes the registered scenario set. API admission returns 202 and a status URL; it is not a business verdict.

Reduction starts from a DNA page and records search, preflight, independent revalidation, and the required fault-free characterization. The retained primary ID is authoritative. NOT_REDUCED and SKIPPED are meaningful outcomes, not successful removals. Compare fixes defaults to Explore (five valid trials per cell); Matrix uses twenty valid trials per cell and consumes more runtime. Both compare S3/S5/S9 by exact scenario ID.

The default quotas are three operations per IP per hour and thirty per IP per day. A complete demonstration spanning investigation, replay, verification, reduction, and differential exceeds the hourly default. Run the local browser acceptance fixture for that full sequence; it explicitly raises its isolated test server's quotas, without changing hosted defaults. For a public demo, schedule actions within quota or configure an appropriate server policy deliberately.

On startup, queued or running jobs whose recorded process is gone become failed with `interrupted_by_restart`. Recovery preserves live owners and unreadable process identities. Legacy jobs without ownership metadata follow the original restart rule. Shutdown cancels owned tasks and awaits target cleanup. Replay and verify-fix run inside their HTTP request, so shutdown gives them three seconds, then cancels them and settles the target. These jobs do not resume automatically. Normal browser navigation leaves server-side work running. A missing or expired record returns 404; the UI reports unavailable progress instead of claiming completion.

## Public deployment validation

The October Free-tier run completed a bounded cached investigation with a business FAIL, 30 valid trials and one invalid `harness:target_unavailable` trial. Its release record describes that deployment. A read-only check on 13 December 2026 found `/api/health` still reporting `0.2.0b1`: the service has not been redeployed since the 0.2.0 release. Automatic deploys are off, so a manual deploy of `main` is required. Run the checks below after deploying. [October acceptance record](archive/release/2026-10-27-public/README.md)

After a deploy, run `scripts/smoke.sh https://duress.onrender.com`. With the authorized token in the environment, supply `--dna showcase/dna/e8007dd56adae8ae.json` to exercise replay and verify-fix. Read-only public smoke and local browser coverage are recorded separately from authenticated hosted acceptance.

For readiness timing, run a cached investigation and export its record. Pass that record to `scripts/measure_readiness.py --from-record` to summarize per-phase timings. The October trial lacked per-phase logs, so readiness-budget expiry remains a hypothesis. [Invalid trial investigation](investigations/INVALID_TRIAL.md)

Free instances may sleep and lose their runtime files on restart or redeploy. Download DNA before replacing an instance. Keep the previous verified commit available for rollback. The [README limitations](../README.md#known-limitations) describe provider and deployment constraints.

Build published distributions from an exact clean Git export. The packaging rules exclude local agent workspaces and respect repository ignore patterns when selecting wheel resources. CI checks local-workspace exclusion and compares the direct wheel with the wheel built from the source distribution. Validate archive contents and checksums before uploading release assets.
