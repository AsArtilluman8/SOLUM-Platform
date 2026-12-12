# SOLUM Anvil — MCP authoring

Transport: existing `solum_mcp_server.py serve-stdio`. C++ rules:
`apps/engine/src/main/cpp/creator/SolumAnvilProfile.h` and the existing
scene document. Tool metadata is in `tools/list`. Put `dry_run:false` in
the tool arguments to execute. Dry runs do not prove semantic validity.

| Tool | Input and result |
|---|---|
| `anvil.create` | `document_id` = scene UUID, returns blockout v3 document, revision 1. |
| `anvil.apply` | `document`, `expected_revision`, 1–24 `operations` (`insert` / `replace` with a `prism`; `depth` with `entity` and `value`; `erase` with `entity`; `press_loft` as below). Returns a whole validated candidate or a causal reject. No file I/O on user state. `erase` is offline-only; reopen the validated document for live preview. |
| `anvil.inspect` | `document`; returns its ID/revision, points and triangles (`[i,j,k,faceId]`) in metres. Front/back IDs 2/1, side IDs from contour corner IDs. Optional `uv0:true` emits a per-corner chart for cooked spine surfaces. |
| `anvil.measure` | `document`, `entity`, 1–12 `queries`. `section` clips actual triangles against a world-axis plane; `ray` reports the entry/exit intervals and thickness in metres. Axis X takes `[y,z]`, Y takes `[z,x]`, Z takes `[x,y]`. Tangencies and non-alternating crossings are `AMBIGUOUS_SURFACE`, not a fake thickness. |
| `anvil.compare_view` | `document`, pinhole `camera` (yaw/elevation and fov_y in degrees), 3–12 named image points and corresponding model selectors, and two anchor names. Outputs aligned 2D landmark deviations in units of anchor separation. Does not infer unseen geometry, full silhouettes, occluded visibility or unspecified camera calibration. |
| `anvil.review.silhouette` | `document`; `camera:{yaw,elevation,distance,target,fov_y,aspect}`; `reference:{include,exclude,regions}`. Fixed-budget projection of the native inspected triangles (max side 256 px) and explicitly annotated 2D polygons. Reports total and per-region IoU, missing/excess pixels, clipping and a PNG difference map in `overlay_png_base64`. No file or document writes. |
| `anvil.review.spine` | `document`; `targets:[{id,entity}]` (1–12 named, unpatterned spine entities). Measures cooked ring-center paths, section spans, angles and arclength in metres/degrees. This diagnoses a shape, not a rig, anatomical joint axis or contact. |
| `anvil.solve.grip` | Cold authoring proposal; `chains:[{id,root,target,lengths}]` (1–5 chains, four segment lengths in metres), `forward`, `normal`, `max_wrist_shift_m` XYZ and `tolerance_m`. Optional `wrist_pivot` and `max_wrist_rotation_deg` together enable rigid palm rotation about the reference across/forward/normal axes, in that order. Preserves distances between knuckle roots and link lengths. Returns proposals and endpoint residuals, never writes; `ok` is not a contact verdict. |
| `anvil.layout` | Same `document`, expected revision and `layout` with `model_id` plus unique `placements` (ID, position, yaw). Geometry follows the current passed model; the saved layout holds no triangles. |
| `anvil.character.create / .shape / .inspect` | Create a model ID; revisioned edits to torso/height, optional `anatomy`, `finish`, or `head`; resolve the C++ surface/garment. `anatomy` takes `arms_out` (0: donor neutral, 1: T), `head_scale`, `head_depth` and optional `figure`: `bust` and `glute` (0–1.5); `arm_slender`, `finger_slender`, optional `waist_fullness`, `volume_spread` and `glute_roundness` (0–1). `volume_spread` mixes toward broader bust/glute support. `glute_roundness` separately blends the rear morph toward a longer hip-to-thigh taper; it is not extra size or a mass constraint. Omitted/zero fields retain the prior profile. Static authoring, not a rig or in-app integration. |
| `anvil.material.bake` | Typed procedural material recipe returns sRGB base color and linear glTF metallic/roughness and normal maps, all RGB8 hex. Repeatable bricks, brushing and cloth weave; no general graph or automatic UV unwrap yet. |

Cold asset review fixture: `python tools/creator_core/check_anvil_portrait_reseat.py --wall-uv`
uses revisioned MCP edits and `review_anvil_character.py` on the exact known GLB.
It records front-placement clearances, cuff witnesses, screen-ray identities,
texture roles and collapsed UVs. The UV correction is limited to selected
untilted warped sidewalls in the derived GLB, not general unwrap. Screen rays
do not measure shaders, and material wiring does not accept look or expression.

`tools/creator_core/check_anvil_portrait_blockout.py` registers five head
proxies and reports independent hand, shoulder, cup and hair errors before
authoring. `check_anvil_portrait_aperture.py` reuses existing v3 transactions:
fit a single opening over cooked orbit depth, make both lid rims from that
opening, and project one editable look target into both iris maps. Its
before/after rim lift is measured on cooked geometry. The look direction is
a UV preview parameter, not a spherical eyeball, facial rig or accepted likeness.

`check_anvil_portrait_secondary.py` places the nose and cheek relief on the
same head surface, then fits the lip strips and straw. It checks the cooked
straw cap against both lip triangle surfaces and the head's front depth. It
does not prove global collision-free contact, pressure or facial animation.

Reusable cold detector: `python tools/creator_core/review_anvil_quality.py
--document SCENE --output NEW_REPORT`, optionally with `--bindings JSON`
and the tightly paired `--preview GLB --receipt RECEIPT`. It checks welded
native topology, typed texture wiring/UV and explicit 3D mirror-plane or
2D view bindings. The reference bounds are projected geometry, not visible
pixels. Without a declared tolerance asymmetry is an observation. Cooked
spine lengths are not a rig/IK or validity of anatomy. Negative controls and
two real fixture assets: `check_anvil_quality.py --output NEW_REPORT`.

`surface_marks` is an optional role contract: named `host_entity` and
`forbidden_solid_id` for a known flat mark. The detector distinguishes a
remaining raised solid from an unverified or bound host color map; it does
not infer tattoo design from pixels. `check_anvil_portrait_forms.py
--surface-art` exercises a color-only mark with a saved stroke recipe and
per-corner UV charts. Neither a new native standalone decal runtime nor a
global UV remesher is involved.

Character v3 adds optional `shape.finish:{face,contour}` (0–1). The face
pass deforms the continuous head and eye region from source joint markers.
Contour fairing is restricted to shoulder/hip patches. Original topology
IDs remain stable. Omission retains the finish. This is static authoring.

Character v4 uses `shape.head` on the same transaction. Supply
`{neck_offset_m,height_m,ear_scale,stations,front_reliefs}`: ordered loft
stations `[t,halfWidthM,frontM,backM]` and bounded facial reliefs
`[centerXM,t,radiusXM,radiusT,depthM]`. Omission retains the recipe; null
removes the replacement (other body edits remain). At inspect the native
owner clips one neck loop, patches it to the authored head with shared
indices, and rejects incompatible topology. Retained donor vertex IDs
are unchanged; cut IDs start at 100000, authored head IDs at 200000.
These synthesized IDs are not rig weights, source-head correspondences,
or arbitrary remesh persistence. Donor eyes and head markers are not
exported for custom heads. `headWeld` reports the seam; preview skin is one
periodic material across it, not a production skin texture asset yet.

A prism stores metre-space `origin`, `depth`, `yawDegrees` and a CCW
`ring` of `[stableCornerId,x,y]` entries. Optional `finish`:

- `round_caps`: convex profile, actual radius in metres, 1–8 segments.
  Both end rims are rounded; not a bevel on arbitrary individual edges.
- `arc_vertical` / `arc_horizontal`: sweep a profile along a circular
  arc, `depth` is arc length, `amount` is signed degrees, `steps`
  is the number of longitudinal segments. Curves up to a half-turn.
  Invalid radii, axis crossings, degeneracy and over-budget output fail closed.
- `loft`: convex profile, 2–16 ordered stations with
  `[t,xScale,yScale,xOffset,yOffset]`, and 1–8 segments per interval.
  Interpolation uses monotone cubic slopes between stations. This is
  a shared section contour across the stations, not arbitrary NURBS.
  `inspect` also emits `triangleBands` (0 caps, 1-based interval)
  aligned with triangles, for derived surface/material selection. It is
  a positional selector; not an ID that survives station insertion.
  Optional `radial` profiles have a kernel `pivot`, 1–6 angular samples
  per edge, and one row of corner weights per station. The native `press_loft`
  edit takes `entity,corners,center,span,amount`; it pushes/pulls selected
  corner IDs through a normalized longitudinal region with smooth falloff.
  It keeps the station aspect ratio and rays fixed to avoid folded strips.
- `hollow`: convex profile surrounding local zero, `steps=1`, and
  `amount` equal to its inner/outer scale ratio. It creates annular end
  caps and real inner walls, with the top bit set on the original ID of the
  corresponding outer wall. Optional `rings`: 2–12 stations
  `[t,innerScale,outerScale]` shape the same closed ring along its depth.
  This is a radial profile, not a general Boolean system.
- `warp`: warps a planar extruded outline, including its open cutouts,
  using 1–8 compact stamps `[x,y,radiusX,radiusY,height]` in local metres,
  with 1–3 shared-edge subdivisions. Positive and negative stamps share
  the same kernel; both sides receive equal displacement. This is not an
  arbitrary volume cut or welded merge. All recipe edits are revision-checked.
- Optional `loft.frontStamps` uses the same compact, signed stamp shape on the
  front half of a non-radial loft. One bounded shared-edge subdivision and a
  smooth depth weight give local recesses and relief while keeping the back
  and projection fixed. Total absolute displacement is limited to 28% of
  loft depth to preserve depth order. This is editable relief, not an
  eye-socket Boolean, facial rig or recovered anatomy.
- Optional prism-level `polar:{count,pivot,phase}` repeats the same edit
  around the local extrusion axis (2–24 copies, phase in degrees). Geometry
  is budgeted after expansion; copied motifs share the source face keys.
  This does not weld intersecting parts or make every copy separately authorable.
- `finish:{mode:"pierced",steps,stamps,holes}` builds two planar
  caps with through-apertures and consistently oriented outer/inner
  walls; optional bounded warp is applied to the closed mesh. `holes`
  are 1–8 separate CCW polygons of `[cornerId,x,y]` in local metres
  (120 points total across outline and holes, unique IDs across all loops,
  0–2 warp subdivisions). Intersecting, touching, outside or nested loops
  reject the transaction. C++ verifies cap area and directed mesh edge
  multiplicity before accepting. The offline host helper compiles the
  already present, BSD-licensed Poly2Tri donor from Assimp; the input
  cache hashes include those sources. If not linked, the native finish
  fails closed with `ANVIL_PIERCE_BACKEND_UNAVAILABLE`. No APK/runtime
  binding is implied, and this is not general solid Boolean subtraction.
- `finish:{mode:"spine",steps,guide,knots}` sweeps the same closed contour
  over a cubic path through 2–16 local XYZ controls. Each row is
  `[x,y,z,widthScale,heightScale,rollDegrees]`; `depth` scales the local
  path only, not the profile, and `guide` gives the initial profile's Y
  direction projected onto the plane perpendicular to the tangent.
  A transported frame limits incidental twisting; author roll is applied
  separately. There are 2–8 segments per interval. Cap/corner face IDs
  and bands survive control edits that keep the profile and knot count.
  Duplicate/too-close points, near reversals, parallel guide, degenerate
  triangles and the existing cooked-point budget fail closed. This is
  not a general distant-surface self-intersection or collision solver.

Editable portrait presets live in `tools/creator_core/anvil_portrait.py`.
They generate source parameters for ordinary `anvil.apply` operations:
head proportions and jaw, eye gap/size/iris/lids, nose, lip curve, neck
and shoulders. `Hand` adds a posed palm and individual finger length,
bend and spread, with an independent wrist frame and either thumb side.
These are fitted closed components, not a welded skin or animated hand rig.
Hair/garment profiles on the same route may taper, turn
and twist. A review-only palette/ramp is stored next to the authoring
recipe, not presented as a saved engine material or a rig. Run
`check_anvil_pins_portrait.py --prepare-only` for bounded recipe validation;
without the flag it exercises C++ save/reopen, stable IDs and rollback.

For attached portrait features, `Portrait.fit_front` takes named curves,
named solids and small offsets. It uses `anvil.measure` to sample front
depth along the guide, then emits ordinary `replace` commands. It rejects
missing surface points rather than leaving an unreported floating feature.
It binds in the document's front XY plane; a general screen-ray pick is
not yet part of the API. A posed hand may also use explicit named tip pins
and distal nail pieces, not a continuous skinned hand.

For grip review, prefer `anvil.measure` on the actual cooked cup and finger
surfaces from two axes (`check_anvil_grip_contact.py --axis x` in addition to
the default Z), followed by `anvil.solve.grip` proposals. `check_anvil_palm_fit.py`
exercises a rigid wrist and estimates outward pad targets from local cup surface
samples. This is not a full hand rig, a collision solver or sensor-based recovery
of occluded geometry. An endpoint hit must not be used as a substitute for pad
contact, thumb opposition or cuff alignment.

### Reuse the grasp gate on a different model

1. Record only visible reference anchors as observations. Use actual object
   geometry, palm anatomy and the thumb for hidden contact constraints. Mark a
   tucked finger as `optional` if it need not touch the object.
2. Bind the editable spine IDs and object solid IDs. The small JSON binding
   contains `digits: [{id, entity, role, lengths_m}]` and
   `objects: [{id, entity}]`. Roles are `support`, `opposition` and `optional`;
   unknown nominal lengths are omitted and reported, not inferred from a bent pose.
3. Run `python tools/creator_core/review_anvil_grasp.py --document scene.json
   --bindings grasp.json --output grasp_review.json`. One command checks the
   native cooked links and span samples along at least two axes. Treat confirmed
   overlap or link drift as a failed candidate. `REQUIRED_PAD_CONTACT_NOT_DEMONSTRATED`
   or `SECOND_AXIS_NOT_VERIFIED` means gather better evidence; a hit alone does
   not prove a grasp. The report never changes the scene.
4. Solve rigid palm + fingers with constrained lengths, verify opposing thumb,
   cuff and self-collision separately, then review front and side. Don't correct
   squeezed fingers by moving only tips or polishing nails.

Regression controls: `python tools/creator_core/check_anvil_grasp_reuse.py`
checks the same analyzer on a box and a cylinder using actual native documents.

The C++ `anvil.material.bake` pattern `fibers` generates seeded longitudinal
color/roughness/normal variation. It needs authored UV direction; passing a
map alone will not orient the fibers against the hair flow. Character review
exports can bind explicit UV coordinates. This is not automatic retopology,
unwrap, strand dynamics or physical anisotropic shading.

With `anvil.inspect(uv0:true)`, a spine emits
`uv0Basis:SPINE_ARCLENGTH_PERIODIC_V1` and `uv0Corners`, in the order of every
triangle corner. U follows the base ring perimeter and splits at the first
corner (use repeat for tileable maps); V follows cumulative sampled centreline
arc length, not world height. Caps are separately planar, with positive UV
winding. Old calls and non-spine geometry are unchanged; this is a periodic
material chart, not unique atlas islands for baking. Request at most 20,000
chart corners. The GLB review packer uses these UVs unless an explicit
binding overrides them. `check_anvil_spine_uv.py` checks the same route on
a curved lock and a woven seam trim, with native PBR maps and packed UVs.

Save the returned authoring document, not GLB. `anvil.inspect` and
`anvil.layout` can re-read it from the MCP client's serialized document.
This path does not publish to a live Android world or provide Undo, drag,
general topology, free spline or Boolean editing.

Repro: `python tools/creator_core/check_anvil_architecture.py`,
`python tools/creator_core/check_anvil_props.py`. Target screenshots use
`tools/creator_core/render_anvil_stills.py`; independent Filament/Vulkan
offscreen readback is not in-app or Play evidence.

Coupe tests: `check_anvil_pins_coupe.py` records part edits and the actual
arch/skin probes; `check_anvil_reference.py` saves a hash-bound comparison
against approximate manual points on the original Pins side view.

For silhouettes, use a shared framing and normalize polygons/region boxes
to `[0,1]` with image Y down. `include` unions polygon coverage, `exclude`
subtracts it; an optional comparison region is `{id,box:[xmin,ymin,xmax,ymax]}`.
An optional `reference.calibration` accepts `landmarks` (same entity and selector
as `compare_view`, `pixel` normalized), separate `fit_ids` (3–8 non-collinear
landmarks) and `check_ids` (1–8 holdouts), and `max_error_height` as a fraction
of image height. Fits bounded 2D scale/roll/translation using native projected
points and reports residuals honestly; high residuals mark the overlay diagnostic.
The receipt is geometric coverage, not photometric scoring, 3D camera solving,
hair-alpha evaluation, or artistic acceptance. Near-plane intersections
reject instead of guessing depth. `check_anvil_silhouette.py` exercises exact
triangle, subtractive hole, offset and invalid camera cases; it also runs
the MCP tool on the brunette and saves a local diagnostic PNG and JSON.

### Live review on Android (no APK change)

On the same `serve-stdio` process, call `anvil.preview.open` with a validated
document, `camera:{yaw,elevation,target,distance}` (degrees, metres) and a
review `palette` keyed by entity ID, values `[linearR,linearG,linearB,metallic,roughness]`.
With `dry_run:false`, it returns a session token, current document revision,
the absolute frame path and SHA, backend and elapsed times. Read the image
before the next update, or copy it first: `current.png` is replaced only
after a fresh readback, and closing the session removes transient files.

`anvil.preview.apply` accepts the session, its current revision and the
same typed operations as `anvil.apply`. It uses the native document owner
and uploads the touched renderables into the same Filament scene. It returns
the full validated candidate for the caller to explicitly save, and the
new capture. Other renderables, camera and lighting stay resident. Current
CPU inspection still cooks the candidate document; this is not incremental
CPU meshing or continuous video. If device publication fails, close the
viewport and keep the previous canonical document. Stale native revisions
are rejected without replacing the frame. `anvil.preview.close` releases
the viewer; there is no network listener or running editor UI.

Scope: one viewer, up to 12 returned frames, idle exit after 120 s, 1280×720
Vulkan. Uses existing device SDK, Filament jars, JNI and existing APK only
as its classpath, not as an installed or rebuilt editor. Standard thermal,
RAM and disk checks remain in force. Repro: `check_anvil_live_preview.py`
reopens the first portrait, adjusts one curl, restores it in the same worker,
and checks the old revision is rejected. Keep timing and artistic review separate.

### Roles, saved instances and role selection (P1, 2026-12-04)

A prism may carry an optional `role` (`^[a-z0-9_.-]{1,32}$`). It is a selection and
instancing key, not a material or a class. Three `anvil.apply` operations use it:

- `{"op":"instance","instance":{"id","role","placements":[{"id","origin":[x,y,z],"yaw_degrees"}]}}`
  inserts or replaces a saved instance record. Every prism with that role is re-emitted at each
  placement (yaw about +Y around the world origin, then translation) in addition to its own
  authored position. Copies are references: editing one source prism updates all copies.
  Up to 16 records / 256 placements per document. A placement equal to identity is rejected
  (`SCENE_INSTANCE_DUPLICATES_SOURCE`, it would z-fight the source).
- `{"op":"instance_erase","id"}` removes a record.
- `{"op":"role_move","role","offset":[dx,dy,dz]}` translates every source prism with the role.
  Empty selection rejects (`ANVIL_ROLE_SELECTION_EMPTY`).

Erasing or re-roling the last prism used by an instance rejects the whole transaction
(`SCENE_INSTANCE_ROLE_EMPTY`). `inspect` emits copies with `placementId = "<instance>:<placement>"`;
`anvil.layout` on a document with instances fails closed (`ANVIL_LAYOUT_WITH_INSTANCES_UNSUPPORTED`).
Documents without roles/instances encode exactly as before. The reply budget
(16384 points / 32000 triangles) still applies after expansion.

Human path (same C++ core, no GUI): the CLI now parses object/array arguments as JSON or `@file`:

    python tools/mcp_server/solum_mcp_server.py call anvil.apply --no-dry-run \
      --arg document=@scene.json --arg expected_revision=14 --arg operations=@ops.json

Acceptance: `_work/anvil_3d_20261121/claude_level_design_01/stage2/check_p1_instances.py`
(6 dining groups from 9 source prisms in 3 calls; one replace updates 24 chair backs;
save/reopen with stable IDs; 4 rejects; reuse on a 13-bay balustrade).

### P3 — mouldings and turned parts (2026-12-04)

- `finish:{mode:"sweep",steps:1,guide,knots}`: the ring (profile, edges may be ≥ 2 mm) is swept along a polyline of
  2–16 local points `[x,y,z,1,1,0]` (scales/roll must stay 1,1,0). Joints are mitred (stretch ≤ 4×, i.e. turns
  < ~150°), both ends are flat capped. `guide` is the profile +Y direction for the whole path; profile +X is
  `guide × tangent`. Use for baseboards, chair/picture rails, cornices, casings, rails, posts (path along +Y).
- `mode:"sweep_loop"`: same, closed polyline (≥ 3 points), mitred at every corner, no caps: panel frames,
  bolection mouldings, mirror/picture/door frames. Walk the loop so that profile +X points outward.
- `finish:{mode:"revolve",steps}`: lathe. The ring is a closed CCW profile in (radius ≥ 1 mm, height), revolved
  360° about local +Y through `origin`, `steps` = 8–64 segments, `depth` must be 1. Bottles, cups, saucers, pots,
  table pedestals, lamp bodies, balusters. Handles/spouts are separate parts (spine).
- Guided rebuild evidence vs UE reference meshes (visible-surface Chamfer): wall panelling 0.07 cm (wainscot zone),
  column 0.18 cm, wine bottle 0.14 cm, saucer 0.02 cm, round table 0.01 cm, table lamp 0.015 cm.
  Judge and hint tools: `_work/anvil_3d_20261121/claude_level_design_01/rebuild/` (anvil_judge, section, quad_view).

## P4 — прямое редактирование сетки: `anvil.mesh.eval` (2026-12-04)

Рецепт `solum.anvil.mesh_recipe` v1 = `base` + `ops` (по порядку) + `modifiers` (без разрушения исходника). C++: `SolumAnvilEditMesh.h`, `SolumAnvilEditRecipe.h`.

- base: `box{size,center}` | `cylinder{radius,height,segments,base}` | `grid{size[2],divisions[2],center}` (метры, **Y вверх** — как SceneDocument и glTF; cylinder вдоль +Y, grid в плоскости XZ).
- ops: `extrude{faces,distance,individual}`, `inset{faces,amount}`, `loop_cut{axis,at}`, `subdivide{levels}`, `crease_by_angle{degrees}`, `assign_group{faces,group}`, `weld{distance}`, `bevel{edges,width,segments}`, `bisect{normal,offset,keep}`, `delete_faces{faces}`, `fill_holes{}`.
- Разрез, удаление, заплатка (C++: `bisect`, `deleteFaces`, `fillHoles` в `SolumAnvilEditMesh.h`, разбор в `SolumAnvilEditRecipe.h`):
  - `{"op":"bisect","normal":[0,1,0],"offset":0.2,"keep":"negative"}` — плоскость `dot(normal,p)=offset`; `positive` — сторона, куда смотрит `normal`. `keep:"both"` только режет грани по линии (сетка остаётся замкнутой), `positive`/`negative` выбрасывают другую половину, край остаётся открытым. Общие рёбра режутся одной вершиной; вершины ближе 10 мкм к плоскости считаются лежащими на ней. `selected` = число разрезанных граней. Ошибки: `EDITMESH_BISECT_NO_CUT` (`both` ничего не разрезал), `EDITMESH_BISECT_EMPTY` (ничего не осталось), `EDITMESH_BISECT_CONCAVE_FACE` (n-грань пересекает плоскость больше двух раз), `EDITMESH_BISECT_PLANE`.
  - `{"op":"delete_faces","faces":{"normal":[0,1,0]}}` — удаляет выбранные грани и ненужные вершины; всё удалить нельзя (`EDITMESH_DELETE_ALL`).
  - `{"op":"fill_holes"}` — закрывает каждую открытую петлю края одной n-гранью с согласованной ориентацией и группой соседней грани; `selected` = число заплат. Нет дыр — `EDITMESH_FILL_NO_HOLES`; два края в одной вершине — `EDITMESH_FILL_NONMANIFOLD`; петля длиннее 256 — `EDITMESH_FILL_HOLE_TOO_LARGE`.
  - Срез с крышкой: `"ops":[{"op":"bisect","normal":[0,1,0],"offset":0.2,"keep":"negative"},{"op":"fill_holes"}]` на кубе 1 м даёт блок 1×0.7×1 (6 граней, замкнут). Короче через `anvil.mesh.compose`: `"цилиндр 0.3×1 срез 0.6 группа 2"` (`cut H` — высота от низа модели; для панели и вне модели — `ANVIL_BRIEF_CUT`).
  - Рецепт-пример: `tools/creator_core/examples/cut_cap.json` (косой срез цилиндра, крышка, разрез пополам, удаление и повторная заплатка). Тест: `python3 -B tools/creator_core/check_anvil_mesh_cut.py out/anvil_mesh_cut` — точная топология и объёмы, 5 отказов с индексом шага, `compose cut`, `anvil.mesh.edit`, кадр `out/anvil_mesh_cut/anvil_mesh_cut.png`.
  - Пока нет: нож по произвольной линии, bridge рёбер, слияние выбранных вершин, сеточная заливка дыры (заплата — одна n-грань, неплоская дыра триангулируется проекцией).
- bevel: `edges` = `{pairs:[[a,b],..]}` или `{min_angle:deg, box?:{min,max}}` (рёбра, где грани сходятся круче угла; середина ребра в box). `segments` 1 = фаска, 2–16 = скругление (дуга окружности для прямых углов). Слишком широкая фаска — `EDITMESH_BEVEL_TOO_LARGE_OP<n>`; ребро должно иметь две грани (его вершины могут лежать на открытом крае); сложная вершина, которую не умеем закрыть, — `EDITMESH_BEVEL_VERTEX_UNSUPPORTED` (никогда не обрезаем молча).
- faces: `{indices:[..]}` или запрос `{normal:[x,y,z], min_dot?, box?:{min,max}}` (центр грани в box). Запросы предпочтительнее: не ломаются при правке ранних шагов.
- modifiers: `mirror{axis}`, `array{count,offset}`, `array_path{path,count,spacing,closed}`, `solidify{thickness}`, `subdivide{levels}`, `boolean{operation,operand}`, `weld{distance}`; `enabled:false` оставляет модификатор в стеке.
- Ответ: verts/faces/triangles, closed, euler, volume, bounds, `selected` (сколько граней нашёл каждый шаг — проверка запроса), eval_ms; `with_mesh:true` добавляет треугольники.
- Ошибка называет шаг: `EDITMESH_INSET_TOO_LARGE_OP1`, `..._MODIFIERS`, `..._BASE`.
- Пример: `tools/creator_core/check_anvil_mesh_recipe.py` (стол, стул, карниз).
- Сохранение: `anvil.apply` операции `model_set{model:{id(entity:uuid), role?, origin, yaw_degrees, recipe}}` и `model_erase{entity}`; документ v3 хранит `models` (рецепты). `instance` по роли размножает и модели. `anvil.inspect` выдаёт их как обычные объекты (face = 3 + group). Пример: `tools/creator_core/check_anvil_scene_models.py`.
- `anvil.mesh.edit` принимает `recipe`, `actions` (до 64) и при `dry_run:false` возвращает `result.recipe`. Действия: `{"action":"add","target":"ops","index":0,"value":{...}}`, `remove` без `value`, `move` с `to` вместо `value`; `target` — `ops` или `modifiers`. Индексы с нуля, `add` с индексом длины дописывает в конец, `to` — итоговая позиция. Перенос на тот же индекс не создаёт запись истории.
- `{"action":"undo"}` и `{"action":"redo"}` работают по истории последних 32 правок. Новая успешная правка очищает redo, отклонённая не меняет рецепт или историю. MCP выполняет весь пакет без сохранения истории между запросами и не выдаёт частичный рецепт при ошибке. Мост редактора `SolumAnvilRecipeEditor` вызывает те же C++ действия по одному, сохраняя историю в нативной сессии, а не в Java.
- Boolean через Manifold (Apache-2.0): `operation` — `union`, `difference` или `intersection`; `operand` имеет формат `base` (замкнутые `box`/`cylinder` в локальных координатах). Открытый вход и пустой результат отклоняются. Группы граней сохраняются, результат триангулирован (без редактируемых рёбер исходника). QA активного стека проверяет связность вееров вершин, ориентацию и вырождение треугольников; открытые поверхности допустимы вне Boolean.
- Законченный предмет одним рецептом — бронзовая жаровня `tools/creator_core/examples/bronze_brazier.json` (Y вверх, метры, высота 0.72, Ø 0.72). Порядок важен: `base` — одно ребро-пластина 0.03×0.23×0.05 со скруглёнными фасками (`bevel` min_angle 45, width 0.006, 2 сегмента); `array_path` closed, count 12 по 24-точечному пути, где каждая копия стоит в середине прямого отрезка (точки M_i на r=0.33 и углы V_i на r=0.33/cos15°) — так ребро повёрнуто точно по касательной; дальше Boolean `union`: чаша (цилиндр r 0.32), отбортовка (r 0.36, накрывает верх рёбер), 4 ножки, 4 пятки, полка для золы; `difference`: выемка чаши (r 0.285) и 6 длинных брусков — каждый прорезает 2 стенки, всего 12 прорезей в четырёх группах. Модификатор массива копирует всё, что выше по стеку, поэтому массив идёт первым, а чаша и прочее — операндами Boolean; операнды — только `box`/`cylinder` по осям, избегайте совпадающих плоскостей (ножка начинается с y 0.01 внутри пятки, ребро кончается внутри отбортовки). Ожидаемая топология: одно тело, Эйлер 2−2·(12 прорезей + 3 петли ножки–полка) = −28, поэтому `anvil.mesh.qa` (требует Эйлер 2) не подходит — QA стека `mesh_checks` + точный Эйлер. Проверка: `bash tools/creator_core/check_anvil_brazier.sh deps` (Manifold), затем `bash tools/creator_core/check_anvil_brazier.sh` → `out/anvil_brazier/brazier_3views.png` (три ракурса без экрана, бронза), `measure.json` (eval_ms медиана 5 прогонов, треугольники, пиковая RSS помощника, байты буферов GPU), `bronze_brazier.obj`.
- `{"action":"enable","target":"modifiers","index":3,"enabled":false}` переключает шаг без удаления, поддерживает undo/redo. Пример всего стека: `tools/creator_core/examples/modifier_stack.json`.
- Модель по рецепту одним вызовом: `anvil.model.build {"model":{"kind":"restaurant_table","params":{"width":1.2}},"dry_run":false}`. Виды: `restaurant_table` (width 0.4–3, depth 0.4–3, height 0.4–1.2 — верх столешницы, top 0.02–0.1, leg 0.03–0.2) и `restaurant_chair` (seat 0.3–0.7, seat_height 0.3–0.7 — верх сиденья, back 0.2–0.8, thickness 0.02–0.08, leg 0.02–0.08); всё в метрах, низ на y=0, пропущенное берётся по умолчанию, вне диапазона — `ANVIL_MODEL_PARAM_<NAME>`. Ответ — обычный рецепт из тех же шагов, что в редакторе (стол: 4 петли, фаска 2 сегмента, 4 ножки выдавливанием, группа 1 = столешница; стул: петли, ножки, группа 1 = сиденье, спинка выдавливанием задней полосы, жёсткие рёбра, subdivide), плюс `qa`, `triangles`, `timing{eval_ms,process_ms}`. Дальше рецепт правится `anvil.mesh.edit` (undo/redo), привязка UV и материала — `anvil.mesh.surface` на группу 1.
- `anvil.mesh.qa {recipe}` — та же проверка, что у compose (замкнутость, Эйлер 2, объём, площадь, полные UV) для любого рецепта; отказ — `ANVIL_QA_CLOSED` и т. п.
- Скрипт агента: `python3 -B tools/creator_core/check_anvil_agent_furniture.py out/anvil_agent_furniture` — стол и стул одним вызовом каждый, правка с undo/redo, отказ невозможной правки с номером шага, QA, UV столешницы, кадры `table_chair.png` и `dining_set.png` (стол + 2 стула, без GPU), `measure.json` (время каждого вызова MCP, eval_ms, треугольники).
- ops `uv_project{faces,axis}` — базовый UV: выбранные грани берут плоскую проекцию вдоль оси `axis` (0/1/2 = X/Y/Z, `-1` — вернуть ось собственной нормали грани). Карта в метрах, без атласа; копии из solidify/mirror/array/Boolean наследуют ось. Пустой выбор — `EDITMESH_SELECTION_EMPTY_OP<n>`.

### `anvil.mesh.step` — одна типизированная операция с ревизией (2026-12-12)

Журнал `{"schema":"solum.anvil.mesh_journal","version":1,"recipe":<исходный рецепт>,"current":<текущий>,"actions":[…],"revision":N}`. Первый вызов передаёт `recipe` вместо `journal`. Каждый вызов (`dry_run:false`) прогоняет `actions` + новое действие через C++ `RecipeEdits` (`mesh_edit`) — тот же класс и тот же JSON действий, что держит сессия панели редактора (`SolumAnvilRecipeEditor`/`SolumAnvilPanelModel`, JNI). Undo/redo, глубина 32 и правила отказа — нативные. `revision` = счётчик принятых изменений в C++ (правка, undo, redo; панель читает его через `SolumAnvilRecipeEditor.revision()`); `expected_revision` должен совпадать с журналом.

| `step.op` | Поля | Куда пишет |
|---|---|---|
| `bevel` | `edges`, `width`, `segments` | ops `bevel` |
| `uv` | `faces`, `axis` | ops `uv_project` |
| `mirror` | `axis` | modifiers |
| `solidify` | `thickness` | modifiers |
| `boolean` | `operation`, `operand` (box/cylinder), `enabled?` | modifiers |
| `array_path` | `path`, `count`, `spacing`, `closed` | modifiers |
| `undo` / `redo` | — | история |
| `qa` | — | ничего: только проверка текущей сетки |

C++ сохраняет порядок ключей JSON, а MCP stdio отдаёт ответ (и журнал) с отсортированными ключами: для побайтного сравнения с прямым вызовом C++ подавайте рецепт в том же каноническом порядке (`json.dumps(..., sort_keys=True)`); на сетку порядок ключей не влияет. `index` (необязательно) — позиция вставки, по умолчанию в конец. Ответ: новый `journal`, `revision`, `recipe`, `mesh_result` (треугольники при `with_mesh:true`) и `qa` (`closed`, `euler`, `even_euler`, `positive_volume`, `surface`, `uv_complete`, `triangles`; одна оболочка не требуется — аркада из `array_path` состоит из нескольких). Отказ возвращает квитанцию `OWNER`/`REASON_CODE` и не возвращает журнал: у клиента остаётся прежний. Коды: `ANVIL_STEP_REVISION_STALE`, `ANVIL_STEP_UNKNOWN`, `ANVIL_STEP_FIELDS`, `ANVIL_STEP_INDEX`, `ANVIL_JOURNAL_INVALID`, `ANVIL_JOURNAL_FULL` (больше 64 действий в журнале), `ANVIL_JOURNAL_REPLAY_MISMATCH`, плюс нативные (`EDITMESH_…_OP<n>`, `…_MODIFIERS`, например `EDITMESH_BOOLEAN_BACKEND_UNAVAILABLE_MODIFIERS`).

Проверка: `python3 -B tools/creator_core/check_anvil_mesh_step.py out/anvil_mesh_step` — пролёт аркады арены: пилон → фаска, UV фасада, solidify, mirror (второй пилон), Boolean union с перемычкой (без Manifold добавляется выключенным, а включённый отклоняется), 5 пролётов по дуге радиуса 20 м; 4 отказа, undo/redo, QA, побайтное совпадение сетки и рецепта с прямым вызовом C++ helper на рукописном рецепте; кадр `out/anvil_mesh_step/arena_span.png`.

- Хост: `bash tools/creator_core/build_anvil_manifold.sh` устанавливает закреплённый Manifold в `_work/anvil-manifold`; MCP подхватывает его при сборке helper. Для сборки JNI с NDK используйте этот же commit и флаги, отдельный install для целевого ABI и его `manifold_DIR`. Без backend включённый Boolean отклоняется явно (для сборки JNI без него: `-DSOLUM_ANVIL_ENABLE_BOOLEAN=OFF`).
