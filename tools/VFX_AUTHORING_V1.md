# VFX Authoring V1

Owner: `SolumVfxAuthoringApi` → Recipe/System → existing Compiler/Runtime/Filament.
This document covers the native authoring format, not complete Niagara import.
Use operations on the authoring owner thread. No per-frame persistence or history copying.

## Persistence

- `exportDocument()` returns the lossless native document.
- `loadDocument(text, expectedRevision)` parses and compiles before publishing.
- `saveToFile(path, expectedRevision)` atomically replaces a file and updates saved A/B only after success.
- `loadFromFile(path, expectedRevision)` uses the same load transaction.
- Rejected/stale loads preserve document, compiled output, playback, history and saved A/B.
- Successful load is undoable and, if playing, publishes one playback event revision.
- Save does not advance document or playback revisions. `save()` without arguments remains in-memory A/B only.

Suggested extension: `.svfx`. Header `solum.vfx.authoring/v1`, followed by ordered
`field.path<TAB>value<LF>` records. Floats are exact Java hexadecimal floats.
Strings escape backslash, tab, CR and LF as `\\`, `\t`, `\r`, `\n`.
Curves embed the existing exact `solum.curve/v1` serialization as escaped strings.
Missing, duplicated, unknown, reordered or trailing records reject. Enums use names,
not ordinals. Nonfinite floats, malformed integers, out-of-range counts, unknown schema
and values that model constructors would normalize reject instead of silently changing.
The old rounded `canonicalJson()` is a presentation/inspection format, **not** a save file.

All native authoring recipe/system/layer/module/event/material/feature/color/scalar
fields are carried, including revisions, resource IDs, five color curves, curve key
interpolation/tangents and exact float values. Runtime state and editor Undo history
are intentionally not a saved effect definition. Resource files remain separate;
their IDs must pass the existing compiler before a loaded document can become active.

Source identity/recorded recipes, source spawn/update programs and native source LUTs
are explicitly unsupported by this native format. They retain their existing import
pipeline and data. Save rejects before writing; it never strips those fields or
turns an imported effect into a preset. Later support requires an explicit schema change.

Files are capped at 4 MiB and UTF-8 decoding is strict. A temporary file is created
beside the destination, flushed, and published by atomic rename. If the filesystem
does not support atomic rename, save fails; no delete-then-write fallback. Temporary
files are cleaned on ordinary failure. This is atomic publication, **not** a claim
of power-loss durability on every Android filesystem. The target filesystem still
needs its own integration proof. File errors report exception type rather than private paths.

Stable IDs: layer IDs unique per system; module and event IDs unique within their
respective layer namespaces. Reordering retains IDs. Duplicate authoring edits reject.
Document revision is independent from source recipe revisions and playback event revisions.

## Checks

```sh
python3 -m unittest discover -s tools -p 'test_vfx_document_*.py'
python3 tools/test_solum_vfx_hero_contract.py
```

The codec test independently reflects all model fields and checks their exact values,
locks the schema's model field inventory, tests all native scalar/color source kinds,
and saves/loads nine existing recipes through the compiler. File tests exercise strict
encoding, bounds, replacement, rejected writes and temporary cleanup. These are host
mechanics proofs, not GPU execution or visual acceptance.

## Project resources (A03, resource mechanics verified; final quality separate)

`SolumVfxProjectResources.texture(projectRoot, relativeFile, logicalId, materialPath,
colorSpace, alphaSemantic, wrap)` prepares a bounded PNG descriptor.
`maskView(texture)` creates its explicit same-payload mask view.
`mesh(root, relativeFile, logicalId, vertices, indices, basis)` uses the existing
SVXMESH2..5 decoder. No new mesh ABI. Paths resolve inside the real project root;
absolute paths, traversal and symlinks escaping the root reject.

Preparation checks bytes, hash, PNG chunks/CRC/header/dimensions and declared
channel semantics. PNG8 RGB/RGBA/gray only; no premultiplied-input guessing.
It is not a substitute for actual BitmapFactory decode/GPU upload. Maximum file
16 MiB, texture decoded RGBA 16 MiB, dimensions 4096, activation 64 descriptors
and 64 MiB distinct encoded/decoded payloads. Aliases share accounting.

IDs include a digest of payload **and interpretation**, so changing color space,
material semantics or mesh basis cannot silently reuse an old GPU cache entry.
`activate(resources)` verifies bytes again, then uses the existing exclusive
catalog activation scope. Close consumers before closing that scope. Authoring
and imported bundles cannot independently overwrite one another. The existing
HeroResources loader reads these checked project files immediately before the
same upload/template path; packaged resources retain AssetManager handling.

Assign texture/grid using existing `setLayerTexture`, or material/features using
`setLayerMaterial`. The dynamic mask view is resolved by the same catalog. Invalid
or non-divisible atlas grids reject, not clamp. Erosion data must be linear.
Native document files store resource IDs, not embedded bytes. Reactivate matching
project resources before reopening; absent resources reject without fallback.
`SolumVfxResourceManifest.save(root, file, resources, provenance)` writes a versioned
`.svfxpack` using the same strict ordered-field transport and atomic file owner.
`load(root, file)` returns an immutable `Pack`, without publishing any catalog.
All descriptor fields are compared to descriptors regenerated by the existing
PNG/mesh preparation owners. A checksum, dimension, color-space, content ID or
other metadata mismatch rejects; defaults are not silently substituted. Mask views
resolve their parent regardless of row order. The shared activation memory budget
is also checked before a manifest can be saved/opened. The manifest includes source
paths relative to the project root, byte hashes and explicit provenance text, never
machine-specific absolute paths. `pack.resources()` returns a detached array;
`pack.activate()` uses the same exclusive catalog scope. PNG/mesh payloads remain
separate immutable project inputs. Changing them requires deliberate preparation
and rebinding, not editing the expected hash to ignore a mismatch.

Targeted build and Android platform checks:

```sh
python3 tools/compile_vfx_authoring.py --output STATE/android_compile
python3 tools/run_vfx_authoring_resource_proof.py --compiled STATE/android_compile --output PROJECT_PRIVATE_PROOF
```

The first compiles current VFX owners against the actual existing Android/Filament
APIs, without native/APK build or installation. The second checks the frozen build
receipt, uses Android `app_process` and the actual HeroResources/BitmapFactory and
MeshTemplate loaders, checks straight RGBA pixel values, catalog restoration and
document/manifest reopen. It does **not** create a renderer or execute GPU work.
Its private fixtures are tiny original test data, not a quality demonstration.
GPU resource consumption and final effect visual proof are still pending.

GPU resource control is `tools/run_vfx_authoring_gpu_proof.py`, a bounded project-only
branch of the existing `SolumVfxCoreV2Proof` render loop, not a second renderer.
It checks current compiled sources, existing hash-verified materials, one GPU owner,
storage, battery thermal cap 45C before/after (SoC sensor unavailable), native material
assignment, texture profile and baseline restore. No performance verdict. Eight stills
at most, no video/raw sequence. A busy owner cannot overwrite an active receipt.

Current native evidence: static texture, indexed mesh and erosion respond correctly.
Historical atlas failure (now superseded): after fixing the seed across comparisons, the
computed/emitted CPU UVs select frame0 then frame1, but the image does not change as
expected. Previous changed-pixel-only results used different event seeds and are
superseded. See `_work/vfx_authoring_gpu_proof/project_gpu_receipt.json` and log.
Do not claim flipbook support from that earlier apparent success. The next check is
the actual shader/sampling boundary, using the same source assets and fixed seed.

Resolved: Filament flips V in both UV sets. Raw frame blend must use CUSTOM0.y,
not UV1.y. Energy, smoke and lit-smoke materials now use surfaceControls.y.
The fixed production energy material passed actual Mali first-red/final-green,
mask/mesh/static-texture controls and zero-difference restore. Evidence:
`_work/vfx_authoring_gpu_fixed/run_receipt.json`. This proves resource mechanics,
not final effect quality or smoke/lit-smoke visual acceptance.

Native project PNG metadata now explicitly declares `AVERAGE` mips, matching the
existing PNG upload's generated mip chain. Previously it incorrectly declared NONE.
The profile is included in content identity. This is not a renderer mip-policy rewrite.

## A08 final mechanics gate

Run the full authoring test suite with the existing Termux Python that provides
Pillow (`python -c 'import PIL'`), not an unrelated system Python without it:

```sh
python -m unittest discover -s tools -p 'test_vfx_*.py'
```

The existing GPU runner accepts `--examples <projects> --surfaces` for a bounded
Stone/Metal/Water and decal check. It uses the same CoreV2 renderer and a real
finite two-triangle receiver, with matching segment intersection and footprint
certificate. No gameplay collision/physics authority is asserted by this fixture.
Independent per-layer execution receipts must prove conditional exclusivity.
An isolated decal must change the image only on the certified receiver; unknown
receivers must reject without drawing. The receiver baseline and final empty
scene must restore exactly. These controls are separate from aesthetic review.

Decal status is now reset per geometry batch and on deactivate, so an expired or
surface-filtered decal cannot report a previous frame's successful execution.
Final device evidence: `_work/vfx_authoring_a08_surfaces_final/run_receipt.json`.
The existing 393-frame example video is unchanged; this diagnostic receipt fix
does not change effect geometry, material, camera, timing or that video's pixels.

## Curves and gesture input (A04)

`AuthoringApi.setLayerGesture(layerId, target, curveId, horizontal, vertical,
mapping, smoothing, maximumValueDeviation, expectedRevision)` lowers cold input
into the existing immutable `SolumCurveAssetV1`, then applies ONE ordinary authoring
transaction. `setLayerCurve(layerId, target, curve, expectedRevision)` is the same
boundary for already prepared curves. Undo/Redo, revision rejects, compilation and
the existing full document codec remain the only truth; no gesture runtime exists.

Explicit targets:

- `SIZE`: layer size in metres, indexed by normalized layer lifetime.
- `OPACITY`: existing material opacity, indexed by normalized layer lifetime.
- `RIBBON_WIDTH`: relative width profile by normalized distance along an existing
  LINE/RIBBON path, NOT time or an inferred world-space stroke. Last enabled profile
  is edited, matching the presenter; other channels are retained. When a profile
  must be created, the previous opacity ramp and sine displacement envelope are
  preserved through existing scalar formulas (the new `HALF_SINE` uses normalized
  input, unlike seconds-based `ABS_SINE`). Module stage order remains canonical.

Mappings are explicit: `Mapping.normalized(min,max)` accepts X/Y in0..1;
`Mapping.time(start,end,min,max)` accepts X in seconds (or explicit distance units)
and Y already in target units; `Mapping.screen(left,top,width,height,min,max)`
accepts top-left Android pixels and flips Y so up means increasing value. The
target defines whether horizontal position means time or path distance. These are
graph/profile gestures, not arbitrary looping spatial gestures or automatic3D
reconstruction. Layer Space is independently set by the existing `setLayerSpace`.
The mapping range is an explicit normalization range of the input/reference, not
a command to change layer lifetime. Stored keys are normalized; actual output
seconds remain determined by that layer's authored lifetime. No hidden retiming.

2..256 points, finite coordinates, ordered strictly increasing X and explicit
mapping bounds are required. Reversed/duplicate X, missing/degenerate domains and
out-of-range/nonfinite inputs reject: no silent sorting, decimation or stretching.
Optional one-pass time-aware smoothing retains every key time and both endpoints;
its maximum change is bounded in OUTPUT value units. Default0 leaves the input
untouched. Linear interpolation avoids new overshoot between gesture points.
Prepared programmatic curves retain existing interpolation; cold admission also
checks cubic interior extrema for float overflow, not merely four preview samples.
The existing executor's minimum widths and opacity clamps still apply; this API
does not change rendering semantics or promise subpixel visibility.

Check: `python3 -m unittest discover -s tools -p 'test_vfx_gesture_curve.py'`.
Physical check uses the SAME bounded CoreV2 runner with `--curves` and production
materials: time-varying size/opacity, spatial ribbon width, raw CUSTOM scalar
transport and restoration. An unfinished/failed receipt never closes A04.
Actual accepted mechanics: `_work/vfx_authoring_a04_gpu/run_receipt.json`, size
3306→29412 pixels, opacity29412 differing pixels, path60→536, native assignment,
restore0. The small white diagnostic stroke is not an AAA effect or quality verdict.

## Controlled image preparation (A05)

`python tools/vfx_prepare_image.py source.png new_output --key-color 0 255 0
--threshold 0 --feather 1` preserves the source and publishes one new directory.
PNG8 only; max16MiB,4096 per axis,4M pixels. Unknown ICC or incompatible gamma,
corruption and existing outputs reject. No source file is replaced.
Outputs: sRGB straight-alpha texture, linear alpha mask, linear raster contour,
and preparation.json with exact hashes/parameters/source provenance. Key distance
is maximum RGB-channel difference in0..255, not an inferred semantic segmentation.
Color summary is an approximate alpha-weighted thumbnail mean. Contour is2D.
Register through existing ProjectResources and ResourceManifest; the metadata
does not introduce another resource registry or claim automatic3D reconstruction.
Five image tests include actual Java API/resource/document reopen. Actual bounded
Mali proof: `_work/vfx_authoring_a05_gpu/run_receipt.json`, cooked texture8297
pixels, eroded4190, restore0. This is preparation/execution mechanics, not AAA.

## Controlled video preparation (A06)

`python tools/vfx_prepare_video.py source.mp4 new_output --start 0 --duration 1
--fps 24 --width 128 --height 128 --onset 0.14 --fade-in 0.07 --fade-out 0.07
--loop` uses one bounded decoder process, one frame buffer and one atlas, not
a directory of temporary PNG frames. Source remains unchanged. Output is a baked
2D card/flipbook, NOT recovered volumetric simulation. SDR only; unsupported
transfer/HDR metadata rejects. Untagged decoded RGB is explicitly assumed SDR.
Max source64MiB,256frames,atlas4M pixels/4096per-axis/16MiB; decode120s timeout,
single decoder/filter thread. Aspect-fit uses transparent letterboxing.

Samples include endpoints on the requested fps grid. A partial final interval is
reported as discarded_tail_seconds; no hidden duration stretching. Runtime
duration is (validFrames-1)/fps and must be at least.05s, matching current native
execution. Padded atlas cells repeat the final frame; UV_ANIMATION factor
(validFrames-1)/(gridCapacity-1) prevents playing padded frames as new content.
`SolumVfxBakedClip.layer(...)` produces ordinary canonical layer/material/modules/
curves. Publish with the existing API; no other playback runtime exists.

Onset is LAYER_DELAY, duration is lifetime, loop is CONTINUOUS_EMISSION for one
card, fade is the existing opacity curve. Non-loop means once WITHIN an event;
the existing editor preview may separately retrigger the entire recipe after
duration+.42. For a finite preview SESSION the caller must use AuthoringApi.stop;
that editor preview policy is not secretly changed by the baked import.

Four host tests include actual ffmpeg output and resource manifest/API/history/
save-reopen. `_work/vfx_authoring_a06_gpu/run_receipt.json` actual Mali gates
onset/RED→GREEN/loop/one-shot-end/restore. Fade is compared to opacity1 at the
SAME age/seed/texture, not merely to another time/color. Nine bounded captures,
no performance/AAA claim. Overall final effect quality remains A08.

## Author/agent JSON commands (A07)

Run `python tools/vfx_author.py --project EXISTING_DIRECTORY < commands.json`.
Input: `{"schema":"solum.vfx.commands/v1","commands":[...]}`. Output is one JSON
object containing ordered results. A batch shares ONE AuthoringApi/UndoRedo owner.
Each command is atomic, NOT the entire batch: rejected commands keep the prior
document; independent later commands continue. Inspect every result.status.
Mutations may supply `expected_revision`; stale requests reject before work.
No GPU is initialized and validate never means runtime/visual PASS.

Example commands (inside the commands array):

```json
[
  {"op":"create","archetype":"FIRE"},
  {"op":"inspect"},
  {"op":"layer.add","id":"custom.layer"},
  {"op":"layer.size","id":"custom.layer","value":0.5},
  {"op":"gesture","id":"custom.layer","target":"OPACITY","curve_id":"fade",
   "x":[0,0.3,1],"y":[0,1,0],"min":0,"max":1,"smoothing":0,"max_deviation":0},
  {"op":"undo"},
  {"op":"redo"},
  {"op":"validate"},
  {"op":"save","path":"effect.svfx"},
  {"op":"load","path":"effect.svfx"},
  {"op":"export"}
]
```

Other commands: `layer.remove{id}`, `layer.duplicate{id,new_id}`,
`layers.keep{ids:[...]}` keeps a consistent subset in ONE API transaction,
preserving original layer order. Sequential deletion may correctly reject when
event references would dangle. Keep-selection still uses the compiler dependency
gate: it neither deletes references secretly nor ignores missing targets. Unknown,
duplicate or empty selections and stale revisions reject without publication.
`layer.enabled{id,enabled}`, `layer.space{id,space}`,
`layer.texture{id,texture,columns,rows}`, `material.color{id,r,g,b,a}`,
`material.scalar{id,field,value}` (opacity/emissive/uvScroll/dissolve/edgeSoftness),
`module.add{id,module_id,type,x,y,z,value}`, `module.remove{id,module_id}`,
`capabilities`. Enum names are existing Java enums; unsupported physical contracts
still reject in the compiler. Add-module inserts after existing modules of its
stage, preserving stage order and one revision/history transaction. It does not
reorder the relative order of existing modules.

Project resources, before opening a pack:
`resource.texture{path,alias,data}` prepares PNG metadata (data=false sRGB color,
data=true linear mask), plus its existing mask view. Up to16textures. Then
`resources.save{path,provenance}` writes the existing .svfxpack and
`pack.open{path}` activates ONE bounded scope for the batch. Texture inputs may
use `@alias` in that preparation batch; saved documents contain exact content IDs,
not aliases. A later batch opens the pack, then loads the document. Never guess
content IDs or edit encoded documents manually. Source files remain separate.

`layer.baked{id,texture,columns,rows,frames,duration,onset,repeat,fade_in,fade_out,size}`
adds an ordinary baked-clip layer via A06's canonical factory, not a second player.
Use atlas.png and explicit preparation.json timing/grid values. `size` is metres;
default card geometry is square, so use square tiles for this V1 path. Non-square
tiles need an explicit native AXIS_SCALE_OVER_LIFETIME aspect module; no promise
that a rectangular bitmap infers world-space geometry.

Paths must be relative to the explicit existing project directory; traversal and
symlink escape reject. Unknown command fields, duplicate JSON keys, nonfinite
numbers and unsupported value types reject. Limits:1MiB input/128commands,
256points per numeric array,8192characters per scalar. Transport rejects the batch
before execution; semantic rejects are per-command. First invocation compiles only
the JVM adapter's transitive owners into a source-hash cache; no APK/native build,
package installation or device access. Cached compile uses one bounded256MiB JVM;
the command session uses128MiB. These are limits, not measured performance claims.

Tests: `python -m unittest discover -s tools -p test_vfx_authoring_cli.py`.
