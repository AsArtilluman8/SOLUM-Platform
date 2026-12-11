---
name: solum-ue-asset-batch
description: Transfer Unreal Engine assets or systems into existing SOLUM owners using source-derived dependency closure, shared capability batches, causal gap diagnostics and execution evidence. Use for UE/Fab imports and UE behavior parity work, not ordinary SOLUM feature development.
---

# SOLUM UE asset batch workflow

This is the durable import workflow, not a VFX mission or a substitute runtime.
It applies to Niagara, materials, animation/ULS, atmosphere/UDS and other UE systems.
Respect current mission scope, authorization and dirty-worktree laws. A workflow does
not grant permission to download protected code, run cloud jobs or mutate accounts.

## Resume and define the batch

Use FAST_START/current mission to verify source and existing work. Reuse the current
catalogue, extracted Editor data, source graphs and successful receipts. Do not restart
the entire project audit. A cache is usable only when its relevant source/version/tool
dependencies still match; recompute affected results, not unrelated outputs.

Keep one existing compact ledger, not a new report hierarchy. Record batch inputs,
source identities/hashes/UE versions, active owners, shared gaps, priority, changes,
checks, remaining uncertainty and NEXT_EXACT_ACTION. Counts of overlapping gaps are
not independent failures. Never label a partial inventory a complete dependency closure.

## Source → gaps → shared implementation

1. Identify actual active roots, selected versions/branches and dependency chains:
   data/defaults, nested functions/native behavior, timing/state/events, resources,
   coordinates and output consumers. Distinguish inactive serialized editor nodes.
2. Diagnose independent gaps across the bounded asset set, not only the first thrown
   error. Attribute each gap to EXTRACTION, BINDING, SEMANTICS, EXECUTION or PRESENTATION.
   Each serious failure includes OWNER/REASON_CODE/INPUT_STATE/EXPECTED/ACTUAL/ACTION_TAKEN.
   Before selecting a repair, produce a per-asset list across all inspectable active
   chains, then group shared causes. A failed producer must not stop inventory of
   independent siblings or downstream requirements. Never execute through that failure.
   Mark each finding CONFIRMED_GAP, UNASSESSED or BLOCKED_BY_DEPENDENCY; retain the
   blocking dependency and unvisited scope. Unclassified work is not a clean capability.
   Traverse source-selected dependencies, not just the operators currently understood
   by SOLUM. Unknown branch selectors create conditional candidates, not proven active
   work or fabricated branch values. Distinguish a discovered requirement from a defect:
   absent evidence of execution alone does not prove that a capability is missing.
3. Prioritize shared prerequisite capabilities by affected active owners and user value.
   Select a coherent implementable bundle; do not fix everything at once or tune one
   asset's numbers while leaving its source behavior unknown.
4. Resolve semantics from exact Editor/asset data and matching official UE source through
   authorized `gh`/local source. Follow the actual selected dependency chain. Resource
   names, enum pin order, similar-looking footage or another UE version are not evidence.
   Donor libraries may supply algorithms; they do not define the original asset's behavior.
   For a READY batch, query the ledger first for missing proof fields, affected assets and
   exact source versions. Group independent properties that converge on the same source
   owner/compile branch; verify a pinned source once, test each property's saved values
   and negative cases, then run one affected/all-asset gate. Read only required function
   ranges unless a dependency forces a wider read. Do not promote a property to PROVEN
   merely because a neighboring property uses the same file, and keep version boundaries.
5. Implement in existing translator/compiler and canonical SOLUM owners. Add reusable
   capability operators/material/geometry/state support where needed, not asset-name
   exceptions, parallel managers or a second renderer. Preserve declared ordering,
   lifetime, revisions, spaces and resource channels. Include full new cost: prepare,
   update, allocation/copy/JNI, memory/bandwidth, GPU work and synchronization.

Unknown semantics require precise acquisition/implementation action, not guessing.
When unavailable source/permissions prevents closure, report the exact missing dependency;
do not silently omit it or publish the imported system as complete. SOURCE fallback is
valid only where it actually exists; otherwise reject/quarantine the incomplete import.

## Check within the bundle, then rerun the batch

Use narrow numerical/operator and negative tests while implementing: catching a wrong
common formula early is cheaper than spreading it across assets. These tests are not
the deliverable. After the bundle, run one bounded cross-asset gate using the same pipeline.
Prefer representatives exercising different source versions/capabilities; require real
cross-asset evidence before claiming generality. Do not require video from every unit test.

Track independently:

- source/dependency coverage and unclassified active work;
- extraction/binding/lowering readiness;
- what the canonical runtime actually executed, including birth/update/death;
- numerical/functional parity, restoration and observable output;
- visual verdict/performance evidence where relevant.

Compare before/after gaps. A clean script means only the tested coverage is clean.
The initial breadth pass is an input to the repair bundle, not endless inventory:
reuse exact source/hash/version caches, retain unresolved scopes, rank shared causes,
then implement. Revisit affected dependencies after repairs; runtime/visual divergence
can reveal additional defects, so never promise a complete advance list of all errors.
Do not equate compilation, recognized node counts or absent rejects with behavior parity.
If a gate fails, trace the first divergent boundary from source through runtime receipt;
repair the cause at its owner, then rerun only affected tests plus the batch gate.
The same failure without new evidence stops the retry loop, not the investigation.

## Output and continuation

### Executable work queue and economical parallel review

Turn the existing registry into a queue of shared work packages, not another catalogue.
Each package references existing requirement IDs, source/version evidence, actual code owners,
dependencies, a bounded next action and explicit preparation/implementation/execution closure
criteria. Preserve completed extraction and partial capabilities; do not recreate their work.
Map every in-scope requirement and unresolved boundary to a package or an explicit unassigned
obligation. A package is READY only when its own required source/input/ownership prerequisites
and the mission's contract gates are satisfied; independent unknowns do not justify repeating
finished work or executing through an unknown dependency.

Preparation closure is separate from implementation closure. A reviewed missing implementation
with exact source semantics, current-owner assessment, assigned dependencies and bounded checks
can finish preparation without implementation credit. Candidate owner names alone are not a
review. Unknown source behavior or unresolved routing keeps that preparation open. Certify every
member, external provider and unrepresented source-domain obligation; five boolean flags or a
nonempty evidence list are not sufficient. Do not invent PARTIAL implementation to advance a
preparation counter. Conversely, do not require finished runtime/parity merely to finish its plan.

When the active user/mission authorizes delegation, split independent read-only reviews of
existing implementation, exact source semantics and retained evidence. The primary agent alone
merges the canonical registry/checkpoint; reviewers do not edit shared state, start duplicate
tests/downloads, or spawn further agents. Production ownership is exclusive per file/owner.
Send bounded references and requested evidence fields rather than the full conversation/history.

For user-facing progress report the actual phase and one fixed package baseline:
closed/total, percent and remaining; count only that phase's stated closure criteria. Do not
replace this with helper/test/include/catalogue counts or invent a fixed number of stages.
If baseline is not yet established, say so instead of fabricating a percentage. Record baseline
revisions and newly discovered obligations explicitly; do not silently reset the denominator.
After each merged result update the same queue and relay, then continue the next authorized
READY package. Local PASS and answering a status question are not stop commands.

For visual systems, inspect timed runtime capture against reference/source behavior:
onset, motion, transitions, disappearance, material/lighting and scene interaction.
For nonvisual systems, use an appropriate functional/state trace or interaction proof.
Record known visual defects instead of calling tests AAA/visual PASS. Final visual verdict
belongs to the user; stop for required human/product/permission gates, not each local patch.

Use existing stable output locations and runners. Keep source, references and useful proof;
remove only clearly owned reproducible intermediates when authorized. Update the ledger
after meaningful bundle results, not every read or cosmetic edit. Continue the next approved
bundle while authorized; stop cleanly on the user's stop request with exact remaining gaps.
