"""Reference-led upper limb authoring on an immutable walking clip.

No new mocap inference, leg/root change or exact-depth claim. Default raw mode
stops with the observed interval. Explicit --period mode authors a smooth style
cycle and records the extrapolation; it is NOT captured rear motion. This is an
offline movie tool, not the production animation owner.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import queen_motion_pilot as m
import queen_motion_reference_arms as arms
from queen_motion_body_repair import read_pose, stable_chain, export,closest,calibrated_radii
from queen_motion_skeleton_video import glb_tracks
from queen_motion_refine import body_frame,load_skin_surface
from queen_motion_continuation_audit import shot_times


def reference_clock(times,start,end):
    values=np.asarray(times,dtype=float)+start
    if not np.isfinite(values).all() or np.any(values<start) or np.any(values>end+1e-8):
        raise ValueError('ARM_OBSERVATION_TIME_UNAVAILABLE')
    return values


def check_scope(before,after,allowed):
    mask=np.ones(before.shape[1],dtype=bool);mask[list(allowed)]=False
    if not np.array_equal(before[:,mask],after[:,mask]):
        raise ValueError('ARM_OVERLAY_CHANGED_NON_ARM_ROTATION')


def cycle_basis(times,period):
    if not .6<=period<=2:raise ValueError('REFERENCE_CYCLE_PERIOD_BOUND')
    angle=np.asarray(times)*2*np.pi/period
    return np.column_stack((np.ones_like(angle),np.sin(angle),np.cos(angle),np.sin(2*angle),np.cos(2*angle)))


def fit_cycle(times,values,period):
    design=cycle_basis(np.asarray(times)-times[0],period)
    if len(times)<12 or times[-1]-times[0]<period:raise ValueError('REFERENCE_CYCLE_UNDEROBSERVED')
    coefficients=np.linalg.lstsq(design,values.reshape(len(times),-1),rcond=None)[0]
    residual=float(np.sqrt(np.mean((design@coefficients-values.reshape(len(times),-1))**2)))
    return coefficients,residual


def cycle_sample(coefficients,at,period):
    return (cycle_basis([at],period)@coefficients).reshape(2,3)


def forearm_clearance(elbow,hand,trunk_a,trunk_b,radius,forward):
    """Nearest horizontal projection out of a trunk capsule; preserve height.

    It is a bounded authoring correction, not a full mesh collision guarantee.
    """
    elbow=np.asarray(elbow);hand=np.asarray(hand);forward=m.unit(forward);delta=np.zeros(3)
    for _ in range(8):
        a,b=closest(elbow+delta,hand+delta,np.asarray(trunk_a),np.asarray(trunk_b))
        v=a-b;distance=float(np.linalg.norm(v))
        if distance>=radius-1e-8:return delta
        up=m.unit(np.asarray(trunk_b)-np.asarray(trunk_a))
        radial=v-up*(v@up)
        direction=m.unit(radial) if np.linalg.norm(radial)>1e-8 else forward
        along=float(v@direction)
        amount=-along+np.sqrt(max(0,along*along+radius*radius-distance*distance))
        delta+=direction*(amount+1e-5)
    raise ValueError('ARM_DEPTH_CLEARANCE_NOT_CONVERGED')


def build(walk,observations,out,period=None,duration=None):
    if out.exists():raise FileExistsError(out)
    reference,curves,coverage=arms.load(observations)
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig']
    ids={b['name']:i for i,b in enumerate(rig['bones'])}
    total=reference[-1]-reference[0] if duration is None else duration
    walk_duration=json.loads((walk.parent/'motion_recipe.json').read_text())['duration']
    if not 0<total<=min(15,walk_duration):raise ValueError('ARM_OVERLAY_DURATION_BOUND')
    times=np.arange(int(np.floor(total*60))+1)/60
    source_times=reference_clock(times,reference[0],reference[-1]) if period is None else times+reference[0]
    fitted={s:fit_cycle(reference,v,period) for s,v in curves.items()} if period else {}
    ts,qs=read_pose(rig,glb_tracks(walk),times);original=qs.copy();state={};errors=[];corrections=[]
    radii=calibrated_radii(load_skin_surface(m.SOURCE/'queen_trial.glb',rig),rig)
    allowed=[ids[p+'_'+s] for s in ('l','r') for p in ('upperarm','lowerarm')]
    for at,q,t in zip(source_times,qs,ts):
        w,_=m.fk(rig,t,q)
        hip=(w[ids['thigh_l'],:3,3]+w[ids['thigh_r'],:3,3])*.5
        shoulders=(w[ids['upperarm_l'],:3,3]+w[ids['upperarm_r'],:3,3])*.5
        basis=body_frame(w[ids['thigh_r'],:3,3]-w[ids['thigh_l'],:3,3],shoulders-hip)
        for side in ('l','r'):
            w,_=m.fk(rig,t,q);chain=[ids[p+'_'+side] for p in ('upperarm','lowerarm','hand')]
            shoulder=w[chain[0],:3,3]
            length=sum(np.linalg.norm(w[a,:3,3]-w[b,:3,3]) for a,b in zip(chain[:-1],chain[1:]))
            points=(cycle_sample(fitted[side][0],at-reference[0],period) if period else
                np.array([[np.interp(at,reference,curves[side][:,j,k]) for k in range(3)] for j in range(2)]))
            elbow,hand=shoulder+(basis@(points*length).T).T
            # The real human's estimated depth can enter Queen's chest/hip.
            # Use existing body/forearm calibration; do NOT suppress arm lift.
            trunk_a=hip-basis[:,1]*.15;trunk_b=w[ids['spine_05'],:3,3]
            correction=np.zeros(3)
            for attempt in range(8):
                reach=hand-shoulder
                if np.linalg.norm(reach)>.985*length:hand=shoulder+m.unit(reach)*.985*length
                actual,receipt=stable_chain(rig,t,q,chain,hand,elbow,state)
                # Check the ACTUAL solved elbow, not the observation's unequal
                # upper/lower-arm proportions. An input-only check missed this.
                delta=forearm_clearance(actual[chain[1],:3,3],actual[chain[2],:3,3],trunk_a,trunk_b,
                    radii['torso']+radii['lowerarm_'+side]+.012,-basis[:,2])
                if np.linalg.norm(delta)<1e-5:break
                hand+=delta;elbow+=delta;correction+=delta
            corrections.append(float(np.linalg.norm(correction)))
            errors.append(receipt['actual_endpoint_error_m'])
    check_scope(original,qs,allowed)
    out.mkdir(parents=True);glb=export(walk,out,rig,ts,qs,times)
    decoded_t,decoded_q=read_pose(rig,glb_tracks(glb),times)
    untouched=[i for i in range(len(ids)) if i not in allowed]
    if not np.allclose(decoded_t,ts,atol=1e-6) or not np.allclose(np.abs((decoded_q[:,untouched]*original[:,untouched]).sum(axis=2)),1,atol=1e-5):
        raise ValueError('ARM_OVERLAY_SERIALIZED_SCOPE_VIOLATION')
    fixture=json.loads((walk.parent/'queen_fixture.json').read_text())
    fixture['glb']=str(glb);fixture['glb_sha256']=m.digest(glb)
    (out/'queen_fixture.json').write_text(json.dumps(fixture,indent=2))
    scene=json.loads((walk.parent/'scene_fixture.json').read_text());scene['child_fixture']=str(out/'queen_fixture.json')
    (out/'scene_fixture.json').write_text(json.dumps(scene,indent=2))
    camera=json.loads((walk.parent/'camera_review.json').read_text())
    # One fixed front view for direct arm comparison, not an edited film shot.
    first=camera['keys'][0];camera['keys']=[[0,*first[1:]],[float(times[-1]),*first[1:]]]
    if period:
        # Same relative shot windows as original3..9.4667: front, feet, rear.
        # Camera coordinates are authored, not recovered from the real camera.
        keys=[];cuts=[(0.,'FRONT'),(1.8333333333,'FEET'),(3.7,'REAR')]
        for k,(start,shot) in enumerate(cuts):
            end=min(times[-1],cuts[k+1][0] if k+1<len(cuts) else times[-1])
            if end<=start:continue
            for at in shot_times(start,end,k+1<len(cuts)):
                i=min(len(times)-1,round(at*60));w,_=m.fk(rig,ts[i],qs[i]);x,z=w[ids['pelvis'],[0,2],3]
                eye,look,fov={'FRONT':([x,1.2,z-4.3],[x,.95,z],34),'FEET':([x,.55,z-2.2],[x,.3,z],36),'REAR':([x,1.25,z+3.5],[x,1.,z-.1],35)}[shot]
                keys.append([float(at),*eye,*look,0,1,0,fov])
        camera['keys']=keys;camera['authority']='AUTHORED_REFERENCE_SHOT_ORDER_NOT_MEASURED_CAMERA'
    (out/'camera_review.json').write_text(json.dumps(camera,indent=2))
    receipt=dict(schema='solum.reference-arm-overlay/v1',walk=str(walk),walk_sha256=m.digest(walk),
        observations=str(observations),observations_sha256=m.digest(observations),reference_source=json.loads(observations.read_text())['source'],
        duration=float(times[-1]),samples=len(times),reference_interval=reference[[0,-1]].tolist(),valid_rows=coverage,
        candidate_sha256=m.digest(glb),changed_rotation_bones=[rig['bones'][i]['name'] for i in allowed],
        all_translations_preserved=True,non_arm_rotations_preserved=True,clock='ORIGINAL_SECONDS_NO_STRETCH_OR_REPEAT',
        max_hand_goal_error_m=float(max(errors)),depth_clearance_max_m=float(max(corrections)),clearance='Existing calibrated trunk/forearm capsule; observed body-relative heights retained',limitations=['Depth is ML estimate, not measured','Capsule clearance is not mesh collision or human visual acceptance','Short observed interval only; no invented four-second loop','Leg donor tempo unchanged; combined phase still requires review'])
    if period:
        receipt['clock']='EXPLICIT_AUTHORED_PERIODIC_STYLE_FIT_NOT_EXACT_REPEATED_MOCAP'
        receipt['style_cycle_seconds']=period
        receipt['style_fit_rms_normalized_by_arm_length']={s:v[1] for s,v in fitted.items()}
        receipt['limitations']=['Periodic style extrapolation from observed front interval, NOT observed rear mocap','Depth estimated; body clearance is authored','Donor legs/root untouched by overlay; their independent limitations remain','Original source feet contact sheet estimates cycle about1s +/-1/6s, NOT exact motion capture']
    (out/'motion_recipe.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('walk','observations','output'):p.add_argument(name,type=Path)
    p.add_argument('--period',type=float);p.add_argument('--duration',type=float)
    a=p.parse_args();build(a.walk,a.observations,a.output,a.period,a.duration)
