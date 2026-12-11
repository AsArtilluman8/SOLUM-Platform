"""Prepare static ML-body inspection with existing Filament/Reel, NOT mocap.

Only center/ground the provider mesh; never fabricate a skeleton or animation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct


def prepare(mesh, template, output):
    mesh=mesh.resolve()
    if not 100<mesh.stat().st_size<32*1024**2:raise ValueError('BODY_SCREEN_FILE_BOUND')
    with mesh.open('rb') as f:
        magic,version,total=struct.unpack('<III',f.read(12))
        if magic!=0x46546c67 or version!=2 or total!=mesh.stat().st_size:raise ValueError('BODY_SCREEN_GLB')
        size,kind=struct.unpack('<II',f.read(8))
        if kind!=0x4e4f534a or size>1024**2:raise ValueError('BODY_SCREEN_JSON_BOUND')
        doc=json.loads(f.read(size))
    if doc.get('skins') or doc.get('animations'):raise ValueError('BODY_SCREEN_EXPECTS_STATIC_PROVIDER_MESH')
    primitives=[p for m in doc['meshes'] for p in m['primitives']]
    if len(primitives)!=1:raise ValueError('BODY_SCREEN_AMBIGUOUS_BOUNDS')
    a=doc['accessors'][primitives[0]['attributes']['POSITION']]
    low,high=a['min'],a['max'];center=[(lo+hi)/2 for lo,hi in zip(low,high)]
    output.mkdir(parents=True,exist_ok=False)
    transform=[1,0,0,0,0,1,0,0,0,0,1,0,-center[0],-low[1],-center[2],1]
    fixture={'schema':'solum.source-static-review-fixture/v1','glb':str(mesh),
        'glb_sha256':hashlib.sha256(mesh.read_bytes()).hexdigest(),'transform':transform,'animation':False}
    (output/'body_fixture.json').write_text(json.dumps(fixture))
    scene=json.loads(template.read_text());scene['child_fixture']=str(output.resolve()/'body_fixture.json')
    (output/'scene_fixture.json').write_text(json.dumps(scene))
    height=high[1]-low[1];distance=max(3.7,height*2.2)
    keys=[[0,0,height*.57,-distance,0,height*.5,0,0,1,0,32],
          [.05,distance,height*.57,0,0,height*.5,0,0,1,0,32],
          [.1,0,height*.57,distance,0,height*.5,0,0,1,0,32]]
    (output/'camera.json').write_text(json.dumps({'schema':'solum.vfx-presentation-poses/v1','keys':keys}))
    receipt={'scope':'STATIC_SINGLE_POSE_CAMERA_ORBIT_NOT_MOTION_CAPTURE',
        'source':str(mesh),'sha256':fixture['glb_sha256'],'vertices':a['count'],
        'skeleton_available':False,'animation_available':False,'source_bounds':[low,high],
        'presentation_only_translation':transform[12:15]}
    (output/'mesh_screen_receipt.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mesh',type=Path);p.add_argument('scene_template',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();prepare(a.mesh,a.scene_template,a.output)
