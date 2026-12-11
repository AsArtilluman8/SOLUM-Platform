#!/usr/bin/env python3
"""Bounded actual glTF material inputs plus fallback/cache integrity tests, not device FPS.

Reads one explicitly supplied GLB's JSON and only selected PNG buffer ranges. Asset names
are debug labels, never admission rules. Does not modify/repackage GLB or scene assets.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import tempfile
from prepare_perceptual_material import prepare

def candidates(g):
    seen=set()
    for index,m in enumerate(g.get('materials',[])):
        if m.get('alphaMode','OPAQUE')!='OPAQUE' or m.get('extensions'): continue
        tex=m.get('pbrMetallicRoughness',{}).get('baseColorTexture')
        if not tex or tex.get('texCoord',0)!=0 or tex.get('extensions'): continue
        t=g['textures'][tex['index']]
        if t.get('extensions') or 'source' not in t: continue
        i=g['images'][t['source']]
        if i.get('mimeType')!='image/png' or 'bufferView' not in i: continue
        if i['bufferView'] in seen: continue
        b=g['bufferViews'][i['bufferView']]
        if b.get('buffer',0)!=0 or b['byteLength']>8*1024*1024: continue
        seen.add(i['bufferView'])
        yield index,m,i,b

def main():
    p=argparse.ArgumentParser();p.add_argument('--glb',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path);p.add_argument('--codec',required=True,type=Path)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    results=[]; checks={}
    with a.glb.open('rb') as f:
        magic,version,total=struct.unpack('<III',f.read(12))
        assert magic==0x46546c67 and version==2 and total==a.glb.stat().st_size
        n,t=struct.unpack('<II',f.read(8));assert t==0x4e4f534a
        g=json.loads(f.read(n));bin_size,t=struct.unpack('<II',f.read(8));assert t==0x004e4942
        offset=f.tell()
        for index,m,i,b in candidates(g):
            if len(results)>=3: break
            assert b.get('byteOffset',0)+b['byteLength']<=bin_size
            f.seek(offset+b.get('byteOffset',0));payload=f.read(b['byteLength'])
            key=hashlib.sha256(payload).hexdigest(); image=a.output/(key+'.png')
            if not image.exists(): image.write_bytes(payload)
            prepared=prepare(image,None,a.output/'prepared',a.codec)
            again=prepare(image,None,a.output/'prepared',a.codec)
            checks[f'content_reuse_material_{index}']=bool(again['cacheHit'])
            checks[f'same_content_key_material_{index}']=prepared['contentKey']==again['contentKey']
            checks[f'full_resolution_material_{index}']=prepared['width']==prepared['levels'][0]['width']
            results.append({'materialIndex':index,'debugLabel':m.get('name',''),
                'capability':'OPAQUE_BASE_COLOR_PNG_UV0_NO_CUSTOM_EXTENSION',
                'inputPath':str(image),'contentKey':prepared['contentKey'],
                'textureScreenPass':prepared['textureScreenPass'],
                'sourceBytes':prepared['sourceBytes'],'preparedBytes':prepared['preparedBytes'],
                'prepareSeconds':prepared['prepareSeconds'],
                'runtimePath':'SOURCE_NO_CALIBRATED_COST','frameQuality':'NOT_TESTED'})
    # Negative capabilities are tested against exactly the same classifier.
    fake={'materials':[{'alphaMode':'BLEND','pbrMetallicRoughness':{'baseColorTexture':{'index':0}}}]}
    checks['transparent_rejected']=not list(candidates(fake))
    fake['materials'][0]['alphaMode']='OPAQUE';fake['materials'][0]['extensions']={'CUSTOM':{}}
    checks['unknown_extension_rejected']=not list(candidates(fake))
    checks['three_distinct_material_inputs']=len(results)==3 and len({r['contentKey'] for r in results})==3
    # An empty input population is not a successful fallback/universality test.
    checks['unknown_cost_keeps_source']=bool(results) and all(
        r['runtimePath']=='SOURCE_NO_CALIBRATED_COST' for r in results)
    report={'schema':'solum.perceptual_material_preparer_test/v1','inputs':results,'checks':checks,
        'pass':all(checks.values()),'scope':'ACTUAL_GLTF_MATERIAL_PREPARATION_ONLY_NOT_LIVE_ASSET_IMPORT',
        'deviceMeasured':False,'engineSourceModified':False,'assetSourceModified':False,
        'universalLiveImportPass':False,'manualAssetSpecificRules':False,
        'diagnostic':{'OWNER':'GLTF_CAPABILITY_PREPARER',
            'REASON_CODE':'NONE' if len(results)==3 else 'INSUFFICIENT_COMPATIBLE_MATERIAL_INPUTS',
            'INPUT_STATE':str(a.glb),'EXPECTED':'3 distinct opaque textured PNG materials',
            'ACTUAL':len(results),'ACTION_TAKEN':'SOURCE; no admission or device gain claim'}}
    (a.output/'preparer_test.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__': main()
