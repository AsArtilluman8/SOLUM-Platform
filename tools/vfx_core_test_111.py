"""Collect-all full-group acceptance test over the frozen111,not fake runtime.

Checks every available complete proof independently. Groups without executable
full-group evidence explicitly fail coverage;no smoke example substitutes it.
Does not mutate engine code,registry,statuses,or launch unsafe unknown operators.
"""
import argparse
import copy
import importlib
import inspect
import json
import signal
import subprocess
import sys
import time
import traceback
import unittest
from collections import Counter
from pathlib import Path
import vfx_core_analyze_111 as analysis

REPORT=analysis.core.LAB/'evidence/core_c4_all111_test.json'
PUBLIC=analysis.core.DOWNLOAD/'CORE_111_TEST_RU.txt'
SOURCE_PROFILE_MISMATCHES={
    'required_volume_renderer':'VFX_VOLUME_CACHE requires its seven data-cache operations,not a VOLUME_HOOK renderer',
    'required_event_SET_PARAMETER':'VFX_EVENTS requires Generate/Receive Collision/Death/Location datasets,not this layer action',
    'required_event_LIGHT_PULSE':'VFX_EVENTS requires Generate/Receive Collision/Death/Location datasets,not this layer action',
}

def call_test_method_bounded(call,method,seconds):
    """Disarm BEFORE unittest unwinds/records a result,not at stopTest.

    Otherwise an alarm can fire in unittest's own outcome context manager
    after the test has returned,producing GeneratorExit/setup failure instead
    of an attributable timeout and preventing independent cases from running.
    """
    signal.alarm(seconds)
    try:return call(method)
    finally:signal.alarm(0)

def worker(name,output):
    """One reviewed functional packet. No arbitrary commands from reports."""
    plan=analysis.EXECUTION_PACKETS[name];root=analysis.core.ROOT
    native_dir=root/'_work/vfx_stage_compiler_native_29'
    previous=json.loads(output.read_bytes())if output.exists()else{}
    outcomes=[];observed=[];extra_pins=[];reused_evidence_pins={}
    result=dict(packet=name,scope=plan['scope'],kind=plan['kind'],groups=plan['groups'],
        status='RUNNING',cases=outcomes,compiler_observations=observed,whole_group_credit=0)
    def save():analysis.write(output,json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    # Keep the last durable chunk during setup;do not erase it before its
    # dependency key is checked (e.g. if Android kills this process on startup).
    if not output.exists():save()
    try:
        if name.startswith('ue_'):
            # The existing tests compile generated harnesses,not a different
            # production implementation. Reuse the already current324-class
            # artifact only for EXACT source-hash-matched main Java files.
            current=root/'_work/vfx_core111_java_profiles_02';jar=current/'classes.jar'
            stamp_path=current/'compile_receipt.json';stamp=json.loads(stamp_path.read_bytes())
            analysis.core.need(stamp['status']=='TARGETED_JAVA_COMPILE_PASS'
                and analysis.sha(jar)==stamp['artifact_sha256'],'CURRENT_JAVA_TEST_ARTIFACT_REQUIRED')
            main=(root/'apps/engine/src/main/java').resolve();pins={str(Path(p).resolve()):h for p,h in stamp['inputs_sha256'].items()}
            for file,pin in pins.items():
                if file.endswith('.java'):analysis.core.need(analysis.sha(file)==pin,'JAVA_TEST_SOURCE_CHANGED:'+file)
            import zipfile
            with zipfile.ZipFile(jar)as archive:entries=set(archive.namelist())
            filament=root/'_work/device_twin_java_prereq/filament/classes.jar'
            extra_pins.extend((jar,stamp_path,filament))
            reuse=dict(version=3,javac_calls=0,java_calls=0,reused_main_source_arguments=0,
                scope='Same current source bytes,generated harnesses still freshly compiled;no assertion/oracle replacement')
            result['java_artifact_reuse']=reuse
            real_run=subprocess.run
            def reused_run(command,*positional,**options):
                if not isinstance(command,(list,tuple))or not command:return real_run(command,*positional,**options)
                command=list(map(str,command));tool=Path(command[0]).name
                if tool not in('javac','java'):return real_run(command,*positional,**options)
                if tool=='javac':
                    reuse['javac_calls']+=1;filtered=[command[0]];i=1
                    while i<len(command):
                        arg=command[i]
                        if arg in('-sourcepath','--source-path')and i+1<len(command):
                            value=command[i+1]
                            if value and Path(value).resolve().is_relative_to(main):value=''
                            filtered.extend((arg,value));i+=2;continue
                        path=Path(arg).resolve()if arg.endswith('.java')else None
                        if path and path.is_relative_to(main)and str(path)in pins:
                            relative=path.relative_to(main).with_suffix('.class').as_posix()
                            analysis.core.need(relative in entries,'CURRENT_JAVA_ARTIFACT_OWNER_MISSING:'+relative)
                            analysis.core.need(analysis.sha(path)==pins[str(path)],'CURRENT_JAVA_REUSE_SOURCE_MISMATCH')
                            reuse['reused_main_source_arguments']+=1;i+=1;continue
                        filtered.append(arg);i+=1
                    command=filtered
                else:
                    reuse['java_calls']+=1
                    if '-jar'in command:return real_run(command,*positional,**options)
                    if not any(v.startswith('-Xmx')for v in command):command.insert(1,'-Xmx128m')
                additional=str(jar)+':'+str(filament)
                flag=next((f for f in('-cp','-classpath','--class-path')if f in command),None)
                if flag:
                    at=command.index(flag)+1
                    if tool=='javac':command[at]=additional+':'+command[at]
                    else:
                        # Preserve generated test doubles (e.g.Filament JNI
                        # facades),but never fall through to obsolete APK code.
                        old_classes=(root/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes').resolve()
                        paths=[p for p in command[at].split(':')if p and Path(p).resolve()!=old_classes]
                        command[at]=':'.join([*paths,additional])
                else:command[1:1]=['-cp',additional]
                return real_run(command,*positional,**options)
            subprocess.run=reused_run
        if name in('native_contracts','native_contract_tail','native_retained_parity','source_composition','resource_required_profiles'):
            native=importlib.import_module('test_vfx_stage_native_compiler')
            native.FOLDER=native_dir;native.EXECUTABLE=native_dir/'solum-vfx-stage-compiler';native.identity()
            if name=='native_contracts':
                # NativeStageTests.compare uses the verified typed C++24
                # baseline, not obsolete Python GLSL spelling. Pin both the
                # retained executable and its receipt for resumable evidence.
                extra_pins.extend((root/'_work/vfx_stage_compiler_native_24/solum-vfx-stage-compiler',
                                   root/'_work/vfx_stage_compiler_native_24/build_receipt.json',
                                   root/'_work/vfx_core111_java_profiles_02/classes.jar',
                                   root/'_work/vfx_core111_java_profiles_02/compile_receipt.json'))
            original=native.run
            def traced(source,spirv=False):
                operators=sorted({i['op']for stage in list(source.get('stages',{}).values())+list(source.get('functions',{}).values())
                    for i in stage.get('instructions',[])})
                record=dict(operations=operators,source_sha256=__import__('hashlib').sha256(
                    json.dumps(source,sort_keys=True,allow_nan=False).encode()).hexdigest())
                try:value=original(source,spirv=spirv)
                except Exception as error:
                    record.update(status='REJECTED',reason=str(error)[-900:]);raise
                else:record['status']='COMPILED';return value
                finally:observed.append(record)
            native.run=traced
        if name=='java_public_profiles':
            target=root/'_work/vfx_core111_java_profiles_02'
            extra_pins.append(root/'tools/java/com/solum/engine/vfx/SolumVfxCore111ProfilesCheck.java')
            # Preparation is an immutable input for the entire aggregate.
            # Repacking this shared jar here invalidates earlier packets even
            # when the source bytes are identical. Compile once beforehand;
            # never overwrite a pinned executable in the middle of a run.
            stamp_path=target/'compile_receipt.json';stamp=json.loads(stamp_path.read_bytes())
            analysis.core.need(stamp.get('status')=='TARGETED_JAVA_COMPILE_PASS'
                and analysis.sha(target/'classes.jar')==stamp.get('artifact_sha256'),
                'CURRENT_JAVA_TEST_ARTIFACT_REQUIRED')
            for file,pin in stamp['inputs_sha256'].items():
                analysis.core.need(analysis.sha(file)==pin,'JAVA_TEST_SOURCE_CHANGED:'+file)
            outcomes.append(dict(id='compile_current_canonical_owners',status='PASS',
                reason='SOURCE_HASH_MATCHED_PRECOMPILED_ARTIFACT_NOT_REBUILT',receipt=str(stamp_path)))
            extra_pins.append(stamp_path)
            helper=root/'tools/java/com/solum/engine/vfx/SolumVfxCore111ProfilesCheck.java'
            classes=target/'profile_classes';classes.mkdir(exist_ok=True)
            filament=root/'_work/device_twin_java_prereq/filament/classes.jar'
            classpath=str(target/'classes.jar')+':'+str(filament)
            compiled=subprocess.run(['javac','-J-Xmx128m','-sourcepath','','-cp',classpath,'-d',str(classes),str(helper)],
                capture_output=True,text=True,timeout=20)
            if compiled.returncode:raise RuntimeError('JAVA_PROFILE_FIXTURE_COMPILE:'+compiled.stderr[-2200:])
            invoked=subprocess.run(['java','-Xmx128m','-cp',str(classes)+':'+classpath,
                'com.solum.engine.vfx.SolumVfxCore111ProfilesCheck'],capture_output=True,text=True,timeout=20)
            if invoked.returncode:raise RuntimeError('JAVA_PROFILE_FIXTURE_RUN:'+invoked.stderr[-2200:])
            for line in invoked.stdout.splitlines():
                label,group,state,reason=line.split('\t',3)
                outcomes.append(dict(id=label,group=group,status='PASS'if state=='ADMITTED'else'REQUIRED_PROFILE_REJECTED',reason=reason,
                    classification='CONFIRMED_ADMISSION_GAP'if label.startswith('required_')else'BASELINE_CONTROL'))
            extra_pins+=[helper,root/'tools/compile_vfx_authoring.py',target/'classes.jar',filament]
        elif name=='native_retained_parity':
            reference=root/'_work/vfx_stage_compiler_native_24'
            stamp=json.loads((reference/'build_receipt.json').read_bytes());binary=reference/'solum-vfx-stage-compiler'
            analysis.core.need(stamp['status']=='CPP_STAGE_SOURCE_COMPILER_BUILD_PASS'
                and analysis.sha(binary)==stamp['stage_compiler_sha256'],'RETAINED_CPP_REFERENCE_BINARY_CHANGED')
            extra_pins+=[binary,reference/'build_receipt.json']
            cases={'baseline':native.fixture(),'math':native.math_fixture()[0],'matrix':native.matrix_fixture()[0],
                'positions':native.position_fixture()[0],'vectors':native.vector_source_fixture()[0],
                'scalar_types':native.scalar_batch_fixture()[0],'composed_stages':native.composition_numeric_fixture()[0]}
            for key,value in native.examples().items():
                if value['kind']=='stage':cases['doc_'+key]=value['source']
            for label,source in cases.items():
                try:
                    raw=json.dumps(source,sort_keys=True,separators=(',',':'))
                    prior=subprocess.run([str(binary)],input=raw,text=True,capture_output=True,timeout=15)
                    analysis.core.need(prior.returncode==0,'RETAINED_CPP_REFERENCE_REJECTED:'+prior.stderr[-500:])
                    current=native.run(source)
                    analysis.core.need(current==json.loads(prior.stdout),'CPP_CURRENT_VS_RETAINED_EXACT_OUTPUT_MISMATCH')
                except Exception as error:outcomes.append(dict(id=label,status='FAIL',reason=str(error)[-2000:]))
                else:outcomes.append(dict(id=label,status='PASS',comparison='EXACT_CPP24_CPP26_NO_NORMALIZATION'))
        elif name=='resource_required_profiles':
            resources=importlib.import_module('test_vfx_resource_programme')
            source=resources.source_fixture()
            specifications=[('existing_gpu_counter_arrays',None,None),
                ('required_source_cpu_counter','semantics','UE51_CPU'),
                ('required_cpu_to_gpu_sync','sync','CPU_TO_GPU'),
                ('required_gpu_to_cpu_sync','sync','GPU_TO_CPU'),('required_bidirectional_sync','sync','BOTH')]
            for label,field,value in specifications:
                candidate=copy.deepcopy(source)
                if field:candidate['resources']['Counter'][field]=value
                try:native.run(candidate,spirv=True)
                except Exception as error:
                    outcomes.append(dict(id=label,status='REQUIRED_PROFILE_REJECTED',reason=str(error)[-1400:],
                        classification='CONFIRMED_ADMISSION_GAP'if field else'UNEXPECTED_REGRESSION',
                        source_change={field:value}if field else{},
                        repair_owner='apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h',
                        repair='Bind declared CPU execution/resource sync through existing arena/controller;do not just remove rejection or substitute NONE.'))
                else:outcomes.append(dict(id=label,status='PASS'))
        else:
            suite_members=None
            if name.startswith('ue_'):
                sys.path.insert(0,str(root))
                sys.path.insert(0,str(root/'tools/ue_asset_tool/src'))
                sys.path.insert(0,str(root/'tools/ue_asset_tool/tests'))
                selected=plan.get('modules')or(['test_module_eval','test_module_graph','test_birth_program','test_material_functions','test_curve_lut']
                    if name=='ue_importer_contracts'else['test_imported_curve_runtime']if name=='ue_runtime_curves'else['test_imported_particle_runtime'])
                suite_members=[]
                for module_name in selected:
                    module=importlib.import_module(module_name)
                    for item in module.__dict__.values():
                        if not isinstance(item,type)or not issubclass(item,unittest.TestCase)or item.__module__!=module.__name__:continue
                        methods=unittest.defaultTestLoader.getTestCaseNames(item)
                        if name.startswith('ue_runtime_clocks'):
                            if item.__name__=='SpawnRateRuntimeTests':methods=methods[:13]if name.endswith('_a')else methods[13:]
                            elif name.endswith('_a'):continue
                        suite_members.extend(item(n)for n in methods)
            elif name=='native_geometry':
                cls=importlib.import_module('test_vfx_core_native_geometry').NativeGeometryTests
                names=unittest.defaultTestLoader.getTestCaseNames(cls)
            elif name in('native_contracts','native_contract_tail','source_composition'):
                cls=native.NativeStageTests if name in('native_contracts','native_contract_tail')else native.SourceCompositionTests
                excluded={'test_jni_public_provider_keeps_canonical_packet_and_admission','test_jni_canonical_transport_and_bad_units'}
                names=[n for n in unittest.defaultTestLoader.getTestCaseNames(cls)if n not in excluded]
                if name=='native_contract_tail':names=['test_source_vector_comparison_interpolation_batch_and_rejections']
            elif name=='material_functions':
                module=importlib.import_module('test_vfx_material_program');cls=module.MaterialProgramTests
                names=[n for n in unittest.defaultTestLoader.getTestCaseNames(cls)if n in {
                    'test_height_warp_uses_source_difference_and_existing_gpu_kernel','test_height_warp_controls_fail_before_any_artifact',
                    'test_directional_warp_is_typed_gpu_math_with_verified_sampler_contract',
                    'test_sampler_contract_rejects_unknown_modes_and_conflicting_reuse','test_warp_inputs_and_vector_widths_fail_closed',
                    'test_lit_surface_uses_existing_pbr_kernel_with_separate_color_emission',
                    'test_lit_contract_does_not_relax_legacy_or_accept_unbound_outputs',
                    'test_dynamic_parameter_is_per_particle_with_explicit_default_and_layout',
                    'test_dynamic_parameter_default_must_be_four_finite_numbers',
                    'test_flipbook_uses_particle_frames_and_preserves_particle_age','test_flipbook_rejects_invalid_or_conflicting_grids',
                    'test_particle_clock_functions_are_not_presentation_uniforms','test_compiles_functions_using_existing_kernel_with_honest_origin',
                    'test_rejects_cycle_missing_dependency_unknown_input_and_nonfinite','test_source_default_exposure_is_unchanged',
                    'test_order_independent_lowering_and_distortion_composition','test_each_advertised_function_has_executable_lowering',
                    'test_instance_override_reuses_program_and_changes_only_declared_uniform'}]
            elif name=='resource_catalog':
                cls=importlib.import_module('test_vfx_resource_catalog').ResourceCatalogTests
                names=unittest.defaultTestLoader.getTestCaseNames(cls)
            else:raise ValueError('UNREVIEWED_EXECUTION_PACKET')
            members=suite_members if suite_members is not None else[cls(n)for n in names]
            if name=='ue_source_capability_profiles':
                # Validate the caller/control first,then broad independent
                # groups,then remaining members. Avoid spending the whole
                # bounded pass on the first group's deeper source packages.
                ranks={};order={}
                for case in members:
                    method=getattr(type(case),case._testMethodName);group=getattr(method,'_vfx_group','')
                    ordinal=ranks.get(group,0);ranks[group]=ordinal+1
                    tier=(0 if 'test_controlled_caller_fixture'in case.id()else
                        1 if 'InterfaceProfileTests'in case.id()else 2 if 'AdditionalRendererProfileTests'in case.id()else 3)
                    order[case.id()]=(tier,ordinal,group,case.id())
                members.sort(key=lambda c:order[c.id()])
            # Persist the dependency key BEFORE running cases. An outer guard
            # must not erase completed independent results on a slow fixture.
            _,registry=analysis.core.read()
            resume_files={Path(__file__).resolve(),Path(analysis.__file__).resolve(),*extra_pins}
            for row in registry:
                if row['id']in plan['groups']:
                    resume_files.update((root/ref['path']).resolve()for ref in row['owner_assessment']['source_refs'])
            for module in list(sys.modules.values()):
                file=getattr(module,'__file__',None)
                if file and Path(file).suffix=='.py'and Path(file).resolve().is_relative_to(root.resolve()):
                    resume_files.add(Path(file).resolve())
            resume_pins={str(p):analysis.sha(p)for p in resume_files if p.is_file()}
            planned=[case.id()for case in members]
            harness={str(Path(__file__).resolve()),str(Path(analysis.__file__).resolve())}
            old_resume=previous.get('resume_pins',{})
            reusable=(bool(old_resume)and previous.get('planned_cases')==planned
                and {p:h for p,h in old_resume.items()if p not in harness}==
                    {p:h for p,h in resume_pins.items()if p not in harness}
                and all(analysis.sha(p)==h for p,h in previous.get('input_pins',{}).items()if p not in harness))
            # Reviewed harness-only change:only methods explicitly selecting
            # old APK classes need repeating after runtime classpath repair.
            affected=set()
            # A short-case watchdog is not a functional failure. Retry only
            # previously interrupted cases, once, in a single-case worker.
            # Keep the external90s/oneCPU/RSS guard and every assertion.
            extended={c['id'] for c in previous.get('cases',[]) if
                (c['status']in('TEST_INFRA_TIMEOUT','RUNNING') or
                 c['status']=='ERROR' and 'GeneratorExit' in c.get('reason','')
                 and 'CaseBudgetExceeded' in previous.get('reason',''))
                and c.get('budget_s',30)<60}
            affected.update(extended)
            if name.startswith('ue_'):
                prior_revision=previous.get('java_artifact_reuse',{}).get('version')
                for case in members:
                    source=inspect.getsource(getattr(type(case),case._testMethodName))
                    if (prior_revision not in(2,3)and 'apps/engine/build'in source)or(
                            prior_revision==2 and ('com/google/android/filament'in source or 'package com.google.android.filament'in source)):
                        affected.add(case.id())
            if name=='native_geometry':
                affected.update(c['id']for c in previous.get('cases',[])if c['status']=='ERROR'
                    and 'OUTSIDE_REVIEWED_SOURCE_EVIDENCE_ROOTS'in c.get('reason',''))
            result['classpath_repair_rerun_cases']=sorted(affected)
            if reusable:
                reused_evidence_pins={p:h for p,h in previous.get('input_pins',{}).items()if p not in harness}
                outcomes.extend(c for c in previous.get('cases',[])if c.get('id')in planned
                    and c.get('id')not in affected and c.get('status')not in('RUNNING',))
                observed.extend(previous.get('compiler_observations',[]))
            completed_ids={c['id']for c in outcomes}
            result.update(resume_pins=resume_pins,planned_cases=planned,
                input_pins={**resume_pins,**reused_evidence_pins},
                reused_cases=len(completed_ids),case_budget_s=30,chunk_budget_s=42)
            members=[case for case in members if case.id()not in completed_ids]
            long_cases=[case for case in members if case.id()in extended]
            if long_cases:members=long_cases[:1]
            budget=60 if long_cases else 30
            result.update(case_budget_s=budget,single_extended_case=bool(long_cases))
            chunk_start=time.monotonic()
            class CaseBudgetExceeded(Exception):pass
            def case_deadline(signum,frame):raise CaseBudgetExceeded('TEST_CASE_TIME_BUDGET_'+str(budget)+'S_NOT_ENGINE_FAILURE')
            old_alarm=signal.signal(signal.SIGALRM,case_deadline)
            class Collect(unittest.TestResult):
                def startTest(self,test):
                    super().startTest(test);self.started=time.monotonic()
                    self.current=dict(id=test.id(),status='RUNNING',budget_s=budget);outcomes.append(self.current);save()
                    method=getattr(type(test),test._testMethodName)
                    if hasattr(method,'_vfx_group'):self.current['group']=method._vfx_group
                    if hasattr(method,'_vfx_member'):self.current['member']=method._vfx_member
                def stopTest(self,test):
                    signal.alarm(0);super().stopTest(test)
                    self.current['elapsed_s']=round(time.monotonic()-self.started,4)
                    observations=getattr(test,'_vfx_observations',None)
                    if observations:self.current['observations']=observations
                    if time.monotonic()-chunk_start>=42:self.stop()
                    save()
                def addSuccess(self,test):super().addSuccess(test);self.current['status']='PASS';save()
                def addFailure(self,test,error):
                    super().addFailure(test,error);self.current.update(status='FAIL',reason=self._exc_info_to_string(error,test)[-3000:]);save()
                def addError(self,test,error):
                    super().addError(test,error)
                    item=dict(id=test.id(),status=getattr(error[1],'diagnostic_status',
                        'TEST_INFRA_TIMEOUT'if isinstance(error[1],(CaseBudgetExceeded,subprocess.TimeoutExpired))else'ERROR'),
                        reason=self._exc_info_to_string(error,test)[-3000:])
                    if hasattr(error[1],'evidence'):item['evidence']=error[1].evidence
                    if getattr(self,'current',{}).get('id')==test.id():self.current.update(item)
                    else:outcomes.append(item)
                    save()
                def addSkip(self,test,reason):super().addSkip(test,reason);self.current.update(status='SKIPPED',reason=reason);save()
                def addSubTest(self,test,subtest,error):
                    super().addSubTest(test,subtest,error)
                    if error:
                        self.current['status']='FAIL'
                        self.current.setdefault('independent_subtest_failures',[]).append(dict(id=str(subtest),reason=self._exc_info_to_string(error,test)[-1800:]));save()
            for case in members:
                def bounded(method,original=case._callTestMethod):
                    return call_test_method_bounded(original,method,budget)
                case._callTestMethod=bounded
            try:unittest.TestSuite(members).run(Collect())
            finally:signal.alarm(0);signal.signal(signal.SIGALRM,old_alarm)
            attempted={c['id']for c in outcomes if c['status']!='RUNNING'}
            result['remaining_cases']=[case for case in planned if case not in attempted]
        result['status']='PASS_SCOPED_PROFILE'if outcomes and all(r['status']=='PASS'for r in outcomes)else'HAS_INDEPENDENT_FINDINGS'
        if result.get('remaining_cases'):result['status']='MORE_CASES_REMAINING'
    except Exception as error:
        result.update(status='PACKET_SETUP_OR_EXECUTION_ERROR',reason=traceback.format_exc()[-3000:])
    # Fingerprint real loaded tool code and relevant owners,not the whole repo.
    _,rows=analysis.core.read();files={Path(__file__).resolve(),Path(analysis.__file__).resolve(),*extra_pins,*map(Path,reused_evidence_pins)}
    for row in rows:
        if row['id']in plan['groups']:files.update((root/r['path']).resolve()for r in row['owner_assessment']['source_refs'])
    for module in list(sys.modules.values()):
        files.update(getattr(module,'EVIDENCE_INPUTS',()))
        path=getattr(module,'__file__',None)
        if path and Path(path).suffix=='.py'and Path(path).resolve().is_relative_to(root.resolve()):files.add(Path(path).resolve())
    if name in('native_contracts','native_contract_tail','native_retained_parity','source_composition','resource_required_profiles'):
        stamp=json.loads((native_dir/'build_receipt.json').read_bytes());files.update(map(Path,stamp['inputs_sha256']));files.add(native_dir/'solum-vfx-stage-compiler')
    result['input_pins']={str(p):analysis.sha(p)for p in files if p.is_file()}
    save();print(json.dumps(dict(packet=name,status=result['status'],cases=len(outcomes))))

def execute_packets():
    results={};guard=analysis.core.LAB/'src/run_bounded.py'
    for name in sorted(analysis.EXECUTION_PACKETS,key=lambda n:n=='ue_source_capability_profiles'):
        output=analysis.core.LAB/'evidence'/('core_c4_all111_exec_'+name+'.json')
        if output.exists():
            old=json.loads(output.read_bytes());pins=old.get('input_pins',{})
            try:
                changed=[p for p,pin in pins.items()if analysis.sha(p)!=pin]
                harness={str(Path(__file__).resolve()),str(Path(analysis.__file__).resolve())}
                # Reviewed expansion only:old unittest selections and tested
                # modules are unchanged;new Java/parity/tail packets added.
                current=bool(pins)and set(changed)<=harness
            except (ValueError,OSError):current=False;changed=[]
            if current and old.get('status')in('PASS_SCOPED_PROFILE','HAS_INDEPENDENT_FINDINGS')and(
                    not name.startswith('ue_')or old.get('java_artifact_reuse',{}).get('version')==3)and not(
                    any(c['status']=='TEST_INFRA_TIMEOUT' and c.get('budget_s',30)<60 for c in old.get('cases',[])))and not(
                    name=='native_geometry'and any(c['status']=='ERROR'and 'OUTSIDE_REVIEWED_SOURCE_EVIDENCE_ROOTS'in c.get('reason','')
                        for c in old.get('cases',[]))):
                results[name]=dict(old,reuse='TESTED_IMPLEMENTATION_DEPENDENCIES_UNCHANGED',
                    harness_expansion_review=dict(changed=changed,scope='Added independent packets;existing unittest methods/selections and all tested owner/module/binary pins unchanged. No new whole-group credit.'));continue
            guard_receipt=analysis.core.LAB/'evidence'/('core111_exec_'+name+'_bounded.json')
            if name=='native_contracts'and guard_receipt.exists()and old.get('cases'):
                prior_guard=json.loads(guard_receipt.read_bytes())
                if current and prior_guard.get('reason_code')=='TIME_BUDGET':
                    results[name]=dict(old,status='RETAINED_PARTIAL_GUARD_STOP',
                        next='Separate native_contract_tail completes sole interrupted method;original oracle failures retained,not hidden.')
                    results[name]['cases']=[dict(c,status='DELEGATED_TO_NATIVE_CONTRACT_TAIL')if c['status']=='RUNNING'else c
                        for c in old['cases']]
                    continue
        progress=None
        while True:
            print('EXECUTE_PACKET '+name,flush=True)
            command=[sys.executable,'-B',str(guard),'--cpu-check','--seconds','90','--name','core111_exec_'+name,
                '--',sys.executable,'-B',str(Path(__file__).resolve()),'--worker',name]
            completed=subprocess.run(command,capture_output=True,text=True,timeout=110)
            receipt=analysis.core.LAB/'evidence'/('core111_exec_'+name+'_bounded.json')
            bounded=json.loads(receipt.read_bytes())if receipt.exists()else{}
            if output.exists():result=json.loads(output.read_bytes())
            else:result=dict(packet=name,status='NOT_EXECUTED',cases=[])
            result['guard']=dict(status=bounded.get('status'),reason=bounded.get('reason_code'),path=str(receipt))
            if completed.returncode or bounded.get('status')!='PASS':
                result['status']='GUARD_OR_PROCESS_BLOCKED';break
            if result.get('status')!='MORE_CASES_REMAINING':break
            signature=tuple(sorted((c['id'],c['status'],c.get('budget_s',30))
                for c in result.get('cases',[])if c['status']!='RUNNING'))
            if signature==progress:
                result.update(status='TEST_RUNNER_NO_PROGRESS',reason='Stop this packet;continue independent packets.');break
            progress=signature
        results[name]=result
    return results


def functional_findings(execution):
    """Actionable execution failures,separate from missing acceptance papers.

    Categories route review;they are not automatic engine-defect verdicts.
    Raw per-output errors and pinned inputs stay in functional_execution.
    """
    findings=[]
    for name,packet in execution.items():
        for case in packet.get('cases',[]):
            state=case['status']
            if state in('PASS','RUNNING','DELEGATED_TO_NATIVE_CONTRACT_TAIL'):continue
            evidence=case.get('evidence',{});reason=case.get('reason','')
            owner='tools/vfx_core_test_111.py';category='TEST_FAILURE_REQUIRES_CAUSAL_REVIEW'
            if state=='TEST_INFRA_TIMEOUT':category='TEST_BUDGET_NOT_ENGINE_DEFECT'
            elif evidence.get('stage')=='EXTRACTION':category='SOURCE_FIXTURE_DECODING_BOUNDARY'
            elif evidence.get('stage')=='SOURCE_CALL_BINDING':
                category='SOURCE_DI_DISPATCH_ADMISSION_BOUNDARY';owner='tools/ue_asset_tool/src/ueassettool/module_graph.py'
            elif evidence.get('rejections'):
                category='SOURCE_PROFILE_ADMISSION_REQUIRES_SEMANTIC_REVIEW';owner='tools/ue_asset_tool/src/ueassettool/module_graph.py'
            elif name=='resource_required_profiles':
                category='REQUIRED_RESOURCE_PROFILE_REJECTED';owner='apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h'
            elif name=='java_public_profiles' and case['id']in SOURCE_PROFILE_MISMATCHES:
                category='SOURCE_REQUIREMENT_PROFILE_MISMATCH_REQUIRES_REPLACEMENT'
                owner='tools/java/com/solum/engine/vfx/SolumVfxCore111ProfilesCheck.java'
            elif name=='java_public_profiles':
                category='REQUIRED_CANONICAL_PROFILE_REJECTED';owner='apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRecipeCompiler.java'
            elif name in('native_contracts','native_contract_tail'):
                category='NATIVE_VS_LEGACY_ORACLE_REVIEW_NOT_AUTOMATIC_ENGINE_DEFECT';owner='tools/test_vfx_stage_native_compiler.py'
            elif 'test_presenter_clock_method_'in case['id']:
                category='STALE_EXTRACTED_PRESENTER_FIXTURE';owner='tools/ue_asset_tool/tests/test_imported_particle_runtime.py'
            elif 'test_source_world_origin_is_current_'in case['id']:
                category='TEST_COUNTS_CONSTRUCTOR_CAMERA_INPUTS_WITH_ORIGIN_METHOD';owner='tools/ue_asset_tool/tests/test_imported_particle_runtime.py'
            elif 'test_failure_does_not_hide_independent_calls_'in case['id']:
                category='UNTRIAGED_TRANSLATOR_CALL_COUNT';owner='tools/ue_asset_tool/src/ueassettool/birth_program.py'
            findings.append(dict(OWNER=owner,REASON_CODE=category,
                INPUT_STATE=dict(packet=name,case=case['id'],group=case.get('group'),member=case.get('member')),
                EXPECTED=SOURCE_PROFILE_MISMATCHES[case['id']]if category=='SOURCE_REQUIREMENT_PROFILE_MISMATCH_REQUIRES_REPLACEMENT'
                    else'selected declared profile executes or admits through its current owner;no guessed dependencies/defaults',
                ACTUAL=dict(status=state,reason=reason,per_output_rejections=evidence.get('rejections',[])),
                ACTION_TAKEN='retain fail-closed hook rejection;replace the wrongly mapped source requirement challenge;no group credit'
                    if category=='SOURCE_REQUIREMENT_PROFILE_MISMATCH_REQUIRES_REPLACEMENT'
                    else'retain independent findings after shared repair;no unknown execution or VERIFIED promotion;review exact cause',
                evidence_pointer='functional_execution.'+name+'.cases',whole_group_credit=0))
    return findings

def run(path,execution=None):
    data=json.loads(Path(path).read_bytes());plan,rows=analysis.core.read()
    analysis.core.need(data['schema']=='solum.vfx.all111.analysis/v1'and data['total']==len(rows)==111,'ALL111_ANALYSIS_REQUIRED')
    analysis.core.need(data['registry_sha256']==analysis.sha(data['registry']),'REGISTRY_CHANGED_AFTER_ANALYSIS')
    indexed={g['id']:g for g in data['groups']}
    analysis.core.need(set(indexed)=={r['id']for r in rows}and len(data['groups'])==111,'NO_DROPPED_OR_DUPLICATE_GROUP')
    results=[]
    for row in rows:
        g=indexed[row['id']];issues=[];checks=0
        def check(ok,reason,actual,kind='PROOF_DEFECT'):
            nonlocal checks
            checks+=1
            if not ok:issues.append(dict(OWNER=row['id'],REASON_CODE=reason,kind=kind,
                INPUT_STATE=row['implementation_package'],EXPECTED='complete frozen-group evidence',ACTUAL=actual,
                ACTION_TAKEN='retain failure;continue independent checks/groups;no acceptance'))
        check(g['frozen_scope']==analysis.frozen(row),'FROZEN_REQUIREMENT_CHANGED','analysis must retain every original member/facet')
        for ref in g['source_checks']:
            try:
                current=analysis.sha(analysis.core.ROOT/ref['path'])
                check(current==ref.get('current_sha256'),'SOURCE_CHANGED_AFTER_ANALYSIS',ref['path'],'DEPENDENCY_CHANGE')
            except (ValueError,OSError)as error:check(False,'SOURCE_UNAVAILABLE',str(error),'UNAVAILABLE')
        acceptance=g['whole_proof']
        if not acceptance:
            check(False,'NO_COMPLETE_EXECUTABLE_GROUP_PROOF',dict(
                source_members=len(row['variants']),reviewed_remainders=g['remaining_requirements'],
                required_facets=['every source member/type/arity/semantics/edge',
                    'ordinary native consumer','resource/time/space/lifetime/error bindings','conditional renderer/material evidence']),
                'COVERAGE_UNAVAILABLE')
            # Do not turn retained partial receipts or a trivial example into
            # hundreds of invented tests. Exact original members remain listed.
            state='UNAVAILABLE_FULL_GROUP_EVIDENCE'
        else:
            try:
                proof_path=Path(acceptance['path'])
                check(analysis.sha(proof_path)==acceptance['sha256'],'PROOF_HASH_MISMATCH',str(proof_path))
                proof=json.loads(proof_path.read_bytes())
                check(proof.get('capability_id')==row['id'],'WRONG_GROUP',proof.get('capability_id'))
                check(proof.get('frozen_scope')==analysis.frozen(row),'PROOF_SCOPE_REDUCED','original frozen scope differs')
                check(proof.get('status')=='CORE_C4_WHOLE_GROUP_REVIEWED'and proof.get('whole_group_credit')==1,
                    'PARTIAL_PROOF_NOT_WHOLE',proof.get('status'))
                check(not proof.get('remaining_required'),'REMAINING_REQUIRED',proof.get('remaining_required'))
                members=proof.get('member_requirements',[])
                check(len(members)==len(row['variants'])and{m.get('identity')for m in members}=={v['identity']for v in row['variants']},
                    'MISSING_SOURCE_MEMBERS','member set/count')
                for member in members:
                    for facet in('types','arity','semantics','edges','source_authority','target_evidence'):
                        check(bool(member.get(facet)),'MEMBER_FACET_UNAVAILABLE',dict(member=member.get('identity'),facet=facet),'COVERAGE_UNAVAILABLE')
                for facet in('ordinary_consumer','resources','time_space','lifetime_restore','error_behavior','conditional_facets'):
                    check(bool(proof.get('shared_requirements',{}).get(facet)),'SHARED_FACET_UNAVAILABLE',facet,'COVERAGE_UNAVAILABLE')
                pins=proof.get('source_pins',{})
                expected={str((analysis.core.ROOT/r['path']).resolve())for r in row['owner_assessment']['source_refs']}
                check(expected<=set(pins),'SOURCE_PINS_MISSING',sorted(expected-set(pins)))
                for name,pin in pins.items():
                    try:check(analysis.sha(name)==pin,'PROOF_DEPENDENCY_CHANGED',name,'DEPENDENCY_CHANGE')
                    except (ValueError,OSError)as error:check(False,'PIN_UNAVAILABLE',str(error),'UNAVAILABLE')
                evidence=proof.get('evidence_files',[]);check(bool(evidence),'EVIDENCE_EMPTY','none')
                for entry in evidence:
                    try:
                        check(analysis.sha(entry['path'])==entry['sha256'],'EVIDENCE_HASH_CHANGED',entry['path'])
                        if entry.get('required_status'):
                            actual=json.loads(Path(entry['path']).read_bytes()).get('status')
                            check(actual==entry['required_status'],'EVIDENCE_NOT_PASS',dict(path=entry['path'],status=actual))
                    except (KeyError,ValueError,OSError)as error:check(False,'EVIDENCE_UNAVAILABLE',str(error),'UNAVAILABLE')
                target=proof.get('ordinary_target',{})
                check(target.get('native_receipt')in{e.get('path')for e in evidence},'ORDINARY_TARGET_NOT_PINNED',target.get('native_receipt'))
                for flag in('main_component_connected','default_native_provider_connected','renderer_material_evidence_scope'):
                    check(bool(target.get(flag)),'ORDINARY_TARGET_FACET_MISSING',flag,'COVERAGE_UNAVAILABLE')
                try:
                    analysis.sha(target['native_receipt']) # scope guard before opening any target JSON
                    native=json.loads(Path(target['native_receipt']).read_bytes())
                    for flag in('main_component_connected','default_native_provider_connected','canonical_publication_restore','restored_document_gpu_executed'):
                        check(native.get(flag)is True,'ORDINARY_EXECUTION_NOT_PROVEN',flag,'COVERAGE_UNAVAILABLE')
                    check(native.get('status')=='PASS','ORDINARY_EXECUTION_FAILED',native.get('status'))
                except (KeyError,ValueError,OSError)as error:check(False,'ORDINARY_EXECUTION_UNAVAILABLE',str(error),'UNAVAILABLE')
                state='RETAINED_PROOF_CURRENT_NOT_FRESH_RUNTIME'if not issues else'DEPENDENCY_REVIEW_REQUIRED'if all(i['kind']=='DEPENDENCY_CHANGE'for i in issues)else'PROOF_NOT_CURRENT_OR_INCOMPLETE'
            except (KeyError,ValueError,OSError)as error:
                check(False,'WHOLE_PROOF_UNAVAILABLE',str(error),'UNAVAILABLE');state='PROOF_UNAVAILABLE'
        packets={name:value for name,value in (execution or {}).items()if row['id']in value.get('groups',analysis.EXECUTION_PACKETS[name]['groups'])}
        attempted=[]
        for name,packet in packets.items():
            explicit=analysis.EXECUTION_PACKETS[name].get('case_groups_explicit',False)
            for case in packet.get('cases',[]):
                if case['status']in('RUNNING','SKIPPED','TEST_INFRA_TIMEOUT','DELEGATED_TO_NATIVE_CONTRACT_TAIL'):continue
                if explicit:
                    if case.get('group')!=row['id']:continue
                    evidence=case.get('evidence',{})
                    if evidence.get('stage')=='EXTRACTION':continue
                    if case['status']=='ERROR':continue
                    if case['status']=='REQUIRED_PROFILE_REJECTED'and not(
                            evidence.get('stage')=='SOURCE_CALL_BINDING'or evidence.get('observations')):continue
                elif packet.get('status')not in('PASS_SCOPED_PROFILE','HAS_INDEPENDENT_FINDINGS'):continue
                attempted.append(dict(packet=name,id=case['id'],status=case['status']))
        results.append(dict(id=row['id'],state=state,checks=checks,issues=issues,
            functional_packets=list(packets),functional_scope='SCOPED_ONLY_NOT_WHOLE_GROUP',
            attempted_functional_profiles=attempted,
            original_member_count=len(row['variants']),original_members=row['variants'],
            remaining_requirement_ids=g['remaining_requirements'],scoped_packet_count=len(packets)))
    states=dict(Counter(r['state']for r in results));issues=[i for r in results for i in r['issues']]
    result=dict(schema='solum.vfx.all111.test/v1',status='NOT_READY_FOR_C4_ACCEPTANCE'if issues else'RETAINED_ACCEPTANCE_CURRENT_NOT_FRESH_RUNTIME',
        groups_checked=111,states=states,registry_accepted_unchanged=plan['baseline']['verified_capabilities'],
        analysis_sha256=analysis.sha(path),checks=sum(r['checks']for r in results),
        issue_kinds=dict(Counter(i['kind']for i in issues)),results=results,new_verified=0,
        gpu_cases_executed=0,scope='Complete111 acceptance/evidence readiness test;NOTall111 functional/GPU tests.',
        analysis=str(path),feature_patch_started=True,
        repair_bundle=dict(id='SOURCE_TYPED_PAYLOAD_CURVE_TARGET_20261105',
            production=['typed bitcast/uint-word operations in existing native shader compiler',
                'exact shipped packed-float and four-output Bezier lowering',
                'source-context CPU/GPU target branch selection',
                'nominal NiagaraID int32 pair and explicit member conversion'],
            retained_repairs=['emitter-stage-local dependency identity',
                'pre-mutation current-view material-provider validation',
                'exact enum exports without unrelated graph/dependency scans'],
            scope='Shared native SSA/source-lowering bundle;scoped ordinary main GPU evidence is linked separately,not all111 acceptance',
            test_oracle='Pinned source HLSL/UE5.1.1 semantics plus literal numeric GPU/main controls;retained CPP24 regression is not independent UE runtime evidence',
            whole_group_credit=0))
    result['related_scoped_target_evidence']=[
        dict(path=str(analysis.core.LAB/'target_integration'/name/'native.json'),
             sha256=analysis.sha(analysis.core.LAB/'target_integration'/name/'native.json'))
        for name in('core_shared_source27_gpu0b','core_shared_source27_gpu1',
                    'core_shared27_main0_gpu03','core_shared27_main1_gpu')]
    result['functional_execution']=execution or {}
    result['functional_case_record_count']=sum(len(v.get('cases',[]))for v in (execution or {}).values())
    result['functional_case_count']=sum(c['status']not in('RUNNING','DELEGATED_TO_NATIVE_CONTRACT_TAIL')
        for v in (execution or {}).values()for c in v.get('cases',[]))
    result['groups_with_declared_packets']=sum(bool(r['functional_packets'])for r in results)
    result['groups_with_scoped_execution']=sum(bool(r['attempted_functional_profiles'])for r in results)
    result['functional_case_states']=dict(Counter(c['status']for v in (execution or {}).values()for c in v.get('cases',[])))
    result['groups_without_functional_packet']=[r['id']for r in results if not r['attempted_functional_profiles']]
    result['all111_diagnostic_profiles_attempted']=result['groups_with_scoped_execution']==111
    result['full_111_functional_test_complete']=False
    result['scope']='All111 remain represented;actual scoped compiler/host/JNI execution attached. Full111 functional/GPU coverage is NOT complete. Evidence readiness is a separate check.'
    result['functional_findings']=functional_findings(execution or {})
    result['functional_finding_categories']=dict(Counter(f['REASON_CODE']for f in result['functional_findings']))
    result['source_requirement_alignment_complete']=False
    result['known_source_profile_mismatches']=SOURCE_PROFILE_MISMATCHES
    analysis.write(REPORT,json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    analysis.write(PUBLIC.with_suffix('.json'),json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    text=['ИСПОЛНЯЕМАЯ ДИАГНОСТИКА111 ГРУПП SOLUM VFX CORE',
        'Фактический диагностический охват:'+str(result['groups_with_scoped_execution'])+'/111.',
        'Приёмка C4 (другой критерий):'+result['status'],
        'Реестр сохранён:'+str(result['registry_accepted_unchanged'])+'/111;новых PASS не присвоено.',
        'Есть реальные compiler/host/JNI проверки ниже;новый GPU-прогон здесь не выполнялся.',
        'Полный функциональный тест111 ещё НЕзавершён. Частное исполнение не равно закрытию группы.',
        'Сопоставление тестов исходным требованиям НЕполное:выявлены3ошибочно назначенных профиля(VolumeCache≠volume renderer;Events≠SetParameter/LightPulse). Это задачи исправления тестов,не доказанные пробелы движка. Группы остаются открытыми.',
        'Состояния исполняемых случаев:'+json.dumps(result['functional_case_states'],ensure_ascii=False),
        'Групп без подключённого исполняемого пакета:'+str(len(result['groups_without_functional_packet'])),
        'Нет полного доказательства — не значит,что в проекте вообще нет тестов. Непривязанное покрытие не засчитывается.',
        'Состояния:'+json.dumps(states,ensure_ascii=False),'']
    text+=['Фактический диагностический охват:'+str(result['groups_with_scoped_execution'])+'/111.',
        'НЕпокрытые исполнением группы:'+','.join(result['groups_without_functional_packet']),
        'Исполнимые пакеты (не вся группа):',*[name+': '+v['status']+';случаев:'+str(len(v.get('cases',[])))for name,v in (execution or {}).items()],'',
        'Категории фактических сбоев/отказов (число случаев,НЕчисло дефектов движка):',
        *[key+': '+str(count)for key,count in result['functional_finding_categories'].items()],'',
        'Ниже ошибки выполнения;не путать с последующей отдельной проверкой старых acceptance-доказательств.']
    for finding in result['functional_findings']:
        state=finding['INPUT_STATE']
        text.extend([finding['REASON_CODE']+' | '+str(state['group']or state['packet'])+' | '+state['case'],
            'OWNER: '+finding['OWNER'],'ACTUAL: '+finding['ACTUAL']['reason'][-1000:]])
        for rejection in finding['ACTUAL']['per_output_rejections']:
            text.append('  '+str(rejection.get('backend',''))+' | '+str(rejection.get('output',''))+' | '+str(rejection.get('reason','')))
    text+=['','ОТДЕЛЬНО: ГОТОВНОСТЬ ПРЕЖНИХ WHOLE-GROUP ACCEPTANCE ДОКАЗАТЕЛЬСТВ (не диагноз кода):']
    for r in results:
        text.extend([r['id']+' | '+r['state']+' | вариантов:'+str(r['original_member_count']),
            *[i['REASON_CODE']+': '+str(i['ACTUAL'])for i in r['issues']],''])
    analysis.write(PUBLIC,'\n'.join(text)+'\n')
    return {k:result[k]for k in('status','groups_checked','states','functional_case_count','groups_with_scoped_execution','gpu_cases_executed')}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--analysis',type=Path,default=analysis.REPORT)
    parser.add_argument('--worker',choices=tuple(analysis.EXECUTION_PACKETS))
    parser.add_argument('--evidence-only',action='store_true',help='Explicit legacy check only;not the default functional diagnostic')
    args=parser.parse_args()
    if args.worker:worker(args.worker,analysis.core.LAB/'evidence'/('core_c4_all111_exec_'+args.worker+'.json'))
    else:print(json.dumps(run(args.analysis,{}if args.evidence_only else execute_packets()),ensure_ascii=False))
