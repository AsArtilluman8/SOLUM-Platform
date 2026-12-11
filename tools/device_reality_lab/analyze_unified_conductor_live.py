#!/usr/bin/env python3
"""Bounded D integration evidence, not a performance promotion gate."""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from analyze_device_twin_v3_aba import image_similarity


def main():
    p=argparse.ArgumentParser(); p.add_argument('root',type=Path); args=p.parse_args()
    names=['D_A0_SOURCE','D_B_UNIFIED','D_A1_SOURCE']; root=args.root
    data=[json.loads((root/n/'termux_full_scene_metrics.json').read_text()) for n in names]
    receipts=[json.loads((root/n/'device_twin_overlay_receipt.json').read_text()) for n in names]
    ex=[d['experimentReadback'] for d in data]; a,b,r=ex
    c=b['conductor']; cameras=b['cameraProof']
    runtime=[json.loads(e['runtime']) for e in ex]
    checks={
        'physical_full_scene':all(d['termuxRealMali'] and d['backend']=='VULKAN' and d['fullSceneTermux'] for d in data),
        'same_dex_apk_native':all(x['dexSha256']==receipts[0]['dexSha256']
            and x['baseApkSha256']==receipts[0]['baseApkSha256']
            and [(n['target'],n['sha256']) for n in x['nativeLibraries']]
                ==[(n['target'],n['sha256']) for n in receipts[0]['nativeLibraries']] for x in receipts),
        'same_actual_context':len({d['termuxFrameContextHash'] for d in data})==1,
        'same_population':all(tuple(d[k] for k in ['sceneEntities','sceneRenderables','vegetationInstances','vegetationGroups'])
            ==tuple(data[0][k] for k in ['sceneEntities','sceneRenderables','vegetationInstances','vegetationGroups']) for d in data),
        'source_shadows_on_all_arms':all(e['proofShadowingEnabled'] for e in ex),
        'all_live_healthy':all(e['healthy'] and e['effective'] and not e['fallback'] for e in ex),
        'generation_match':c['publishedGeneration']>0 and len({c['publishedGeneration'],c['consumedGeneration'],
            c['presentedGeneration'],b['native']['generation'],b['native']['consumerGeneration']})==1,
        'scoped_native_active':b['native']['scopedUnits']*2==c['workUnitConsumerRows'] and b['native']['scopedUnits']>0,
        'shadow_source_independent':c['shadowDecisionCounts']=={'SOURCE':c['workUnitConsumerRows']//2}
            and b['native']['shadowCommands']>0,
        'unknown_cost_source':c['decisionReasonCounts']['COST_UNKNOWN_SOURCE']>0
            and c['fieldWorkUnits']==0 and c['reusedWorkUnits']==0,
        'no_dual_path_decision':c['decisionDualPathCount']==0,
        'physical_source_work_unchanged':all(tuple(e['native'][k] for k in ['mainCommands','shadowCommands',
            'shadowPrimitives','sourceCommands','alternateCommands','emittedPrimitives'])
                ==tuple(a['native'][k] for k in ['mainCommands','shadowCommands','shadowPrimitives',
                    'sourceCommands','alternateCommands','emittedPrimitives']) for e in ex),
        'no_native_fallback_churn':all(e['native']['fallbackReason']==0 and e['native']['fallbackClusters']==0
            and e['native']['consumerFallback']==0 and e['native']['javaSceneAdds']==0
            and e['native']['javaSceneRemoves']==0 for e in ex),
        'no_invalid_stale_receipts':all(e['staleSettledReceiptCount']==0
            and e['conductor']['generationMismatchFallbacks']==0 for e in ex)
            and all(x['invalidMappingFallbacks']==0 and x['staleGenerationFallbacks']==0 for x in runtime),
        'live_camera_revision':len(cameras)==3 and cameras[0]['cameraRevision']<cameras[1]['cameraRevision']<cameras[2]['cameraRevision']
            and all(x['converged'] and x['publishedGeneration']==x['native']['consumerGeneration'] for x in cameras),
        'camera_return':cameras[0]['cameraModelHash']==cameras[2]['cameraModelHash']!=cameras[1]['cameraModelHash'],
        'intrinsic_unchanged':len({x['intrinsicRevisionHash'] for x in cameras})==1,
        'shadow_retained_during_motion':all(x['shadowDecisionCounts']==cameras[0]['shadowDecisionCounts']
            and x['native']['shadowCommands']>0 for x in cameras),
        'source_restore':r['restored'] and not r['activeUnified'] and not r['externalOwnerActive']
            and r['native']['mode']==0 and r['conductor']['publishedGeneration']==0
            and r['conductor']['consumedGeneration']==0 and r['conductor']['presentedGeneration']==0
            and not r['conductor']['submittedDecisionActive'],
    }
    metrics={}
    for name,d,e in zip(names,data,ex):
        m={'updateCpuP50Ms':e['updateCpuP50Nanos']/1e6,'updateCpuP95Ms':e['updateCpuP95Nanos']/1e6,
           'cpuN':e['measuredCpuSamples'],'pssKb':d['pssKb'],'nativeHeapBytes':d['nativeHeapBytes']}
        for key,kind,owner,view,pa in [
            ('frame','frame','FILAMENT_FRAME','SOLUM_AcceptedFrame',''),
            ('main','pass','OPAQUE_COLOR','SOLUM_MainScene','Color Pass (opaque)'),
            ('shadow','pass','SHADOWS','SOLUM_MainScene','Shadow Pass')]:
            values=[v['gpuNs']/1e6 for v in d['gpuProfile']['records']
                if (v['kind'],v['owner'],v['view'],v['pass'])==(kind,owner,view,pa)]
            m[key]=None if not values else dict(zip(['p50','p95','p99'],map(float,np.percentile(values,[50,95,99]))),n=len(values))
        metrics[name]=m
    images={}
    for i,j in [(0,1),(1,2),(0,2)]:
        p0=root/names[i]/'termux_full_scene_source.png'; p1=root/names[j]/'termux_full_scene_source.png'
        x=np.asarray(Image.open(p0).convert('RGB'),dtype=np.int16)
        y=np.asarray(Image.open(p1).convert('RGB'),dtype=np.int16)
        delta=np.abs(x-y)
        images[names[i]+'_'+names[j]]={'byteIdentical':p0.read_bytes()==p1.read_bytes(),
            'maeU8':float(delta.mean()),'maxU8':int(delta.max()),'changedPixels':int(np.count_nonzero(delta.max(axis=2))),
            **image_similarity(p0,p1)}
    checks['exact_source_images']=all(i['byteIdentical'] for i in images.values())
    metrics0,metricsb,metrics1=[metrics[n] for n in names]
    drift=abs(metrics1['frame']['p50']/metrics0['frame']['p50']-1)*100
    result={'schema':'solum.d_live_conductor/v1','checks':checks,'mechanicalPass':all(checks.values()),
        'metrics':metrics,'percentiles':'linear interpolation of individual async GPU scope samples; nested not summed',
        'baselineFrameP50DriftPercent':drift,
        'gpuFrameBMinusAnchorMeanMs':metricsb['frame']['p50']-(metrics0['frame']['p50']+metrics1['frame']['p50'])/2,
        'cpuUpdateBMinusAnchorMeanMs':metricsb['updateCpuP50Ms']-(metrics0['updateCpuP50Ms']+metrics1['updateCpuP50Ms'])/2,
        'images':images,'execution':ex,
        'duplicateExecutionDirectCounter':'UNAVAILABLE; verify unique SOURCE-only decisions + equal native emitted work + hidden unsupported clones; not a future FIELD/REUSE duplicate proof',
        'thermal':'NOT_MEASURED','presentedFps':'NOT_MEASURED_HEADLESS_NOT_ANDROID_COMPOSITOR',
        'performanceClaim':'NONE_CORRECTNESS_AND_ORCHESTRATION_COST',
        'quality':'EXACT' if checks['exact_source_images'] else 'REVIEW_REQUIRED_NO_REPRESENTATION_CHANGE_EXPECTED'}
    (root/'d_live_conductor_analysis.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='execution'},indent=2))


if __name__=='__main__': main()
