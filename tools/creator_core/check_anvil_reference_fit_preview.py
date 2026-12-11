"""Wrap local reference-fit GLBs for matched native Filament review."""
import json
import math
from pathlib import Path
import struct
import sys

import numpy as np

from check_anvil_custom_head import sha
from review_anvil_character import glb_chunks


def camera_transform(angle,target,distance):
    source_eye=(53,42,82)
    scale=math.sqrt(sum(v*v for v in source_eye))/distance
    yaw=math.atan2(source_eye[0],source_eye[2])
    tilt=-math.atan2(source_eye[1],math.hypot(source_eye[0],source_eye[2]))
    def rot(p):
        a,b,k=p
        x=math.cos(angle)*a-math.sin(angle)*k
        z=math.sin(angle)*a+math.cos(angle)*k
        y=math.cos(tilt)*b-math.sin(tilt)*z
        z=math.sin(tilt)*b+math.cos(tilt)*z
        return (scale*(math.cos(yaw)*x+math.sin(yaw)*z),scale*y,
                scale*(-math.sin(yaw)*x+math.cos(yaw)*z))
    x,y,z=rot(target)
    return [*rot((1,0,0)),0,*rot((0,1,0)),0,*rot((0,0,1)),0,-1-x,1-y,2-z,1]


def orientation(file):
    doc,bin=glb_chunks(file.read_bytes())
    face=next(x for x in doc["meshes"] if x.get("name","").startswith("Face"))
    sample={}
    for prim in face["primitives"]:
        name=doc["materials"][prim["material"]]["name"]
        if "EyeIris" not in name and "Face_00_SKIN" not in name:continue
        a=doc["accessors"][prim["attributes"]["POSITION"]]
        v=doc["bufferViews"][a["bufferView"]]
        assert (a["componentType"],a["type"])==(5126,"VEC3") and "byteStride" not in v
        p=np.frombuffer(bin,dtype="<f4",count=a["count"]*3,offset=v.get("byteOffset",0)+a.get("byteOffset",0))
        sample["eye" if "EyeIris" in name else "face"]=float(p.reshape(-1,3)[:,2].mean())
    assert abs(sample["eye"]-sample["face"])>.01
    return 0. if sample["eye"]>sample["face"] else math.pi


def wrap(source,dst,angle,target,distance):
    doc,payload=glb_chunks(source.read_bytes())
    scene=doc["scenes"][doc.get("scene",0)]
    doc["nodes"].append(dict(name="Anvil isolated view",matrix=camera_transform(angle,target,distance),
                             children=scene["nodes"]))
    scene["nodes"]=[len(doc["nodes"])-1]
    renderables=sum("mesh" in n for n in doc["nodes"])
    assert renderables==3,renderables
    header=json.dumps(doc,separators=(",",":"),allow_nan=False).encode()
    header+=b" "*(-len(header)%4)
    n=28+len(header)+len(payload)
    assert n<8*2**20, n
    with dst.open("xb") as f:
        f.write(struct.pack("<4sIII4s",b"glTF",2,n,len(header),b"JSON"))
        f.write(header)
        f.write(struct.pack("<I4s",len(payload),b"BIN\0"))
        f.write(payload)
    return dict(sha256=sha(dst),renderables=renderables,raw_model_sha256=sha(source),
                camera=dict(yaw=angle,target=target,distance=distance))


def main():
    folder=Path(sys.argv[1])
    source=folder/"baseline.glb"
    fitted=folder/"fitted.glb"
    yaw=orientation(source)
    print("front yaw",yaw,flush=True)
    items=[("pin_source",source,0.,[0.,.707,0.],2.27),
           ("pin_fit",fitted,0.,[0.,.707,0.],2.27),
           ("pin_fit_three_quarter",fitted,.65,[0.,.707,0.],2.27),
           ("pin_fit_rear",fitted,math.pi,[0.,.707,0.],2.27),
           ("pin_fit_portrait",fitted,.36,[0.,1.260,0.],.65)]
    derived={name:wrap(glb,folder/(name+".glb"),yaw+degrees,target,distance)
             for name,glb,degrees,target,distance in items}
    with (folder/"receipt.json").open("x",encoding="utf-8") as f:
        json.dump(dict(source_sha256=sha(fitted),solids=3,derived=derived,
             scope="LOCAL_REFERENCE_FIT_REVIEW_NOT_SOLID_MESH_EDITOR_INTEGRATION"),f,indent=2)


if __name__=="__main__":
    main()
