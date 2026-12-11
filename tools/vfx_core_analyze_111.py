"""Read-only all-111 analysis. No engine patch, builds, or readiness credit."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
import vfx_core_readiness as core

REPORT=core.LAB/'evidence/core_c4_all111_analysis.json'
PUBLIC=core.DOWNLOAD/'CORE_111_ANALYSIS_RU.txt'
HASHES={}

# Reviewed partial execution profiles,not one smoke example credited to a whole
# owner package. Same original111 remain the only acceptance denominator.
EXECUTION_PACKETS={
    'ue_source_capability_profiles':dict(kind='PINNED_SOURCE_TO_CURRENT_COMPILER_CHALLENGES',groups=[
        'VFX_AUDIO_INPUT','VFX_BEAM_CONSTRUCTION','VFX_COLLISION_QUERIES','VFX_COLLISION_RESPONSE',
        'VFX_CONSTRAINTS','VFX_CROSS_PARTICLE_READ','VFX_CROSS_PARTICLE_SPAWN','VFX_GRID_FIELDS',
        'VFX_LANDSCAPE_INPUTS','VFX_MESH_FLIPBOOK','VFX_MESH_REPRODUCTION','VFX_MESH_SAMPLING',
        'VFX_NEIGHBOR_GRID','VFX_OCCLUSION_QUERIES','VFX_PARTICLE_EXPORT','VFX_PHYSICS_INPUTS',
        'VFX_PIVOT_PAINTER','VFX_POSITION_CONSTRAINTS','VFX_REGION_MASKS','VFX_RENDER_TARGET_FIELDS',
        'VFX_SCALABILITY','VFX_SKELETAL_SAMPLING','VFX_SPLINE_SAMPLING','VFX_GRAPH_PROGRAMMING'],
        case_groups_explicit=True,modules=['test_vfx_core_source_profiles'],
        scope='Actual original content-to-lowerer/native admission for every listed content member;reviewed DI registration controlled callers and source-property transport. Rejections and missing dependencies retained,not whole runtime/parity or implementation credit.'),
    'ue_render_consumers':dict(kind='EXISTING_CURRENT_JAVA_RENDER_CONSUMERS',groups=[
        'VFX_RENDER_MESH','VFX_RENDER_SORTING','VFX_RENDER_VISIBILITY','VFX_CAMERA_INPUTS',
        'VFX_SPRITE_ALIGNMENT','VFX_RENDER_ATTRIBUTE_BINDING','VFX_COORDINATE_SPACES',
        'VFX_SUBUV','VFX_RESOURCE_MESHES'],
        modules=['test_source_sprite_facing','test_source_sprite_consumer'],
        scope='Existing actual Java ordering/facing/indexed geometry/material-stream/capacity tests. Host consumers,not GPU draw or all renderer properties.'),
    'ue_render_staging':dict(kind='EXISTING_SOURCE_RENDER_PROFILE_ADMISSION',groups=[
        'VFX_RENDER_LIGHT','VFX_LIGHT_PHOTOMETRY','VFX_RENDER_RIBBON','VFX_MESH_SELECTION',
        'VFX_RENDER_SOURCE_MODE','VFX_RENDERER_INFO','VFX_RENDER_CULLING',
        'VFX_RIBBON_UV','VFX_RUNTIME_ASSETS','VFX_MATERIAL_SELECTION','VFX_SPRITE_COVERAGE'],
        modules=['test_recorded_material_stage'],
        scope='Existing source profile preparation/resource-join/order/bounds tests;exact serialized policies and independent failures. Not renderer execution/parity;physical unknowns remain.'),
    'ue_source_resources':dict(kind='EXISTING_MESH_AND_RECORDED_SOURCE_CONSUMERS',groups=[
        'VFX_RESOURCE_MESHES','VFX_COMPONENT_IDENTITY','VFX_SIMULATION_CACHE',
        'VFX_RUNTIME_STORAGE','VFX_COORDINATE_SPACES','VFX_EXECUTION_IDENTITY'],
        modules=['test_mesh','test_recorded_catalog_meshes','test_recorded_source_pack'],
        scope='Existing mesh bytes/provenance/section tests and recorded particle packet/owner-frame consumers. Recorded playback is not every Niagara SimCache DI function.'),
    'ue_material_contracts':dict(kind='EXISTING_CURRENT_SOURCE_MATERIAL_KERNEL',groups=[
        'VFX_SURFACE_DECALS','VFX_GBUFFER_INPUTS','VFX_VERTEX_ANIMATION','VFX_MATERIAL_DEPTH',
        'VFX_MATERIAL_SURFACE','VFX_MATERIAL_PARAMETERS','VFX_MATERIAL_DISTORTION',
        'VFX_NORMAL_FRAMES','VFX_TEXTURE_SAMPLING','VFX_SUBUV'],
        modules=['test_material_kernel','test_material_surface'],
        scope='Existing source-to-Filament shader/typed material tests incl depth/decal/WPO. Vertex motion only,not full VAT;scene-depth subset,not arbitrary GBuffer particle access. No image acceptance.'),
    'ue_renderer_admission':dict(kind='EXISTING_CURRENT_SOURCE_RENDER_ADMISSION',groups=[
        'VFX_RENDER_COMPONENT','VFX_COMPONENT_IDENTITY','VFX_RENDER_MESH','VFX_RENDER_RIBBON',
        'VFX_RENDER_LIGHT','VFX_MESH_SELECTION','VFX_EMITTER_LIFECYCLE'],
        modules=['test_renderer_plan','test_niagara_summary'],
        scope='Actual importer decoder/renderer admission tests for original resource/type/identity preservation and component-executor rejection. Not a component runtime or rendering proof.'),
    'native_geometry':dict(kind='EXISTING_CPP_OWNER_AND_JNI_TESTS',groups=[
        'VFX_GEOMETRIC_MATH','VFX_MATH_ROTATIONS','VFX_NORMAL_FRAMES','VFX_SPRITE_ALIGNMENT',
        'VFX_CAMERA_RELATIVE','VFX_RIBBON_GEOMETRY','VFX_RIBBON_CONSTRUCTION','VFX_RIBBON_UV',
        'VFX_SIZE','VFX_ORIENTATION','VFX_COORDINATE_SPACES','VFX_PARTICLE_LIFECYCLE',
        'VFX_COLOR_TRANSFORM','VFX_RENDER_ATTRIBUTE_BINDING','VFX_RENDER_HISTORY',
        'VFX_COUNTER','VFX_TYPED_ARRAYS','VFX_RUNTIME_STORAGE'],
        scope='Existing unchanged C++ camera/ribbon/surface/particle-spin/view/resource tests with assertions enabled,plus existing Java topology and JNI ribbon transport checks. CPU/JNI owner evidence only;not an ordinary GPU draw or full-group parity.'),
    'ue_importer_contracts':dict(kind='EXISTING_UE_TRANSLATOR_CONTRACTS',groups=[
        'VFX_MATH_ROTATIONS','VFX_RANDOM','VFX_NOISE_FIELDS','VFX_ORIENTATION','VFX_VELOCITY',
        'VFX_FORCES','VFX_MASS_INERTIA','VFX_INTEGRATION','VFX_SPAWN_SHAPES','VFX_PARTICLE_LIFECYCLE',
        'VFX_EMITTER_LIFECYCLE','VFX_EXECUTION_IDENTITY','VFX_EXECUTION_TARGETS','VFX_STATE_MACHINES',
        'VFX_GRAPH_PROGRAMMING','VFX_TYPED_CONVERSION','VFX_TYPED_PARAMETERS','VFX_COORDINATE_SPACES',
        'VFX_MATERIAL_SELECTION','VFX_MATERIAL_DEPTH','VFX_MATERIAL_SURFACE','VFX_MATERIAL_DISTORTION',
        'VFX_CURVE_SAMPLING','VFX_RESOURCE_CURVES'],
        scope='Existing UE module-eval/module-graph/birth-program/material-function/curve-lut tests. Real cold translator contracts,not a Python runtime substitute or all source variants.'),
    'ue_runtime_clocks_a':dict(kind='EXISTING_SOURCE_TO_CURRENT_JAVA_RUNTIME',groups=[
        'VFX_PARTICLE_LIFECYCLE','VFX_EMITTER_LIFECYCLE','VFX_SPAWN_SCHEDULING','VFX_SPAWN_INTERPOLATION',
        'VFX_RUNTIME_TIME','VFX_EXECUTION_IDENTITY','VFX_RUNTIME_DIAGNOSTICS','VFX_ACTOR_INPUTS',
        'VFX_SYSTEM_LIFECYCLE','VFX_COORDINATE_SPACES','VFX_TIME_FILTERS'],
        scope='First half of existing imported-particle-runtime host checks;source graph to actual Java controller/time consumers. Not whole C++/GPU ownership.'),
    'ue_runtime_clocks_b':dict(kind='EXISTING_SOURCE_TO_CURRENT_JAVA_RUNTIME',groups=[
        'VFX_PARTICLE_LIFECYCLE','VFX_EMITTER_LIFECYCLE','VFX_SPAWN_SCHEDULING','VFX_SPAWN_INTERPOLATION',
        'VFX_RUNTIME_TIME','VFX_EXECUTION_IDENTITY','VFX_RUNTIME_DIAGNOSTICS','VFX_SYSTEM_LIFECYCLE'],
        scope='Second half plus source ParticleState graph runtime checks. Sequential bounded chunks of ONE aggregate,not per-session missions.'),
    'ue_runtime_curves':dict(kind='EXISTING_SOURCE_TO_CURRENT_JAVA_CURVES',groups=[
        'VFX_CURVE_SAMPLING','VFX_RESOURCE_CURVES','VFX_TYPED_PARAMETERS','VFX_TIME_FILTERS'],
        scope='Existing FRichCurve/native receiver/index tests through actual current Java consumers;not curve numerical GPU/LUT parity.'),
    'java_public_profiles':dict(kind='CURRENT_CANONICAL_JAVA_ADMISSION',groups=[
        'VFX_RENDER_SPRITE','VFX_VOLUME_CACHE','VFX_SPAWN_SHAPES','VFX_EVENTS',
        'VFX_AUDIO_OUTPUT','VFX_RIBBON_GEOMETRY','VFX_RIBBON_UV'],
        scope='Compile changed canonical Java owners once;execute valid baseline and specific required renderer/spawn/event/ribbon profiles. Not rendered parity.'),
    'native_retained_parity':dict(kind='CURRENT_CPP_VS_RETAINED_CPP_EXACT',groups=[
        'VFX_MATH_ARITHMETIC','VFX_MATH_BITS','VFX_MATH_COMPARISON','VFX_MATH_LOGIC',
        'VFX_MATH_MATRICES','VFX_MATH_POWERS','VFX_MATH_RANGES','VFX_MATH_ROOTS',
        'VFX_MATH_ROUNDING','VFX_MATH_TRIGONOMETRY','VFX_MATH_VECTORS',
        'VFX_TYPED_CONVERSION','VFX_INTERPOLATION','VFX_TYPED_PARAMETERS'],
        scope='Exact outputs of current compiler26 versus retained verified24 on existing fixtures;no textual normalization,not fresh GPU/source semantic certification.'),
    'native_contract_tail':dict(kind='CURRENT_CPP_TYPED_VECTOR_CONTRACT',groups=[
        'VFX_MATH_VECTORS','VFX_INTERPOLATION','VFX_TYPED_CONVERSION'],
        scope='Finish the sole vector-contract method interrupted by90-second guard;do not rerun completed native contracts.'),
    'native_contracts':dict(kind='CURRENT_CPP_COMPILER_CONTRACTS',groups=[
        'VFX_MATH_ARITHMETIC','VFX_MATH_BITS','VFX_MATH_COMPARISON','VFX_MATH_LOGIC',
        'VFX_MATH_MATRICES','VFX_MATH_POWERS','VFX_MATH_RANGES','VFX_MATH_ROOTS',
        'VFX_MATH_ROUNDING','VFX_MATH_TRIGONOMETRY','VFX_MATH_VECTORS',
        'VFX_TYPED_CONVERSION','VFX_INTERPOLATION','VFX_COORDINATE_SPACES'],
        scope='Existing NativeStageTests:typed/operator/negative/shaderc contracts;not new numerical GPU proof.'),
    'source_composition':dict(kind='CURRENT_SOURCE_LOWERING_AND_CPP',groups=[
        'VFX_GRAPH_PROGRAMMING','VFX_TYPED_PARAMETERS','VFX_COORDINATE_SPACES',
        'VFX_VERSION_MIGRATION','VFX_MATH_MATRICES','VFX_MATH_VECTORS','VFX_INTERPOLATION'],
        scope='Existing SourceCompositionTests:defaults,nested functions,selected outputs,static selectors and native lowering;not all source modules.'),
    'material_functions':dict(kind='CURRENT_OFFLINE_MATERIAL_COMPILER',groups=[
        'VFX_MATERIAL_SURFACE','VFX_MATERIAL_PARAMETERS','VFX_MATERIAL_DISTORTION',
        'VFX_COLOR_TRANSFORM','VFX_DYNAMIC_MATERIAL','VFX_TEXTURE_SAMPLING',
        'VFX_SUBUV','VFX_PRESENTATION_HDR'],
        scope='Reviewed pure MaterialProgramTests:function graph,typed output,sampler,particle channels;not Filament rendering.'),
    'resource_catalog':dict(kind='CURRENT_OFFLINE_RESOURCE_CATALOG',groups=[
        'VFX_RESOURCE_TEXTURES','VFX_TEXTURE_SAMPLING','VFX_RUNTIME_ASSETS'],
        scope='Existing ResourceCatalogTests:actual image bytes/hash/color/alpha/rights/bounds;not multidimensional GPU sampling.'),
    'resource_required_profiles':dict(kind='CURRENT_CPP_REQUIRED_PROFILE_CHALLENGES',groups=[
        'VFX_COUNTER','VFX_TYPED_ARRAYS'],
        scope='Existing valid resource source with required CPU/sync profiles;explicit unsupported boundaries are implementation gaps,not successful negative acceptance.'),
}

def sha(path):
    path=Path(path).resolve()
    allowed=(core.ROOT.resolve(),core.LAB.resolve(),
        (core.RUNTIME/'stage2_ue_source').resolve(),
        Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS').resolve(),
        core.DOWNLOAD.resolve(),Path('/data/data/com.termux/files/usr/include').resolve(),
        Path('/data/data/com.termux/files/usr/lib').resolve(),
        Path('/data/data/com.termux/files/home/android-sdk/platforms/android-34/android.jar').resolve())
    if not any(path.is_relative_to(root)for root in allowed):raise ValueError('OUTSIDE_REVIEWED_SOURCE_EVIDENCE_ROOTS')
    if path not in HASHES:
        value=hashlib.sha256()
        with path.open('rb')as stream:
            for block in iter(lambda:stream.read(65536),b''):value.update(block)
        HASHES[path]=value.hexdigest()
    return HASHES[path]

def frozen(row):
    return {k:row[k]for k in('id','source_commit','variants','acceptance')}

def write(path,value):
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(value);temporary.replace(path)

def analyze(native):
    plan,rows=core.read()
    core.need(len(rows)==111 and plan['active_stage']=='C4','FROZEN_C4_111_REQUIRED')
    registry=Path(plan['canonical_registry']);registry_hash=sha(registry)
    operations=sorted({m['identity']for r in rows for m in r['variants']if m['kind']=='OPERATOR'})
    query=dict(state='UNAVAILABLE',scope='ARITY_NAME_ONLY_NOT_RUNTIME',operations=[])
    try:
        native=Path(native).resolve();core.need(native.parent==core.ROOT.resolve()/'_work','NATIVE_SCOPE')
        stamp=json.loads((native/'build_receipt.json').read_bytes())
        core.need(stamp['status']=='CPP_STAGE_SOURCE_COMPILER_BUILD_PASS','NATIVE_BUILD_NOT_PASS')
        drift=[name for name,pin in stamp['inputs_sha256'].items()if sha(name)!=pin]
        core.need(not drift,'NATIVE_DEPENDENCIES_CHANGED:'+','.join(drift))
        binary=native/'solum-vfx-stage-compiler'
        core.need(sha(binary)==stamp['stage_compiler_sha256'],'NATIVE_BINARY_CHANGED')
        reply=subprocess.run([str(binary),'--capabilities'],input=json.dumps(operations),text=True,
            capture_output=True,timeout=20)
        core.need(reply.returncode==0,'NATIVE_QUERY_REJECTED')
        value=json.loads(reply.stdout)
        core.need({v['op']for v in value['operations']}==set(operations),'NATIVE_QUERY_COVERAGE')
        query.update(state='EXECUTED',binary=str(binary),sha256=sha(binary),operations=value['operations'])
    except (ValueError,KeyError,OSError,subprocess.SubprocessError)as error:
        query['reason']=str(error)[:1000]
    by_op={v['op']:v for v in query['operations']};groups=[];shared={}
    core.need(all(set(case['groups'])<={r['id']for r in rows}for case in EXECUTION_PACKETS.values()),'CASE_GROUP_NOT_IN_FROZEN111')
    for row in rows:
        assessment=row['owner_assessment'];sources=[]
        for ref in assessment['source_refs']:
            try:
                current=sha(core.ROOT/ref['path'])
                sources.append(dict(path=ref['path'],current_sha256=current,
                    reviewed_sha256=ref.get('sha256'),state='UNCHANGED'if current==ref.get('sha256')else'REVIEW_DEPENDENCY_CHANGE'))
            except (ValueError,OSError)as error:
                sources.append(dict(path=ref['path'],state='UNAVAILABLE',reason=str(error)))
        requirements=[]
        for text in assessment.get('remaining',[]):
            key=hashlib.sha256(text.encode()).hexdigest();requirements.append(key)
            bucket=shared.setdefault(key,dict(id=key,requirement=text,groups=[],owners=[]))
            bucket['groups'].append(row['id'])
            if row['implementation_package']not in bucket['owners']:bucket['owners'].append(row['implementation_package'])
        members=[dict(m,native_name_query=by_op.get(m['identity']))if m['kind']=='OPERATOR'else dict(m)
            for m in row['variants']]
        groups.append(dict(id=row['id'],frozen_scope=frozen(row),members=members,
            owner=row['implementation_package'],code_owners=assessment['owner'],consumer=assessment['consumer'],
            registry_status=row['status'],reviewed_finding=assessment['reviewed_finding'],
            source_checks=sources,remaining_requirements=requirements,
            whole_proof=row.get('whole_group_acceptance'),retained_partial_evidence=assessment.get('retained_evidence',[]),
            execution_packets=[name for name,case in EXECUTION_PACKETS.items()if row['id']in case['groups']],
            classification='RETAINED_REVIEWED_GAP'if row['status']=='GAP'else'EXISTING_OWNER_REVIEW_NOT_AUTOMATIC_CODE_GAP'))
    result=dict(schema='solum.vfx.all111.analysis/v1',status='ANALYSIS_COMPLETE_NOT_RUNTIME_PASS',
        registry=str(registry),registry_sha256=registry_hash,total=111,accepted=plan['baseline']['verified_capabilities'],
        members=sum(len(g['members'])for g in groups),native_query=query,groups=groups,
        shared_requirements=sorted(shared.values(),key=lambda x:(-len(x['groups']),x['id'])),
        execution_packets=EXECUTION_PACKETS,
        limitations=['A named operation query is not execution or semantic parity.',
            'Repeated remainder text is not a proven shared code defect.',
            'Missing full tests are missing coverage,not automatically missing implementation.'],
        feature_patch_started=False,new_verified=0)
    write(REPORT,json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    write(PUBLIC.with_suffix('.json'),json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    lines=['АНАЛИЗ ВСЕХ111 ГРУПП SOLUM VFX CORE',
        f"Охвачено111/111 групп;исходных вариантов {result['members']};принято {result['accepted']}/111.",
        'Это анализ,не PASS исполнения. Реестр/исходный код не изменяются.',
        f"Запрос имён операторов:{query['state']};это только arity/name,не GPU-проверка.",
        f"Точных повторяющихся формулировок:{len(shared)};это НЕ число функций/ошибок.", '']
    for g in groups:
        lines.extend([g['id']+' | '+g['owner']+' | '+g['registry_status'],g['reviewed_finding'],
            'Вариантов:'+str(len(g['members']))+';полное доказательство:'+('есть ранее принятое'if g['whole_proof']else'НЕТ'),
            *['ОСТАТОК: '+shared[k]['requirement']for k in g['remaining_requirements']], ''])
    lines.extend(['Общие требования с сохранёнными группами:',
        *[f"{len(v['groups'])}групп: {v['requirement']}\n  "+', '.join(v['groups'])for v in result['shared_requirements']]])
    write(PUBLIC,'\n'.join(lines)+'\n')
    return dict(status=result['status'],groups=111,members=result['members'],report=str(REPORT),text=str(PUBLIC))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--native',type=Path,default=core.ROOT/'_work/vfx_stage_compiler_native_26')
    args=parser.parse_args();print(json.dumps(analyze(args.native),ensure_ascii=False))
