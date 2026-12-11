#!/usr/bin/env python3
"""LD1 review only: package C++-cooked triangles for the existing Filament still."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import zlib


def native(exe, scene, mode):
    return subprocess.run([str(exe.resolve()), str(scene.resolve()), mode],
                          check=True, capture_output=True, timeout=10).stdout


def digest(data):
    return hashlib.sha256(data).hexdigest()


def rgb_png(side, raw):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    if not 0 < side <= 256 or len(raw) != 3*side*side:
        raise ValueError("PREVIEW_RGB8_MAP_SHAPE")
    rows = b"".join(b"\0"+raw[i:i+3*side] for i in range(0,len(raw),3*side))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B",side,side,8,2,0,0,0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def rgba_png(side, raw):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    if not 0 < side <= 512 or len(raw) != 4*side*side:
        raise ValueError("PREVIEW_RGBA8_MAP_SHAPE")
    rows = b"".join(b"\0"+raw[i:i+4*side] for i in range(0,len(raw),4*side))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B",side,side,8,6,0,0,0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def checker():
    return rgb_png(16,b"".join(
        b"\x93\x94\x97" if (x//8 + y//8) % 2 else b"\xb8\xb9\xbb"
        for y in range(16) for x in range(16)))


def pack(doc, angle, target, distance, preview_tints=None, smooth=False, preview_maps=None,
         surface_tints=None, elevation=None, vertex_tints=None, authored_uv=None, authored_corner_uv=None):
    source_eye = (53, 42, 82)  # WaterLayoutStill camera relative to its target.
    scale = math.sqrt(sum(x*x for x in source_eye)) / distance
    rotation = math.atan2(source_eye[0], source_eye[2]) - angle
    c, s = math.cos(rotation), math.sin(rotation)
    x,y,z = target
    matrix = [scale*c,0,-scale*s,0, 0,scale,0,0, scale*s,0,scale*c,0,
              -1-scale*(c*x+s*z),1-scale*y,2-scale*(-s*x+c*z),1]
    if elevation is not None:
        yaw = math.atan2(source_eye[0],source_eye[2])
        pitch = elevation - math.atan2(source_eye[1],math.hypot(source_eye[0],source_eye[2]))
        def transform(p):
            a,b,k = p
            x1 = math.cos(angle)*a-math.sin(angle)*k
            z1 = math.sin(angle)*a+math.cos(angle)*k
            y2 = math.cos(pitch)*b-math.sin(pitch)*z1
            z2 = math.sin(pitch)*b+math.cos(pitch)*z1
            return [scale*(math.cos(yaw)*x1+math.sin(yaw)*z2),scale*y2,
                    scale*(-math.sin(yaw)*x1+math.cos(yaw)*z2)]
        tx,ty,tz = transform(target)
        matrix = [*transform((1,0,0)),0,*transform((0,1,0)),0,*transform((0,0,1)),0,
                  -1-tx,1-ty,2-tz,1]
    extras = {k: doc[k] for k in ("documentId", "revision")}
    g = dict(asset=dict(version="2.0", generator="SOLUM LD1 C++ review", extras=extras),
             scene=0, scenes=[dict(nodes=[0])], nodes=[dict(matrix=matrix, children=[])],
             meshes=[], accessors=[], bufferViews=[], buffers=[])
    payload = bytearray()

    def view(data):
        i = len(g["bufferViews"])
        payload.extend(b"\0" * (-len(payload)%4))
        g["bufferViews"].append(dict(buffer=0, byteOffset=len(payload), byteLength=len(data)))
        payload.extend(data)
        return i

    def attr(values, measure=False):
        width = len(values[0])
        i = len(g["accessors"])
        v = view(struct.pack(f"<{len(values)*width}f", *(n for p in values for n in p)))
        a = dict(bufferView=v, componentType=5126, type=f"VEC{width}", count=len(values))
        if measure:
            a.update(min=[min(p[i] for p in values) for i in range(width)],
                     max=[max(p[i] for p in values) for i in range(width)])
        g["accessors"].append(a)
        return i

    g.update(images=[dict(bufferView=view(checker()), mimeType="image/png")],
             samplers=[dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)],
             textures=[dict(sampler=0, source=0)],
             materials=[dict(name="LD1 review grid", pbrMetallicRoughness=dict(
                 baseColorTexture=dict(index=0), metallicFactor=0, roughnessFactor=.91))])
    total = 0
    material_ids = {}
    def add_map(side, rgb8):
        i = len(g["textures"])
        g["textures"].append(dict(sampler=0,source=len(g["images"])))
        g["images"].append(dict(bufferView=view(rgb_png(side,rgb8)),mimeType="image/png"))
        return dict(index=i)

    def color(tint):
        if tint not in material_ids:
            if len(tint) not in (5,6) or not all(0<=v<=1 for v in tint):
                raise ValueError("PREVIEW_TINT_RANGE")
            alpha=tint[5] if len(tint)==6 else 1.
            material_ids[tint] = len(g["materials"])
            preview=dict(name="Review palette only",pbrMetallicRoughness=dict(
                baseColorFactor=list(tint[:3])+[alpha],metallicFactor=tint[3],roughnessFactor=tint[4]))
            if alpha<1.:
                preview['alphaMode']='BLEND'
            g["materials"].append(preview)
        return material_ids[tint]
    for o in doc["objects"]:
        xyz, normals, uv, faces = [], [], [], []
        projection=(authored_uv or {}).get(o['id'])
        corners=(authored_corner_uv or {}).get(o['id'])
        if projection is None and corners is None and o.get("uv0Basis")=="SPINE_ARCLENGTH_PERIODIC_V1":
            corners=o["uv0Corners"]
        if corners is not None and (projection is not None or len(corners)!=3*len(o['triangles']) or any(
                len(p)!=2 or not all(math.isfinite(v) for v in p) for p in corners)):
            raise ValueError("PREVIEW_AUTHORED_CORNER_UV_INVALID")
        if projection is not None and (len(projection)!=len(o['points']) or any(
                len(p)!=2 or not all(math.isfinite(v) for v in p) for p in projection)):
            raise ValueError("PREVIEW_AUTHORED_UV_INVALID")
        colors = (vertex_tints or {}).get(o["id"])
        if colors is not None and (len(colors)!=len(o["points"]) or any(
                len(p)!=3 or any(not 0<=x<=1 for x in p) for p in colors)):
            raise ValueError("PREVIEW_VERTEX_COLORS_INVALID")
        vertex_normals = [[0.,0.,0.] for _ in o["points"]] if smooth else None
        order = []
        for a,b,c,face in o["triangles"]:
            pts = [o["points"][i] for i in (a,b,c)]
            u = [n-m for n,m in zip(pts[1],pts[0])]
            v = [n-m for n,m in zip(pts[2],pts[0])]
            n = [u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
            length = math.sqrt(sum(x*x for x in n))
            if length <= 1.e-9 or face < 1:
                raise ValueError("BLOCKOUT_DERIVED_TRIANGLE")
            axis = max(range(3), key=lambda i: abs(n[i]))
            ij = ((2,1),(0,2),(0,1))[axis]
            xyz.extend(pts)
            normals.extend([tuple(x/length for x in n)]*3)
            if vertex_normals is not None or colors is not None:
                order.extend((a,b,c))
            if vertex_normals is not None:
                for i in (a,b,c):
                    for j in range(3):
                        vertex_normals[i][j] += n[j]
            if corners is not None:
                start=3*len(faces);uv.extend(corners[start:start+3])
            elif projection is None:
                uv.extend((p[ij[0]]*.5, p[ij[1]]*.5) for p in pts)
            else:
                uv.extend(projection[j] for j in (a,b,c))
            faces.append(face)
        if vertex_normals is not None:
            for corner,i in enumerate(order):
                direction = vertex_normals[i]
                length = math.sqrt(sum(c*c for c in direction))
                if length > 1.e-12:
                    normals[corner] = tuple(c/length for c in direction)
        total += len(faces)
        g["nodes"][0]["children"].append(len(g["nodes"]))
        name = o["id"] if "placementId" not in o else o["placementId"] + "/" + o["id"]
        g["nodes"].append(dict(name=name, mesh=len(g["meshes"])))
        material = 0
        if preview_maps and o["id"] in preview_maps:
            tag,recipe_maps = preview_maps[o["id"]]
            if tag not in material_ids:
                material_ids[tag] = len(g["materials"])
                side = recipe_maps["size"]
                if "baseColorSrgbAlpha" in recipe_maps:
                    # cut-out map (hair cards): RGBA base colour, alpha MASK, double sided; optional factors
                    i = len(g["textures"])
                    g["textures"].append(dict(sampler=0,source=len(g["images"])))
                    g["images"].append(dict(bufferView=view(rgba_png(recipe_maps["size"],
                        bytes.fromhex(recipe_maps["baseColorSrgbAlpha"]))),mimeType="image/png"))
                    g["materials"].append(dict(name=tag,alphaMode="MASK",alphaCutoff=recipe_maps.get("alphaCutoff",.5),
                        doubleSided=True,pbrMetallicRoughness=dict(baseColorTexture=dict(index=i),
                        metallicFactor=0,roughnessFactor=recipe_maps["roughness"])))
                else:
                    base,rm,norm = (add_map(side,bytes.fromhex(recipe_maps[k])) for k in
                        ("baseColorSrgb","metallicRoughnessLinear","normalLinear"))
                    g["materials"].append(dict(name=tag,normalTexture=norm,pbrMetallicRoughness=dict(
                        baseColorTexture=base,metallicRoughnessTexture=rm,metallicFactor=1,roughnessFactor=1)))
            material = material_ids[tag]
        elif preview_tints and o["id"] in preview_tints:
            material = color(preview_tints[o["id"]])
        selectors = (surface_tints or {}).get(o["id"])
        if selectors:
            groups = {}
            bands = o["triangleBands"]
            if len(bands)!=len(faces):
                raise ValueError("PREVIEW_SURFACE_BAND_SHAPE")
            for i,pair in enumerate(zip(faces,bands)):
                tint = selectors.get(pair)
                groups.setdefault(color(tint) if tint else material,[]).append(i)
            primitives = []
            for mat,indices in groups.items():
                corners = [j for i in indices for j in range(3*i,3*i+3)]
                attrs = dict(POSITION=attr([xyz[j] for j in corners],True),
                    NORMAL=attr([normals[j] for j in corners]),TEXCOORD_0=attr([uv[j] for j in corners]))
                if colors is not None:
                    attrs['COLOR_0']=attr([colors[order[j]] for j in corners])
                primitives.append(dict(attributes=attrs,material=mat,extras=dict(
                    triangleFaceIds=[faces[i] for i in indices],triangleBands=[bands[i] for i in indices])))
            g["meshes"].append(dict(primitives=primitives))
        else:
            attributes = dict(POSITION=attr(xyz, True), NORMAL=attr(normals), TEXCOORD_0=attr(uv))
            if colors is not None:
                attributes['COLOR_0']=attr([colors[i] for i in order])
            g["meshes"].append(dict(primitives=[dict(attributes=attributes, material=material)],
                                    extras=dict(triangleFaceIds=faces)))
    payload.extend(b"\0" * (-len(payload)%4))
    g["buffers"].append(dict(byteLength=len(payload)))
    header = json.dumps(g, separators=(",", ":"), allow_nan=False).encode()
    header += b" " * (-len(header)%4)
    blob = (struct.pack("<4sII", b"glTF", 2, 28+len(header)+len(payload)) +
            struct.pack("<I4s",len(header),b"JSON") + header +
            struct.pack("<I4s",len(payload),b"BIN\0") + payload)
    return blob, total


def main():
    p = argparse.ArgumentParser()
    p.add_argument("exe", type=Path)
    p.add_argument("arch", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir(exist_ok=True)
    scene = a.out/"courtyard_v3.json"
    scene_bytes = native(a.exe, a.arch, "courtyard")
    scene.write_bytes(scene_bytes)
    raw = native(a.exe, scene, "geometry")
    geo, source = json.loads(raw), json.loads(scene_bytes)
    (a.out/"geometry.json").write_bytes(raw)
    assert (geo["documentId"],geo["revision"]) == (source["documentId"],source["revision"])
    assert [e["id"] for e in geo["objects"]] == [e["id"] for e in source["entities"]]
    for mesh, entity in zip(geo["objects"], source["entities"]):
        ring = entity["ring"]
        assert len(mesh["triangles"]) == 4 * len(ring) - 4
        assert {t[3] for t in mesh["triangles"]} == {1,2,*[c[0] for c in ring]}
    receipt = dict(stage="DERIVED_PREVIEW", documentId=geo["documentId"], revision=geo["revision"],
                   arch_sha256=digest(a.arch.read_bytes()), scene_sha256=digest(scene_bytes),
                   geometry_sha256=digest(raw), objects=len(geo["objects"]), outputs={})
    for name,yaw,target,distance in (("courtyard", .39,(0,1.4,-1),34),
                                     ("arcade", -.12,(.2,3.0,-8),15)):
        glb, count = pack(geo,yaw,target,distance)
        (a.out/f"{name}.glb").write_bytes(glb)
        receipt["outputs"][name] = dict(triangles=count, sha256=digest(glb))
    (a.out/"derived.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
