"""Apply one C2 source-reviewed shared compiler/executor assessment batch.

This is a metadata workflow,not new VFX runtime or an automatic parity test.
Only listed review facts are recorded;unknown source members stay unknown.
"""
import ast,collections,hashlib,json
from pathlib import Path
from vfx_core_readiness import LAB,ROOT,read,need
COMPILER='tools/ue_asset_tool/src/ueassettool/gpu_particle_program.py'
JAVA='apps/engine/src/main/java/com/solum/engine/vfx/'
CPP='apps/engine/src/main/cpp/vfx/'
# Main agent reviewed these source ranges;do not infer source equivalence from
# aliases here. Typed domains,numerical edge cases and composed member coverage
# still need independent proof before VERIFIED.
REVIEWS={
 'math_arithmetic':(['Numeric::Add','Numeric::Subtract','Numeric::Mul','Numeric::Div','ABS','NEGATE'],
    'Typed float arithmetic and explicit int add/subtract/multiply paths exist;int uses uint wrap expressions. Integer division is not admitted by this profile. Composed Madd/OneMinus are not separately certified source aliases.'),
 'math_comparison':(['CMP_GT','CMP_LT','CMP_LE','CMP_GE','CMP_EQ','CMP_NE','SELECT'],
    'Scalar same-shape comparison and scalar-bool conditional selection exist. Vector comparisons/source nominal type restrictions still require mapping,not inferred from these six scalar cases.'),
 'math_logic':(['SELECT','CMP_EQ','CMP_NE'],
    'Boolean literals,comparison and conditional composition exist. Direct Boolean::LogicAnd/Or/Not names are not admitted by the authored allowlist;possible composition is not certified imported-node parity.'),
 'math_bits':([],
    'Authored typed compiler allowlist has no explicit bitwise and/or/xor/not/shift operations. GPU int lane bitcasts and health atomics are storage/diagnostic operations,not user-facing bitwise nodes.'),
 'math_matrices':([],
    'Imported kernel has OWNER_LOCAL_TO_WORLD_ROW/OWNER_WORLD_TO_LOCAL_ROW and no-scale row inputs;authored allowlist omits them. Attribute widths1..4 and PACK do not themselves implement nominal matrix multiplication/transpose APIs.'),
 'math_roots':(['SQRT','RSQRT','RCP'],
    'Float intrinsics exist through the same compiler/executor. Source safe/fast domains,zero/negative/nonfinite behavior and full typed variants remain uncertified.'),
 'math_powers':(['POW'],
    'Kernel POW clamps base to nonnegative before GLSL pow. Do not assume same rule for every source Power/Exp/Log member. Exp/Exp2/Log/Log2 are absent from current authored allowlist.'),
 'math_ranges':(['SELECT','CMP_GT','CMP_LT'],
    'Clamp/min/max can be composed from existing compares/select;no direct authored range/remap node admission shown. This is reusable primitive code,not proof all source range variants already execute.'),
 'math_rounding':(['FLOOR'],
    'Float floor exists. Ceil/round/trunc/frac/fmod and typed edge behavior are not separately admitted/certified by this authored subset.'),
 'math_trigonometry':(['SIN','COS','ACOS'],
    'Float GLSL sin/cos/acos exist. Source normalized-angle vs radians/degrees variants,tan/asin/atan/atan2 and constants cannot be silently treated as these same three nodes.'),
 'math_vectors':(['NORMALIZE','COMPONENT','PACK','Numeric::Mul','Numeric::Add'],
    'Vector widths1..4,component/pack and normalization exist. Dot/cross/length can use primitive compositions,but source safe normalization and full named variants remain unproven.'),
 'interpolation':(['Numeric::Mul','Numeric::Add','Numeric::Subtract'],
    'Arithmetic composition can represent linear interpolation. This does not close shortest-path quaternion/spherical/normalized/temporal variants or graph import.'),
 'typed_parameters':(['CONST','CURRENT_PARTICLE_FIELD','INITIAL_PARTICLE_FIELD','COMPONENT','PACK','CALL','ARG'],
    'Authored source admits named float/int/bool attributes,width1..4,explicit initial values,pure bounded functions and parameter shape checks. Arbitrary source structs/enums/parameter collections and runtime providers are separate requirements.'),
 'typed_conversion':(['COMPONENT','PACK'],
    'Typed component and packing plus shader storage bitcasts exist. Neither constitutes general semantic conversion among float/int/bool/Position/quaternion/matrix;bit reinterpretation must not be documented as numeric cast.'),
 'graph_programming':(['CALL','ARG','CURRENT_PARTICLE_FIELD','INITIAL_PARTICLE_FIELD'],
    'Functions desugar into the same typed compiler,not a second VM;source schema groups SPAWN+INITIALIZE and UPDATE+EVENT+OUTPUT into two native dispatch kernels. This must not be advertised as five independent arbitrary runtime dispatch stages.')
}

def location(path,marker):
    data=(ROOT/path).read_bytes();text=data.decode('utf-8');need(marker in text,'C2_REVIEW_SOURCE_CHANGED:'+path+'#'+marker)
    return dict(path=path,sha256=hashlib.sha256(data).hexdigest(),marker=marker,
        line=text[:text.index(marker)].count('\n')+1,evidence_scope='CURRENT_SOURCE_INSPECTION_NOT_RUNTIME_PROOF')

def main():
    plan,rows=read();need(plan['active_stage']=='C2','C2_REVIEW_ONLY')
    text=(ROOT/COMPILER).read_text();tree=ast.parse(text)
    function=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='compile_authored_gpu_programme')
    allowed=next(ast.literal_eval(n.value) for n in ast.walk(function) if isinstance(n,ast.Assign)
        and any(isinstance(t,ast.Name) and t.id=='allowed' for t in n.targets))
    need(isinstance(allowed,set) and all(isinstance(x,str) for x in allowed),'C2_ALLOWLIST_PARSE')
    refs=[location(COMPILER,'def compile_authored_gpu_programme(document):'),
        location(COMPILER,'elif op in (\'Numeric::Add\''),
        location(CPP+'SolumVfxGpuProgramme.h','class GpuProgramme final'),
        location(CPP+'SolumVfxSourceGpuResources.h','class SourceGpuBodyResources final'),
        location(CPP+'SolumVfxStageExecutionJni.cpp','std::make_unique<solum::vfx::GpuProgramme>'),
        location(JAVA+'SolumVfxStageExecution.java','private static native'),
        location(JAVA+'SolumVfxStageProgramme.java','public Admitted admit(Compiler compiler)'),
        location(JAVA+'SolumVfxAuthoringApi.java','boolean staged=candidate.source.constructionProgram.hasStageProgrammes();'),
        location('apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java','new SolumVfxAuthoringApi()')]
    by_id={r['identity']:r for r in rows};need(set(REVIEWS)<=set(by_id),'C2_UNKNOWN_GROUP')
    review_id='C2_TYPED_COMPILER_EXECUTOR_REVIEW_01';changes=[]
    common_remaining=[
        'Main activity still constructs default AuthoringApi with null trusted stage compiler;fixture provider is not a general application provider',
        'Portable cold compiler currently Python;one native C++ execution owner exists,but reusable offline C++ authoring/compiler product boundary remains to be connected/adapted in C4',
        'Every retained source member and CPU/GPU/type/version/edge-domain facet must be checked;unmapped variants are UNASSESSED,not certified absent or PASS',
        'Known-source two-mesh GPU fixture proves only its declared subset,not all operations or whole semantic capability']
    for key,(subset,fact) in REVIEWS.items():
        need(set(subset)<=(allowed|{'CALL','ARG'}),'C2_DECLARED_SUBSET_NOT_ADMITTED:'+key)
        row=by_id[key];previous=row.get('owner_assessment')
        need(previous is None or previous.get('review_id')==review_id,'C2_DO_NOT_OVERWRITE_OTHER_REVIEW:'+key)
        assessment=dict(review_id=review_id,review_state='SOURCE_AND_CONNECTION_REVIEWED_NOT_BEHAVIOR_CERTIFIED',
            capability=row['id'],code_status='CODE_ONLY',
            owner=dict(cold_lowering=COMPILER,native_executor=CPP+'SolumVfxGpuProgramme.h',
                storage_dispatch=CPP+'SolumVfxSourceGpuResources.h',transport=JAVA+'SolumVfxStageExecution.java',
                canonical_asset_admission=JAVA+'SolumVfxStageProgramme.java',publication_history=JAVA+'SolumVfxAuthoringApi.java'),
            supported_authored_op_names=subset,reviewed_finding=fact,source_refs=refs,
            consumer=dict(actual_entry='apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java:1085',
                ordinary_connection='TRUSTED_COMPILER_PROVIDER_NOT_INJECTED',fixture_connection='RETAINED_TWO_MESH_KNOWN_SOURCE_GPU_ONLY'),
            retained_evidence=[dict(path='evidence/f01_main_presenter_review.json',scope='Two GPU mesh stage fixture,not this complete operation group'),
                dict(path='evidence/core_c2_graph_programming_review.json',scope='Source preflight already exists;main compiler injection does not')],
            remaining=common_remaining,all_source_members_implemented=False,
            duplicate_classification='COMPILER_TRANSPORT_STORAGE_EXECUTOR_ARE_COMPLEMENTARY_NOT_DUPLICATES',
            acceptance_credit=0)
        row['owner_assessment']=assessment;row['status']='CODE_ONLY';changes.append(row['id'])
    out=Path(plan['canonical_registry']);temporary=out.with_suffix('.jsonl.tmp')
    with temporary.open('w') as stream:
        for row in rows:stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    temporary.replace(out)
    receipt=dict(owner=review_id,status='C2_PARTIAL_MAPPING_REVIEW_NOT_STAGE_PASS',
        groups_assessed=changes,group_count=len(changes),authored_allowlist=sorted(allowed),source_refs=refs,
        readiness_credit=0,remaining='Continue other groups and reverse165-file role/duplicate classification;do not implement or rerun C1')
    (LAB/'evidence/core_c2_typed_compiler_review.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    counts=collections.Counter(r['status'] for r in rows)
    need(counts['VERIFIED']==0 and len(rows)==111,'C2_BASELINE_UNCHANGED')
    print(json.dumps(dict(status=receipt['status'],reviewed=len(changes),total=len(rows),states=dict(counts))))
if __name__=='__main__':main()
