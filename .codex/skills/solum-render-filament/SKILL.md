---
name: solum-render-filament
description: Guide scoped SOLUM rendering, material, shadow, pass, and native-backend work with Filament as the current backend. Use for renderer ownership or integration; permit a Filament fork only after an exact public-API blocker is proven.
---

# SOLUM Render — Filament First

## Direction

- Filament is the current primary renderer backend.
- Existing accepted Solum Filament fork capabilities remain valid current infrastructure.
- Old custom Vulkan architecture is history, not the current target.
- SOLUM owns gameplay/semantic decisions; Filament executes rendering.
- Do not create a second independent renderer policy.

## Entry evidence

- exact pass/owner/resource path;
- current Filament identity;
- public API or native hook boundary;
- SOURCE baseline and visual requirements;
- measured or correctness reason for the work.

## Public-first rule

1. Inspect existing SOLUM owner, accepted fork capability and current/public integration.
2. Reuse existing APIs/variants/lifecycle/fork functionality if sufficient.
3. Prove the limitation with source, compiled truth or runtime receipt.
4. Only then specify the minimal scoped fork/internal extension.

Do not fork for convenience, naming, or an unmeasured performance theory.
Do not rewrite accepted fork functionality without contradictory evidence.

## Rendering laws

- SOURCE remains resident/available for fail-closed fallback.
- `PROVEN_HIDDEN -> SKIP`; uncertain -> render.
- No stale current-view truth.
- No fake counters reconstructed from unrelated Java proxies.
- No runtime shader compile or resource storm in measured capture.
- Preserve quality, render scale, content density and material identity unless mission explicitly owns them.
- Avoid extra full-resolution passes unless value and bandwidth are proven.

## Diagnostic record

- requested/actual/presented mode or revision;
- resource/material identity;
- command/work counters at the true boundary;
- fallback owner/reason;
- GPU/pass timing availability;
- memory/lifecycle effect.

## Build policy

- No native Filament build unless Filament source/ABI changed.
- Batch native changes before an expensive build.
- Run cheap compile/static checks first.
- A build does not prove visual or device performance acceptance.

## Forbidden

- restoring custom Vulkan as product direction;
- reimplementing mature Filament features without blocker;
- lowering quality to obtain FPS;
- mixing renderer fork with unrelated Dream/Cloud tuning;
- treating planned native mechanisms as active.

## Exit

Report exact current owner, public/fork boundary, execution truth, counters, checks, unresolved device evidence and safe fallback.
