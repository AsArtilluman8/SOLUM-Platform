"""Cold Blender authoring proof: fit an existing complete model, no learned inference.

Blender -b --disable-autoexec --factory-startup -t 2 --python this_file -- workdir
Only the named local VRoid asset and front measurements are input. Retained
original geometry, rig, UVs and morphs stay editable in the Blender source.
"""
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

OUT=Path(sys.argv[sys.argv.index("--")+1]).resolve()
DONOR=OUT.parent/"reference_fit_pin_01/donors/AvatarSample_E.glb"
# Large (left) front on the provided Pins sheet, 720x720. Blinded here to
# the same sheet's small rear/angled figures. The target is not an exact clone.
FRONT={"top":12,"ground":713,"chin":153,"hair_width":126,"hair_hem":191,
       "shirt_hem":438,"colors":{"hair":[.96,.79,.83],"shirt":[.94,.93,.98]}}


def smooth(t):
    t=max(0.,min(1.,t))
    return t*t*(3.-2.*t)


def row(y,h):
    return h*(FRONT["ground"]-y)/(FRONT["ground"]-FRONT["top"])


def bounds(o):
    v=np.array([(o.matrix_world@x.co)[:] for x in o.data.vertices],dtype=np.float64)
    return v.min(0),v.max(0)


def material_rgb(o,mat_search,col):
    for m in o.data.materials:
        if not m or not mat_search(m.name):continue
        shader=next((n for n in m.node_tree.nodes if n.type=="BSDF_PRINCIPLED"),None)
        if shader:
            shader.inputs["Base Color"].default_value=(*col,1.)
            shader.inputs["Roughness"].default_value=.86
            shader.inputs["Metallic"].default_value=0.
            if "Coat Weight" in shader.inputs:shader.inputs["Coat Weight"].default_value=0.


def textures(o,mat_search):
    return {n.image for m in o.data.materials if m and mat_search(m.name) and m.node_tree
            for n in m.node_tree.nodes if n.type=="TEX_IMAGE" and n.image}


def tint_texture(im,target,contrast):
    a=np.empty(len(im.pixels),dtype=np.float32)
    im.pixels.foreach_get(a)
    p=a.reshape(-1,4)
    lum=p[:,:3]@np.array([.25,.56,.19],dtype=np.float32)
    on=p[:,3]>.8
    center=float(np.median(lum[on])) if on.any() else .5
    delta=np.clip((lum-center)*contrast,-.20,.13)
    p[:,:3]=np.clip(np.asarray(target)[None,:]+delta[:,None],0.,1.)
    im.pixels.foreach_set(a)
    im.pack()


def pose_arm(arm,side,name,child_name,target):
    b=arm.pose.bones[f"J_Bip_{side}_{name}"]
    child=arm.pose.bones[f"J_Bip_{side}_{child_name}"]
    h=b.head.copy()
    # glTF import displays extrapolated bone tails; their axes are not
    # necessarily the skin chain between anatomical joints.
    direction=(child.head-h).normalized()
    target=Vector(target).normalized()
    rot=direction.rotation_difference(target).to_matrix().to_4x4()
    b.matrix=Matrix.Translation(h)@rot@Matrix.Translation(-h)@b.matrix
    bpy.context.view_layer.update()
    assert (child.head-b.head).normalized().dot(target)>.97, (side,name)


def glb(filepath):
    # File for viewport readback bakes the evaluated geometry. The .blend
    # separately keeps bones, shape keys and editable UVs. Avoid the glTF
    # importer's rest-pose interpretation for this static comparison.
    e=bpy.context.view_layer
    e.update()
    deps=bpy.context.evaluated_depsgraph_get()
    original=[o for o in bpy.context.scene.objects if o.type=="MESH"]
    for o in e.objects:o.select_set(False)
    snapshot=[]
    for o in original:
        deformed=bpy.data.meshes.new_from_object(o.evaluated_get(deps),
              preserve_all_data_layers=True,depsgraph=deps)
        clone=bpy.data.objects.new(o.name+".snapshot",deformed)
        bpy.context.collection.objects.link(clone)
        clone.matrix_world=o.matrix_world
        clone.select_set(True)
        snapshot.append((clone,deformed))
    bpy.ops.export_scene.gltf(filepath=str(filepath),export_format="GLB",use_selection=True,
        export_animations=False,export_morph=False,export_skins=False)
    for o,mesh in snapshot:
        bpy.data.objects.remove(o,do_unlink=True)
        bpy.data.meshes.remove(mesh)


def main():
    if any((OUT/x).exists() for x in ("baseline.glb","fitted.glb","pink_study.blend")):
        raise SystemExit("REFERENCE_FIT_OUTPUT_EXISTS")
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=str(DONOR))
    # Bone custom display meshes made by the importer are not the asset.
    for o in list(bpy.context.scene.objects):
        if o.type=="MESH" and not any(m.type=="ARMATURE" for m in o.modifiers):
            assert o.name=="Icosphere",o.name
            bpy.data.objects.remove(o,do_unlink=True)
    face,body,hair=(bpy.data.objects[i] for i in ("Face","Body","Hair001"))
    arm=bpy.data.objects["Armature"]
    assert arm.type=="ARMATURE"
    mesh=[face,body,hair]
    old={o.name:bounds(o) for o in mesh}
    top=float(old["Hair001"][1][2])
    foot=float(old["Body"][0][2])
    height=top-foot
    assert 1.30<height<1.55
    garment=set()
    for poly in body.data.polygons:
        mat=body.data.materials[poly.material_index]
        if mat and "Onepice" in mat.name:garment.update(poly.vertices)
    gv=np.array([(body.matrix_world@body.data.vertices[i].co)[:] for i in sorted(garment)])
    hem=float(np.min(gv[:,2]))
    assert .40<hem<.80
    hinges=np.array([hem+.012,hem+.105,hem+.208,hem+.265,hem+.315,hem+.366])
    bands=[]
    for i,z in enumerate(hinges):
        m=(np.abs(gv[:,2]-z)<.029)&(np.abs(gv[:,0])<.28)
        assert np.any(m),(z,hem)
        target=[.137,.139,.135,.135,.145,.142][i]*(height/1.412)
        bands.append(float(np.clip(target/np.percentile(np.abs(gv[m,0]),98),.64,1.31)))
    hem_diff=float(np.clip(row(FRONT["shirt_hem"],height)+foot-hem,-.050,.040))
    all_tex={i for o in mesh for i in textures(o,lambda _:True)}
    for image in all_tex:
        w,h=image.size
        if max(w,h)>512:
            k=512/max(w,h);image.scale(max(1,int(w*k)),max(1,int(h*k)))
    # Lock the starting pose so the A/B is a shape and look comparison,
    # not a hidden comparison of T-pose against a relaxed pose.
    e=bpy.context.view_layer
    for side in ("L","R"):
        p=arm.pose.bones[f"J_Bip_{side}_UpperArm"]
        sign=1 if p.head.x>0 else -1
        pose_arm(arm,side,"UpperArm","LowerArm",(sign*.465,-.031,-.885))
        pose_arm(arm,side,"LowerArm","Hand",(sign*.290,-.095,-.953))
        wrist=arm.pose.bones[f"J_Bip_{side}_Hand"].head
        assert abs(wrist.x)>.177,(side,list(wrist))
    e.update()
    glb(OUT/"baseline.glb")
    width=float(old["Hair001"][1][0]-old["Hair001"][0][0])
    target_width=height*FRONT["hair_width"]/(FRONT["ground"]-FRONT["top"])
    head_y=float(old["Face"][0][2])
    chin_change=float(np.clip(foot+row(FRONT["chin"],height)-head_y,-.049,.032))
    hair_hem_diff=float(np.clip(foot+row(FRONT["hair_hem"],height)-old["Hair001"][0][2],-.109,.025))
    # The same bounded vertical deformation on skull, face and upper neck
    # keeps their registrations; the original vertex topology is untouched.
    for o in mesh:
        if not o.data.shape_keys:o.shape_key_add(name="Basis",from_mix=False)
        basis=o.data.shape_keys.reference_key
        k=o.shape_key_add(name="Pins • fitted silhouette",from_mix=False)
        inv=o.matrix_world.inverted()
        for i,p in enumerate(basis.data):
            x,y,z=o.matrix_world@p.co
            join=smooth((z-.97)/max(head_y-.97,.02))*(1.-smooth((z-head_y)/(top-head_y)))
            zz=z+chin_change*join
            if o==hair:
                x*=target_width/width
                # More length at free tips, none near the upper root.
                zz+=hair_hem_diff*.74*(1.-smooth((z-old["Hair001"][0][2])/.235))
            if o==body and i in garment and z<hem+.415:
                blend=1.-smooth((z-(hem+.300))/.115)
                x*=1.+(np.interp(z,hinges,bands)-1.)*blend
                zz+=hem_diff*(1.-smooth((z-hem)/.28))
            k.data[i].co=inv@Vector((x,y,zz))
        k.value=1.
    # Keep the donor paint detail, but match the reference palette.
    for im in textures(hair,lambda n:"HAIR" in n):
        tint_texture(im,FRONT["colors"]["hair"],.52)
    for im in textures(body,lambda n:"Onepice" in n):
        tint_texture(im,FRONT["colors"]["shirt"],.075)
    for im in textures(body,lambda n:"Shoes" in n):
        tint_texture(im,(.84,.79,.85),.45)
    for im in textures(face,lambda n:"EyeIris" in n):
        tint_texture(im,(.40,.32,.41),.66)
    material_rgb(hair,lambda n:"HAIR" in n,(1.,1.,1.))
    material_rgb(body,lambda n:"CLOTH" in n,(1.,1.,1.))
    # Tilt the original eye shape very slightly rather than replacing it.
    matches=[k for k in face.data.shape_keys.key_blocks if k.name.lower().endswith("eye_close")]
    if len(matches)==1:matches[0].value=.17
    e.update()
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"pink_study.blend"),compress=True)
    glb(OUT/"fitted.glb")
    with (OUT/"fit_inputs.json").open("x",encoding="utf-8") as f:
        json.dump({"target_file":"93996d662c0055d73227c0226d570abe.jpg",
                   "training_view":"front only, manually picked visible measurements",
                   "controls":FRONT,"hair_width_m":{"source":width,"target":target_width},
                   "chin_shift_m":chin_change,"hair_hem_request_m":hair_hem_diff,
                   "garment_altered_vertex_domain":len(garment),"garment_width_scales":bands,
                   "garment_hem_shift_m":hem_diff,
                   "topology_vertices":{o.name:len(o.data.vertices) for o in mesh},
                   "pose":"same arm placement for A/B; no motion proof",
                   "source":"VRoid Project, Vivi (AvatarSample_E); original UV, rig and mesh",
                   "scope":"offline Blender authoring proof; not a Solum runtime import/editor feature"},
                  f,ensure_ascii=False,indent=2)


main()
