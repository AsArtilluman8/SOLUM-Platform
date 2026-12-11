# SOLUM Termux Hardware Oracle

Permanent, APK-independent physical-cost probes for the target Android GPU.

- Production runtime is never changed.
- Every test has a stable `TEST_ID` and deterministic input.
- Vulkan timestamp queries are the GPU authority; unsupported timing fails closed.
- Results are machine-readable JSON and remain `PROBE` evidence only.

Run:

```sh
bash tools/device_reality_lab/hardware_oracle/run_oracle.sh [output.json]
```

The first suite measures CPU decision primitives and Vulkan compute/dispatch/barrier costs. Add
new domains to this single runner instead of creating unrelated scripts.

Surface evaluation cost suite (isolated compute fixture, **not** Solum FPS):

```sh
SOLUM_ORACLE_SUITE=SURFACE_CACHE SOLUM_SURFACE_LAYOUT=TEXEL \
  bash tools/device_reality_lab/hardware_oracle/run_oracle.sh /exact/new/result.json
```

Layouts: default scalar SSBO, `VEC4`, `TEXEL` (same 48-byte bits via integer texel-buffer
fetch), `TILE_LOCAL` (same-frame workgroup sharing with a separate local-replica fixture).
Each has 24 cases: 1/4/16 visible requests per discrete surface address, 0/6.25/25/100%
dirty records, coherent/scattered access. Each case has two warmups and 12 AB/BA pairs.
The source and candidate of each pair have identical current view and surface revisions.
Candidate timing includes dirty preparation, the inter-dispatch memory barrier, cache
reads and current resolve. Initial population is separately measured and must be amortized.

Readback checks all 262,144 RGB outputs at the last pair of each case, then tests stale
generation fallback with updates deliberately omitted. No stale value may be used.
The shader uses deterministic material-like inputs and an SH polynomial plus a current
view/direct/transmission/visibility fixture. It is not full Filament PBR, true scene
coverage, or a certified approximation of continuous UV/normal/roughness filtering.
No source scene pixels, eligible Main Color milliseconds or claimed FPS are derived from it.
The local-replica fixture differs from the persistent-cache fixture; compare only against
its own SOURCE pairs. CPU scheduling and native renderer integration cost remain unmeasured.
New runs record shader/SPIR-V/JNI hashes before temporary binaries are removed.

Late-lighting prerequisite (isolated raster fixture, **not SOLUM FPS**):

```sh
SOLUM_ORACLE_SUITE=LATE_LIGHTING bash tools/device_reality_lab/hardware_oracle/run_oracle.sh /exact/result.json
```

One suite only:540x1176,RGBA16F,D32,1sample. DENSE contains141120 procedural thin,
overlapping current triangles; CONTROL is one coherent fullscreen triangle. Forward and
late use the same alpha function, interpolated UV and24-light GGX/Smith/Schlick code.
Late stores UV losslessly in one64bit integer current-surface attachment, then shades via
an input-attachment subpass. Depth/lighting are always current; no previous RGB reuse.
Timestamp includes geometry,attributes,transition,resolve,and final output store.
Subpass merging is explicitly UNPROVEN.2warmup rounds+12interleavedAB/BA pairs per fixture.
Full HDR/coverage readback follows the end timestamp and is not in timed samples.
Separate no-light transport controls estimate incremental attachment/resolve cost, never
replace either primary path. The predeclared screening gate is dense>=25%paired median
net with>=10/12wins,coherent regression<=15%,finite/byte-identical HDR and coverage.
This deliberately adverse quad fixture establishes hardware possibility only: actual
scene lighting cost,helper frequency,material lowering and scene overhead remain Gate B/C.

Motion-aware/interleaved Tessera value probe (isolated compute fixture, **not SOLUM FPS**):

```sh
SOLUM_ORACLE_SUITE=MOTION_AWARE_TESSERA \
  bash tools/device_reality_lab/hardware_oracle/run_oracle.sh /exact/new/result.json
```

The SOURCE evaluates a deterministic stable material/light basis per visible sample and then
the current view plus moving foreground. The candidate persists only a 48-byte world-space
basis, refreshes alternating halves, resolves the current camera/view for every sample, and
renders the moving foreground CURRENT. It never reads previous screen RGB. Two warmups and
12 A0/candidate/A1 brackets include update, barrier, basis reads and current resolve. Six
static/pan/reversal/dynamic frames are read back and compared. This proves or rejects only
the isolated hardware primitive; actual scene eligibility, representation construction and
Filament integration remain unproven.
