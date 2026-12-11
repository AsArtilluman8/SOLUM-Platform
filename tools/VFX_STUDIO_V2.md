# VFX Studio V2 — shared capability map

Contract: Download/SOLUM_VFX_STUDIO_V2_PLAN_RU.txt, baseline6. Native authoring
V1 and its evidence are reused, not reimplemented. This map is not a readiness
percentage for all Niagara. UNKNOWN is not a confirmed missing implementation.

## Shared spatial shell and erosion authoring

`vfx_mesh_shapes.py --shape shell` produces ordinary immutable SVXMESH2
resources for open Y-up tubes/cones/funnels from a radius profile. This is a
surface, NOT a density volume/fluid simulation. Axis is local +Y; height spans
0..height metres. UV U goes around the circumference, V is normalized height.
Profile2..32 strictly increasing [height0..1,radiusFactor0..4] keys with exact
endpoints0/1; breakpoints become actual mesh rows, no missed narrow shape key.
Twist bakes a helical UV seam, not a runtime vortex force. Winding is outward;
normals agree; the duplicated circumference seam has exact coincident positions.
Poles skip only true degenerate faces. Unresolved twist, float32 collapse,
nonfinite slopes and49152index budget overflow reject before publication.
3..128radial segments,1..64axial segments; radius/height0.01..100m.
No caps are invented. Existing default arc output remains byte-identical;
shape-inapplicable CLI arguments reject rather than silently disappearing.

`material.erosion(id,mask,scale_u,scale_v,scroll_u,scroll_v,invert)` exposes
existing MaterialDefinition.withContract + actual shader erosionCoverage.
Scale0.01..64, scroll[-8,8]UV/s, explicit boolean inversion. The compiler still
requires a verified executable LINEAR_DATA MASK (or explicit none). Atlas policy,
lighting, feature channels, emission mode, color/scalar sources and other state
are retained; one canonical material transaction owns Undo/Redo/save/reopen.
The previously exposed dissolve/edgeSoftness curves control the threshold and
edge shape; this command only configures how the mask is sampled.

Existing MESH_AXIS_SCALE_OVER_LIFETIME, ANGULAR_VELOCITY and source curves execute
the resource without renderer branches. Important existing low-level contract:
MESH_AXIS_SCALE module source slots retain Niagara/UE-axis order; for a Y-up
resource the executor maps local X/Y/Z from module Y/Z/X. A future friendly
local-axis authoring command must adapt this in AuthoringApi, not alter imported
source semantics or add per-effect axis swaps. This is a discoverability/authoring
gap, NOT grounds to rewrite the source-parity executor.

The new spatial capability fixture is `_work/vfx_studio_v2_shell_collection`:
profiled931vertex shell +98vertex flat ring +18sparks, all authored by ordinary
commands. `slash` remains only the existing diagnostic harness slot, not the
effect implementation. Native phase/multi-view proof and paired erosion control
are separate from final user quality. It is still a prototype; coarse bands and
raw trail texture do not constitute a premium/AAA claim.

Native proof: `_work/vfx_studio_v2_shell_gpu` captured6phases/views,2actual
world-basis indexed meshes/1029vertices/5472indices,2angular instances and1axis
scale instance; end0assignments,scene restore0/environment restored true.
Paired `_work/vfx_studio_v2_shell_no_erosion_gpu` at0.980000317s/component and
1.015000343s/material time differs ONLY in layer.0.material.erosionMask (apart
from revisions); same APK/native/compiled identities,3649pixels>8RGB changed.
The comparison proves erosion execution, not premium realism. Runtime source
math/shaders/backend unchanged. Evidence: runtime vfx_studio_v2/spatial_sources_evidence.json.

## Function-first source authoring (not graph polish)

The existing API/runtime could sample time-varying sources, but cold module and
material commands only authored constants. New shared commands expose the SAME
immutable sources; they add no particle interpreter, shader or render branch:

- `module.source(id,module_id,slot,kind,...)` replaces exactly one of
  `x/y/z/value`, retaining type/stage/enabled/collision/other slots.
- `material.source(id,field,kind,...)` targets existing `opacity`, `emissive`,
  `dissolve`, `edgeSoftness`, `uvScroll` sources.
- `layer.size_source(id,kind,...)` authors the existing layer size source.
- `material.gradient(id,start=[r,g,b,a],end=[r,g,b,a])` exposes lifetime color,
  RGB0..64 and alpha0..1. Scalar emission remains independent.

Kinds and exact fields (unrelated fields reject rather than disappear):
`CONSTANT(value)`, `RANDOM_RANGE(min,max)`, `NOISE(min,max,frequency)`,
`SIMPLE_FORMULA(formula,scale,bias,frequency)`,
`CURVE_OVER_LIFETIME(times,values,interpolation=LINEAR,arrive?,leave?)`.
Curves have2..256 strictly increasing keys with exact endpoints0/1; LINEAR,
CONSTANT or CUBIC applies per segment. CUBIC requires explicit paired tangent
arrays of the same length; other interpolation modes reject unused tangents.
Existing finiteNormalized admission also checks cubic interior extrema for
float overflow BEFORE ParameterSource factories can sanitize preview samples.
Exact key times/tangents are stored in canonical SolumCurveAssetV1; no gesture
smoothing or four-key resampling occurs. Ranges must be ordered, frequency>=0,
all numeric values finite. Existing compiler target constraints remain: e.g.
SPAWN_RATE still requires a constant rate. Unbound native-curve/event/world/
parameter-reference kinds are NOT exposed by these commands.

Example (ordinary command, not generated implementation code):
`{"op":"module.source","id":"sparks","module_id":"launch","slot":"x",
"kind":"RANDOM_RANGE","min":-2,"max":2}`.

Another confirmed gap: a new additive layer could not bind an alpha smoke
texture using texture-only commands. `material.surface(id,texture,columns,rows,
blend,lighting,lighting_emission)` now builds one immutable candidate with
coupled texture/blend/lighting inputs and submits ONE existing API transaction.
Other material fields are retained; matching mask stays owned by AuthoringApi.
Columns/rows1..16, lighting emission0..64, existing BlendMode/LightingMode enums.
Unsupported resource/blend combinations still reject; no automatic shader
substitution or import/source-program safety bypass. `withSurfaceBinding` is a
cold immutable copy helper on MaterialDefinition, not new runtime math.

The bounded command-clone tool accepts these edits and refreshes actual layer
metadata after adding/removing layers. CLI/host proof is not visual acceptance;
native phase evidence and subsequent user verdict remain separate gates.

## Temporal authoring and bounded capture

`vfx_studio_command_control.py` clones bounded native studio fixtures and submits
ordinary editing commands to the same API/compiler, then saves/reopens. Original
files are hashed and retained; no effect-name renderer or preset dispatcher.
Transport operations/create/save/undo are not accepted as edit payloads. Resource
packs remain owned by the existing project resource API.

`--studio-samples` on the existing GPU runner accepts a JSON array of
`id/effect/view/frames`:1..12samples,1..120steps each,total<=720; names are
bounded uppercase IDs, fixed effect/view enums, no path interpolation. Native
probe revalidates. Default9views stay unchanged; explicit phases have distinct
`STUDIO_TEMPORAL_REVIEW_CAPTURED`, not spatial/quality completion. Actual native
identity, frame count and component age are independently checked. Selected
material clock is observed once per capture through the probe's existing
diagnostic reflection pattern; not a new clock/production API/per-frame readback.

`_work/vfx_studio_v2_slash_pulse_control` uses the existing98vertex/282index
pitched/profiled mesh. Ordinary lifetime.38s,budget1,angular-6rad/s,startyaw.9rad,
velocity(0,.4,-1),canonical scale/opacity curves. Native7phase/views verified
rise/peak/fade/end; end has0material assignments and0pixels differing>8RGB,
but background differs up to2RGB, not byte-identical. Per-window max_quads
includes earlier simulation steps: do NOT misreport it as last-frame population.

Shared cold-tool gap fixed: `material.flow_velocity(id,u,v)` edits existing
MaterialFeatureSet flowSpeedU/V, bounds[-8,8]UV/s, retaining other channels/mode.
Graph FLOW Channel accepts paired `flow_speed_u/flow_speed_v`, rejects partial,
out-of-range or non-FLOW use. No runtime/schema/shader numeric implementation
changed. API remains sole material owner; Undo/Redo and exact field retention
tested. Capabilities expose units/bounds.

`_work/vfx_studio_v2_slash_detail_control` adds only opacity noise/flow inputs to
the same pulse. Native counterpart `_work/vfx_studio_v2_slash_detail_gpu` ran
same7phase/views: striation visible, native ages/assignments/restore verified,
geometry/motion retained and other2effect documents byte-identical. Still a
regular cyan crescent, not AAA/user acceptance. Evidence:
runtime `vfx_studio_v2/temporal_evidence.json`; Download latest/SLASH_PHASES_20261017.
39affected testsPASS this pass (CLI13,Graph13,commandcontrol2,runner11).

Native hardware Reel recording is connected: `--studio ... --record
--studio-evidence <smoke-run> <fire-run> <slash-run>`. Exact per-project file maps,
native build/material identities,3native view hashes/restoration are admitted
from existing keyframes; no repeated still run. Each clip is384sq/180frames/3s,
one Engine/View/presenter, actual orbit+camera basis published each frame, no
video-frame readbacks/PNG montage. Surface codec queue4,120second deadline,
45C battery guard sampled5seconds. Each MP4 gets ffprobe count/clock checks and
full ffmpeg decode. `--studio-record-effects smoke` can correct only that shot.
This does not add a renderer or change effect data to fit the camera.

Output: Download/SOLUM_VFX_STUDIO_V2_VIDEOS/{SMOKE,FIRE,SLASH}_NATIVE_ORBIT.mp4.
Smoke uses the corrected camera radius11.2m/look2.1m/eye3.6m to fit late growth;
fire/slash from the original successful run are preserved, not regenerated.
Slash explicitly repeats3events at1second intervals; smoke/fire are continuous.
Selected decoded frames reviewed; still prototype cards/crescent, not AAA.
Finite diagnostic plane is not a finished scene. Native restoration and complete
decodePASS,maxbattery42.8C;60Hz is capture clock, NOT measured real-time FPS.
Evidence runtime vfx_studio_v2/video_evidence.json;13runner testsPASS.

These are diagnostic V2 videos until user quality gate, not automatic V02/V05
closure. Missing soft-intersection/no-bloom/point-light-only proofs stay explicit.
V03 warm update/lifetime and Graph revision/SHA bridge are now independently
proven by runtime vfx_studio_v2/native_bridge_evidence.json. This is bounded
on-demand native rendering, not continuous Play/Loop/Seek or production APK.
Current priority is function-first authoring/material/spatial quality; mobile/
novice workflows and final cost/quality gates remain V04/V06 work.

## Opt-in density RGB material ramp

`MaterialFeatureSet.emissionMode` owns this intent. `SCALAR` is the unchanged
default: each of the three shaders retains its original red-channel luminance
formula. `DENSITY_RGB` samples the existing emissive sampler's RGB at
`(0.5,clamp(density,0,1))`, then interpolates white→RGB with strength/4.
The texture sampler performs the resource-declared color decoding; owned LUTs
from `vfx_color_ramp.py` are linear data, not sRGB swatches. No additional
sampler, per-particle CPU loop, renderer or clock is introduced.

For authored energy RGBA/red-density, RGB lookup uses remapped density before
particle alpha/erosion; fading does not masquerade as a change in temperature.
Existing tint/HDR/emission and opacity remain independent multiplicative inputs.
This is an artistic radiance palette, NOT measured black-body temperature,
fluid dynamics, lighting/volume reconstruction or proof of realistic fire.

Canonical command: `material.emission_mode(id,mode=SCALAR|DENSITY_RGB)` after
binding a valid nonempty EMISSIVE channel with positive strength. Channel edits
preserve mode; disabling its required sampler while RGB remains active rejects
atomically. Source material kernels and DECAL_HOOK reject this unsupported mode.
Graph `Channel(channel=EMISSIVE,emission_mode=DENSITY_RGB)` lowers through these
same commands; other channels/unknown modes reject with node identity.

Persistence: old SCALAR-only documents keep exact `authoring/v1` encoding and
the old presentation JSON. Documents using RGB use explicit `authoring/v2`,
with an emissionMode field for EVERY layer. Missing/unknown fields reject;
v2 containing only SCALAR is noncanonical and rejects. No optional guessing of
old document fields, no preset reconstruction. New reader loads v1 and v2;
an old reader correctly rejects v2 instead of silently losing color behavior.

`vfx_color_ramp.py` is a cold bounded16x256 linear-RGB LUT generator,2..16
strictly ordered [density,R,G,B] keys, RGBA8, no HDR/profile inference. Existing
resource registration/manifests own import. `vfx_studio_material_control.py`
can prepare opt-in scalar/RGB controls without replacing originals. Device
runner/probe now honor each project's declared pack rather than only slash's
pack. The native catalogue scope is deactivated after its draws; GPU caches
remain owned by the single presenter until its final release.

Legacy device regression: `_work/vfx_studio_v2_legacy_rgb_shader_gpu` matched
ALL11PNG files byte-for-byte against `mesh_profile_gpu`, including9effectviews
and baseline/restore. Battery41.7→42.3C, capture384sq; performance NOT_MEASURED.
RGB control `_work/vfx_studio_v2_emission_rgb_gpu` vs scalar control with the
SAME linear LUT changed only3fireviews; other8PNG byte-identical,restore0.
All3views inspected: clearer orange/red density separation, still soft cards.
Runtime `vfx_studio_v2/density_rgb_evidence.json` records bounds/hashes/context.
Legacy parity is not a spatial/AAA quality acceptance.

## Fixture lighting control (not a production environment change)

The prior fixture had100000luxSUN but no IndirectLight and an unlit floor.
The same GPU runner supports opt-in `--studio-lit-receiver` and independently
`--studio-ambient-lux 0..100000`. These affect only the diagnostic scene, not
effect documents/population/shaders and not the production environment owner.
The matte lit floor requires a tangent frame; ReceiverPlane supplies a unit
Rx(-pi/2) quaternion (+Z local normal → +Y world) only when required by material.
Ambient uses existing public Filament1bandSH, not a new renderer/sky/solver.
Prior environment is restored and owned IndirectLight destroyed in finally;
native binding/restoration flags are independently checked by the runner.

Actual Mali runs `vfx_studio_v2_lit_receiver_gpu` (ambient0) and
`vfx_studio_v2_ambient_control_gpu` (ambient18000) used byte-identical effect
input maps. Both restore0/environment_restored=true. All3ambient smoke views
reviewed: near-black rear becomes legible without a particle/material edit.
Upper384x170ROI (excluding all floor pixels in these views) changed
10162/8911/6455pixels by>8RGB. Battery43.3→43.3 and43.6→43.5C, not SoC/FPS proof.
See runtime `vfx_studio_v2/lighting_evidence.json`. Constant SH is controlled
verification, not UDS. Fire point-light contribution has not been independently
isolated from SUN. Density/parallax/temporal quality and final videos stay open.

RGB→SCALAR graph/control edits switch mode BEFORE clearing its required sampler;
RGB entry binds the sampler first. Real Graph→API and control save/reopen tests
cover disabling the ramp and returning to v1. Current scoped suite38testsPASS;
the latest affected Graph12/control2/runner9PASS. No APK/nativebuild.

## V01 decisions and execution queue

| ID / requirement | Current source truth | Decision / owner / closure |
|---|---|---|
| M01 layered editable masks, feather/opacity/invert | Image cooker has key/alpha/contour, no general mask stack | ADAPT EffectCraft masks.rs composition semantics as bounded cold resource cook; existing ProjectResources/catalog consumes output; exact numeric/edge tests then GPU material proof |
| M02 noise/distortion/gradient materials | Existing material features include opacity/emissive/remap/normal/flow and erosion; not arbitrary shader graph | REUSE first; resource tool may adapt selected fBm/noise, not whole compositor; verify actual shader channel use and palette/linear data |
| S01 smoke lighting and depth integration | lit-smoke shader uses lit cards/normal map; no V2 orbit/occlusion proof | UNASSESSED visual adequacy; same presenter with orbit and lit receiver, no claim of density volume; if it fails, capture exact boundary before choosing representation |
| S02 genuine density volume | Compiler rejects VOLUME_HOOK; MESH_SURFACE/MESH_VOLUME_SDF emissions also reject | CONFIRMED_GAP; do not expose as working graph nodes. Choose bounded volume implementation only if S01 cannot meet agreed spatial gate; not full fluid simulator by default |
| F01 fire/embers coherent spatial motion | 3D emission/velocity/forces/stateful execution exist; COHERENT_ADVECTION+stateful explicitly rejects | REUSE compatible stages; assess combinations as a batch. Missing shared motion behavior belongs current runtime/native computation, not preset-name branches |
| T01 slash trajectory and thickness | Indexed meshes, mesh velocity frame, line/ribbon profiles and linked-particle tube exist | REUSE generic geometry/history, generate authored mesh/path data if needed; verify side/rear view, winding and temporal continuity; no special slash renderer |
| P01 editable controls | Existing API/modules/curve/scalar/resource document and Undo/revisions | REUSE canonical commands; explicit ranges/units/time/space and expose only executed controls |
| P02 professional mesh/emission commands | API has mesh resources/renderer/shape, but V1 CLI omitted them; per-layer count/lifetime/radius editor missing | IMPLEMENT thin existing-owner CLI adapters, native-only atomic spawn-parameters API; compiler retains population budget authority; test exact save/reopen/reject/history |
| G01 typed VFX graph | No generic authored graph compiler in V1; imported UE graph reader is not that compiler | IMPLEMENT cold graph model/compiler lowering to existing Recipe/System; node/pin errors, cycle/type/limit checks; preserve one canonical effect document with authoring metadata |
| G02 graph editor interaction | No V1 graphical editor; Platform lists imnodes | CANDIDATE imnodes for UI building blocks, MIT pinned; validate fit before integration. A browser/technical editor is allowed before APK but must edit live graph and invoke canonical compilation, not fake screenshot |
| U01 three user workflows | Headless canonical CLI and image/video/gesture tools already work | REUSE and add bounded guided workflow + professional controls. User intent and technical parameters map to same values/graph. Expose plan vs executed status; unsupported explicit |
| A01 agent/MCP boundary | JSON commands/capabilities/errors exist; full MCP out of V1 | REUSE command dispatch, prepare thin adapter contract; no independent MCP semantic engine/server deployment requirement |
| Q01 visual/resource/cost proof | V1 limited style examples; no V2 quality or cost result | Existing bounded GPU/reel tooling; keyframes first, orbit/motion, no-bloom control, short clips, actual graph capture, target timings with resolution/quality/thermal/sample context, USER final visual gate |

Dependency queue (coherent bundles, not one-reject-at-a-time):
1. M01+M02 cold resources/material control; independent negatives and provenance.
2. S01+F01+T01 spatial execution/material/temporal assessment for all3effects,
   classify shared confirmed gaps vs unassessed. Address common causes in owners.
3. G01+P01 graph/data semantics, then G02 live editor. Graph compiles cold;
   do not traverse UI nodes every particle/frame or duplicate existing runtime.
4. U01+A01 common workflow surface; V05 example quality, V06 end-to-end gates.

V02/V03 can progress independently where dependencies are proven, but no silent
scope substitution. A beautiful static card does not close spatial gates. Shapes
made of crossed cards must not be labelled true density volumes.

## Donor decisions (source pinned, not README feature counts)

EffectCraft commit `8f02f52a44a4b1ea807d8824b92301b96f896a06`:
- `crates/render/src/masks.rs`: full mask combine/coverage flow read. Add uses
  a+c-a*c; subtract a*(1-c); intersect a*c; lighten/darken max/min; difference
  abs(a-c). First subtract starts1; first intersect/darken behave as Add.
  Inversion precedes opacity; expansion/feather precede mask combination.
- ADAPT these bounded cold algorithms/data semantics, not EvalCtx/Layer/renderer.
  Path rasterization depends on craft path/raster and project/keyframe state;
  importing the file wholesale would pull unrelated composition ownership.
- `crates/effects/src/noise.rs` fractional fBm entry reviewed only: candidate,
  NOT imported/noise parity claimed. Grain/color/filter subsystem not needed.
- MIT license and NOTICE read. Preserve attribution in adapted module, keep
  source commit/path/algorithm notes. No fonts/icons/brand/bundled assets copied.

imnodes commit `eb36902c892548ef94f88f51ad7e7c9c7058a71c`:
- MIT license read, author Johann Muszynski. UI candidate, not linked/adapted yet.
- A pin/link widget library does not implement graph types, execution or undo.

## Architectural invariants

AuthoringApi -> Recipe/System -> Compiler -> Runtime -> Filament is unchanged.
Simple/graph/agent modes share document IDs/revisions and transactions. Domain
graphs (VFX/gameplay/material) can share type/command/editor foundations, not
silently run arbitrary gameplay code in the particle tick. New hot numeric work
prefers existing C++/native owner; cold Python cook and authoring Java allowed.
No APK/UE/ML/full Niagara work. No second renderer or external compositor output
presented as engine execution. Capture fps is not measured realtime fps.

## V01 closure

Map is complete for this bounded mission: each known requirement has source
truth, classification, owner/decision and closure; unknowns remain explicit.
This closes planning only, not V02 spatial capabilities or V05 aesthetics.

## Initial implemented shared bundles

M01: `vfx_mask_stack.py` adapts the pinned compositing formulas in bounded
linear float coverage, then floor-to-u8. Raster Gaussian feather is explicitly
Pillow processing, not identical to donor's vector-path feather/expansion.
No expression evaluation from user strings. At most16layers/1Mpx/16MiB encoded
input, project-confined PNG8 gray masks, unknown profiles/keys/controls reject.
Inputs/manifests hashed and reverified before the existing image-cook publication.
`vfx_prepare_image.py ... --mask-stack stack.json` multiplies original alpha;
output still uses existing texture/mask/contour/provenance format and catalogue.
MIT notice in `third_party/notices/effectcraft_masks_MIT.txt`.

M01 actual Mali proof: `_work/vfx_studio_v2_mask_gpu/run_receipt.json`, production
material, PNG resource and erosion controls, atlas and restore. This uses the
V1 final compiled runtime (unchanged resource executor); a later cold authoring
API addition does not retroactively certify that new API on GPU.

P02 commands: `resource.mesh(path,alias,max_vertices,max_indices,basis)`,
`layer.resources(id,mesh,mask)`, `layer.renderer(id,renderer)`,
`layer.spawn(id,shape)`, `layer.emission(id,budget,lifetime,radius)`.
All edits use AuthoringApi/compiler and history, never direct renderer writes.
Population must be positive; disable a layer explicitly rather than relying on
legacy zero-population behavior. Lifetime/radius are seconds/metres, finite,
positive/nonnegative respectively; source-derived VM/recorded edit rejected.
Unsupported renderers and compiler budget rejects do not mutate the document.
`vfx_mesh_shapes.py` creates general bent/twisted arc ribbon SVXMESH2 geometry,
not an effect-specific runtime. Numeric winding/normals/3D/indices are tested;
physical spatial quality remains UNASSESSED until the next camera review.

## Initial spatial review and confirmed material cause

`_work/vfx_studio_v2_spatial_review`: all9front/side/back frames reviewed,
not final-quality accepted. Mesh slash physically emitted98vertices/288indices
in world basis, but is artistically thin/weak. Fire remains a soft card mass.
Smoke had repeated ring/spiral lighting, not a convincing volumetric plume.
Detailed current findings: runtime `vfx_studio_v2/spatial_review.json`.

Normal-only control: `_work/vfx_studio_v2_normal_control_gpu`. The smoke default
was using the decorative spiral `effekseer_cc0.normal03`, unrelated to its density.
Disabling only NORMAL via the canonical command removed the spiral relief;
fire/slash6frames and baseline/restore remained byte-identical. Smoke changed
1285/1351/277pixels above8RGB for front/side/back. This confirms wrong default
resource selection, not a missing curve/dynamics operator. Default smoke body
and wisp now normal=none/0; explicit matched artist normal maps still supported.
Do not claim remaining lighting/volume issues solved by this patch.

General `material.channel(id,channel,resource,strength)` edits one of OPACITY,
EMISSIVE, ALPHA_REMAP, NORMAL, FLOW, retaining all others through the old API.
Unsupported channel/binding rejects atomically. Tested undo/redo and exact field
diff; codec/persistence9preset and4Hero host contracts remain PASS.

V03/V04 acceptance must include useful live editing, not only static graph art:
source operations/units/stages explicit; no javac/engine rebuild per slider;
bounded history per gesture and an explicit tested restart/live-update policy.
Do not invent a second particle runtime to make the editor preview respond.

## V03 typed graph and technical editor (in progress)

`vfx_graph.py` is a cold typed compiler, not a particle interpreter. Root refers
to a hash-bound immutable native snapshot; graph source lowers to existing
AuthoringApi commands and the existing native document compiler. Shared node
catalogue defines pin types/units. Size (metres) and MeshScale (unitless) are
distinct; downstream canonical renderer inspection verifies their compatibility.
Curve domains, module/event bindings, resource hashes, cycles, duplicate writers,
disabled draft nodes, input paths and bounded JSON are checked explicitly.

Motion inputs on Velocity/Position/Drag accept Number or Curve with matching
units. A normalized-lifetime Curve lowers to the existing module.source command
after module creation/replacement; normalized path is rejected here. Values use
the authored min/max mapping, with no smoothing or new interpolator. The module's
existing execution stage remains authoritative: an initialize-only position or
velocity module does not become an update module merely by binding a curve.
This is shared authoring coverage, not a new simulator or full module-stack UI.
Drag curves reject negative effective values. Constant command output is retained.

Velocity/Position/Drag also accept a `params.sources` map keyed by their numeric
slots (`x/y/z` or `value`). Each slot uses either one graph input OR one inline
canonical source, never both. Inline CONSTANT/RANDOM_RANGE/NOISE/SIMPLE_FORMULA/
CURVE_OVER_LIFETIME descriptors lower to existing `module.source` commands.
They let a future stack Inspector edit parameters without creating Number nodes.
Units are inherited from the target slot; input pin units remain checked.
`catalogue()` exposes `inline_source` and available source descriptor fields;
`required=false` on these pins means an inline alternative, not a silent default.
Schema/finite/bounded-array guards are cold graph validation; exact curve,
formula/range and module constraints stay in the existing CLI/API/compiler.
No new source evaluator or runtime document format. Native preview execution for
these newly reachable bindings still needs target evidence; host round-trip alone
does not prove visible motion or full Studio readiness.

The same inline descriptor admission is shared by Size/MeshScale/Opacity.
Size/MeshScale lower to `layer.size_source`, Opacity to `material.source`;
renderer quantity checks still distinguish metres from dimensionless mesh scale.
Exact inline curves retain interpolation/tangents through the existing API.
RibbonWidth keeps its path-domain profile contract and is not silently converted
to a lifetime parameter. This is functional authoring coverage, not a UI redesign.

Module-stack commands share the existing AuthoringApi: `module.enabled` preserves
the module ID/stage/type, all four exact sources and collision fields;
`module.move` is an adjacent +/-1 edit through moveModule, with canonical compiler
phase-order validation. Existing add/set/remove/source commands remain unchanged.
`inspect.layers[].module_stack` returns ordered stable IDs, stages, types,
enabled state and source kinds (configuration, NOT native execution evidence).
It intentionally does not approximate exact curves into four UI sample values.
Velocity/Position/Drag `params.module_enabled=false` mutes the resulting module
without deleting its graph definition or confusing this with `node.enabled`.
This is the common functional command/projection base, not a finished arbitrary
module-stack Inspector or an atomic whole-stack replacement implementation.

`vfx_graph_session.py` owns source/history/revisions and immutable derived output.
Invalid edits preserve previous output; layout-only edits do not relaunch Java.
Save/reopen uses project-confined paths, atomic publication and external-file
conflict checks. No change to V1 native document format or import restrictions.

`python tools/vfx_graph_editor.py --project <existing-project-directory>` opens
the technical editor at `http://127.0.0.1:8765` (server runs until interrupted).
This is real editable HTML/SVG, not an image mockup. Nodes/links/JSON parameters,
typed catalogue, Apply/Undo/Redo/Save/Reopen use GraphSession; no JS simulation.
Loopback Host/Origin checks, bounded JSON and a restrictive CSP are required.
The parameter inspector is technical, NOT the final novice workflow (V04).
Native preview is explicitly NOT_RENDERED until a matching Filament execution
receipt is connected. UI screenshot/tests do not close V03 or V06. No Chromium
video pipeline is needed or permitted just to inspect this UI.

Native snapshots are now optionally connected with `--native-proof` pointing to
`_work/vfx_studio_v2_graph_gpu/graph_execution_receipt.json` and `--project` /
`--graph` selecting a matching prepared graph. `vfx_graph_preview.py` validates
downstream receipt/frame hashes and the exact derived native document identity.
It shows fixed-state FRONT/SIDE/BACK snapshots, explicitly NOT live. A changed
native document hides the old image as STALE; Undo to the exact captured document
can restore it. Drafts also hide snapshots. No engine process is started per UI
request. Warm interactive native update/capture scheduling remains open.

Proof: `vfx_studio_graph_fixture.py` generated all3review projects via Graph;
existing GPU runner captured9views/restore0. Its `--verify` binds source graph,
recompiled native output, admitted input hashes, native assignments and output
image hashes. This is execution evidence, not visual parity or final quality.

Slash orientation control: `vfx_studio_mesh_control.py` plus generic cold
`arc_ribbon(pitch=...)` changed only baked orientation. Zero pitch matches old
resource bytes. All6unchanged smoke/fire frames and baseline/restore matched
byte-for-byte. Pitch1.15radians restored a connected visible arc in all3views:
weak original silhouette was edge-on authored geometry, not an unknown normal
feature. Remaining plain arch shape/material/timing are not final slash quality.
