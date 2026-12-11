"""Single bounded diagnostic process using an isolated native/dex candidate.

Run under run_bounded with live temperature. No installation or environment
settings mutations;no render/performance/product acceptance from state tests.
"""
import argparse,hashlib,json,os,subprocess,zipfile,shutil
from pathlib import Path
from build_vfx_programme_native import ROOT,sha,need

def population_fixture(build,data,fixture):
    need(build.get('overlay_scope')=='SOURCE_POPULATION_DIAGNOSTIC_ONLY','SOURCE_POPULATION_DEX_SCOPE_REQUIRED')
    need(data['schema']=='solum.source-gpu-population-fixture/v1'and data['status']=='COMPILE_PASS'
        and len(data['pairs'])==6 and not data['rejects'],'SOURCE_POPULATION_COMPLETE_FIXTURE_REQUIRED')
    for key in('inputs_sha256','source_code_sha256'):
        for path,digest in data[key].items():need(sha(path)==digest,'SOURCE_POPULATION_FIXTURE_INPUT_CHANGED:'+path)
    for pair in data['pairs']:
        for key in('spawn','update','compact'):
            entry=pair[key];need(sha(fixture/entry['file'])==entry['sha256'],'SOURCE_POPULATION_SHADER_CHANGED')
        if 'linked_consumer'in pair:
            consumer=pair['linked_consumer']
            for key in('initialize','update','seed','source'):
                entry=consumer[key];need(sha(fixture/entry['file'])==entry['sha256'],'LINKED_CONSUMER_FIXTURE_CHANGED')
            need(len(consumer['copies'])==len(pair['field_layout']),'LINKED_CONSUMER_ALL_FIELDS_REQUIRED')
            for source,copy in zip(pair['field_layout'],consumer['copies']):
                need(copy['name']==source['name']and copy['width']==source['width']
                    and copy['source_offset']==source['offset_vec4']*16,'LINKED_CONSUMER_FIELD_MAPPING')

def main():
    p=argparse.ArgumentParser();p.add_argument('--native',required=True);p.add_argument('--fixture',required=True);p.add_argument('--output',required=True)
    p.add_argument('--source-regression',action='store_true',help='Reuse unchanged original source six-pair fixture against changed native binding')
    p.add_argument('--source-population',action='store_true',help='Aggregate C++ SOURCE spawn/update/compaction controller over six retained pairs;not renderer parity')
    p.add_argument('--resident-owner',action='store_true',help='Exercise product C++ owner via diagnostic transport')
    p.add_argument('--vertex-port',action='store_true',help='Mechanical direct-GPU vertex consumer,not premium VFX')
    p.add_argument('--stage-factory',action='store_true',help='Explicit mesh input/source admission through product Java/JNI factory')
    p.add_argument('--presenter-overlay',type=Path,help='Verified changed-owner overlay for actual main component consumer')
    p.add_argument('--native-compiler',type=Path,help='Verified native cold producer for presenter proof;no Python child compiler')
    p.add_argument('--native-cold-proof',type=Path,help='Explicit scoped compiler receipt;does not replace historical whole-cold evidence')
    a=p.parse_args()
    need(not a.source_population or not any((a.source_regression,a.resident_owner,a.vertex_port,a.stage_factory,a.presenter_overlay)),
        'SOURCE_POPULATION_PROOF_MODE_CONFLICT')
    need(not a.native_compiler or a.presenter_overlay,'NATIVE_COMPILER_REQUIRES_MAIN_CONSUMER')
    need(not a.native_cold_proof or a.native_compiler,'COLD_PROOF_REQUIRES_NATIVE_COMPILER')
    native=Path(a.native).resolve();fixture=Path(a.fixture).resolve();out=Path(a.output).absolute()
    need(native.parent==(ROOT/'_work').resolve() and native.name.startswith('vfx_programme_native_'),'NATIVE_SCOPE')
    need(not out.exists(),'OUTPUT_EXISTS');out.mkdir(parents=True)
    receipt=dict(OWNER='F01_AUTHORED_NATIVE_DIAGNOSTIC',status='RUNNING',gpu_executed=False,production_runtime=False)
    def save():(out/'run.json').write_text(json.dumps(receipt,indent=2)+'\n')
    save()
    try:
        build=json.loads((native/'manifest.json').read_bytes())
        # The explicit main overlay is the complete selected Java closure.
        # Do not force an unrelated numeric/factory diagnostic DEX to finish
        # before using an independently stamped/verified native phase.
        phase_only=bool(a.presenter_overlay)and build.get('native_ready')is True
        need((build['status']=='PASS'or phase_only and build['status']in('NATIVE_PHASE_PASS','RUNNING_OVERLAY_RESUME'))
            and not build['active_jni_replaced'],'BUILD_REQUIRED')
        # Main-consumer mode has a separately current source-verified Java
        # overlay;do not mistake old diagnostic Java stamps for native deps.
        for path,digest in build['native_source_sha256' if a.presenter_overlay else 'source_sha256'].items():need(sha(path)==digest,'NATIVE_SOURCE_CHANGED')
        for path,digest in build.get('native_dependencies',{}).items():need(sha(path)==digest,'NATIVE_DEPENDENCY_CHANGED')
        need(sha(native/'libfilament-jni.so')==build['native_sha256'],'NATIVE_ARTEFACT_CHANGED')
        selected_overlay_sha256=build.get('overlay_sha256')
        if phase_only:
            for name,key in(('SolumVfxComputeProbe.o','object_sha256'),('SolumVfxStageExecutionJni.o','factory_object_sha256'),
                            ('SolumVfxDiagnosticPanic.o','panic_object_sha256')):
                need(sha(native/name)==build[key],'NATIVE_PHASE_OBJECT_CHANGED')
            receipt.update(native_phase_only=True,native_build_state=build['status'],
                           unused_generic_diagnostic_dex='NOT_REQUIRED_FOR_EXPLICIT_MAIN_OVERLAY')
        else:need(sha(native/'overlay.zip')==selected_overlay_sha256,'NATIVE_ARTEFACT_CHANGED')
        manifest=fixture/'manifest.json';data=json.loads(manifest.read_bytes())
        if a.source_population:
            population_fixture(build,data,fixture)
        elif a.stage_factory or a.presenter_overlay:
            need(not(a.stage_factory and a.presenter_overlay),'PROOF_MODE_CONFLICT')
            need(not a.vertex_port and not a.resident_owner and not a.source_regression,'PROOF_MODE_CONFLICT')
            need(build.get('backend_profile')=='OPT_IN_STORAGE_VERTEX' and build.get('product_jni_exports'),'FACTORY_NATIVE_PAIRING_REQUIRED')
            extended=data.get('native_added_inputs')
            fields_ok=data['fields']==3
            if data.get('core_bridge_inputs'):
                need(bool(a.native_compiler)and bool(a.presenter_overlay),'CORE_BRIDGE_NATIVE_MAIN_ONLY')
                required=sorted(['POSITION','TANGENTS','COLOR','UV0','UV1']+['CUSTOM'+str(i)for i in range(8)])
                need(data.get('native_frame_inputs')is True and data.get('frame_input_cases')in(7,10)
                    and data.get('all_vertex_semantics')==required,'CORE_BRIDGE_INPUT_PORT_CONTRACT')
                fields_ok=data['fields']==256
            if extended:
                need(bool(a.native_compiler)and bool(a.presenter_overlay),'ADDED_INPUT_NATIVE_MAIN_ONLY')
                profile=dict(version=1,source_field='User.bits',initial=-256,shift_counts=[2,3],expected=-8,
                    fold='LEFT',gate='Boolean::LogicAnd(CMP_EQ(shift,-8),delta>0,CMP_EQ(shift,-8))',
                    native_compiler=str(Path(a.native_compiler).resolve()),
                    baseline_manifest_sha256=sha(ROOT/'_work/vfx_vertex_fixture_factory_03/manifest.json'))
                complete_bits=dict(profile,version=2,
                    operators=['BitRShift','BitAnd','BitOr','BitXOr','BitNot','BitLShift'],
                    expected_results=[-8,0,-1,0,255,-2048],gate='ALL_SIX_BIT_RESULTS_AND_POSITIVE_DELTA')
                shared_math=dict(profile,version=3,
                    operators=['Exp','Exp2','Log','Log2','Pow','Rcp','RcpFast','Sqrt','RSqrt'],
                    expected_results=[0,0,11,16,0,0,0,256,0],gate='ALL_NINE_NUMERIC_RESULTS_AND_SOURCE_POWER')
                conditional=dict(shared_math,version=4,conditional_profiles=21,
                    gate='ALL_NINE_AND_SOURCE_POWER_AND21_CONDITIONAL_PROFILES')
                static_bool=dict(conditional,version=5,static_bool_constructors=5,dynamic_bool_operators=5,
                    gate='ALL_NINE_SOURCE_POWER_21PROFILES_FIVE_BOOL_STATIC_AND_DYNAMIC')
                scalar_batch=dict(profile,version=6,scalar_native_cases=18,rounding_source_functions=10,
                    gate='ALL_18_TYPED_BOUNDARIES_AND_TEN_ORIGINAL_ROUNDING_FUNCTIONS')
                position_batch=dict(profile,version=7,position_cases=17,
                    position_frame=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[1e12,-1e12,1e12]),
                    gate='ALL_17_NOMINAL_POSITION_RESULTS_WITH_DOUBLE_ORIGIN_SEED')
                composition_batch=dict(profile,version=8,composition_cases=40,
                    position_frame=position_batch['position_frame'],gate='ALL_40_SHARED_TYPED_RESULTS_AND_POSITIVE_DELTA')
                projection_batch=dict(composition_batch,version=9,projection_fields=256,
                    gate='ALL_40_SHARED_TYPED_RESULTS_HIGH_INDEX_GPU_PROJECTION')
                mixed_batch=dict(composition_batch,version=10,composition_cases=60,mixed_cases=20,
                    gate='ALL_60_TYPED_RESULTS_WITH_MIXED_LEFT_FOLDS_AND_POSITION_MADD')
                domain_batch=dict(mixed_batch,version=11,composition_cases=74,domain_cases=14,
                    gate='ALL_74_TYPED_RESULTS_WITH_SOURCE_WIDTH_AND_VECTOR_CONVERSION')
                execution_batch=dict(composition_batch,version=14,composition_cases=24,execution_cases=24,stable_output_gates=24,
                    position_frame=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[0,0,0]),
                    execution_profile='FIXED_POPULATION_ACCEPTED_SEQUENCE_V1',noise_profile='UE51_VECTOR_VM_NOISE',
                    gate='ALL_24_SOURCE_EXECUTION_CASES_STABLE_RESULTS_AND_STREAM_BOUNDS')
                source_math=False
                if extended.get('version')==15:
                    extra={'controlled_cases','controlled_source_sha256','expected_results'}
                    expected_keys=set(profile)|extra
                    source_math=(set(extended)==expected_keys and extended['gate']=='ALL_DECLARED_SOURCE_MATH_RESULTS_AND_POSITIVE_DELTA'
                        and all(extended[k]==v for k,v in profile.items()if k not in('version','gate'))
                        and type(extended['controlled_cases'])is int and 0<extended['controlled_cases']<=64
                        and len(extended['expected_results'])==extended['controlled_cases']
                        and len(extended['controlled_source_sha256'])==64)
                    # Hash verified fixture bytes are the authority;this is a
                    # diagnostic contract,not a source-parity certification.
                    need(source_math,'SOURCE_MATH_FIXTURE_CONTRACT')
                need(source_math or extended in (profile,complete_bits,shared_math,conditional,static_bool,scalar_batch,position_batch,composition_batch,projection_batch,mixed_batch,domain_batch,execution_batch),'ADDED_INPUT_FIXTURE_CONTRACT')
                fields_ok=data['fields']==(256 if extended==projection_batch else 6 if extended==position_batch else 4)
                if extended==projection_batch:
                    need(data['projection_source_indices']=={'COLOR':253,'POSITION':254,'UV0':255}
                        and data['projection_stride_bytes']==48,'PROJECTION_ADMITTED_LAYOUT')
            need(data['schema']=='solum.vfx.stage-factory-fixture/v1' and data['count']==3 and fields_ok,'FACTORY_FIXTURE_REQUIRED')
            need(set(data['files'])=={'programme.bin','fresh.bin','mesh.bin','factory.filamat','source.json'},'FACTORY_FIXTURE_CLOSURE')
            for name,digest in data['files'].items():need(sha(fixture/name)==digest,'FACTORY_FIXTURE_BYTES_CHANGED')
        elif a.vertex_port:
            need(not a.resident_owner and not a.source_regression,'PROOF_MODE_CONFLICT')
            need(build.get('backend_profile')=='OPT_IN_STORAGE_VERTEX','VERTEX_BACKEND_PROFILE_REQUIRED')
            need(data['schema']=='solum.vfx.vertex-port-fixture/v1' and data['count']==3
                and data['fields']==1 and data['position_field']==0,'VERTEX_FIXTURE_REQUIRED')
            need(set(data['files'])=={'INITIALIZE.spv','UPDATE.spv','seed.bin','source.json','control.filamat'},'VERTEX_FIXTURE_CLOSURE')
            for name,digest in data['files'].items():need(sha(fixture/name)==digest,'VERTEX_FIXTURE_BYTES_CHANGED')
        else:
            need(data['schema']=='solum.vfx.authored-native-fixture/v1' and len(data['cases'])==2,'FIXTURE_REQUIRED')
            for row in data['cases']:
                name=row['id'];need(name in ('staged','nonfinite'),'FIXTURE_CASE')
                for slot,digest in row['files'].items():
                    need(slot in ('initialize','update','seed'),'FIXTURE_SLOT')
                    file=fixture/(name+'_'+slot+('.bin' if slot=='seed' else '.spv'))
                    need(sha(file)==digest,'FIXTURE_BYTES_CHANGED')
        apk=Path('/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk')
        lib=out/'lib';lib.mkdir()
        with zipfile.ZipFile(apk) as archive:
            for name in ('libc++_shared.so','libfilament-utils-jni.so','libgltfio-jni.so','libsolum_engine.so'):
                raw=archive.read('lib/arm64-v8a/'+name);need(len(raw)<16*1024*1024,'SHARED_LIBRARY_BUDGET')
                (lib/name).write_bytes(raw)
        # Symlink only our hash-verified isolated candidate,never overwrite the
        # library in APK/active renderer. All other dependencies are APK bytes.
        (lib/'libfilament-jni.so').symlink_to(native/'libfilament-jni.so')
        env=dict(os.environ,CLASSPATH=(str(apk)if phase_only else str(native/'overlay.zip')+':'+str(apk)),
            LD_LIBRARY_PATH=str(lib)+':/system/lib64:/vendor/lib64')
        if a.presenter_overlay:
            overlay=a.presenter_overlay.resolve();meta=json.loads((overlay/'manifest.json').read_bytes())
            need(meta['status']=='PASS' and sha(overlay/'overlay.zip')==meta['overlay_sha256']
                and sha(overlay/'assets.zip')==meta['assets_sha256'],'PRESENTER_OVERLAY_IDENTITY')
            for path,digest in meta['inputs_sha256'].items():need(sha(path)==digest,'PRESENTER_OVERLAY_INPUT_CHANGED')
            need(sha(meta['base_dex'])==meta['base_dex_sha256'],'PRESENTER_BASE_DEX_CHANGED')
            facing=Path('/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024/target_integration/construction_motion_jni_01/libsolum-vfx-facing.so')
            need(sha(facing)=='c8de5197d77da1d5a0580400af1ef3ab9a81b1ab22ca75f156c5fa5a17901801','PRESENTER_PHASE_JNI_CHANGED')
            # Android's classloader namespace cannot follow a math-JNI
            # symlink into the external /root checkpoint tree. Place the
            # identical verified bytes beside the repo-owned overlay instead.
            admitted_facing=overlay/'libsolum-vfx-facing.so'
            if not admitted_facing.exists():shutil.copyfile(facing,admitted_facing)
            need(sha(admitted_facing)==sha(facing),'PRESENTER_PHASE_JNI_COPY_CHANGED')
            (lib/'libsolum-vfx-facing.so').symlink_to(admitted_facing)
            chain=meta.get('base_chain',[meta['base_dex']])
            need(1<=len(chain)<=8 and len(chain)==len(set(chain)),'PRESENTER_BASE_CHAIN_BUDGET')
            for path in chain:need(sha(path)==meta['inputs_sha256'].get(path),'PRESENTER_BASE_CHAIN_CHANGED')
            env['CLASSPATH']=':'.join([str(overlay/'overlay.zip'),*chain,str(apk)])
            receipt.update(presenter_overlay_sha256=meta['overlay_sha256'],base_dex_sha256=meta['base_dex_sha256'])
            selected_overlay_sha256=meta['overlay_sha256']
            if a.native_compiler:
                producer=a.native_compiler.resolve()
                need(producer.parent==(ROOT/'_work').resolve() and producer.name.startswith('vfx_stage_compiler_native_'),'NATIVE_COMPILER_SCOPE')
                producer_stamp=json.loads((producer/'build_receipt.json').read_bytes())
                need(producer_stamp['status']=='CPP_STAGE_SOURCE_COMPILER_BUILD_PASS','NATIVE_COMPILER_BUILD_REQUIRED')
                for path,digest in producer_stamp['inputs_sha256'].items():need(sha(path)==digest,'NATIVE_COMPILER_SOURCE_DRIFT')
                cold_check=Path('/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024/evidence/core_p1_cpp_frontend_checks.json')
                if a.native_cold_proof:
                    cold_check=a.native_cold_proof.resolve()
                    allowed=Path('/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024/evidence')
                    need(cold_check.parent==allowed and cold_check.name.startswith('core_c4_')and cold_check.suffix=='.json','SCOPED_COLD_PROOF_PATH_REQUIRED')
                checked=json.loads(cold_check.read_bytes())
                if a.native_cold_proof and checked.get('schema')=='solum.vfx.scoped-native-proof/v1':
                    need(checked['status']=='SCOPED_NATIVE_COLD_PASS_NOT_GPU'
                        and checked['native_sha256']==producer_stamp['stage_compiler_sha256']
                        and checked['native_module_sha256']==sha(producer/'libsolum-vfx-stage-compiler.so'),
                        'SCOPED_COLD_NATIVE_IDENTITY_REQUIRED')
                    source_matches=Path(checked['main']).resolve()==fixture and checked['source_sha256']==sha(fixture/'source.json')
                    profile_matches=(checked.get('profile')=='CORE_BRIDGE_CHANNEL_INPUTS'and data.get('core_bridge_inputs')is True
                        and checked['controlled_cases']==data['frame_input_cases'])if data.get('core_bridge_inputs')else(
                        extended is not None and extended.get('version')==15 and checked['controlled_cases']==extended['controlled_cases'])
                    need(source_matches and profile_matches,'SCOPED_COLD_FIXTURE_REQUIRED')
                    need(len(checked['negative_controls'])>=1 and all(r['status']=='EXPECTED_REJECT'for r in checked['negative_controls'])
                        and checked['whole_group_credit']==0,'SCOPED_COLD_NEGATIVE_CONTROLS_REQUIRED')
                elif a.native_cold_proof and cold_check.name=='core_c4_global_bridge_cold_01.json':
                    need(data.get('core_bridge_inputs')is True and checked['status']=='CORE_BRIDGE_COLD_PASS_NOT_GPU'
                        and len(checked['results'])==9 and all(r['status']in('PASS','EXPECTED_REJECT')for r in checked['results'])
                        and checked['native_sha256']==producer_stamp['stage_compiler_sha256'],'CORE_BRIDGE_COLD_PROOF_REQUIRED')
                    jni=json.loads((allowed/'core_c4_global_bridge_jni_01.json').read_bytes())
                    need(jni['status']=='CORE_BRIDGE_JNI_PASS_NOT_GPU','CORE_BRIDGE_JNI_PROOF_REQUIRED')
                elif a.native_cold_proof and cold_check.name=='core_c4_range_typed_cold_01.json':
                    need(checked['status']=='RANGE_TYPED_COLD_PASS_NOT_RUNTIME'and checked['cases']==11
                        and len(checked['typed_negative_controls'])==3
                        and all(r['status']=='EXPECTED_REJECT'for r in checked['typed_negative_controls'])
                        and checked['native_sha256']==producer_stamp['stage_compiler_sha256'],'RANGE_TYPED_COLD_PROOF_REQUIRED')
                    need(Path(checked['main']).resolve()==fixture and extended is not None and extended.get('version')==15
                        and extended.get('controlled_cases')==11,'RANGE_TYPED_MAIN_FIXTURE_REQUIRED')
                elif a.native_cold_proof and cold_check.name=='core_c4_range_return_cold_02.json':
                    need(checked['status']=='RANGE_RETURN_COLD_PASS_NOT_RUNTIME'and checked['cases']==2
                        and len(checked['negative_profiles'])==2
                        and checked['native_sha256']==producer_stamp['stage_compiler_sha256'],'RANGE_RETURN_COLD_PROOF_REQUIRED')
                    need(Path(checked['main']).resolve()==fixture and extended is not None and extended.get('version')==15
                        and extended.get('controlled_cases')==2,'RANGE_RETURN_MAIN_FIXTURE_REQUIRED')
                elif a.native_cold_proof and cold_check.name=='core_c4_range_source_cold_02.json':
                    need(checked['status']=='RANGE_SOURCE_PACKET_COLD_PASS_NOT_RUNTIME'and checked['cases']==74
                        and checked['unique_bodies']==37 and checked['source_profiles']==178
                        and checked['native_sha256']==producer_stamp['stage_compiler_sha256'],'RANGE_SOURCE_COLD_PROOF_REQUIRED')
                    matched=[r for r in checked['packs']if Path(r['main']).resolve()==fixture]
                    need(len(matched)==1 and extended is not None and extended.get('version')==15
                        and extended.get('controlled_cases')==len(matched[0]['cases']),'RANGE_SOURCE_MAIN_FIXTURE_REQUIRED')
                elif a.native_cold_proof and cold_check.name=='core_c4_m3_source_binding_cold_03.json':
                    need(checked['status']=='M3_SOURCE_BINDING_CONTROLS_PASS_NOT_GPU'and len(checked['positive'])==10
                        and len(checked['negative'])==4 and all(r['status']=='EXPECTED_REJECT'for r in checked['negative'])
                        and checked['static_selector_regression_cases']==34
                        and checked['native_sha256']==producer_stamp['stage_compiler_sha256'],'M3_BINDING_COLD_PROOF_REQUIRED')
                    need(extended is not None and extended.get('version')==15 and extended.get('controlled_cases')==10,'M3_BINDING_MAIN_FIXTURE_REQUIRED')
                elif a.native_cold_proof and cold_check.name=='core_c4_nominal_matrix_cold_01.json':
                    need(checked['status']=='NOMINAL_MATRIX_COLD_PASS_NOT_GPU'and checked['positive_cases']==4
                        and len(checked['negative_controls'])==4 and checked['native_sha256']==producer_stamp['stage_compiler_sha256'],
                        'NOMINAL_MATRIX_NATIVE_COLD_PROOF_REQUIRED')
                    need(extended is not None and extended.get('version')==15,'NOMINAL_MATRIX_MAIN_FIXTURE_REQUIRED')
                elif a.native_cold_proof and cold_check.name=='core_c4_whole_math_shared_cold_02.json':
                    need(checked['status']=='SHARED_MATH_COLD_PASS_NOT_GPU'and checked['kernel_hashes']==10
                        and checked['controlled_cases']==18 and len(checked['tests'])==8
                        and checked['native_sha256']==producer_stamp['stage_compiler_sha256'],
                        'SOURCE_BOUNDARY_NATIVE_COLD_PROOF_REQUIRED')
                    need(extended is not None and extended.get('version')==15,'SOURCE_BOUNDARY_MAIN_FIXTURE_REQUIRED')
                elif a.native_cold_proof and cold_check.name=='core_c4_global_frame_bundle_cold.json':
                    need(checked['status']=='FRAME_BUNDLE_COLD_AND_JNI_PASS_NOT_GPU'
                        and len(checked['checks'])==9 and sum(v['status']=='EXPECTED_REJECT'for v in checked['checks'])==7
                        and sum(v['status']=='PASS'for v in checked['checks'])==2,'NATIVE_FRAME_BUNDLE_COLD_PROOF_REQUIRED')
                    if extended and extended.get('version')==15:
                        # Retained frame receipt pins this current JNI module;
                        # source math has its OWN cold proof and runtime gates.
                        # Do not pretend the math fixture exercises frame inputs.
                        math_check=json.loads((allowed/'core_c4_whole_math_shared_cold_01.json').read_bytes())
                        need(math_check['status']=='SHARED_MATH_COLD_PASS_NOT_GPU'
                            and math_check['native_sha256']==producer_stamp['stage_compiler_sha256']
                            and math_check['kernel_hashes']==10 and math_check['controlled_cases']==18,
                            'SOURCE_MATH_COLD_PROOF_REQUIRED')
                    else:need(data.get('native_frame_inputs')is True and data.get('frame_input_cases')==5,'NATIVE_FRAME_BUNDLE_FIXTURE_REQUIRED')
                elif a.native_cold_proof and cold_check.name=='core_c4_global_execution_bundle_cold.json':
                    need(checked['status']=='EXECUTION_BUNDLE_COLD_PASS_NOT_RUNTIME'and len(checked['families'])==12
                        and all(v['status']=='COLD_COMPILE_PASS_NOT_RUNTIME'for v in checked['families'])
                        and len(checked['negative_controls'])==5 and all(v['status']=='EXPECTED_REJECT'for v in checked['negative_controls'])
                        and checked['numeric_cases']==24 and checked['stable_main_gates']==24,'NATIVE_EXECUTION_BUNDLE_COLD_PROOF_REQUIRED')
                elif a.native_cold_proof:
                    mixed_cold=cold_check.name=='core_c4_global_mixed_cold_01.json'
                    domain_cold=cold_check.name=='core_c4_global_typed_domains_cold_01.json'
                    need(checked['status']=='SCOPED_NATIVE_COMPILER_CHECKS_PASS'
                        and checked['owner']==('CORE5_SHARED_TYPED_DOMAIN_CHECKS'if domain_cold else'CORE5_SHARED_MIXED_NATIVE_CHECKS'if mixed_cold else'CORE5_SHARED_SOURCE_COMPOSITION_CHECKS')
                        and checked['tests']==(10 if domain_cold else 7 if mixed_cold else 8)and checked['failures']==0 and checked['errors']==0,'NATIVE_COMPILER_SCOPED_COLD_PROOF_REQUIRED')
                else:need(checked['status']=='COLD_DIFFERENTIAL_PASS_NOT_PRODUCT_RUNTIME','NATIVE_COMPILER_COLD_PROOF_REQUIRED')
                producer_library=producer/'libsolum-vfx-stage-compiler.so'
                need(sha(producer_library)==checked['native_module_sha256'],'NATIVE_COMPILER_TESTED_MODULE_IDENTITY')
                compiler_identity=dict(producer_stamp['inputs_sha256'])
                compiler_identity[str(producer_library)]=sha(producer_library)
                cold_snapshot=out/'cold_compiler_check.json';shutil.copyfile(cold_check,cold_snapshot)
                compiler_identity[str(cold_snapshot)]=sha(cold_check)
                module_paths=(producer_library,Path('/data/data/com.termux/files/usr/lib/libshaderc_shared.so'),
                    Path('/data/data/com.termux/files/usr/lib/libglslang.so'))
                module_hashes={path.name:sha(path)for path in module_paths}
                tag=hashlib.sha256(json.dumps(module_hashes,sort_keys=True).encode()).hexdigest()
                modules=overlay/'compiler_modules'/tag;modules.mkdir(parents=True,exist_ok=True)
                for path in module_paths:
                    digest=module_hashes[path.name];admitted=modules/path.name
                    if not admitted.exists():shutil.copyfile(path,admitted)
                    need(sha(admitted)==digest,'NATIVE_COMPILER_ADMITTED_COPY_CHANGED')
                    (lib/path.name).symlink_to(admitted)
                receipt.update(compiler_inputs_sha256=compiler_identity,compiler_backend='NATIVE_IN_PROCESS')
        receipt.update(apk_sha256=sha(apk),native_sha256=build['native_sha256'],overlay_sha256=selected_overlay_sha256,
            fixture_sha256=sha(manifest),source_sha256=build['source_sha256'],
            EXPECTED='typed stage/order/initial snapshot results and quarantined nonfinite output',
            INPUT_STATE='3particles;dt0.25s;metres;Vulkan;no render/UE parity')
        java_class='com.google.android.filament.SolumVfxAuthoredProgrammeProof'
        arguments=[str(manifest),str(out/'native.json')]
        if a.presenter_overlay:
            java_class='com.solum.engine.vfx.SolumVfxStagePresenterProof'
            source_compiler=ROOT/'tools/vfx_stage_compiler.py';python=Path('/data/data/com.termux/files/usr/bin/python')
            if a.native_compiler:
                arguments=[str(fixture),str(out/'native.json'),str(apk),str(overlay/'assets.zip'),'NATIVE_IN_PROCESS','UNUSED']
            else:
                need(source_compiler.is_file() and python.is_file(),'GENERIC_CONSTRUCTOR_COMPILER_REQUIRED')
                cold_inputs=[source_compiler,python,ROOT/'tools/ue_asset_tool/src/ueassettool/gpu_particle_program.py',
                    Path('/data/data/com.termux/files/usr/bin/glslc'),Path('/data/data/com.termux/files/usr/bin/spirv-val'),
                    Path('/data/data/com.termux/files/usr/lib/libglslang.so')]
                compiler_identity={str(path):sha(path) for path in cold_inputs}
                receipt.update(source_compiler_sha256=sha(source_compiler),compiler_python_sha256=sha(python),
                    compiler_inputs_sha256=compiler_identity)
                arguments=[str(fixture),str(out/'native.json'),str(apk),str(overlay/'assets.zip'),str(source_compiler),str(python)]
            receipt.update(EXPECTED='main registered component->two typed GPU mesh layers->renderer,pending ticks,pause/reset/release',
                INPUT_STATE='known-source fixture compiler;existing main component/Presenter/native programme;not full app or artistic acceptance')
        if a.stage_factory:
            java_class='com.solum.engine.vfx.SolumVfxStageFactoryProof'
            arguments=[str(fixture),str(out/'native.json')]
            receipt.update(EXPECTED='canonical source/cache admission->product mesh seed/UV/color ports->factory->GPU renderer,32pixel shift,pause/restore/recreate',
                INPUT_STATE='known-source pinned test compiler provider,3mesh vertices,LOCAL geometry;not main app history')
        if a.vertex_port:
            java_class='com.google.android.filament.SolumVfxVertexPortProof'
            arguments=[str(fixture),str(out/'native.json')]
            receipt.update(EXPECTED='native GPU vertex projection/32pixel translation/exact pause/restore/recreate',
                INPUT_STATE='3explicit cold geometry seeds;shared stage compiler;Vulkan existing renderer;not canonical product admission')
        if a.resident_owner:
            need(not a.source_regression,'PROOF_MODE_CONFLICT')
            arguments.append('--resident-owner')
        if a.source_regression:
            source=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/ultimate_chain_shield/import_pipeline/gpu_programs/manifest.json')
            previous=json.loads((ROOT/'_work/vfx_compute_native_v1/physical_spawn_proof.json').read_bytes())
            need(previous['status']=='PASS' and sha(source)==previous['manifest_sha256'],'SOURCE_FIXTURE_CHANGED')
            need(sha(source.parent/'compaction_manifest.json')==previous['compaction_manifest_sha256'],'SOURCE_COMPACTION_CHANGED')
            java_class='com.google.android.filament.SolumVfxComputeProbe'
            arguments=[str(source),str(out/'native.json'),str(native/'libfilament-jni.so')]
            receipt.update(EXPECTED='6unchanged source GPU pairs,birth/update/initial/current/compaction/death',
                INPUT_STATE='Previously proven source fixture,only native binding changed',source_manifest_sha256=sha(source))
        if a.source_population:
            java_class='com.google.android.filament.SolumVfxComputeProbe'
            arguments=[str(fixture/'manifest.json'),str(out/'native.json'),str(native/'libfilament-jni.so'),'population']
            receipt.update(EXPECTED='6source GPU pairs through product native population transaction;birth/update/death/rebirth/clear;initial follows identity',
                INPUT_STATE='Explicit controlled current/previous owner,matrix,delta,source tick and spawn groups;renderer/material proof unavailable')
        save()
        os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
        with (out/'process.log').open('w') as log:
            run=subprocess.run(['/system/bin/app_process','/system/bin',java_class,*arguments],
                env=env,stdout=log,stderr=subprocess.STDOUT,timeout=90)
        proof=json.loads((out/'native.json').read_bytes()) if (out/'native.json').exists() else {}
        if a.presenter_overlay:need(all(sha(path)==digest for path,digest in compiler_identity.items()),'GENERIC_COMPILER_INPUT_CHANGED_DURING_PROOF')
        receipt['process_exit']=run.returncode
        need(run.returncode==0 and proof.get('status')=='PASS' and proof.get('gpu_executed'),'NATIVE_STATE_PROOF_FAILED')
        if a.presenter_overlay:
            need(proof.get('main_component_connected') and proof.get('stage_layers')==2
                and proof.get('pause_exact') and proof.get('pending_ticks_preserved') and proof.get('reactivation_exact')
                and proof.get('restore_exact'),'MAIN_PRESENTER_CONSUMER_PROOF_MISSING')
            need(proof.get('canonical_publication_restore') and proof.get('restored_document_gpu_executed'),
                'MAIN_AUTHORING_PUBLICATION_RESTORE_PROOF_MISSING')
            need(proof.get('generic_local_source_compiler') and proof.get('source_compile_calls',0)>=6,
                'GENERIC_LOCAL_SOURCE_COMPILER_PROOF_MISSING')
            if a.native_compiler:need(proof.get('default_native_provider_connected') and proof.get('compiler_backend')=='NATIVE_IN_PROCESS',
                'DEFAULT_NATIVE_COMPILER_PROVIDER_PROOF_MISSING')
        elif a.stage_factory:
            need(proof.get('factory_native_api')==2 and proof.get('rendered_frames')==11 and proof.get('uv_negative_control')
                and proof.get('pause_exact') and proof.get('restore_exact') and proof.get('recreate_exact'),'FACTORY_CONSUMER_PROOF_MISSING')
            need(proof.get('initial_owner_bound') and proof.get('unpublished_invisible') and proof.get('transform_restore_exact')
                and proof.get('sibling_transform_relocation')
                and proof.get('local_transform_shift')==8,'FACTORY_ACTIVATION_CONTRACT_MISSING')
        elif a.vertex_port:
            need(proof.get('rendered_frames')==8 and proof.get('pause_exact') and proof.get('restore_exact')
                and proof.get('recreate_exact') and proof.get('steady_particle_readbacks')==0,'VERTEX_CONSUMER_PROOF_MISSING')
        elif a.source_population:
            need(proof.get('population_pairs')==6 and proof.get('product_cpp_population_owner')
                and proof.get('steady_particle_upload_bytes')==0 and proof.get('steady_counter_readback_bytes')==8
                and proof.get('steady_blocking_waits_in_owner')==0
                and all(row.get('status')=='PASS'for row in proof.get('programs',[])),'SOURCE_POPULATION_PACKET_CLOSURE_FAILED')
            linked=[pair.get('linked_consumer')for pair in data['pairs']]
            if any(linked):
                need(all(linked),'LINKED_CONSUMER_MIXED_COVERAGE')
                expected={pair['source_program']:56+9*sum(c['width']for c in pair['linked_consumer']['copies'])
                    for pair in data['pairs']}
                need(all(row['checks']==expected.get(row['source_program'])for row in proof['programs']),
                    'LINKED_CONSUMER_BIRTH_APPEND_INACTIVE_READS_NOT_EXECUTED')
                receipt['linked_particle_consumers']=dict(pairs=6,views_per_pair=3,rows_per_view=3,
                    field_lanes=sum(sum(c['width']for c in item['copies'])for item in linked),
                    scope='GPU typed-state -> existing GpuProgramme -> existing wide vertex port;test-only readback assertions',
                    ordinary_component_admission=False,sprite_mesh_ribbon_construction=False,
                    renderer_material_parity='UNAVAILABLE',whole_group_credit=0)
        elif a.source_regression:
            need(proof.get('spawn_programs_executed')==6 and proof.get('update_programs_executed')==6
                 and proof.get('compaction_dispatches')==12,'SOURCE_PAIR_CLOSURE_FAILED')
        else:
            need(len(proof.get('cases',[]))==2 and all(row['status']=='PASS' for row in proof['cases']),'NATIVE_CASE_FAILED')
            if a.resident_owner:need(proof.get('product_cpp_owner') and proof.get('warm_steps')==120,'PRODUCT_OWNER_WARM_PROOF_MISSING')
        receipt.update(status='PASS',gpu_executed=True,backend='VULKAN',native_receipt_sha256=sha(out/'native.json'),
            ACTUAL='main registered component/two GPU layers/pending ticks/reset/restore PASS' if a.presenter_overlay else
                'product source/cache/mesh input/Java/JNI factory GPU render PASS' if a.stage_factory else
                'native GPU->existing vertex renderer projection/translation/pause/restore/recreate PASS' if a.vertex_port else
                '6source GPU population transactions/initial snapshots/identity/death/rebirth/clear PASS;not renderer parity' if a.source_population else
                '6sourceGPU pairs/12compactions PASS' if a.source_regression else '2cases/3particles;staged updates and fault quarantine PASS',
            ACTION_TAKEN='DESTROY_ENGINE_NO_PRODUCT_PUBLICATION')
    except BaseException as e:
        receipt.update(status='FAIL',REASON_CODE=type(e).__name__,ACTUAL=str(e),
            ACTION_TAKEN='PRESERVE_BUILD_FIXTURE_LOG_AND_ACTIVE_JNI_NO_RETRY')
        raise
    finally:save()
    print(json.dumps(dict(status=receipt['status'],path=str(out))))
if __name__=='__main__':main()
