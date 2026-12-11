#!/usr/bin/env python3
"""Import supplied glTF motion by unique node names, preserving native Queen skin."""
import argparse, copy, hashlib, json, math, shutil, struct, zipfile
from pathlib import Path

def glb(path):
    with Path(path).open('rb') as f:
        magic,version,total=struct.unpack('<III',f.read(12))
        if magic!=0x46546c67 or version!=2 or total!=Path(path).stat().st_size: raise ValueError('GLB_HEADER')
        size,kind=struct.unpack('<II',f.read(8)); d=json.loads(f.read(size))
        length,kind=struct.unpack('<II',f.read(8))
        if kind!=0x004e4942: raise ValueError('GLB_BIN')
        return d,f.tell(),length

def sha(p):
    with Path(p).open('rb') as f:
        h=hashlib.sha256()
        for b in iter(lambda:f.read(65536),b''):h.update(b)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser();p.add_argument('zip');p.add_argument('queen');p.add_argument('output');a=p.parse_args()
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    names=['queen_animation.glb','queen_animation.json','queen_camera_timeline.json','events.json','music.m4a','README.txt']
    with zipfile.ZipFile(a.zip) as z:
        for n in names:
            if z.getinfo(n).file_size>16*1024*1024:raise ValueError('INPUT_BUDGET')
            with z.open(n) as src,(out/n).open('wb') as dst:shutil.copyfileobj(src,dst,65536)
    motion=json.loads((out/'queen_animation.json').read_text()); cam=json.loads((out/'queen_camera_timeline.json').read_text())
    base,bo,bl=glb(a.queen); anim,ao,al=glb(out/'queen_animation.glb')
    node_map={}
    for i,n in enumerate(base['nodes']):
        if n.get('name') in node_map:raise ValueError('NODE_NAME_NOT_UNIQUE')
        node_map[n.get('name')]=i
    rig_bones={b['name']:b for b in motion['rig']['bones']}
    binds={name:b['local_bind_trs'] for name,b in rig_bones.items()}
    clips=[c for c in anim['animations'] if c.get('name')=='QUEEN_Showcase_Full']
    if len(clips)!=1:raise ValueError('SHOWCASE_CLIP')
    clip=copy.deepcopy(clips[0]); views={}; accesses={}
    for c in clip['channels']:
        src=anim['nodes'][c['target']['node']]; name=src['name']
        if name not in node_map:raise ValueError('MISSING_BONE:'+name)
        target=base['nodes'][node_map[name]]
        if 'matrix' in target:
            if name not in rig_bones or max(abs(x-y) for x,y in zip(target['matrix'],rig_bones[name]['local_bind_matrix_column_major']))>1e-5:raise ValueError('BIND_MATRIX_MISMATCH:'+name)
            target.pop('matrix')
            target.update(translation=binds[name]['translation_m'],rotation=binds[name]['rotation_xyzw'],scale=binds[name]['scale'])
        for k,bk,default in [('translation','translation_m',[0,0,0]),('rotation','rotation_xyzw',[0,0,0,1]),('scale','scale',[1,1,1])]:
            expected=binds[name][bk] if name in binds else src.get(k,default)
            if max(abs(x-y) for x,y in zip(expected,target.get(k,default)))>1e-5:raise ValueError('BIND_MISMATCH:'+name+':'+k)
        c['target']['node']=node_map[name]
    added=bytearray()
    with (out/'queen_animation.glb').open('rb') as f:
        for s in clip['samplers']:
            for key in ['input','output']:
                old=s[key]
                if old not in accesses:
                    ac=copy.deepcopy(anim['accessors'][old]);v=ac['bufferView']
                    if ac.get('sparse'):raise ValueError('SPARSE_UNSUPPORTED')
                    if v not in views:
                        bv=copy.deepcopy(anim['bufferViews'][v]);pad=(-len(added))%4;added.extend(b'\0'*pad)
                        f.seek(ao+bv.get('byteOffset',0));data=f.read(bv['byteLength'])
                        if len(data)!=bv['byteLength']:raise ValueError('TRUNCATED')
                        bv['byteOffset']=bl+len(added);bv['buffer']=0;added.extend(data)
                        views[v]=len(base['bufferViews']);base['bufferViews'].append(bv)
                    ac['bufferView']=views[v];accesses[old]=len(base['accessors']);base['accessors'].append(ac)
                s[key]=accesses[old]
    added.extend(b'\0'*((-len(added))%4));base['animations']=[clip];base['buffers']=[{'byteLength':bl+len(added)}]
    encoded=json.dumps(base,separators=(',',':')).encode();encoded+=b' '*((-len(encoded))%4)
    target=out/'queen_trial.glb'
    with target.open('wb') as dst,Path(a.queen).open('rb') as src:
        dst.write(struct.pack('<III',0x46546c67,2,28+len(encoded)+bl+len(added)));dst.write(struct.pack('<II',len(encoded),0x4e4f534a));dst.write(encoded);dst.write(struct.pack('<II',bl+len(added),0x004e4942));src.seek(bo)
        remaining=bl
        while remaining:
            b=src.read(min(65536,remaining));dst.write(b);remaining-=len(b)
        dst.write(added)
    keys=[]; previous=None
    for frame in cam['frames']:
        t=frame['time'];row=[t,*frame['position'],*frame['look_at'],0,1,0,frame['fov_y_deg']]
        if previous and frame['cut']:
            keys.append([t-0.0001,*previous[1:]])
        if not all(math.isfinite(x) for x in row):raise ValueError('CAMERA_NONFINITE')
        keys.append(row);previous=row
    (out/'camera.json').write_text(json.dumps({'schema':'solum.vfx-presentation-poses/v1','keys':keys},separators=(',',':')))
    receipt={'input_zip_sha256':sha(a.zip),'queen_source_sha256':sha(a.queen),'output_glb_sha256':sha(target),'channels':len(clip['channels']),'camera_keys':len(keys),'geometry':'UNCHANGED_SOURCE_BIN','skin':'UNCHANGED_SOURCE_PALETTE_AND_INVERSE_BINDS','animation':'SUPPLIED_LOCAL_TRS_BY_EXACT_NAME_AND_BIND','preview_translation':motion['preview_transform']['external_translation_m']}
    (out/'import_receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
    native_transform=[1,0,0,0,0,1,0,0,0,0,1,0,*receipt['preview_translation'],1]
    (out/'queen_fixture.json').write_text(json.dumps({'schema':'solum.source-static-review-fixture/v1','glb':str(target),'glb_sha256':sha(target),'transform':native_transform,'animation':True},indent=2))
    portal=Path('/root/.local/state/solum-codex/644af050bc09e8fe/portal_aura_capture_result/playback_portal/door_frame_fixture.json')
    door=json.loads(portal.read_text());door['transform'][12]=0;door['transform'][13]+=1.12;door['transform'][14]=-34
    door['child_fixture']=str(out/'queen_fixture.json')
    (out/'scene_fixture.json').write_text(json.dumps(door,indent=2))

if __name__=='__main__':main()
