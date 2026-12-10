---
name: solum-engineering
description: Turn a proven SOLUM probe or required correctness behavior into production architecture with correct ownership, fail-closed fallback, bounded diagnostics, tests, and scoped build evidence. Use only in ENGINEERING mode.
---

# SOLUM Engineering

## Entry gate

- CURRENT_MISSION mode is `ENGINEERING`.
- Probe evidence or mandatory correctness requirement is linked.
- Source owner and accepted baseline are known.
- Allowed changes and do-not-touch boundaries are explicit.

## Workflow

1. VERIFY branch, HEAD, dirty files and checkpoint.
2. Trace current owner before editing policy.
3. Define one final owner for each state/parameter.
4. Design SOURCE fail-closed behavior.
5. Separate semantic decision from execution mechanism.
6. Plan lifecycle, revisions, concurrency and restoration.
7. Reuse existing owners/tools rather than parallel managers.
8. Add bounded reason codes and counters.
9. Implement the smallest production-complete slice.
10. Run CHECK_FAST for changed dependencies.
11. Run BUILD_TARGET only when mission needs artefact/runtime proof.
12. Update compact handoff at a logical checkpoint.

## Generalization

Production work should handle declared Marketplace/general cases without turning every unknown into a custom exception. Unknown metadata remains safe SOURCE with an exact reason.

## Diagnostics

Each serious reject/fallback includes owner, reason, input, expected, actual and action. Avoid per-object frame spam; use counters/ring buffer/targeted trace.

## Quality and performance

- Preserve class A/B quality.
- Do not change population, resolution or quality unless mission explicitly owns them.
- Do not claim device performance from host tests.
- Keep PROBE evidence distinct from production acceptance.

## Build failure

Extract the first causal error. A corrected cause permits another attempt. The same error without new information stops the build loop.

## Forbidden

- unrelated cleanup;
- second semantic owner;
- fake planned implementation;
- broad full gate for a local change;
- destructive Git;
- turning an API blocker into a fake substitute.

## Exit

Report changed files, ownership, fallback, targeted checks, artefact/evidence, known limits and next HARDENING or engineering step.

