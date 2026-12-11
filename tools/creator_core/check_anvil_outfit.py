#!/usr/bin/env python3
"""Modular outfit on the Anvil character base: MCP char_outfit -> review GLBs (host), then optional device stills.

Character and outfit are documents. Geometry comes wholly from C++ (SolumAnvilOutfit.h); fabric maps come from the
existing anvil.material.bake. The same outfit document is also fitted to a second body (different sliders) to show
that modules re-fit automatically, with no per-body values.
usage: check_anvil_outfit.py <out_dir> [character.json] [outfit.json]
"""
import hashlib
import json
import math
import sys
from pathlib import Path

from check_anvil_architecture import ROOT, call, need, pack, save
import anvil_tools_path  # noqa: F401  (adds tools/mcp_server to sys.path)
import anvil_tools
import review_anvil_character
from review_anvil_character import glb_chunks, material_audit
review_anvil_character.GLB_LIMIT = 32 * 2**20   # full-body reviews; the device copy runner has the same budget

BASE = ROOT / "_work/anvil_3d_20261121"
CHARACTER = BASE / "portrait_brunette_custom_head_21/hero.anvil.character.json"
OUTFIT = BASE / "character_modules_01/adventurer_outfit_v1.anvil.outfit.json"
TILE_M = {"weave": .035, "brushed": .08, "fibers": .05}   # buckle UVs are metres too   # metres per texture repeat, per pattern

# fabric recipes: data for anvil.material.bake (linear RGB). Colours read from the owner's reference turnaround.
FABRICS = {
    "wool_midnight_coat": dict(pattern="weave", cells=16, seed=11, roughness=.86, metallic=0., relief=.55,
                               dark=[.018, .021, .028], light=[.052, .058, .072]),
    "wool_charcoal_trousers": dict(pattern="weave", cells=16, seed=23, roughness=.82, metallic=0., relief=.40,
                                   dark=[.016, .015, .014], light=[.040, .038, .035]),
    "leather_umber_boots": dict(pattern="brushed", cells=8, seed=37, roughness=.55, metallic=0., relief=.35,
                                dark=[.022, .016, .012], light=[.070, .052, .040]),
    "satin_oxblood_lining": dict(pattern="weave", cells=16, seed=53, roughness=.45, metallic=0., relief=.20,
                                 dark=[.055, .008, .010], light=[.15, .022, .026]),
    "brass_buckle": dict(pattern="brushed", cells=8, seed=61, roughness=.38, metallic=1., relief=.25,
                         dark=[.30, .20, .07], light=[.55, .40, .16]),
    "linen_ivory_shirt": dict(pattern="weave", cells=16, seed=41, roughness=.80, metallic=0., relief=.30,
                              dark=[.42, .38, .31], light=[.62, .57, .48]),
}


def digest(b):
    return hashlib.sha256(b).hexdigest()


def fabric_maps():
    maps = {}
    for name, r in FABRICS.items():
        recipe = dict(schema="solum.anvil.material", version=1, size=128, **r)
        maps[name] = (recipe, need(call("anvil.material.bake", recipe=recipe, dry_run=False))["maps"])
    return maps


def scene_for(character, outfit, maps):
    body = need(call("anvil.character.inspect", character=character, dry_run=False))["geometry"]
    fitted = need(call("anvil.character.outfit", character=character, outfit=outfit, dry_run=False))["outfit"]
    objects = [o for o in body["objects"] if o["id"] == "body"]
    preview, uv = {}, {}
    for m in fitted["objects"]:
        recipe, baked = maps[m["material"]]
        k = TILE_M[recipe["pattern"]]
        uv[m["id"]] = [[u / k, v / k] for u, v in m["uv0Corners"]]
        preview[m["id"]] = ("Anvil fabric " + m["material"], baked)
        objects.append({k2: v2 for k2, v2 in m.items() if k2 not in ("uv0Basis", "uv0Corners")})
    return dict(body, objects=objects), preview, uv, fitted


def base_scene(base_id, outfit, maps, shape=None):
    """Stored base (e.g. adventurer_v30): render meshes from the base file, outfit from anvil.base.outfit."""
    base = json.loads(anvil_tools.BASES[base_id].read_text())
    extra = {"shape": shape} if shape else {}
    fitted = need(call("anvil.base.outfit", base=base_id, outfit=outfit, dry_run=False, **extra))["outfit"]
    render = need(call("anvil.base.body", base=base_id, shape=shape, dry_run=False))["body"]["objects"] if shape else base["render"]
    objects = [{k: v for k, v in o.items() if k != "uv0Corners"} for o in render]
    preview, uv = {}, {}
    for m in fitted["objects"]:
        recipe, baked = maps[m["material"]]
        k = TILE_M[recipe["pattern"]]
        uv[m["id"]] = [[u / k, v / k] for u, v in m["uv0Corners"]]
        preview[m["id"]] = ("Anvil fabric " + m["material"], baked)
        objects.append({k2: v2 for k2, v2 in m.items() if k2 not in ("uv0Basis", "uv0Corners")})
    return dict(documentId="base:" + base_id, revision=outfit["revision"], objects=objects), preview, uv, fitted


def main_base(out, base_id="adventurer_v30", outfit_path=OUTFIT, hair_path=None, shape_path=None, skin_path=None):
    out = Path(out); out.mkdir(parents=True, exist_ok=False)
    outfit = json.loads(Path(outfit_path).read_text()); maps = fabric_maps()
    shape = json.loads(Path(shape_path).read_text()) if shape_path else None
    scene, preview, uv, fitted = base_scene(base_id, outfit, maps, shape)
    hair_witness = None
    tints = {"body": (.50, .31, .23, 0., .50), "eye_l": (.55, .52, .48, 0., .25), "eye_r": (.55, .52, .48, 0., .25),
             "cornea_l": (.9, .9, .92, 0., .03, .12), "cornea_r": (.9, .9, .92, 0., .03, .12)}
    if hair_path:   # hair cards + generated fibre atlas from anvil.base.hair
        style = json.loads(Path(hair_path).read_text())
        hair = need(call("anvil.base.hair", base=base_id, hair=style, dry_run=False,
                         **({"shape": shape} if shape else {})))["hair"]
        for o in hair["objects"]:
            if o["id"] == "hair:cap":   # opaque scalp cap in the style's root colour
                tints[o["id"]] = (*style["colour"][0], 0., style["roughness"])
                scene["objects"].append({k: v for k, v in o.items()})
                continue
            uv[o["id"]] = o["uv0Corners"]
            preview[o["id"]] = ("Anvil hair fibre atlas", hair["atlas"])
            scene["objects"].append({k: v for k, v in o.items() if k not in ("uv0Basis", "uv0Corners")})
        hair_witness = hair["witness"]
        save(out / "hair.anvil.hair.json", style)
    vertex = {}
    if skin_path:   # skin tool: zone colours per body vertex x tileable pore map on the authored UVs
        skin_style = json.loads(Path(skin_path).read_text())
        skin = need(call("anvil.base.skin", base=base_id, skin=skin_style, dry_run=False))["skin"]
        pores = dict(schema="solum.anvil.material", version=1, pattern="pores", size=256, cells=8, seed=5,
                     roughness=.48, metallic=0., relief=.30, dark=[.86, .86, .86], light=[1., 1., 1.])
        baked = need(call("anvil.material.bake", recipe=pores, dry_run=False))["maps"]
        body_src = json.loads(anvil_tools.BASES[base_id].read_text())["render"][0]
        assert body_src["id"] == "body"
        k = skin["uvScale"]
        uv["body"] = [[a * k, b * k] for a, b in body_src["uv0Corners"]]
        preview["body"] = ("Anvil skin pores", baked)
        vertex["body"] = skin["vertexColors"]
        for eid, cols in skin["eyeColors"].items():   # iris / pupil / sclera per eye vertex; white factor
            vertex[eid] = cols
            tints[eid] = (1., 1., 1., 0., .12)
        save(out / "skin.anvil.skin.json", skin_style)
    h = max(p[1] for o in scene["objects"] if o["id"] == "body" for p in o["points"])
    head = [0., h - .12, .02]
    derived = {}
    views = [("girl_front", 0., [0., h * .5, 0.], 3.0), ("girl_three_quarter", .74, [0., h * .5, 0.], 3.0),
             ("girl_profile", math.pi / 2, [0., h * .5, 0.], 3.0), ("girl_back", math.pi, [0., h * .5, 0.], 3.0),
             ("girl_face", .35, head, .55), ("girl_face_front", 0., [0., h - .11, .03], .42)]
    import os
    only = os.environ.get("SOLUM_OUTFIT_VIEWS")   # optional comma list, e.g. for motion sequences
    if only:
        views = [v for v in views if v[0] in only.split(",")]
    views.append(("girl_torso", .5, [0., h * .72, 0.], 1.35))
    if only:
        views = [v for v in views if v[0] in only.split(",")]
    for name, yaw, target, dist in views:
        data, n = pack(scene, yaw, target, dist, preview_tints=tints, smooth=True, elevation=.02,
                       preview_maps=preview, authored_corner_uv=uv, vertex_tints=vertex or None)
        j, buf = glb_chunks(data); audit = material_audit(j, buf, {})
        assert not audit["collapsed_uv"], audit["collapsed_uv"]
        (out / (name + ".glb")).write_bytes(data)
        derived[name] = dict(sha256=digest(data), triangles=n, renderables=len(scene["objects"]),
                             camera=dict(yaw=yaw, target=target, distance=dist), bytes=len(data))
    save(out / "outfit.anvil.outfit.json", outfit)
    save(out / "receipt.json", dict(owner="ANVIL_BASE_OUTFIT", base=base_id, derived=derived,
                                    witness={o["id"]: o["witness"] for o in fitted["objects"]}, hair=hair_witness,
                                    scope="STATIC_FITTED_MODULES_V1_ON_ADVENTURER_BASE_NO_HAIR_NO_SKIN_TEXTURE"))
    print(json.dumps({k: (v["triangles"], v["bytes"]) for k, v in derived.items()}))


def main(out, character_path=CHARACTER, outfit_path=OUTFIT):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    character = json.loads(Path(character_path).read_text())
    outfit = json.loads(Path(outfit_path).read_text())
    maps = fabric_maps()
    # second body: same outfit, different sliders (re-fit check)
    other = need(call("anvil.character.shape", character=character, expected_revision=character["revision"],
                      torso_width=1.0, height_scale=.95, dry_run=False))["character"]
    derived, witness = {}, {}
    tints = {"body": (.62, .46, .38, 0., .55)}
    for tag, ch in (("a", character), ("b", other)):
        scene, preview, uv, fitted = scene_for(ch, outfit, maps)
        witness[tag] = {o["id"]: o["witness"] for o in fitted["objects"]}
        ys = [p[1] for o in scene["objects"] if o["id"] == "body" for p in o["points"]]
        h = max(ys)
        views = [("outfit_front", 0.), ("outfit_three_quarter", .74), ("outfit_profile", math.pi / 2),
                 ("outfit_back", math.pi)] if tag == "a" else [("outfit_refit_front", 0.)]
        for name, yaw in views:
            data, n = pack(scene, yaw, [0., h * .5, 0.], 3.0, preview_tints=tints, smooth=True, elevation=.02,
                           preview_maps=preview, authored_corner_uv=uv)
            j, buf = glb_chunks(data)
            audit = material_audit(j, buf, {})
            assert not audit["collapsed_uv"], audit["collapsed_uv"]
            (out / (name + ".glb")).write_bytes(data)
            derived[name] = dict(sha256=digest(data), triangles=n, renderables=len(scene["objects"]),
                                 camera=dict(yaw=yaw, target=[0., h * .5, 0.], distance=3.0))
    save(out / "hero.anvil.character.json", character)
    save(out / "hero_refit.anvil.character.json", other)
    save(out / "outfit.anvil.outfit.json", outfit)
    save(out / "fabrics.json", {k: v[0] for k, v in maps.items()})
    save(out / "receipt.json", dict(owner="ANVIL_MODULAR_OUTFIT", solids=len(scene["objects"]),
                                    source_sha256=digest(json.dumps(character, sort_keys=True).encode()),
                                    derived=derived, witness=witness,
                                    scope="STATIC_FITTED_MODULES_V1_NO_SKIRT_NO_CLOTH_SIM_NO_RIG"))
    print(json.dumps(dict(derived={k: v["triangles"] for k, v in derived.items()}, witness=witness)))


if __name__ == "__main__":
    if sys.argv[1] == "--base":
        main_base(*sys.argv[2:])
    else:
        main(*sys.argv[1:])
