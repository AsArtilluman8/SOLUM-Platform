# B1: native population → linked mesh component

Status is in external CURRENT_MISSION; accepted app proof is
`_work/vfx_b1_app_20261108/presenter_15/{run.json,native.json}`.
This document describes the boundary, not product acceptance or AAA quality.

## Existing owners, not a second runtime

`SourceGpuBodyResources` remains the SOURCE current/initial/spawn/update/compaction
owner. No new particle equations or clock were added. `GpuProgramme` remains the
typed consumer execution owner. `GpuVertexPositionPort` still binds its output
to Filament. The normal StageExecution JNI `Component` owns the renderable.

`StageExecution.SourcePopulation` is an internal lifecycle/DTO adapter to native
resources, not a Java population simulator. It accepts already admitted SOURCE
spawn/update/compaction shaders and explicit cold seed plus exact field metadata.
This is NOT a new public importer or shader provenance verifier: the compiler /
source-capsule owner must establish source identity, descriptor ABI, units, space,
field semantics, and shader hashes before calling it.

The dedicated `prepareLinked` factory checks the consumer's existing ParticleInput
name/kind/width/slot/capacity declaration against producer metadata. The original
`prepare` retains `LINKED_SOURCE_COMPONENT_REQUIRED`; it never treats a particle
input as an ordinary local mesh attribute.

## Mesh domain and IDs

The first linked consumer is an explicitly expanded indexed mesh. Each population
capacity slot has one contiguous vertex block and triangle block. Cold checks on
both sides reject crossing indices, mismatched capacity and malformed topology.
Current limit: at most 4096 consumer vertices and 49152 indices, inherited from
the current stage port. This is not arbitrary large-population instancing.

Only `alive * verticesPerParticle` rows execute the linked consumer. Draw count is
`alive * indicesPerParticle`. Zero population publishes zero indices: seed and
stale dead-particle geometry must not render. Unlinked fixed-capacity programmes
keep their old capacity-or-paused dispatch contract.

Compaction row is a transient lookup, NOT stable particle ID. SOURCE current and
initial buffers and UniqueID semantics are unchanged. Authors must explicitly
read the source identity attributes where required. A linked shader that retains
history by compact row without identity handling is not certified by this slice.
Sprite facing, ribbons, arbitrary instancing and source material fidelity are not
silently supplied by the linked mesh API.

## Lifetime and synchronization

The JNI source handle and each linked Component share the native producer owner.
Component declaration/destruction order: renderable → vertex port → programme
(drain) → producer. Engine, Scene and MaterialInstance remain borrowed and must
outlive the component. Java prevents closing a source with live consumer children;
native shared ownership is retained as an additional safety boundary.

Source advance receives bounded spawn groups and 288-byte frame inputs, not
particle rows. It reuses the existing asynchronous eight-byte count readback.
Accepted source work is submitted with nonblocking `Engine.flush()` so polling
before the next render can progress; no `flushAndWait` in the steady step.
Cold construction/teardown may drain. Caller owns current/previous world inputs,
source tick and accepted sequence; rejected/backpressured steps are not consumed.

GPU consumer retains its existing small health readback and upload-slot
backpressure. Geometry is republished only when alive count changes, avoiding
redundant Filament geometry work when the population size is unchanged.

## Ordinary compiled-recipe and component integration

`SolumVfxSourceGpuProgramme.Compiler` is application-selected; imported data cannot
select a compiler. `Artifact` is immutable cold output, NOT execution permission.
The importer verifies original source/kernel hashes before constructing it.
`cachedCompiler` binds exact original Spawn/Update identities, bound-body hashes,
capacity and pinned SOURCE revision; a matching asset name is insufficient.
The canonical RecipeCompiler admits this output, verifies the projection mesh and
typed producer layout, and stores it in CompiledRecipe. AuthoringApi accepts the
same compiler configuration for ordinary commands/load/history. No second undo
or execution owner was added.

The existing backend owns ComponentTree, original source control stages, native
population and presenter children. A SourceGpuTick snapshots bounded committed
controller inputs, not particles. Native SourceGpuSpawnParameters retains spawn
policy. Eight pending source snapshots per layer preserve accepted order; an
unavailable producer does not consume/re-read a newer world snapshot. Source
simulation is NOT run through ConstructionTimeline. Provider replacement only
invalidates its SOURCE children, not unrelated authored construction stages.

The backend supplies the SAME actual SCS matrix to source inputs, projection
frame values and ENTITY render transform. A preview pose is not another owner.
WORLD output receives no second component translation. Raw SOURCE positions are
UE centimetres/Z-up; the trusted projection explicitly converts them to SOLUM
metres/Y-up, `(Y,Z,-X)*0.01`. Mesh base geometry is already canonical SOLUM.
`fixture_typed` additionally offsets by age and integer UniqueID for diagnosis;
those debug offsets are NOT a donor effect's artistic motion.

Current native SourceController module API is2 (base StageExecution API remains2).
Older/missing modules fail closed before creation. `sourceGpuPublishedParticles`
is the last completed native draw-domain count, not an in-flight population
snapshot, per-particle mirror or FPS counter.

## B1 acceptance and scope

`tools/check_vfx_b1.py`: actual C++ factory object and current Java factory closure
compile, portable topology contract. No GPU acceptance from these checks.
`tools/relink_vfx_b1.py`: reuse source-verified unchanged backend, only relink
checked changed object; no active library replacement and no fork rebuild.
`tools/run_vfx_b1_scene.py`: isolated Android `app_process` Scene control under the
existing live thermal/memory guard, not ordinary app publication. Failed attempts
are preserved in separate scene directories. No APK installation.

`tools/check_vfx_b1_app.py` compiles current C++/Java owners; unchanged native
objects may be reused only after their input/object hashes match.
`tools/run_vfx_b1_app.py --attempt N --component --native-revision 02 --fixture fixture_typed`
executes the actual backend -> ComponentTree -> compiled recipe -> native SOURCE
-> linked projection -> prepared material -> Filament Scene path on Android.
Accepted presenter_15 proves5 cold admission checks, spawn/update/death native
counts3/3/0, integer ID separation into3 visual components, and11 lifecycle/owner
checks including SCS translation independent from a wrong preview pose and
teardown during pending GPU work. Current source/binary/compiler identities are
checked before and after execution. Earlier isolated Scene proof is not used as
ordinary app acceptance.

This closes B1's bounded native mesh bridge, NOT all Niagara, original-asset
visual parity, AAA quality, or an installed APK release. The tested particle
kernels/residuals are genuinely imported; topology/controller stimuli and opaque
material are explicit mechanical fixtures. Existing finite-Kill lifecycle
supports reset/reactivation; resume after deactivation without reset remains
explicitly rejected as unproven, not silently emulated. Multiple renderers sharing
one emitter require producer sharing and currently reject at cold admission.
App recipe budgets128/layer and256 total remain unchanged; native/expanded-mesh
limits above remain independent. Sprite/ribbon/full material translation and
large-world/custom shader semantics are not asserted by B1.

No APK was built/installed or active JNI replaced. For later app packaging use
the accepted module/source identity, not the older diagnostic API1 library.
Run only under the normal bounded guard; the user-authorized temporary B1 memory
profile was removed after acceptance, restoring1024MiB available/512MiB child RSS,
45C thermal cap and the existing disk floor/lease.
