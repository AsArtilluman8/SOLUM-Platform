#!/usr/bin/env python3
"""Host debug: orthographic front/side/back views of hair cards over the base guide (points), PIL only."""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0, '.')
from check_anvil_architecture import call, need
import anvil_tools_path  # noqa
import anvil_tools
base = json.loads(anvil_tools.BASES['adventurer_v30'].read_text())
style = json.loads(Path(sys.argv[1]).read_text())
hair = need(call('anvil.base.hair', base='adventurer_v30', hair=style, dry_run=False))['hair']
print(hair['witness'])
G = base['guide']['points']; H = hair['objects'][0]
S = 900; scale = S / .9; cy = 1.30
def proj(p, view):
    x, y, z = p
    h = {'front': x, 'side': -z, 'back': -x}[view]
    return (S / 2 + h * scale, S / 2 - (y - cy) * scale)
im = Image.new('RGB', (S * 3, S), (150, 160, 170)); d = ImageDraw.Draw(im)
for k, view in enumerate(('front', 'side', 'back')):
    off = k * S
    for p in G:
        if p[1] > .85:
            x, y = proj(p, view); d.point((x + off, y), fill=(225, 200, 185))
    P = H['points']
    for a, b, c, f in H['triangles'][::2]:
        pts = [proj(P[i], view) for i in (a, b, c)]
        d.polygon([(x + off, y) for x, y in pts], fill=(40, 25, 15))
im.save(sys.argv[2]); print(sys.argv[2])
