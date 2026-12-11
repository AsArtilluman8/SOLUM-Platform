"""Independent exported-pose seam/support audit and bounded review camera.

Does not infer naturalness from tiny endpoint errors. Mesh crossings and device
video remain independent gates; existing accepted opening is a separate input.
"""
import argparse
import contextlib
import io
import json
from pathlib import Path
import numpy as np
import queen_motion_pilot as m
from queen_motion_skeleton_video import glb_tracks
from queen_motion_body_repair import read_pose,audit
from queen_motion_refine import load_skin_surface


def shot_times(start,end,cut=False):
    last=end-.001 if cut else end
    values=[start+i/10 for i in range(int(np.ceil((end-start)*10))) if start+i/10<last-1e-6]
    values.append(last)
    values=np.asarray(values,dtype=np.float32)
    if np.any(np.diff(values)<=0):raise ValueError('CAMERA_FLOAT32_TIME_ORDER')
    return values.astype(float)


def run(folder,opening,camera_only=False):
    receipt=json.loads((folder/'continuation_receipt.json').read_text())
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig']
    names={b['name']:i for i,b in enumerate(rig['bones'])}
    times=np.arange(receipt['samples'])/60
    ts,qs=read_pose(rig,glb_tracks(folder/'queen_repaired.glb'),times)
    count=receipt['opening_samples_preserved'];ot,oq=read_pose(rig,glb_tracks(opening),times[:count])
    w=np.array([m.fk(rig,t,q)[0] for t,q in zip(ts,qs)])
    actual={}
    for s in ('l','r'):
        target=np.array([f[s]['target'] for f in receipt['support_targets']])
        error=np.linalg.norm(w[count:,names['foot_'+s],:3,3]-target,axis=1)
        actual[s]={'max_endpoint_error_m':float(error.max()),'peak_time':float(times[count+np.argmax(error)])}
    placement=np.array(json.loads((m.SOURCE/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F')
    if camera_only and json.loads((folder/'continuation_audit.json').read_text())['candidate_sha256']!=m.digest(folder/'queen_repaired.glb'):
        raise ValueError('CAMERA_ONLY_AUDIT_IDENTITY_MISMATCH')
    numerical=(json.loads((folder/'continuation_audit.json').read_text())['numerical'] if camera_only else
               audit(rig,ts[count-1:],qs[count-1:],times[count-1:],load_skin_surface(m.SOURCE/'queen_trial.glb',rig),placement))
    result={'authority':'EXPORTED_GLB_FK_AND_SKIN_NOT_VISUAL_ACCEPTANCE',
        'candidate_sha256':m.digest(folder/'queen_repaired.glb'),
        'opening_translation_max_error':float(np.max(np.abs(ts[:count]-ot))),
        'opening_quaternion_max_error_sign_invariant':float(np.max(np.minimum(np.linalg.norm(qs[:count]-oq,axis=2),np.linalg.norm(qs[:count]+oq,axis=2)))),
        'endpoints':actual,'numerical':numerical}
    (folder/'continuation_audit.json').write_text(json.dumps(result,indent=2))
    # All paths target actual pelvis world XZ; floor-relative Y is authored.
    def pose(at,shot):
        i=min(len(times)-1,max(0,round(at*60)));hip=w[i,names['pelvis'],:3,3]
        x,z=float(hip[0]),float(hip[2])
        eye,look,fov= {'BODY':((x,1.15,z-4.3),(x,.95,z),32),
                       'FEET':((x,.52,z-2.05),(x,.30,z),36),
                       'REAR':((x,1.24,z+3.4),(x,1.,z-.1),35)}[shot]
        return [float(at),*eye,*look,0,1,0,fov]
    first,second=receipt.get('camera_cuts',[3.65,4.45])
    if not 0<first<second<times[-1]:raise ValueError('CAMERA_SHOT_INTERVAL')
    cuts=[(0.,'BODY'),(first,'FEET'),(second,'REAR')]
    keys=[]
    for j,(start,shot) in enumerate(cuts):
        end=cuts[j+1][0] if j+1<len(cuts) else times[-1]
        for at in shot_times(start,end,j+1<len(cuts)):keys.append(pose(at,shot))
    if np.any(np.diff(np.array(keys,dtype=np.float32)[:,0])<=0):raise ValueError('CAMERA_FLOAT32_TIME_ORDER')
    camera={'schema':'solum.vfx-presentation-poses/v1','keys':keys,
        'authority':'AUTHORED_REFERENCE_SHOT_ORDER_NOT_MEASURED_CAMERA',
        'shot_cuts':cuts}
    (folder/'camera_review.json').write_text(json.dumps(camera,indent=2))
    camera['keys']=[pose(float(at),'BODY') for at in shot_times(0,times[-1])]
    camera['shot_cuts']=[(0.,'BODY')]
    (folder/'camera_body.json').write_text(json.dumps(camera,indent=2))
    print(json.dumps({'opening_preserved':result['opening_translation_max_error']<1e-6 and result['opening_quaternion_max_error_sign_invariant']<1e-6,
        'endpoints':actual,'floor':numerical['floor_min_m'],'profile':numerical['anatomical_profile_violation_counts'],
        'peaks':numerical['max_rotation_peaks'][:4]},indent=2))


def mesh_batch(folder):
    from queen_motion_mesh_collision import inspect
    receipt=folder/'motion_recipe.json'
    if not receipt.exists():receipt=folder/'continuation_receipt.json'
    total=float(json.loads(receipt.read_text())['duration']);rows=[];start=0
    while start<total-1e-6:
        duration=min(2.5,total-start);name='mesh_window_%02d.json'%len(rows)
        print('MESH_WINDOW_START='+str(start),flush=True)
        with contextlib.redirect_stdout(io.StringIO()):inspect(folder/'queen_repaired.glb',folder/name,60,start,duration)
        result=json.loads((folder/name).read_text());rows.append({'start':start,'duration':duration,'file':name,
            'samples':result['sample_count'],'intersecting_frame_counts':result['intersecting_frame_counts']})
        print('MESH_WINDOW_RESULT='+json.dumps(rows[-1]),flush=True);start+=duration
    result={'authority':'ALL_EXPORTED_CLIP_60HZ_IN_BOUNDED_WINDOWS_WITH_BOUNDARY_OVERLAP',
        'candidate_sha256':m.digest(folder/'queen_repaired.glb'),'windows':rows}
    (folder/'mesh_aggregate.json').write_text(json.dumps(result,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('opening',type=Path)
    p.add_argument('--camera-only',action='store_true')
    p.add_argument('--mesh-only',action='store_true')
    a=p.parse_args();mesh_batch(a.folder) if a.mesh_only else run(a.folder,a.opening,a.camera_only)
