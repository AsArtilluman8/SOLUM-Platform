---
name: solum-session-relay
description: Create or verify a compact SOLUM checkpoint between Codex sessions or accounts without loading the full project history. Use at a logical stop, after compaction, or when another session must continue the same mission.
---

# SOLUM Session Relay

## Trigger

Use when:

- a session/account is near its limit;
- work pauses at a logical checkpoint;
- compaction may have removed context;
- a new session must verify and continue;
- user explicitly requests a handoff.

Do not use to coordinate unrelated simultaneous writers by default.

## Producer workflow

1. Record actual branch and HEAD.
2. Record dirty files expected for this mission.
3. State WHAT WAS DONE and WHAT WAS PROVEN separately.
4. Link exact test/run/report evidence.
5. Preserve UNKNOWN and blockers.
6. Add concise DO_NOT_REPEAT entries for rejected work.
7. Name one NEXT EXACT ACTION.
8. Record active process/session IDs or NONE.
9. Write CURRENT_MISSION/LAST_HANDOFF to the external per-repo runtime path.
10. Keep LAST_HANDOFF at 1–2 pages / 100 lines.

Do not paste chat, huge logs, whole KB or secrets.

## Consumer workflow

Read only:

- AGENTS;
- external per-repo START_PACK containing CURRENT_MISSION and LAST_HANDOFF;
- Git branch/HEAD/dirty;
- declared relevant docs/files.

Then VERIFY:

- checkpoint identity;
- expected vs actual dirty;
- changed-file existence;
- last receipt/result;
- blocker relevance.

## Verdicts

- `MATCH`: continue NEXT_ACTION.
- `EXPLAINED_DELTA`: record known delta and continue within scope.
- `UNEXPLAINED_MISMATCH`: stop source edits and report exact mismatch.

## Multi-account law

- One active write-owner per overlapping workstream.
- Read-only bounded audits may run independently.
- No account assumes another account's memory.
- Files/Git evidence are authoritative.
- Commit/push/PR authority never transfers implicitly through handoff.
- Git is code/checkpoint truth; external mission state is active-work truth.
- Do not commit only to update a routine session handoff.

## Compaction

After compaction, reload mission/handoff and verify the last action. Do not restart completed audits or builds without a new mismatch.

## Output

Use the LAST_HANDOFF template exactly enough to make continuation safe, then stop. Historical material belongs in archive, not startup.

For important checkpoints, copy mission/handoff into an authorized rescue/archive or report. External runtime state is not a replacement for Git/history.
