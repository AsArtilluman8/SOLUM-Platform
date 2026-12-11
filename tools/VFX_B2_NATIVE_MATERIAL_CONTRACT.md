# B2-1 native authored material boundary

The active mission/report owns acceptance,not this contract. B1 source kernels,
native02,StageExecution/GpuProgramme/Filament backend are reused unchanged.

One supported live-edit profile:one admitted SOURCE native MESH layer,unlit
authored material,verified texture/UV/color/straight alpha. Lit,particle clocks,
atlas playback,dynamic material attributes,distortion and recorded streams are
not silently admitted by this slice.

`MaterialProgram` is the existing immutable descriptor/resource identity owner.
`FilamentAuthoredMaterialPrograms` owns compiled Filament programs;presenter owns
instances and texture leases. All descriptor/texture hashes and interpretations
are verified before GPU creation or an edit. Native validates required vertex
attributes against the actual mesh ports;no missing-attribute fallback is added.

`HeroComponentResources.updateAuthoredMaterialParameters(compiled)` is a cold
Filament-owner-thread transaction after native component preparation. Candidate
data comes from the existing AuthoringApi/RecipeCompiler,not direct renderer
uniform edits. Keep the same component lifecycle/event identity;do not Activate
or reset for a scalar edit. The component adopts the candidate recipe only after
validation/publication. Existing native source/consumer/queued inputs survive.

Current restriction:all non-material canonical data must match exactly,excluding
revision counters. SOURCE bodies/projection/mesh are pinned independently by the
same application-selected cached Artifact. Canonical comparison copies omit only
SOURCE bodies already protected by that identity;they never execute. The existing
DocumentCodec wire retains exact float values;rounded display JSON is not proof.
Material shape may differ only in resource ID/revision. Program/source hashes,
texture IDs,samplers,render state and declared scalar names must match. Only their
finite scalar values change;the existing MaterialInstance is updated in place.
Other edits fail before publication. No texture/shader swap is faked as a scalar edit.

Both immutable descriptor resources and texture scope must remain valid for the
component lifetime. Release order remains children -> instances -> programs ->
texture owners;closing the project scope must follow backend/component release.
No per-particle Java state/readback,new renderer or parallel material runtime.

The technical fixture uses contiguous expanded quads. Its lookup row is integer
vertex ExecIndex/4,not a persistent particle ID. This frees genuine UV0 for the
texture,using existing native stage semantics. SOURCE Color is fetched from the
GPU producer. Existing B1 age/UniqueID offsets remain explicit diagnostic geometry,
not the donor's artistic appearance. TintR/G/B and Opacity are declared ordinary
offline material Parameter nodes,not effect-name branches in the renderer.

Scoped tooling:
`prepare_vfx_b2_material.py` reuses verified B1 data and a provenance-backed SOLUM
texture,compiles one existing material graph and derives a scalar-only instance.
`check_vfx_b1_app.py --java-only --output ... --reuse-native-from ...` compiles
current Java closure while checking unchanged native source/object hashes.
`run_vfx_b1_app.py --material --component --attempt N` runs the ordinary app path.
Run all work through the existing bounded one-child/one-CPU guard;no inherited B1
memory exception. A newly authorized B2-only exception was temporary and restored
byte-identically at owner STOP. No APK install or Filament rebuild is necessary.

Required target evidence:spawn/update/death,texture/UV/alpha,authoring A->B->A
image control without a source step,retained native stage-set identity,negative
resource/binding/profile/non-scalar edits,reset/release/scope restoration.
PNG capture/readback is diagnostic framebuffer data,not Java particle readback.
These controls do not prove AAA quality,all materials,zero global memory leaks,
performance/FPS or completion of C4/111.

2026-11-08 runtime acceptance:target18 COMPONENT_TREE_MECHANICS_PASS Android/Vulkan.
Native3/3/0,scalar A->B->A changes64pixels then restores exactly without simulator
recreation;11lifecycle and project scope restoration PASS. Orthogonal sourceRGB/
alpha and textureRGB/alpha controls16 isolated early material max8/255 below
16/255 test threshold,not absent geometry/bindings. Observe retained curve's
visible peak and actual published projection sequence,not submission/guessed
delay. Sparse-texture centroid retains16/255 and>10visible-sample contract;
opaque100pixel-area assumption is not appropriate. Shader/curve/population and
expected displacement unchanged. No production/native patch was necessary.
Bounded mechanics,not full texture fidelity/AAA/B2-2. Old PRIVATE checkpoint
preserves implementation but predates accepted18/current tests;refresh pending.
