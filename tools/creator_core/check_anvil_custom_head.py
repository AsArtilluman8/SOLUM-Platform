#!/usr/bin/env python3
"""Check the editable Anvil head replacement before lookdev."""
import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np

from check_anvil_architecture import ROOT, call, need, pack, save


BASE = ROOT / "_work/anvil_3d_20261121"
SOURCE = BASE / "portrait_brunette_body_look_16_inputs"
OUT = BASE / "portrait_brunette_custom_head_18"
FIGURE = BASE / "portrait_brunette_custom_head_19"
JAW = BASE / "portrait_brunette_custom_head_20"
ROUNDED_FIGURE = BASE / "portrait_brunette_custom_head_21"
CUT_ID = 100000
HEAD_ID = 200000


def recipe():
    # Pins is a front portrait, not evidence of side/back shape. This table
    # authors the side/back volumes explicitly; it contains no MakeHuman head data.
    rel = [
        [0., .51, .030, .154, .016],   # bridge / root
        [0., .405, .024, .093, .029],  # tip
        [0., .357, .029, .067, -.009], # under-nose transition
        [0., .305, .037, .045, .009],  # upper lip support
        [0., .269, .033, .040, .012],  # lower lip support
        [0., .287, .034, .020, -.007],
        [0., .181, .032, .074, .009],  # chin
    ]
    for side in (-1., 1.):
        rel += [
            [side*.043, .515, .040, .102, -.017],  # orbital basin
            [side*.041, .570, .035, .044, .007],   # supraorbital ridge
            [side*.043, .474, .038, .042, .006],   # lower lid rim
            [side*.058, .413, .045, .094, .011],   # cheek volume
            [side*.017, .389, .014, .042, .007],   # ala
            [side*.014, .373, .008, .026, -.007],
            [side*.031, .286, .012, .025, -.006],  # mouth corner
        ]
    return dict(neck_offset_m=.0092, height_m=.2732119296613482, ear_scale=.78,
                stations=[
                    [.032, .050, .050, -.049],
                    [.085, .051, .066, -.056],
                    [.140, .059, .090, -.066],
                    [.220, .071, .111, -.079],
                    [.310, .080, .118, -.090],
                    [.402, .090, .118, -.106],
                    [.502, .096, .116, -.116],
                    [.600, .098, .115, -.120],
                    [.700, .098, .108, -.116],
                    [.800, .092, .097, -.108],
                    [.888, .079, .079, -.091],
                    [.952, .054, .051, -.061],
                    [.980, .031, .028, -.034],
                ], front_reliefs=rel)


def args(model):
    return dict(character=model, expected_revision=model["revision"],
                torso_width=model["torsoWidth"], height_scale=model["heightScale"], dry_run=False)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    original = json.loads((SOURCE / "hero.anvil.character.json").read_text())
    spec = recipe()
    broken = deepcopy(spec)
    broken["stations"][2][0] = broken["stations"][1][0]
    invalid = call("anvil.character.shape", head=broken, **args(original))
    assert invalid["errors"] == ["ANVIL_HEAD_STATION_ORDER"], invalid
    root = need(call("anvil.character.shape", head=spec, **args(original)))["character"]
    assert root["version"] == 4 and root["revision"] == original["revision"]+1 and root["head"] == spec
    stale = call("anvil.character.shape", head=None, **dict(args(root), expected_revision=original["revision"]))
    assert stale["errors"] == ["SCENE_REVISION_STALE"], stale
    same = need(call("anvil.character.shape", head=spec, **args(root)))["character"]
    assert same == root
    revert = need(call("anvil.character.shape", head=None, **args(root)))["character"]
    assert dict(revert, revision=original["revision"]) == original
    OUT.mkdir(exist_ok=False)
    save(OUT / "hero.anvil.character.json", root)
    print("PASS: revisioned custom head, no-op, stale, invalid, revert", flush=True)


def analyze(original, geometry, model):
    body = next(o for o in geometry["objects"] if o["id"] == "body")
    assert [o["id"] for o in geometry["objects"]] == ["body", "garment"]
    witnesses = geometry["headWeld"]
    v = np.asarray(body["points"])
    f = np.asarray(body["triangles"])[:, :3]
    y = witnesses["origin"][1]
    sid = body["sourceVertices"]
    assert len(sid) == len(set(sid)) == len(v)
    before = next(o for o in original["objects"] if o["id"] == "body")
    base = dict(zip(before["sourceVertices"], before["points"], strict=True))
    keep = dict((s, xyz) for s, xyz in zip(sid, body["points"], strict=True) if s < CUT_ID)
    assert keep == {i: p for i, p in base.items() if p[1] < y}
    assert not any(geometry["anatomyMarkers"].get(k) for k in ("l-eye", "r-eye", "mouth", "jaw"))
    old_garment = next(o for o in original["objects"] if o["id"] == "garment")
    assert geometry["objects"][1] == old_garment
    pristine_faces = {tuple(before["sourceVertices"][i] for i in poly[:3]) for poly in before["triangles"]
                      if all(before["points"][i][1] < y for i in poly[:3])}
    assert pristine_faces == {tuple(sid[i] for i in t) for t in f if all(sid[i] < CUT_ID for i in t)}
    ring = set(witnesses["seamVertices"])
    assert len(ring) == len(sid)-witnesses["retainedDonorVertices"]-witnesses["authoredHeadVertices"]
    assert all(CUT_ID <= sid[i] < HEAD_ID and v[i][1] == y for i in ring)
    assert all((v[i][1] > y) == (s >= HEAD_ID) for i, s in enumerate(sid))
    assert abs(v[:, 1].max()-1.67) < 1.e-8
    edges = Counter()
    direction = Counter()
    graph = [[] for _ in sid]
    for a, b, c in f.tolist():
        for p, q in ((a,b), (b,c), (c,a)):
            edge = tuple(sorted((p,q)))
            edges[edge] += 1
            direction[edge] += 1 if p < q else -1
            graph[p].append(q)
            graph[q].append(p)
    nopen = sum(n == 1 for n in edges.values())
    nonmanifold = sum(n > 2 for n in edges.values())
    assert nopen == nonmanifold == 0 and not any(direction.values())
    assert len(v) - len(edges) + len(f) == 2
    seen = {0}
    queue = [0]
    for p in queue:
        for q in graph[p]:
            if q not in seen:
                seen.add(q)
                queue.append(q)
    assert len(seen) == len(v)

    normal = np.cross(v[f[:, 1]]-v[f[:, 0]], v[f[:, 2]]-v[f[:, 0]])
    area2 = np.linalg.norm(normal, axis=1)
    assert min(area2) > 1.e-11 and np.isfinite(v).all()
    volume = float(np.einsum("ij,ij->", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]]))/6.)
    assert .035 < volume < .15
    # Face mass can be checked bypassing perspective. Artist acceptance is a
    # separate visual gate; these measurements only verify a 3D plate was not used.
    skull = v[np.asarray(sid) >= HEAD_ID]
    extent = (skull.max(0)-skull.min(0)).tolist()
    assert extent[2] > .165 and extent[0] > .14
    seam_dirs = [np.dot(normal[a]/area2[a], normal[b]/area2[b])
                 for hits in seam_triangles(f, ring).values() for a,b in [hits] ]
    receipt = dict(open_edges=nopen, nonmanifold_edges=nonmanifold, components=1, signed_volume_m3=volume,
                   welded_vertices=len(ring), unchanged_body_vertices=len(keep),
                   unchanged_body_triangles=len(pristine_faces), removed_donor_head_vertices=len(base)-len(keep),
                   head_vertices=witnesses["authoredHeadVertices"], head_extent_m=extent,
                   seam_normal_dot_min=float(min(seam_dirs)), seam_normal_dot_median=float(np.median(seam_dirs)),
                   height_m=float(v[:, 1].max()), model_version=model["version"])
    return body, receipt


def seam_triangles(faces, ring):
    out = {}
    for i, face in enumerate(faces.tolist()):
        for a,b in zip(face, face[1:]+face[:1]):
            if a in ring and b in ring:
                out.setdefault(tuple(sorted((a,b))), []).append(i)
    assert len(out) == len(ring) and all(len(x) == 2 for x in out.values())
    return out


def inspect(refined=False):
    model = json.loads((OUT / "hero.anvil.character.json").read_text())
    g = need(call("anvil.character.inspect", character=model, dry_run=False))["geometry"]
    before = json.loads((SOURCE / "native.json").read_text())
    assert before["source_sha256"] == sha(SOURCE / "hero.anvil.character.json")
    assert g["revision"] == model["revision"]
    body, checks = analyze(before["geometry"], g, model)
    data = dict(g, objects=[body])
    if refined:
        baseline = json.loads((OUT / "native.json").read_text())["checks"]
        assert checks["seam_normal_dot_median"] > baseline["seam_normal_dot_median"] + .06, checks
        checks["baseline_seam_normal_dot_median"] = baseline["seam_normal_dot_median"]
    name = "native_refined.json" if refined else "native.json"
    save(OUT / name, dict(source_sha256=sha(OUT / "hero.anvil.character.json"),
                         geometry=data, checks=checks))
    print(json.dumps(checks), flush=True)


def skin_wrap(body, centre, density=18):
    v = np.asarray(body["points"])
    triangles = np.asarray(body["triangles"])[:, :3]
    theta = np.arctan2(v[:, 0]-centre[0], v[:, 2]-centre[2]) / (2 * math.pi)
    mapped = np.stack((theta, (v[:, 1]-centre[1])*density), axis=1)
    uv = mapped[triangles]
    angular_seam = np.ptp(uv[..., 0], axis=1) > .5
    uv[angular_seam, :, 0] += uv[angular_seam, :, 0] < 0.
    # A texture parameter at an existing geometric seam must be identical
    # on both faces modulo one period. Check actual per-corner UVs.
    expected = mapped[triangles]
    delta = uv-expected
    deviation = float(np.max(np.abs(delta-np.round(delta))))
    assert deviation < 1.e-12
    size = 64
    p = (np.arange(size)+.5)*2*math.pi/size
    noise = np.sin(5*p[:,None]+11*p)*.7+np.cos(19*p[:,None]-7*p)*.8
    skin = np.rint(np.array([199, 165, 148])+noise[...,None]).astype(np.uint8)
    orm = np.broadcast_to(np.array([255, 198, 0], dtype=np.uint8), skin.shape)
    normal = np.broadcast_to(np.array([128, 128, 255], dtype=np.uint8), skin.shape)
    maps = dict(size=size,baseColorSrgb=skin.tobytes().hex(),
                metallicRoughnessLinear=orm.tobytes().hex(),normalLinear=normal.tobytes().hex())
    return uv.reshape((-1,2)).tolist(), maps, deviation


def figure():
    original = json.loads((OUT / "hero.anvil.character.json").read_text())
    prior = json.loads((OUT / "native_refined.json").read_text())
    assert prior["source_sha256"] == sha(OUT / "hero.anvil.character.json")
    spec = dict(arms_out=original["armsOut"], head_scale=original["headScale"], head_depth=original["headDepth"],
                figure=dict(original["figure"], bust=1.49, glute=1.48, waist_fullness=.64))
    invalid = deepcopy(spec)
    invalid["figure"]["waist_fullness"] = 1.01
    rejected = call("anvil.character.shape", anatomy=invalid, **args(original))
    assert rejected["errors"] == ["ANVIL_CHARACTER_FIGURE_RANGE"], rejected
    model = need(call("anvil.character.shape", anatomy=spec, **args(original)))["character"]
    assert model["revision"] == original["revision"]+1 and model["head"] == original["head"]
    assert model["figure"] == spec["figure"]
    assert need(call("anvil.character.shape", anatomy=spec, **args(model)))["character"] == model
    raw = need(call("anvil.character.inspect", character=model, dry_run=False))["geometry"]
    standalone = need(call("anvil.character.shape", head=None, **args(model)))["character"]
    uncut = need(call("anvil.character.inspect", character=standalone, dry_run=False))["geometry"]
    body, checks = analyze(uncut, raw, model)
    old = prior["geometry"]["objects"][0]
    new = dict(zip(body["sourceVertices"], body["points"], strict=True))
    common = [i for i in old["sourceVertices"] if i < CUT_ID]
    p = np.asarray([xyz for i,xyz in zip(old["sourceVertices"], old["points"], strict=True) if i < CUT_ID])
    q = np.asarray([new[i] for i in common])
    motion = q-p
    # The upper chest region touches the clavicle, not the shoulder/upper arm.
    shoulders = (p[:,1] > 1.25) & (np.abs(p[:,0]) > .17)
    below = p[:,1] < .62
    stable = [float(np.max(np.abs(motion[area]))) for area in (shoulders, below)]
    assert max(stable) < 1.e-6, stable
    region = np.abs(p[:,0])<.24
    chest = region & (p[:,1]>1.08) & (p[:,1]<1.33) & (p[:,2]>.055)
    seat = region & (p[:,1]>.74) & (p[:,1]<1.05) & (p[:,2]<-.071)
    waist = region & (p[:,1]>1.00) & (p[:,1]<1.17)
    changes = dict(bust_front_delta_mm=float(np.max(motion[chest,2])*1000),
                   seat_rear_delta_mm=float(-np.min(motion[seat,2])*1000),
                   waist_side_delta_mm=float(np.max(np.abs(motion[waist,0]))*1000))
    assert all(2. < d < 30. for d in changes.values()), changes
    assert checks["seam_normal_dot_min"] > .96, checks
    checks.update(figure_changes_vs_18=changes, shoulders_and_shins_max_delta_m=stable)
    FIGURE.mkdir(exist_ok=False)
    save(FIGURE / "hero.anvil.character.json", model)
    save(FIGURE / "native_refined.json", dict(source_sha256=sha(FIGURE / "hero.anvil.character.json"),
                                               geometry=dict(raw, objects=[body]), checks=checks))
    print(json.dumps(checks), flush=True)


def resculpt():
    from check_anvil_portrait_aperture import cooked
    from check_anvil_portrait_forms import surface_profile
    from check_anvil_quality import portrait_bindings

    original = json.loads((FIGURE / "hero.anvil.character.json").read_text())
    prev = json.loads((FIGURE / "native_refined.json").read_text())
    assert prev["source_sha256"] == sha(FIGURE / "hero.anvil.character.json")
    prior = prev["geometry"]["objects"][0]
    centre = prev["geometry"]["headWeld"]["origin"]
    legacy = BASE / "portrait_brunette_ink_13"
    legacy_model = legacy / "brunette.anvil.scene.json"
    legacy_sha = sha(legacy_model)
    assert legacy_sha == json.loads((legacy / "receipt.json").read_text())["source_sha256"]
    source = cooked(json.loads(legacy_model.read_text()))[1]
    head = source[portrait_bindings()["display"]["head.surface"]]
    old = np.asarray(head["points"])
    y0,y1 = old[:,1].min(),old[:,1].max()
    stages = deepcopy(original["head"])
    target = {}
    for i in range(3, 11):
        row = stages["stations"][i]
        h = .08+.84*(row[0]-.22)/(.888-.22)
        target[i] = surface_profile(head,y0+(y1-y0)*h)/float(np.ptp(old[:,0]))*.102
    def contour_error(spec):
        return sum((spec["stations"][i][1]-w)**2 for i,w in target.items())**.5
    for i,w in target.items():
        row = stages["stations"][i]
        row[1] = .54*row[1]+.46*w
    assert contour_error(stages) < .56*contour_error(original["head"])
    # Keep the neck and scalp anchored; shorten nose projection and use softer
    # orbital and cheek fields instead of the deep recessed goblin-like sockets.
    for i,z in enumerate((.063,.082,.101,.108,.108,.110),1):
        stages["stations"][i][2] = z
    for i,r in enumerate(stages["front_reliefs"]):
        if i in (0,1,2) or (abs(r[0])<.025 and .36<r[1]<.44):
            r[4] *= .51
        if .46<r[1]<.53 and abs(r[0])>.03:
            r[4] *= .54
    spec = dict(arms_out=original["armsOut"], head_scale=original["headScale"], head_depth=original["headDepth"],
                figure=dict(original["figure"], bust=1.5, glute=1.5, volume_spread=.96))
    candidate = need(call("anvil.character.shape", head=stages, anatomy=spec, **args(original)))["character"]
    native = need(call("anvil.character.inspect", character=candidate, dry_run=False))["geometry"]
    plain = need(call("anvil.character.shape", head=None, **args(candidate)))["character"]
    uncut = need(call("anvil.character.inspect", character=plain, dry_run=False))["geometry"]
    body, stats = analyze(uncut, native, candidate)
    assert body["sourceVertices"]==prior["sourceVertices"] and body["triangles"]==prior["triangles"]
    p = np.asarray(prior["points"])
    q = np.asarray(body["points"])
    assert native["headWeld"]["origin"] == centre
    boundary = p[:,1] == centre[1]
    assert np.array_equal(p[boundary],q[boundary])
    d = q-p
    x,y,z = p.T
    chest = (np.abs(x)<.147)&(y>1.10)&(y<1.26)&(z>.069)
    seat = (np.abs(x)<.16)&(y>.82)&(y<1.00)&(z<-.07)
    nose = (np.abs(x)<.03)&(y>centre[1]+.37*stages["height_m"])&(y<centre[1]+.46*stages["height_m"])
    changes = dict(chest_delta_p90_mm=float(np.percentile(d[chest,2],90)*1000),
                   rear_delta_p90_mm=float(np.percentile(-d[seat,2],90)*1000),
                   nose_forward_peak_delta_mm=float((np.max(q[nose,2])-np.max(z[nose]))*1000),
                   seat_points_extended_over_5mm=int((d[seat,2]<-.005).sum()))
    assert changes["chest_delta_p90_mm"]>5. and changes["rear_delta_p90_mm"]>5., changes
    assert changes["nose_forward_peak_delta_mm"] < -9., changes
    JAW.mkdir(exist_ok=False)
    save(JAW / "hero.anvil.character.json", candidate)
    stats.update(changes=changes, original_loop_unchanged=True, legacy_face_sha256=legacy_sha,
                 station_width_l2_mm=[1000.*contour_error(v) for v in (original["head"],stages)])
    save(JAW / "native_refined.json", dict(source_sha256=sha(JAW/"hero.anvil.character.json"),
        geometry=dict(native,objects=[body]),checks=stats))
    print(json.dumps(stats), flush=True)


def preview(folder=OUT):
    evidence = json.loads((folder / "native_refined.json").read_text())
    geometry = evidence["geometry"]
    receipt = dict(source_sha256=evidence["source_sha256"], solids=1, derived={}, checks=evidence["checks"],
                   scope="CUSTOM_SKULL_AND_SEAM_REVIEW_NO_HAIR_OR_LOOKDEV")
    centre = geometry["headWeld"]["origin"]
    uv, maps, deviation = skin_wrap(geometry["objects"][0], centre)
    receipt["seam_uv_periodic_max_error"] = deviation
    receipt["skin_material_count"] = 1
    palette = {"body": (.62, .51, .44, 0., .79)}
    views = [
        ("custom_head_front",0.,[centre[0], 1.51, .052], .62),
        ("custom_head_profile",math.pi/2,[centre[0], 1.51, .052], .62),
        ("custom_head_three_quarter",.70,[centre[0], 1.51, .052], .62),
        ("custom_head_back",math.pi,[centre[0], 1.51, .052], .62),
    ]
    if folder == FIGURE:
        views = [v for v in views if v[0] in ("custom_head_profile","custom_head_three_quarter")]
        views += [("custom_figure_front",0.,[0.,1.02,0.],2.25),
                  ("custom_figure_three_quarter",1.03,[0.,1.02,0.],2.25)]
        receipt["scope"] = "FIGURE_AND_EAR_FORM_REVIEW_NO_HAIR_OR_LOOKDEV"
    elif folder == JAW:
        views = [v for v in views if v[0] in ("custom_head_profile","custom_head_three_quarter")]
        views += [("custom_figure_three_quarter",1.03,[0.,1.02,0.],2.25)]
        receipt["scope"] = "REFERENCE_FACE_CONTOUR_AND_ROUNDED_FIGURE_REVIEW"
    elif folder == ROUNDED_FIGURE:
        views = [("custom_figure_three_quarter",1.03,[0.,1.02,0.],2.25),
                 ("custom_figure_profile",math.pi/2,[0.,1.02,0.],2.25),
                 ("custom_figure_back",math.pi,[0.,1.02,0.],2.25)]
        receipt["scope"] = "GLUTE_TAPER_REVIEW_PROFILE_BACK_AND_MATCHED_THREE_QUARTER"
    for kind,yaw,pivot,distance in views:
        path = folder / (kind+".glb")
        data,n = pack(geometry,yaw,pivot,distance,palette,smooth=True,elevation=.005,
                      preview_maps={"body": ("continuous neck clay skin", maps)}, authored_corner_uv={"body": uv})
        path.write_bytes(data)
        receipt["derived"][kind] = dict(sha256=sha(path), triangles=n, renderables=1,
                                         camera=dict(yaw=yaw,target=pivot,distance=distance,elevation=.005))
    save(folder / "receipt.json", receipt)
    print(f"PASS: packed {len(views)} calibrated review views", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("prepare", "inspect", "refined", "preview", "figure", "figure_preview",
                                       "resculpt", "resculpt_preview", "rounded_preview"))
    stage = cli.parse_args().stage
    {"prepare": prepare, "inspect": inspect, "refined": lambda: inspect(True), "preview": preview,
     "figure": figure, "figure_preview": lambda: preview(FIGURE),
     "resculpt": resculpt, "resculpt_preview": lambda: preview(JAW),
     "rounded_preview": lambda: preview(ROUNDED_FIGURE)}[stage]()
