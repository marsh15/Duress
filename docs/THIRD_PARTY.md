# Vendored browser assets

- **HTMX 2.0.10** — `src/duress/web/static/vendor/htmx.min.js`; runtime browser enhancement. Its Zero-Clause BSD license is retained as `HTMX-LICENSE.txt` beside the asset. Upstream: https://github.com/bigskysoftware/htmx.
- **axe-core 4.10.3** — `tests/browser/vendor/axe.min.js`; test-only accessibility inspection. Its Mozilla Public License 2.0 is retained as `AXE-LICENSE.txt` beside the asset. Upstream: https://github.com/dequelabs/axe-core.
- **Geist Sans and Geist Mono, geist 1.8.2** — self-hosted WOFF2 files in `src/duress/web/static/fonts/`; SIL Open Font License 1.1 and upstream copyright notices are retained in `LICENSE.txt` beside the fonts and embedded in portable reports. Upstream: https://github.com/vercel/geist-font.
- **Barlow Semi Condensed** (Medium, SemiBold, Bold) — self-hosted WOFF2 files in `src/duress/web/static/fonts/`; SIL Open Font License 1.1, retained as `BarlowSemiCondensed-OFL.txt` beside the fonts and embedded in portable reports. Upstream: https://github.com/jpt/barlow.

These assets are served or loaded locally; application browsing and accessibility tests do not fetch them from a CDN. Python dependency versions are pinned in `uv.lock`.
