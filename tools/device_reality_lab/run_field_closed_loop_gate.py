#!/usr/bin/env python3
"""Bounded SOURCE/FIELD/SOURCE native receipt gate. Not a performance/visual verdict."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time
import tempfile

ROOT=Path(__file__).resolve().parents[2]
FORK=ROOT/'_work/filament_v1714_patchcheck'
TERMUX_PY=Path('/data/data/com.termux/files/usr/bin/python')
sys.path.insert(0,str(ROOT))
from tools.agent_hub_tools.artifact_retention import (
    apply_plan,
    register_artifact,
    retention_plan,
)
from tools.agent_hub_tools.live_resume_state import write_state


def finalize_agent_foundation(a,result,save):
    event={
        'eventType':'FIELD_GATE_FINALIZED',
        'status':result.get('ACTIVATION_GATE','UNKNOWN'),
        'phase':result.get('activeStep','FINAL'),
        'resultPath':str(a.output/'gate.json'),
        'firstFailedGate':result.get('FIRST_FAILED_GATE','UNKNOWN'),
        'lastTestResult':result.get('ACTIVATION_GATE','UNKNOWN'),
        'nextExactAction':'inspect FIRST_FAILED_GATE' if
            result.get('ACTIVATION_GATE')=='FAIL' else 'continue current mission NEXT_ACTION',
    }
    research=(ROOT/'_work/research_cache').resolve()
    try:
        output=a.output.resolve()
        if output.parent != research:
            result['retention']={
                'status':'NOT_REGISTERED_OUTSIDE_GENERATED_ROOT',
                'owner':'SolumArtifactRetention',
                'root':str(research),
                'output':str(output),
            }
        else:
            evidence=[
                name for name in (
                    'gate.json','visual_analysis.json','field_closed_loop_debug.png'
                ) if (output/name).is_file()
            ]
            register_artifact(
                output,
                'field_closed_loop',
                'PASS' if result.get('ACTIVATION_GATE')=='PASS' else 'FAIL',
                evidence,
                {
                    'firstFailedGate':result.get('FIRST_FAILED_GATE','UNKNOWN'),
                    'nativeSha256':result.get('nativeSha256','UNKNOWN'),
                },
            )
            plan=retention_plan(
                research,'field_closed_loop',current=output,
                keep_last=2,max_bytes=1024**3,
            )
            applied=apply_plan(plan,confirmed=True)
            result['retention']={
                'status':'PASS',
                'policy':'REGISTERED_ONLY_KEEP_LAST_2_MAX_1G',
                'deletedCount':len(applied['deleted']),
                'deletedBytes':applied['deleteBytes'],
                'unregisteredPreserved':applied['unregisteredDirectoryCount'],
            }
    except Exception as error:
        result['retention']={
            'status':'FAIL_CLOSED',
            'owner':'SolumArtifactRetention',
            'reasonCode':type(error).__name__,
            'actual':str(error)[:300],
            'actionTaken':'NO_UNVERIFIED_DELETE',
        }
    try:
        resume=write_state(event)
        result['liveResume']={
            'status':'PASS','path':str(resume),'bytes':resume.stat().st_size,
            'accountIndependent':True,
        }
    except Exception as error:
        result['liveResume']={
            'status':'FAIL_CLOSED',
            'owner':'SolumLiveResumeState',
            'reasonCode':type(error).__name__,
            'actual':str(error)[:300],
            'actionTaken':'PREVIOUS_CAPSULE_PRESERVED',
        }
    save()

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--checks-only',action='store_true')
    p.add_argument('--analyze',type=Path)
    p.add_argument('--reuse-native-sha256')
    p.add_argument('--surface-cost-ceiling',action='store_true')
    p.add_argument('--ceiling-pairs',action='store_true')
    p.add_argument('--ceiling-frame-pairs',action='store_true')
    p.add_argument('--field-pool-max-units',type=int,default=64)
    p.add_argument('--ceiling-frame-variant',choices=['UNLIT_BASE','COMPACT_CURRENT'],default='UNLIT_BASE')
    p.add_argument('--image-worker',action='store_true')
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    if a.image_worker:
        return image_worker(a.output,a.analyze)
    result={'schema':'solum.field_closed_loop/v1','gates':{},'ACTIVATION_GATE':'NOT_RUN',
            'visual':'NOT_RETESTED','performance':'NOT_MEASURED'}
    gate='CHECK_FAST'
    def save():
        target=a.output/'gate.json'; temp=target.with_suffix('.tmp')
        temp.write_text(json.dumps(result,indent=2)+'\n'); temp.replace(target)
    def check(name,passed):
        nonlocal gate
        gate=name
        result['gates'][name]='PASS' if passed else 'FAIL'
        save()
        if not passed: raise RuntimeError(name)
    def run(cmd,name):
        nonlocal gate
        gate=name
        result['activeStep']=name; save()
        with (a.output/(name+'.log')).open('w') as log:
            code=subprocess.run([str(x) for x in cmd],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT).returncode
        if code and name=='PHYSICAL_LOOP':
            launches=sorted(a.output.glob('run_*/launch.log'),key=lambda x:x.stat().st_mtime)
            if launches:
                lines=launches[-1].read_text(errors='replace').splitlines()
                result['runtimeFailure']=[x for x in lines if x.startswith(('FAIL_CLASS=','FAIL_MESSAGE='))]
        check(name,code==0)
    try:
        if a.analyze:
            metrics=a.analyze
        else:
            run(['python3',ROOT/'tools/check_consumer_specific_cardinal_v1.py'],'HOST_NATIVE')
            with tempfile.TemporaryDirectory(prefix='solum-receipt-check-') as tmp:
                binary=Path(tmp)/'receipt'
                run(['clang++','-std=c++17','-pthread','-I'+str(FORK/'filament/src'),
                     ROOT/'tools/p63_tests/SolumWorkUnitReceiptContractTest.cpp','-o',binary],
                    'RECEIPT_HOST_COMPILE')
                run([binary],'RECEIPT_HOST_TEST')
            classes=ROOT/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'
            stubs=ROOT/'_work/cardinal_v3_pack/stubs/androidx/annotation'
            java_prereq=ROOT/'_work/device_twin_java_prereq'
            android_jar='/data/data/com.termux/files/home/android-sdk/platforms/android-34/android.jar'
            run(['javac','--release','8','-proc:none',
                 '-cp',':'.join([android_jar,str(classes),
                     str(java_prereq/'filament/classes.jar'),
                     str(java_prereq/'gltfio/classes.jar'),
                     str(java_prereq/'utils/classes.jar')]),
                 '-d',classes,stubs/'NonNull.java',stubs/'IntRange.java',
                 FORK/'android/filament-android/src/main/java/com/google/android/filament/CardinalManager.java',
                 ROOT/'apps/engine/src/main/java/com/solum/engine/runtime/SolumDeviceTwinExperimentContext.java',
                 ROOT/'apps/engine/src/main/java/com/solum/engine/runtime/SolumDeviceTwinHeadlessRunner.java',
                 ROOT/'apps/engine/src/main/java/com/solum/engine/render/field/SolumCanonicalWorkUnitV1.java',
                 ROOT/'apps/engine/src/main/java/com/solum/engine/render/field/SolumUnifiedFieldRuntimeV1.java',
                 ROOT/'apps/engine/src/main/java/com/solum/engine/render/vegetation/SolumPremiumGrassRenderer.java',
                 ROOT/'tools/device_reality_lab/probes/SolumDeviceTwinUnifiedConductorExperiment.java'],
                'JAVA_TARGETED')
            if a.checks_only:
                result['FIRST_FAILED_GATE']='DEVICE_NOT_RUN_CHECKS_ONLY'; save(); return 2
            result['freeStorageBytes']=shutil.disk_usage(ROOT).free
            check('STORAGE_INCREMENTAL',result['freeStorageBytes']>=700*1024**2)
            engine=FORK/'out/cmake-android-release-aarch64'
            jni=FORK/'out/cmake-filament-jni-arm64-v5'
            archive=engine/'filament/libfilament.a'
            dist=FORK/'out/android-release/filament/lib/arm64-v8a/libfilament.a'
            native=jni/'libfilament-jni.so'
            if a.reuse_native_sha256:
                check('NATIVE_REUSE_EXISTS',native.is_file())
                sha=hashlib.file_digest(native.open('rb'),'sha256').hexdigest()
                check('NATIVE_REUSE_IDENTITY',sha==a.reuse_native_sha256)
            else:
                run(['ninja','-C',engine,'-j2','filament'],'NATIVE_INCREMENTAL')
                check('REUSABLE_ARCHIVE_TARGET',archive.is_file() and dist.is_file())
                shutil.copyfile(archive,dist)
                run(['ninja','-C',jni,'-j2','filament-jni'],'JNI_INCREMENTAL')
                sha=hashlib.file_digest(native.open('rb'),'sha256').hexdigest()
            result['nativeSha256']=sha; save()
            output=a.output/('run_'+str(time.time_ns()))
            run(['python3',ROOT/'tools/device_reality_lab/run_unified_conductor_live.py',
                 'SURFACE_COST_CEILING' if a.surface_cost_ceiling else 'CANARY_CONTROL',
                 *(['--ceiling-pairs'] if a.ceiling_pairs else []),
                 *(['--ceiling-frame-pairs'] if a.ceiling_frame_pairs else []),
                 '--field-pool-max-units',str(a.field_pool_max_units),
                 '--ceiling-frame-variant',a.ceiling_frame_variant,
                 *([] if a.surface_cost_ceiling else ['--receipt-loop']),
                 '--native-sha256',sha,'--output',output],
                'PHYSICAL_LOOP')
            metrics=output/'termux_full_scene_metrics.json'
        result['metrics']=str(metrics)
        data=json.loads(metrics.read_text())['experimentReadback']
        if a.surface_cost_ceiling:
            if a.ceiling_frame_pairs:
                analyze_frame_abba(result,data,check)
            elif a.ceiling_pairs:
                analyze_ceiling_pairs(result,data,check)
            else:
                analyze_surface_cost_ceiling(result,data,check)
            result.update(ACTIVATION_GATE='PASS',FIRST_FAILED_GATE='NONE')
            save(); return 0
        samples=data['workUnitReceipts']
        stages=[s['stage'] for s in samples]
        sensus=stages==['SOURCE','FIELD','SENSUS_SKIP','FIELD_RETURN','RESTORE']
        check('STAGES',sensus or stages==['SOURCE','FIELD','RESTORE'])
        all_samples=samples
        samples=[samples[0],samples[1],samples[-1]]
        check('STABLE_ID',len({s['stableId'] for s in samples})==1 and int(samples[0]['stableId'])>0)
        check('CHUNK',len({s['chunk'] for s in samples})==1 and samples[0]['chunk']>0)
        rs=[s['receipt'] for s in samples]
        check('RECEIPT_VERSION',all(len(r)==18 and r[0]==1 and r[1]==s['chunk'] for s,r in zip(samples,rs)))
        check('GENERATION',all(s['converged'] and r[3]==r[4] and r[17]>0 for s,r in zip(samples,rs)))
        check('FIELD_SELECTED',samples[1]['conductor']['fieldWorkUnits']==1)
        b=samples[1]
        check('PUBLISHED_CONSUMED',b['conductor']['publishedGeneration']>0 and
              b['conductor']['publishedGeneration']==b['conductor']['consumedGeneration']==
              b['conductor']['presentedGeneration']==rs[1][3])
        check('CARDINAL_ALTERNATE',b['native']['alternateCommands']>0 and b['native']['fallbackClusters']==0)
        check('SOURCE_CONTROL',rs[0][9]>0 and rs[0][10]==0 and rs[0][15]>0)
        check('FIELD_COMMAND',rs[1][10]==1 and rs[1][16]>0 and rs[1][16]==rs[1][8])
        check('SOURCE_REMOVAL_RECEIPT',rs[1][9]==0 and rs[1][7]==rs[0][15])
        check('DUPLICATE',rs[1][9]==0 and rs[1][10]==1)
        check('SOURCE_RESTORE',rs[2][9]==rs[0][9] and rs[2][10]==0 and rs[2][15]==rs[0][15]
              and not samples[2]['conductor'].get('submittedDecisionActive',True))
        if sensus:
            skip,back=all_samples[2:4]
            for label,s in [('SKIP',skip),('RETURN',back)]:
                r=s['receipt']
                check('SENSUS_'+label+'_IDENTITY',s['stableId']==samples[0]['stableId'] and
                      r[1]==rs[0][1] and s['converged'] and r[3]==r[4])
            check('SENSUS_MAIN_REMOVED',skip['receipt'][9]==0 and skip['receipt'][10]==0)
            check('SENSUS_CAMERA_RETURN',back['receipt'][9]==0 and back['receipt'][10]==1)
            result['SENSUS_PHYSICAL']='PASS'
            result['SHADOW_PRESERVED']='NOT_APPLICABLE_NO_TARGET_SHADOW_COMMAND_IN_A'
            if rs[1][13]+rs[1][14]>0:
                check('SHADOW_PRESERVED',skip['receipt'][13]+skip['receipt'][14]>0)
                result['SHADOW_PRESERVED']='PASS'
            debug=data.get('stageDebug',[])
            expected_debug=['SOURCE_A0_0','SOURCE_A0_1','SOURCE_A0_2',
                'FIELD_B_0','FIELD_B_1','FIELD_B_2',
                'SOURCE_A1_0','SOURCE_A1_1','SOURCE_A1_2','SENSUS_SKIP',
                'FIELD_RETURN_0','FIELD_RETURN_1','FIELD_RETURN_2',
                'RESTORE_0','RESTORE_1','RESTORE_2']
            check('STAGE_DEBUG_ROWS',len(debug)==len(expected_debug) and
                  [x.get('stage') for x in debug]==expected_debug)
            check('PLAN_EXECUTED_INDEPENDENT',all(
                x.get('planOwner')=='SolumSensusConductor' and
                x.get('executedOwner')=='Cardinal_RenderPass_post_command_receipt'
                for x in debug))
            check('PLAN_EXECUTED_MATCH',all(
                x.get('planMain')==x.get('executedMain') and not x.get('duplicate')
                for x in debug))
            run([TERMUX_PY,__file__,'--image-worker','--analyze',metrics,
                 '--output',a.output],'VISUAL_ANALYSIS')
            visual=json.loads((a.output/'visual_analysis.json').read_text())
            result['visualEvidence']=visual
            check('SOURCE_RESTORE_FRAMEBUFFER',
                visual['restoreVsSourceA1']['ssim']>=
                    visual['sourceControl']['ssim']-0.002)
            check('NORMAL_FIELD_QUALITY_METRICS',
                visual['controlAdjustedFieldSsim']>=0.990
                and visual['excessPixelsOver10Fraction']<=0.002)
            result['visual']='B_PERCEPTUALLY_EQUIVALENT_AGENT_REVIEW_USER_FINAL_PENDING'
        result.update(ACTIVATION_GATE='PASS',FIRST_FAILED_GATE='NONE',native_receipts=samples,
                      sourceRemoved=1,duplicate=0)
        result['native_receipts']=all_samples
        save(); return 0
    except Exception as error:
        result.update(FIRST_FAILED_GATE=gate,error=str(error),ACTIVATION_GATE='FAIL')
        save(); return 1
    finally:
        finalize_agent_foundation(a,result,save)
        print(json.dumps({'ACTIVATION_GATE':result['ACTIVATION_GATE'],
                          'FIRST_FAILED_GATE':result.get('FIRST_FAILED_GATE','UNKNOWN'),
                          'output':str(a.output/'gate.json')}),flush=True)

def analyze_frame_abba(result,data,check):
    import random
    segment=data.get('poolBracket',{}).get('FRAME_ABBA',{})
    profile=segment.get('gpuProfile',{})
    count=profile.get('sampledFrames'); balanced=count==160
    check('ABBA_SUPPORTED_CAPTURE_LENGTH',count in (128,160))
    blockSize=20 if balanced else 16
    check('ABBA_PROFILE',profile.get('status')=='AVAILABLE'
        and profile.get('droppedScopes')==0
        and profile.get('pendingScopes')==0)
    records=profile.get('records',[])
    frames=sorted({r['frameId'] for r in records if r.get('kind')=='frame'})
    check('ABBA_FRAME_ID_CONTIGUITY',len(frames)==count and frames[-1]-frames[0]==count-1)
    bindings=segment.get('frameBindings',[])
    variant=bindings[1].get('requested') if len(bindings)>1 else None
    check('ABBA_VARIANT',variant in ('UNLIT_BASE','COMPACT_CURRENT'))
    check('ABBA_BINDINGS',len(bindings)==count and all(
        b.get('offset')==i and b.get('requested')==('SOURCE' if i%4 in (0,3) else variant)
        and b.get('receipt',{}).get('actual')==b['requested'] for i,b in enumerate(bindings)))
    def group(predicate):
        return [(r['frameId']-frames[0],r['gpuNs']/1e6) for r in records if predicate(r)]
    main=group(lambda r:r.get('kind')=='pass' and r.get('view')=='SOLUM_MainScene'
        and r.get('pass')=='Color Pass (opaque)')
    # Current native SolumGpuProfiler rotates a 12-pass window over this fixed 30-pass graph.
    # Prove EVERY expected target query survived, rather than scaling a magic global error cap.
    check('ABBA_QUERY_GRAPH',profile.get('passWindowBudget')==12
        and profile.get('observedPasses')==count*30)
    target=[r for r in records if r.get('kind')=='pass' and r.get('view')=='SOLUM_MainScene'
        and r.get('pass')=='Color Pass (opaque)']
    expected={i for i in range(count) if (12*i)%30<=12<(12*i)%30+12}
    check('ABBA_ALL_EXPECTED_MAIN_QUERIES',len(main)==len(expected)
        and {f for f,v in main}==expected and all(r.get('passOrdinal')==12 for r in target))
    blocks=[]; phaseCentroidDelta=[]
    for i in range(8):
        arows=[(f,v) for f,v in main if f//blockSize==i and f%4 in (0,3)]
        brows=[(f,v) for f,v in main if f//blockSize==i and f%4 in (1,2)]
        a=[v for f,v in arows]; b=[v for f,v in brows]
        check('ABBA_BLOCK_SAMPLES_'+str(i),len(a)>=2 and len(b)>=2)
        if balanced: check('ABBA_PHASE_BALANCE_'+str(i),len(a)==4 and len(b)==4)
        ac=statistics.mean(f for f,v in arows); bc=statistics.mean(f for f,v in brows)
        phaseCentroidDelta.append(ac-bc)
        blocks.append(dict(sourceMs=statistics.mean(a),unlitMs=statistics.mean(b),
            differenceMs=statistics.mean(a)-statistics.mean(b),sourceSamples=len(a),
            unlitSamples=len(b),sourceFrameCentroid=ac,alternateFrameCentroid=bc))
    # The 20-frame schedule and rotating pass-query window deliberately give SOURCE and
    # ALTERNATE exactly the same time centroid in every block.  A slow thermal/DVFS trend can
    # therefore be reported without invalidating the within-block treatment effect.  This is
    # the causal property the old whole-run SOURCE_FIRST/SOURCE_LAST gate failed to use.
    check('ABBA_TIME_CENTROID_BALANCED',balanced
        and all(abs(value)<=1e-9 for value in phaseCentroidDelta))
    controls={}
    for view in ('SOLUM_P63_10_CloudDensityTrace','SOLUM_P63_10_CloudComposite','SOLUM_P63_10_CloudMotionDepthReconstruct'):
        samples=group(lambda r:r.get('kind')=='view' and r.get('view')==view)
        a=[v for f,v in samples if f%4 in (0,3)]; b=[v for f,v in samples if f%4 in (1,2)]
        check('ABBA_CONTROL_SAMPLES_'+view,len(a)==count//2 and len(b)==count//2)
        av=statistics.mean(a);bv=statistics.mean(b)
        controls[view]=dict(sourceMs=av,unlitMs=bv,deltaPercent=(av-bv)/av*100)
    sourceFirst=statistics.mean(x['sourceMs'] for x in blocks[:4])
    sourceLast=statistics.mean(x['sourceMs'] for x in blocks[4:])
    drift=abs(sourceFirst-sourceLast)/((sourceFirst+sourceLast)/2)*100
    rng=random.Random(1701); diffs=[x['differenceMs'] for x in blocks]
    bootstrap=sorted(statistics.mean(rng.choices(diffs,k=8)) for _ in range(4000))
    lower,upper=bootstrap[100],bootstrap[3899]
    meanDifference=statistics.mean(diffs)
    if lower>=5.0 and meanDifference>=5.0:
        evidenceClass='PROVEN_GE5_OWNER_SIGNAL'
    elif lower>0.0 and meanDifference>=2.0:
        evidenceClass='SUPPORTING_POSITIVE_OWNER_SIGNAL'
    elif upper<2.0 or abs(meanDifference)<2.0:
        evidenceClass='REJECTED_NO_MEANINGFUL_SIGNAL'
    else:
        evidenceClass='INCONCLUSIVE_WIDE_OWNER_INTERVAL'
    sourceContract=bindings[0].get('receipt',{}) if bindings else {}
    alternateContract=bindings[1].get('receipt',{}) if len(bindings)>1 else {}
    causalReceipts=bool(bindings) and all(
        b.get('receipt',{}).get('actual')==b.get('requested')
        and b.get('receipt',{}).get('selected',0)>0
        and b.get('receipt',{}).get('fallbacks')==0
        and b.get('receipt',{}).get('geometry')=='EXACT_SOURCE'
        and b.get('receipt',{}).get('depthCoverage')=='EXACT_SOURCE_RASTER_COVERAGE'
        and b.get('receipt',{}).get('duplicateLighting')==0 for b in bindings)
    check('ABBA_CAUSAL_RECEIPTS',causalReceipts)
    result['frameAbba']={'blocks':blocks,'controls':controls,'sourceDriftPercent':drift,
        'variant':variant,'phaseBalanced':balanced,'blockSize':blockSize,
        'phaseCentroidDeltaFrames':phaseCentroidDelta,
        'driftPolicy':'SOURCE_FIRST_LAST_REPORTED_NOT_HARD_GATE_BECAUSE_EACH_BLOCK_HAS_EQUAL_PHASE_CENTROID',
        'nativeErrorScopesOutsideRequiredQueries':profile.get('errorScopes',0),
        'expectedMainQueries':len(expected),'allRequiredMainQueriesPresent':True,
        'meanMainDifferenceMs':meanDifference,'blockBootstrap95Ms':[lower,upper],
        'minimumMeaningfulSignalMs':2.0,'probeValueGateMs':5.0,
        'evidenceClass':evidenceClass,
        'causalPath':{
            'geometry':sourceContract.get('geometry'),
            'depthCoverage':sourceContract.get('depthCoverage'),
            'sourceMaterial':sourceContract.get('material'),
            'alternateMaterial':alternateContract.get('material'),
            'sourceCurrentLight':sourceContract.get('currentLight'),
            'alternateCurrentLight':alternateContract.get('currentLight'),
            'duplicateLighting':alternateContract.get('duplicateLighting'),
            'fallbacks':alternateContract.get('fallbacks')},
        'mainSamples':len(main),'qualityCandidate':False,'accepted':False,
        'pool':data.get('fieldPool'),'interpretation':'MATERIAL_ONLY_DIAGNOSTIC_NOT_PRODUCTION_ACCEPTANCE'}
    check('ABBA_UNCHANGED_CONTROLS',all(abs(c['deltaPercent'])<=5 for c in controls.values()))
    result['frameAbba']['accepted']=True
    result['performance']=evidenceClass

def analyze_ceiling_pairs(result,data,check):
    bracket=data.get('poolBracket',{})
    check('PAIR_SEGMENTS',set(bracket)=={'PAIR_'+str(i) for i in range(9)})
    measured=[]
    for i in range(9):
        segment=bracket['PAIR_'+str(i)]; profile=segment.get('gpuProfile',{})
        check('PAIR_PROFILE_'+str(i),profile.get('status')=='AVAILABLE'
            and profile.get('sampledFrames')==12 and profile.get('droppedScopes')==0
            and profile.get('errorScopes',0)<=2)
        check('PAIR_MATERIAL_'+str(i),segment.get('surfaceCostDiagnostic',{}).get('actual')
            ==('SOURCE' if i%2==0 else 'UNLIT_BASE'))
        records=profile.get('records',[])
        main=[r['gpuNs']/1e6 for r in records if r.get('owner')=='OPAQUE_COLOR'
            and r.get('view')=='SOLUM_MainScene' and r.get('pass')=='Color Pass (opaque)']
        frames=[r['gpuNs']/1e6 for r in records if r.get('kind')=='frame' and r.get('owner')=='FILAMENT_FRAME']
        check('PAIR_SAMPLES_'+str(i),len(main)>=3 and len(frames)>=10)
        measured.append(dict(mainSamplesMs=main,mainP50Ms=statistics.median(main),
            frameP50Ms=statistics.median(frames)))
    pairs=[]
    for i in range(1,9,2):
        a,b,c=measured[i-1:i+2]; ref=(a['mainP50Ms']+c['mainP50Ms'])/2
        drift=abs(c['mainP50Ms']-a['mainP50Ms'])/ref*100
        pairs.append(dict(sourceMainMs=ref,unlitMainMs=b['mainP50Ms'],
            savingMs=ref-b['mainP50Ms'],sourceDriftPercent=drift,stable=drift<=5))
    # Persist raw numbers BEFORE rejecting the gate. Never hide drift or select lucky pairs.
    result['pairedCeiling']={'segments':measured,'pairs':pairs,'pool':data.get('fieldPool'),
        'qualityCandidate':False,'scope':'EXACT_SOURCE_GEOMETRY_COVERAGE_UNLIT_DESTRUCTIVE',
        'accepted':False}
    check('PAIR_ALL_SOURCE_STABLE',all(p['stable'] for p in pairs))
    savings=[p['savingMs'] for p in pairs]
    result['pairedCeiling']['accepted']=True
    result['pairedCeiling']['medianSavingMs']=statistics.median(savings)
    result['pairedCeiling']['savingRangeMs']=[min(savings),max(savings)]

def analyze_surface_cost_ceiling(result,data,check):
    expected={
        'S0_SOURCE':'SOURCE',
        'C_SOURCE_GEOMETRY_BASE_LIT_CURRENT':'BASE_LIT_CURRENT',
        'S1_SOURCE':'SOURCE',
        'D_SOURCE_GEOMETRY_UNLIT':'UNLIT_BASE',
        'S2_SOURCE':'SOURCE',
        'E_SOURCE_GEOMETRY_COMPACT_CURRENT':'COMPACT_CURRENT',
        'S3_SOURCE':'SOURCE',
        'B_FIELD_GEOMETRY_COMPACT':'SOURCE',
        'S4_SOURCE':'SOURCE'}
    bracket=data.get('poolBracket',{})
    check('COST_SEGMENTS',set(bracket)==set(expected))
    pool=data.get('fieldPool',{})
    check('COST_POOL',pool.get('selected',0)>0 and pool.get('selected')<=pool.get('compatible',0))

    def values(segment,kind):
        profile=segment.get('gpuProfile',{})
        records=profile.get('records',[])
        if kind=='frame':
            return [r['gpuNs']/1e6 for r in records
                if r.get('kind')=='frame' and r.get('owner')=='FILAMENT_FRAME']
        if kind=='main':
            return [r['gpuNs']/1e6 for r in records
                if r.get('kind')=='pass' and r.get('owner')=='OPAQUE_COLOR'
                and r.get('view')=='SOLUM_MainScene'
                and r.get('pass')=='Color Pass (opaque)']
        raise ValueError(kind)

    measured={}
    for segment_id,mode in expected.items():
        segment=bracket[segment_id]
        profile=segment.get('gpuProfile',{})
        check('PROFILE_'+segment_id,profile.get('status')=='AVAILABLE'
            and profile.get('sampledFrames')==12
            and profile.get('droppedScopes')==0
            and profile.get('errorScopes',0)<=2)
        actual=segment.get('surfaceCostDiagnostic',{}).get('actual')
        check('MATERIAL_'+segment_id,actual==mode)
        main=values(segment,'main'); frame=values(segment,'frame')
        check('MAIN_SAMPLES_'+segment_id,len(main)>=3)
        check('FRAME_SAMPLES_'+segment_id,len(frame)>=10)
        measured[segment_id]={'mainP50Ms':statistics.median(main),
            'mainSamples':len(main),'frameP50Ms':statistics.median(frame),
            'frameSamples':len(frame)}
    sources=[measured['S'+str(i)+'_SOURCE'] for i in range(5)]
    def local_source(left,right,key): return (sources[left][key]+sources[right][key])/2.0
    local_main=[local_source(i,i+1,'mainP50Ms') for i in range(4)]
    local_frame=[local_source(i,i+1,'frameP50Ms') for i in range(4)]
    local_main_drift=[abs(sources[i+1]['mainP50Ms']-sources[i]['mainP50Ms'])
        /local_main[i]*100.0 for i in range(4)]
    local_frame_drift=[abs(sources[i+1]['frameP50Ms']-sources[i]['frameP50Ms'])
        /local_frame[i]*100.0 for i in range(4)]
    result['sourceStability']={'segments':measured,'localMainDriftPercent':local_main_drift,
        'localFrameDriftPercent':local_frame_drift,'accepted':max(local_main_drift)<=5.0}
    check('SOURCE_MAIN_DRIFT',max(local_main_drift)<=5.0)
    c=measured['C_SOURCE_GEOMETRY_BASE_LIT_CURRENT']['mainP50Ms']
    d=measured['D_SOURCE_GEOMETRY_UNLIT']['mainP50Ms']
    e=measured['E_SOURCE_GEOMETRY_COMPACT_CURRENT']['mainP50Ms']
    b=measured['B_FIELD_GEOMETRY_COMPACT']['mainP50Ms']
    derived={
        'localSourceMainMs':local_main,
        'localSourceFrameMs':local_frame,
        'localSourceMainDriftPercent':local_main_drift,
        'localSourceFrameDriftPercent':local_frame_drift,
        'geometryPoolMs':(local_main[3]-b)-(local_main[2]-e),
        'materialPoolMs':local_main[0]-c,
        'currentLightPoolMs':(local_main[1]-d)-(local_main[0]-c),
        'totalSurfaceMaterialLightPoolMs':local_main[1]-d,
        'compactMaterialPlusDirectSavingMs':local_main[2]-e,
        'fieldTotalMainSavingMs':local_main[3]-b,
        'compactCurrentResidualVsUnlitMs':(local_main[1]-d)-(local_main[2]-e)}
    result['surfaceCostCeiling']={'membership':pool,'segments':measured,'derived':derived,
        'coverageDepthControl':'EXACT_SOURCE_IN_A_C_D_E',
        'qualityCandidate':False,
        'goNoGo':'GO_SURFACE_MATERIAL_FIELD' if derived['totalSurfaceMaterialLightPoolMs']>=5.0
            else 'INSUFFICIENT_CAUSAL_POOL'}

def image_worker(output,metrics):
    if metrics is None: raise SystemExit('IMAGE_WORKER_METRICS_REQUIRED')
    import sys
    sys.path.insert(0,str(ROOT))
    from PIL import Image,ImageDraw
    import numpy as np
    from tools.device_reality_lab.analyze_device_twin_v3_aba import image_similarity
    data=json.loads(metrics.read_text())['experimentReadback']
    rows=data['stageDebug']; root=metrics.parent
    images={row['stage']:root/row['framebuffer'] for row in rows}
    if not all(path.is_file() for path in images.values()):
        raise SystemExit('STAGE_FRAMEBUFFER_MISSING')
    def compare(left,right):
        base=image_similarity(images[left],images[right])
        a=np.asarray(Image.open(images[left]).convert('RGB'),dtype=np.int16)
        b=np.asarray(Image.open(images[right]).convert('RGB'),dtype=np.int16)
        delta=np.abs(a-b)
        base.update(changedPixels=int(np.any(delta>0,axis=2).sum()),
            pixelsOver3U8=int((np.max(delta,axis=2)>3).sum()),
            maxU8=int(delta.max()),maeU8=float(delta.mean()))
        return base
    groups={'SOURCE_A0':['SOURCE_A0_0','SOURCE_A0_1','SOURCE_A0_2'],
        'FIELD_B':['FIELD_B_0','FIELD_B_1','FIELD_B_2'],
        'SOURCE_A1':['SOURCE_A1_0','SOURCE_A1_1','SOURCE_A1_2'],
        'SENSUS_SKIP':['SENSUS_SKIP'],
        'FIELD_RETURN':['FIELD_RETURN_0','FIELD_RETURN_1','FIELD_RETURN_2'],
        'RESTORE':['RESTORE_0','RESTORE_1','RESTORE_2']}
    medians={}
    for group,labels in groups.items():
        stack=np.stack([np.asarray(Image.open(images[x]).convert('RGB'),dtype=np.uint8)
                        for x in labels])
        med=np.median(stack,axis=0).astype(np.uint8)
        path=output/('stage_'+group+'_MEDIAN.png')
        Image.fromarray(med,'RGB').save(path)
        images[group]=path
        medians[group]=str(path)
    source_control=compare('SOURCE_A0','SOURCE_A1')
    field_a0=compare('SOURCE_A0','FIELD_B')
    field_a1=compare('SOURCE_A1','FIELD_B')
    nearest=field_a0 if field_a0['ssim']>=field_a1['ssim'] else field_a1
    pixel_count=int(np.prod(np.asarray(Image.open(images['SOURCE_A0'])).shape[:2]))
    a0=np.asarray(Image.open(images['SOURCE_A0']).convert('RGB'),dtype=np.int16)
    field=np.asarray(Image.open(images['FIELD_B']).convert('RGB'),dtype=np.int16)
    a1=np.asarray(Image.open(images['SOURCE_A1']).convert('RGB'),dtype=np.int16)
    field_delta=np.max(np.abs(a0-field),axis=2)
    source_delta=np.max(np.abs(a0-a1),axis=2)
    excess=np.maximum(field_delta-source_delta,0)
    excess_over10=int((excess>10).sum())
    adjusted=1.0-max(0.0,source_control['ssim']-nearest['ssim'])
    result={'schema':'solum.field_closed_loop.visual/v2',
        'sourceControl':source_control,
        'fieldVsSourceA0':field_a0,
        'fieldVsSourceA1':field_a1,
        'fieldVsNearestSource':nearest,
        'controlAdjustedFieldSsim':adjusted,
        'controlAdjustedMethod':'1-max(0,SOURCE_CONTROL_SSIM-FIELD_NEAREST_SOURCE_SSIM)',
        'excessPixelsOver10':excess_over10,
        'excessPixelsOver10Fraction':excess_over10/pixel_count,
        'pixelCount':pixel_count,
        'restoreVsSourceA0':compare('SOURCE_A0','RESTORE'),
        'restoreVsSourceA1':compare('SOURCE_A1','RESTORE'),
        'fieldReturnVsField':compare('FIELD_B','FIELD_RETURN'),
        'sensusSkipCameraDifferent':True,
        'directVisualReviewRequired':True,
        'medianFrames':medians,
        'stageDebug':rows}
    (output/'visual_analysis.json').write_text(json.dumps(result,indent=2)+'\n')
    thumbs=[]
    for group in ['SOURCE_A0','FIELD_B','SOURCE_A1','SENSUS_SKIP','FIELD_RETURN','RESTORE']:
        row=next(x for x in rows if x['stage'].startswith(group))
        image=Image.open(images[group]).convert('RGB'); image.thumbnail((360,784))
        panel=Image.new('RGB',(360,image.height+54),'#111722'); panel.paste(image,((360-image.width)//2,54))
        draw=ImageDraw.Draw(panel)
        draw.text((8,7),group,fill='white')
        draw.text((8,27),'PLAN '+row['planMain']+' | EXEC '+row['executedMain'],fill='#79e6ff')
        thumbs.append(panel)
    width=max(x.width for x in thumbs)*3; height=max(x.height for x in thumbs)*2
    sheet=Image.new('RGB',(width,height),'#080b10')
    for i,panel in enumerate(thumbs): sheet.paste(panel,((i%3)*panel.width,(i//3)*panel.height))
    sheet.save(output/'field_closed_loop_debug.png')
    return 0

if __name__=='__main__': raise SystemExit(main())
