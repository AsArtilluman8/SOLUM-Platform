#!/usr/bin/env python3
"""scene.json -> flat text input for restaurant_light_lab (no values added; skyscale = 1 = HDRI units, labelled)."""
import json, sys
d = json.load(open(sys.argv[1])); o = open(sys.argv[2], 'w')
K = {'opaque': 0, 'glass': 1, 'hidden': 2}
T = {'DirectionalLight': 0, 'PointLight': 1, 'SpotLight': 2, 'RectLight': 3}
for m in d['materials']:
    r = m.get('roughness'); mt = m.get('metallic')
    o.write('mat %g %g %g %d %g %g\n' % (*m['albedo'], K[m['kind']], -1 if r is None else r, 0 if mt is None else mt))
for l in d['lights']:
    o.write('light %d %g %g %g %g %g %g %g %g %g %g %g %g %g\n' % (T[l['type']], *l['color'], *l['position'], *l['forward'], l['intensity'], l['radius_m'], l['inner_deg'], l['outer_deg']))
for c in d['cameras']: o.write('cam %s %g %g %g %g %g %g %g %g %g %g %g\n' % (c['label'], *c['eye'], *c['forward'], *c['up'], c['hfov'], c['aspect']))
o.write('sh ' + ' '.join('%g' % v for r in d['sky_sh_prescaled_irradiance'] for v in r) + '\n')
o.write('skyscale %g\n' % (float(sys.argv[3]) if len(sys.argv) > 3 else 1.0))
if len(sys.argv) > 4: o.write('skyview %g\n' % float(sys.argv[4]))   # camera-visible sky when lighting uses a SkyLight gain
