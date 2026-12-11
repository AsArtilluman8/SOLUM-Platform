"""Explicit offline humanoid safety profile from an existing rig.

These are conservative authoring policies, not measured clinical anatomy.
Helper/control bones are classified, not mistaken for anatomical joints.
"""
import argparse
import json
from pathlib import Path
import numpy as np


def project_pose(rig,rotations,profile):
    """Project all declared anatomical joints; hierarchy handles propagation.
    No independent child compensation that could undo another joint's limits.
    """
    from queen_motion_refine import bounded_rest_swing_twist
    names={b['name']:i for i,b in enumerate(rig['bones'])}
    if profile.get('schema')!='solum.offline-joint-limits/v2':raise ValueError('JOINT_PROFILE_SCHEMA')
    if set(profile['bone_roles'])!=set(names):raise ValueError('JOINT_PROFILE_RIG_COVERAGE_MISMATCH')
    if profile['coverage']['unclassified']:raise ValueError('JOINT_PROFILE_UNCLASSIFIED')
    expected={n for n,r in profile['bone_roles'].items() if r=='ANATOMICAL_JOINT'}
    entries=profile['entries']
    if {e['bone'] for e in entries}!=expected or len(entries)!=len(expected):raise ValueError('JOINT_PROFILE_ANATOMICAL_COVERAGE')
    result=np.array(rotations,dtype=float,copy=True);receipts=[]
    if result.shape!=(len(names),4) or not np.isfinite(result).all() or np.any(np.linalg.norm(result,axis=1)<1e-8):
        raise ValueError('JOINT_PROFILE_POSE_NONFINITE_OR_INVALID')
    for e in entries:
        i=names[e['bone']]
        result[i],receipt=bounded_rest_swing_twist(result[i],rig['bones'][i]['local_bind_trs']['rotation_xyzw'],
            e['axis_local'],np.radians(e['maximum_swing_degrees']),np.radians(e['maximum_twist_degrees']))
        receipt['bone']=e['bone'];receipts.append(receipt)
    return result,receipts


def build(rig):
    bones=rig['bones'];names={b['name']:i for i,b in enumerate(bones)}
    roles={};limits=[]
    for b in bones:
        name=b['name'];base=name[:-2] if name.endswith(('_l','_r')) else name
        side=name[-2:] if name.endswith(('_l','_r')) else ''
        policy=None;child=None
        if name=='root':role='ACTOR_ROOT_NOT_ANATOMICAL_JOINT'
        elif base.startswith(('ik_','interaction','center_of_mass')):role='IK_OR_CONTROL_NOT_ANATOMICAL_JOINT'
        elif base=='weapon':role='ATTACHMENT_NOT_ANATOMICAL_JOINT'
        elif any(token in base for token in ['twist','corrective','wrist_inner','wrist_outer','ankle_','latissimus','clavicle_out','clavicle_scap','clavicle_pec','thigh_','calf_','upperarm_','lowerarm_']):
            role='DEFORMATION_DEPENDENCY_NOT_INDEPENDENT_ANATOMICAL_JOINT'
        else:
            role='ANATOMICAL_JOINT'
            if base=='pelvis':policy=(50,45);child='spine_01'
            elif base.startswith('spine_'):policy=(25,25);child='spine_%02d'%(int(base[-2:])+1) if base!='spine_05' else 'neck_01'
            elif base.startswith('neck_'):policy=(45,45);child='neck_02' if base=='neck_01' else 'head'
            elif base=='head':policy=(70,70)
            elif base=='clavicle':policy=(60,45);child='upperarm'+side
            elif base=='upperarm':policy=(160,100);child='lowerarm'+side
            elif base=='lowerarm':policy=(160,90);child='hand'+side
            elif base=='hand':policy=(85,80);child='middle_01'+side
            elif base=='thigh':policy=(120,45);child='calf'+side
            elif base=='calf':policy=(150,10);child='foot'+side
            elif base=='foot':policy=(60,25);child='ball'+side
            elif base=='ball':policy=(70,10)
            elif base.startswith(('thumb_','index_','middle_','ring_','pinky_')):
                policy=(100,15)
                if base.endswith(('01','02')):child=base[:-2]+'%02d'%(int(base[-2:])+1)+side
                elif 'metacarpal' in base:child=base.split('_')[0]+'_01'+side;policy=(30,15)
            else:role='UNCLASSIFIED_REQUIRES_EXPLICIT_POLICY'
        roles[name]=role
        if policy is not None:
            axis=None
            if child is not None and child in names and bones[names[child]]['parent_joint_index']==names[name]:
                axis=np.array(bones[names[child]]['local_bind_trs']['translation_m'])
            if axis is None:
                from queen_motion_pilot import quat_matrix
                axis=quat_matrix(b['local_bind_trs']['rotation_xyzw']).T@np.array(b['local_bind_trs']['translation_m'])
                child=None
            if np.linalg.norm(axis)<1e-8:raise ValueError('JOINT_PROFILE_AXIS_UNAVAILABLE:'+name)
            limits.append({'bone':name,'child':child,'axis_local':(axis/np.linalg.norm(axis)).tolist(),
                'maximum_swing_degrees':policy[0],'maximum_twist_degrees':policy[1]})
    return {'schema':'solum.offline-joint-limits/v2','authority':'CONSERVATIVE_AUTHORING_POLICY_NOT_CAPTURED_ANATOMY',
        'coverage':{'rig_bones':len(bones),'anatomical_profiles':len(limits),
            'unclassified':[n for n,r in roles.items() if r.startswith('UNCLASSIFIED')]},
        'bone_roles':roles,'entries':limits,'runtime_status':'SOLVER_INPUT_REQUIRES_TARGET_VISUAL_VALIDATION'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('animation',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();profile=build(json.loads(a.animation.read_text())['rig'])
    a.output.write_text(json.dumps(profile,indent=2));print(json.dumps(profile['coverage']))
