"""C2 reverse mapping for source boundaries actually reviewed so far."""
import collections,hashlib,json
from pathlib import Path
from vfx_core_readiness import LAB,ROOT,read,need
from vfx_core_review_math import JAVA,CPP,COMPILER
ROLES={
 COMPILER:'COLD_SHARED_TYPED_GPU_SHADER_COMPILER',
 'tools/vfx_material_program.py':'COLD_AUTHORED_MATERIAL_COMPILER_FRONTDOOR',
 'tools/ue_asset_tool/src/ueassettool/material_kernel.py':'COLD_SHARED_MATERIAL_SHADER_LOWERER',
 'tools/ue_asset_tool/src/ueassettool/versioned_niagara_selection.py':'COLD_SOURCE_VERSION_SELECTION',
 CPP+'SolumVfxGpuProgramme.h':'NATIVE_COMPONENT_PROGRAMME_LIFETIME_AND_BACKPRESSURE',
 CPP+'SolumVfxSourceGpuResources.h':'NATIVE_SHARED_GPU_STORAGE_DISPATCH_AND_COMPACTION',
 CPP+'SolumVfxStageExecutionJni.cpp':'NATIVE_PRODUCT_JNI_COMPONENT_RENDER_PORT_LIFETIME',
 JAVA+'SolumVfxStageExecution.java':'JAVA_IMMUTABLE_PREPARATION_AND_NATIVE_HANDLE_TRANSPORT',
 JAVA+'SolumVfxStageProgramme.java':'JAVA_COLD_TYPED_SOURCE_CACHE_ADMISSION',
 JAVA+'SolumVfxAuthoringApi.java':'EXISTING_COMMON_DOCUMENT_PUBLICATION_HISTORY_OWNER',
 JAVA+'SolumVfxMaterialProgram.java':'COLD_SHADER_BINDING_PROFILE_DECODER_ADMISSION',
 JAVA+'SolumFilamentAuthoredMaterialPrograms.java':'FILAMENT_COMPILED_MATERIAL_INSTANCE_LIFETIME_BINDING',
 JAVA+'SolumVfxResourceCatalog.java':'COLD_TYPED_RESOURCE_IDENTITY_ADMISSION',
 JAVA+'SolumVfxDocumentFile.java':'BOUNDED_COLD_UTF8_ATOMIC_FILE_TRANSPORT',
 JAVA+'SolumVfxDocumentCodec.java':'CANONICAL_DOCUMENT_SCHEMA_SERIALIZATION',
 JAVA+'SolumVfxRuntimeState.java':'BOUNDED_REQUESTED_ACTUAL_TELEMETRY_NOT_FPS_PROOF',
 JAVA+'SolumVfxConstructionTimeline.java':'THREAD_AFFINE_NATIVE_TIMELINE_BINDING_AND_TRANSPORT',
 JAVA+'SolumVfxRecordedSource.java':'FINITE_CAPTURE_PLAYBACK_NOT_GENERAL_SIMULATION',
 JAVA+'SolumVfxRuntime.java':'MIXED_COMPONENT_SOURCE_CONTROL_AND_RENDERER_STATE_MIRROR',
 JAVA+'SolumFilamentHeroVfxPresenter.java':'MIXED_RENDER_CONTROL_WITH_LEGACY_JAVA_PARTICLE_EVALUATION',
 JAVA+'SolumVfxBirthProgram.java':'EXISTING_JAVA_TYPED_BODY_EVALUATOR_AND_SOURCE_STATE_TRANSPORT',
 JAVA+'SolumVfxParticleClock.java':'JAVA_SOURCE_TIME_AND_SPAWNRATE_PRIMITIVES',
 JAVA+'SolumVfxEventExecution.java':'JAVA_BOUNDED_LAYER_EVENT_SCHEDULER',
 JAVA+'SolumVfxRecipeCompiler.java':'COLD_RECIPE_AND_EXECUTABLE_PROFILE_ADMISSION',
 'apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java':'EXISTING_MAIN_PRODUCT_VFX_ENTRYPOINT_ADAPTER',
 'tools/device_reality_lab/probes/SolumVfxImportedLayerProof.java':'DEVICE_IMPORT_PROOF_PROVIDER_NOT_ORDINARY_PRODUCT_PROVIDER'
}
def main():
    p,groups=read();need(p['active_stage']=='C2','C2_REVERSE_REVIEW_ONLY')
    refs=collections.defaultdict(dict);caps=collections.defaultdict(set)
    for group in groups:
        assessment=group.get('owner_assessment')
        if assessment:
            for ref in assessment['source_refs']:
                refs[ref['path']][ref['marker']]=ref;caps[ref['path']].add(group['id'])
    need(set(ROLES)==set(refs),'C2_ROLE_COVERAGE_REVIEW_CHANGED')
    path=LAB/'core_code_inventory_review.jsonl';rows=list(map(json.loads,path.open()));by_path={r['path']:r for r in rows};added=[]
    for source,role in ROLES.items():
        data=(ROOT/source).read_bytes();sha=hashlib.sha256(data).hexdigest()
        need(all(ref['sha256']==sha for ref in refs[source].values()),'C2_STALE_REVIEW:'+source)
        if source not in by_path:
            row=dict(path=source,sha256=sha,lines=len(data.decode().splitlines()),consumer_references=[],
                classification_basis='Exact entrypoint/provider/compiler dependency discovered from reviewed VFX owners;not whole repository expansion')
            rows.append(row);by_path[source]=row;added.append(source)
        row=by_path[source];need(row['sha256']==sha,'C2_REVERSE_SOURCE_CHANGED:'+source)
        row.update(role=role,capabilities=sorted(caps[source]),status='BOUNDARY_ROLE_REVIEWED_NOT_FULL_BODY_PARITY',
            review_scope='Actual source markers and reviewed surrounding logic;literal reference edges remain hints,not proof every caller executes',
            role_evidence=list(refs[source].values()))
    temp=path.with_suffix('.jsonl.tmp')
    with temp.open('w') as stream:
        for row in sorted(rows,key=lambda r:r['path']):stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    temp.replace(path)
    pairs=[
      dict(paths=[CPP+'SolumVfxGpuProgramme.h',CPP+'SolumVfxSourceGpuResources.h'],classification='COMPLEMENTARY',reason='Component programme lifetime/sequence over shared storage/dispatch;not two particle VMs'),
      dict(paths=[JAVA+'SolumVfxStageExecution.java',CPP+'SolumVfxStageExecutionJni.cpp'],classification='TRANSPORT_AND_NATIVE_OWNER',reason='Immutable Java preparation/native handles vs native render-port and GPU lifetime'),
      dict(paths=['tools/vfx_material_program.py',JAVA+'SolumVfxMaterialProgram.java'],classification='PRODUCER_AND_BOUNDARY_VALIDATOR',reason='Cold graph->compiled payload vs independent exact runtime binding admission;repeated validation is not duplicate semantic execution'),
      dict(paths=[COMPILER,JAVA+'SolumVfxBirthProgram.java'],classification='OVERLAPPING_BACKEND_PROFILES_NOT_EQUIVALENCE_PROVEN',reason='Shader-producing cold lowerer/native GPU execution vs existing Java typed evaluator/source transport;operator subsets differ. C4 needs explicit native consolidation/profile routing,not blind deletion'),
      dict(paths=[JAVA+'SolumVfxRuntime.java',JAVA+'SolumVfxRecordedSource.java'],classification='CONTROLLER_AND_REFERENCE_PLAYBACK',reason='Recorded replay supplies finite external source state;not proof arbitrary VFX programme already executes'),
      dict(paths=[JAVA+'SolumFilamentHeroVfxPresenter.java',CPP+'SolumVfxConstructionParticles.h'],classification='DOMAIN_OVERLAP_REQUIRES_REVIEW_NOT_TRUE_DUPLICATE',reason='Java stateful integration and native finite/analytic construction profiles overlap in particle domain;do not assume same inputs/history/semantics or delete either without consumer migration')]
    receipt=dict(owner='CORE5_C2_REVERSE_ROLE_REVIEW_01',status='PARTIAL_REVERSE_MAP_NOT_C2_PASS',
        initial_index_files=165,added_exact_dependency_files=added,current_index_files=len(rows),
        roles_reviewed=len(ROLES),remaining_role_review=len(rows)-len(ROLES),pairs=pairs,
        byte_duplicate_result='Initial165files have zero byte-identical duplicate groups;this says nothing about semantic redundancy',
        source_of_new_dependencies='Current main activity,authored material compiler frontdoor and imported proof provider;not additional capability requirements or denominator change',
        decision='No code deleted,no C1/N revision,no native or Java behavior changed')
    (LAB/'evidence/core_c2_reverse_role_review.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:receipt[k] for k in ('status','initial_index_files','current_index_files','roles_reviewed','remaining_role_review')}))
if __name__=='__main__':main()
