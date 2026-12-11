# B3 native sprite consumer

Active acceptance lives in CURRENT_MISSION/LAST_HANDOFF,not this contract.

## Owners and binding

`SolumVfxRecipe/System.Layer(renderer=SPRITE)` retains ordinary source bodies,
authoring compiler,ComponentTree and Filament material/resource ownership.
Application-selected `SourceGpuProgramme.Compiler` returns an immutable Artifact
with explicit `renderer=SPRITE`. Existing callers default to MESH. Sprite
admission requires4vertices/6indices per particle and complete current-view
bindings. Primitive mismatch or absent view keys fail before GPU creation.
Legacy Java sprite admission still requires its own SPRITE_SIZE;only trusted
native projection owns the new profile's size/facing. There is no Java mirror
or second clock/particle runtime/renderer.

`tools/vfx_native_sprite_projection.py` lowers an EXPLICIT float3 center and
quad-local base field into the existing C++ typed StageSource/StageExecution/
GpuProgramme consumer. It does not infer an asset's intended shape or evaluate
particles in Python. All per-vertex center/age/UV/color/billboard work runs on
GPU through the accepted native vertex port and Filament Scene.

The existing frame adapter publishes `SOLUM.View.RightWorld.X/Y/Z` and
`UpWorld.X/Y/Z` from the ACTUAL current forward/up (including roll). Local
variants use the inverse actual native owner linear transform(w=0),including
nonuniform scale;translation is never applied to vectors. Missing/collinear
camera axes and singular owners reject,not default to a fixed test plane.
Values enter the existing ordered pending-tick ring;they are per-view inputs,
not particle readback. Hot-path cost:bounded six scalar view resolves per layer;
no particle copies or JNI per vertex. No measured performance/FPS claim.

## Reused material/resources

B3 uses the existing unlit texture/UV/ParticleColor/alpha profile and immutable
resource identities. Parameter-only edits retain the existing native stage-set
and material instance. Lit/depth fade/distortion,atlas material ABI,dynamic0,
ribbon,chain and renderer sharing remain outside this profile. Sprite UVs may
be authored explicitly in the typed GPU projection;animated UV calculations
must read initial UV,not recursively overwrite current UV as their next input.

## Proof boundary

`_work/vfx_b3_sprite_20261108/presenter_03/{run.json,native.json}` proves actual
Android/Vulkan sprite mechanics:camera90degrees still visible,texture/color/
alpha,parameter A->B->A,spawn/update/death and11lifecycle checks. Host camera
transport11checks are distinct from that device evidence.

The benchmark preparation is NEW effect authoring using retained source
particle kernels and three ordinary ComponentTree instances in the same Scene.
It is not original Actor/asset visual parity or a new production asset format.
Its coarse controller fixture reuses the earlier public runtime contract;no
particle math runs in the benchmark harness. CC0 resources are verified against
the existing ResourceCatalog hashes and retained upstream license/provenance.
Actual image proof for each layer,material edit,tail death and release is
required;population counts alone do not certify visible layers or quality.
No AAA/111/Studio readiness or capture-FPS-as-runtime-FPS claim is allowed.

## First benchmark evidence

`_work/vfx_b3_benchmark_20261108/run_04` with `fixture_02` passes the full
bounded capture:three separately image-proven layers,material scalar edit with
exact restoration,no simulator reset,inactive native population zero and exact
background after release.48native512x512frames encode to2seconds at24capturefps.
This is not a measured device FPS. Agent inspected contact sheet/representative
frames;user artistic/AAA verdict remains separate.

Authored composition:core fire flipbook at0s,8fragments at~.04s,residual ring
at~.10s. Debris selects one of its2x2cells by stable integer UniqueID before
float UV conversion;it does not display four fragments per sprite. Ring size
uses the existing GPU scalar expression from particle age. Texture pixels are
unchanged,pinned CC0 resources. Old fixture/run03 remain historical,not current
quality acceptance. This is a simple energy impact candidate,not cinematic
realism or an identical recreation of a particular user reference video.

Known scope:screen-aligned single current view,axes snapshotted per accepted
component tick. Late-latched multiview/view-only updates without component
dispatch are not certified. Composite benchmark uses3ordinary components;
single editable Studio asset/graph/UI/MCP/save workflow is not certified here.
No full material/renderer family parity,unlimited density,sorting/soft depth,
lit smoke or performance claims are implied. Standard resource guard is restored
after authorized temporary runs;historical opt-in commands must not be reused.
