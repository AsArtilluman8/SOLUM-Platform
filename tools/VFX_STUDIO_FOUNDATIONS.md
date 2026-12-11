# VFX Studio: shared foundations before Wind

Active order approved 2026-10-17; plan rev3 in Download is authoritative.
Full Studio baseline stays 1/6 closed (16.67%). This dependency bundle does not
manufacture a new AAA readiness percentage.

## Product delivery boundary — user clarification

The HTML/CSS graph is an external technical authoring/validation harness. It is
NOT the editor UI inside Android SOLUM, and its browser tests do not close that
requirement. Freeze further browser styling as product work. Reuse its data
contracts, canonical commands and evidence, not an assumed web UI destination.
Current Android VFX panels are native Android Views owned by
FilamentGlbPreviewActivity (vfxPanel/LinearLayout), not an established ImGui graph.
No ImGui/imnodes integration was found in the bounded main Java/C++ search.
Do not silently introduce a WebView or choose a new native UI framework.
Materials/functions work remains valid; native editor integration remains OPEN.
The user prefers a native C++ graph/editor with UE-like colored typed connections
and touch-friendly interaction. Java may remain Android glue. This is a target,
not a claim that current VFX or graph execution has already migrated to C++.

### Concrete native UI candidate, not an implementation claim

Current local Filament source contains libs/filagui/include/filagui/ImGuiHelper.h
(Apache2.0), SHA256 a23e952d5b18d96ccfcca1c5f376a1dd456b304a5c455516bdedc2705fd87aec.
The public helper accepts Engine*/View*, translates ImGui draw data into Filament
buffers/renderables, and leaves View rendering to the client. It creates a UI
Scene in the supplied View: never pass the world's View and replace its Scene.
The main frame owner can potentially render a separate UI View using the SAME
Engine/Renderer/SwapChain and frame, not a second renderer/render loop.
Touch/event processing is explicitly client-owned. Android input, touch pin/wire
gestures, keyboard/IME, density/safe-area handling and accessibility remain work.
Bundled third_party/imgui/LICENSE.txt is MIT (2014–2025 Omar Cornut).
Its SHA256 is c80c5789748d955c4a650562baa0d750494e2c7128c2ca66aaebe2e3c4e198bf.
Do not use parent git HEAD as an upstream Filament commit: this local directory
is not a separately verified git checkout. Source-file hashes identify this study.

NOT_PROVEN: helper linked into current Android library, ABI/API bridge, lifecycle
and render-thread ownership, real target UI execution. No native build authorized
by current scope. This is the candidate integration path to evaluate, not a
drop-in completed graph/editor. Current Android panels remain untouched.
Graph commands must go through canonical authoring transactions/history; C++ UI
must not assign renderer/material truth directly or duplicate VFX simulation.

### Verified integration boundaries (2026-10-17, source evidence only)

- `SolumFilamentFrameViewer.render` already owns the accepted beginFrame/endFrame
  pair. `AcceptedFrameWork.renderAfterMain` runs after the world View and inside
  the same try/finally before endFrame. Do not add another beginFrame or loop.
- Both Activity routes have an existing post-main hook: direct
  `p63AcceptedEnvironmentFrameWork.renderAfterMain`, and shared
  `SolumSceneRuntimeCore.FrameHooks.afterMain` forwarded from its accepted work.
  A UI adapter must attach to the current route exactly once, after existing
  environment overlays; it must not render from afterPresented (outside frame).
- Local Filament `Engine.java` exposes public `getNativeObject()` at line1525.
  No reflection is justified by this study. The actual packaged r30f API/ABI must
  still be checked before JNI integration; a local source declaration alone is
  not binary compatibility evidence.
- `libs/filagui/CMakeLists.txt` builds a STATIC helper linked to imgui+filament
  and generates UI materials using matc/resgen. `apps/engine/build.gradle`
  currently consumes three Filament AARs, not a configured filagui CMake target.
  Existing VFX numerical JNI does not establish UI linkage. Building/packaging
  this candidate is real work, not just a Java include or a UI screenshot.
- Required lifetime: create UI context/View/resources with the existing Engine
  on its owner thread; detach input and frame callbacks before teardown; destroy
  UI-owned resources before Engine destruction; never replace world View Scene.
- Required command boundary: C++ graph emits revisioned typed edit intents;
  existing authoring transactions own validation, history/save and document
  publication. UI stores only view state and drafts, never a second recipe truth.

User correction: unreferenced per-effect fire tuning is not the current task.
Keep its useful generic functions and WIP data, but do not capture it as quality
progress. Current target is usable native Studio plus common functions/materials;
an empty graph does not close it. Native rebuild remains explicitly forbidden
until separately authorized. No C++ UI runtime/visual claim is made here.

Binary/API follow-up (read-only, no build): `javap` confirms public
`getNativeObject()` on Engine, View and Renderer in the actual prerequisite jar.
Its SHA256 `fa6754e4e071bffaee07ea026238c64de4b24f043eadca9ebfc08d5feff72c25`
matches `classes.jar` streamed directly from the repository's r30f Filament AAR.
Thus Java handle access is verified for that packaged API, not just local source.
This does not prove arbitrary cross-library C++ ABI/lifetime safety.

The current proof runner defaults to
`_work/filament_v1714_patchcheck/out/cmake-filament-jni-arm64-v5/libfilament-jni.so`
(SHA256 `aeafc098b1a8301c32a6ceda1260b4f8c69c55e72675235a5b3d290b4b2eea0f`).
It exports public Engine/View/Renderer symbols, but no ImGui/filagui named dynamic
symbols were found. This alone does not establish absence of hidden/static code.
Its hash differs from the older r30f manifest: preserve these identities rather
than treating the proof binary and historical AAR manifest as interchangeable.
Do not link a second static copy of Filament into the UI bridge and pass it the
first library's Engine. A permitted target build must resolve UI dependencies
against the actual existing renderer binary or its single canonical link target.

### Native implementation slice — authorized, not complete Studio

User authorized bounded native builds and autonomous checks on2026-10-17.
No APK/install or user-operated intermediate tests required.
`SolumVfxStudioUi.cpp` now consumes bounded stable-ID node/typed-color/link/value
descriptors, draws through filagui and emits revisioned value/link/reset/history/
play/save intents. It owns view state/drafts only, not graph semantics or recipes.
`SolumVfxNativeStudio.java` is owner-thread/lifetime glue. Initial proof integration
is opt-in through existing native control host, NOT yet Android Activity activation.
Continuous playback, full graph transport, drag-position persistence, rich curve/
material editors, touch/pinch/IME/accessibility and app packaging remain OPEN.

Design direction: preview-dominant workbench; graphite-blue base #12171F,
surface #1D2733, text #E6F0F2; pin colors teal #5CC9B4, amber #E1B268,
violet #9A9FEF, rose #E18BB6 encode types, not decoration. System Roboto is used
when present, inherited ImGui fallback otherwise. Inspector edits the selected
node, not a duplicate list of material values. Current small384sq proof is a
mechanics capture, not a landscape mobile layout acceptance.

Build: `tools/build_vfx_studio_native.py --output
_work/vfx_studio_v2_native_ui_build --relink-ui-exports`.
Public API blocker proven by linker: Path/EntityManager/Fence hidden in existing
JNI version map. Builder generates a separate extended map and relinks existing
objects/archives into a candidate JNI; no renderer source rebuild or replacement
of original artifacts. Single Engine and singleton EntityManager retained.
Generated C resources must compile as C (C++ gives internal-linkage constants).
First includes required backend headers and complete Viewport definition; fixed.
Build PASS: UI1019904bytes, SHA256
200f76c4579c7f90deed5cb08ffd5617f87ba0b6aff345316b8bb054d40ccb85;
candidate JNI3ed04d5f08032b7a7a5f563328245d21ded91911729ae0b45553829e1b4ae3aa.
ImGui MIT and Filament Apache2 notices copied with artifacts. Original retained.
21 current control/runner tests PASS; build is NOT runtime/UX/visual acceptance.

Latest target evidence supersedes the earlier NOT_RUN status above:
`vfx_studio_v2/native_studio_ui_evidence.json` in canonical runtime.
OpenGL-only uiBlit caused exact Vulkan SPIR-V rejection; constructor-scoped
Panic diagnostic established the cause, builder now emits both APIs. Current
UI hash c5059e813bcc164b53b9ca55a0596c30abd76bf450b7cf73d387f640541f900c;
JNI candidate265c7a854a379fc5c7e8a97f85a3137cfa1ed6cc9809c1406cf78e1b511b3a2a.
Native pointer -> existing GraphSession material override -> canonical AuthoringApi
-> existing backend physically changes the effect. Square preview ROI490pixels;
landscape960x540 ROI188pixels, both Undo0; save/reopen document exact. Native
close releases components, scene restore0/environmenttrue; battery40.3C unchanged,
not SOC/FPS.25current intent/control/runner testsPASS, not a visual verdict.

Self-review of actual native screenshot: landscape toolbar/Inspector fit, but
preview effect is too small, pin endpoints are merged at node level rather than
canonical per-pin sockets, and Play/pause has no continuous playback capability.
Do not advertise those as complete. Activity wiring, richer controls, input/IME,
accessibility and full Studio journeys remain OPEN. Official baseline stays1/6.

## Scope and owners

1. Material masters/functions/instances: bounded declarative authoring assets,
   labelled typed parameters, explicit override versus inherited default, reset.
   Owner: vfx_material_assets -> existing Graph lowerer -> AuthoringApi.
   Existing MaterialDefinition/shaders remain execution truth.
2. Studio material controls: derive descriptors from the accepted compile, edit
   graph overrides, one Apply/history/save path. No UI writes into runtime.
3. Resource/function capability map: existing opacity, emissive/RGB ramp,
   alpha remap, normal, flow, erosion and surface/lighting first. Separate global,
   effect and normalized particle time; do not silently interchange them.
   Confirm execution before exposing additional shader features.
4. Browser and native validation: override/reset/Undo/reopen/rejected candidate;
   real matched native document, finite temporal views, no-bloom/multiview quality.
5. Only then a reference-guided Wind slice and two distinct reuse demonstrations.

No complete material graph, continuous timeline, volumetric fluid or AAA quality
is claimed by the current master/instance implementation. Advanced per-particle
parameter binding still needs explicit design and execution evidence.

## Source study and adaptation decisions

- Effekseer MIT, commit 82b37081a302b9f9eff0bf14dc6c845fca8c3c54:
  Dev/Cpp/Tool/MaterialEditor/Graphics/efkMat.Parameters.h and .cpp.
  Label/description/default parameter workflow, UV/time/panner, separate RGBA,
  CustomData, gradient, Fresnel examined. Design reference, no runtime copied.
  Bounded research files live in canonical runtime vfx_studio_v2/donor_research.
  https://effekseer.github.io/Help_Tool/en/MaterialToolReference/index.html
- ParticleGen https://arxiv.org/html/2608.00629v1:
  structural roles and suitable material assets before cosmetic parameter tuning;
  retain best candidate, patch diagnosed causes. Method only, not integrated code.
- MaterialMaker: cold texture/mask generators/export candidate; do not embed Godot.
  Export/license of each actual resource must be checked before adoption.
- EffectCraft previous MIT mask adaptation retained; do not repeat that audit.
- frontend-design skill installed locally from anthropics/skills
  dbd4588f9e1033efb41dad4bef2f7947c8993d44, Apache2.0, license retained.
  Read before UI implementation; not a substitute for native VFX art review.

## Design plan and brief review

Product: touch-first VFX workbench for novice, artist/programmer and agent,
not a website dashboard. The effect is the focal element, the graph explains it.

Palette: stage #101820; panel #1b2832; raised #263641; text #edf3f5;
secondary #a9bdc8; action #8edbcf. Pin colors encode types, not decoration.
Type: local system sans for controls, 18px panel titles, 14px fields, 12px hints.
No font download; monospace only in optional diagnostics.
Layout: preview prominent; optional graph below, source/library at left and
parameter inspector at right on wide screens. Phone uses existing focused tabs,
44px controls, no tiny simultaneous desktop columns.
Align fields and labels left. Material title/description, value with unit,
and “Вернуть исходное” per overridden parameter; do not require editing JSON.

Review: the prior editor makes graph/debug text the main event. Merely changing
accent colors would not fix that. Revise hierarchy toward actual effect preview
and meaningful parameter controls, retaining typed graph and optional diagnostics.
No fake Play/timeline. Continuous playback remains unavailable until proven.
Keyboard focus, high contrast, reduced-motion and draft/error states required.
Actual browser review must precede any claim of improved UX.

## Closure evidence

Cold tests prove mechanics only: typed/ranged values, confined hash-bound assets,
canonical command equivalence, atomic failure, history/reset/reopen.
Native and browser receipts are separate gates; quality remains user-owned.
Potential gap to verify: MaterialDefinition.fresnel metadata currently lacks a
confirmed presenter/shader consumer; do not expose as working without proof.

## Latest accepted mechanics, not visual quality

- Master/instance lowering and Graph binding use the existing canonical CLI.
  Gradient supports linear HDR RGB 0–64 and independent alpha 0–1.
- `_work/vfx_studio_v2_material_foundation_review/receipt.json`: real Chromium
  Inspector override/reset, history/reopen and portrait/landscape touch tests.
- `_work/vfx_studio_v2_material_active_mask_review/receipt.json`: real browser
  master parameter -> canonical document -> Mali/Filament changed image;
  reset restores exact native image. Existing bounded host, not another renderer.
- Native host `_work/vfx_studio_v2_material_instance_native_host` completed and
  restored scene/environment; battery 38.2 -> 38.4 C, not SoC temperature/FPS.
- The first image-difference check failed correctly: erosion mask scale with
  dissolve=0 has no effect by shader design. Master revision2 now exposes an
  explicit dissolve value; rerun proved the active path. Do not erase this cause.
- UI still needs a preview-dominant workbench, richer resource selection and
  full authoring journeys. The shown smoke is a mechanics fixture, not improved
  realistic smoke or an accepted reference-guided effect.

## Shared functions: bounded transfer map

| Function | Source reference / disposition | Existing execution owner | Closure / remaining work |
| --- | --- | --- | --- |
| Exposed parameters/defaults/instances | Effekseer NodeParameter1 name/default/description, REFERENCE; local declarative adaptation | material asset compiler -> AuthoringApi | Range/unit/override/reset/history proven; Android/C++ editor OPEN |
| Surface/texture/atlas/lighting | Effekseer texture sampling / existing SOLUM contract, REUSE | MaterialDefinition.withSurfaceBinding -> Filament | Atomic canonical compile proven; new library presets need their own native review |
| Density RGB/remap | Effekseer RGBA sampling/gradient, REFERENCE + existing SOLUM RGB shader REUSE | material features -> existing shaders | Earlier RGB native evidence retained; new HDR master is not a new native proof |
| Age color | Effekseer ParticleTime distinction, REFERENCE | SolumVfxColorSource.sample(ageNormalized) | HDR gradient + canonical binding supported; no global-time substitution |
| Flow/UV panning | Effekseer Panner, REFERENCE | MaterialFeatureSet.flow -> presenter vfxTime uniform | Existing flow execution retained; rev3 master adds missing FLOW dependency |
| Erosion/dissolve | Existing shader erosionCoverage, REUSE | erosionMask + normalized/source dissolve -> shader | Native master rev2 scale edit1596pixels, reset0; threshold0 intentionally bypasses mask |
| LifetimeCurve | Effekseer particle-time/fade separation, REFERENCE + existing SOLUM source REUSE | material.source CURVE_OVER_LIFETIME | New master function preserves exact keys/gain/domain and matches direct canonical document; new source-specific native/UX proof pending |
| CustomData | Effekseer CustomData1/2 typed float channels, REFERENCE | No general arbitrary per-particle float4 material binding proven | OPEN; current color/age/size bindings are not full CustomData parity |
| Fresnel / soft depth | Effekseer Fresnel/DepthFade, REFERENCE | No confirmed public authoring -> physical SOLUM consumer for these new controls | OPEN; don't expose decorative no-op knobs or fake volume |

Pinned Effekseer reference: 82b37081a302b9f9eff0bf14dc6c845fca8c3c54,
efkMat.Parameters.h (UV/Panner1437, ParticleTime1632, CustomData1832/1876,
Fresnel1920, Gradient2086 onward). MIT source study; no runtime source copied.
The new three material masters reuse existing catalogued EffectMaterials CC0
resources pinned at8bf8edfedb51ac09af3d4cf788cb81746ea75a82; resource hash/type/color
space admission remains owned by SolumVfxResourceCatalog and recipe compiler.
No effect-name runtime branches. These are material starting points, not finished
smoke/fire/energy art. Advanced custom particle data, soft intersections and native
editor integration remain visible work, not silently discarded requirements.

## Finished donor example: bounded structural study

Effekseer pin82b37081a302b9f9eff0bf14dc6c845fca8c3c54,
Release/Sample/01_Pierre01/Flame.efkproj (204648 bytes), REFERENCE ONLY.
Downloaded XML lives in the same runtime donor_research/effekseer directory.
No donor textures/meshes redistributed; sample-specific asset licenses not assumed.
It contains52nodes, eight unique texture paths and three explicit distortion nodes.
Main/Finish are distinct phase groups; nested FireGenerator -> FireEmitter ->
FireVariation combines staggered generation, lifetime variation25..35frames,
orientation variation, scale easing, fade-in10frames/fade-out30frames and a
dedicated flame texture. Separate HeatHaze/Light/Halo/Smoke roles surround it.
Numeric enum values are not mapped by guess; this is not an Effekseer translator.

Actionable design consequence: material parameters alone are not a flame. Shared
material functions need coordinated emitter phase/fades, spatial orientation and
different resource roles. More brightness or more identical cards cannot replace
those dependencies. Reuse current SOLUM layer/curve/event owners for this, not
branches on effect names. Distortion remains an explicit unavailable capability;
do not pretend that UV flow is scene refraction.

### LifetimeCurve contract

Cold material parameter type `curve`: unit `unitless` or `linear_hdr`, explicit
min/max, default `{domain:"NORMALIZED_LIFETIME",times:[0,...,1],values:[...]}`.
2..256 strictly ordered exact-time keys, finite bounded values. Function inputs
`{field,curve:{parameter:id},gain}` lower to the EXISTING `material.source`
CURVE_OVER_LIFETIME command. Only opacity/dissolve/edgeSoftness/emissive targets;
gain is dimensionless, resulting values are checked against target range.
Seconds/global/effect time are not silently interpreted as normalized life.
This introduces no particle evaluator, shader, or new hot Java numerical code.
17 scoped material/Graph tests PASS28.907s after this addition; 40-test regression
PASS81.123s predates the two new curve tests (do not sum overlapping counts).
No curve-capable product UI claimed: external technical Inspector explicitly
declines an ordinary text control for curve objects; native C++ UI remains OPEN.
