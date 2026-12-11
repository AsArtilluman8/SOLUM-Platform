# Existing engine authoring boundary

Start with `engine.api_index {}` and [the shared API guide](ENGINE_API_INDEX.md) to find existing
owners/contracts/checks before implementing a duplicate. This offline navigation is NOT execution
authority: `engine.catalog` still returns the actual permission-filtered registered operations.

Owner: `SolumAuthoringOperationV1.Dispatcher`. It is not a second scene or resource database.
Invoke on the domain's owning thread. No thread transfer or live Android bridge is implied.

`catalog(authority)` exposes immutable operation names, argument types, required permission,
and mutability, filtered by that authority. Executors and renderer references are not exposed.
Authority must originate from a trusted host; never accept client-supplied permissions as authentication.

## Resource operations

`SolumAuthoringAdaptersV1.registerAssets(dispatcher, registry)` registers:

| Operation | Permission | Arguments | Revision |
| --- | --- | --- | --- |
| `asset.inspect/v1` | `asset.read` | assetId: ASSET_ID | observed registry generation in receipt |
| `asset.rename/v1` | `asset.edit` | assetId: ASSET_ID, displayName: STRING | expectedRevision is registry generation |
| `asset.list/v1` | `asset.read` | assetType: STRING, query: STRING, limit: FLOAT, cursor: STRING | first page discovery or generation-checked continuation |

### Resource discovery

List reads the same registry instance, not the filesystem. `assetType` is an exact AssetType name
or `ALL`. `query` is a case-insensitive literal substring of displayName or AssetID (Locale.ROOT);
`*` means no text filter. Query length is at most 128 Java characters. `limit` must be an integer
1..8, represented by the existing FLOAT wire type. `cursor: "NONE"` starts a new listing.
`expectedRevision: "0"` discovers the current generation on the first page; a positive revision
requires that exact generation. Results are sorted by AssetID, independent of mutable names.

Actual values contain `generation` and `count` as decimal STRINGs, `hasMore` BOOLEAN,
`nextCursor` STRING (`NONE` when finished), and indexed fields `items.0.assetId` (ASSET_ID),
`items.0.displayName`, `items.0.assetType`, `items.0.revision`, `items.0.derivedBytes` (STRINGs).
At most 44 typed values are returned, within existing SLA1 limits. No nested JSON/wire change.

For continuation send the returned cursor, generation as expectedRevision, and the same normalized
query/type. Page size may change. Any committed registry mutation invalidates old cursors:
`REGISTRY_GENERATION_CONFLICT`, no items. Restart discovery, do not stitch different generations.
Changing filters with a cursor rejects; malformed/unknown anchors reject. No-op and failed writes
do not invalidate cursors. Cursors are bounded stateless positions, NOT authentication tokens.
Permissions are checked on every call. A snapshot with the same generation can be reopened;
there is no cross-process snapshot locking or historical snapshot retention.

Use a **new request_id for each fresh read/page**: Dispatcher deduplication deliberately returns
the original receipt for repeated IDs, including reads. List is metadata discovery, not GLB,
dependency or payload validation. It performs no payload I/O or persistence writes. Selection
uses O(page size) temporary references; no full registry copy/sort or per-frame polling.

Resource identity is returned in actualValues.assetId, **not** receipt.entityId.
Inspect does not hash payload bytes or claim that derived content is valid; use the registry's
existing validation owner when content proof is required. Inspect reads current metadata;
its expectedRevision is not a compare-and-read requirement.
Rename is atomic relative to calls on the **same registry instance**. It does not establish
cross-process locking. The existing app-private AtomicStore owns persistence; no parallel store.
Rename preserves AssetID, payload, provenance, dependencies and thumbnail. No-op retains generation.
Stale generation, read-only authority, missing permissions and failed persistence reject.

The existing Activity registers asset operations on its Coliseum dispatcher. An opt-in debug
local transport now calls THIS dispatcher. The installed APK does not contain this new code yet.
MCP exposes `engine.catalog` and `engine.execute`; it does not create a host registry or silently
launch/install an APK. Existing VFX MCP remains separate and unchanged. Do not implement a Python
registry or pretend a host instance is the Android application's registry.
Do not pass scene revisions as registry generations; they are distinct owner domains.

An executor exception has unknown downstream state/revisions (-1), not a rollback guarantee.
Receipts are bounded in-memory deduplication, not an enduring exactly-once journal across restarts.
Clients must re-inspect after restart or unknown-state failure before issuing a new mutation.

No deletion operation: absence of external scene references has not been established.
No project/map selector, UI redesign or Blueprint VM is introduced by this change.

## Evidence and limits

`python tools/test_solum_node09_authoring_contract.py`: real production dispatcher, adapters and
registry on host; permissions, stale revision, duplicate request, write-failure retention,
rename/reopen, immutable filtered catalogue and unknown-state exception receipt.
`python tools/test_solum_node07_asset_registry.py`: existing identity/import/persistence regression.
Activity registration has source checks only; current APK install/update deferred by owner.
No device performance or visual acceptance is claimed.

## Local Android channel / SLA1

`SolumAuthoringLocalBridgeV1` is a thin Android API adapter, not portable simulation logic.
It exists only while the existing Coliseum dispatcher is bound. Activity starts it only when
the application is debuggable AND its launch Intent has boolean `solum_authoring_bridge=true`.
Release/non-opt-in builds do not expose the channel. No UI controls or automatic startup were added.
When an updated APK is eventually installed, enable the existing Gameplay Lab/Coliseum path;
the channel does not create a scene itself. The existing manifest now declares package visibility
for `com.termux`, not a new exported component or permission.

Transport: abstract Unix socket `com.solum.engine.authoring.v1`, no TCP/network listener.
The app verifies peer UID against PackageManager's installed `com.termux` UID before reading.
This explicitly trusts **all processes under the Termux UID**, not individual cx accounts.
The Python client resolves the exact installed `com.solum.engine` package UID via Android `cmd`
and verifies the socket server through kernel SO_PEERCRED before sending any request. If package
lookup/namespace/SELinux does not allow this, fail closed; do not weaken the UID checks.
No auth file, token, caller-supplied UID/authority, arbitrary endpoint or executable is accepted.
Host authority grants `asset.read`/`asset.edit` and scoped `scene.document.read`/`scene.document.write`.
Generic `scene.edit` is NOT exported. The document operations below are source-level bindings;
their presence in an old installed APK is not implied.

SLA1 framing: big-endian int32 byte length (5..65536) followed by payload. Payload starts
int32 0x534c4131 then action byte 1=catalogue or 2=execute. UTF-8 fields use int32 byte length,
max4096. Execute carries requestID, operation, signed int64 expectedRevision>=0, argument count
0..64, then name/type/value pairs. Types follow the six existing ValueType names; float32,
float3, strict byte boolean or UTF-8 string. Duplicate names, invalid UTF-8, nonfinite floats,
truncation and trailing bytes reject before domain execution. Response byte 0 is causal error,
1 is actual filtered catalogue, 2 is actual Dispatcher receipt. Source is the authority for layout.
MCP JSON represents revisions as decimal **strings**, preserving int64 through JS clients.
`expected_revision` belongs to the chosen operation owner, not a global world revision.

One worker, one active client, one queued owner request. Socket I/O timeout2s; owner wait3s;
Python total socket timeout5s. Owner work posts to Activity's main Handler. Timeout removes/cancels
queued work; already-running work may have committed, so an unknown-state receipt never promises
rollback and the client never auto-retries. Activity release closes the server/client and cancels
pending work. No per-frame polling or thread/registry per request.

Example engine.execute arguments (dry-run defaults true; false is required for execution):

```json
{"request_id":"rename-unique-1","operation":"asset.rename/v1","expected_revision":"7",
 "arguments":{"assetId":{"type":"ASSET_ID","value":"asset-id-from-import-receipt"},
              "displayName":{"type":"STRING","value":"Stone"}},"dry_run":false}
```

`python tools/test_engine_mcp.py`: 13 checks for dry-run/no I/O, schema, int64/typed values,
response bounds, real host Unix socket/SO_PEERCRED rejection, correlation and no automatic retry.
`test_solum_node09_authoring_contract.py`: Python-generated binary request -> actual Java
Dispatcher, and actual Java rename receipt -> Python decoder; all six value types and int64.
`check_engine_authoring_device.py --output <new-work-path>`: real Android LocalServerSocket,
HandlerThread, canonical registry and AtomicFile in an isolated source overlay, no APK install.
First run `_work/authoring_resources_20261112/android_channel01/receipt.json`: 10 checks PASS.
This does NOT establish the installed app sandbox's SELinux/UID crossing, Activity lifecycle,
package visibility or a real MCP->updated APK roundtrip; those remain deferred device integration.

## Scene document operations (Creator Core source slice)

`registerColiseumDocument(dispatcher, controller, documentFile)` routes to the resident
`SolumColiseumController`, the existing document/history/physics-restoration owner. No second
serializer, scene store or Project Manager. Call on the same serial owner thread as transforms.
`documentFile` is supplied only by the trusted host; clients cannot choose a path.

| Operation | Permission | Exact arguments |
| --- | --- | --- |
| `scene.document.inspect/v1` | `scene.document.read` | empty |
| `scene.document.save/v1` | `scene.document.write` | documentId: STRING |
| `scene.document.reload/v1` | `scene.document.write` | documentId: STRING, discardChanges: BOOLEAN |

Inspect discovers the current identity/state; its expectedRevision is not a CAS condition.
Save/reload require the returned `documentId` and **ownerRevision** as expectedRevision.
Do not use documentRevision: reload can restore an earlier persisted value. Revisions are decimal
STRINGs on the existing wire. `dirty` is BOOLEAN; schema, editorMode, documentStatus and ownerStatus
are STRINGs. Identity is a document, not a scene entity (receipt entityId `NONE`).

Wrong identity/version reject before owner I/O. Dirty reload requires `discardChanges=true`.
The existing explicit Reload button retains its discard behavior and now uses this same Dispatcher;
the initial scene bootstrap reload remains internal. Host file remains
`getFilesDir()/solum_coliseum_layout_v1.json`; the historical filename does not change the real
payload schema `solum.coliseum.document/v3`. The owner retains source/hash/physics checks.

Owner save/reload boolean rejection does not prove complete rollback of downstream physics.
Such a receipt has before/after revision `-1`, reason
`SCENE_DOCUMENT_OWNER_REJECTED_STATE_REINSPECT_REQUIRED`, and actual owner readback.
`changed=false` in a rejected receipt is not a no-mutation guarantee. Re-inspect, never blindly retry;
transport timeout has the same unknown-state caveat. A replayed request ID returns a duplicate,
not new I/O. Read-only principals cannot write even when carrying the write permission name.

`test_solum_node09_authoring_contract.py` exercises the actual Java owner guards, readback,
preview rejection and missing-file rejection, plus source routing. Successful Android AtomicFile
save/reload and Activity lifecycle are **UNAVAILABLE / deferred**, not host PASS. No application,
Gradle, native or AAR build/install is required by this source slice.

Java `src/main/java` changes enter a future ordinary compilation. Changed C++ source must also
be compiled and its resulting native library packaged in that future build: current prebuilt
`.so`/AAR inputs do not refresh themselves.

General gameplay Blueprint is a separate required Creator Core capability, not a rename of this
Dispatcher or VFX GraphSession. See [the source-grounded plan](../creator_core/PLAN_RU.md).
