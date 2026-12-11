---
name: solum-vfx-art
description: Design, author and critique SOLUM VFX from an artistic brief or reference, connecting materials, spatial form and temporal behaviour to the existing native authoring pipeline. Use for effect creation and visual improvement, not generic UI design or Niagara compatibility audits.
---

# SOLUM VFX Art

## Outcome

Create a saved, editable effect that communicates the requested intent and has real SOLUM preview evidence. A working shader or a populated graph is not artistic acceptance. Aim for the requested premium/realistic quality; claim only what was demonstrated. Do not replace an engine-development mission with polishing one effect.

## Route

- Before artistic creation or critique, read [art.md](references/art.md) completely.
- For actual SOLUM calls, read [authoring.md](references/authoring.md). The current code/schema is authoritative over a stale guide. Use catalogue/capture only if actually registered.
- For a suitable starting structure, read only the relevant recipe in [recipes.md](references/recipes.md). PLAN is not a tested executable recipe; STRUCTURE_PASS is not visual acceptance.
- For Effekseer donor recipes/resources, the installed `effekseer-vfx` skill is an optional dependency; read its `references/solum.md` first. This does not authorize its Godot/Unity setup or make its recipes executable in SOLUM automatically.
- Do not load an engine backlog, the whole donor inventory or the historical Niagara registry for ordinary authoring.
- Before reusing the Cobalt Pulse trial, read [its rejected result](references/rejected-cobalt.md). It is a failed artistic test,not a premium recipe or proof this skill improves aesthetics.

## Brief and capability gate

Record: intent, function, dominant form, material, trajectory/space, palette, phase timing, target camera/background, and non-negotiable details. Keep it short. Ask only about consequential ambiguity; otherwise state a reasonable choice.

Choose roles needed by that brief, not a required number of emitters. Decide representation per role: real spatial mesh/particles/trail, surface decal, or deliberate 2D/sprite. A textured shell is not a simulated volume. Do not turn an explicitly spatial request into a flat flipbook to hide a missing capability.

Check the existing executable path and resources before creating new code. Distinguish resource absent, wrong binding, unsupported profile, wrong simulation, and presentation/exposure issues. Reuse suitable donors with provenance/rights; source import fidelity must not be replaced by artistic guesses. Unknown capability is UNASSESSED, not absent. Never silently replace refraction with a ring or fluid smoke with cards.

## Build and review

1. Establish coherent primary form and time behaviour before spending on fine details. Keep body coverage, erosion and emission/detail independently controllable where the material needs it.
2. Use the canonical authoring owner, native compiler/executor and Filament renderer. Cold Python tools may prepare resources; they are not a replacement live simulator. Do not add a second history or effect-name renderer branch.
3. Save the document and dependency closure. Record actual command/revision/profile/resource identity, not guessed revision numbers.
4. Capture early/peak/decay and a motion sequence when timing matters. Inspect the images with the image-view tool; a filename, histogram or image hash does not inspect aesthetics. When spatial depth matters, review more than one camera if the available workflow permits it.
5. Diagnose observed defects against the brief. State evidence, candidate cause and expected change. A symptom table suggests hypotheses, not diagnoses. Fix the cause at its shared owner if confirmed; do not recolour an effect to hide a colour-space error.

## Bounded iterations

Baseline plus at most **three** revision/review rounds for the same task. Each round records defect/time range, named cause or explicit hypothesis, a coherent change set, measurable/visible success sign and protected properties. Shared-cause changes can be batched; do not force one edit per round.

Stop when the criteria are met, when a genuine dependency/permission blocks checking, when a repeated attempt adds no information, or after the third round. Preserve output and residual defects; ask for direction rather than renaming the same polishing loop. Stopping is not PASS. A runtime repair needs its own technical check and must not silently reset the art-round count.

## Delivery

Return the actual preview/contact sheet/video and saved effect location. Briefly state intent, demonstrated evidence, unresolved defects and one next step. Separate MODEL / ADMITTED / CONNECTED / GPU_PROVEN / USER_ACCEPTED; user acceptance remains the user's verdict. Never infer FPS from encoded video cadence or HDR peak from an LDR PNG. Do not claim that this skill itself implements MCP features, resource synthesis or ML.
