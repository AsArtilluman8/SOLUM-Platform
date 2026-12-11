"""Blender-only, bounded PMX/VMD -> evaluated world-bone source for Queen.

Compute/bake only: no Blender render, no model substitution, no saved prefs.
Blender's IK is explicitly NOT asserted identical to MMD's native solver.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time


def main():
    p=argparse.ArgumentParser()
    p.add_argument('addon',type=Path);p.add_argument('pmx',type=Path)
    p.add_argument('vmd',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--start',type=float,default=30.)
    p.add_argument('--seconds',type=float,default=3.)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    if not 0<=a.start<=190 or not 0<a.seconds<=6:raise ValueError('BOUNDED_SOURCE_WINDOW')
    if a.output.exists() or a.output.with_suffix('.json').exists():raise FileExistsError(a.output)
    import bpy
    import addon_utils
    import numpy as np
    from mathutils import Matrix
    began=time.monotonic()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sys.path.insert(0,str(a.addon.resolve().parent))
    # OpenCC opens resource dictionaries by filesystem path (not zipimport).
    # Its bundled wheel is unpacked into this isolated donor directory.
    sys.path.insert(0,str(a.addon.resolve().parent/'dependencies'))
    addon_utils.enable('mmd_tools',default_set=False,persistent=False)
    if not hasattr(bpy.types.PoseBone,'mmd_bone'):raise RuntimeError('MMD_REGISTRATION_FAILED')
    result=bpy.ops.mmd_tools.import_model(filepath=str(a.pmx.resolve()),types={'ARMATURE'},
        scale=.08,rename_bones=False,fix_bone_order=True,save_log=False)
    if result!={'FINISHED'}:raise RuntimeError('PMX_IMPORT_FAILED')
    arms=[o for o in bpy.context.scene.objects if o.type=='ARMATURE']
    if len(arms)!=1:raise ValueError('PMX_ARMATURE_NOT_UNIQUE')
    arm=arms[0];bones=list(arm.data.bones);index={b.name:i for i,b in enumerate(bones)}
    # Blender Z-up -> glTF/SOLUM Y-up. The bone-local basis is kept intact;
    # bind-relative retarget handles source local-axis differences.
    conversion=Matrix(((1,0,0,0),(0,0,1,0),(0,-1,0,0),(0,0,0,1)))
    rest=np.array([conversion@arm.matrix_world@b.matrix_local for b in bones],dtype=float)
    aliases={'pelvis':'下半身','spine_01':'上半身','spine_03':'上半身2','neck_01':'首','head':'頭'}
    for side,jp in [('l','左'),('r','右')]:
        for target,source in [('clavicle','肩'),('upperarm','腕'),('lowerarm','ひじ'),('hand','手首'),
                              ('thigh','足'),('calf','ひざ'),('foot','足首'),('ball','つま先')]:
            aliases[target+'_'+side]=jp+source
        for target,source in [('index','人指'),('middle','中指'),('ring','薬指'),('pinky','小指')]:
            for k,number in enumerate('１２３',1):aliases[f'{target}_{k:02d}_{side}']=jp+source+number
        for k,number in enumerate('０１２',1):aliases[f'thumb_{k:02d}_{side}']=jp+'親指'+number
    missing={alias:name for alias,name in aliases.items() if name not in index}
    if missing:raise ValueError('PMX_CANONICAL_BONES_MISSING:'+json.dumps(missing,ensure_ascii=False))
    bpy.ops.object.select_all(action='DESELECT');arm.select_set(True)
    bpy.context.view_layer.objects.active=arm;bpy.context.scene.frame_set(0)
    result=bpy.ops.mmd_tools.import_vmd(filepath=str(a.vmd.resolve()),scale=.08,
        margin=0,bone_mapper='PMX',use_pose_mode=False,use_mirror=False,
        update_scene_settings=True,save_log=False)
    if result!={'FINISHED'}:raise RuntimeError('VMD_IMPORT_FAILED')
    if bpy.context.scene.render.fps!=30:raise ValueError('VMD_FPS_NOT_30')
    if bpy.context.scene.rigidbody_world:raise ValueError('UNREQUESTED_PHYSICS_WORLD')
    samples=int(round(a.seconds*60))+1;times=np.arange(samples,dtype=float)/60
    worlds=[];ik_errors={side:[] for side in ('l','r')}
    for i,at in enumerate(times):
        source_frame=(a.start+at)*30
        bpy.context.scene.frame_set(int(source_frame),subframe=source_frame-int(source_frame))
        deps=bpy.context.evaluated_depsgraph_get();evaluated=arm.evaluated_get(deps)
        world=np.array([conversion@evaluated.matrix_world@evaluated.pose.bones[b.name].matrix for b in bones],dtype=float)
        worlds.append(world)
        for side,jp in [('l','左'),('r','右')]:
            foot=world[index[jp+'足首'],:3,3];goal=world[index[jp+'足ＩＫ'],:3,3]
            ik_errors[side].append(float(np.linalg.norm(foot-goal)))
        if i%60==0:print('MMD_BAKE_SAMPLE',i,samples,flush=True)
    worlds=np.array(worlds)
    if not np.isfinite(worlds).all():raise ValueError('MMD_BAKE_NONFINITE')
    a.output.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(a.output,times=times,rest=rest,world=worlds)
    meta=dict(schema='solum.evaluated-world-motion/v1',clip='WiggleWiggleProbe',
        bones=[dict(name=b.name,parent=index[b.parent.name] if b.parent else None) for b in bones],
        canonical_aliases=aliases,source_start_seconds=a.start,source_fps=30,sample_fps=60,
        samples=samples,duration_seconds=a.seconds,blender=bpy.app.version_string,
        max_foot_ik_goal_error_m={s:max(v) for s,v in ik_errors.items()},
        wall_seconds=time.monotonic()-began,provenance=dict(
            license='GentleWhiteCat custom: editing allowed with credit; original motion reupload prohibited',
            author='GentleWhiteCat',pmx=str(a.pmx.resolve()),vmd=str(a.vmd.resolve()),
            pmx_sha256=hashlib.sha256(a.pmx.read_bytes()).hexdigest(),
            vmd_sha256=hashlib.sha256(a.vmd.read_bytes()).hexdigest(),
            evaluator='MMD Tools v4.5.14, Blender4.3.2; PMX additional transforms+Blender IK+VMD Bezier',
            exclusions=['PMX physics not imported','facial morph clip not applied','author camera not applied'],
            native_MMD_parity='UNPROVEN_BLENDER_IK_SOLVER_DIFFERS'))
    a.output.with_suffix('.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
    print('MMD_BAKE_COMPLETE',json.dumps({k:v for k,v in meta.items() if k not in ('bones','canonical_aliases')},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
