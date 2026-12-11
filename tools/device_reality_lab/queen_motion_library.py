"""Offline bind-relative GLB retarget; no mocap inference or pose choreography.

CC0 source library stays immutable. Rest rotations come from inverse binds,
not an animation's first frame. Explicit playback rate/root placement are movie
authoring choices recorded in the receipt; one floor offset preserves motion.
"""
import argparse
import json
import struct
from pathlib import Path
import numpy as np
import queen_motion_pilot as m
from queen_motion_skeleton_video import sample,glb_tracks
from queen_motion_body_repair import export,read_pose
from queen_motion_refine import load_skin_surface,skin_region,skin_floor_clearance,body_frame
from queen_motion_continuation_audit import shot_times


def rotation(matrix):
    u,_,v=np.linalg.svd(matrix[:3,:3]);r=u@v
    if np.linalg.det(r)<0:raise ValueError('RETARGET_REFLECTION')
    return r


def source_sample(track,at,quaternion=False):
    times,values,mode=track
    if mode=='LINEAR':return sample((times,values),at,quaternion)
    i=int(np.clip(np.searchsorted(times,at,side='right')-1,0,len(times)-1))
    if mode=='STEP':return values[i]
    if mode!='CUBICSPLINE':raise ValueError('INTERPOLATION_UNSUPPORTED:'+mode)
    if len(values)!=3*len(times):raise ValueError('CUBIC_SAMPLE_COUNT')
    if i==len(times)-1:result=values[3*i+1]
    else:
        dt=float(times[i+1]-times[i]);u=float(np.clip((at-times[i])/dt,0,1))
        result=(2*u**3-3*u*u+1)*values[3*i+1]+(u**3-2*u*u+u)*dt*values[3*i+2]+(-2*u**3+3*u*u)*values[3*(i+1)+1]+(u**3-u*u)*dt*values[3*(i+1)]
    return m.unit(result) if quaternion else result


def anatomical_frame(axis,forward):
    axis=m.unit(axis);normal=forward-axis*np.dot(forward,axis)
    if np.linalg.norm(normal)<1e-6:
        helper=np.eye(3)[np.argmin(np.abs(axis))];normal=helper-axis*np.dot(helper,axis)
    normal=m.unit(normal)
    return np.column_stack((axis,np.cross(normal,axis),normal))


def rest_relative_offset(source_rest,target_rest,alignment):
    """Transport motion, not non-homologous clavicle rest geometry.

    With source at rest, alignment @ source_rest @ offset == target_rest.
    Source motion remains live; this is not a frozen target-clavicle override.
    """
    return source_rest.T@alignment.T@target_rest


def playback_clock(at,start,period,cycles,speed):
    if not np.isfinite(speed) or not .5<=speed<=2:raise ValueError('AUTHORING_PLAYBACK_SPEED_BOUND')
    return start+(at*speed%period if cycles>1 else at*speed)


def retarget_local_pose(source_pose,source_rest,target_rest,source_from_target):
    """Transport a joint's motion delta, retaining target hand/finger anatomy."""
    delta=source_rest.T@source_pose
    return target_rest@source_from_target.T@delta@source_from_target


def hand_joint(name):
    return name.startswith(('hand_','thumb_','index_','middle_','ring_','pinky_'))


def playback_tail_guard(translations,rotations,times):
    """One explicit diagnostic endpoint hold; no change to sampled motion.

    Filament repeats a clip at t==duration. Native capture starts at 1/60,
    so an N-frame proof ends at N/60 and must not wrap at that timestamp.
    Opt-in only: do not silently change production looping clip periods.
    """
    return (np.concatenate((translations,translations[-1:])),
            np.concatenate((rotations,rotations[-1:])),np.append(times,times[-1]+1/30))


def walk_displacement(feet,times,forward):
    """Infer pace from lower backward-moving ankles in an in-place walk.

    All joint rotations stay intact. This is authored world placement derived
    from stride, NOT recovered root motion or a claim of perfect foot locking.
    A standing/unknown source cannot silently receive a default walk speed.
    """
    feet=np.asarray(feet,dtype=float);times=np.asarray(times,dtype=float)
    if feet.shape!=(len(times),2,3) or len(times)<3 or not np.isfinite(feet).all() or not np.isfinite(times).all() or np.any(np.diff(times)<=0):
        raise ValueError('WALK_STRIDE_INPUT_INVALID')
    forward=m.unit(np.asarray(forward)*[1,0,1]);dt=np.diff(times)
    velocity=np.diff(feet,axis=0)/dt[:,None,None]
    height=(feet[1:,:,1]+feet[:-1,:,1])*.5
    low=height-height.min(axis=1)[:,None]<.015
    backwards=-np.einsum('nsi,i->ns',velocity,forward)
    selected=low&(np.abs(velocity[:,:,1])<.15)&(backwards>.02)
    candidates=backwards[selected]
    if len(candidates)<max(4,len(times)//10):raise ValueError('WALK_NO_OBSERVABLE_BACKWARD_STANCE')
    speed=float(np.median(candidates))
    if not 0<speed<=3:raise ValueError('WALK_PACE_OUTSIDE_WALK_CONTRACT')
    path=(times-times[0])[:,None]*forward[None,:]*speed
    residual=np.linalg.norm((velocity+forward*speed)[selected][:,[0,2]],axis=1)
    return path,dict(authority='INFERRED_FROM_LOWER_BACKWARD_ANKLE_VELOCITY_NOT_CAPTURED_ROOT',
        speed_m_s=speed,stance_candidate_count=int(selected.sum()),
        forward_world=forward.tolist(),displacement_m=path[-1].tolist(),
        stance_horizontal_speed_residual_p50_m_s=float(np.median(residual)),
        foot_lock='NOT_APPLIED_NO_LIMB_POSE_CORRECTIONS')


class Library:
    def __init__(self,path):
        self.path=path
        self.provenance={'license':'CC0;Mesh2Motion/mesh2motion-app LICENSE-CC0.MD'}
        self.authority='SOURCE_GLB_WORLD_POSITIONS'
        self._tracks={}
        with path.open('rb') as f:
            if struct.unpack('<III',f.read(12))[:2]!=(0x46546c67,2):raise ValueError('GLB_HEADER')
            size,_=struct.unpack('<II',f.read(8));self.doc=json.loads(f.read(size))
            size,_=struct.unpack('<II',f.read(8));self.binary=f.read(size)
        self.nodes=self.doc['nodes'];self.names={n['name']:i for i,n in enumerate(self.nodes)}
        self.parents={child:i for i,n in enumerate(self.nodes) for child in n.get('children',[])}
        if len(self.names)!=len(self.nodes):raise ValueError('NONUNIQUE_NAMES')
        self.animations={a['name']:a for a in self.doc['animations']}
        skin=self.doc['skins'][0];mesh=[i for i,n in enumerate(self.nodes) if n.get('skin')==0]
        if len(mesh)!=1:raise ValueError('SKIN_NOT_UNIQUE')
        default=self.world({})
        ib=self.accessor(skin['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1)
        self.rest={i:default[mesh[0]]@np.linalg.inv(matrix) for i,matrix in zip(skin['joints'],ib)}

    def accessor(self,index):
        a=self.doc['accessors'][index];v=self.doc['bufferViews'][a['bufferView']]
        if a['componentType']!=5126 or a.get('sparse'):raise ValueError('ACCESSOR_UNSUPPORTED')
        width={'SCALAR':1,'VEC3':3,'VEC4':4,'MAT4':16}[a['type']]
        return np.ndarray((a['count'],width),dtype='<f4',buffer=self.binary,
            offset=v.get('byteOffset',0)+a.get('byteOffset',0),strides=(v.get('byteStride',width*4),4)).copy()

    def tracks(self,name):
        animation=self.animations[name];tracks={}
        for c in animation['channels']:
            s=animation['samplers'][c['sampler']]
            mode=s.get('interpolation','LINEAR')
            if mode not in ('LINEAR','STEP','CUBICSPLINE'):raise ValueError('INTERPOLATION_UNSUPPORTED')
            tracks[c['target']['node'],c['target']['path']]=(self.accessor(s['input'])[:,0],self.accessor(s['output']),mode)
        return tracks

    def world(self,values):
        result={}
        def visit(i):
            if i in result:return result[i]
            node=self.nodes[i]
            if 'matrix' in node:
                if any(k[0]==i for k in values):raise ValueError('ANIMATED_MATRIX')
                local=np.array(node['matrix']).reshape(4,4,order='F')
            else:
                local=np.eye(4)
                local[:3,:3]=m.quat_matrix(values.get((i,'rotation'),node.get('rotation',[0,0,0,1])))*np.array(values.get((i,'scale'),node.get('scale',[1,1,1])))[None,:]
                local[:3,3]=values.get((i,'translation'),node.get('translation',[0,0,0]))
            result[i]=(visit(self.parents[i]) if i in self.parents else np.eye(4))@local
            return result[i]
        for i in range(len(self.nodes)):visit(i)
        return result

    def time_range(self,name):
        tracks=self._tracks.setdefault(name,self.tracks(name))
        return min(float(t[0]) for t,v,mode in tracks.values()),max(float(t[-1]) for t,v,mode in tracks.values())

    def sample_world(self,name,at):
        if name not in self._tracks:self.time_range(name)
        return self.world({key:source_sample(track,at,key[1]=='rotation') for key,track in self._tracks[name].items()})


class EvaluatedLibrary:
    """Offline source-evaluator boundary: solved bones, no MMD approximation here.

    PMX bind/IK/Bezier are owned by the recorded evaluator. This adapter consumes
    its Y-up world matrices and feeds the SAME bind-relative Queen retarget.
    """
    def __init__(self,path):
        self.path=Path(path);meta=json.loads(self.path.with_suffix('.json').read_text())
        data=np.load(self.path,allow_pickle=False)
        self.times=data['times'];world=data['world'];rest=data['rest']
        if len(self.times)<2 or not np.isfinite(self.times).all() or np.any(np.diff(self.times)<=0):
            raise ValueError('EVALUATED_TIME_INVALID')
        count=len(meta['bones'])
        if world.shape!=(len(self.times),count,4,4) or rest.shape!=(count,4,4) or not np.isfinite(world).all() or not np.isfinite(rest).all():
            raise ValueError('EVALUATED_MATRIX_INVALID')
        self.names={b['name']:i for i,b in enumerate(meta['bones'])}
        if len(self.names)!=count:raise ValueError('EVALUATED_NAMES_NOT_UNIQUE')
        self.names.update({alias:self.names[name] for alias,name in meta['canonical_aliases'].items()})
        self.parents={i:b['parent'] for i,b in enumerate(meta['bones']) if b['parent'] is not None}
        self.rest={i:r for i,r in enumerate(rest)};self.clip=meta['clip']
        self.provenance=meta['provenance'];self._world=world
        self.provenance={**self.provenance,'evaluated_metadata_sha256':m.digest(self.path.with_suffix('.json'))}
        self.authority='EVALUATED_PMX_VMD_WORLD_POSITIONS_BLENDER_IK_NOT_NATIVE_MMD_PROOF'
        self._q=np.array([[m.matrix_quat(rotation(matrix)) for matrix in frame] for frame in world])

    def time_range(self,name):
        if name!=self.clip:raise ValueError('EVALUATED_CLIP_UNKNOWN')
        return float(self.times[0]),float(self.times[-1])

    def sample_world(self,name,at):
        start,end=self.time_range(name)
        if not np.isfinite(at) or at<start-1e-7 or at>end+1e-7:raise ValueError('EVALUATED_TIME_OUT_OF_RANGE')
        i=int(np.argmin(abs(self.times-at)))
        if abs(self.times[i]-at)<1e-7:return {j:v for j,v in enumerate(self._world[i])}
        result={}
        for j in range(len(self.rest)):
            v=np.eye(4);v[:3,:3]=m.quat_matrix(sample((self.times,self._q[:,j]),at,True))
            v[:3,3]=sample((self.times,self._world[:,j,:3,3]),at)
            result[j]=v
        return result


def retarget(library,name,out,seconds=3.,cycles=1,locomotion=False,speed=1.,endpoint_hold=False):
    if out.exists():raise FileExistsError(out)
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig'];bones=rig['bones']
    names={b['name']:i for i,b in enumerate(bones)}
    bt=np.array([b['local_bind_trs']['translation_m'] for b in bones]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in bones])
    bind,ancestor=m.fk(rig,bt,bq);sr=library.rest;sn=library.names
    required=['pelvis','thigh_l','thigh_r','spine_03','foot_l','foot_r']
    if any(n not in sn or sn[n] not in sr for n in required):raise ValueError('SOURCE_BODY_MAPPING_MISSING')
    sb=lambda n:sr[sn[n]][:3,3]
    tb=lambda n:bind[names[n],:3,3]
    # Coordinate conversion is yaw/up, not the different rest spine postures.
    # Aligning pelvis-to-chest would add a spurious whole-body pitch to motion.
    source_frame=body_frame((sb('thigh_r')-sb('thigh_l'))*[1,0,1],np.array([0.,1.,0.]))
    target_frame=body_frame((tb('thigh_r')-tb('thigh_l'))*[1,0,1],np.array([0.,1.,0.]))
    alignment=target_frame@source_frame.T
    def leg(pos):return sum(np.linalg.norm(pos(a)-pos(b)) for a,b in [('thigh_l','calf_l'),('calf_l','foot_l')])
    scale=leg(tb)/leg(sb)
    source_start,source_end=library.time_range(name)
    if cycles not in range(1,9):raise ValueError('REVIEW_CYCLE_BOUND')
    playback_clock(0,0,1,cycles,speed)
    period=min(seconds,source_end-source_start);duration=period*cycles/speed
    if not 0<duration<=15:raise ValueError('REVIEW_DURATION_BOUND')
    count=int(np.floor(duration*60+1e-5))+1;times=np.arange(count)/60
    mapping={i:sn[b['name']] for i,b in enumerate(bones) if b['name'] in sn and sn[b['name']] in sr}
    # T-pose versus A-pose is not motion. Map anatomical segment frames first;
    # plain world bind deltas retain the entire rest shoulder/elbow discrepancy.
    preferred={'root':'pelvis','pelvis':'spine_01','spine_01':'spine_02','spine_02':'spine_03',
        'spine_03':'neck_01','neck_01':'head'}
    for s in ('l','r'):
        for a,b in [('clavicle','upperarm'),('upperarm','lowerarm'),('lowerarm','hand'),('hand','middle_01'),('thigh','calf'),('calf','foot'),('foot','ball')]:preferred[a+'_'+s]=b+'_'+s
    offsets={}
    for i,j in mapping.items():
        bone_name=bones[i]['name'];child=preferred.get(bone_name)
        if child is None:
            options=[b['name'] for b in bones if b['parent_joint_index']==i and b['name'] in sn and sn[b['name']] in sr]
            child=options[0] if options else None
        if bone_name in ('clavicle_l','clavicle_r') or hand_joint(bone_name):
            # Source scapula/clavicle pivots and rest splay differ from Queen.
            # Absolute segment matching copied ~40deg source backward splay.
            offsets[i]=rest_relative_offset(rotation(sr[j]),rotation(bind[i]),alignment)
        elif child in names and child in sn and sn[child] in sr:
            sf=anatomical_frame(sb(child)-sr[j][:3,3],source_frame[:,2])
            tf=anatomical_frame(tb(child)-bind[i,:3,3],target_frame[:,2])
            offsets[i]=rotation(sr[j]).T@sf@tf.T@rotation(bind[i])
        else:offsets[i]=rotation(sr[j]).T@alignment.T@rotation(bind[i])
    ts=[];qs=[];floor=[];footpaths=[]
    surface=load_skin_surface(m.SOURCE/'queen_trial.glb',rig)
    feet=skin_region(surface,[names[n] for n in ('foot_l','ball_l','foot_r','ball_r')])
    placement=np.array(json.loads((m.SOURCE/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F')
    for frame,at in enumerate(times):
        if frame%120==0:print('LIBRARY_POSE='+name+':'+str(frame)+'/'+str(count),flush=True)
        source_at=playback_clock(at,source_start,period,cycles,speed)
        sw=library.sample_world(name,source_at)
        t=bt.copy();q=bq.copy();world=[]
        for i,b in enumerate(bones):
            p=b['parent_joint_index'];parent=ancestor if p is None else world[p]
            if i in mapping:
                j=mapping[i]
                if hand_joint(b['name']):
                    sp=library.parents[j]
                    source_pose=rotation(sw[sp]).T@rotation(sw[j])
                    source_rest=rotation(sr[sp]).T@rotation(sr[j])
                    q[i]=m.matrix_quat(retarget_local_pose(source_pose,source_rest,m.quat_matrix(bq[i]),offsets[i]))
                else:
                    desired=alignment@rotation(sw[j])@offsets[i]
                    q[i]=m.matrix_quat(np.linalg.solve(rotation(parent),desired))
            if b['name']=='pelvis':
                desired=tb('pelvis')+alignment@(sw[sn['pelvis']][:3,3]-sb('pelvis'))*scale
                t[i]=np.linalg.solve(parent[:3,:3],desired-parent[:3,3])
            local=np.eye(4);local[:3,:3]=m.quat_matrix(q[i])*np.array(b['local_bind_trs']['scale'])[None,:];local[:3,3]=t[i]
            world.append(parent@local)
        world=np.array(world);floor.append(skin_floor_clearance(feet,world,placement))
        footpaths.append(world[[names['foot_l'],names['foot_r']],:3,3].tolist())
        ts.append(t);qs.append(q)
    ts=np.array(ts);qs=np.array(qs)
    root=names['root'];locomotion_receipt=None;path=np.zeros((len(times),3))
    if locomotion:
        path,locomotion_receipt=walk_displacement(footpaths,times,-target_frame[:,2])
        ts[:,root]+=np.linalg.solve(ancestor[:3,:3],path.T).T
    # One constant translation, not a per-frame root lift or pose correction.
    offset=-min(floor);root=names['root']
    ts[:,root]+=np.linalg.solve(ancestor[:3,:3],np.array([0.,offset,0.]))
    out.mkdir(parents=True)
    exported=playback_tail_guard(ts,qs,times) if endpoint_hold else (ts,qs,times)
    target=export(m.SOURCE/'queen_trial.glb',out,rig,*exported)
    center=tb('pelvis');x=float(center[0]);z=float(center[2])
    keys=[]
    for start,end,side in [(0,float(times[-1])/2,-1),(float(times[-1])/2,float(times[-1]),1)]:
        for at in shot_times(start,end,side==-1):keys.append([float(at),x,1.15,z+side*4.3,x,.95,z,0,1,0,34])
    if locomotion:
        # Fixed views with a visible ground reference, NOT camera-locked motion.
        center=np.array([x,.95,z])+path[-1]*.5;keys=[];duration=float(times[-1])
        views=[np.array([0.,.2,-4.3]),np.array([6.5,.2,0]),np.array([0,.2,4.3])]
        for view,camera_offset in enumerate(views):
            for at in shot_times(duration*view/3,duration*(view+1)/3,view<2):
                keys.append([float(at),*(center+camera_offset),*center,0,1,0,34])
    (out/'camera_review.json').write_text(json.dumps({'schema':'solum.vfx-presentation-poses/v1','keys':keys},indent=2))
    receipt={'schema':'solum.ready-motion-retarget/v1','clip':name,'source':str(library.path),'source_sha256':m.digest(library.path),
        'candidate_sha256':m.digest(target),'samples':count,'duration':float(times[-1]),'source_duration':source_end-source_start,
        'speed_multiplier':speed,'review_cycles':cycles,'mapped_bones':len(mapping),'target_bones':len(bones),'body_scale':scale,
        'diagnostic_endpoint_hold_seconds':1/30 if endpoint_hold else 0.,
        'floor_constant_offset_m':offset,'floor_range_after_m':[float(min(floor)+offset),float(max(floor)+offset)],
        'ik':'TARGET_IK_OFF_SOURCE_ALREADY_EVALUATED_NO_POSE_FILTER_NO_CHOREOGRAPHY_EDIT','unmapped_bones':'retain local rest;follow mapped ancestors',
        'clavicle_policy':'TARGET_REST_ANATOMY_SOURCE_WORLD_REST_RELATIVE_MOTION',
        'hand_policy':'LOCAL_REST_DELTA_TRANSPORT_NOT_ABSOLUTE_SOURCE_ANATOMY',
        'locomotion':locomotion_receipt,
        'license':library.provenance['license'],'source_provenance':library.provenance,'source_style_not_verified_by_filename':True,
        'limitations':['retarget does not guarantee mesh clearance or naturalness','no exact vogue/twerk claim for dance candidates',
            'world travel inferred from stance velocity; not recovered root or perfect foot lock' if locomotion else 'source in-place motion stays in place']}
    check_times=times[np.unique(np.linspace(0,len(times)-1,min(31,len(times))).astype(int))]
    actual_t,actual_q=read_pose(rig,glb_tracks(target),check_times)
    pairs=[(a+'_'+s,b+'_'+s) for s in ('l','r') for a,b in [('upperarm','lowerarm'),('lowerarm','hand'),('thigh','calf'),('calf','foot'),('foot','ball')]]
    angles={a+'__'+b:0. for a,b in pairs};actual_floor=[]
    for at,t,q in zip(check_times,actual_t,actual_q):
        world,_=m.fk(rig,t,q)
        source_at=playback_clock(at,source_start,period,cycles,speed)
        sw=library.sample_world(name,source_at)
        for a,b in pairs:
            expected=m.unit(alignment@(sw[sn[b]][:3,3]-sw[sn[a]][:3,3]))
            actual=m.unit(world[names[b],:3,3]-world[names[a],:3,3])
            angle=float(np.degrees(np.arccos(np.clip(expected@actual,-1,1))))
            angles[a+'__'+b]=max(angles[a+'__'+b],angle)
        actual_floor.append(skin_floor_clearance(feet,world,placement))
    receipt['downstream_check']={'authority':'EXPORTED_GLB_SEGMENT_DIRECTIONS_VS_'+library.authority,
        'samples':len(check_times),'max_segment_angle_errors_degrees':angles,'minimum_foot_surface_y_m':float(min(actual_floor))}
    (out/'motion_recipe.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2))
    if max(angles.values())>1. or min(actual_floor)<-.001:raise ValueError('RETARGET_DOWNSTREAM_DIRECTION_OR_FLOOR_FAILURE')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('clip');p.add_argument('output',type=Path);p.add_argument('--seconds',type=float,default=3.);p.add_argument('--cycles',type=int,default=1)
    p.add_argument('--locomotion',action='store_true',help='Infer forward placement from donor stance; leave limb poses unchanged')
    p.add_argument('--speed',type=float,default=1.,help='Explicit movie authoring playback rate .5..2; no pose change')
    p.add_argument('--endpoint-hold',action='store_true',help='Diagnostic only: prevent exact-end native repeat; not for authored loops')
    a=p.parse_args();retarget((EvaluatedLibrary if a.source.suffix=='.npz' else Library)(a.source),a.clip,a.output,a.seconds,a.cycles,a.locomotion,a.speed,a.endpoint_hold)
