#!/usr/bin/env python3
"""Exact bounded consumer fixture checks. Never promotes this correctness test to FPS proof."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image
from analyze_device_twin_v3_aba import image_similarity

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('root',type=Path)
    args=parser.parse_args(); root=args.root
    names=['A_RECEIVER_VERIFIED','B_RECEIVER_SCOPED','NEGATIVE_RECEIVER','RECEIVER_CAMERA_RETURN']
    data={n:json.loads((root/n/'termux_full_scene_metrics.json').read_text()) for n in names}
    manifests={n:json.loads((root/n/'bound_manifest.json').read_text()) for n in names}
    exp={n:data[n]['experimentReadback'] for n in names}
    a,b,negative,ret=(exp[n] for n in names)
    checks={
        'all_native_healthy':all(x.get('healthy') and x.get('effective') and not x.get('fallback') for x in exp.values()),
        'same_caster':all(x['boundsCenter']==a['boundsCenter'] and x['boundsExtent']==a['boundsExtent'] for x in exp.values()),
        'same_camera_fixture':all(x['cameraReceiverFixture']==a['cameraReceiverFixture'] for x in exp.values()),
        'same_native_and_apk':all(manifests[n]['nativeLibraries']==manifests[names[0]]['nativeLibraries']
            and manifests[n]['baseApkSha256']==manifests[names[0]]['baseApkSha256'] for n in names),
        'same_actual_source_scoped_negative_context':len({data[n]['termuxFrameContextHash'] for n in names[:3]})==1,
        'source_main_hidden_shadow_present':a['mainCommands']==0 and a['shadowCommands']>0,
        'scoped_main_hidden_shadow_preserved':b['mainCommands']==0 and b['shadowCommands']==a['shadowCommands']
            and b['shadowPrimitives']==a['shadowPrimitives'] and b['scopedUnits']==1,
        'negative_removes_shadow':negative['mainCommands']==0 and negative['shadowCommands']==0,
        'return_main_restored':ret['mainCommands']>0 and ret['shadowCommands']>0 and ret['generation']>a['generation'],
        'lit_receiving_ground':all(x['receiverTruth'].get('isShadowReceiver')
            and x['receiverTruth'].get('mainFrustumIntersects') and x['receiverTruth'].get('shadingModel')=='LIT' for x in exp.values()),
        'shadowing_identical':all(x['fixtureShadowingEnabled'] for x in exp.values()),
        'physical_vulkan':all(data[n].get('termuxRealMali') and data[n].get('backend')=='VULKAN' for n in names),
        'uds_path_kept':all(data[n].get('udsCloudPathActive') for n in names),
    }
    source_path=root/names[0]/'termux_full_scene_source.png'
    source=np.asarray(Image.open(source_path).convert('RGB'),dtype=np.int16)
    images={}
    for n in names[1:3]:
        path=root/n/'termux_full_scene_source.png'
        actual=np.asarray(Image.open(path).convert('RGB'),dtype=np.int16)
        assert source.shape==actual.shape,'IMAGE_DIMENSIONS_MISMATCH'
        signed=actual-source; delta=np.abs(signed)
        images[n]={'changedPixels':int(np.count_nonzero(delta.max(axis=2))),
            'maxU8':int(delta.max()),'maeU8':float(delta.mean()),
            'pixelsOver3U8':int(np.count_nonzero(delta.max(axis=2)>3)),
            'meanSignedU8':float(signed.mean()),
            'byteIdenticalPng':source_path.read_bytes()==path.read_bytes(),
            'ssimPsnr':image_similarity(source_path,path)}
    checks['source_scoped_exact_image']=images[names[1]]['byteIdenticalPng']
    checks['negative_has_substantial_image_delta']=images[names[2]]['pixelsOver3U8']>1000
    result={'schema':'solum.consumer_receiver_correctness/v1','checks':checks,
        'automatedChecksPass':all(checks.values()),'images':images,
        'execution':exp,'nativeLibraries':manifests[names[0]]['nativeLibraries'],
        'apkSha256':manifests[names[0]]['baseApkSha256'],
        'directVisualReviewRequired':True,'physicalFieldReplacement':'NOT_TESTED_HOST_ONLY',
        'liveCameraRevisionWiring':'NOT_TESTED_SCRIPTED_REPUBLICATION',
        'performanceGain':'NOT_CLAIMED_CORRECTNESS_FIXTURE',
        'fullSceneTermuxFlags':{n:data[n].get('fullSceneTermux') for n in names},
        'cloudsPresentFlags':{n:data[n].get('cloudsPresent') for n in names},
        'scope':'Local camera fixture in existing scene, not original SOURCE_CLEAN camera benchmark',
        'sourcePngSha256':hashlib.sha256(source_path.read_bytes()).hexdigest()}
    (root/'receiver_fixture_analysis.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'checks':checks,'images':images},indent=2))

if __name__=='__main__': main()
