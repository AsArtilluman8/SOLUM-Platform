"""C2 existing clocks/lifecycle/storage/cache ownership,not a new implementation."""
import collections,json
from pathlib import Path
from vfx_core_readiness import LAB,read,need
from vfx_core_review_math import location,JAVA,CPP,COMPILER
RUNTIME=JAVA+'SolumVfxRuntime.java'
PRESENTER=JAVA+'SolumFilamentHeroVfxPresenter.java'
GPU=CPP+'SolumVfxSourceGpuResources.h'
CLOCK=JAVA+'SolumVfxParticleClock.java'
EVENTS=JAVA+'SolumVfxEventExecution.java'
AUTHOR=JAVA+'SolumVfxAuthoringApi.java'
TIMELINE=JAVA+'SolumVfxConstructionTimeline.java'
REVIEW={
 'system_lifecycle':('Existing Runtime/backend/presenter own activation/dispatch/release and current component identity. GPU stage lifetime belongs to the same component,not a separate app runtime. Imported external system owner and ordinary authored system lifecycle coverage are different profiles.',[(RUNTIME,'public final class SolumVfxRuntime'),(PRESENTER,'final class SolumFilamentHeroVfxPresenter')]),
 'emitter_lifecycle':('Runtime has source emitter/current-frame steps and SourceParticleStep GPU dispatch;source Active/Inactive gating in native SourceGpuSpawnParameters.prepare. This is not proof every EmitterState branch or composed source module is available through ordinary authoring.',[(RUNTIME,'public void stepGpu('),(GPU,'struct SourceGpuSpawnParameters')]),
 'particle_lifecycle':('Clock policies include kill/loop/deactivation/first-update rules;native source GPU owner has population/compaction storage. Existing Java particle policy and native GPU execution are not automatically the same admitted profile. Need preserve exact selected source semantics when closing native ordinary path.',[(CLOCK,'public static float advanceAge('),(CLOCK,'public static boolean alive('),(GPU,'mCompactionInstalled')]),
 'execution_identity':('GPU frame requires ALIVE/UNIQUE_ID,checks emitter/entity/frame/capacity and records unsigned UniqueID. Array position is not identity. Native authored sequence and imported live/recorded identity have distinct contracts;cross-emitter IDs/order still need full member mapping.',[(RUNTIME,'public interface GpuExecutor'),(RUNTIME,'uniqueIds[i]=Integer.toUnsignedLong'),(CPP+'SolumVfxGpuProgramme.h','lastAcceptedSequence()')]),
 'execution_targets':('Existing SourceGpuBodyResources profiles SOURCE/AUTHORED_HEALTH/vertex use the same compute resource owner. Stage JNI is opt-in paired Filament backend and rejects unsupported pairing;Java wrappers are transport. Other Java evaluators also remain in current code,so all execution cannot yet be described as native C++.',[(GPU,'enum class Profile'),(CPP+'SolumVfxStageExecutionJni.cpp','SOLUM_VFX_OPT_IN_VERTEX_BACKEND'),(JAVA+'SolumVfxBirthProgram.java','public void execute(')]),
 'runtime_storage':('Native GPU resource owner allocates bounded buffers/capacity/typed lanes and releases them on owner thread;separate profile health buffer is diagnostic,not another particle simulator. Imported GpuFrame publishes a renderer state mirror;authored vertex-port path should not be conflated with that readback path.',[(GPU,'mBytes = capacity * fieldCount * 16;'),(GPU,'~SourceGpuBodyResources()'),(RUNTIME,'state.publishNativeParticleSnapshot(')]),
 'runtime_time':('GpuProgramme explicitly accepts sequence/delta/current-owner and returns upload backpressure;component must retain unaccepted tick. ConstructionTimeline transports native phase/timing data. This is partial evidence for one clock contract,not full arbitrary seek/warmup/fixed-tick/history parity.',[(CPP+'SolumVfxGpuProgramme.h','Step advance('),(TIMELINE,'Thread-affine cold binding'),(PRESENTER,'prepareForGpuConsumer(request.recipe)')]),
 'runtime_diagnostics':('Existing native health/numeric-fault/backpressure plus durable bounded AuthoringApi rejection reasons preserve prior document/history/runtime. RuntimeState counters are requested-versus-actual telemetry,not performance proof. Process/native crash persistence and all recovery paths remain separate acceptance requirements.',[(CPP+'SolumVfxGpuProgramme.h','NUMERIC_FAULT'),(AUTHOR,'CONSTRUCTION_PREFLIGHT_'),(JAVA+'SolumVfxRuntimeState.java','public final class SolumVfxRuntimeState')]),
 'runtime_assets':('Existing AuthoringApi/compiler/document codec and bounded UTF8 atomic file transport provide asset/history paths. Staged GPU preflight ALREADY exists and must be reused. General compiler/provider/product connection still incomplete;do not build a new undo or save manager.',[(AUTHOR,'boolean staged=candidate.source.constructionProgram.hasStageProgrammes();'),(JAVA+'SolumVfxDocumentFile.java','static void writeAtomic('),(JAVA+'SolumVfxDocumentCodec.java','class SolumVfxDocumentCodec')]),
 'events':('Bounded EventExecution has stable layer IDs,once masks and bounded child propagation for spawn/age/collision/death/distance/signal. Ordinary compiler explicitly denies parameter/light/audio actions. Current scheduler is Java code,not evidence every event already runs in native authored executor.',[(EVENTS,'void advance('),(JAVA+'SolumVfxRecipeCompiler.java','EVENT_ACTION_NOT_EXECUTABLE_')]),
 'spawn_scheduling':('Existing source positive SpawnRate primitive has fractional remainder/probability/timing inputs;native coarse controller transports max8groups and drops whole overflowing groups. The primitive explicitly excludes zero/negative reciprocal/overflow domains and is not by itself a scheduler. General native authored scheduling still requires closure.',[(CLOCK,'public static int spawnRateStep('),(GPU,'static constexpr uint32_t MAX_GROUPS = 8'),(GPU,'requested > maximumSpawnPerFrame')]),
 'spawn_interpolation':('Native SourceGpuSpawnInfo carries intervalDt/interpStartDt and typed group metadata. Runtime exposes interpolated particle-input publication. Actual source wrapper/selected graph/time contract must be preserved;transport fields alone do not prove every interpolated birth mode.',[(GPU,'struct SourceGpuSpawnInfo'),(RUNTIME,'public void publishInterpolatedParticleInputs(')]),
 'state_machines':('Existing bounded event starts/stopped/fired state and compiler stage graph source can represent stateful behavior. This is not complete source DoOnce/StateChange module coverage and not permission to reuse wrong loop/deactivation defaults.',[(EVENTS,'private final boolean[] stopped'),(EVENTS,'private final long[] fired'),(COMPILER,'def compile_authored_gpu_programme(')]),
 'time_filters':('Native phase timeline transport and typed current/initial attribute reads plus explicit step-delta exist. All source counters/temporal interpolation/smoothing/history/reset filters are not automatically present because storage exists.',[(TIMELINE,'final class SolumVfxConstructionTimeline'),(COMPILER,"elif op == 'CURRENT_STEP_DELTA':"),(COMPILER,"elif op in ('CURRENT_PARTICLE_FIELD', 'INITIAL_PARTICLE_FIELD'):")]),
 'simulation_cache':('RecordedSource is finite keyed particle playback with exact shared track times,component transforms/events and explicit layer-to-emitter binding. It is not a new VM and does not manufacture RNG/birth history. Arbitrary SimCacheReader node/random-access/GPU sampling is NOT proven by playback video.',[(JAVA+'SolumVfxRecordedSource.java','Finite recorded-source playback'),(JAVA+'SolumVfxRecordedSource.java','vfx_recorded_track_timeline_mismatch'),(RUNTIME,'public void stepRecorded(')]),
 'version_migration':('Existing selected script-version resolver and StageProgramme packet/source admission preserve version/cache identities. Saved engine version,selected script version,own document schema/native ABI and redirect load semantics are separate;no blanket cross-version compatibility claim.',[('tools/ue_asset_tool/src/ueassettool/versioned_niagara_selection.py','def select_script_data_record('),(JAVA+'SolumVfxStageProgramme.java','SOURCE_CACHE_MISMATCH_RECOOK_REQUIRED'),(TIMELINE,'construction_geometry_abi_4_5_6_7_or_8_required')]),
 'scalability':('Ordinary RecipeCompiler enforces layer/state/output budgets and native storage has bounded capacity. These guards are not full Niagara platform/significance/quality/distance scalability or proof of quality-preserving adaptive scaling. No silent capacity reduction is permitted.',[(JAVA+'SolumVfxRecipeCompiler.java','MAX_OUTPUT_QUADS = 512'),(JAVA+'SolumVfxRecipeCompiler.java','STATE_BUDGET_LAYER='),(GPU,'capacity <= 4096')])
}
def main():
    p,rows=read();need(p['active_stage']=='C2','C2_LIFECYCLE_REVIEW_ONLY');index={r['identity']:r for r in rows};rid='C2_LIFECYCLE_STORAGE_REVIEW_01';changes=[]
    for key,(fact,sources) in REVIEW.items():
        row=index[key];old=row.get('owner_assessment');need(old is None or old.get('review_id')==rid,'C2_REVIEW_CONFLICT:'+key)
        refs=[location(path,marker) for path,marker in sources]
        row['owner_assessment']=dict(review_id=rid,review_state='EXISTING_OWNER_BOUNDARY_REVIEWED_NOT_FULL_SOURCE_PARITY',code_status='CODE_ONLY',
            owner=dict(controller=RUNTIME,component=PRESENTER,native_storage=GPU,native_authored=CPP+'SolumVfxGpuProgramme.h',canonical_asset=AUTHOR),
            source_refs=refs,reviewed_finding=fact,
            retained_evidence=[dict(path='evidence/f01_main_presenter_review.json',scope='Known-source two-stage native GPU component lifecycle/tick fixture only'),
                dict(path='core_existing_requirements_reuse.json',scope='Historical K02/K04/K05/K17/K19 partial contracts,not current whole-group acceptance')],
            consumer=dict(ordinary='Runtime/backend/main component and existing AuthoringApi',
                source_live='SourceParticleStep.stepGpu with explicitly bound native executor and downstream state mirror',
                source_recorded='Finite reference playback,not arbitrary editable source programme'),
            remaining=['Reconcile all named source members and existing preparation/runtime receipts without repeating unchanged proofs',
                'Distinguish and consolidate legacy Java evaluation vs native C++/GPU executor in C4 where required;wrappers are not automatically duplicate logic',
                'Shared lifecycle/time/resources and mixed ordinary/imported/recorded paths need profile-specific and aggregate evidence',
                'Current main stage compiler provider remains uninjected;prepared fixture support does not close ordinary authoring'],
            all_source_members_implemented=False,acceptance_credit=0)
        row['status']='CODE_ONLY';changes.append(row['id'])
    out=Path(p['canonical_registry']);temp=out.with_suffix('.jsonl.tmp')
    with temp.open('w') as stream:
        for row in rows:stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    temp.replace(out)
    (LAB/'evidence/core_c2_lifecycle_storage_review.json').write_text(json.dumps(dict(owner=rid,
        status='C2_PARTIAL_MAPPING_NOT_STAGE_PASS',groups_assessed=changes,group_count=len(changes),
        readiness_credit=0,source_refs=[ref for r in rows if r['id'] in changes for ref in r['owner_assessment']['source_refs']],
        next='Continue spatial/geometry/renderer/world/field owners and reverse code classification;no C1rerun or engine edits'),ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status='C2_PARTIAL_MAPPING_NOT_STAGE_PASS',this_batch=len(changes),assessed=sum(r.get('owner_assessment')is not None for r in rows),total=len(rows),states=dict(collections.Counter(r['status'] for r in rows)))))
if __name__=='__main__':main()
