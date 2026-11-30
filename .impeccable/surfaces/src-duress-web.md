---
version: 1
slug: "src-duress-web"
primary_target: "src/duress/web"
related_targets: []
---

# Duress web workspace

Scope: every route under src/duress/web (shell, overview, investigations, investigation record, Failure DNA library and detail, reduction, operation, comparisons, targets, projects, guide). Visitor mode: Operate.

Audience: backend engineer at a desk beside IDE and terminal, reading verdicts and evidence for long stretches. Task: start bounded investigations, read the verdict, follow the schedule that produced a failure, act on Failure DNA (replay, reduce, verify a fix).

Constraints: Jinja + HTMX + vanilla JS only; keep wordmark and mark; bounded copy; dark and light both first-class; existing routes, ids, and browser-test selectors keep working.

## Direction contract

THESIS: Delivery schedules are timetables, so the workspace reads like a well-set railway timetable: verdict first, then the route that produced it. Refuses the dev-tool default of a near-black canvas with one neon accent and card grids.

OWN-WORLD: Deep signal-blue rail; paper-white (light) or blue-black (dark) working ground; line colours carry state only (FAIL red, PASS green, INCONCLUSIVE amber, running blue). DIN-style condensed grotesk for codes, numerals and headings, Geist for reading text, tabular figures, few sizes; rank by weight, case and reversed plates. Hairline rules on one 4px grid instead of nested cards.

STORY: The engineer sees the verdict and the reason within one glance, follows the route of phases and the timed schedule to see where overlap broke the business invariant, then replays, reduces or verifies a fix.

FIRST VIEWPORT: Investigation record: reversed verdict plate across the top (verdict, mode, trials, created), route line of phases with stops beneath, extent-proportional section rail sticky under the context bar, findings start above the fold. Primary action top right.

FORM: Graphic railway timetable and signalling diagram, candidate 4 of 7. seed:4ba2d1a13f767635. Signature move: schedules and delivery attempts drawn as a graphic timetable (parallel tracks against a real time axis), and investigation phases as a route line with stops.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
