"""C2 reverse role/consumer map from the reviewed bounded VFX source set.

Code-role classification is not a claim every line executed. Actual scoped
receipts and remaining native/profile gaps stay attached to the capabilities.
"""
import ast,collections,hashlib,json,re,subprocess
from pathlib import Path
from vfx_core_readiness import LAB,ROOT,read,need
from vfx_core_review_math import location
ROLES={
 'SolumVfxConstructionGeometry':'NATIVE_LIVE_PATH_SWEEP_GEOMETRY',
 'SolumVfxConstructionParticles':'NATIVE_FINITE_ANALYTIC_PARTICLE_GEOMETRY',
 'SolumVfxConstructionPrepare':'COLD_NATIVE_VERSIONED_PARTICLE_PREPARATION',
 'SolumVfxConstructionSemantic':'COLD_NATIVE_CANONICAL_SOURCE_LOWERING',
 'SolumVfxConstructionSource':'COLD_NATIVE_SOURCE_RESOURCE_CAPSULE_ADMISSION',
 'SolumVfxConstructionTimeline':'NATIVE_PHASE_EVALUATION_OR_JAVA_TRANSPORT_BY_LANGUAGE',
 'SolumVfxGpuVertexPort':'NATIVE_FILAMENT_VERTEX_BUFFER_ADAPTER',
 'SolumVfxMeshFacing':'NATIVE_FACING_PRIMITIVE_OR_JAVA_NATIVE_TRANSPORT',
 'SolumVfxMeshFacingJni':'NATIVE_JNI_HANDLE_AND_GEOMETRY_TRANSPORT',
 'SolumVfxRibbonPath':'NATIVE_SOURCE_ID_ORDER_PATH_PRIMITIVES',
 'SolumVfxRibbonQuad':'NATIVE_SOURCE_RIBBON_QUAD_EMISSION',
 'SolumVfxRibbonTessellation':'NATIVE_PER_RENDERER_RIBBON_HISTORY_TESSELLATION',
 'SolumVfxRibbonUV':'NATIVE_SOURCE_RIBBON_UV_PRIMITIVES',
 'SolumVfxStudioUi':'DEFERRED_NATIVE_UI_INTENT_ADAPTER_NOT_CORE_EXECUTOR',
 'SolumVfxSurfaceFrames':'NATIVE_SURFACE_FRAME_AND_INDEXED_APPEND_MATH',
 'SolumFilamentSurfaceMaterialProvider':'GLTFIO_SURFACE_MATERIAL_ADAPTER_NOT_PARTICLE_SIMULATION',
 'SolumFilamentVfxBackend':'SHARED_FILAMENT_COMPONENT_WEATHER_AND_HERO_BACKEND',
 'SolumFilamentVfxComponentTree':'IMPORTED_ACTOR_SCS_TRANSFORM_RESOURCE_OWNER',
 'SolumFilamentVfxMaterialScalars':'CURRENT_ACTOR_MATERIAL_INSTANCE_SCALAR_BRIDGE',
 'SolumNiagaraRandom':'JAVA_SOURCE_RANDOM_PRIMITIVES_REQUIRING_PROFILE_SPECIFIC_NATIVE_ROUTE',
 'SolumVfxBackend':'ENGINE_NEUTRAL_BACKEND_CONTRACT',
 'SolumVfxBakedClip':'COLD_2D_ATLAS_LAYER_FACTORY_NOT_VOLUME_OR_GENERAL_VM',
 'SolumVfxCoherentFlow':'JAVA_DECLARED_ANALYTIC_FLOW_APPROXIMATION_NOT_SOURCE_SOLVER_PARITY',
 'SolumVfxColorSource':'IMMUTABLE_COLOR_SOURCE_WITH_JAVA_SAMPLING',
 'SolumVfxCompiledRecipe':'IMMUTABLE_VALIDATED_EXECUTION_PRODUCT',
 'SolumVfxConnectedRibbonTopology':'OLDER_JAVA_PARTICLE_LINK_TOPOLOGY_PROFILE',
 'SolumVfxConstructionCook':'COLD_COOK_RESULT_RESOURCE_TRANSPORT',
 'SolumVfxConstructionProgram':'IMMUTABLE_SOURCE_NATIVE_PACKET_AND_STAGE_DATA',
 'SolumVfxContract':'DECLARED_CAPABILITY_ADMISSION_CONTRACT',
 'SolumVfxContractLoader':'COLD_ANDROID_ASSET_JSON_CONTRACT_LOADER',
 'SolumVfxCoverageCostModel':'COVERAGE_PROXY_NOT_GPU_FPS_EVIDENCE',
 'SolumVfxDispatchResult':'BOUNDED_ACTUAL_EXECUTION_RESULT',
 'SolumVfxEditorPreviewPolicy':'DEFERRED_STATELESS_EDITOR_CAMERA_ADAPTER',
 'SolumVfxEventChannel':'BOUNDED_SHARED_EVENT_TRANSPORT',
 'SolumVfxExecutionPlan':'IMMUTABLE_DERIVED_EXECUTION_PLAN',
 'SolumVfxFrameContext':'CURRENT_WORLD_CAMERA_CLOCK_QUERY_INPUT_SNAPSHOT',
 'SolumVfxGestureCurve':'COLD_GESTURE_TO_EXISTING_CURVE_ADAPTER_DEFERRED_UI',
 'SolumVfxHalfFloatTexture':'COLD_HALF_FLOAT_DATA_TEXTURE_DECODER',
 'SolumVfxHeroRequest':'COMPILED_RECIPE_RUNTIME_REQUEST',
 'SolumVfxHeroResources':'HASH_GATED_PACKAGED_ORIGINAL_EFFECT_RESOURCE_PROVIDER',
 'SolumVfxImpactEvent':'AUTHORITATIVE_SURFACE_IMPACT_INPUT_DATA',
 'SolumVfxImpactOutcome':'COLLISION_EXECUTION_FEEDBACK_NOT_WORLD_MUTATION',
 'SolumVfxImportedSemanticAdapter':'COLD_SOURCE_BINDING_ADAPTER_TO_EXISTING_OWNERS',
 'SolumVfxIndexedMesh':'COLD_TYPED_INDEXED_MESH_PAYLOAD_DECODER',
 'SolumVfxIndexedMeshBatch':'INDEXED_RENDER_STREAM_APPEND_ADAPTER_WITH_NATIVE_SURFACE_PATH',
 'SolumVfxMeshTemplate':'HASH_GATED_MESH_AND_NATIVE_SURFACE_RESOURCE_OWNER',
 'SolumVfxNativeStudio':'DEFERRED_JAVA_NATIVE_UI_HANDLE_ADAPTER_NOT_PARTICLE_EXECUTOR',
 'SolumVfxPackagedArtifactResolver':'COLD_RESOURCE_SOURCE_BYTE_IDENTITY_VERIFICATION',
 'SolumVfxParameterSource':'BOUNDED_SCALAR_CURVE_LOOKUP_SOURCE_WITH_JAVA_SAMPLING',
 'SolumVfxParticleRequest':'WEATHER_QUALITY_SELECTED_PARTICLE_REQUEST',
 'SolumVfxPerlinOscillator':'JAVA_SOURCE_CAMERA_PERLIN_PRIMITIVE',
 'SolumVfxProjectResources':'COLD_PROJECT_RESOURCE_PREPARATION',
 'SolumVfxRecipe':'CANONICAL_IMMUTABLE_AUTHORING_RECIPE',
 'SolumVfxResourceManifest':'COLD_VERSIONED_PROJECT_RESOURCE_SERIALIZATION',
 'SolumVfxRibbonMath':'JAVA_CAMERA_FACING_BASIS_PROFILE_NOT_NATIVE_RIBBON_ID_PATH',
 'SolumVfxSceneHit':'REUSED_CALLER_OWNED_COLLISION_RESULT',
 'SolumVfxSceneQuery':'EXTERNAL_SCENE_QUERY_CAPABILITY_CONTRACT',
 'SolumVfxSourceNoise1D':'JAVA_SOURCE_1D_CAMERA_NOISE_NOT_GENERAL_3D_NOISE_DI',
 'SolumVfxSourceRendererOrder':'JAVA_SOURCE_ALPHA_ORDER_VISIBILITY_PROFILE',
 'SolumVfxSourceRibbonBuffers':'COLD_RIBBON_STORAGE_AND_BATCHED_NATIVE_TRANSPORT',
 'SolumVfxSourceRibbonProfile':'IMMUTABLE_SOURCE_RIBBON_MODE_ADMISSION',
 'SolumVfxSpaceBindings':'CURRENT_ATTACHMENT_POSE_ROUTING',
 'SolumVfxSpacePose':'IMMUTABLE_VALIDATED_CURRENT_ATTACHMENT_COORDINATES',
 'SolumVfxSpriteFacing':'JAVA_SOURCE_SPRITE_ALIGNMENT_COVERAGE_PROFILE',
 'SolumVfxStageMeshInput':'COLD_IMMUTABLE_SHARED_NATIVE_MESH_PORT_PREPARATION',
 'SolumVfxSurfaceInteractionProfile':'READ_ONLY_WORLD_SURFACE_RESPONSE_HINTS',
 'SolumVfxSurfaceNative':'JAVA_DIRECT_NATIVE_SURFACE_BUFFER_TRANSPORT',
 'SolumVfxSystem':'CANONICAL_IMMUTABLE_LAYER_MODULE_EVENT_SCHEMA_AND_DATA_FACTORIES',
 'SolumVfxTangentFrame':'SHARED_FILAMENT_TANGENT_PACKING',
 'SolumVfxWaveOscillator':'JAVA_SOURCE_WAVE_STATE_PRIMITIVE',
 'SolumVfxWorldEffectInbox':'BOUNDED_NON_MUTATING_WORLD_REQUEST_ENDPOINT',
 'SolumVfxWorldEffectRequest':'NON_AUTHORITATIVE_VFX_TO_WORLD_SEMANTIC_REQUEST',
 'SolumVfxWorldEffectSink':'AUTHORITATIVE_EXTERNAL_WORLD_ACCEPT_REJECT_CONTRACT',
 'SolumWeatherCameraMotion':'EXISTING_UDS_CAMERA_MOTION_CONTROLLER_NOT_STUDIO_SIMULATOR',
 'SolumLandscapeVfxSceneQuery':'EXACT_MEADOW_HEIGHTFIELD_QUERY_PROVIDER',
 'SolumVfxConstructionCompiler':'COLD_NATIVE_SEMANTIC_AND_PARTICLE_COMPILER_CLI',
 'SolumVfxPathResource':'COLD_NATIVE_NEUTRAL_PATH_MESH_RESOURCE_CLI',
 'vfx_semantic_plan':'COLD_VERIFIED_PROPOSAL_TO_EXISTING_NATIVE_COOK_COORDINATOR',
 'build_vfx_surface_native':'BUILD_ONLY_EXISTING_NATIVE_SOURCE_AND_PATH_TOOLS'
}
EXTRA=[('tools/native/SolumVfxConstructionCompiler.cpp','static const char* prepareComposition('),
 ('tools/native/SolumVfxPathResource.cpp','PathGeometry geometry;'),
 ('tools/vfx_semantic_plan.py','def cook('),('tools/build_vfx_surface_native.py',"compiler_source=ROOT/'tools/native/SolumVfxConstructionCompiler.cpp'")]

def doc_api(path,text):
    if path.suffix=='.py':
        tree=ast.parse(text);doc=ast.get_docstring(tree)or''
        api=[dict(name=n.name,line=n.lineno,kind=type(n).__name__) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))]
    else:
        comments=re.findall(r'/\*\*(.*?)\*/',text[:2200],re.S);doc=' '.join(comments[0].split()) if comments else ' '.join(re.findall(r'//([^\n]+)',text[:1200]))
        api=[dict(name=m[1],line=text[:m.start()].count('\n')+1,kind='DECLARATION_CANDIDATE') for m in re.finditer(r'\b(?:class|struct|interface|enum)\s+(\w+)',text)][:100]
    return doc[:1200],api

def main():
    p,groups=read();need(p['active_stage']=='C2','C2_REVERSE_FINISH_ONLY')
    path=LAB/'core_code_inventory_review.jsonl';rows=list(map(json.loads,path.open()));by_path={r['path']:r for r in rows}
    refs=collections.defaultdict(list);caps=collections.defaultdict(set)
    for g in groups:
        need(g.get('owner_assessment'),'C2_FIRST_MAP_ALL_CAPABILITIES')
        for ref in g['owner_assessment']['source_refs']:refs[ref['path']].append(ref);caps[ref['path']].add(g['id'])
    for source,marker in EXTRA:refs[source].append(location(source,marker))
    added=[]
    for source,linked in refs.items():
        data=(ROOT/source).read_bytes();sha=hashlib.sha256(data).hexdigest();need(all(x['sha256']==sha for x in linked),'C2_STALE_SOURCE_REVIEW:'+source)
        if source not in by_path:
            row=dict(path=source,sha256=sha,lines=len(data.decode().splitlines()),consumer_references=[],status='UNASSESSED',
                classification_basis='Exact dependency from reviewed capability/native preparation source;not a whole repository expansion')
            rows.append(row);by_path[source]=row;added.append(source)
    texts={r['path']:(ROOT/r['path']).read_text() for r in rows}
    # Exact symbol consumer search only. Adds caller evidence,not every source
    # file in the application/probes to this implementation ownership inventory.
    symbols=collections.defaultdict(list)
    for r in rows:
        if Path(r['path']).stem.startswith('Solum'):symbols[Path(r['path']).stem].append(r['path'])
    result=subprocess.run(['rg','-l','-e',r'\b(?:'+'|'.join(map(re.escape,symbols))+r')\b',
        'apps/engine/src/main/java','tools/device_reality_lab/probes'],cwd=ROOT,capture_output=True,text=True)
    need(result.returncode in (0,1),'C2_EXACT_CALLER_SEARCH_FAILED')
    caller_paths=set(result.stdout.splitlines())|set(texts)
    caller_refs=collections.defaultdict(list)
    for source in sorted(caller_paths):
        text=texts.get(source)
        if text is None:text=(ROOT/source).read_text()
        for line,value in enumerate(text.splitlines(),1):
            # Keep exact source lines,not a claim each textual use executed.
            for symbol in set(re.findall(r'\bSolum\w+\b',value))&symbols.keys():
                targets=symbols[symbol]
                exact=[t for t in targets if Path(t).name in value]
                if exact:targets=exact
                elif source.endswith('.java'):targets=[t for t in targets if t.endswith('.java')]
                elif source.endswith(('.h','.cpp')):targets=[t for t in targets if t.endswith(('.h','.cpp'))]
                for target in targets:
                    if source!=target:caller_refs[target].append(dict(path=source,line=line,symbol=symbol,
                        scope='PROOF_HARNESS_REFERENCE' if '/probes/' in source else 'APPLICATION_OR_IMPLEMENTATION_REFERENCE',
                        same_stem_ambiguity=len(targets)>1,proof='TEXTUAL_CONSUMER_REVIEW_HINT_NOT_RUNTIME_ACCEPTANCE'))
        if source.endswith('.cpp'):
            for match in re.finditer(r'Java_com_solum_engine_vfx_(\w+?)_(n\w+)\s*\(',text):
                class_name,method=match[1],match[2]
                for java in symbols.get(class_name,[]):
                    if not java.endswith('.java'):continue
                    java_text=texts[java];declaration=re.search(r'\bnative\s+[^;{}]*?\b'+re.escape(method)+r'\s*\(',java_text)
                    if declaration:
                        caller_refs[source].append(dict(path=java,line=java_text[:declaration.start()].count('\n')+1,
                            symbol=class_name+'.'+method,native_export_line=text[:match.start()].count('\n')+1,
                            scope='JAVA_NATIVE_DECLARATION_TO_JNI_EXPORT',proof='STATIC_LINK_IDENTITY_NOT_RUNTIME_EXECUTION'))
    # Actual Python import+call links within the retained importer and its
    # existing script entrypoints. Cold routes are not particle executors.
    modules={Path(r['path']).stem:r['path'] for r in rows if '/src/ueassettool/' in r['path'] and r['path'].endswith('.py')}
    py_paths=[ROOT/s for s in texts if s.endswith('.py')]+list((ROOT/'tools/ue_asset_tool/scripts').glob('*.py'))
    for source_path in py_paths:
        source=source_path.relative_to(ROOT).as_posix();tree=ast.parse(source_path.read_text());imports={}
        for node in ast.walk(tree):
            if isinstance(node,ast.ImportFrom) and node.module:
                module=node.module.rsplit('.',1)[-1]
                if module in modules and (node.level or node.module.startswith('ueassettool.')):
                    for alias in node.names:imports[alias.asname or alias.name]=(modules[module],alias.name,node.lineno)
        for node in ast.walk(tree):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in imports:
                target,name,import_line=imports[node.func.id]
                if target!=source:caller_refs[target].append(dict(path=source,line=node.lineno,import_line=import_line,symbol=name,
                    scope='COLD_PYTHON_IMPORT_AND_CALL',proof='AST_DIRECT_CALL_NOT_RUNTIME_EXECUTION'))
    unknown=[]
    for row in rows:
        source=row['path'];source_path=Path(source);text=texts[source];sha=hashlib.sha256(text.encode()).hexdigest()
        need(sha==row['sha256'],'C2_REVERSE_SOURCE_HASH_CHANGED:'+source)
        old_review=row['status'] in ('BOUNDARY_ROLE_REVIEWED_NOT_FULL_BODY_PARITY','ROLE_AND_CONSUMER_CLASSIFIED_NOT_RUNTIME_PARITY')
        if old_review:role=row['role']
        elif source_path.name.endswith('Test.cpp'):role='NATIVE_TEST_ONLY_NOT_LIVE_RUNTIME_OWNER'
        elif source_path.stem in ROLES:role=ROLES[source_path.stem]
        elif source_path.stem.startswith(('SolumRain','SolumSnow','SolumDust')):
            role='EXISTING_BOUNDED_UDS_WEATHER_PARTICLE_OR_PATH_PRODUCER_NOT_GENERAL_AUTHORING'
        elif '/src/ueassettool/' in source and source_path.suffix=='.py':
            role='COLD_IMPORTER_SUPPORT_NOT_PARTICLE_EXECUTOR'
            if source_path.stem=='module_eval':role='HOST_SOURCE_SEMANTIC_REFERENCE_EVALUATOR_NOT_RUNTIME'
            elif source_path.stem in ('gpu_particle_program','gpu_particle_compaction'):role='COLD_GPU_SHADER_LOWERER_NOT_RUNTIME_OWNER'
            elif source_path.stem in ('__main__','cli','vfx_pipeline'):role='COLD_IMPORT_PIPELINE_OR_CLI_ENTRYPOINT'
            elif source_path.stem in ('niagara51_acquire','niagara51_inventory','effect_catalog','effect_matrix','lowering_coverage','effect_semantic_gap'):role='SOURCE_INVENTORY_OR_GAP_DIAGNOSTICS_NOT_IMPLEMENTATION_PROOF'
        else:unknown.append(source);continue
        doc,api=doc_api(source_path,text)
        row.update(role=role,capabilities=sorted(caps[source]|set(row.get('capabilities',[]))),
            status='ROLE_AND_CONSUMER_CLASSIFIED_NOT_RUNTIME_PARITY',purpose_from_source=doc,declared_api=api,
            consumer_references=caller_refs[source],
            consumer_state='KNOWN_REFERENCES_REQUIRE_PROFILE_ADMISSION' if caller_refs[source] else 'NO_STATIC_CONSUMER_IN_BOUNDED_CLOSURE_DO_NOT_DELETE_OR_CLAIM_CONNECTED',
            review_scope='Purpose/declared API/current source hash/actual reference and AST-call closure;not all lines semantically certified',
            ownership_action='Reuse existing owner;unconnected/deferred paths cannot count as ordinary executable support',
            role_evidence=list({(x['path'],x['marker']):x for x in refs[source]}.values())or row.get('role_evidence',[]))
    need(not unknown,'C2_UNCLASSIFIED_FILES:'+','.join(unknown))
    temp=path.with_suffix('.jsonl.tmp')
    with temp.open('w') as stream:
        for row in sorted(rows,key=lambda r:r['path']):stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    temp.replace(path)
    no_consumers=[r['path'] for r in rows if not r['consumer_references']]
    duplicates=collections.defaultdict(list)
    for row in rows:duplicates[row['sha256']].append(row['path'])
    receipt=dict(owner='CORE5_C2_REVERSE_ROLE_CLOSURE',status='REVERSE_SOURCE_ROLES_AND_REFERENCES_CLASSIFIED_NOT_RUNTIME_PARITY',
        initial_files=168,added_exact_dependencies=added,source_files=len(rows),classified=len(rows),
        role_counts=dict(collections.Counter(r['role'] for r in rows)),no_static_consumer=no_consumers,
        consumer_edges=sum(len(r['consumer_references']) for r in rows),
        exact_byte_duplicate_groups=[v for v in duplicates.values() if len(v)>1],
        semantic_overlap_review='evidence/core_c2_reverse_role_review.json',
        consolidation_plan=[
            dict(bundle='C4_SHARED_NATIVE_PROGRAMME_ROUTE',issue='Java typed body evaluator/stateful dynamics/event math vs native sourceGPU/constructor profiles',
                owner='Existing GpuProgramme/SourceGpuBodyResources and main component lifecycle',action='Connect ordinary admitted source/provider first;port/migrate missing hot operations into existing native executor. Do not delete old profile before consumer migration and source/target regressions'),
            dict(bundle='C4_REPRESENTATION_AND_SPACE',issue='Java facing/ribbon topology/source ordering vs existing native facing/ribbon/surface helpers',
                owner='Existing native ribbon/surface/facing + current Presenter',action='Preserve different contracts;unify only proven equivalents. No new renderer or blanket all-Java rewrite'),
            dict(bundle='FUTURE_STUDIO_UI_NOT_CORE5',issue='NativeStudio/StudioUi/Gesture adapters may have proof-only or no main route',
                action='Retain and document as deferred adapters,do not resume UI work under core mission')],
        caller_mapping_review='Same-stem .h/.java source identities are preserved separately;exact include/language preference and explicit JNI export-to-native declaration links prevent false cross-language callers',
        important_reuse=['Native offline ConstructionCompiler/SourceParticlePrepare already exists for finite profiles;not all cold preparation is Python',
            'Native PathResource CLI already evaluates existing PathGeometry once for a neutral base mesh;not a new per-frame tessellator',
            'Role classification and even a found caller do not grant complete capability acceptance'],
        implementation_credit=0)
    (LAB/'evidence/core_c2_reverse_closure.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:receipt[k] for k in ('status','source_files','classified','consumer_edges')}|dict(no_static_consumer=len(no_consumers),exact_byte_duplicate_groups=len(receipt['exact_byte_duplicate_groups']))))
if __name__=='__main__':main()
