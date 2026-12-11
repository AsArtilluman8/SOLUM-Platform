"""ONE-TIME CONTENT IMPORT (not a SOLUM tool dependency): hair guide curves of V30_ADVENTURER.blend.
blender -b V30_ADVENTURER.blend --python this.py -- <out.json>
Visible render curves named 'Crown ·*' and 'Face frame ·*': every spline's points in world space, y-up metres
(x, z, -y) BEFORE the base origin shift (make_adventurer_hair.py applies base.donorOrigin), bevel radius,
material name. These are guide inputs to the SOLUM hair-card tool."""
import bpy, json, sys
out = sys.argv[sys.argv.index('--') + 1]
groups = []
for o in bpy.data.objects:
    if o.type != 'CURVE' or o.hide_render or not o.name.startswith(('Crown', 'Face frame')): continue
    M = o.matrix_world; strands = []
    for sp in o.data.splines:
        pts = [M @ p.co.xyz for p in sp.points] if sp.type != 'BEZIER' else [M @ p.co for p in sp.bezier_points]
        strands.append([[q.x, q.z, -q.y] for q in pts])
    groups.append(dict(name=o.name, bevel=o.data.bevel_depth, material=o.data.materials[0].name if o.data.materials else None,
                       strands=strands))
    print('HAIR', o.name, len(strands))
json.dump(dict(schema='solum.anvil.hair_import', source='V30_ADVENTURER.blend', groups=groups), open(out, 'w'))
