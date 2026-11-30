# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Backend engineers who own a webhook or payment integration. They open the Duress workspace at their desk, next to an IDE and a terminal, during long focused sessions: starting a bounded investigation, reading verdicts, following delivery schedules, and inspecting the persisted business state behind a failure. Some arrive from CI, holding a JUnit result or a Failure DNA file, and need to understand one specific failure quickly.

## Product Purpose

Duress is a local-first reliability tester. It delivers webhook events under bounded retry, concurrency and fault conditions, then checks the business effects persisted in SQLite or PostgreSQL against declared invariants. Success means the engineer leaves with an honest verdict (PASS, FAIL or INCONCLUSIVE) and, for a failure, a portable Failure DNA they can replay, reduce, and use to verify a fix.

## Positioning

Evidence over acknowledgement. An HTTP 200 can coexist with duplicate fulfilments, missing tickets and invalid state transitions. Duress reads persisted state independently of the target's response, and keeps the observed failure as a replayable artifact. Verdict honesty is the product: claims are bounded to the recorded experiment and never overstated.

## Operating Context

- Runs locally (`duress serve`) on loopback, or as a hosted synthetic demo with external-project execution disabled.
- Inputs: bundled synthetic targets (razorpay-vulnerable, naive-fix, fixed), or registered external projects described by a manifest, contract and scenarios.
- Outputs: investigation records, Failure DNA JSON, reduction and verify-fix operations, comparisons, static HTML and JUnit reports.
- CLI and web share the same services; the web workspace is where evidence is read and operations are started.

## Capabilities and Constraints

- Server-rendered Jinja templates with HTMX and vanilla JS. No client framework or build step.
- Workflows: new investigation (cached, exhaustive, live modes), investigation record, Failure DNA library and detail, replay, import, bounded reduction, verify a fix, differential comparison, external projects, targets registry, guide.
- Long-running work is admitted asynchronously (HTTP 202) and followed by polling a saved operation.
- Terminology to preserve: investigation, scenario, trial, verdict, invariant, Failure DNA, signature, replay, reduction, verify a fix, control, candidate, characterization p₀, settlement, observer.

## Brand Commitments

- Name and wordmark "duress" with the existing mark SVG.
- Tagline: "Put your integrations under pressure. Keep the proof."
- Copy stays precise and bounded: no marketing claims, verdict wording and evidence caveats remain accurate.

## Evidence on Hand

- Bundled synthetic investigations and Failure DNA generated from the reference targets.
- Retained historical benchmark records (`showcase-m2`).
- No customer logos, testimonials or usage numbers exist; none may be invented.

## Product Principles

1. The verdict comes first, and it is never louder or softer than the evidence.
2. Every claim links to the evidence that supports it.
3. Reproducibility is the deliverable: a failure is only finished when it is portable.
4. Dense, scannable, calm: engineers read for long stretches.

## Accessibility & Inclusion

Both dark and light themes are first-class. WCAG 2.2 AA contrast, full keyboard operation, visible focus, and reduced-motion support.
