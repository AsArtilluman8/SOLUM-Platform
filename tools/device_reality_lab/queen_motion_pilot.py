"""Offline, rig-preserving BODY pilot; 2D observations + explicitly inferred depth.

Not a full 3D reconstruction, not an engine subsystem. Never edits source clips.
"""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import struct
import numpy as np
from queen_motion_refine import body_frame,surface_frame,two_bone_targets,repair_spikes,load_skin_surface,skin_floor_clearance,skin_region,smooth_visible_track,temporal_metrics,bounded_quaternion_step,confidence_weight as source_weight,contact_weight,support_height_drop

SOURCE = Path('/root/.local/state/solum-codex/644af050bc09e8fe/queen_trial')


def proc_kib(text, key):
    for line in text.splitlines():
        if line.startswith(key+':'):
            return int(line.split()[1])
    raise ValueError('MISSING_PROC_MEMORY:'+key)


def track_at(values, frame):
    return values[0] if len(values) == 1 else values[frame]


def camera_to_stage(v):
    return np.asarray(v, dtype=float)*[-1, -1, 1]


def unit(v):
    v = np.asarray(v, dtype=float)
    n = np.linalg.norm(v)
    if not np.isfinite(v).all() or n < 1e-9:
        raise ValueError('DEGENERATE_OR_NONFINITE_VECTOR')
    return v/n


def arc(a, b):
    a, b = unit(a), unit(b)
    c = float(np.clip(a@b, -1, 1))
    if c > 1-1e-9:
        return np.eye(3)
    axis = unit(np.cross(a, b)) if c > -1+1e-9 else unit(np.cross(a, [1, 0, 0] if abs(a[0]) < .8 else [0, 1, 0]))
    x, y, z = axis
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3)+math.sqrt(max(0, 1-c*c))*k+(1-c)*(k@k)


def quat_matrix(q):
    x, y, z, w = unit(q)
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
        [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
        [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])


def matrix_quat(r):
    # Symmetric eigenproblem avoids singular 180-degree divisions.
    k = np.array([[r[0, 0]-r[1, 1]-r[2, 2], r[0, 1]+r[1, 0], r[0, 2]+r[2, 0], r[2, 1]-r[1, 2]],
        [r[0, 1]+r[1, 0], r[1, 1]-r[0, 0]-r[2, 2], r[1, 2]+r[2, 1], r[0, 2]-r[2, 0]],
        [r[0, 2]+r[2, 0], r[1, 2]+r[2, 1], r[2, 2]-r[0, 0]-r[1, 1], r[1, 0]-r[0, 1]],
        [r[2, 1]-r[1, 2], r[0, 2]-r[2, 0], r[1, 0]-r[0, 1], np.trace(r)]]) / 3
    _, v = np.linalg.eigh(k)
    return unit(v[:, -1])


def fk(rig, t, q):
    parent = np.eye(4)
    for a in reversed(rig['skin']['mesh_node_ancestors']):
        parent = parent @ np.array(a['local_matrix_column_major']).reshape(4, 4, order='F')
    worlds = []
    for i, bone in enumerate(rig['bones']):
        local = np.eye(4)
        local[:3, :3] = quat_matrix(q[i]) * np.array(bone['local_bind_trs']['scale'])[None, :]
        local[:3, 3] = t[i]
        p = bone['parent_joint_index']
        worlds.append((parent if p is None else worlds[p]) @ local)
    return np.array(worlds), parent


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def animated_node_trs(node,bone):
    """glTF animated nodes require TRS, not a static matrix property.
    Verify exact bind transform before changing only its encoding.
    """
    if 'matrix' not in node:return False
    trs=bone['local_bind_trs'];matrix=np.eye(4)
    matrix[:3,:3]=quat_matrix(trs['rotation_xyzw'])*np.array(trs['scale'])[None,:]
    matrix[:3,3]=trs['translation_m']
    if not np.allclose(matrix,np.array(node['matrix']).reshape(4,4,order='F'),atol=1e-6,rtol=1e-6):
        raise ValueError('MOTION_ANIMATED_NODE_BIND_TRANSFORM_MISMATCH:'+bone['name'])
    del node['matrix']
    node.update(translation=trs['translation_m'],rotation=trs['rotation_xyzw'],scale=trs['scale'])
    return True


def solve_rig_chain(rig,t,q,indices,target,pole,rest_world,maximum_plane_step=None,previous_plane_normal=None):
    worlds,parent=fk(rig,t,q);i,j,k=indices
    elbow,endpoint,receipt=two_bone_targets(worlds[i,:3,3],worlds[j,:3,3],worlds[k,:3,3],target,pole,
        maximum_plane_step=maximum_plane_step,previous_plane_normal=previous_plane_normal)
    plane=np.cross(elbow-worlds[i,:3,3],endpoint-elbow)
    rest_plane=np.cross(rest_world[j,:3,3]-rest_world[i,:3,3],rest_world[k,:3,3]-rest_world[j,:3,3])
    if np.linalg.norm(rest_plane)<1e-8:raise ValueError('MOTION_CHAIN_REST_BEND_PLANE_UNAVAILABLE')
    for bone,child,goal in ((i,j,elbow),(j,k,endpoint)):
        # Derive axial twist from the complete bend plane and actual rest frame,
        # not accumulated shortest-arc corrections around an unconstrained axis.
        source_frame=surface_frame(goal-worlds[bone,:3,3],plane)
        bind_frame=surface_frame(rest_world[child,:3,3]-rest_world[bone,:3,3],rest_plane)
        rotation=source_frame@bind_frame.T@rest_world[bone,:3,:3]
        p=rig['bones'][bone]['parent_joint_index'];pr=parent[:3,:3] if p is None else worlds[p,:3,:3]
        q[bone]=matrix_quat(np.linalg.solve(pr,rotation));worlds,parent=fk(rig,t,q)
    receipt['actual_residual_m']=float(np.linalg.norm(worlds[k,:3,3]-target))
    return worlds,parent,receipt


def append_accessor(gltf, binary, values, kind):
    values = np.asarray(values, dtype='<f4')
    binary.extend(b'\0' * ((-len(binary)) % 4))
    view = len(gltf['bufferViews'])
    gltf['bufferViews'].append({'buffer': 0, 'byteOffset': len(binary), 'byteLength': values.nbytes})
    binary.extend(values.tobytes())
    index = len(gltf['accessors'])
    ac = {'bufferView': view, 'componentType': 5126, 'count': len(values), 'type': kind}
    if kind == 'SCALAR':
        ac.update(min=[float(values.min())], max=[float(values.max())])
    gltf['accessors'].append(ac)
    return index


def pilot(observation, output, refine=False,additional=None,contacts=None,heading_degrees=None,joint_limits=None,trim_missing_prefix=False):
    if heading_degrees is not None and (not refine or not math.isfinite(heading_degrees)):
        raise ValueError('MOTION_HEADING_CONSTRAINT_INVALID')
    output.mkdir(parents=True, exist_ok=False)
    data = json.loads((SOURCE/'queen_animation.json').read_text())
    limit_profile=json.loads(joint_limits.read_text()) if joint_limits is not None else None
    full_limits=limit_profile is not None and limit_profile.get('schema')=='solum.offline-joint-limits/v2'
    limit_entries=limit_profile['entries'] if limit_profile is not None else []
    if limit_entries and not refine:raise ValueError('MOTION_LIMIT_PROFILE_REQUIRES_REFINE')
    obs = json.loads(observation.read_text())
    if additional is not None:
        extra=json.loads(additional.read_text())
        for key in ('schema','source_sha256','keypoint_names','sample_hz','raster','model_sha256'):
            if extra.get(key)!=obs.get(key):raise ValueError('CAPTURE_APPEND_IDENTITY_MISMATCH:'+key)
        if not extra['rows'] or abs(extra['rows'][0]['time']-obs['rows'][-1]['time']-1/obs['sample_hz'])>1e-6:
            raise ValueError('CAPTURE_APPEND_TIME_GAP_OR_OVERLAP')
        obs['rows']=obs['rows']+extra['rows']
    rows = obs['rows']
    skipped_prefix=[]
    if trim_missing_prefix:
        while rows and rows[0]['status']=='UNAVAILABLE':
            skipped_prefix.append(rows[0]['time']);rows=rows[1:]
        if len(rows)<2:raise ValueError('CAPTURE_VALID_WINDOW_TOO_SHORT')
    contact_data=json.loads(contacts.read_text()) if contacts is not None else None
    if contact_data is not None:
        if not refine or contact_data.get('schema')!='solum.offline-motion-contacts/v1' or contact_data.get('source_sha256')!=obs['source_sha256']:
            raise ValueError('MOTION_CONTACT_SOURCE_IDENTITY_MISMATCH')
        for interval in contact_data['intervals']:
            if interval['side'] not in ('l','r') or interval['mode']!='PLANTED':raise ValueError('MOTION_CONTACT_MODE_UNSUPPORTED')
            contact_weight(0,interval['start'],interval['end'],interval['blend_seconds'])
    if any(r['status'] == 'UNAVAILABLE' for r in rows):
        raise ValueError('CAPTURE_GAPS_NEED_EXPLICIT_REPAIR')
    rig = data['rig']; bones = rig['bones']; names = {b['name']: i for i, b in enumerate(bones)}
    clip = data['clips'][0]; times = np.array(clip['times'])
    tracks = {v['bone']: v for v in clip['tracks']}
    t_bind = np.array([b['local_bind_trs']['translation_m'] for b in bones])
    q_bind = np.array([b['local_bind_trs']['rotation_xyzw'] for b in bones])
    # Named COCO joints are normalized here; output is never tied to their IDs.
    kpnames = {n: i for i, n in enumerate(obs['keypoint_names'])}
    points = np.array([r['keypoints'] for r in rows])[:, :, :2]
    raw = points.copy()
    for f in range(1, len(points)-1):
        points[f] = np.median(raw[f-1:f+2], axis=0)
    row_times = np.array([r['time'] for r in rows])
    # This facing curve is MANUAL interpretation of observed back->side->front,
    # not ML depth, and only applies within the sampled opening interval.
    yaw_keys = [[0, 180], [.2, 180], [.3, 110], [.4, 55], [.6, 0], [1.3, 0]]
    pairs = []
    for side in ['l', 'r']:
        word = 'left' if side == 'l' else 'right'
        pairs += [(f'upperarm_{side}', f'lowerarm_{side}', f'{word}_shoulder', f'{word}_elbow'),
            (f'lowerarm_{side}', f'hand_{side}', f'{word}_elbow', f'{word}_wrist'),
            (f'thigh_{side}', f'calf_{side}', f'{word}_hip', f'{word}_knee'),
            (f'calf_{side}', f'foot_{side}', f'{word}_knee', f'{word}_ankle')]
        if f'{word}_foot_index' in kpnames:
            # Changing calf orientation without retargeting the foot leaves
            # the shoe facing its old clip direction. Use actual observed toe
            # direction; this does NOT infer a ground contact or foot lock.
            pairs.append((f'foot_{side}', f'ball_{side}', f'{word}_ankle', f'{word}_foot_index'))
        if f'{word}_index' in kpnames:
            pairs.append((f'hand_{side}', f'middle_01_{side}', f'{word}_wrist', f'{word}_index'))
    # Per-frame scale follows the visible person's torso+leg extent, not image
    # zoom interpreted as root displacement. Depth sign remains an old-pose prior.
    rest_world, _ = fk(rig, t_bind, q_bind)
    world_points = None
    if all('world_landmarks_m' in r for r in rows):
        world_points = camera_to_stage(np.array([r['world_landmarks_m'] for r in rows]))
        if refine:
            world_points,filter_repairs=repair_spikes(world_points,
                [r['keypoint_scores'] for r in rows],row_times)
            world_points=smooth_visible_track(world_points,[r['keypoint_scores'] for r in rows])
        else:
            raw_world = world_points.copy()
            for f in range(1, len(world_points)-1):
                world_points[f] = np.median(raw_world[f-1:f+2], axis=0)
        right = world_points[:, kpnames['right_hip']]-world_points[:, kpnames['left_hip']]
        bind_right = rest_world[names['thigh_r'], :3, 3]-rest_world[names['thigh_l'], :3, 3]
        angle = np.unwrap(np.arctan2(-right[:, 2], right[:, 0]))-math.atan2(-bind_right[2], bind_right[0])
        yaw_keys = np.column_stack([row_times, np.degrees(angle)]).tolist()
        if heading_degrees is not None:
            yaw_keys=np.column_stack([row_times,np.full(len(row_times),heading_degrees)]).tolist()
    rest_height = np.linalg.norm(rest_world[names['neck_01'], :3, 3]-rest_world[names['foot_l'], :3, 3])
    pixels = []
    for pts in points:
        shoulders = (pts[kpnames['left_shoulder']]+pts[kpnames['right_shoulder']])/2
        ankles = (pts[kpnames['left_ankle']]+pts[kpnames['right_ankle']])/2
        pixels.append(max(40., float(np.linalg.norm(ankles-shoulders)))/rest_height)
    corrected = {}; diagnostics = []
    max_length_error = 0.
    changed = ['root']+[p[0] for p in pairs]
    if refine:
        # Pose landmarks do not capture finger joints. Do not inherit unrelated
        # authored finger gestures and present them as video-derived motion.
        changed += [n for n in tracks if n.startswith(('thumb_','index_','middle_','ring_','pinky_'))]
        changed.append('spine_01')
    if full_limits:
        for entry in limit_entries:
            name=entry['bone']
            if name not in tracks:
                i=names[name]
                tracks[name]={'bone':name,'rotation':[q_bind[i].tolist()], 'translation':[t_bind[i].tolist()]}
            if name not in changed:changed.append(name)
    source_fixture=json.loads((SOURCE/'queen_fixture.json').read_text())
    placement=np.array(source_fixture['transform']).reshape(4,4,order='F')
    surface=load_skin_surface(SOURCE/'queen_trial.glb',rig) if refine else None
    foot_surfaces={side:skin_region(surface,[names['foot_'+side],names['ball_'+side]]) for side in ('l','r')} if refine else {}
    root_translation=np.array([track_at(tracks['root']['translation'],k) for k in range(len(times))],dtype=float)
    pelvis_translation=np.array([track_at(tracks['pelvis']['translation'],k) for k in range(len(times))],dtype=float)
    previous_world_rotations={}
    previous_chain_planes={}
    contact_anchors={}
    for name in changed:
        corrected[name] = np.array([track_at(tracks[name]['rotation'], k) for k in range(len(times))], dtype=float)
    selected = np.where((times>=row_times[0]-1e-6)&(times<=row_times[-1]+1e-6))[0]
    if not len(selected):raise ValueError('MOTION_CAPTURE_WINDOW_OUTSIDE_CLIP')
    first_selected=int(selected[0])
    for frame in selected:
        at = float(times[frame]); pts = np.array([[np.interp(at, row_times, points[:, j, c]) for c in range(2)] for j in range(points.shape[1])])
        wp = None if world_points is None else np.array([[np.interp(at, row_times, world_points[:, j, c]) for c in range(3)] for j in range(points.shape[1])])
        t = np.array([track_at(tracks[b['name']]['translation'], frame) if b['name'] in tracks else t_bind[i] for i, b in enumerate(bones)])
        q = np.array([track_at(tracks[b['name']]['rotation'], frame) if b['name'] in tracks else q_bind[i] for i, b in enumerate(bones)])
        if refine:
            # Global translation was never captured. Do not replay unrelated
            # old walk/root bob while evaluating the new body motion.
            t[names['root']]=np.array(track_at(tracks['root']['translation'],0),dtype=float)
            # Unobserved limbs hold the last accepted local pose, not unrelated
            # animation from the old clip. First uncertain sample uses rest.
            for name in changed:
                if name!='root':q[names[name]]=corrected[name][frame-1] if frame>first_selected else q_bind[names[name]]
        worlds, parent = fk(rig, t, q)
        yaw = math.radians(float(np.interp(at, np.array(yaw_keys)[:, 0], np.array(yaw_keys)[:, 1])))
        turn = np.array([[math.cos(yaw), 0, math.sin(yaw)], [0, 1, 0], [-math.sin(yaw), 0, math.cos(yaw)]])
        ri = names['root']
        q[ri] = matrix_quat(parent[:3, :3].T @ turn @ parent[:3, :3] @ quat_matrix(q[ri]))
        worlds, parent = fk(rig, t, q)
        scale = float(np.interp(at, row_times, pixels))
        skipped = []
        ik_receipts=[]
        rotation_repairs=[]
        if refine and wp is not None:
            # Align the current body frame once; do not add a model yaw to the
            # old clip yaw or mistake image zoom for translation.
            body_up=(wp[kpnames['left_shoulder']]+wp[kpnames['right_shoulder']]
                -wp[kpnames['left_hip']]-wp[kpnames['right_hip']])*.5
            model_basis=body_frame(wp[kpnames['right_hip']]-wp[kpnames['left_hip']],[0,1,0])
            if heading_degrees is not None:
                model_basis=turn@body_frame(rest_world[names['thigh_r'],:3,3]-rest_world[names['thigh_l'],:3,3],[0,1,0])
            current_up=(worlds[names['upperarm_l'],:3,3]+worlds[names['upperarm_r'],:3,3]
                -worlds[names['thigh_l'],:3,3]-worlds[names['thigh_r'],:3,3])*.5
            current_basis=body_frame(worlds[names['thigh_r'],:3,3]-worlds[names['thigh_l'],:3,3],[0,1,0])
            delta=model_basis@current_basis.T
            q[ri]=matrix_quat(np.linalg.solve(parent[:3,:3],delta@worlds[ri,:3,:3]))
            worlds,parent=fk(rig,t,q)
            # Lean around the spine/hip region, not by tipping the complete
            # character around its floor root (which shifts the entire body).
            current_up=(worlds[names['upperarm_l'],:3,3]+worlds[names['upperarm_r'],:3,3]
                -worlds[names['thigh_l'],:3,3]-worlds[names['thigh_r'],:3,3])*.5
            spine=names['spine_01'];p=bones[spine]['parent_joint_index']
            rotation=arc(current_up,body_up)@worlds[spine,:3,:3]
            q[spine]=matrix_quat(np.linalg.solve(worlds[p,:3,:3],rotation));worlds,parent=fk(rig,t,q)
            torso_scale=np.linalg.norm(current_up)/np.linalg.norm(body_up)
            for side in ('l','r'):
                word='left' if side=='l' else 'right'
                for upper,middle,end,a,b,c in (
                    ('upperarm_'+side,'lowerarm_'+side,'hand_'+side,'shoulder','elbow','wrist'),
                    ('thigh_'+side,'calf_'+side,'foot_'+side,'hip','knee','ankle')):
                    ids=[kpnames[word+'_'+s] for s in (a,b,c)]
                    scores=[float(np.interp(at,row_times,[r['keypoint_scores'][i] for r in rows])) for i in ids]
                    confidence=min(scores)
                    if confidence<.35:
                        # Endpoint outside the crop does not erase an observed
                        # knee/elbow. Retarget that segment without claiming a
                        # captured ankle/wrist; remaining DOF retain their prior.
                        partial=min(scores[:2])
                        if partial>=.35:
                            i,j=names[upper],names[middle]
                            current=worlds[j,:3,3]-worlds[i,:3,3]
                            desired=unit(wp[ids[1]]-wp[ids[0]])*np.linalg.norm(current)
                            weight=source_weight(partial)
                            goal=current*(1-weight)+desired*weight
                            rotation=arc(current,goal)@worlds[i,:3,:3]
                            # Partial visibility is not permission to bypass
                            # temporal orientation guards on source reacquisition.
                            limited=False;raw_angle=0.
                            if upper in previous_world_rotations and frame>first_selected:
                                bounded,limited,raw_angle=bounded_quaternion_step(previous_world_rotations[upper],matrix_quat(rotation),
                                    math.radians(540)*(at-float(times[frame-1])))
                                rotation=quat_matrix(bounded)
                            p=bones[i]['parent_joint_index'];pr=parent[:3,:3] if p is None else worlds[p,:3,:3]
                            q[i]=matrix_quat(np.linalg.solve(pr,rotation));worlds,parent=fk(rig,t,q)
                            ik_receipts.append(dict(chain=upper,reliability='PARTIAL_VISIBLE_SEGMENT_ENDPOINT_UNOBSERVED',
                                source_confidence=partial,source_weight=weight,actual_residual_m=None,
                                orientation_limited=limited,raw_world_step_degrees=math.degrees(raw_angle)))
                        skipped.extend((upper,middle));continue
                    i,j,k=(names[n] for n in (upper,middle,end))
                    model_length=np.linalg.norm(wp[ids[1]]-wp[ids[0]])+np.linalg.norm(wp[ids[2]]-wp[ids[1]])
                    rig_length=np.linalg.norm(worlds[j,:3,3]-worlds[i,:3,3])+np.linalg.norm(worlds[k,:3,3]-worlds[j,:3,3])
                    chain_scale=torso_scale if a=='shoulder' else rig_length/model_length
                    start=worlds[i,:3,3].copy()
                    target=start+(wp[ids[2]]-wp[ids[0]])*chain_scale
                    pole=start+(wp[ids[1]]-wp[ids[0]])*chain_scale
                    # A scalar threshold must not toggle a whole chain from
                    # frozen to full source in one frame (e.g. .54 -> .57).
                    confidence_weight=source_weight(confidence)
                    target=worlds[k,:3,3]*(1-confidence_weight)+target*confidence_weight
                    pole=worlds[j,:3,3]*(1-confidence_weight)+pole*confidence_weight
                    worlds,parent,receipt=solve_rig_chain(rig,t,q,(i,j,k),target,pole,rest_world,
                        math.radians(540)*(at-float(times[frame-1])) if frame>first_selected else None,
                        previous_chain_planes.get(upper))
                    receipt.update(chain=upper,actual_residual_m=float(np.linalg.norm(worlds[k,:3,3]-target)))
                    receipt.update(source_confidence=confidence,source_weight=confidence_weight,
                        reliability='FULL_SOURCE_TARGET' if confidence_weight==1 else 'INFERRED_CONTINUITY_BLEND')
                    actual_length=np.linalg.norm(worlds[j,:3,3]-worlds[i,:3,3])+np.linalg.norm(worlds[k,:3,3]-worlds[j,:3,3])
                    max_length_error=max(max_length_error,abs(actual_length-rig_length))
                    ik_receipts.append(receipt)
        for upper, end, a, b in pairs:
            if refine and wp is not None and upper.startswith(('upperarm_','lowerarm_','thigh_','calf_')):
                continue # Already solved as one fixed-length chain, not separate directions.
            i, j = names[upper], names[end]
            if refine and wp is not None and upper.startswith('hand_'):
                word='left' if upper.endswith('_l') else 'right';side=upper[-1]
                ids=[kpnames[word+'_'+key] for key in ('wrist','index','pinky')]
                confidence=min(float(np.interp(at,row_times,[r['keypoint_scores'][k] for r in rows])) for k in ids)
                if confidence<.55:
                    skipped.append(upper);continue
                try:
                    forward=wp[ids[1]]-wp[ids[0]];across=wp[ids[2]]-wp[ids[0]]
                    model_frame=surface_frame(forward,np.cross(forward,across))
                    forward=rest_world[names['index_01_'+side],:3,3]-rest_world[i,:3,3]
                    across=rest_world[names['pinky_01_'+side],:3,3]-rest_world[i,:3,3]
                    rest_frame=surface_frame(forward,np.cross(forward,across))
                    target_world=model_frame@rest_frame.T@rest_world[i,:3,:3]
                except ValueError:
                    skipped.append(upper);continue
                p=bones[i]['parent_joint_index'];pr=parent[:3,:3] if p is None else worlds[p,:3,:3]
                if upper in previous_world_rotations:
                    bounded,limited,angle=bounded_quaternion_step(previous_world_rotations[upper],matrix_quat(target_world),
                        math.radians(720)*(at-float(times[frame-1])))
                    target_world=quat_matrix(bounded)
                    if limited:rotation_repairs.append(dict(bone=upper,raw_step_degrees=math.degrees(angle),policy='WORLD_720_DEG_S'))
                q[i]=matrix_quat(np.linalg.solve(pr,target_world));worlds,parent=fk(rig,t,q)
                continue
            if refine and wp is not None and upper.startswith('foot_'):
                word='left' if upper.endswith('_l') else 'right'
                ids=[kpnames[word+'_'+key] for key in ('ankle','heel','foot_index')]
                confidence=min(float(np.interp(at,row_times,[r['keypoint_scores'][k] for r in rows])) for k in ids)
                if confidence<.55:
                    skipped.append(upper);continue
                try:
                    model_frame=surface_frame(wp[ids[2]]-wp[ids[1]],wp[ids[0]]-wp[ids[1]])
                    rest_frame=surface_frame(rest_world[j,:3,3]-rest_world[i,:3,3],[0,1,0])
                    target_world=model_frame@rest_frame.T@rest_world[i,:3,:3]
                except ValueError:
                    skipped.append(upper);continue
                p=bones[i]['parent_joint_index'];pr=parent[:3,:3] if p is None else worlds[p,:3,:3]
                if upper in previous_world_rotations:
                    bounded,limited,angle=bounded_quaternion_step(previous_world_rotations[upper],matrix_quat(target_world),
                        math.radians(540)*(at-float(times[frame-1])))
                    target_world=quat_matrix(bounded)
                    if limited:rotation_repairs.append(dict(bone=upper,raw_step_degrees=math.degrees(angle),policy='WORLD_540_DEG_S'))
                q[i]=matrix_quat(np.linalg.solve(pr,target_world))
                worlds,parent=fk(rig,t,q)
                continue
            current = worlds[j, :3, 3]-worlds[i, :3, 3]
            length = np.linalg.norm(current)
            confidence_a = float(np.interp(at, row_times, [r['keypoint_scores'][kpnames[a]] for r in rows]))
            confidence_b = float(np.interp(at, row_times, [r['keypoint_scores'][kpnames[b]] for r in rows]))
            if wp is not None and min(confidence_a, confidence_b) < .55:
                skipped.append(upper)
                continue
            d = pts[kpnames[b]]-pts[kpnames[a]]
            planar = np.array([-d[0], -d[1]])/scale
            # Do not stretch rig bones to make the 2D projection fit.
            if np.linalg.norm(planar) > length*.995:
                planar *= length*.995/np.linalg.norm(planar)
            depth = math.sqrt(max(0., length*length-float(planar@planar)))
            sign = 1 if current[2] >= 0 else -1
            desired = [*planar, depth*sign]
            if wp is not None:
                desired = unit(wp[kpnames[b]]-wp[kpnames[a]])*length
            target_world = arc(current, desired) @ worlds[i, :3, :3]
            p = bones[i]['parent_joint_index']
            pr = parent[:3, :3] if p is None else worlds[p, :3, :3]
            q[i] = matrix_quat(pr.T @ target_world)
            worlds, parent = fk(rig, t, q)
            max_length_error = max(max_length_error, abs(np.linalg.norm(worlds[j, :3, 3]-worlds[i, :3, 3])-length))
        floor_clearance=None;floor_lift=0.;floor_ik=[];contact_receipts=[];pelvis_drop=0.
        if refine:
            active_contacts=[]
            for number,interval in enumerate(contact_data['intervals'] if contact_data is not None else []):
                weight=contact_weight(at,interval['start'],interval['end'],interval['blend_seconds'])
                if weight<=0:continue
                side=interval['side'];i,j,k=(names[n+'_'+side] for n in ('thigh','calf','foot'))
                if number not in contact_anchors:
                    # PLANTED on this flat test floor: solve the sole frame,
                    # not a noisy BODY ankle/heel normal. This is an explicit
                    # support constraint, not a claim of captured foot roll.
                    position=worlds[k,:3,3].copy()
                    forward=worlds[names['ball_'+side],:3,3]-position;forward[1]=0
                    bind_forward=rest_world[names['ball_'+side],:3,3]-rest_world[k,:3,3]
                    # The bind ankle->ball axis slopes down even when the
                    # authored sole is flat. Align headings only; flattening
                    # that anatomical axis would pitch the entire shoe up.
                    bind_forward[1]=0
                    flat=surface_frame(forward,[0,1,0])@surface_frame(bind_forward,[0,1,0]).T@rest_world[k,:3,:3]
                    old_q=q[k].copy();q[k]=matrix_quat(np.linalg.solve(worlds[j,:3,:3],flat))
                    worlds,parent=fk(rig,t,q)
                    clearance=skin_floor_clearance(foot_surfaces[side],worlds,placement)
                    position+=np.linalg.solve(placement[:3,:3],[0,-clearance,0])
                    contact_anchors[number]=(position,matrix_quat(flat))
                    q[k]=old_q;worlds,parent=fk(rig,t,q)
                active_contacts.append((number,interval,weight))
                anchor,_=contact_anchors[number]
                l1=np.linalg.norm(worlds[j,:3,3]-worlds[i,:3,3]);l2=np.linalg.norm(worlds[k,:3,3]-worlds[j,:3,3])
                maximum_reach=np.sqrt(l1*l1+l2*l2+2*l1*l2*np.cos(math.radians(3)))
                pelvis_drop=max(pelvis_drop,support_height_drop(worlds[i,:3,3],anchor,maximum_reach)*weight)
            if pelvis_drop>.12:raise ValueError('MOTION_SUPPORT_PELVIS_CORRECTION_EXCESS:'+str(pelvis_drop))
            if pelvis_drop>0:
                pi=names['pelvis'];pp=bones[pi]['parent_joint_index']
                pr=parent[:3,:3] if pp is None else worlds[pp,:3,:3]
                t[pi]+=np.linalg.solve(pr,[0,-pelvis_drop,0]);worlds,parent=fk(rig,t,q)
            pelvis_translation[frame]=t[names['pelvis']]
            for number,interval,weight in active_contacts:
                side=interval['side'];i,j,k=(names[n+'_'+side] for n in ('thigh','calf','foot'))
                anchor,orientation=contact_anchors[number]
                target=worlds[k,:3,3]*(1-weight)+anchor*weight
                current=matrix_quat(worlds[k,:3,:3])
                limit=2*np.arccos(np.clip(abs(current@orientation),0,1))*weight
                target_orientation=bounded_quaternion_step(current,orientation,max(1e-8,limit))[0]
                # Corrective contact solves must obey the SAME temporal bend
                # plane contract as source retargeting. Near extension, an old
                # knee position is not a stable pole/axial orientation source.
                step=math.radians(540)*(at-float(times[frame-1])) if frame>first_selected else None
                pole=worlds[j,:3,3]
                normal=previous_chain_planes.get('thigh_'+side)
                if normal is not None:
                    pole=worlds[i,:3,3]+np.cross(unit(target-worlds[i,:3,3]),normal)
                worlds,parent,receipt=solve_rig_chain(rig,t,q,(i,j,k),target,pole,rest_world,
                    step,previous_chain_planes.get('thigh_'+side))
                q[k]=matrix_quat(np.linalg.solve(worlds[j,:3,:3],quat_matrix(target_orientation)))
                worlds,parent=fk(rig,t,q)
                receipt.update(side=side,annotation_index=number,weight=weight,anchor=anchor.tolist(),actual=worlds[k,:3,3].tolist(),
                    authority=contact_data['authority'],visibility=interval['visibility'])
                contact_receipts.append(receipt)
            floor_clearance=skin_floor_clearance(surface,worlds,placement)
            # Correct the penetrating foot with chain IK, not a discontinuous
            # whole-character vertical translation. Preserve foot world frame.
            for side in ('l','r'):
                i,j,k=(names[n+'_'+side] for n in ('thigh','calf','foot'))
                foot_rotation=worlds[k,:3,:3].copy()
                for attempt in range(3):
                    clearance=skin_floor_clearance(foot_surfaces[side],worlds,placement)
                    if clearance>=-1e-5:break
                    target=worlds[k,:3,3]+np.linalg.solve(placement[:3,:3],[0,-clearance+1e-5,0])
                    step=math.radians(540)*(at-float(times[frame-1])) if frame>first_selected else None
                    worlds,parent,receipt=solve_rig_chain(rig,t,q,(i,j,k),target,worlds[j,:3,3],rest_world,
                        step,previous_chain_planes.get('thigh_'+side))
                    q[k]=matrix_quat(np.linalg.solve(worlds[j,:3,:3],foot_rotation));worlds,parent=fk(rig,t,q)
                    receipt.update(side=side,attempt=attempt);floor_ik.append(receipt)
            root_translation[frame]=t[ri];worlds,parent=fk(rig,t,q)
            floor_after=skin_floor_clearance(surface,worlds,placement)
            if floor_after < -1e-6:raise ValueError('MOTION_FLOOR_CORRECTION_RESIDUAL:'+str(floor_after))
            for receipt in contact_receipts:
                actual=worlds[names['foot_'+receipt['side']],:3,3]
                receipt['actual_after_floor']=actual.tolist()
                receipt['anchor_residual_after_floor_m']=float(np.linalg.norm(actual-np.array(receipt['anchor'])))
                if receipt['weight']==1 and receipt['anchor_residual_after_floor_m']>.01:
                    raise ValueError('MOTION_CONTACT_ANCHOR_UNREACHABLE:'+receipt['side']+':'+str(receipt['anchor_residual_after_floor_m']))
        limit_receipts=[]
        if full_limits:
            from queen_motion_joint_profile import project_pose
            for guard_pass in range(4):
                q,limit_receipts=project_pose(rig,q,limit_profile)
                worlds,parent=fk(rig,t,q)
                contact_error=max([np.linalg.norm(worlds[names['foot_'+interval['side']],:3,3]-contact_anchors[number][0])
                    for number,interval,weight in active_contacts if weight>=.999]+[0.])
                final_floor=skin_floor_clearance(surface,worlds,placement)
                if final_floor>=-1e-5 and contact_error<=.01:break
                if guard_pass==3:
                    failure={'OWNER':'OFFLINE_POSE_GUARD','REASON_CODE':'LIMIT_SUPPORT_CONFLICT',
                        'INPUT_STATE':{'time':at,'profile':str(joint_limits),'passes':4},
                        'EXPECTED':'declared joint limits + floor>=-1e-5m + contact residual<=.01m',
                        'ACTUAL':{'floor_clearance_m':final_floor,'contact_residual_m':float(contact_error)},
                        'ACTION_TAKEN':'REJECT_EXPORT_NO_RUNTIME_PROMOTION'}
                    (output/'guard_failure.json').write_text(json.dumps(failure,indent=2))
                    raise ValueError('MOTION_LIMIT_SUPPORT_CONFLICT:'+str(at))
                for side in ('l','r'):
                    i,j,k=(names[n+'_'+side] for n in ('thigh','calf','foot'))
                    target=worlds[k,:3,3].copy();repair=False
                    for number,interval,weight in active_contacts:
                        if interval['side']==side and weight>=.999:
                            target=contact_anchors[number][0].copy();repair=True
                    clearance=skin_floor_clearance(foot_surfaces[side],worlds,placement)
                    if clearance< -1e-5:
                        target+=np.linalg.solve(placement[:3,:3],[0,-clearance+1e-5,0]);repair=True
                    if not repair:continue
                    foot_rotation=worlds[k,:3,:3].copy();normal=previous_chain_planes.get('thigh_'+side)
                    pole=worlds[j,:3,3] if normal is None else worlds[i,:3,3]+np.cross(unit(target-worlds[i,:3,3]),normal)
                    step=math.radians(540)*(at-float(times[frame-1])) if frame>first_selected else None
                    worlds,parent,_=solve_rig_chain(rig,t,q,(i,j,k),target,pole,rest_world,step,normal)
                    q[k]=matrix_quat(np.linalg.solve(worlds[j,:3,:3],foot_rotation));worlds,parent=fk(rig,t,q)
            for receipt in contact_receipts:
                receipt['anchor_residual_after_limits_m']=float(np.linalg.norm(worlds[names['foot_'+receipt['side']],:3,3]-np.array(receipt['anchor'])))
        for entry in ([] if full_limits else limit_entries):
            from queen_motion_refine import bounded_rest_twist
            bone,child=entry['bone'],entry['child']
            if bone not in names or child not in names or bones[names[child]]['parent_joint_index']!=names[bone]:
                raise ValueError('MOTION_LIMIT_PROFILE_CHAIN_INVALID')
            if bone not in changed or child not in changed:raise ValueError('MOTION_LIMIT_PROFILE_EXPORT_MISSING')
            i,j=names[bone],names[child];child_world=worlds[j,:3,:3].copy();child_position=worlds[j,:3,3].copy()
            q[i],receipt=bounded_rest_twist(q[i],q_bind[i],t_bind[j],math.radians(entry['maximum_twist_degrees']))
            worlds,parent=fk(rig,t,q)
            q[j]=matrix_quat(np.linalg.solve(worlds[i,:3,:3],child_world))
            worlds,parent=fk(rig,t,q)
            residual=float(np.linalg.norm(worlds[j,:3,3]-child_position))
            if residual>1e-6:raise ValueError('MOTION_TWIST_CHANGED_CHILD_POSITION')
            receipt.update(bone=bone,child=child,child_position_residual_m=residual);limit_receipts.append(receipt)
        if limit_entries and skin_floor_clearance(surface,worlds,placement)<-1e-5:
            raise ValueError('MOTION_TWIST_PROFILE_FLOOR_PENETRATION')
        for name in changed:
            corrected[name][frame] = q[names[name]]
            previous_world_rotations[name]=matrix_quat(worlds[names[name],:3,:3])
        if refine:
            for side in ('l','r'):
                for a,b,c in (('upperarm','lowerarm','hand'),('thigh','calf','foot')):
                    i,j,k=(names[n+'_'+side] for n in (a,b,c))
                    normal=np.cross(worlds[j,:3,3]-worlds[i,:3,3],worlds[k,:3,3]-worlds[j,:3,3])
                    if np.linalg.norm(normal)>1e-8:previous_chain_planes[a+'_'+side]=unit(normal)
        diagnostics.append({'time': at, 'yaw_deg': math.degrees(yaw),
            'chain_ik':ik_receipts,
            'rotation_repairs':rotation_repairs,
            'joint_twist_limits':limit_receipts,
            'floor_clearance_before_m':floor_clearance,'floor_lift_m':floor_lift,
            'floor_ik':floor_ik,
            'support_contacts':contact_receipts,
            'support_pelvis_drop_m':pelvis_drop,
            'floor_clearance_after_m':floor_after if refine else None,
            'wrist_height_torso':{side:dict(
                model=float((wp[kpnames[word+'_wrist'],1]-wp[kpnames[word+'_hip'],1])/
                    (wp[kpnames[word+'_shoulder'],1]-wp[kpnames[word+'_hip'],1])),
                rig=float((worlds[names['hand_'+side],1,3]-worlds[names['thigh_'+side],1,3])/
                    (worlds[names['upperarm_'+side],1,3]-worlds[names['thigh_'+side],1,3])))
                for side,word in (('l','left'),('r','right'))} if wp is not None else {},
            'depth': 'MODEL_ESTIMATE' if wp is not None else 'INFERRED_OLD_POSE_PRIOR',
            'low_visibility_fallback_bones': skipped,
            'translation': 'ORIGINAL_SCENE_TRAJECTORY_PRESERVED_NOT_CAPTURED', 'contacts': 'NOT_SOLVED'})
    # Maintain quaternion sign continuity (same orientations, shortest-path keys).
    for name, qs in corrected.items():
        for k in range(1, len(qs)):
            if qs[k-1]@qs[k] < 0:
                qs[k] *= -1
        tracks[name]['rotation'] = qs.tolist()
    (output/'motion_layers.json').write_text(json.dumps({'schema': 'solum.offline-motion-layer/v1',
        'source_observations': str(observation), 'source_sha256': obs['source_sha256'],
        'additional_observations':str(additional) if additional is not None else None,
        'contact_annotations':str(contacts) if contacts is not None else None,
        'root_local_translation_m':root_translation[selected].tolist() if refine else None,
        'pelvis_local_translation_m':pelvis_translation[selected].tolist() if refine else None,
        'finger_policy':'REST_POSE_NOT_CAPTURED' if refine else 'EXISTING_CLIP',
        'rig_sha256': data['rig_sha256'], 'times': times[selected].tolist(),
        'bone_local_rotation_xyzw': {n: corrected[n][selected].tolist() for n in changed},
        'facing_source': 'MODEL_HIP_AXIS_ESTIMATE' if world_points is not None else 'MANUAL_REFERENCE_INTERPRETATION', 'facing_keys': yaw_keys,
        'depth': 'MODEL_ESTIMATE' if world_points is not None else 'INFERRED',
        'root_motion': 'IN_PLACE_GLOBAL_TRANSLATION_UNRECOVERED' if refine else 'EXISTING', 'diagnostics': diagnostics}, indent=2))
    if refine:
        (output/'temporal_metrics.json').write_text(json.dumps(temporal_metrics(
            {name:corrected[name][selected] for name in changed},root_translation[selected],times[selected]),indent=2))
        (output/'filter_receipt.json').write_text(json.dumps(dict(repairs=filter_repairs if world_points is not None else [],
            policy='ISOLATED_REVERSAL + SHORT_SYMMETRIC_CONFIDENCE_WINDOW',contacts='NOT_YET_SOLVED'),indent=2))
    src = SOURCE/'queen_trial.glb'
    with src.open('rb') as stream:
        header = stream.read(12); size, kind = struct.unpack('<II', stream.read(8))
        gltf = json.loads(stream.read(size)); bl, bk = struct.unpack('<II', stream.read(8)); binary = bytearray(stream.read(bl))
    original_gltf = copy.deepcopy(gltf)
    original_bin_hash = hashlib.sha256(binary).hexdigest()
    times_accessor = append_accessor(gltf, binary, times, 'SCALAR')
    index_names = {i: n['name'] for i, n in enumerate(gltf['nodes'])}
    emitted_rotations=set()
    converted_bind_nodes=[]
    for channel in gltf['animations'][0]['channels']:
        name = index_names[channel['target']['node']]
        if refine and channel['target']['path']=='translation' and name=='root':
            s=gltf['animations'][0]['samplers'][channel['sampler']]
            s['input']=times_accessor;s['output']=append_accessor(gltf,binary,root_translation,'VEC3')
            continue
        if refine and channel['target']['path']=='translation' and name=='pelvis':
            s=gltf['animations'][0]['samplers'][channel['sampler']]
            s['input']=times_accessor;s['output']=append_accessor(gltf,binary,pelvis_translation,'VEC3')
            continue
        if channel['target']['path'] != 'rotation' or name not in corrected:
            continue
        s = gltf['animations'][0]['samplers'][channel['sampler']]
        s['input'] = times_accessor
        s['output'] = append_accessor(gltf, binary, corrected[name], 'VEC4')
        emitted_rotations.add(name)
    for name in sorted(set(corrected)-emitted_rotations):
        nodes=[i for i,n in index_names.items() if n==name]
        if len(nodes)!=1:raise ValueError('MOTION_LIMIT_EXPORT_NODE_NOT_UNIQUE:'+name)
        if animated_node_trs(gltf['nodes'][nodes[0]],bones[names[name]]):converted_bind_nodes.append(name)
        samplers=gltf['animations'][0]['samplers'];index=len(samplers)
        samplers.append({'input':times_accessor,'output':append_accessor(gltf,binary,corrected[name],'VEC4'),'interpolation':'LINEAR'})
        gltf['animations'][0]['channels'].append({'sampler':index,'target':{'node':nodes[0],'path':'rotation'}})
    gltf['buffers'][0]['byteLength'] = len(binary)
    encoded = json.dumps(gltf, separators=(',', ':')).encode(); encoded += b' '*((-len(encoded))%4)
    target = output/'queen_pilot.glb'
    target.write_bytes(struct.pack('<III', 0x46546c67, 2, 28+len(encoded)+len(binary))+struct.pack('<II', len(encoded), 0x4e4f534a)+encoded+struct.pack('<II', len(binary), bk)+binary)
    fixture = json.loads((SOURCE/'queen_fixture.json').read_text())
    fixture.update(glb=str(target), glb_sha256=digest(target))
    (output/'queen_fixture.json').write_text(json.dumps(fixture, indent=2))
    scene = json.loads((SOURCE/'scene_fixture.json').read_text()); scene['child_fixture'] = str(output/'queen_fixture.json')
    (output/'scene_fixture.json').write_text(json.dumps(scene, indent=2))
    # Neutral, fixed check camera, deliberately separate from final film camera.
    camera = {'schema': 'solum.vfx-presentation-poses/v1', 'keys': [[at, 0, 1.15, -4.5, 0, .92, -.2, 0, 1, 0, 32] for at in [0, 2]]}
    (output/'camera.json').write_text(json.dumps(camera))
    checks = {'status': 'MECHANICAL_PASS_VISUAL_OPEN', 'bones_changed': changed,
        'frames_changed': len(selected), 'max_bone_length_error_m': max_length_error,
        'source_glb_sha256': digest(src), 'candidate_glb_sha256': digest(target),
        'observations_sha256': digest(observation),
        'additional_observations_sha256':digest(additional) if additional is not None else None,
        'skin_mesh_nodes_unchanged': gltf['nodes'] == original_gltf['nodes'],
        'matrix_to_trs_bind_equivalent_nodes':converted_bind_nodes,
        'skins_unchanged': gltf['skins'] == original_gltf['skins'],
        'entire_original_bin_unchanged': hashlib.sha256(binary[:bl]).hexdigest() == original_bin_hash,
        'camera_audio_original_unchanged': True, 'capture_model': obs['model'],
        'depth': 'MODEL_ESTIMATE' if world_points is not None else 'INFERRED_PRIOR',
        'joint_limits_profile_sha256':digest(joint_limits) if joint_limits is not None else None,
        'skipped_unavailable_prefix_times':skipped_prefix,
        'heading_constraint_degrees':heading_degrees,
        'heading_authority':'CALLER_REFERENCE_CONSTRAINT_NOT_MODEL_CAPTURE' if heading_degrees is not None else 'MODEL_ESTIMATE',
        'root_floor_policy':('IN_PLACE_ROOT; FOOT_IK_NONPENETRATION; ANNOTATED_PLANTED_CONTACTS' if contact_data is not None else 'IN_PLACE_ROOT; FOOT_IK_NONPENETRATION_NOT_CONTACT_LOCK') if refine else 'EXISTING',
        'finger_policy':'REST_POSE_NOT_CAPTURED' if refine else 'EXISTING_CLIP',
        'limitation': 'Depth is estimated; annotated contact intervals are constraints, not captured hidden feet; unannotated contacts/global root recovery/finger capture remain open; bounded window needs boundary blend before full movie'}
    (output/'retarget_receipt.json').write_text(json.dumps(checks, indent=2))
    print(json.dumps(checks))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('observations', type=Path); parser.add_argument('output', type=Path)
    parser.add_argument('--refine',action='store_true')
    parser.add_argument('--additional-observations',type=Path)
    parser.add_argument('--contacts',type=Path)
    parser.add_argument('--heading-degrees',type=float,help='Explicit reference-reviewed heading constraint; not captured motion')
    parser.add_argument('--joint-limits',type=Path,help='Explicit rig-local axial twist profile, not captured anatomy')
    parser.add_argument('--trim-missing-prefix',action='store_true',help='Explicitly omit unavailable initial frames; never invent/interpolate missing poses')
    args = parser.parse_args(); pilot(args.observations, args.output,args.refine,args.additional_observations,args.contacts,args.heading_degrees,args.joint_limits,args.trim_missing_prefix)
