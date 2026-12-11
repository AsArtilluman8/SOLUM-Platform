# Effekseer donor workflow for SOLUM

## Role and scope

Use the shipped recipes, texture examples, craft references and diagnostic cases as
concrete starting material, not a promise that installing this skill improves visuals.
For SOLUM artistic work, `solum-vfx-art` remains the primary brief/review workflow;
this skill supplies Effekseer-specific resources and techniques as its one dependency.
Do not replace an editor/engine mission with authoring or polishing one effect.

The upstream target is Effekseer with Godot/Unity tooling. Its build/render path is
not proven on this Android ARM64/Termux environment. Installed files are not an
installed EffekseerCore/.NET/Godot toolchain and are not a SOLUM runtime integration.

## Permission and resource boundary

- Inspect the actual command implementation before running a downloaded script.
  Help/doctor do not imply permission for setup, init, build, prune or exports.
- Do not run `setup.sh`, `setup.ps1`, `vfx init`, `unity-install`, full-library builds
  or remote generation as a consequence of installing the skill. Additional toolchain
  downloads, packages, services, paid inference and destructive updates require their
  own task authority. No reading account credentials for a texture-generation shortcut.
- Use a bounded scratch/output directory for authorized experiments, not a new
  top-level `vfx/` in SOLUM by default. Never overwrite existing donors or examples.
- Respect current delegation authority. The upstream independent-review step does
  not authorize subagents or another account. Without an independent reviewer mark
  that proof unavailable; do not submit an author-written report as independent.

## Actual use

1. Record the user's intended action, spatial form, timing and look, not just a list
   of particles. Select the relevant upstream craft/design/layering/timing/skeleton
   references and one fitting shipped recipe. For realistic fire/smoke/explosions read
   `realism.md` and the relevant diagnosed case; these are examples, not accepted SOLUM
   recipes. Read the source recipe/resource before adapting it.
2. Inspect the existing SOLUM API guide/catalogue and native owner. Establish which
   recipe roles, material operations and resources already execute. Distinguish
   recipe/resource authoring from `.efkefc` compilation and SOLUM playback; do not
   claim binary import or create a parallel renderer/interpreter without evidence.
3. Translate meaning, not function spelling. Check time/space/units, transforms,
   curve domains, emitter-vs-renderer roles, UV orientation, alpha/blend conventions
   and colour space against both implementations. Upstream recipe frames are 60Hz,
   F-curves use percent-life; convert only to confirmed target units, not arbitrary
   SOLUM fields. Record deterministic seed and reference times when needed.
4. Reuse suitable licensed masks/textures/primitives with provenance. PNGs are not
   simulation volumes. Imagegen can author suitable raster resources when authorized;
   procedural generation is appropriate for the shapes/material structure it actually
   represents. A request for spatial 3D must not silently become a flat flipbook.
5. Build/edit through SOLUM's existing native authoring/execution path. Python tools
   may prepare offline resources/recipes, never become a second live simulator or
   effect-name-specific rendering branch. Missing binding/capability is a technical
   gap, not permission to conceal it with glow or recolouring.
6. Capture SOLUM output at early/peak/decay and motion when relevant. Verify anchoring,
   depth/occlusion and multiple views for spatial effects; distinguish camera-space
   screen effects from world-space auras/trails. Inspect actual images/video frames.
   A Godot filmstrip is donor evidence, NOT proof of SOLUM appearance or performance.

## Adapt the artistic rules to the brief

Upstream white cores, attack flashes, easing, five phases and element differences
are useful hypotheses, not mandatory anatomy for every effect. A dark/red spell,
quiet ambient aura, persistent beam or deliberately graphic UI effect can need a
different hierarchy. Choose roles/contrast/motion for the intent, not fixed layer
counts or a compulsory colour palette. Compare against the user's reference/intent
separately from any blind aesthetic rubric.

Use SOLUM's baseline + at most three meaningful revision/review rounds for the same
art task. Name each observed defect/cause or hypothesis, grouped change and checkable
success sign. Do not enforce one tiny edit per round or restart the counter under a
new effect name. A real runtime defect gets technical evidence and an explicit scope.

## Delivery truth

Keep separate: INSTALLED / AUTHORING_CHECKED / EFFEKSEER_BUILT / SOLUM_CONNECTED /
SOLUM_RENDER_CHECKED / INDEPENDENT_REVIEW / USER_ACCEPTED. Lint and image hashes are
not aesthetic judgement, `doctor` availability is not a successful render, and an
upstream `verified: true` is not SOLUM acceptance. Don't claim AAA quality merely
from rubric scores; return actual preview evidence, saved editable asset and limits.
