---
name: solum-core
description: Apply only the durable SOLUM correctness, safety, evidence, renderer-direction, and dirty-worktree laws when a mission needs a compact core contract. Do not use automatically for every task because AGENTS.md already carries these laws.
---

# SOLUM Core

## Trigger

Use when:

- a mission explicitly asks for SOLUM core-law review;
- conflicting instructions require durable-law resolution;
- a new workflow/skill must be checked against project fundamentals.

Do not use for ordinary scoped work if AGENTS already provides enough context.

## Required input

- `AGENTS.md`;
- external per-repo runtime `CURRENT_MISSION.md`;
- external per-repo runtime `LAST_HANDOFF.md` / `START_PACK.md`;
- exact Git truth.

Do not read the full KB by default.

## Laws

1. SOURCE is always a lawful fail-closed fallback.
2. `PROVEN_HIDDEN -> SKIP`.
3. Unknown visibility/compatibility -> SOURCE/RENDER.
4. Prove value before complexity.
5. Build PASS is mechanics evidence, not task completion.
6. Performance claims require relevant measurement.
7. Visual degradation is forbidden by default.
8. Prefer removing work or equivalent cheaper execution.
9. Scripts prove mechanics; the agent proves meaning.
10. Filament is the current renderer backend; accepted Solum fork capabilities remain valid infrastructure.
11. Existing fork functionality is not rewritten without evidence; new invasive fork scope needs a proven blocker.
12. Old custom Vulkan is not the current product target.
13. Mature technology is a low-level building block, not an automatic replacement for Sensus/Tessera/core Solum concepts.
14. Do not touch unrelated dirty work.
15. Do not use destructive Git without explicit authority.
16. Failures/fallbacks require typed owner and reason.
17. Do not expose private account/device/credential details.

## Scope control

- Follow ALLOWED_CHANGES and DO_NOT_TOUCH.
- Temporary project status belongs in CURRENT_MISSION, never this Skill.
- Do not broaden a diagnosis into implementation without authority.
- Do not add a feature to disguise an unproven owner.

## Output

Return:

- applicable laws;
- exact conflict, if any;
- chosen safe interpretation;
- missing evidence;
- next bounded action.

Do not run build, gate, commit, push or device test merely because this Skill is loaded.
