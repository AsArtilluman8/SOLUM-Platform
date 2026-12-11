#!/usr/bin/env python3
"""Analyze actual device evidence; never turn shader/host PASS into an FPS claim."""
import argparse
import json
import pathlib
import numpy as np
from PIL import Image
from analyze_caelion_p1_same_process import timings
from analyze_device_twin_v3_aba import image_similarity, stage_card


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('source',type=pathlib.Path)
    ap.add_argument('candidate',type=pathlib.Path)
    ap.add_argument('--source-after',type=pathlib.Path)
    ap.add_argument('--output',type=pathlib.Path,required=True)
    args=ap.parse_args()
    paths={'A0':args.source,'B':args.candidate}
    if args.source_after: paths['A1']=args.source_after
    stages={}
    for key,path in paths.items():
        data=json.loads((path/'termux_full_scene_metrics.json').read_text())
        stages[key]={'truth':stage_card(path),'timings':timings(data['gpuProfile'])}
    a,b=(stages[k]['timings']['ownersMs'] for k in ('A0','B'))
    delta={key:a[key]['p50']-b[key]['p50'] for key in a.keys()&b.keys()
           if 'p50' in a[key] and 'p50' in b[key]}
    first,last=(paths[k]/'termux_full_scene_source.png' for k in ('A0','B'))
    x,y=(np.asarray(Image.open(p).convert('RGB'),dtype=float)/255 for p in (first,last))
    assert x.shape==y.shape,'RESOLUTION_MISMATCH'
    image=image_similarity(first,last)
    image.update(mae=float(np.abs(x-y).mean()),maxAbs=float(np.abs(x-y).max()),
                 fractionPixelsOver8_255=float((np.abs(x-y).max(axis=2)>8/255).mean()),
                 edgeMae=float((np.abs(np.diff(x,axis=0)-np.diff(y,axis=0)).mean()
                                +np.abs(np.diff(x,axis=1)-np.diff(y,axis=1)).mean())/2))
    native=json.loads((args.candidate/'native_receipt.json').read_text())
    parity_fields=('frameContextHash','sceneEntities','sceneRenderables','vegetationInstances',
                   'vegetationGroups','context','scenario','codeId')
    mismatches=[k for k in parity_fields if stages['A0']['truth'][k]!=stages['B']['truth'][k]]
    active=native['admittedDraws']>0 and native['lateDraws']>0 and native['duplicateLighting']==0
    drift=None
    if 'A1' in stages:
        after=stages['A1']['timings']['ownersMs']
        drift={k:100*abs(after[k]['p50']-a[k]['p50'])/a[k]['p50']
               for k in a.keys()&after.keys() if 'p50' in a[k] and 'p50' in after[k]}
    result={'schema':'solum.compact_current_material.analysis/v1','stages':stages,
            'sourceMinusCandidateMsUncorrected':delta,'image':image,'native':native,
            'parityMismatches':mismatches,'candidateMechanicallyActive':active,
            'sourceDriftPercent':drift,'presentedFps':'NOT_MEASURED_HEADLESS',
            'surfacePrepareMs':None,'lateLightingMs':None,'attachmentResolveMs':None,
            'splitCostMissingReason':'ONLY_INCLUSIVE_MAIN_AND_FRAME_QUERY_SCOPES',
            'universality':'NOT_PROVEN_NEW_ASSET_TEST_PENDING',
            'decision':'VISUAL_REVIEW_AND_SOURCE_REPEAT_REQUIRED'}
    if not active or mismatches: result['decision']='INVALID_EXECUTION_OR_PARITY'
    elif image.get('ssim',0)<.990: result['decision']='KILL_QUALITY_GATE'
    elif drift is not None:
        errors={k:v['timings']['profileIntegrity'].get('errorScopes',0) for k,v in stages.items()}
        result['gpuQueryErrorScopes']=errors
        after=stages['A1']['timings']['ownersMs']
        result['candidateMinusSourceAfterMsUncorrected']={
            k:b[k]['p50']-after[k]['p50'] for k in b.keys()&after.keys()
            if 'p50' in b[k] and 'p50' in after[k]}
        if any(v>5 for v in drift.values()) or any(errors.values()):
            result['decision']='PERFORMANCE_INCONCLUSIVE_DRIFT_OR_QUERY_ERRORS'
        if b['MAIN_COLOR']['p50']>max(a['MAIN_COLOR']['p50'],after['MAIN_COLOR']['p50']):
            result['promotion']='REJECT_THIS_IMPLEMENTATION_NO_VALUE_PASS'
            result['interpretation']='Main higher than both anchors; exact causal ms NOT accepted. Not a rejection of perceptual representation in general.'
        result['newAssetAndMotionTests']='NOT_RUN_NO_PHYSICAL_VALUE_WINNER'
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='stages'},indent=2))


if __name__=='__main__':main()
