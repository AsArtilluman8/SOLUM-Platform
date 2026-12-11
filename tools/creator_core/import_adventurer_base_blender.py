"""ONE-TIME CONTENT IMPORT (not a SOLUM tool dependency): export the adventurer body from the donor .blend as a
SOLUM character base. Runs inside Blender: blender -b V30_ADVENTURER.blend --python this.py -- <out.json> <level>
Exports the full skin (visibility mask off, current shape-key mix = V30, multires at <level>), eyes and corneas.
Coordinates converted to SOLUM/glTF y-up metres: (x, z, -y). Topology and UVs per triangle corner.
Source base mesh: Blender Studio Human Base Meshes v1.4.1 (CC0 per the publisher; no licence file in the local
zip: UNVERIFIED locally)."""
import bpy, bmesh, json, sys
out, level = sys.argv[sys.argv.index('--') + 1], int(sys.argv[sys.argv.index('--') + 2])
skin = bpy.data.objects['Adventurer · editable skin topology']
for m in skin.modifiers:
    if m.type == 'MASK': m.show_viewport = False
    if m.type == 'MULTIRES': m.levels = level
dg = bpy.context.evaluated_depsgraph_get()
objs = [('body', skin)] + [(n, bpy.data.objects[s]) for n, s in (
    ('eye_l', 'GEO-body_female_realistic.eye.L'), ('eye_r', 'GEO-body_female_realistic.eye.R'),
    ('cornea_l', 'Cornea · L'), ('cornea_r', 'Cornea · R'))]
res = dict(schema='solum.anvil.base_import', source='V30_ADVENTURER.blend', multires_level=level, objects=[])
for name, o in objs:
    ev = o.evaluated_get(dg); me = ev.to_mesh()
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.triangulate(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free()
    M = o.matrix_world
    pts = [[(M @ v.co).x, (M @ v.co).z, -(M @ v.co).y] for v in me.vertices]
    uvl = me.uv_layers.active
    tris, uv = [], []
    for p in me.polygons:
        tris.append([p.vertices[0], p.vertices[1], p.vertices[2], p.index + 1])
        for li in p.loop_indices: uv.append(list(uvl.data[li].uv) if uvl else [0., 0.])
    res['objects'].append(dict(id=name, points=pts, triangles=tris, uv0Corners=uv))
    print('EXPORT', name, len(pts), len(tris), bool(uvl))
    ev.to_mesh_clear()
json.dump(res, open(out, 'w'), separators=(',', ':'))
