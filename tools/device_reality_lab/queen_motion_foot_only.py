"""Offline foot-orientation transplant; proximal animation is byte-preserved.

Not a contact solver. Raises if the glTF sampler layout cannot be changed safely.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path
import numpy as np
from queen_motion_pilot import fk,track_at,matrix_quat


def stage_fixtures(baseline,output):
    queen=json.loads((baseline/'queen_fixture.json').read_text())
    queen['glb']=str(output/'queen_pilot.glb')
    queen['glb_sha256']=hashlib.sha256((output/'queen_pilot.glb').read_bytes()).hexdigest()
    scene=json.loads((baseline/'scene_fixture.json').read_text())
    scene['child_fixture']=str(output/'queen_fixture.json')
    for name,data in [('queen_fixture.json',queen),('scene_fixture.json',scene)]:
        (output/name).write_text(json.dumps(data,indent=2))
    (output/'camera.json').write_bytes((baseline/'camera.json').read_bytes())


def patch(baseline,desired,animation,output):
    output.mkdir(exist_ok=False,parents=True)
    a=json.loads((baseline/'motion_layers.json').read_text())
    b=json.loads((desired/'motion_layers.json').read_text())
    if a['times']!=b['times'] or a['rig_sha256']!=b['rig_sha256']:
        raise ValueError('FOOT_ONLY_INPUT_MISMATCH')
    anim=json.loads(animation.read_text());rig=anim['rig'];bones=rig['bones']
    names={v['name']:i for i,v in enumerate(bones)}
    tracks={v['bone']:v for v in anim['clips'][0]['tracks']}
    clip_times=np.array(anim['clips'][0]['times'])
    def world(layer,sample):
        frame=int(np.argmin(abs(clip_times-layer['times'][sample])))
        t=np.array([track_at(tracks[v['name']]['translation'],frame) if v['name'] in tracks else v['local_bind_trs']['translation_m'] for v in bones])
        q=np.array([track_at(tracks[v['name']]['rotation'],frame) if v['name'] in tracks else v['local_bind_trs']['rotation_xyzw'] for v in bones])
        for key in ['root','pelvis']:
            field=key+'_local_translation_m'
            if field in layer:t[names[key]]=layer[field][sample]
        for key,values in layer['bone_local_rotation_xyzw'].items():q[names[key]]=values[sample]
        return fk(rig,t,q)[0]
    changed={key:[] for key in ['foot_l','foot_r']}
    for sample in range(len(a['times'])):
        wa,wb=world(a,sample),world(b,sample)
        for key in changed:
            index=names[key];parent=bones[index]['parent_joint_index']
            changed[key].append(matrix_quat(np.linalg.solve(wa[parent,:3,:3],wb[index,:3,:3])).tolist())
    raw=(baseline/'queen_pilot.glb').read_bytes();jsize,jkind=struct.unpack_from('<II',raw,12)
    if jkind!=0x4e4f534a:raise ValueError('FOOT_ONLY_GLB_LAYOUT')
    doc=json.loads(raw[20:20+jsize]);offset=20+jsize
    size,kind=struct.unpack_from('<II',raw,offset)
    if kind!=0x004e4942:raise ValueError('FOOT_ONLY_BIN_LAYOUT')
    binary=bytearray(raw[offset+8:offset+8+size]);ranges=[]
    anim0=doc['animations'][0]
    for key,values in changed.items():
        node=[i for i,v in enumerate(doc['nodes']) if v.get('name')==key]
        channels=[c for c in anim0['channels'] if c['target']['node'] in node and c['target']['path']=='rotation']
        if len(node)!=1 or len(channels)!=1:raise ValueError('FOOT_ONLY_CHANNEL_NOT_UNIQUE')
        sampler=anim0['samplers'][channels[0]['sampler']];acc=doc['accessors'][sampler['output']];view=doc['bufferViews'][acc['bufferView']]
        if acc['componentType']!=5126 or acc['type']!='VEC4' or view.get('byteStride',16)!=16:raise ValueError('FOOT_ONLY_ACCESSOR_LAYOUT')
        inp=doc['accessors'][sampler['input']];iv=doc['bufferViews'][inp['bufferView']]
        times=np.frombuffer(binary,dtype='<f4',count=inp['count'],offset=iv.get('byteOffset',0)+inp.get('byteOffset',0))
        start=view.get('byteOffset',0)+acc.get('byteOffset',0)
        for at,q in zip(a['times'],values):
            hits=np.flatnonzero(abs(times-at)<1e-5)
            if len(hits)!=1:raise ValueError('FOOT_ONLY_TIME_NOT_UNIQUE')
            pos=start+int(hits[0])*16;ranges.append((pos,pos+16));binary[pos:pos+16]=np.array(q,dtype='<f4').tobytes()
        a['bone_local_rotation_xyzw'][key]=values
    original=raw[offset+8:offset+8+size];mask=np.zeros(size,dtype=bool)
    for lo,hi in ranges:mask[lo:hi]=True
    if np.any(np.frombuffer(original,dtype='u1')[~mask]!=np.frombuffer(binary,dtype='u1')[~mask]):raise ValueError('FOOT_ONLY_PROXIMAL_CHANGED')
    result=raw[:offset+8]+binary+raw[offset+8+size:]
    (output/'queen_pilot.glb').write_bytes(result)
    (output/'motion_layers.json').write_text(json.dumps(a))
    receipt={'changed_bones':list(changed),'all_other_glb_bytes_identical':True,'baseline':str(baseline),'desired':str(desired),'sha256':hashlib.sha256(result).hexdigest(),'contact_and_visual_status':'NOT_PROVEN'}
    (output/'foot_only_receipt.json').write_text(json.dumps(receipt,indent=2))
    stage_fixtures(baseline,output)
    print(json.dumps(receipt))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ['baseline','desired','animation','output']:p.add_argument(arg,type=Path)
    a=p.parse_args();patch(a.baseline,a.desired,a.animation,a.output)
