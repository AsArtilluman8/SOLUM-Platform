# Existing SOLUM MCP server: canonical authoring transport

## Shared authoring feedback additions (2026-11-11)

`vfx.catalog(dry_run=false)` returns39 allowlisted edit operation shapes and
enums derived from the trusted Java parser/current model,with source hashes.
`tools/list` exposes those shapes as `vfx.edit.operation.oneOf`. Kind-dependent
source requirements and renderer/value compatibility still belong to the
canonical owner;metadata is not semantic admission or GPU evidence.

`vfx.capture(session_id,expected_revision,steps,sheet=true,dry_run=false)`
restarts the existing native preview and replays ordered steps. `steps` must be
sorted unique integers0..114,1..8 selected frames;total wall budget120s. The
existing host controls clock and rendering. Step0 means the first GPU-proven
post-restart baseline age,not a fabricated t0. Up to12 initial readiness
advances are explicitly reported as unavailable frames before that baseline;
failure to become ready rejects capture. Returned frames include actual age/profile/
build/native evidence and hashes;the optional resized contact sheet is clearly
labelled a review composition,not an original native frame. No arbitrary
camera/seed/seek/video API or new simulation/history is introduced. On failure,
`.captures/<id>/receipt.json` retains partial evidence,never complete/PASS.

Dry-run replies now explicitly include `executed:false` and
`validation_scope:ENVELOPE_ONLY_NOT_CANONICAL_OPERATION`;no semantic validator
is implied. Existing save/preview and revision checks remain unchanged.

Current scope: **Gate A functional5/5 for the bounded typed native profile**.
Gate B spatial quality effect and Gate C camera/artistic review are NOT complete.
Do not equate registered tools or changed JSON with GPU execution.

Run the existing `solum_mcp_server.py serve-stdio` entrypoint. `print-config`
prints the existing MCP client configuration. VFX calls need one persistent
stdio connection; one-shot `call --no-dry-run` deliberately rejects them.

`SOLUM_VFX_PROJECTS_ROOT` is trusted host configuration, not a model-selected
filesystem path. Its default is `_work/vfx_mcp_projects`. Project IDs are bounded
simple names; file arguments are project-relative. Only one canonical JVM owner
may be active. `vfx.close` discards unsaved edits: save first.

## Tools

### Native typed-stage authoring (Gate A2 integration)

The launcher may set `SOLUM_VFX_NATIVE_PROVIDERS` to a local JSON file with
`native_library/native_sha256`, `stage_library/stage_sha256`, and
`consumer_library/consumer_sha256`. Only the three known library basenames are
accepted. All bytes are pinned, staged privately on the Termux filesystem and
retained for the single JVM lease, then removed. These are launcher settings,
never MCP arguments or paths supplied by a model. Omit the setting for ordinary
cold authoring without native providers.

`construction.stages` is one atomic cold recook of **all** current layers:

```json
{"op":"construction.stages","sources":"core.stage.json,ring.stage.json"}
```

The comma-separated project-relative source paths are in canonical layer order;
filenames containing commas are not supported. Each source is at most64KiB;
aggregate source bytes at most1MiB. The existing C++ compiler admits the typed
source and SPIR-V/cache; AuthoringApi remains the revision/history owner. Stage
sources are embedded in the saved canonical `.svfx` programme, not just cached
SPIR-V. Invalid source, missing resources, stale revisions or unsupported
semantics leave the previous document intact. `inspect.native_providers` reports
compiler availability, **not** GPU execution.

Current accepted construction profile: WORLD/MESH, POINT, budget1 per mesh
group, constant size/lifetime, start0 through that layer's lifetime, exactly one
INSTANT_BURST(value1); only the previously accepted construction modules/events
are supported. Set up the explicit profile through existing commands; this
command does not silently delete modules or translate an arbitrary CPU recipe.
Sources can contain multiple vertices/visual elements per group. Unbound modules
are rejected rather than ignored. Existing source-aware imports require their
own source-rebinding route and are not overwritten here.

Edit typed size/time/colour logic in the typed source and explicitly recook;
legacy `layer.size` is not falsely advertised as a uniform for any arbitrary
stage. Other material edits use the existing material owner. A successful recook
means cold admission only. Gate A2/A3 needs actual native images to establish
that the intended parameters affect the GPU result.

The existing native control producer now reports stage count, native accepted
sequence and resource readiness. This is **not a completion fence or a trace of
each particle/internal operation**. Preview still rejects if no native executing
dispatch is evidenced. Render/readback and before/after images are separate
evidence; neither counters alone nor a shader packet proves visual quality.

`check_vfx_mcp_gpu.py` prepares an original tiny diagnostic mesh and captures
size/time/material edits through actual MCP stdio and the existing native host.
Its triangle is a mechanics fixture, NOT the requested Gate B quality effect.

- `vfx.open`: start one existing Java AuthoringApi lease, optionally mount a
  verified `.svfxpack` and load `.svfx`. Returns session, actual document revision,
  document hash and host API/build identity. No renderer is started.
- `vfx.inspect`: canonical layer/module inspection, original typed stage sources, dependency and capability
  metadata. Declared parameters/capabilities are NOT GPU evidence.
- `vfx.edit`: exactly one allowlisted command with `expected_revision`. Semantic
  validation, publication and history remain the existing AuthoringApi.
- `vfx.save`: atomic canonical document save;optional `bundle`, `rights` and `pack`
  export a source-complete v2 package through the existing package owner.
  Document save and archive export are separate operations:if export rejects,
  `document_saved:true` remains explicit;no whole-transaction rollback is promised.
- `vfx.resources`: existing resource prepare, manifest save, pack open/inventory,
  and dependency inspection. Prepared descriptors must be activated with
  `pack.open` before a material may reference them.
- `vfx.preview`: fail-closed boundary to the existing WarmNativePreview. Requires
  a typed GPU-stage document, matching revision and trusted host access. The
  actual producer supplies native-stage execution/readiness evidence; no old image is
  substituted and no legacy CPU preset is declared a native GPU effect.
- `vfx.close`: release the authoring/preview leases.

All tools are dry-run by default. Real stdio requests explicitly use
`"dry_run": false`. Unknown arguments, paths, revisions and commands are rejected.
No tool accepts shell commands, executable paths or a new simulation provider.

## Minimal actual request sequence

```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"vfx.open","arguments":{"project":"example","dry_run":false}}}
```

Use the returned `session_id` and `inspection.document_revision`, never guessed
values. Then, for example:

```json
{"name":"vfx.edit","arguments":{"session_id":"<returned>","expected_revision":1,"operation":{"op":"layer.add","id":"author_layer"},"dry_run":false}}
{"name":"vfx.save","arguments":{"session_id":"<returned>","expected_revision":2,"document":"effect.svfx","dry_run":false}}
```

Revision numbers above describe a new default owner only. Read each response;
failed publication retains revision. `save` does not create another history.
Source colour/size edits are NOT proof that a baked typed programme reads them.

The current default document is a legacy authored recipe, so `vfx.preview`
returns `VFX_PREVIEW_GPU_STAGE_DOCUMENT_REQUIRED`. This is an intentional truthful
reject for this legacy preset,not a reason to repeat the accepted native integration.

Cold resource transfer is tested separately: original project texture → manifest
→ document → close → another project root → pack open/load → identical resaved
manifest. This does not certify complete spatial VFX composition portability.

## Lifecycle and failure

One streaming JVM holds the existing API; Python retains transport handles only.
No Python recipe/history mirror is used. JSON command limits, response budgets,
project locks and timeout bounds apply. A process/transport failure writes a
bounded `.diagnostics/authoring_exit.json` before a new owner is admitted.
An interrupted command may already have committed; reconcile the saved file on
reopen, never retry blindly. Unsaved memory may be unavailable after process death.

## Source-complete package and preview contract

Use `vfx.open` with `preview_profile:"preview.json"` to bind a project profile.
`vfx.preview` requires its hash to match the actual native host profile. Changing
the file requires reopening the session;applying different settings requires a
host restart. A mismatched/stale profile never produces an accepted image.
The existing runner applies it with `--preview-profile <file>`,exclusive with
individual settings overrides. This is an isolated preview-world contract,not
production world lighting/time parity.

```json
{"schema":"solum.vfx.preview-profile/v1","backend":"VULKAN","width":384,"height":384,"bloom":true,"ambient_lux":3500,"receiver_lit":true,"view_profile":"FILAMENT_DEFAULT","clock_profile":"ISOLATED_FIXED_035S_WORLD_RESET_ON_REPLACE_NOT_GAME_WORLD_TIME"}
```

The existing rights-gated local package accepts `solum.vfx.public-rights/v2`:
same explicit `assets` grants as v1 plus `attachments` rows with `path` and `role`.
Roles are `MATERIAL_MASTER`, `MATERIAL_INSTANCE_RECEIPT`, `PREVIEW_PROFILE`.
There must be exactly one supported profile. Master functions are checked by the
existing material compiler against each authored binding's source hash;instance
receipts must cover those bindings. Every attachment also needs a hash-bound
grant. Unknown/private/reference-only resources still reject;this creates a LOCAL
archive only,never publishes and never infers legal rights. V1 remains supported
but is not labelled source-complete.

```json
{"name":"vfx.save","arguments":{"session_id":"<actual>","expected_revision":3,"document":"effect.svfx","pack":"resources.svfxpack","rights":"rights.json","bundle":"effect.zip","dry_run":false}}
```

Extract into a fresh project directory,then open its `.svfx`, `.svfxpack` and
preview profile through the same tools. `vfx.open` does not silently extract ZIPs
or overwrite existing projects. The package retains raw material functions and
instance provenance as well as executable bindings;the typed source and recipe
light data remain canonical `.svfx` data. No second asset store/history was added.

Proof:`check_vfx_mcp_bundle.py` rebuilt the same material binary from relocated
raw source,derived an instance without shader recompilation,and compared actual
Vulkan frames before/after relocation across NEW MCP processes. The native
collection contained only relocated resources. Byte-identical frame,source and
profile do not certify AAA aesthetics or game-world lighting parity.

NEXT:Gate B non-explosion spatial effect through these tools,then Gate C multiple
cameras/orbit and human visual verdict. Do not repeat A2/A3 or polish R1 instead.
