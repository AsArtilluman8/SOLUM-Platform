"""Reusable offline kinematic corrections; no model/renderer or rig-name owner.

Targets and contact labels belong to the caller. IK cannot establish a contact
or recover invisible depth. All repairs return their residual/limits explicitly.
"""
import numpy as np
import json
import struct
from pathlib import Path


def load_skin_surface(path,rig):
    """Actual source skin vertices for floor diagnostics, not bone-end proxies."""
    with Path(path).open('rb') as stream:
        stream.read(12);size,kind=struct.unpack('<II',stream.read(8))
        if kind!=0x4e4f534a:raise ValueError('MOTION_SURFACE_GLB_JSON')
        doc=json.loads(stream.read(size));size,kind=struct.unpack('<II',stream.read(8))
        if kind!=0x004e4942:raise ValueError('MOTION_SURFACE_GLB_BIN')
        binary=stream.read(size)
    def accessor(index):
        a=doc['accessors'][index];v=doc['bufferViews'][a['bufferView']]
        if a.get('sparse'):raise ValueError('MOTION_SURFACE_SPARSE_UNSUPPORTED')
        types={5126:'<f4',5123:'<u2',5121:'u1'}
        dtype=np.dtype(types[a['componentType']]);width={'VEC3':3,'VEC4':4}[a['type']]
        start=v.get('byteOffset',0)+a.get('byteOffset',0);stride=v.get('byteStride',dtype.itemsize*width)
        if start+(a['count']-1)*stride+width*dtype.itemsize>len(binary):raise ValueError('MOTION_SURFACE_ACCESSOR_BOUND')
        result=np.ndarray((a['count'],width),dtype=dtype,buffer=binary,offset=start,strides=(stride,dtype.itemsize)).copy()
        if a.get('normalized') and dtype.kind=='u':result=result.astype(float)/np.iinfo(dtype).max
        return result
    palette_names=[b['name'] for b in rig['bones']]
    candidates=[n for n in doc['nodes'] if 'mesh' in n and 'skin' in n
        and [doc['nodes'][i].get('name') for i in doc['skins'][n['skin']]['joints']]==palette_names]
    if len(candidates)!=1:raise ValueError('MOTION_SURFACE_SKIN_PALETTE_NOT_UNIQUE')
    node=candidates[0]
    arrays=[];seen=set()
    for primitive in doc['meshes'][node['mesh']]['primitives']:
        a=primitive['attributes']
        if 'JOINTS_1' in a:raise ValueError('MOTION_SURFACE_EXTRA_SKIN_INFLUENCES_UNSUPPORTED')
        key=(a['POSITION'],a['JOINTS_0'],a['WEIGHTS_0'])
        if key in seen:continue
        seen.add(key)
        arrays.append((accessor(a['POSITION']),accessor(a['JOINTS_0']),accessor(a['WEIGHTS_0'])))
    positions,joints,weights=(np.concatenate([v[i] for v in arrays]) for i in range(3))
    if len(positions)>300000 or joints.max()>=len(rig['bones']) or not np.isfinite(positions).all() or not np.isfinite(weights).all():
        raise ValueError('MOTION_SURFACE_SKIN_BUDGET_OR_VALUES')
    if not np.allclose(weights.sum(axis=1),1,atol=.005):raise ValueError('MOTION_SURFACE_SKIN_WEIGHT_SUM')
    inverse=np.array([np.array(b['inverse_bind_matrix_column_major']).reshape(4,4,order='F') for b in rig['bones']])
    return np.column_stack((positions,np.ones(len(positions)))),joints.astype(int),weights,inverse


def skin_floor_clearance(surface,worlds,placement,floor_y=0.):
    positions,joints,weights,inverse=surface
    palette=np.asarray(placement)@worlds@inverse
    heights=np.zeros(len(positions))
    for slot in range(4):
        heights+=np.einsum('ij,ij->i',palette[joints[:,slot],1,:],positions)*weights[:,slot]
    if not np.isfinite(heights).all():raise ValueError('MOTION_SURFACE_SKIN_NONFINITE')
    return float(heights.min()-floor_y)


def skin_region(surface,joint_ids):
    positions,joints,weights,inverse=surface
    selected=(weights*np.isin(joints,joint_ids)).sum(axis=1)>.5
    if not np.any(selected):raise ValueError('MOTION_SKIN_REGION_EMPTY')
    return positions[selected],joints[selected],weights[selected],inverse


def smooth_visible_track(points,scores):
    """Short, symmetric offline confidence-weighted window; no phase lag.
    Unobserved samples are never supplied as neighbors. Preserve segment edges.
    """
    points=np.asarray(points,dtype=float);scores=np.asarray(scores,dtype=float)
    result=points.copy();kernel=np.array([1.,2,3,2,1])
    for frame in range(2,len(points)-2):
        weights=kernel[:,None]*scores[frame-2:frame+3]
        visible=(scores[frame-2:frame+3]>=.55)
        weights*=visible;denominator=weights.sum(axis=0)
        valid=(scores[frame]>=.55)&(denominator>0)
        result[frame,valid]=(points[frame-2:frame+3]*weights[:,:,None]).sum(axis=0)[valid]/denominator[valid,None]
    return result


def temporal_metrics(rotations,translations,times):
    times=np.asarray(times,dtype=float);dt=np.diff(times)
    if times.ndim!=1 or len(times)<2 or not np.isfinite(times).all() or np.any(dt<=0):raise ValueError('MOTION_METRICS_TIME_ORDER')
    result={}
    for name,values in rotations.items():
        q=np.asarray(values,dtype=float)
        if q.shape!=(len(times),4) or not np.isfinite(q).all() or np.any(np.linalg.norm(q,axis=1)<1e-8):raise ValueError('MOTION_METRICS_QUATERNION_INVALID:'+name)
        q=q/np.linalg.norm(q,axis=1)[:,None]
        angles=2*np.arccos(np.clip(np.abs(np.sum(q[1:]*q[:-1],axis=1)),0,1))
        velocity=np.degrees(angles)/dt;peak=int(np.argmax(velocity))
        result[name]=dict(max_degrees_per_second=float(velocity[peak]),
            p95_degrees_per_second=float(np.percentile(velocity,95)),peak_time=float(times[peak+1]),
            max_step_degrees=float(np.degrees(angles).max()),
            peak_interval_start=float(times[peak]),peak_interval_end=float(times[peak+1]))
    translation=np.asarray(translations,dtype=float)
    speed=np.linalg.norm(np.diff(translation,axis=0),axis=1)/dt
    return dict(joint_angular_velocity=result,root_translation_speed_max=float(speed.max()),
        root_translation_range_m=np.ptp(translation,axis=0).tolist(),
        interpretation='DISCONTINUITY_DIAGNOSTICS_NOT_SOURCE_3D_ACCURACY')


def bounded_rest_twist(rotation,bind_rotation,axis,maximum_radians):
    """Limit axial twist while preserving swing/child direction.

    Axis is the actual child offset in bone-local coordinates. Limits are an
    explicit caller profile, not inferred anatomy or captured motion.
    """
    from queen_motion_pilot import quat_matrix,matrix_quat
    if not np.isfinite(maximum_radians) or not 0<=maximum_radians<=np.pi:
        raise ValueError('MOTION_TWIST_LIMIT_INVALID')
    axis=direction(axis);bind=quat_matrix(bind_rotation)
    delta=matrix_quat(bind.T@quat_matrix(rotation))
    if delta[3]<0:delta=-delta
    axial=float(delta[:3]@axis)
    magnitude=float(np.hypot(axial,delta[3]))
    if magnitude<1e-8:
        return np.asarray(rotation),dict(limited=False,underconstrained=True,raw_twist_degrees=None)
    twist=np.r_[axis*axial,delta[3]]/magnitude
    angle=float(2*np.arctan2(axial,delta[3]))
    bounded=float(np.clip(angle,-maximum_radians,maximum_radians))
    swing=quat_matrix(delta)@quat_matrix(twist).T
    replacement=np.r_[axis*np.sin(bounded/2),np.cos(bounded/2)]
    result=matrix_quat(bind@swing@quat_matrix(replacement))
    return result,dict(limited=bool(abs(angle-bounded)>1e-8),underconstrained=False,
        raw_twist_degrees=float(np.degrees(angle)),accepted_twist_degrees=float(np.degrees(bounded)))


def bounded_rest_swing_twist(rotation,bind_rotation,axis,maximum_swing,maximum_twist):
    """Project onto a rest-relative swing cone + axial twist interval."""
    from queen_motion_pilot import quat_matrix,matrix_quat
    if not np.isfinite(maximum_swing) or not 0<=maximum_swing<=np.pi:
        raise ValueError('MOTION_SWING_LIMIT_INVALID')
    limited,receipt=bounded_rest_twist(rotation,bind_rotation,axis,maximum_twist)
    axis=direction(axis);bind=quat_matrix(bind_rotation)
    delta=matrix_quat(bind.T@quat_matrix(limited))
    if delta[3]<0:delta=-delta
    projection=float(delta[:3]@axis);norm=float(np.hypot(projection,delta[3]))
    twist=np.r_[axis*projection,delta[3]]/norm if norm>1e-8 else np.array([0.,0,0,1.])
    swing=matrix_quat(quat_matrix(delta)@quat_matrix(twist).T)
    if swing[3]<0:swing=-swing
    angle=float(2*np.arctan2(np.linalg.norm(swing[:3]),max(0.,swing[3])))
    bounded=min(angle,maximum_swing)
    if angle>maximum_swing and np.linalg.norm(swing[:3])>1e-8:
        swing=np.r_[direction(swing[:3])*np.sin(bounded/2),np.cos(bounded/2)]
    result=matrix_quat(bind@quat_matrix(swing)@quat_matrix(twist))
    receipt.update(swing_limited=bool(angle>maximum_swing+1e-8),raw_swing_degrees=float(np.degrees(angle)),
        accepted_swing_degrees=float(np.degrees(bounded)))
    return result,receipt


def bounded_quaternion_step(previous,target,maximum_radians):
    previous=direction(previous);target=direction(target)
    if not np.isfinite(maximum_radians) or maximum_radians<=0:
        raise ValueError('MOTION_ROTATION_STEP_LIMIT')
    dot=float(previous@target)
    if dot<0:target=-target;dot=-dot
    angle=2*np.arccos(np.clip(dot,-1,1))
    if angle<=maximum_radians:return target,False,float(angle)
    alpha=maximum_radians/angle;theta=angle*.5
    result=(np.sin((1-alpha)*theta)*previous+np.sin(alpha*theta)*target)/np.sin(theta)
    return direction(result),True,float(angle)


def confidence_weight(confidence,hold=.35,full=.8):
    if not np.isfinite(confidence) or not 0<=hold<full<=1:
        raise ValueError('MOTION_CONFIDENCE_BLEND_INPUT')
    weight=float(np.clip((confidence-hold)/(full-hold),0,1))
    return weight*weight*(3-2*weight)


def contact_weight(at,start,end,blend):
    if not all(np.isfinite(v) for v in (at,start,end,blend)) or end<=start or blend<=0:
        raise ValueError('MOTION_CONTACT_INTERVAL_INVALID')
    enter=np.clip((at-start)/blend,0,1)
    release=np.clip((end+blend-at)/blend,0,1)
    smooth=lambda v:float(v*v*(3-2*v))
    return min(smooth(enter),smooth(release))


def support_height_drop(hip,anchor,maximum_reach):
    hip=np.asarray(hip,dtype=float);anchor=np.asarray(anchor,dtype=float)
    if not np.isfinite(hip).all() or not np.isfinite(anchor).all() or not np.isfinite(maximum_reach) or maximum_reach<=0:
        raise ValueError('MOTION_SUPPORT_REACH_INPUT')
    planar=float(np.sum((hip[[0,2]]-anchor[[0,2]])**2))
    if planar>=maximum_reach**2:raise ValueError('MOTION_SUPPORT_PLANAR_REACH_EXCEEDED')
    highest_hip=anchor[1]+np.sqrt(maximum_reach**2-planar)
    return max(0.,float(hip[1]-highest_hip))


def audit_motion_layers(layer_path,animation_path):
    """Downstream FK audit, distinct from local quaternion metrics.
    A local counter-rotation can be large while world orientation stays stable.
    """
    from queen_motion_pilot import fk,track_at,matrix_quat
    layer=json.loads(Path(layer_path).read_text());animation=json.loads(Path(animation_path).read_text())
    rig=animation['rig'];bones=rig['bones'];names={b['name']:i for i,b in enumerate(bones)}
    tracks={v['bone']:v for v in animation['clips'][0]['tracks']}
    clip_times=np.asarray(animation['clips'][0]['times'])
    rotations={name:[] for name in layer['bone_local_rotation_xyzw']}
    for sample,at in enumerate(layer['times']):
        frame=int(np.argmin(np.abs(clip_times-at)))
        if abs(clip_times[frame]-at)>1e-6:raise ValueError('MOTION_AUDIT_TIME_NOT_IN_SOURCE_CLIP')
        t=np.array([track_at(tracks[b['name']]['translation'],frame) if b['name'] in tracks else b['local_bind_trs']['translation_m'] for b in bones])
        q=np.array([track_at(tracks[b['name']]['rotation'],frame) if b['name'] in tracks else b['local_bind_trs']['rotation_xyzw'] for b in bones])
        t[names['root']]=layer['root_local_translation_m'][sample]
        if layer.get('pelvis_local_translation_m') is not None:t[names['pelvis']]=layer['pelvis_local_translation_m'][sample]
        for name,values in layer['bone_local_rotation_xyzw'].items():q[names[name]]=values[sample]
        worlds,_=fk(rig,t,q)
        for name in rotations:rotations[name].append(matrix_quat(worlds[names[name],:3,:3]))
    result=temporal_metrics(rotations,layer['root_local_translation_m'],layer['times'])
    result['space']='ACTUAL_TARGET_RIG_WORLD_FK'
    result['source_layer']=str(layer_path)
    return result


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--audit',type=Path,required=True)
    parser.add_argument('--animation',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    result=audit_motion_layers(args.audit,args.animation)
    args.output.write_text(json.dumps(result,indent=2)+'\n')


def direction(v):
    v=np.asarray(v,dtype=float)
    length=np.linalg.norm(v)
    if not np.isfinite(v).all() or length<1e-9:
        raise ValueError('MOTION_DIRECTION_UNOBSERVABLE')
    return v/length


def body_frame(right,up):
    up=direction(up)
    right=direction(np.asarray(right)-up*np.dot(right,up))
    return np.column_stack((right,up,direction(np.cross(right,up))))


def surface_frame(forward,up_hint):
    """Full orientation from two observed directions, not a one-axis swing.
    Reject a collapsed frame rather than inventing an axial twist.
    """
    forward=direction(forward)
    right=direction(np.cross(up_hint,forward))
    return np.column_stack((right,direction(np.cross(forward,right)),forward))


def two_bone_targets(start,joint,end,target,pole,minimum_bend_deg=3.,maximum_bend_deg=165.,maximum_plane_step=None,previous_plane_normal=None):
    """Analytic fixed-length IK; stable bend plane, no stretching or Euler angles.
    Bend bounds are caller policy, not an assertion of captured human anatomy.
    """
    a,b,c,target,pole=(np.asarray(v,dtype=float) for v in (start,joint,end,target,pole))
    if any(v.shape!=(3,) or not np.isfinite(v).all() for v in (a,b,c,target,pole)):
        raise ValueError('MOTION_IK_NONFINITE_OR_DIMENSION')
    if not 0<=minimum_bend_deg<maximum_bend_deg<180:
        raise ValueError('MOTION_IK_BEND_LIMITS')
    l1,l2=np.linalg.norm(b-a),np.linalg.norm(c-b)
    if min(l1,l2)<1e-8:raise ValueError('MOTION_IK_ZERO_LENGTH')
    delta=target-a;requested=np.linalg.norm(delta)
    axis=direction(delta) if requested>1e-9 else direction(c-a)
    reach=lambda bend:np.sqrt(max(0,l1*l1+l2*l2+2*l1*l2*np.cos(np.radians(bend))))
    distance=float(np.clip(requested,max(1e-8,reach(maximum_bend_deg)),reach(minimum_bend_deg)))
    perpendicular=pole-a-axis*np.dot(pole-a,axis)
    fallback=False
    if np.linalg.norm(perpendicular)<1e-8:
        perpendicular=b-a-axis*np.dot(b-a,axis);fallback=True
    if np.linalg.norm(perpendicular)<1e-8:
        helper=np.eye(3)[np.argmin(np.abs(axis))]
        perpendicular=helper-axis*np.dot(helper,axis);fallback=True
    perpendicular=direction(perpendicular)
    plane_limited=False;plane_angle=0.
    previous=b-a-axis*np.dot(b-a,axis)
    if previous_plane_normal is not None:
        # A nearly straight knee/elbow has almost no perpendicular lever arm:
        # reprojecting its old joint POSITION can rotate the pole arbitrarily.
        # Carry the accepted plane normal instead of reconstructing that state.
        normal=direction(previous_plane_normal)
        candidate=np.cross(axis,normal)
        if np.linalg.norm(candidate)>1e-8:previous=candidate
    if maximum_plane_step is not None and np.linalg.norm(previous)>1e-8:
        if not np.isfinite(maximum_plane_step) or maximum_plane_step<=0:raise ValueError('MOTION_IK_PLANE_STEP_LIMIT')
        previous=direction(previous);plane_angle=float(np.arccos(np.clip(previous@perpendicular,-1,1)))
        if plane_angle>maximum_plane_step:
            # Keep the endpoint fixed. Bound the underconstrained elbow-plane
            # change, not the entire bone orientation or a Cartesian joint.
            tangent=perpendicular-previous*np.dot(previous,perpendicular)
            if np.linalg.norm(tangent)<1e-8:tangent=np.cross(axis,previous)
            perpendicular=previous*np.cos(maximum_plane_step)+direction(tangent)*np.sin(maximum_plane_step)
            plane_limited=True
    along=(l1*l1-l2*l2+distance*distance)/(2*distance)
    height=np.sqrt(max(0,l1*l1-along*along))
    solved_joint=a+axis*along+perpendicular*height
    solved_end=a+axis*distance
    return solved_joint,solved_end,dict(requested_distance=float(requested),
        solved_distance=distance,target_residual=float(np.linalg.norm(solved_end-target)),
        limited=bool(abs(distance-requested)>1e-7),pole_fallback=bool(fallback),
        plane_limited=plane_limited,raw_plane_step_degrees=float(np.degrees(plane_angle)))


def repair_spikes(points,scores,times,minimum_confidence=.55):
    """Only isolated temporal outliers, not unconditional gesture smoothing.
    Preserve endpoints and uncertain points; timestamps must be increasing.
    """
    points=np.asarray(points,dtype=float);scores=np.asarray(scores,dtype=float);times=np.asarray(times,dtype=float)
    if points.ndim!=3 or scores.shape!=points.shape[:2] or times.shape!=(len(points),):
        raise ValueError('MOTION_FILTER_SHAPE')
    if not np.isfinite(points).all() or not np.isfinite(scores).all() or not np.isfinite(times).all() or np.any(np.diff(times)<=0):
        raise ValueError('MOTION_FILTER_INPUT')
    result=points.copy();repairs=[]
    for i in range(1,len(points)-1):
        alpha=(times[i]-times[i-1])/(times[i+1]-times[i-1])
        expected=points[i-1]*(1-alpha)+points[i+1]*alpha
        before=points[i]-points[i-1];after=points[i+1]-points[i]
        error=np.linalg.norm(points[i]-expected,axis=1)
        neighbor_motion=np.linalg.norm(points[i+1]-points[i-1],axis=1)
        # A strong reversal with neighbors close is a spike candidate. Threshold
        # scales with local motion, so normal monotonic fast gestures survive.
        suspicious=(np.sum(before*after,axis=1)<0)&(error>4*np.maximum(neighbor_motion,1e-5))
        confident=np.minimum(np.minimum(scores[i-1],scores[i]),scores[i+1])>=minimum_confidence
        for joint in np.where(suspicious&confident)[0]:
            result[i,joint]=expected[joint]
            repairs.append(dict(frame=i,joint=int(joint),delta=float(error[joint]),reason='ISOLATED_REVERSAL'))
    return result,repairs
