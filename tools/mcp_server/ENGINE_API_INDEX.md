# Единый справочник API SOLUM

Level Design LD1 (2026-11-21): `creator/SolumSceneDocument.h` adds the native
`blockout` v3 profile. `insertPrism` and `setPrismDepth` are C++ authoring
methods guarded by the current scene revision, not published engine.execute
commands. `BlockoutPrism::cook` produces triangles with semantic face IDs from
the stored contour. No QML/Android render adapter, undo, or MCP binding proven.
Legacy launcher rejects v3 before switching or publishing an unsupported scene.

**Общая модель основ и вариантов (host MCP)**: `variants.create`, `variants.override`,
`variants.reset`, `variants.list` вызывают `creator/SolumVariantDocument.h` через ограниченный C++
worker. Вход — снимок, результат — проверенный документ v2; запись на диск не выполняется.
Мутации проверяют ревизию переданного документа, а не ревизию живого проекта. `create` различает
основу (`graph`, `parameters`) и потомка (`parent`); `override` меняет открытый параметр без смены
его типа; `reset` удаляет лишь локальную запись. `list` с `id` возвращает эффективные значения,
их `provenance` и `definedBy`. C++ `save/load` работают с потоками владельца, v1 (плоские основы)
мигрирует в v2. `undo/redo` доступны в живой C++ сессии через общую с Gameplay историю снимков;
история не записывается и не переносится между вызовами MCP. Пределы: 256 КиБ документа, 64 записи,
64 параметра на запись, 32 уровня наследования. [Пример вызова и ограничения Fluxter](../../docs/SOLUM_CAPABILITY_GUIDE.md#основа-и-варианты-fluxter).

**Anvil 3D Editor (host MCP)**: `anvil.create`, `anvil.apply`,
`anvil.inspect`, `anvil.layout` call the portable
`creator/SolumAnvilProfile.h` / `SceneDocument` through the existing stdio
server and bounded host worker. Omit `dry_run` to describe without executing;
set it to false for native admission. `apply` checks the source revision
and returns one validated candidate (no in-place save or partial update).
In that offline batch, `erase` removes one existing prism by stable entity ID;
stale revisions or any later failure reject the entire candidate. The resident
preview does not accept `erase`; reopen a freshly validated document instead.
`inspect` returns indexed C++ geometry with semantic faces. `layout` resolves
up to four placements from the same model ID and checked revision; choose
faces by (placementId, entity id, face id). File ownership remains with the
caller; review GLB is derived, not authoring data. This is not a live Android
`engine.execute` adapter or proof of user UI. See [ANVIL_AUTHORING.md](ANVIL_AUTHORING.md).

**Anvil mesh (host MCP, `dry_run:false`)**. `tools/list` publishes the same closed
`solum.anvil.mesh_recipe` v1 schema for `model_set`, `anvil.mesh.eval` and
`anvil.mesh.edit`. Bases: box, cylinder, grid. Ops (≤256): extrude, inset,
bevel, loop_cut, subdivide, crease_by_angle, assign_group, weld, bisect
(`{normal,offset,keep:both|positive|negative}`), delete_faces (`{faces}`),
fill_holes (`{}`, one n-gon cap per open border loop), uv_project
(`{faces,axis:-1..2}`, planar UV chart axis per face). Owner:
`creator/SolumAnvilEditMesh.h` `bisect`/`deleteFaces`/`fillHoles`; recipe example
`tools/creator_core/examples/cut_cap.json`; test
`tools/creator_core/check_anvil_mesh_cut.py`; JSON examples and error codes in
[ANVIL_AUTHORING.md](ANVIL_AUTHORING.md#p4--прямое-редактирование-сетки-anvilmesheval-2026-12-04). Modifiers
(≤32, optional enabled): mirror, array, array_path, solidify, subdivide,
boolean (requires Manifold when enabled), weld. Edit batches (≤64): add,
remove, move, enable, undo, redo. History is local to the batch.

- `anvil.mesh.compose {description}` → `recipe`, `mesh_result`, `qa`.
  Grammar: `box [XxYxZ]` / `cylinder [radius x height]` / `panel [XxZ]`,
  then optional `cut H` (keep below H m above the bottom, capped by bisect +
  fill_holes; box/cylinder only), `rounded` and `group N` (top, 0–63). Metres, Y up. Rounded
  uses subdivision, so dimensions describe the base. QA checks closure,
  Euler characteristic 2, positive volume and area, and UV count, not intersections.
- `anvil.model.build {model:{kind,params?},with_mesh?}` → model by recipe in one
  call: `restaurant_table` (width, depth, height, top, leg) or `restaurant_chair`
  (seat, seat_height, back, thickness, leg), metres, floor at y=0. Returns the
  ordinary editable `recipe` (loop cuts, bevel, extrude, group 1 = top/seat,
  crease, subdivide), `mesh_result`, `qa`, `triangles`, `timing{eval_ms,process_ms}`.
  Out-of-range or unknown params reject (`ANVIL_MODEL_PARAM_*`), never clamp.
- `anvil.mesh.qa {recipe}` → the same QA gate as compose on any recipe, with
  stats, `triangles` and `timing`; failure is `ANVIL_QA_<CHECK>`.
  Agent example: `tools/creator_core/check_anvil_agent_furniture.py` (build,
  edit+undo/redo, QA, UV, headless frames, `measure.json`).
- `anvil.mesh.eval {recipe,with_mesh:true}` → `mesh_result.mesh` with flat
  positions, normals, uv0 (UV pair per split vertex in metres, not an atlas),
  triangle indices and one material group per triangle.
- `anvil.mesh.step {recipe|journal, expected_revision, step:{op:bevel|uv|mirror|solidify|boolean|array_path|undo|redo|qa,…}, with_mesh?}`
  → new `journal`, native `revision`, `recipe`, `mesh_result`, `qa`. Replays the journal through the
  same C++ `RecipeEdits` the editor panel session uses (`SolumAnvilRecipeEditor.revision()` is the same
  counter). Stale revision / invalid step → OWNER/REASON receipt, journal unchanged. Test:
  `tools/creator_core/check_anvil_mesh_step.py` (6 steps, undo/redo, byte parity with direct C++, frame).
- `anvil.mesh.surface {recipe,group,uv:{scale:[su,sv],offset:[du,dv]},material}`
  → `triangles` rows `[triangleIndex,u0,v0,u1,v1,u2,v2]` in eval order,
  UV = local UV × scale + offset, and `maps` as in `anvil.material.bake`.
  `material` is the same v1 PBR recipe (masonry, brushed, weave, fibers, pores).
  Empty group rejects. The binding is returned, not stored in the mesh recipe.

The existing offline `anvil.character.shape / .inspect` uses the C++ character
owner with one pinned MakeHuman body topology. v2 `anatomy` stores bounded
static arm placement and regional figure controls (including optional local
waist fullness). v4 optional `head` replaces donor head/eyes with an authored
loft welded into the same skin; `inspect` reports the actual seam. Its joint
markers provide measurable references, not rig constraints or skin weights.

**Anvil live review**: `anvil.preview.open / apply / close` keep an isolated
resident Vulkan viewport on the phone, reuse the C++ typed operations and
return hash-bound, on-demand frames. Only touched asset uploads change;
camera/light/rest of the scene remain resident. No APK/editor mutation,
continuous stream, or incremental CPU cook implied.

**Anvil reference review**: `anvil.review.silhouette` consumes existing
native `anvil.inspect` geometry and explicit image-mask outlines with an
explicit pinhole camera. Orthogonal to lighting/material review. Outputs
coverage counts and a PNG disagreement map; does not mutate a document.
`loft.frontStamps` is a bounded authored shape in the same SceneDocument,
not a live renderer or facial-animation command. The host `review_anvil_layers.py`
traces exact review-GLB triangles and alpha classes to separate projected gaps
from transparent material overlap; it does not simulate the renderer's blend.

Water first slice (2026-11-19): `physics/SolumJoltPhysicsBackend.setFluidSurface(double[11|12|13])`
configures the SAME native Matter/Jolt World after `setFluidPlane`. Order:
minX,maxX,minZ,maxZ,amplitude,cyclesX,cyclesZ,speedA,speedB,flowX,flowZ (SI,seconds).
Optional12th waveModel:0 legacy,1 shared vertical spectrum,2 bounded choppy Gerstner.
Optional13th wind rotation radians is accepted only for model2 (or zero). Native
`matter/SolumMatterFluid.h` owns the field/inverse query/positive-Jacobian chop bound.
`setFluidBed(columns,rows,bounds[5],heights[])` cold-publishes a validated <=512x512
row-major world-Y grid (minX,maxX,minZ,maxZ,maskDepth metres). Mode2 uses its bilinear
height/gradient for depth attenuation/dry rejection;outside coverage retains SOURCE.
setFluidPlane clears bed and waves. No per-body JNI/allocations;Java is a thin adapter.
Current fixture binds the SAME float data/bounds as a Filament R32F texture. The
old flat P3 terrain COLLIDER is still not replaced by this fluid-bed grid.
These are source/runtime functions,NOT new MCP commands/Blueprint/save support.
Unknown/noninteger modes or invalid bed reject before replacement.
This is not FFT,breaking-wave topology or Dynamic Wave Trains. Amplitude
is exposed by this cold API;no new UI/APK slider/MCP binding claimed.
Native `matter/SolumMatterFluid.h` validates the complete proposal before replacement,
evaluates height/normal/velocity at fixed-step time; `setFluidPlane` resets optional
bounds/waves. Body centre selects bounds; local tangent plane, NOT clipped shoreline
volume. 11 Android/Jolt controls passed; no project serialization/MCP/Blueprint binding
or full old Java WaterBody migration claimed. Renderer proof is separate:
`tools/matter_buoyancy/run_surface.py`, `docs/research/WATER_SYSTEM_FIRST_SLICE_20261119.md`.
Do not create another physics manager or claim this method implements ocean rendering.

Project startup-map settings (2026-11-19): `ProjectManifest` v2 optionally stores
`mainMap`, the ID of its actual scene resource (not a filename/global demo).
Legacy v2 projects resolve their sole scene without rewriting bytes; new project
Save records the binding. Native validation rejects graph/foreign IDs. Existing
`UiProjectSession.save(context)` accepts `projectDisplayName`/`projectMainMap` and
publishes them through the same prepared scene/graph commit + ack, not a sidecar
or another settings store. Qt `maps`/`mainMapId` expose only the manifest's scenes.
There is currently exactly one scene per checkpoint. Native SceneDocument v2 now
stores a `mapProfile=meadow` reference to the packaged engine map, not arbitrary
mutable Meadow entities or a multi-map project catalogue. The existing Open transaction
loads the bound scene and emits its ID in `mainMap`; runtime/device proof separate.
These are Qt host owner bindings, not new MCP commands.

Cold project entry (2026-11-17, current source/host, NOT installed APK proof):
`creator/SolumSceneDocument.h` is the native canonical scene document for the initial
actually-empty v1 profile: UUID/revision, zero entities, environment none. Version2
admits only the packaged Meadow reference (zero authored entities, environment project).
It does not claim generic entity CRUD or serialize hidden Laboratory fixtures. Unknown
fields, versions and other entity/environment profiles reject, not silently disappear.
`UiProjectSession.createMapProject(name,map,context)` selects `empty|meadow`;
`createEmptyProject(name,context)` remains its compatible entry. Both use the SAME `UiProjectStore`
publication and existing graph/browser Open transaction. A disk write alone does not
activate the project. Android `SolumProjectSceneBridge.EmptyHost` admits only the
renderer profile; native C++ remains the document author/codec owner. Empty-scene Save
uses the same prepared graph cohort/project commit/ack without fake Android capture.
For a saved packaged Laboratory checkpoint, cold `openProject` first issues
`project.scene.open.bootstrap`: full native bundle admission, source-hash/manifest
binding before level load, real renderer/controller residency, then the existing
apply/confirm/rollback. Bootstrap is not a second scene loader or a new MCP endpoint.
`sceneKind=cold|empty|meadow|resident` is an Android presentation/lifecycle capability, not
an alternate semantic scene store. Current core/Qt tests and ART bridge evidence are
in CURRENT_MISSION; whole-app Vulkan/lifecycle proof remains separate. Cross-profile
switches between native empty/Meadow profiles use the same apply/confirm/rollback;
occupied Laboratory to native-map switches and non-cold bootstrap of saved Laboratory
remain guarded. Do not substitute a Laboratory copy for that operation.

Project resources (2026-11-19): new content roots contain the standard Maps/Blueprints/
Materials/Textures/Models/VFX/Animations/Audio/UI directories. Only Folder and Blueprint
have linked create factories here; directory presence is not another domain's readiness.
Existing `UiGameplayWorkspace.create(name,folder)` / `createRotation(name,folder)` persist
Blueprint sources in a normalized nested folder through the same project checkpoint.
Referenced directory rename/trash rejects; color changes remain allowed. No extra history
or semantic file owner. Typed resource presentation does not introduce guessed codecs.

Scene Play (2026-11-19): Android editor command adapter `scene.play.start|stop` calls the
existing P63 gameplay path, guarded by actual character/heightfield/model residency,
map/open/preview state and epoch. Qt hides while those Android gameplay controls own
input. This is NOT a generic-world simulation/snapshot implementation or new MCP endpoint.
Meadow restore now reapplies its existing environment startup policy after Laboratory
disabled celestial rendering. Source/compile proof is not device UDS/Play acceptance.

Gameplay authoring (2026-11-15): существующий `SolumGameplayDocument.h` имеет
`decodeAuthoring` / `encodeAuthoring` для схемы `solum.gameplay.authoring`.
Это тот же `Program`, сохраняемый с незаполненными входами, не новая VM.
`decode` executable-схемы не принимает authoring; `Runtime` всегда выполняет
строгую проверку. Qt owner `UiGameplayDocument` загружает authoring первым,
а старый executable JSON сохраняет только как последнюю валидную копию.
Host-путь: `tools/ui_qt_probe/check_editor_shell.py`; сам этот индекс не
добавляет MCP/Blueprint binding и не доказывает world execution.

Editor E1 (2026-11-16, implementation in verification): authoring v3 adds
graph/function/node source identities and a per-function node allocation counter.
Executable v1/v2 stays byte-compatible and index-based; IDs are not new opcodes.
`UiGameplayDocument` extends the same history with `moveNodes`, `removeNodes`,
`duplicateNodes`, `connectionCatalogue`, `addConnectedNode`, `extendBoundary`.
These are cold Qt owner calls, not published MCP endpoints or world Play proof.
Contract/state: [editor capability matrix](../ui_qt_probe/CURRENT_CAPABILITY_MATRIX.md).

E2 function editing: `UiGameplayDocument.functionDetails(name)` returns the current
stable ID/revision, input/result types and native Public/Private flag.
`setFunction(previous,identity,expectedRevision,name,inputs,result,isPublic)` updates
the same Program/history atomically, including local Call sites. Connected changed
arguments/results reject without mutation; append and trailing removal preserve
surviving port indices. Fixed BeginPlay/Tick signatures remain protected. Qt Structure
→ function actions → Parameters uses these methods; Find References jumps by the
native graph/node IDs. This does not expose cross-asset calls or world execution.

E3 scene save prerequisite: the SAME `SolumColiseumController` now provides
`prepareDocument()` → `writePreparedDocument(snapshot,hostFile)` → enclosing project
commit → `acknowledgePreparedDocument(snapshot,hostFile)`. Snapshot bytes are immutable,
bounded and belong to that owner/source/revision/physics owner. Preparation/write do
not clear dirty; acknowledgement checks exact file bytes and is idempotent for the
same snapshot. Old `save(File)` delegates the same path, preserving schema v3 and
per-write saveRevision. Missing/foreign/stale/superseded snapshots reject with a
bounded causal diagnostic. These are trusted serial-thread Java/Android I/O hooks,
not new MCP endpoints, a new scene serializer, or a finished ProjectSession.
Actual Android ART/AtomicFile proof: `tools/matter_foundation/check_document.py`
(`--output _work/editor_project_e3_document_20261116`), without APK installation.

Project checkpoint IO (E3, 2026-11-16): existing native `SolumProjectManifest.h`
retains metadata v1 and adds explicit checkpoint v2 (one scene, editable Blueprint
sources/layouts, unique IDs/names, SHA256/size/revision and bounded totals).
`schemas/project_manifest_v2.schema.json` is the wire description; native admission
also enforces cross-resource invariants. `UiProjectStore.h` resolves only UUID
storage keys beneath its trusted private root; manifest locators are not paths.
`commit`: validate all budgets → per-project nonwaiting lock → compare last-good
manifest hash/revision → immutable blobs → recheck owner → atomic manifest → ack.
Unpublished failures preserve last-good; published-but-unacknowledged is explicitly
`PROJECT_COMMITTED_ACK_PENDING`, not rollback or clean success. `read` verifies
all hashes/bytes before returning the bundle; it does not apply the live scene.
Current proof: `check_contract.py`110PASS and `check_project_store.py`62PASS;
the latter uses two real native Blueprint source codecs + a fault-injected scene.
Installed Android integration and AssetRegistry closure remain
pending. These navigation entries are NOT new MCP endpoints. No power-loss or
installed-APK/UI claim from Qt atomic-file host tests.

Blueprint prepared project IO uses the EXISTING `UiGameplayDocument`, not another
graph/history/codec. Host-only `prepareDocument` captures current authoring + the
same schema3 layout/captions without dirty/history mutation. `preparedCurrent`
checks owner nonce, revision, fingerprint, preview and snapshot serial;
`validatePreparedDocument` checks exact durable source/layout bytes;
`acknowledgePreparedDocument` binds the confirmed durable anchor and marks saved.
`reloadSaved`/discard now read that anchor, including immutable project blobs.
The existing standalone Save uses this SAME prepare/write/ack path. A project-bound
document refuses standalone bypass with `GAME_UI_PROJECT_SAVE_REQUIRED`; the
enclosing Project UI route must be connected before the new APK is presented as
usable. Optional executable cache never substitutes editable source.
`UiGameplayWorkspace.prepareDocuments` captures all bounded open handles; membership,
QObject lifetime and each owner revision are checked, not only the active tab.
The workspace validates every participant's files before batch ack and suppresses
intermediate presentation signals. These cold host APIs are not QML/MCP endpoints
and must not be called on the Android scene-owner thread.

Workspace Open admission (`UiGameplayWorkspace`, Qt699PASS including Home flow):
`prepareOpen(trustedRoot,SavedFiles[],clean|discard)` admits zero to128 source descriptors, opens at most8 ordinary native
documents without changing the visible workspace/root/history. `clean` rejects
dirty owners; a Save disposition must finish through the coordinator first.
`preparedOpenCurrent` rechecks previous cohort/revisions/lifetimes and bounded exact
source/layout files; `activateOpen(...,true)` retains previous actual QObjects/history.
`rollbackOpen` restores those owners, not reconstructed files; `finishOpen` releases
only old owners and never cleans later edits in the newly opened project.
Saved-project layout is required/validated by the SAME `UiGameplayDocument`; only
local optional sidecars retain tolerant fallback. A new project-scoped document also
requires enclosing project Save, not standalone writes before its first checkpoint.
These are host-only APIs, NOT MCP commands. UiProjectSession now connects them with
browser scope and Android scene apply/confirm/rollback (host and ART proofs separate).
Last graph now closes to active=null, never a foreign compatibility singleton.
Scene-only projects are supported without a fabricated graph. All closed sources
remain in the same manifest-derived cached resources model, not a second registry.
openFile reopens saved source through the existing document owner with hash/sourceId
validation after releasing an occupied handle. SourceId is NOT a registry AssetID.
Save ack adopts the entire checkpoint source set, rollback restores prior catalogue.
Graph hot edits do not rebuild resource rows. Actual QML Project card reopening and
scene-only Home flow are covered; UI models safely handle absent graph owner.

Android project scene transport: `editor/SolumProjectSceneBridge` wraps the existing
Coliseum prepare/write/ack, not another semantic owner. Activity routes
`project.scene.capture` / `project.scene.ack` / `project.scene.cancel` through the
existing Qt command/result channel. Capture writes only UUID-scoped private SHA
blobs and keeps one bounded token. Ack binds its exact live owner/epoch/90s lifetime
to the actual manifest bytes/hash and exactly matching scene resource before owner
ack. Manifest semantics/publication remain native. Activity pause/destroy cancels;
client cancellation must match epoch/key/token. Wrong-thread calls fail closed.
`snapshot.projectSceneJson` retains the last small reply independently of transient
unrelated commandResult updates, so native request matching does not lose the token.
Source route and native save coordinator exist; installed Activity acceptance
remains pending. ART bridge proof71 includes the prior36scene tests;
manifest publication in that harness is an explicit native-shape fixture, NOT the
Qt coordinator. Fixture wire admission is separately checked with native manifest
codec. No new MCP/Blueprint operation is published by these navigation entries.

Scene Open adapter source/runtime (2026-11-16): Activity additionally routes
`project.scene.open.apply/confirm/rollback` to `applyOpen/confirmOpen/rollbackOpen`.
Native coordinator must first admit the entire project/graph cohort. Apply binds
expected manifest hash + scene ID/hash/bytes, then uses existing `reload(File)`;
it does NOT replace incompatible source with the current laboratory. One 90s token
retains the prior serialized v3 scene (physics included) AND editor sandbox/history.
Confirm checks the unchanged loaded state and checkpoint; exact retry returns the
retained receipt without another reload. Rollback revalidates private root/bytes
and restores serialized physics then editor state. Late edits block rollback rather
than get clobbered. Lifecycle cancel identifies the current resident owner/epoch;
recovery conflicts keep explicit cause, not success. Scratch SHA blobs remain inert,
not automatically deleted or inserted into manifest resources.
`_work/editor_project_open_20261116/receipt.json`:100 ART PASS +7 retained native wire fixtures,
including NONEMPTY Undo/Redo, dirty/selection/revision restoration, actual source-SHA
rejection, timeout rollback, confirm retry, blob/manifest mutation and unversioned editor
selection changes. Physics participant is fault-injected,
NOT native solver evidence. Installed Activity NOT tested. Native UiProjectSession
Open/browser/Home wiring is source-bound and Qt699 host-tested below; still no
installed cross-thread whole-app claim. Apply now emits explicit OPEN_REJECTED
evidence when no application occurred; DIRTY requires explicit discard permission.

Project Home/Open (2026-11-17): `UiProjectSession.openProject(key,manifestHash,context,
clean|discard)` admits the complete bundle, stages up to8 native graph handles and
the browser's trusted content root + folder metadata, then requests scene apply.
Matched APPLIED swaps Qt scopes together while retaining old QObject histories;
CONFIRMED releases old handles and binds the existing manifest as active. Rejected
confirmation requests actual scene rollback before restoring Qt scopes. Timeout
without an observed token requests observation, never assumes the apply stopped.
Lifecycle rollback matches applyRequestId/token; unknown/stale states remain recovery,
not half-switch success. New edits block destructive rollback.
`UiFileBrowser.prepareScope/activateScope/rollbackScope/finishScope` use the same
presenter; scope notifications close old folder dialogs, whose late callbacks also
validate their captured scope. No registry clone and no per-frame scans.
Actual QML Home/list/Create, dirty Save/Discard/Cancel, Open and busy input shield
are checked via the existing command/snapshot relay with a transport fixture. Home
is one-shot per native application session, not reopened on QML recreation/resume.
Known limits: AssetRegistry binding/all imported dependency lifecycle are incomplete.
Historical note superseded by cold project entry above: Home now precedes level load;
native empty and packaged Meadow references have linked create/open routes. Saved
Laboratory still requires its admitted cold bootstrap or resident source controller.
Generic mutable-world creation/execution and arbitrary occupied-world switching are
not done; no laboratory-as-blank substitution is used.

Native project save coordinator now lives in `UiProjectSession.h`, registered as
Qt `Native.Projects` by the existing host. `createFromScene(name,context)` and
`save(context)` return REQUEST_ACCEPTED, not SAVED. Context includes
`{editableScene,sceneKind,ownerEpoch,revision,documentId}` plus optional typed settings
documented above. Native captures the existing
workspace cohort, requests Android scene.capture on the existing channel, verifies
the matched retained DTO/SHA blob, merges CLOSED resources from last-good metadata,
and uses the SAME UiProjectStore commit. Its synchronous ack callback returns pending.
Only a later exact Android ACKNOWLEDGED reply permits Qt graph cohort ack and
`finished(true,...)`. Post-commit failure never means rollback. RetryAcknowledgement
does not rewrite the checkpoint or increment revision; a transport timeout after
publication preserves its token. Scope changes cancel stale operations; duplicate
document IDs reject, never silently overwrite a different owner. Unavailable private
project storage is a bounded state, not an uncaught Qt/engine startup exception.
The existing shell routes create-form, shared Save, graph-specific Save callback,
close-with-save and save-before-map through the coordinator once a project is active.
Owner-epoch observation passes ONE string, not a per-snapshot copy of scene/objects.
Current checks execute the real QML form/Save/snapshot-property roundtrip with the
real native coordinator and an explicit Android transport fixture. ART tests cover
the real Android bridge separately; this is NOT installed whole-app evidence.
Project Home/open/root switch are linked to existing owners (source/host/ART scope,
not whole-device acceptance); broad AssetRegistry integration remains separate work.
Metadata list backend is implemented (below). Creation supports native empty/packaged
Meadow references or a checkpoint FROM CURRENT SCENE, not a game-template generator or
a claim that all imported engine assets already belong to the project checkpoint.

Project list backend: `UiProjectStore.listProjects(limit=32,offset=0,expectedGeneration)`
reads only bounded manifest metadata under its trusted UUID root, not asset/scene
blobs. Up to256scanned directories, page1–64, explicit `truncated`; generation is a
SHA256 of root-scoped observed metadata, NOT the AssetRegistry's numeric generation.
For later pages pass the previous generation; stale requests reject. Rows distinguish
metadata validation, legacy-without-checkpoint and corruption; missing content can
still have readable metadata and MUST be checked by `read`/actual scene Open.
Unpublished staged directories and links are not saved projects. Native.Projects
exposes `projects`, `listGeneration`, `listReason`, `hasMoreProjects` and
`projectListTruncated`, with explicit refresh/more requests; no per-frame filesystem
scan. Metadata refresh doesn't clear graph dirty/save failures. Current Store58 and
Qt566 host checks include this; Project Home/Open/root/AssetRegistry still pending.

2026-11-18 launcher integration: the accepted shared QML Home/Create pages now call
the EXISTING native ProjectSession createEmptyProject/createFromScene/openProject
transactions; dirty-save/discard and rollback are retained. No new MCP operation.
Native list rows also expose modifiedMs/checkpointBytes, with projectCount and
checkpointBytes properties on ProjectSession. Bytes mean sum of referenced,
validated manifest payload sizes, NOT recursive disk usage or packaged donor
assets; legacy/corrupt/truncated totals stay -1. Listing still does not read blobs.
No main-map thumbnail owner is published: launcher uses a neutral template image,
not generated scenery falsely labelled as an existing map. Store66 host assertions
and full EditorShell1017 host assertions PASS; APK/device acceptance is separate.

Цель: перед новой реализацией найти существующую функцию, её владельца, условия вызова и
проверки. Это навигация по коду, **не второй владелец ресурсов, физики или исполнения**.

## Как искать и вызывать

1. `engine.api_index {}` — проверенные точки входа, фасады подсистем и сводка общего каталога.
   Не подключается к приложению, не загружает модель/рендер, не запускает тесты.
2. `engine.api_search {"query":"bloom","subsystem":"render"}` — поиск по объявлениям
   исходников: владелец, сигнатура, файл/строка, комментарий, public/private и статус разбора.
   Поиск по нескольким словам требует все слова; совпадения в имени идут первыми.
3. `engine.catalog {"dry_run":false}` — реальные разрешённые операции текущего приложения.
   Его Dispatcher является источником имён, типов аргументов, прав и изменяемости.
4. `engine.execute` — выполнить найденную там операцию по [общему контракту](AUTHORING_CORE.md).
5. VFX уже имеет `vfx.catalog` и [свой контракт](VFX_AUTHORING.md). Не создавать его повторно.

13 описанных вручную точек входа ниже — не весь каталог. Общий синтаксический каталог строится
из owned Java/C++ исходников engine, включая render, VFX, physics, Matter, environment/UDS,
editor, runtime и существующие animation declarations. Его актуальные счётчики и границы
возвращает `engine.api_index.source_inventory`. Количество объявлений не является числом
готовых возможностей или процентом готовности движка. Анимации/ретаргет сейчас не дорабатываем.

## Основные владельцы

| Подсистема | Начинать здесь | Не перепутать |
| --- | --- | --- |
| Render | `render/RenderControlApi.java` → `FilamentRenderController` | Settings — запрос, ActualState — сообщённое применение; это не само по себе GPU-proof |
| Окружение / UDS | `environment/p63/SolumEnvironmentController` → `SolumFilamentEnvironmentAdapter` | Controller вычисляет состояние, adapter применяет его к Filament; не создавать второй sky/light owner |
| Время окружения | `SolumEnvironmentController.setTime` / `SolumTimeSystem` | Единицы — сотые доли часа, не HHMM: 09:30 =950; `fromClock(hour,minute)` выполняет перевод |
| Physics | `physics/SolumPhysicsSceneBridge` → `SolumJoltPhysicsBackend` → существующий C++ World | Bridge публикует committed poses, Jolt владеет телами/симуляцией; не писать Java solver |
| Matter | `matter/SolumMatterNative` → C++ MatterCore/JNI | Вещество/масса и визуальный материал — разные понятия |
| VFX | Существующий MCP + `VFX_AUTHORING.md`, parser `SolumVfxAuthoringCli`, C++ native owners | Authoring/admission/GPU execution/визуальное качество — разные доказательства |
| Editor/API | `editor/SolumAuthoringOperationV1.Dispatcher` | Permission/revision/схема берутся у настоящего владельца; указатель в каталоге не создаёт Blueprint binding |
| Scene document | `coliseum/SolumColiseumController` через `scene.document.inspect/save/reload/v1` | Тот же документ v3 и fixed host path; identity/ownerRevision/discard guards. Source подключён, Android I/O/Activity acceptance отложены |
| Gameplay Blueprint | `cpp/creator/SolumGameplayGraph.h` + `SolumGameplayDocument.h` | C++ типы/variables/events/functions/Call/dispatchers; `gameplay.validate/preview` — offline host-проверка, не Android world |

Фасады доступны машинно в `engine.api_index.facades`. Это проверенная маршрутизация по исходникам,
не заявление о готовности всей подсистемы. Sensus/Tessera сохраняют собственные принятые роли;
их функции находятся общим поиском, а не заменяются сторонним renderer.

Creator Core и общий игровой Blueprint: [порядок и границы](../creator_core/PLAN_RU.md).
Android UI integration source: `editor/SolumEditorOverlay.java` — lifecycle/DTO interface без Qt types,
Cold scene loading: `runtime/SolumSceneRuntimeCore.initializeSceneStage(ByteBuffer,assetPath,expectedSha256)`
uses the existing viewer/frame/physics owner to open a verified ordinary primary scene without
Meadow vegetation/environment. All inputs required, hash checked before teardown. Not a new
MCP/Blueprint command or runtime PASS. `initializeSourceClean` retains the calibration Meadow
contract unchanged. Checked by startup/lab source gates and actual app compilation; owner device
acceptance remains required.
`SolumEditorSnapshotV1.read` — cold JSON из существующего Coliseum owner, не новый scene store.
Factory/Qt implementation в tools/ui_qt_probe/android, включается только opt-in Gradle;
не зарегистрировано как новый MCP/domain API. [UI план](../ui_qt_probe/EDITOR_INTEGRATION_RU.md).
Qt UI V3: [владельцы и контракт расширения](../ui_qt_probe/android/README_RU.md#v3-рабочая-ui-архитектура-2026-11-15).
`tools/ui_qt_probe/UiGameplayDocument.h` — cold Qt adapter того же C++ Program/Document:
native variable/member CRUD, typed Get/Set/Call, Sequence outputs, history/layout и save.
`UiPreferences.h` — global/component/element style API и bounded SVG/license resources;
`UiFileBrowser.h` — rooted filesystem UI, не AssetID registry. Эти Qt QObject-вызовы
не объявляют автоматически новые MCP/Blueprint endpoints. Параметр instanceEditable
сохраняется, но привязка этого GAME-документа к выбранному объекту мира ещё не доказана.
Свойства экземпляра: `Runtime.instanceProperties/configureInstance/resetInstance` — один C++ owner,
независимый от public/private флаг instanceEditable (default false), граф v1/v2, source JNI ABI2.
MCP preview actions inspect_instance/configure_instance/reset_instance проверены offline, не Android UI.
[Правила и ограничения](GAMEPLAY_AUTHORING.md#параметры-экземпляра--inspector).
Gameplay Blueprint нужен для всей игры (типы, переменные, события, функции, public/private,
Call), не только VFX. Существующий VFX GraphSession не объявляется таким исполнителем.

## Полный проход выбранной области исходников

`python tools/api_inventory/build.py` — один последовательный проход. JDK `JavacTask.parse`
разбирает объявления Java без class resolution/annotation processors. Локальный libclang
разбирает C++ объявления с include-путями текущих сборочных скриптов; тела пропускаются.
Ни APK, ни Filament/Jolt/engine runtime не собираются и не запускаются. Парсеры кешируются
с хешами входов и бинарников; неизменённые результаты извлечения переиспользуются.

Область: `apps/engine/src/main/java/com/solum/engine`, C++ `.h/.hpp/.cpp/.cc/.cxx` в
`apps/engine/src/main/cpp` и явно подключённый runtime adapter
`tools/physics_p2/solum_jolt_physics_jni.cpp`, а также канонический authoring parser
`tools/java/com/solum/engine/vfx/SolumVfxAuthoringCli.java`. Также явно включён
`tools/creator_core/gameplay_preview.cpp`: настоящий offline host adapter того же C++ gameplay core,
не второй исполнитель. Не включены реализации third_party, сгенерированные методы,
Kotlin/HTML/scripts, GLSL/material assets и неактивные ветви C++ preprocessor. Например,
`SolumVfxVertexProjection.comp` — shader resource, а не разобранный C++ API. Это прозрачная
граница охвата, не утверждение, что вне её функций нет.

Результат: `_work/engine_api_inventory/current/inventory.json`, `README.md`,
`by_subsystem/*.md`, `REVIEW_CANDIDATES.md`, `receipt.json`. Markdown — производные страницы;
после изменения кода они требуют обновления. `engine.api_search` перед выдачей проверяет
состав файлов, их SHA256, хеши extractors и целостность самого каталога. При устаревании —
явный отказ/команда обновления; старые строки не выдаются как актуальные. Это проверка на
момент запроса, не блокировка файлов от последующей записи и не проверка всех external headers.

Фильтры поиска: `query`, `subsystem`, `language=JAVA|CPP|all`,
`visibility=public|protected|private|package|all`, `include_partial=false`, `limit=1..30`,
`cursor=NONE`. Ответ ограничен одной страницей; cursor привязан к поколению и фильтрам,
не является авторизацией. Public — видимость объявления; реальная достижимость, JNI,
MCP и Blueprint отдельно не выводятся из этой метки. Длинные сигнатуры явно помечаются truncated.

Статусы `AST_PARSED`, `PARTIAL_AST`, `EXTRACTION_FAILED` относятся к извлечению объявлений.
Неразобранные файлы остаются в manifest с причиной; общий проход не скрывает их и не прекращает
проверку независимых файлов. Даже AST_PARSED не доказывает, что тела/зависимости компилируются.
У C++ `definition=null`, потому что body analysis намеренно пропущен.

Подсказки `TEST_BY_PATH`, `EXPERIMENT_HINT_REVIEW_USAGE`, `USAGE_NOT_CLASSIFIED` не означают
«ненужный код». По ним нельзя удалять файлы или отключать принятый runtime. Аналогично,
совпавшие canonical Java AST bodies — лишь кандидаты на ручной разбор: boilerplate,
overrides и обращения к разному состоянию могут быть законными. Автоудаления нет.

Проверки: `python tools/test_engine_api_inventory.py` — реальные compiler fixtures,
overloads/interfaces/templates/macros, malformed source, пагинация/filters/generation,
изменение/добавление/удаление источника, stale extractor и повреждение каталога. Также
`python tools/test_engine_mcp.py`. Это developer navigation, не новый публичный сетевой API.

## Описанные точки входа

| Возможность | Существующий владелец и вход | Возвращает / условия |
| --- | --- | --- |
| Импорт | `Registry.importAsset(requestedAssetId,type,sourceLocator,displayName,extension,stream,dependencies,thumbnail)` | Atomic receipt и AssetID; повторный импорт сохраняет идентичность; rejected оставляет SOURCE |
| Один ресурс | `Registry.find(assetId)` / `asset.inspect/v1` | Метаданные, не доказательство корректности файла |
| Каталог | `Registry.list(type,query,limit,cursor,expectedGeneration)` / `asset.list/v1` | Не более8 строк одного поколения; параметры и курсор в AUTHORING_CORE |
| Имя | `Registry.rename(assetId,name,expectedGeneration)` / `asset.rename/v1` | Сохраняет AssetID; generation-CAS; без изменения файла ресурса |
| Проверка файла | `Registry.validate(assetId,verifyHash)` | Наличие/размер, опционально SHA256; состояние и expected/actual |
| Проверка зависимостей | `Registry.validateClosure(roots,verifyHash,maxAssets,expectedGeneration)` | Поколение, accepted/reasonCode, immutable checked; roots1..64, budget1..4096 |
| Пакет | `PackageReader.open(file/bytes)` | Ограниченная таблица SLPK и безопасные диапазоны данных |
| GLB из пакета | `PackageReader.readValidatedGlb()` | GLB после проверки контейнера; неизвестный nonempty DEPS явно отклоняется |
| Контейнер GLB | `PackageReader.validateGlbContainer(bytes)` | IOException с причиной; не glTF semantic validator |
| Пространственные запросы | C++ `spatialQuery(existingWorld,kind,origin,delta,half,rotation,mask,excluded)`; JNI `Backend.querySpatial(...)` | [Метры, ориентация, идентичность, лимиты и ошибки](../physics_p2/SPATIAL_QUERIES.md) |
| Двухкостный IK | `SolumTwoBoneIkSolver.solve(rootXYZ,targetXYZ,poleXYZ,upperLength,lowerLength,maximumStretchRatio)` | SOLVED/CLAMPED_REACH/REJECTED, joint/end XYZ; одинаковые единицы координат/длин, ratio1..1.10 |
| Смешивание поз | `SolumPoseTransformMixer.mix(base,action,weight,maxRotationDegrees,output)` | Локальные column-major TRS матрицы16 float, weight clamped0..1, cap в градусах; NaN/Inf отклоняются до записи |
| Retarget-профиль | `SolumRetargetProfile(...)` | Неизменяемая карта имён костей и положительные безразмерные масштабы; это профиль, не новый исполнитель |

`Registry` = `runtime/assets/SolumAssetRegistryV1.java`;
`PackageReader` = `SolumPackageReaderMvp.java`;
`Backend` = `physics/SolumJoltPhysicsBackend.java`.
`engine.api_index` возвращает точный путь owner, symbol и check для каждой строки.

## Время жизни и безопасность

Registry/PackageReader — существующие cold Java-владельцы, не новая симуляция. Новая
математика runtime остаётся C++-first. Реестр синхронизирован в пределах экземпляра;
проверка hash читает payload и может занимать время: не вызывать каждый кадр. Изменения
публикуются после атомарного сохранения. Нет общего поколения со сценой или физикой.

IK/TRS/profile пока существующие Java-владельцы. В этом пакете исправлены их ошибки, а не
создан параллельный C++ solver. Перенос в C++ требует отдельной замены owner с теми же
инвариантами и проверкой подключённого native пути. ReachRatio в IK — отношение запрошенной
дистанции к номинальной суммарной длине, не измеренная растяжка каждого сегмента. При
разрешённом растяжении оба сегмента масштабируются одинаково. У TRS существующий angular cap
ограничивает общий вес смешивания, а не независимо только вращение; это поведение сохранено.

`python tools/test_solum_animation_math.py --after`: фиксированный seed, 2000 IK-сценариев,
1000 TRS-сценариев и входные/immutable проверки профиля. Это численная корректность выбранных
функций, не подтверждение полного retarget на персонаже, жестов, танца или внешнего вида.

Closure использует существующий validate и один снимок метаданных под registry lock,
посещает повторяющиеся/циклические ссылки один раз, не вводит новый запрет всех циклов.
Ограниченный бюджет/непроверенная часть — не PASS. Размер/hash файлов может измениться
после проверки: это не блокировка внешних файлов и не гарантия отсутствия TOCTOU.

GLB: проверяются версия2, длина, границы/выравнивание и порядок JSON/BIN chunks согласно
[Khronos GLB2](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#glb-file-format-specification).
JSON/accessors/URI/extensions должны проверяться существующим glTF loader отдельно;
целостность xxHash SLPK этим тестом не подтверждена. Android cooker исторически пишет
нулевые hashes; не выдавать чтение такого пакета за криптографическую проверку.
Оба существующих пути SLPK→GLB вызывают один readValidatedGlb перед записью cache.
DEPS текущих производителей — только count0. Непустой блок не угадываем и не игнорируем:
для него нужна подтверждённая схема и привязка к Registry, пока получаем явный отказ.

## MCP, Blueprint и доказанность — разные вещи

Наличие строки в индексе не создаёт MCP-команду и не включает её в Blueprint. Для каждого
нового адаптера используется тот же owner, без копирования вычислений. Его параметры,
единицы, ошибки и revision-domain обязаны совпадать с owner. Индекс не содержит Blueprint VM;
`NOT_EXPOSED_BY_THIS_INDEX` не утверждает отсутствие иных старых Blueprint-путей в репозитории.

Индекс проверяет существование символов/тестов и возвращает hashes исходников. Это защита
от устаревшей ссылки, не замена compile/runtime proof. Тесты даны как воспроизводимые команды,
а не вечный PASS. Изменённые исходники требуют относящихся к ним проверок.

Перед добавлением функции: найти owner → использовать/расширить его → подключить адаптер
при необходимости → проверить → обновить этот индекс и контракт. Не создавать новый manager
только потому, что нужная функция не встретилась в текущем контексте агента.
