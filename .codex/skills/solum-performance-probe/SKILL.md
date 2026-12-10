---
name: solum-performance-probe
description: Design and execute one isolated SOLUM SOURCE-versus-PROBE experiment to prove or reject a performance hypothesis before production engineering. Use only in PROBE mode with measurable target evidence.
---

# SOLUM Performance Probe

## Entry gate

- CURRENT_MISSION mode is `PROBE`.
- One owner/hypothesis is named.
- SOURCE baseline and parity variables are known.
- Probe can be isolated and disabled.
- CURRENT_MISSION declares a mission-specific `PROBE_VALUE_GATE` before implementation.
- `QUALITY_GATE` permits A/B and rejects C for normal Sensus optimization.

If any entry is missing, first produce the missing evidence; do not build architecture.

## Probe design

1. State the causal hypothesis.
2. Name the exact owner/pass/work class.
3. State the minimum observable result that would justify ENGINEERING.
4. Freeze geometry, membership, camera, quality and resolution unless one is the tested variable.
5. Define SOURCE A0 / PROBE B / SOURCE A1.
6. Choose the smallest hook that can bound the owner.
7. Mark all temporary paths `PROBE`.
8. Prevent probe code from becoming production default.

Hardcode, oracle data and fixed scene are allowed only inside the isolated probe.

## Measurement

- target device/build identity;
- Presented FPS/frame interval where available;
- relevant GPU/pass/CPU metric;
- p50/p95/p99/worst and sample count;
- settle/thermal state;
- SOURCE/PROBE parity;
- fallback/contamination;
- visual A/B verdict.

Do not use triangle counters or theoretical removed work as FPS proof.

## Quality

- Class A IDENTICAL or B PERCEPTUALLY_EQUIVALENT is required.
- Class C degradation rejects normal optimization value.
- Keep SOURCE available throughout.
- User owns final ambiguous visual verdict.

## Decision

- `PROVEN`: positive delta above noise, relevant owner responds, quality passes.
- `PROVEN` also requires meeting the predeclared PROBE_VALUE_GATE.
- `REJECTED`: weak/negative delta or quality fails; restore SOURCE and STOP.
- `INCONCLUSIVE`: measurement unavailable/contaminated; name missing hook/evidence.

Only PROVEN ideas may receive a separate ENGINEERING mission.

## Forbidden

- building general infrastructure before a causal bound;
- lowering quality to manufacture gain;
- expanding to other owners mid-probe;
- silently falling back and claiming B active;
- committing probe as final architecture.

## Handoff

Record hypothesis, A0/B/A1, exact result, quality verdict, probe files and `NEXT EXACT ACTION`.
