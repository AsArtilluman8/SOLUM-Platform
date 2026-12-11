#!/usr/bin/env python3
"""Dress the pinned site geometry for a single Filament still, not a runtime map."""
import math
import random
import sys
from pathlib import Path

from prepare_terrace import Mesh, glb, reuse_maps
from prepare_water_preview_layout import PALETTE, build, rgb


def main(source, output):
    maps, _ = reuse_maps(source)
    mapping = {
        "meadow": ("Grass001", (.66, .91, .66), .92, .40),
        "hill": ("Grass001", (.67, .86, .61), .94, .40),
        "soil": ("Concrete034", (.31, .39, .26), .96, .21),
        "walk": ("Concrete034", (.72, .62, .48), .76, .22),
        "background": ("Grass001", (.65, .82, .62), .94, .40),
        "gravel": ("Concrete034", (.70, .63, .43), .91, .39),
        "stone": ("Concrete034", (.51, .52, .49), .86, .43),
        "rock": ("Concrete034", (.32, .44, .40), .89, .43),
        "plaster": ("Concrete034", (.90, .86, .73), .60, .38),
        "wood": ("WoodFloor051", (.56, .39, .25), .55, .47),
    }
    reflective = {
        "deep": ((.020, .15, .17), .115, .11),
        "water": ((.035, .22, .24), .14, .11),
        "whitewater": ((.47, .73, .69), .39, .06),
        "tank": ((.046, .18, .21), .23, .52),
        "glass": ((.12, .22, .24), .16, .60),
        "wine": ((.29, .019, .04), .24, .13),
    }
    site = build()
    # Cold backdrop only; none of the water-zone anchors move.
    def height(x, z):
        margin = max(abs(x)-49, abs(z)-40, 0)
        blend = min(1, margin/35) ** 1.4
        back = max(0, min(1, (-z-38)/43))
        ridge = 10*math.exp(-((x+46)/79)**2-((z+85)/39)**2)
        ridge += 19*math.exp(-((x-50)/68)**2-((z+118)/55)**2)
        return -.015 + blend*(back*ridge + .65*math.sin(.048*x)*math.cos(.065*z))

    axis_x = [-160, -125, -102, -81, -66, -56, -49, 49, 56, 66, 81, 102, 125, 160]
    axis_z = [-180, -146, -120, -98, -80, -66, -56, -47, -40, 40, 50, 62, 80, 113]
    for xa, xb in zip(axis_x, axis_x[1:]):
        for za, zb in zip(axis_z, axis_z[1:]):
            if xa == -49 and xb == 49 and za == -40 and zb == 40:
                continue
            nx = math.ceil((xb - xa)/8)
            nz = math.ceil((zb - za)/8)
            for j in range(nz):
                z0, z1 = (za+k*(zb-za)/nz for k in (j, j+1))
                for i in range(nx):
                    x0, x1 = (xa+k*(xb-xa)/nx for k in (i, i+1))
                    a,b,c,d = [(x,height(x,z),z) for x,z in ((x0,z1),(x1,z1),(x1,z0),(x0,z0))]
                    site.face("background", (a,b,c)); site.face("background", (a,c,d))
    atlas = random.Random(720)
    for i in range(104):
        x, z = atlas.uniform(-105,104), atlas.uniform(-103,-42)
        site.tree(x, height(x,z)-.13, z, 7200+i)
    mesh = Mesh()
    for name, points, normal in site.faces:
        p, normals, uv, ix = mesh.parts[name]
        base = len(p)
        axis = max(range(3), key=lambda a: abs(normal[a]))
        u, v = ((2, 1), (0, 2), (0, 1))[axis]
        scale = mapping[name][3] if name in mapping else .1
        p.extend(points)
        normals.extend([normal] * len(points))
        uv.extend((point[u] * scale, point[v] * scale) for point in points)
        for i in range(1, len(points) - 1):
            ix.extend((base, base + i, base + i + 1))
    materials = {}
    for name, hex_color in {**PALETTE, "background": PALETTE["meadow"]}.items():
        if name in mapping:
            texture, tint, roughness, _ = mapping[name]
            materials[name] = (tint, roughness, 0, texture, True)
        elif name in reflective:
            materials[name] = (*reflective[name], None, True)
        else:
            materials[name] = (tuple((q / 255) ** 2.2 for q in rgb(hex_color)), .82, 0, None, True)
    print("static_review_triangles=" + str(glb(output, mesh, materials, maps)))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
