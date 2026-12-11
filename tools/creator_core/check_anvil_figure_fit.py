#!/usr/bin/env python3
"""Compare torso sections against local, manually registered Pins panels."""
import argparse
import json
import os
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

from check_anvil_custom_head import JAW, ROUNDED_FIGURE as OUT, analyze, args, call, need, save, sha

PINS = Path("/storage/emulated/0/Pictures/100PINT/Pins")
NEUTRAL = ("2ea5c6419152a6328ce3229364b4f951.jpg",
           "20ffa51e96438203fea0c48bef8f85731138a0d935add101ec580f39ba57a388")
STYLE = ("0dec3b92883282f8416e4b41d71a6c3a.jpg",
         "745d18e1802715add9cb895972a6266b5f60cb1ca065697cb2170d25de4b4b9f")


def torso_sections(body, ys):
    v = np.asarray(body["points"], dtype=float)
    f = np.asarray(body["triangles"], dtype=int)[:, :3]
    edges = np.unique(np.sort(np.concatenate([f[:, [0,1]], f[:, [1,2]], f[:, [2,0]]]), axis=-1), axis=0)
    a, b = v[edges[:, 0]], v[edges[:, 1]]
    slices = []
    for y in ys:
        i = (a[:, 1] < y) != (b[:, 1] < y)
        p, q = a[i], b[i]
        points = p + (q-p)*((y-p[:, 1])/(q[:, 1]-p[:, 1]))[:, None]
        points = points[np.abs(points[:, 0]) < .24]
        assert len(points) > 4
        slices.append([np.ptp(points[:, 0]), np.max(points[:, 2]), -np.min(points[:, 2])])
    return np.array(slices)


def pixel_edge(image, row, x0, x1, side):
    # Robust to JPEG ringing; abort when the edge is touching the crop or
    # appearance-dependent. Arms and hair exclusions are defined by the ROIs.
    edges = []
    for y in (round(row)-1, round(row), round(row)+1):
        for level in (80, 90, 100):
            hit = np.flatnonzero(image[y, x0:x1].max(axis=1)>level)
            assert len(hit)>5 and hit[0]>1 and hit[-1]<x1-x0-2
            edges.append(int(hit[side])+x0)
    assert max(edges)-min(edges)<8, (row, edges)
    return float(np.median(edges))


def inputs(g):
    from PIL import Image
    src, style = (PINS/key[0] for key in (NEUTRAL,STYLE))
    assert sha(src)==NEUTRAL[1] and sha(style)==STYLE[1]
    neutral = np.asarray(Image.open(src).convert("RGB"))
    dressed = np.asarray(Image.open(style).transpose(Image.Transpose.ROTATE_90).convert("RGB"))
    marker = g["anatomyMarkers"]
    shoulder_y, knee_y = (marker[k][1] for k in ("l-shoulder","l-knee"))
    # Shoulder and knee are manually picked image-plane anchors, not a
    # solved camera. Pin A has lower arms/hair and Pin B has heels.
    anchors = {"neutral": (102.,337.), "stylized": (163.,463.)}
    y = np.array([1.092, .996, .970, .946, .922, .898, .874, .850, .826, .802, .778, .754, .730, .706])
    result = {}
    for tag,img,xlim in (("neutral",neutral,(310,408)),("stylized",dressed,(960,1100))):
        top,bottom = anchors[tag]
        scale = (shoulder_y-knee_y)/(bottom-top)
        image_rows = top + (shoulder_y-y)/scale
        px = np.array([pixel_edge(img,q,*xlim,-1) for q in image_rows])
        result[tag] = dict(anchor_rows_px=[top,bottom], metre_per_pixel=scale,
                           sample_rows_px=image_rows.tolist(), rear_relative_m=((px-px[0])*scale).tolist())
    # Front/back check deliberately limited to rows where neither arm
    # occludes the torso and the hair does not touch the outer boundary.
    # Below the joining section, width would conflate thigh shape and leg spread.
    torso_rows = (164,194,218,230)
    widths = {view: [pixel_edge(neutral,r,*limits,-1)-pixel_edge(neutral,r,*limits,0) for r in torso_rows]
              for view,limits in (("front",(85,188)),("back",(535,642)))}
    sc = result["neutral"]["metre_per_pixel"]
    ys = [shoulder_y-(r-anchors["neutral"][0])*sc for r in torso_rows]
    chest_rows = [122,128,134,140,146,152,158,164]
    cp = [pixel_edge(neutral,r,310,408,0) for r in chest_rows]
    cy = [shoulder_y-(r-anchors["neutral"][0])*sc for r in chest_rows]
    return dict(side_rows_m=y.tolist(), side=result, frontal_rows_m=ys, neutral_width_px=widths,
                neutral_width_rows_px=list(torso_rows), neutral_chest_rows_m=cy,
                neutral_chest_projection_m=[(cp[-1]-p)*sc for p in cp],
                references={"neutral": NEUTRAL, "stylized": STYLE},
                limitations=["two manually placed height anchors; silhouette measurements, not 3D reconstruction",
                             "neutral clothing and stylized arm overlap; rear reference is a bracket, not exact target",
                             "front/back compare the silhouette widths only; no head/foot/camera likeness claim"])


def measure(profile, body):
    y = profile["side_rows_m"]
    side = torso_sections(body,y)[:,2]
    rear = side-side[0]
    refs = [np.array(x["rear_relative_m"]) for x in profile["side"].values()]
    # Report agreement to each source separately; closeness to a photo is
    # evidence, not a reason to force this character to have its body.
    error = [float(np.mean(np.abs(rear[2:]-r[2:]))*1000) for r in refs]
    curv = np.diff(rear[1:],n=2)
    widths = torso_sections(body,profile["frontal_rows_m"])[:,0]
    chest = torso_sections(body,profile["neutral_chest_rows_m"])[:,1]
    return dict(rear_relative_m=rear.tolist(), rear_mae_mm=dict(zip(profile["side"],error)),
                peak_rear_mm=float(1000*rear.max()), peak_y_m=y[int(rear.argmax())],
                max_24mm_rear_slope_step_mm=float(np.max(np.abs(curv))*1000),
                neutral_front_back_width_delta_mm={k: (1000*(widths-np.array(v)*profile["side"]["neutral"]["metre_per_pixel"])).tolist()
                    for k,v in profile["neutral_width_px"].items()},
                chest_projection_mm=(1000*(chest-chest[-1])).tolist())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("baseline","cook"))
    stage = p.parse_args().stage
    recipe = JAW/"hero.anvil.character.json"
    before = json.loads((JAW/"native_refined.json").read_text())
    assert before["source_sha256"] == sha(recipe)
    g = before["geometry"]
    profile = inputs(g)
    baseline = measure(profile,g["objects"][0])
    if stage=="baseline":
        save(JAW/"figure_profile_baseline.json",dict(source_sha256=sha(recipe), registration=profile, measure=baseline))
        print(json.dumps(baseline))
        return
    model = json.loads(recipe.read_text())
    recipe_anatomy = dict(arms_out=model["armsOut"], head_scale=model["headScale"], head_depth=model["headDepth"],
                          figure=dict(model["figure"],glute_roundness=.90))
    bad = dict(recipe_anatomy,figure=dict(recipe_anatomy["figure"],glute_roundness=-.1))
    reject = call("anvil.character.shape", anatomy=bad, **args(model))
    assert reject["errors"]==["ANVIL_CHARACTER_FIGURE_RANGE"],reject
    new = need(call("anvil.character.shape", anatomy=recipe_anatomy, **args(model)))["character"]
    geometry = need(call("anvil.character.inspect", character=new, dry_run=False))["geometry"]
    uncut_recipe = need(call("anvil.character.shape", head=None, **args(new)))["character"]
    uncut = need(call("anvil.character.inspect", character=uncut_recipe, dry_run=False))["geometry"]
    body, checks = analyze(uncut,geometry,new)
    old = g["objects"][0]
    assert (body["sourceVertices"],body["triangles"])==(old["sourceVertices"],old["triangles"])
    assert geometry["headWeld"] == g["headWeld"]
    old_xyz, new_xyz = (np.asarray(x["points"]) for x in (old,body))
    assert np.max(np.abs(new_xyz[old_xyz[:,1]>1.045]-old_xyz[old_xyz[:,1]>1.045]))<1e-10
    after = measure(profile,body)
    assert after["max_24mm_rear_slope_step_mm"] < .92*baseline["max_24mm_rear_slope_step_mm"], (baseline,after)
    assert all(after["rear_mae_mm"][k] < baseline["rear_mae_mm"][k] for k in baseline["rear_mae_mm"]), (baseline,after)
    assert after["peak_rear_mm"]>100., after
    OUT.mkdir(exist_ok=False)
    new_recipe = OUT/"hero.anvil.character.json"
    save(new_recipe,new)
    save(OUT/"native_refined.json",dict(source_sha256=sha(new_recipe),geometry=dict(geometry,objects=[body]),checks=checks))
    save(OUT/"figure_profile_ab.json",dict(source_and_test_sha256=[sha(recipe),sha(new_recipe)],registration=profile,
        source=baseline,test=after,target="rounded pelvis-thigh silhouette; no face/camera acceptance"))
    print(json.dumps(dict(before=baseline,after=after)))


if __name__=="__main__":
    main()
