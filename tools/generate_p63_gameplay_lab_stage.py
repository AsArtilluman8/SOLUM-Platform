#!/usr/bin/env python3
"""Generate the deterministic modular SOLUM Systems Coliseum overlay and manifest."""

from __future__ import annotations

import hashlib
import json
import math
import struct
import zlib
from pathlib import Path

from generate_p63_environment_assets import GlbBuilder, Mesh, box, png_chunk, ring


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "apps/engine/src/main/assets/env/p63"
GROUND_Y = 1.4609375
MIN_X, MAX_X, MIN_Z, MAX_Z = -64.0, 64.0, -64.0, 64.0

ROOM_LABELS = {
    "LAB_HUB": "HUB",
    "LAB_VFX": "R2  VFX",
    "LAB_PHYSICS": "R1  PHYSICS",
    "LAB_IMPACT": "IMPACT",
    "LAB_PARKOUR": "R3  PARKOUR",
    "LAB_WATER": "R4  WATER  DRY",
    "LAB_MATERIAL": "MATERIAL",
    "LAB_ENVIRONMENT": "ENVIRONMENT",
    "LAB_ANIMATION": "ANIMATION",
    "LAB_NPC": "NPC",
    "LAB_AUDIO": "AUDIO",
    "LAB_WORLDGEN": "WORLDGEN",
    "LAB_EDITOR": "EDITOR",
}

EXHIBIT_LABELS = {
    "FIRE": "FIRE", "SMOKE": "SMOKE", "SPARKS": "SPARKS",
    "LIGHTNING": "LIGHTNING", "MAGIC": "MAGIC", "DUST": "DUST",
    "PROJECTILE": "PROJECTILE", "IMPACT": "IMPACT",
    "DROP": "DROP", "SLOPE": "SLOPE", "DOMINO": "DOMINO",
    "STONE": "STONE", "RUBBER": "RUBBER", "RESET": "RESET",
}

# Reusable engine catalog: architecture and stands are distinct semantic families even though
# this bounded patch can render both from one proven box source mesh.
MODULES = {
    "ARCH_BASE": ("ARCHITECTURE", (6.0, .12, 6.0), "BASE"),
    "ARCH_FLOOR": ("ARCHITECTURE", (6.0, .12, 6.0), "FLOOR"),
    "ARCH_WALL_6M": ("ARCHITECTURE", (3.0, 2.4, .18), "WALL"),
    "ARCH_WALL_12M": ("ARCHITECTURE", (6.0, 2.4, .18), "WALL"),
    "ARCH_PILLAR": ("ARCHITECTURE", (.35, 2.4, .35), "FRAME"),
    "ARCH_STEP": ("ARCHITECTURE", (1.8, .15, .55), "FLOOR"),
    "ARCH_RAMP": ("ARCHITECTURE", (3.0, .16, 2.0), "FLOOR"),
    "ARCH_BEAM": ("ARCHITECTURE", (3.0, .20, .40), "FRAME"),
    "ARCH_BLOCK": ("ARCHITECTURE", (1.0, 1.0, 1.0), "FRAME"),
    "ARCH_PORTAL": ("ARCHITECTURE", (1.2, 2.8, .22), "ACCENT"),
    "ARCH_WALKWAY": ("ARCHITECTURE", (1.0, .12, 1.0), "FLOOR"),
    "ARCH_BASIN_WALL": ("ARCHITECTURE", (1.0, .7, .18), "FRAME"),
    "ARCH_GUIDE": ("ARCHITECTURE", (3.0, .04, .12), "ACCENT"),
    "ARCH_TRUSS": ("ARCHITECTURE", (3.0, .10, .15), "FRAME"),
    "ARCH_DOME_RIB": ("ARCHITECTURE", (3.0, .12, .20), "WALL"),
    "ARCH_DOME_LOWER": ("ARCHITECTURE", (13.3, 2.4, 13.3), "ROOF"),
    "ARCH_DOME_UPPER": ("ARCHITECTURE", (8.0, 3.4, 8.0), "ROOF"),
    "ARCH_LIGHT_PANEL": ("ARCHITECTURE", (1.6, .05, .38), "LIGHT"),
    "ARCH_VFX_FLOOR": ("ARCHITECTURE", (6.0, .12, 6.0), "VFX_FLOOR"),
    "ARCH_VFX_WALL_6M": ("ARCHITECTURE", (3.0, 2.4, .18), "VFX_WALL"),
    "ARCH_VFX_WALL_12M": ("ARCHITECTURE", (6.0, 2.4, .18), "VFX_WALL"),
    "ZONE_PHYSICS": ("ARCHITECTURE", (1.0, .04, .18), "ZONE_PHYSICS"),
    "ZONE_VFX": ("ARCHITECTURE", (1.0, .04, .18), "ZONE_VFX"),
    "ZONE_PARKOUR": ("ARCHITECTURE", (1.0, .04, .18), "ZONE_PARKOUR"),
    "ZONE_WATER": ("ARCHITECTURE", (1.0, .04, .18), "ZONE_WATER"),
    "FIXTURE_STAND": ("STAND", (1.6, .45, 1.6), "FRAME"),
    "FIXTURE_STAND_PHYSICS": ("STAND", (1.6, .45, 1.6), "ZONE_PHYSICS"),
    "FIXTURE_STAND_VFX": ("STAND", (1.6, .45, 1.6), "ZONE_VFX"),
    "FIXTURE_VFX_PLINTH": ("STAND", (1.48, .24, 1.48), "VFX_METAL"),
    "FIXTURE_VFX_DECK": ("STAND", (1.20, .11, 1.20), "VFX_DECK"),
    "FIXTURE_VFX_HALO": ("STAND", (1.32, .03, 1.32), "VFX_HALO"),
    "FIXTURE_VFX_ANCHOR": ("STAND", (.08, .08, .08), "VFX_HALO"),
    "FIXTURE_STAND_FUTURE": ("STAND", (1.6, .45, 1.6), "FUTURE"),
    "FIXTURE_CONSOLE": ("STAND", (.48, .72, .28), "ACCENT"),
    "FIXTURE_TARGET": ("STAND", (1.0, 1.8, .18), "IMPACT"),
    "FIXTURE_ANCHOR": ("STAND", (.18, .18, .18), "ACCENT"),
}
for _room in ROOM_LABELS:
    MODULES["SIGN_" + _room.removeprefix("LAB_")] = (
        "SIGNAGE", (2.65, .65, .10), "SIGN_" + _room.removeprefix("LAB_"))
for _label in EXHIBIT_LABELS:
    MODULES["LABEL_" + _label] = (
        "SIGNAGE", (.90, .22, .05), "LABEL_" + _label)

ROOMS = [
    ("LAB_HUB", (-12, .9, -12, 12, 17, 12), (17, 12, 18), (0, 2.6, 0), True),
    ("LAB_VFX", (-27, .9, -43, -7, 11, -23), (3, 9, -17), (-17, 2.7, -33), True),
    ("LAB_PHYSICS", (-43, .9, -23, -23, 11, -7), (-17, 9, 3), (-33, 2.7, -15), True),
    ("LAB_IMPACT", (23, .9, -23, 43, 11, -7), (17, 9, 3), (33, 2.7, -15), True),
    ("LAB_PARKOUR", (-20, .9, 45, 20, 17, 63), (25, 14, 43), (0, 3.4, 54), True),
    ("LAB_WATER", (7, .9, -43, 27, 11, -23), (-3, 9, -17), (17, 2.5, -33), True),
    ("LAB_MATERIAL", (-43, .9, 7, -23, 11, 23), (-17, 9, -3), (-33, 2.5, 15), True),
    ("LAB_ENVIRONMENT", (46, .9, -10, 62, 11, 10), (39, 9, 18), (54, 2.5, 0), True),
    ("LAB_ANIMATION", (-27, .9, 23, -7, 11, 43), (3, 9, 17), (-17, 2.5, 33), True),
    ("LAB_NPC", (-62, .9, -10, -46, 11, 10), (-39, 9, 18), (-54, 2.5, 0), True),
    ("LAB_AUDIO", (-10, .9, -62, 10, 11, -46), (17, 9, -39), (0, 2.5, -54), True),
    ("LAB_WORLDGEN", (23, .9, 7, 43, 11, 23), (17, 9, -3), (33, 2.5, 15), True),
    ("LAB_EDITOR", (7, .9, 23, 27, 11, 43), (-3, 9, 17), (17, 2.5, 33), True),
]


def checker_png(size=128, cells=8):
    rows = bytearray(); cell = size // cells
    colors = ((193, 199, 203, 255), (204, 209, 212, 255)); accent = (127, 166, 174, 255)
    for y in range(size):
        rows.append(0)
        for x in range(size):
            color = colors[((x // cell) + (y // cell)) & 1]
            if x % (cell * 4) == 0 and y % (cell * 4) < 2: color = accent
            rows.extend(color)
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", header)
            + png_chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + png_chunk(b"IEND", b""))


FONT_5X7 = {
    " ": (0,0,0,0,0,0,0), "0": (14,17,19,21,25,17,14),
    "1": (4,12,4,4,4,4,14), "2": (14,17,1,2,4,8,31),
    "3": (30,1,1,14,1,1,30), "4": (2,6,10,18,31,2,2),
    "A": (14,17,17,31,17,17,17), "B": (30,17,17,30,17,17,30),
    "C": (14,17,16,16,16,17,14), "D": (30,17,17,17,17,17,30),
    "E": (31,16,16,30,16,16,31), "F": (31,16,16,30,16,16,16),
    "G": (14,17,16,23,17,17,14), "H": (17,17,17,31,17,17,17),
    "I": (14,4,4,4,4,4,14), "J": (7,2,2,2,2,18,12),
    "K": (17,18,20,24,20,18,17), "L": (16,16,16,16,16,16,31),
    "M": (17,27,21,21,17,17,17), "N": (17,25,21,19,17,17,17),
    "O": (14,17,17,17,17,17,14), "P": (30,17,17,30,16,16,16),
    "Q": (14,17,17,17,21,18,13), "R": (30,17,17,30,20,18,17),
    "S": (15,16,16,14,1,1,30), "T": (31,4,4,4,4,4,4),
    "U": (17,17,17,17,17,17,14), "V": (17,17,17,17,17,10,4),
    "W": (17,17,17,21,21,21,10), "X": (17,17,10,4,10,17,17),
    "Y": (17,17,10,4,4,4,4), "Z": (31,1,2,4,8,16,31),
}


def label_png(text, foreground=(73, 217, 238, 255), width=256, height=64):
    """Small deterministic UX label; signage remains readable without a font dependency."""
    pixels = [[(27, 32, 37, 255) for _ in range(width)] for _ in range(height)]
    for y in range(height):
        for x in range(width):
            if x < 3 or x >= width-3 or y < 3 or y >= height-3:
                pixels[y][x] = (65, 76, 84, 255)
    text = text.upper()
    glyph_width = len(text) * 6 - 1
    scale = max(1, min(6, (width-20)//max(1,glyph_width), (height-18)//7))
    origin_x = (width-glyph_width*scale)//2
    origin_y = (height-7*scale)//2
    for char_index,char in enumerate(text):
        glyph = FONT_5X7.get(char, FONT_5X7[" "])
        for row,bits in enumerate(glyph):
            for col in range(5):
                if bits & (1 << (4-col)):
                    for py in range(origin_y+row*scale, origin_y+(row+1)*scale):
                        for px in range(origin_x+(char_index*6+col)*scale,
                                        origin_x+(char_index*6+col+1)*scale):
                            if 0 <= px < width and 0 <= py < height:
                                pixels[py][px] = foreground
    rows = bytearray()
    for row in pixels:
        rows.append(0)
        for color in row: rows.extend(color)
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", header)
            + png_chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + png_chunk(b"IEND", b""))


def quaternion_xyz(degrees):
    x, y, z = (math.radians(v) * .5 for v in degrees)
    sx, cx, sy, cy, sz, cz = math.sin(x), math.cos(x), math.sin(y), math.cos(y), math.sin(z), math.cos(z)
    return (sx*cy*cz-cx*sy*sz, cx*sy*cz+sx*cy*sz,
            cx*cy*sz-sx*sy*cz, cx*cy*cz+sx*sy*sz)


def fixture(fid, room, module, position, *, rotation=(0, 0, 0), scale=(1, 1, 1),
            editable=True, collision="SOLID", motion="STATIC", auto_loop=False,
            trigger="NONE", parent=""):
    return {"id": fid, "nodeName": "COL_" + fid, "roomId": room,
            "moduleId": module, "parentFixtureId": parent, "editable": editable,
            "autoLoop": auto_loop, "bodyMotion": motion, "collisionRole": collision,
            "collisionLayer": 1, "collisionMask": -1, "triggerAction": trigger,
            "transform": {"location": list(position), "rotationDegrees": list(rotation),
                          "scale": list(scale)}}


def room_shell(rows, room, cx, cz, hx, hz, entrances):
    """One dry, walkable floor with eight-metre clear openings to authored corridors."""
    floor_module = "ARCH_VFX_FLOOR" if room == "LAB_VFX" else "ARCH_FLOOR"
    rows.append(fixture(f"{room}_FLOOR", room, floor_module, (cx, GROUND_Y-.12, cz),
                        scale=(hx/6, 1, hz/6), editable=False))
    for side in "NSWE":
        along_x = side in "NS"
        edge = (cz + (-hz if side == "N" else hz)) if along_x else (cx + (-hx if side == "W" else hx))
        half_span = hx if along_x else hz
        def put(label, offset, half_length):
            if room == "LAB_VFX":
                module = "ARCH_VFX_WALL_6M" if half_length <= 6 else "ARCH_VFX_WALL_12M"
            else:
                module = "ARCH_WALL_6M" if half_length <= 6 else "ARCH_WALL_12M"
            module_half = MODULES[module][1][0]
            pos = (cx + offset, GROUND_Y+2.4, edge) if along_x else (edge, GROUND_Y+2.4, cz + offset)
            rows.append(fixture(f"{room}_WALL_{side}_{label}", room, module, pos,
                                rotation=(0, 0 if along_x else 90, 0),
                                scale=(half_length/module_half, 1, 1), editable=False))
        if side not in entrances:
            put("FULL", 0, half_span)
        else:
            door_half = 4.0
            segment_half = (half_span-door_half)*.5
            if segment_half <= 0: raise ValueError(f"room too narrow for portal: {room}/{side}")
            put("L", -(door_half+segment_half), segment_half)
            put("R", +(door_half+segment_half), segment_half)
            for sign, label in ((-1, "L"), (1, "R")):
                position = (cx+sign*door_half, GROUND_Y+2.4, edge) if along_x else (edge, GROUND_Y+2.4, cz+sign*door_half)
                rows.append(fixture(f"{room}_PORTAL_{side}_{label}", room, "ARCH_PILLAR", position,
                                    scale=(.42,1,.42), editable=False, collision="QUERY_ONLY"))
            header_position = (cx, GROUND_Y+4.55, edge) if along_x else (edge, GROUND_Y+4.55, cz)
            rows.append(fixture(f"{room}_PORTAL_{side}_HEADER", room, "ARCH_BEAM",
                                header_position, rotation=(0,0 if along_x else 90,0),
                                scale=(1.40,.65,.65), editable=False,
                                collision="QUERY_ONLY"))
            sign_module = "SIGN_" + room.removeprefix("LAB_")
            sign_position = (cx, GROUND_Y+3.65, edge) if along_x else (edge, GROUND_Y+3.65, cz)
            rows.append(fixture(f"{room}_SIGN_{side}", room, sign_module, sign_position,
                                rotation=(0,0 if along_x else 90,0), editable=False,
                                collision="QUERY_ONLY"))


def corridor(rows, label, room, x0, z0, x1, z1, width=6.0):
    if abs(x0-x1) > 1e-6 and abs(z0-z1) > 1e-6:
        raise ValueError(f"non-axis corridor: {label}")
    half_x = (abs(x1-x0) or width)/2
    half_z = (abs(z1-z0) or width)/2
    rows.append(fixture(f"CORRIDOR_{label}", room, "ARCH_WALKWAY",
                        ((x0+x1)/2, GROUND_Y-.12, (z0+z1)/2),
                        scale=(half_x, 1, half_z), editable=False))


def lab_canopy(rows, room, cx, cz, hx, hz):
    """Open laboratory canopy: visible structure and luminaires, never a camera trap."""
    y = GROUND_Y + 5.55
    for side, x in (("W", cx-hx+1.0), ("E", cx+hx-1.0)):
        rows.append(fixture(f"{room}_CANOPY_{side}", room, "ARCH_TRUSS",
                            (x, y, cz), rotation=(0,90,0), scale=(hz/3,1,1),
                            collision="QUERY_ONLY", editable=False))
    for side, z in (("N", cz-hz+1.0), ("S", cz+hz-1.0)):
        rows.append(fixture(f"{room}_CANOPY_{side}", room, "ARCH_TRUSS",
                            (cx, y, z), scale=(hx/3,1,1),
                            collision="QUERY_ONLY", editable=False))
    for i, (dx, dz) in enumerate(((-.38,-.38),(.38,-.38),(-.38,.38),(.38,.38))):
        rows.append(fixture(f"{room}_LIGHT_{i}", room, "ARCH_LIGHT_PANEL",
                            (cx+dx*hx, y-.10, cz+dz*hz),
                            collision="QUERY_ONLY", editable=False))


def hub_temple_dome(rows):
    """Two-tier octagonal pavilion: a landmark inspired by stepped temple domes."""
    # Diagonal supports leave every cardinal street completely open for vehicles and mounts.
    for i, angle in enumerate((45,135,225,315)):
        a = math.radians(angle)
        rows.append(fixture(f"HUB_DOME_SUPPORT_{i}", "LAB_HUB", "ARCH_PILLAR",
                            (math.sin(a)*13.3, GROUND_Y+3.125, math.cos(a)*13.3),
                            scale=(.55,6.25/4.8,.55), editable=False))
    for tier, radius, y in ((1,12.3,GROUND_Y+6.25),
                            (2,7.4,GROUND_Y+8.95)):
        scale = radius * math.tan(math.pi/8) / 3
        for i, angle in enumerate(range(0,360,45)):
            a = math.radians(angle)
            rows.append(fixture(f"HUB_DOME_T{tier}_{i}", "LAB_HUB", "ARCH_DOME_RIB",
                                (math.sin(a)*radius, y, math.cos(a)*radius),
                                rotation=(0,angle,0), scale=(scale,1.25,1.25),
                                collision="QUERY_ONLY", editable=False))
    # Two reusable roof shells, separated by a 0.30m open clerestory/light band.
    # They sit far above the third-person camera; no solid flat slab blocks the HUB.
    rows.append(fixture("HUB_DOME_LOWER_SHELL", "LAB_HUB", "ARCH_DOME_LOWER",
                        (0,GROUND_Y+6.25,0), collision="QUERY_ONLY", editable=False))
    rows.append(fixture("HUB_DOME_UPPER_SHELL", "LAB_HUB", "ARCH_DOME_UPPER",
                        (0,GROUND_Y+8.95,0), collision="QUERY_ONLY", editable=False))
    for i, angle in enumerate((0,90,180,270)):
        a = math.radians(angle)
        rows.append(fixture(f"HUB_DOME_LIGHT_{i}", "LAB_HUB", "ARCH_LIGHT_PANEL",
                            (math.sin(a)*4.0, GROUND_Y+8.65, math.cos(a)*4.0),
                            rotation=(0,angle,0), collision="QUERY_ONLY", editable=False))
    rows.append(fixture("HUB_DOME_CROWN", "LAB_HUB", "ARCH_LIGHT_PANEL",
                        (0,GROUND_Y+12.35,0), scale=(1.15,1.6,1.15),
                        collision="QUERY_ONLY", editable=False))


def dome_shell(upper=False):
    """Bounded reusable current geometry; outward winding and double-sided roof material."""
    positions, normals, uvs, indices = [], [], [], []
    segments, rings = 48, 8
    for ring in range(rings+1):
        t = ring/rings
        if upper:
            phi = t*math.pi/2
            radius, y = math.cos(phi), math.sin(phi)
            dr, dy = -math.sin(phi), math.cos(phi)
        else:
            radius, y = 1-.4*t, math.sin(t*math.pi/2)
            dr, dy = -.4, math.cos(t*math.pi/2)*math.pi/2
        for segment in range(segments+1):
            angle = segment/segments*math.tau
            c,s = math.cos(angle),math.sin(angle)
            positions.append((radius*c,y,radius*s))
            length = math.hypot(dy,dr)
            normals.append((dy*c/length,-dr/length,dy*s/length))
            uvs.append((segment/segments,t))
    stride = segments+1
    for ring in range(rings):
        for segment in range(segments):
            a = ring*stride+segment; b = a+stride
            indices.extend((a,b,a+1,a+1,b,b+1))
    return Mesh(positions,normals,uvs,indices)


def vfx_podium_mesh(segments=16):
    """Low bevelled metal plinth; shared by every VFX stand, never per-effect geometry."""
    positions, normals, uvs, indices = [], [], [], []
    rings = ((-1.0, 1.0), (.58, .86), (1.0, .78))
    for ring_index, (y, radius) in enumerate(rings):
        for segment in range(segments + 1):
            angle = segment / segments * math.tau
            c, s = math.cos(angle), math.sin(angle)
            positions.append((c * radius, y, s * radius))
            normals.append((c, 0.18 if ring_index == 1 else 0.0, s))
            uvs.append((segment / segments, ring_index / 2.0))
    stride = segments + 1
    for ring_index in range(len(rings) - 1):
        for segment in range(segments):
            a = ring_index * stride + segment
            b = a + stride
            indices.extend((a, b, a + 1, a + 1, b, b + 1))
    top = len(positions)
    positions.append((0, 1, 0)); normals.append((0, 1, 0)); uvs.append((.5, .5))
    top_ring = (len(rings) - 1) * stride
    for segment in range(segments):
        indices.extend((top, top_ring + segment + 1, top_ring + segment))
    bottom = len(positions)
    positions.append((0, -1, 0)); normals.append((0, -1, 0)); uvs.append((.5, .5))
    for segment in range(segments):
        indices.extend((bottom, segment, segment + 1))
    return Mesh(positions, normals, uvs, indices)


def build_fixtures():
    # One unmistakable square/cross circulation plan: HUB and four continuous streets.
    r = [fixture("COLISEUM_BASE", "LAB_HUB", "ARCH_BASE",
                 (0,GROUND_Y-.28,0),scale=(64/6,1,64/6),editable=False,
                 collision="QUERY_ONLY"),
         fixture("HUB_FLOOR", "LAB_HUB", "ARCH_FLOOR",
                 (0,GROUND_Y-.12,0),scale=(2,1,2),editable=False)]
    for label,x0,z0,x1,z1 in (("N",0,-12,0,-46),("S",0,12,0,45),
                               ("W",-12,0,-46,0),("E",12,0,46,0)):
        corridor(r,"STREET_"+label,"LAB_HUB",x0,z0,x1,z1,width=14)
        vertical = label in "NS"
        cx,cz=(x0+x1)/2,(z0+z1)/2
        half_length=abs((z1-z0) if vertical else (x1-x0))/2
        for sign in (-1,1):
            x = sign*6.65 if vertical else cx
            z = cz if vertical else sign*6.65
            r.append(fixture(f"STREET_{label}_EDGE_{'A' if sign<0 else 'B'}",
                "LAB_HUB","ARCH_GUIDE",(x,GROUND_Y+.04,z),
                rotation=(0,90 if vertical else 0,0),
                scale=(half_length/3,1,1),collision="QUERY_ONLY",editable=False))
    # Low octagonal centre mark and four overhead wayfinding boards.
    for i,angle in enumerate(range(0,360,45)):
        a=math.radians(angle)
        r.append(fixture(f"HUB_RING_{i}","LAB_HUB","ARCH_GUIDE",
            (math.sin(a)*7.1,GROUND_Y+.04,math.cos(a)*7.1),
            rotation=(0,angle,0),scale=(.82,1,1),collision="QUERY_ONLY",editable=False))
    for label,module,x,z,rot in (("N","SIGN_VFX",0,-10.8,0),
                                 ("S","SIGN_PARKOUR",0,10.8,0),
                                 ("W","SIGN_PHYSICS",-10.8,0,90),
                                 ("E","SIGN_IMPACT",10.8,0,90)):
        for side in (-1,1):
            px = x + (side*5.6 if rot == 0 else 0)
            pz = z + (0 if rot == 0 else side*5.6)
            r.append(fixture(f"HUB_GUIDE_{label}_POST_{'A' if side<0 else 'B'}",
                "LAB_HUB","ARCH_PILLAR",(px,GROUND_Y+2.4,pz),
                scale=(.34,1,.34),collision="QUERY_ONLY",editable=False))
        r.append(fixture(f"HUB_GUIDE_{label}_HEADER","LAB_HUB","ARCH_BEAM",
            (x,GROUND_Y+4.65,z),rotation=(0,rot,0),scale=(2.0,.42,.48),
            collision="QUERY_ONLY",editable=False))
        r.append(fixture(f"HUB_WAYFIND_{label}","LAB_HUB",module,
            (x,GROUND_Y+3.95,z),rotation=(0,rot,0),scale=(.78,.75,.75),
            collision="QUERY_ONLY",editable=False))
    r.append(fixture("HUB_CORE_ANCHOR","LAB_HUB","FIXTURE_ANCHOR",
                     (0,GROUND_Y+.18,0),collision="QUERY_ONLY",trigger="FOCUS_HUB"))
    hub_temple_dome(r)

    shells = (("LAB_VFX",-17,-33,10,10,"E"),
              ("LAB_WATER",17,-33,10,10,"W"),
              ("LAB_AUDIO",0,-54,10,8,"S"),
              ("LAB_PHYSICS",-33,-15,10,8,"S"),
              ("LAB_MATERIAL",-33,15,10,8,"N"),
              ("LAB_NPC",-54,0,8,10,"E"),
              ("LAB_IMPACT",33,-15,10,8,"S"),
              ("LAB_WORLDGEN",33,15,10,8,"N"),
              ("LAB_ENVIRONMENT",54,0,8,10,"W"),
              ("LAB_ANIMATION",-17,33,10,10,"E"),
              ("LAB_EDITOR",17,33,10,10,"W"),
              ("LAB_PARKOUR",0,54,20,9,"N"))
    for room,cx,cz,hx,hz,door in shells: room_shell(r,room,cx,cz,hx,hz,door)
    for room,cx,cz,hx,hz in (("LAB_VFX",-17,-33,10,10),
                             ("LAB_PHYSICS",-33,-15,10,8),
                             ("LAB_PARKOUR",0,54,20,9),
                             ("LAB_WATER",17,-33,10,10)):
        lab_canopy(r,room,cx,cz,hx,hz)

    # R2: six honest canonical effects on one premium reusable podium family.
    vfx_stands = (("FIRE",-22.4,-38,"VFX_FIRE"),("SMOKE",-17.0,-38,"VFX_SMOKE"),
                  ("SPARKS",-11.6,-38,"VFX_SPARKS"),
                  ("LIGHTNING",-22.4,-28,"VFX_LIGHTNING"),
                  ("MAGIC",-17.0,-28,"VFX_SUMMON"),("IMPACT",-11.6,-28,"VFX_IMPACT"))
    for name,x,z,trigger in vfx_stands:
        r += [fixture(f"VFX_STAND_{name}","LAB_VFX","FIXTURE_VFX_PLINTH",
                      (x,GROUND_Y+.24,z),trigger=trigger,auto_loop=True),
              fixture(f"VFX_DECK_{name}","LAB_VFX","FIXTURE_VFX_DECK",
                      (x,GROUND_Y+.58,z),collision="QUERY_ONLY",editable=False),
              fixture(f"VFX_HALO_{name}","LAB_VFX","FIXTURE_VFX_HALO",
                      (x,GROUND_Y+.72,z),collision="QUERY_ONLY",editable=False),
              fixture(f"VFX_CONSOLE_{name}","LAB_VFX","FIXTURE_CONSOLE",
                      (x,GROUND_Y+.72,z+1.8),collision="QUERY_ONLY",trigger=trigger),
              fixture(f"VFX_LABEL_{name}","LAB_VFX","LABEL_"+name,
                      (x+1.22,GROUND_Y+1.42,z),rotation=(0,90,0),
                      collision="QUERY_ONLY",editable=False)]
    r.append(fixture("VFX_ROUTE_GUIDE","LAB_VFX","ZONE_VFX",
                     (-10.5,GROUND_Y+.04,-33),scale=(4.5,1,1),
                     collision="QUERY_ONLY",editable=False))
    r.append(fixture("VFX_STAND_EMPTY","LAB_VFX","FIXTURE_VFX_ANCHOR",
                     (-17,GROUND_Y+.82,-33),collision="QUERY_ONLY",trigger="NONE"))

    # R1: all live scenarios remain one canonical Jolt BoxCollider owner.
    r += [fixture("PHYSICS_DROP_STAND","LAB_PHYSICS","FIXTURE_STAND_PHYSICS",
                  (-37,GROUND_Y+.45,-15),trigger="PHYSICS_SPAWN_RUN"),
          fixture("PHYSICS_SLOPE_STAND","LAB_PHYSICS","FIXTURE_STAND_PHYSICS",
                  (-30,GROUND_Y+.45,-20),trigger="PHYSICS_SLOPE"),
          fixture("PHYSICS_SLOPE_GUIDE","LAB_PHYSICS","ARCH_RAMP",
                  (-30,GROUND_Y+.35,-23),rotation=(12,0,0),scale=(.7,1,.7),collision="QUERY_ONLY"),
          fixture("PHYSICS_DOMINO_STAND","LAB_PHYSICS","FIXTURE_STAND_PHYSICS",
                  (-36,GROUND_Y+.45,-9),trigger="PHYSICS_DOMINO"),
          fixture("PHYSICS_STONE_COMPARE","LAB_PHYSICS","ARCH_BLOCK",
                  (-41,GROUND_Y+.75,-20),scale=(.7,.7,.7),trigger="PHYSICS_STONE"),
          fixture("PHYSICS_RUBBER_COMPARE","LAB_PHYSICS","ARCH_BLOCK",
                  (-41,GROUND_Y+.75,-9),scale=(.7,.7,.7),trigger="PHYSICS_RUBBER"),
          fixture("PHYSICS_RESET_CONSOLE","LAB_PHYSICS","FIXTURE_CONSOLE",
                  (-25,GROUND_Y+.72,-14),collision="QUERY_ONLY",trigger="PHYSICS_RESET")]
    physics_labels = (("DROP",-37,-13.7),("SLOPE",-30,-18.7),("DOMINO",-36,-7.7),
                      ("STONE",-41,-18.7),("RUBBER",-41,-7.7),("RESET",-25,-12.7))
    for label,x,z in physics_labels:
        r.append(fixture(f"PHYSICS_LABEL_{label}","LAB_PHYSICS","LABEL_"+label,
                         (x,GROUND_Y+1.35,z),collision="QUERY_ONLY",editable=False))
    r.append(fixture("PHYSICS_ROUTE_GUIDE","LAB_PHYSICS","ZONE_PHYSICS",
                     (-33,GROUND_Y+.04,-10),rotation=(0,90,0),scale=(4,1,1),
                     collision="QUERY_ONLY",editable=False))
    for i in range(5):
        r.append(fixture(f"PHYSICS_DOMINO_GUIDE_{i}","LAB_PHYSICS","ARCH_BLOCK",
                         (-39+i*1.45,GROUND_Y+1,-8),scale=(.24,1,.55),collision="QUERY_ONLY"))

    # Impact annex has one uncluttered firing line and a readable target wall.
    r += [fixture("IMPACT_PROJECTILE_ORIGIN","LAB_IMPACT","FIXTURE_STAND",
                  (27,GROUND_Y+.45,-14),trigger="NONE"),
          fixture("IMPACT_TARGET","LAB_IMPACT","FIXTURE_TARGET",
                  (41,GROUND_Y+1.8,-14),rotation=(0,90,0),trigger="VFX_IMPACT")]
    for i,z in enumerate((-19,-9)):
        r.append(fixture(f"IMPACT_BARRIER_{i}","LAB_IMPACT","ARCH_BLOCK",
                         (35,GROUND_Y+1,z),scale=(.75,1,.75)))

    # R3 is a clean one-way training line: vault/step -> gap -> balance -> climb/wall.
    for i,h in enumerate((.25,.45,.65,.85)):
        r.append(fixture(f"PARKOUR_STEP_{i+1}","LAB_PARKOUR","ARCH_STEP",
            (-16+i*3.0,GROUND_Y+h,48),scale=(.72,max(.2,h/.15),.8)))
    for label,x,h in (("LOW",-15,.55),("MEDIUM",-10,.85),("HIGH",-5,1.1)):
        r.append(fixture(f"PARKOUR_VAULT_{label}","LAB_PARKOUR","ARCH_BEAM",
                         (x,GROUND_Y+h*.5,53),scale=(.5,h/.4,.7)))
    for i,gap in enumerate((.75,1.5,2.5)):
        x=1+i*6
        r += [fixture(f"PARKOUR_GAP_{i}_A","LAB_PARKOUR","ARCH_BLOCK",
                      (x,GROUND_Y+.5,49),scale=(.9,.5,.9)),
              fixture(f"PARKOUR_GAP_{i}_B","LAB_PARKOUR","ARCH_BLOCK",
                      (x+1.8+gap,GROUND_Y+.5,49),scale=(.9,.5,.9))]
    for i,(label,width) in enumerate((("WIDE",1.1),("MEDIUM",.7),("NARROW",.38))):
        r.append(fixture(f"PARKOUR_BEAM_{label}","LAB_PARKOUR","ARCH_BEAM",
                         (2+i*6,GROUND_Y+1.5,55),rotation=(0,90,0),
                         scale=(.8,1,width/.8)))
    r += [fixture("PARKOUR_MANTLE_LOW","LAB_PARKOUR","ARCH_BLOCK",
                  (-16,GROUND_Y+.65,59),scale=(1.3,.65,1)),
          fixture("PARKOUR_MANTLE_HIGH","LAB_PARKOUR","ARCH_BLOCK",
                  (-10,GROUND_Y+1.25,59),scale=(1.3,1.25,1)),
          fixture("PARKOUR_SLOPE_30","LAB_PARKOUR","ARCH_RAMP",
                  (-3,GROUND_Y+1,59),rotation=(30,0,0),scale=(.8,1,.8)),
          fixture("PARKOUR_WALLRUN_LONG","LAB_PARKOUR","ARCH_WALL_12M",
                  (10,GROUND_Y+2.4,61.5),scale=(1.25,1,1)),
          fixture("PARKOUR_LANDING_ZONE","LAB_PARKOUR","ARCH_FLOOR",
                  (17,GROUND_Y+.06,58),scale=(.4,.5,.45))]
    r.append(fixture("PARKOUR_ROUTE_GUIDE","LAB_PARKOUR","ZONE_PARKOUR",
                     (0,GROUND_Y+.04,49),rotation=(0,90,0),scale=(4,1,1),
                     collision="QUERY_ONLY",editable=False))

    # R4: visibly engineered dry basin; cyan label says WATER DRY, never fake water.
    r.append(fixture("WATER_DRY_BASIN_FLOOR","LAB_WATER","ARCH_FLOOR",
                     (16,GROUND_Y-.05,-33),scale=(1.25,.5,1.15),editable=False))
    for label,x,rise in (("DEEP",11.5,.10),("MID",16,.25),("SHALLOW",20.5,.42)):
        r.append(fixture(f"WATER_DRY_DEPTH_{label}","LAB_WATER","ARCH_FLOOR",
                         (x,GROUND_Y+rise-.12,-33),scale=(.35,1,.68),editable=False))
    for label,x,z,rotation,length in (("N",16,-39.5,(0,0,0),7.6),
                                      ("S",16,-26.5,(0,0,0),7.6),
                                      ("E",23.6,-33,(0,90,0),6.5)):
        r.append(fixture(f"WATER_DRY_RIM_{label}","LAB_WATER","ARCH_BASIN_WALL",
                         (x,GROUND_Y+.7,z),rotation=rotation,scale=(length,1,1),editable=False))
    for label,z in (("WAVE",-39),("SPLASH",-33),("FLOAT",-27)):
        r.append(fixture(f"WATER_FUTURE_{label}_CONTROL","LAB_WATER","FIXTURE_ANCHOR",
                         (24.5,GROUND_Y+.35,z),collision="QUERY_ONLY",trigger="NONE"))
    r.append(fixture("WATER_ROUTE_GUIDE","LAB_WATER","ZONE_WATER",
                     (10.5,GROUND_Y+.04,-33),scale=(4.5,1,1),
                     collision="QUERY_ONLY",editable=False))

    for room,cx,cz in (("LAB_MATERIAL",-33,15),("LAB_ENVIRONMENT",54,0),
                       ("LAB_ANIMATION",-17,33),("LAB_NPC",-54,0),
                       ("LAB_AUDIO",0,-54),("LAB_WORLDGEN",33,15),("LAB_EDITOR",17,33)):
        r += [fixture(f"{room}_PREPARED_STAND",room,"FIXTURE_STAND_FUTURE",
                      (cx,GROUND_Y+.45,cz),trigger="NONE"),
              fixture(f"{room}_PREPARED_CONSOLE",room,"FIXTURE_CONSOLE",
                      (cx+2.2,GROUND_Y+.72,cz+2.0),collision="QUERY_ONLY",trigger="NONE")]
    return r


def build_stage(fixtures):
    b=GlbBuilder(); checker=b.texture_png(checker_png(),"SOLUM_Coliseum_Light_Floor_Checker")
    materials={
        "BASE":b.material("SOLUM_COLISEUM_FOUNDATION_V2",(.36,.41,.45,1),0,.96),
        "FLOOR":b.material("SOLUM_COLISEUM_LIGHT_FLOOR_V2",(1,1,1,1),0,.92,texture=checker),
        "WALL":b.material("SOLUM_COLISEUM_WARM_WALL_V2",(.79,.83,.85,1),0,.9),
        "FRAME":b.material("SOLUM_COLISEUM_GRAPHITE_FRAME_V2",(.22,.26,.29,1),.12,.82),
        "ACCENT":b.material("SOLUM_COLISEUM_CYAN_GUIDE_V2",(.08,.43,.5,1),0,.86,emissive=(.015,.08,.09)),
        "LIGHT":b.material("SOLUM_COLISEUM_LAB_LIGHT_V2",(.72,.90,.96,1),0,.62,emissive=(.42,.70,.82)),
        "VFX_FLOOR":b.material("SOLUM_VFX_LAB_GRAPHITE_FLOOR_V1",(.055,.068,.082,1),.55,.46,
                                 emissive=(.003,.008,.012)),
        "VFX_WALL":b.material("SOLUM_VFX_LAB_GRAPHITE_WALL_V1",(.075,.088,.105,1),.42,.52,
                                emissive=(.004,.010,.014)),
        "VFX_METAL":b.material("SOLUM_VFX_PODIUM_DARK_METAL_V1",(.07,.085,.10,1),.82,.30,
                                 emissive=(.002,.005,.007)),
        "VFX_DECK":b.material("SOLUM_VFX_PODIUM_DECK_V1",(.12,.15,.18,1),.62,.34,
                                emissive=(.008,.018,.024)),
        "VFX_HALO":b.material("SOLUM_VFX_PODIUM_CYAN_HALO_V1",(.025,.42,.55,1),.18,.28,
                                emissive=(.04,.65,.88)),
        "ROOF":b.material("SOLUM_COLISEUM_IVORY_DOME_V2",(.85,.84,.78,1),.03,.78,
                          emissive=(.025,.024,.019),double_sided=True),
        "FUTURE":b.material("SOLUM_COLISEUM_FUTURE_STAND_V2",(.27,.31,.34,1),.10,.68,emissive=(.012,.018,.020)),
        "IMPACT":b.material("SOLUM_COLISEUM_IMPACT_MARK_V2",(.45,.28,.11,1),0,.84,emissive=(.045,.025,.005)),
        "ZONE_PHYSICS":b.material("SOLUM_COLISEUM_PHYSICS_GUIDE_V2",(.72,.39,.06,1),0,.75,emissive=(.10,.045,.004)),
        "ZONE_VFX":b.material("SOLUM_COLISEUM_VFX_GUIDE_V2",(.48,.08,.68,1),0,.72,emissive=(.08,.008,.12)),
        "ZONE_PARKOUR":b.material("SOLUM_COLISEUM_PARKOUR_GUIDE_V2",(.16,.55,.12,1),0,.78,emissive=(.015,.09,.009)),
        "ZONE_WATER":b.material("SOLUM_COLISEUM_WATER_GUIDE_V2",(.04,.45,.61,1),0,.72,emissive=(.004,.07,.12))}
    # Signs are real scene geometry with deterministic textures, not UI-only hints.  Room
    # families keep restrained accent colours while the common dark plate remains legible
    # against the light architecture from either street approach.
    sign_colors = {
        "PHYSICS": (248, 191, 75, 255),
        "VFX": (214, 116, 255, 255),
        "PARKOUR": (137, 226, 104, 255),
        "WATER": (72, 205, 238, 255),
        "IMPACT": (255, 132, 78, 255),
    }
    for room, text in ROOM_LABELS.items():
        key = "SIGN_" + room.removeprefix("LAB_")
        color = next((value for token, value in sign_colors.items() if token in key),
                     (112, 215, 229, 255))
        texture = b.texture_png(label_png(text, color), "SOLUM_COLISEUM_LABEL_" + key)
        materials[key] = b.material("SOLUM_COLISEUM_" + key + "_V2", (1,1,1,1),
                                    0, .88, texture=texture, emissive=(.018,.026,.029))
    for label, text in EXHIBIT_LABELS.items():
        key = "LABEL_" + label
        if label in ("FIRE", "SMOKE", "SPARKS", "LIGHTNING", "MAGIC", "DUST",
                     "PROJECTILE", "IMPACT"):
            color = (214,116,255,255) if label != "IMPACT" else (255,132,78,255)
        else:
            color = (248,191,75,255)
        texture = b.texture_png(label_png(text, color), "SOLUM_COLISEUM_EXHIBIT_" + key)
        materials[key] = b.material("SOLUM_COLISEUM_" + key + "_V2", (1,1,1,1),
                                    0, .88, texture=texture, emissive=(.018,.026,.029))
    def module_mesh(mid, family):
        if mid == "ARCH_DOME_LOWER": return dome_shell()
        if mid == "ARCH_DOME_UPPER": return dome_shell(upper=True)
        if mid == "FIXTURE_VFX_PLINTH" or mid == "FIXTURE_VFX_DECK":
            return vfx_podium_mesh()
        if mid == "FIXTURE_VFX_HALO": return ring(32)
        mesh = box()
        if family == "SIGNAGE":
            # The production glTF/Filament path presents authored PNG rows upside-down on these
            # street-facing box faces. Flip V in geometry, never the source label pixels.
            mesh.uvs = [(u,1.0-v) for u,v in mesh.uvs]
        return mesh
    meshes={mid:b.mesh("MESH_"+mid,module_mesh(mid,values[0]),materials[values[2]])
            for mid,values in MODULES.items()}
    for row in fixtures:
        half=MODULES[row["moduleId"]][1]; scale=row["transform"]["scale"]
        node_scale=tuple(half[i]*scale[i] for i in range(3))
        index=b.node(row["nodeName"],meshes[row["moduleId"]],tuple(row["transform"]["location"]),node_scale)
        rotation=row["transform"]["rotationDegrees"]
        if any(abs(v)>1e-6 for v in rotation): b.nodes[index]["rotation"]=list(quaternion_xyz(rotation))
    return b.build()


def build_flat_heightfield():
    header=struct.pack("<4siiiii6f",b"SHT1",1,48,2,2,4,MIN_X,MAX_Z,MAX_X-MIN_X,MIN_Z-MAX_Z,.001,GROUND_Y)
    return header+struct.pack("<4H",0,0,0,0)


def sha(data): return hashlib.sha256(data).hexdigest()


def main():
    OUT.mkdir(parents=True,exist_ok=True); fixtures=build_fixtures()
    stage=build_stage(fixtures); collision=build_flat_heightfield()
    (OUT/"p63_gameplay_lab_stage.glb").write_bytes(stage)
    (OUT/"p63_gameplay_lab_flat.sht").write_bytes(collision)
    manifest={"schema":"solum.coliseum/v1","status":"COLISEUM_V2_SQUARE_CROSS_WAYFINDING_VISUAL_QA",
              "stageAsset":"env/p63/p63_gameplay_lab_stage.glb","stageSha256":sha(stage),
              "collisionAsset":"env/p63/p63_gameplay_lab_flat.sht","collisionSha256":sha(collision),
              "groundY":GROUND_Y,"bounds":{"minX":MIN_X,"maxX":MAX_X,"minZ":MIN_Z,"maxZ":MAX_Z},
              "defaultMaterial":{"id":"SOLUM_COLISEUM_LIGHT_FLOOR_V2","base":"light warm-gray checker modular tile","metallic":0.0,"roughness":.92,"accent":"restrained cyan/teal; graphite frame","authoredMaterialOverwrite":False},
              "layoutTruth":"SQUARE_HUB_FOUR_CARDINAL_STREETS_ROOMS_ALONG_SIDES",
              "travelClearance":{"streetWidthMeters":14.0,"roomPortalWidthMeters":8.0,
                                  "designedFor":["on-foot","deer","sports car"]},
              "laboratoryArchitecture":"OPEN_TRUSSES_EMISSIVE_LUMINAIRES_AND_TWO_TIER_HUB_PAVILION",
              "wayfinding":"WORLD_SPACE_LABELS_PLUS_CAPABILITY_COLOR",
              "moduleCatalogPolicy":"REUSABLE_ENGINE_MODULES_NOT_PER_SCENE_MODELS",
              "modules":[{"id":mid,"family":v[0],"halfExtents":v[1],"materialClass":v[2]} for mid,v in MODULES.items()],
              "rooms":[{"id":rid,"bounds":bounds,"focusEye":eye,"focusTarget":target,"implemented":implemented} for rid,bounds,eye,target,implemented in ROOMS],
              "fixtures":fixtures,"sourceAssetReused":"private_premium/meadow/meadow_quinn_stage.glb",
              "showcaseTruth":{"physics":"JOLT_P3_DROP_SLOPE_DOMINO_STONE_RUBBER_RESET; sphere/hinge unsupported",
                               "vfx":"FIRE_SMOKE_SPARKS_LIGHTNING_AREA_SURFACE_REACTION_CURRENT_CANONICAL",
                               "parkour":"TEST_GEOMETRY_ONLY_NO_NEW_ULS",
                               "water":"DRY_BASIN_FRAME_NO_WATER_RENDERER",
                               "futureRooms":"SEVEN_PHYSICAL_PREPARED_ROOMS_NO_SYSTEM_TRIGGER"},
              "sourceContentRetained":["Quinn","animations","weapons","deer","sports car"],
              "sourceRenderablesSuppressed":["SOLUM_Meadow_Landscape","SOLUM_CharacterWater_Surface"],
              "uds":"OFF","premiumVegetation":"OFF",
              "roomRuntime":"GEOMETRY_RESIDENT_SYSTEM_LOOPS_ACTIVATION_GATED_NOT_FULL_STREAMING",
              "collision":"STATIC_SOLID_AABB_CAPSULE_RESOLVE_WITH_LAYER_MASK_FOUNDATION"}
    (OUT/"SOLUM_COLISEUM_MANIFEST_V1.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    legacy=dict(manifest); legacy["schema"]="solum.p63.gameplay_lab/v2-coliseum"
    (OUT/"P63_GAMEPLAY_LAB_MANIFEST.json").write_text(json.dumps(legacy,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"stageSha256":sha(stage),"stageBytes":len(stage),"fixtureCount":len(fixtures),"roomCount":len(ROOMS),"moduleCount":len(MODULES)},indent=2))


if __name__=="__main__": main()
