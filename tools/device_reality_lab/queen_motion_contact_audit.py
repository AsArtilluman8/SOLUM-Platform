"""Whole-clip support diagnostics on exported poses, not inferred from video FPS."""
import argparse
import json
from pathlib import Path
import numpy as np
import queen_motion_pilot as m
from queen_motion_body_repair import read_pose
from queen_motion_skeleton_video import glb_tracks
from queen_motion_refine import load_skin_surface,skin_region,skin_floor_clearance


def inspect(folder):
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig'];names={b['name']:i for i,b in enumerate(rig['bones'])}
    receipt=json.loads((folder/'repair_receipt.json').read_text());times=np.arange(149)/60
    t,q=read_pose(rig,glb_tracks(folder/'queen_repaired.glb'),times)
    surface=load_skin_surface(m.SOURCE/'queen_trial.glb',rig)
    placement=np.array(json.loads((m.SOURCE/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F')
    feet={s:skin_region(surface,[names['foot_'+s],names['ball_'+s]]) for s in ('l','r')}
    centers={s:[] for s in feet};floor={s:[] for s in feet}
    support_errors=[];support_by_frame={}
    for frame,(ti,qi) in enumerate(zip(t,q)):
        w,_=m.fk(rig,ti,qi)
        if receipt.get('support_bindings'):
            for binding in receipt['support_bindings'][frame]:
                foot=w[names['foot_'+binding['side']]]
                actual=foot[:3,:3]@binding['local_point']+foot[:3,3]
                support_errors.append(float(np.linalg.norm(actual-binding['world_target'])))
                support_by_frame[(frame,binding['side'])]=support_errors[-1]
        for s in feet:
            centers[s].append(w[names['foot_'+s],:3,3])
            floor[s].append(skin_floor_clearance(feet[s],w,placement))
    rows=[]
    for interval in receipt['contact_hypotheses']:
        s=interval['side']
        selected=np.where((times>=interval['start']+4/60-1e-7)&(times<=interval['end']-4/60+1e-7))[0]
        if len(selected)<2:continue
        p=np.array(centers[s])[selected];clearance=np.array(floor[s])[selected]
        drift=float(np.linalg.norm(p-p[0],axis=1).max())
        hover=float(clearance.max());penetration=float(clearance.min())
        row=dict(side=s,start=interval['start'],end=interval['end'],core_samples=len(selected),
            ankle_drift_m=drift,sole_clearance_min_m=penetration,sole_clearance_max_m=hover,
            criterion_pass=drift<=.01 and hover<=.015 and penetration>=-.001)
        if receipt.get('support_bindings'):
            errors=[support_by_frame[(int(i),s)] for i in selected if (int(i),s) in support_by_frame]
            row['support_point_error_max_m']=max(errors,default=None)
            row['ankle_drift_is_sliding_metric']=False
            row['criterion_pass']=len(errors)==len(selected) and max(errors)<=.01 and hover<=.015 and penetration>=-.001
        rows.append(row)
    result=dict(source_sha256=m.digest(folder/'queen_repaired.glb'),sample_hz=60,samples=149,
        intervals=rows,authority='EXPORTED_GLB_WORLD_FK_AND_ACTUAL_SKIN_SOLE; INTERVALS_HEURISTIC',
        all_hypothesized_supports_meet_criteria=bool(rows) and all(r['criterion_pass'] for r in rows),
        limitation='Ankle locking with neutral sole, not complete heel/toe roll; interval correctness not source-certified')
    if receipt.get('support_bindings'):
        result['all_hypothesized_supports_meet_criteria']=bool(support_errors) and max(support_errors)<=.01 and bool(rows) and all(
            r['criterion_pass'] for r in rows)
        result['heel_toe_support_point_error_max_m']=max(support_errors,default=None)
        result['authority']='EXPORTED_GLB_FOOT_ATTACHMENT_CONTACT_POINTS_AND_SKIN_FLOOR; AUTHORED_PLAN'
        result['limitation']='Ankle moves during foot roll: ankle drift is NOT sliding. Heel/toe attachments, not a full physics contact manifold.'
    (folder/'contact_audit.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);a=p.parse_args();inspect(a.folder)
