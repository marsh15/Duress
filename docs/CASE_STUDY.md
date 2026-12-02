# Duress case study

A payment webhook returned HTTP 200. The test database showed two fulfilments for the same order. Duress grew from that gap between transport success and persisted business state.

![The saved investigation findings in the Duress timetable workspace](screenshots/investigation-findings.png)

## Taking a race from observation to evidence

The synthetic payment handler checked for a fulfilment, awaited an external provider, then inserted the fulfilment. Two concurrent handlers could reach the await after both checks had succeeded. A controlled provider rendezvous gave the trials a repeatable way to exercise that timing.

The first repair deduplicated webhook event IDs. It addressed redelivery of the same event, while two distinct events could still cause the same business effect. The corrected variant put the operation behind a transaction and uniqueness constraints. Comparing the variants exposed the difference between an event-level guard and an order-level invariant. [Reference target and recorded controls](EVIDENCE.md)

## Making a failure portable

Duress captures the delivery schedule, fault conditions, contract version, and invariant signature in a Failure DNA artifact. Replay starts with a fresh target and matches the original signature. Fix verification first re-establishes the vulnerable control, then sizes its candidate run from the control evidence. A checked manifest pins the trust-core files that decide how to run and interpret those trials. The CLI and browser use the same services. [Failure DNA format](FAILURE_DNA.md) · [Architecture](ARCHITECTURE.md)

Authenticated staging added a different engineering problem. A response could arrive while a background writer still held work, so the database might look correct for a moment and then change. The staging observer brackets stable reads with a cooperative quiescence probe and returns INCONCLUSIVE if it cannot establish that the evidence is settled. The independent ticketing example uses PostgreSQL to exercise the same distinction outside the reference app. [External-project workflow](productization/EXTERNAL_PROJECTS.md) · [Ticketing example](../examples/ticketing/README.md)

## What the runs showed

- The vulnerable control reproduced the recorded signature in 10 of 10 valid replay trials. The corrected variant produced zero failures in 20 valid candidate trials after the vulnerable control was re-established. These are results for the recorded experiment. [Integrated release evidence](archive/release/2026-10-27-integrated/README.md)
- Removing event-ID duplicates passed the repeated-event case and still failed the distinct-event case. The added control made the naive repair's coverage gap visible. [Walkthrough](DEMO.md)
- In one reduction the provider rendezvous required every delivery, so the original artifact was retained. In a separate latency case, one of three deliveries was removed and the reduced artifact reproduced in a fresh workspace. [Reduction evidence](archive/release/2026-10-27/README.md)

The one invalid hosted trial showed the value of collecting timing at each phase. The retained record could identify a target-availability failure, while missing startup timings prevented a confirmed diagnosis. Later records include phase timings and the measurement tool reports readiness headroom against the target budget. [Readiness investigation](investigations/INVALID_TRIAL.md)

## Contributions

Santosh Kumar maintains Duress. Alan Code with Alan-served DeepSeek V4.1 Flash contributed the reference integration, execution engine, and Failure DNA foundation. The subsequent engineering record documents the external-project workflow, release checks, and timetable redesign. [Tool and commit provenance](archive/openfire/alan.md) · [Engineering decisions](DECISIONS.md) · [Timetable design](design/redesign.md)
