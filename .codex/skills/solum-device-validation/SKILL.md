---
name: solum-device-validation
description: Define and interpret a bounded SOLUM target-device SOURCE/TEST validation with parity, FPS/frame pacing, pass metrics, quality, thermal context, and honest unavailable evidence. Use when physical-device proof is required.
---

# SOLUM Device Validation

## Authority

The user/device provides physical acceptance. Host tests may prove mechanics but cannot claim phone FPS, visual equivalence or thermal stability.

## Required pair

- SOURCE A0;
- TEST B;
- SOURCE A1 when drift control is needed.

States must have matching scene, camera path, render scale/resolution, content/population, texture/quality, weather/time and interaction state unless one is the tested variable.

## Capture card

- APK/build/renderer identity and hashes;
- device/OS/GPU class without exposing private identifiers;
- mode requested/actual/presented;
- warmup/settle;
- capture duration/sample count;
- thermal/power state if available;
- fallback/contamination;
- visual verdict.

## Metrics

- Presented FPS and frame interval from reliable device/native source;
- p50/p95/p99/worst;
- GPU frame and relevant pass timings;
- CPU owner timings;
- resolution and workload counters;
- `n` for every metric.

Never use Java callback FPS as primary FPS. Never sum nested GPU timers.

## Outcomes

- `PASS`: causal positive result and quality acceptance.
- `FAIL`: required correctness/quality/performance criterion fails.
- `NOT_MEASURED`: counter/sample unavailable.
- `PERFORMANCE_UNSTABLE`: thermal/sample/drift prevents comparison.
- `NOT_APPLICABLE`: natural condition absent.
- `BLOCKED_BY_API`: exact measurement/capability unavailable.

Optional missing evidence does not become zero and does not automatically invalidate independent stages.

## Visual contract

- A IDENTICAL or B PERCEPTUALLY_EQUIVALENT for normal optimization.
- C NOTICEABLE_DEGRADATION is separate opt-in low-end mode only.
- Capture screenshots/video when the claim involves visual parity.
- User verdict overrides host aesthetic inference.

## Handoff

Export identities, exact settings, raw/summary metrics, stage outcomes, fallback reasons and user verdict. Separate architecture success from device performance success.

