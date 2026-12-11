#!/usr/bin/env python3
"""Compare real C++ coupe landmarks against manually marked points on the Pins side view."""
import hashlib
import json
import math
from pathlib import Path

from check_anvil_architecture import call, need, save
from check_anvil_pins_coupe import OUT


def main():
    doc = json.loads((OUT/"coupe.anvil.scene.json").read_bytes())
    source = Path("/storage/emulated/0/Pictures/100PINT/Pins/756a1c672f75ea2adbab3685258f15da.jpg")
    bound=json.loads((OUT/"reference_entities.json").read_bytes())
    def mark(name, selector, xy):
        return dict(id=name,entity=bound[name],
                    selector=selector,pixel=xy)
    # Original 564×904 contact sheet, middle row only; manual point pick, not
    # automatic contour/mesh recovery. Matching anchors do not themselves score.
    marks = [mark("front_wheel","center",[162,466]),
             mark("rear_wheel","center",[444,458]),
             mark("roof","image_top",[331,365]),
             mark("mirror","center",[252,401]),
             mark("splitter_tip","image_left",[43,488]),
             mark("rear_bumper","image_right",[517,461]),
             mark("wing_tip","y_max",[540,355])]
    camera=dict(yaw=90,elevation=math.degrees(.052),distance=6.4,target=[0,.63,.03],
                fov_y=40,width=1280,height=720)
    payload=dict(document=doc,camera=camera,anchors=["front_wheel","rear_wheel"],dry_run=False)
    rr=need(call("anvil.compare_view",landmarks=marks,**payload))["comparison"]
    assert rr["revision"]==doc["revision"] and rr["status"]=="ANNOTATED_LANDMARKS_ONLY"
    rows=rr["landmarks"]
    assert all(max(map(abs,r["modelMinusImage"]))<1.e-9 for r in rows[:2])
    zero=need(call("anvil.compare_view",landmarks=[
        dict(m,pixel=r["modelPixel"]) for m,r in zip(marks,rows)],**payload))["comparison"]
    assert all(max(map(abs,r["modelMinusImage"]))<1.e-9 for r in zero["landmarks"])
    assert any(max(map(abs,r["modelMinusImage"]))>.03 for r in rows[2:])
    rr.update(source=source.name,reference_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        view="side",source_kind="ORIGINAL",annotation_confidence="MANUAL_APPROXIMATE",
        unknowns=["original perspective calibration","occluded detail","full contour similarity"])
    save(OUT/"reference_side.json",rr)
    print(json.dumps(dict(status=rr["status"], part_deltas={
        r["id"]:[round(x,3) for x in r["modelMinusImage"]] for r in rows[2:]})))


if __name__=="__main__":
    main()
