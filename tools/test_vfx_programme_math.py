"""Shared typed-math contracts and fixture for the EXISTING C++ GPU driver.

CPU checks do not execute shader maths. Numerical expectations below are
explicit independent constants; only a successful actual-driver run verifies
them. No CPU substitute VM, renderer, clock or asset-specific branches.
"""
import copy,hashlib,json,sys,unittest
from pathlib import Path
from test_vfx_programme import fixture,instruction,prepare_native_fixture
from ueassettool.gpu_particle_program import (AUTHORED_MATH_BUILTINS,
    compile_authored_gpu_programme,compile_gpu_particle_program,SOURCE_REVISION)

# op,kind,input values,independent expected. Negative fractional values matter:
# fract(-1.25)=.75, NOT -.25; signed right shift retains the sign.
CASES=(
 ('Integer::BitAnd','int',([-3],[6]),[4]),
 ('Integer::BitOr','int',([-8],[3]),[-5]),
 ('Integer::BitXOr','int',([-1],[7]),[-8]),
 ('Integer::BitNot','int',([0],),[-1]),
 ('Integer::BitLShift','int',([1073741825],[1]),[-2147483646]),
 ('Integer::BitRShift','int',([-8],[2]),[-2]),
 ('Boolean::LogicAnd','bool',([True],[False]),[False]),
 ('Boolean::LogicOr','bool',([False],[True]),[True]),
 ('Boolean::LogicNot','bool',([True],),[False]),
 ('Boolean::LogicEq','bool',([False],[False]),[True]),
 ('Boolean::LogicNEq','bool',([True],[False]),[True]),
 ('Numeric::Min','float',([-3,2,8],[1]),[-3,1,1]),
 ('Numeric::Max','int',([-3,2,8],[1]),[1,2,8]),
 ('Numeric::Clamp','float',([-3,.5,8],[-1],[1]),[-1,.5,1]),
 ('Numeric::Sign','int',([-7,0,9],),[-1,0,1]),
 ('Numeric::Step','float',([-.5,0,.5],),[0,1,1]),
 ('Numeric::Ceil','float',([-1.25,0,1.25],),[-1,0,2]),
 ('Numeric::Trunc','float',([-1.25,0,1.25],),[-1,0,1]),
 ('Numeric::Frac','float',([-1.25,0,1.25],),[.75,0,.25]),
 # Other admitted kind/shape combinations,not new capability counts.
 ('Numeric::Min','int',([-3,2,8],[1]),[-3,1,1]),
 ('Numeric::Max','float',([-3,2,8],[1]),[1,2,8]),
 ('Numeric::Clamp','int',([-3,0,8],[-1],[1]),[-1,0,1]),
 ('Numeric::Sign','float',([-7,0,9],),[-1,0,1]),
 ('Integer::BitLShift','int',([-1],[31]),[-2147483648]),
 ('Integer::BitRShift','int',([-2147483648],[31]),[-1]),
)

def expression(op,kind,values):
    code=[instruction('CONST',kind,len(v),values=list(v)) for v in values]
    code.append(instruction(op,kind,max(map(len,values)),args=range(len(values))))
    return code

def math_fixture():
    source=fixture();stage=source['stages']['INITIALIZE'];expected={}
    for number,(op,kind,values,result) in enumerate(CASES):
        name='User.math'+str(number);width=len(result)
        source['attributes'][name]=dict(kind=kind,width=width,initial=[False if kind=='bool' else 0]*width)
        # Actual buffer reads prevent glslc -O from replacing every operation
        # with a folded literal. The GPU must evaluate the admitted operation.
        code=[]
        for argument,value in enumerate(values):
            input_name='User.mathInput'+str(number)+'.a'+str(argument)
            source['attributes'][input_name]=dict(kind=kind,width=len(value),initial=list(value))
            code.append(instruction('CURRENT_PARTICLE_FIELD',kind,len(value),source_field=input_name))
        code.append(instruction(op,kind,width,args=range(len(values))));base=len(stage['instructions'])
        for item in code:item['args']=[a+base for a in item['args']]
        stage['instructions'].extend(code);stage['fields'][name]=len(stage['instructions'])-1
        expected[name]=result
    return source,expected

def isolated(code):
    source=fixture();kind=code[-1]['kind'];width=code[-1]['width']
    source['attributes']['User.result']=dict(kind=kind,width=width,initial=[False if kind=='bool' else 0]*width)
    source['stages']={'INITIALIZE':dict(instructions=code,fields={'User.result':len(code)-1})}
    return source

def fault_fixture(name):
    source=fixture()
    if name.startswith('shift'):
        count={'shift_negative':-1,'shift_32':32}[name]
        # Read from actual state;fault may not be optimized into another value.
        source['attributes']['User.badCount']=dict(kind='int',width=1,initial=[count])
        code=[instruction('CONST','int',values=[1]),
            instruction('CURRENT_PARTICLE_FIELD','int',source_field='User.badCount'),
            instruction('Integer::BitLShift','int',args=[0,1])]
        target='User.counter'
    elif name=='clamp_reversed':
        code=expression('Numeric::Clamp','float',([0],[2],[1]));target='User.scale'
    else:raise ValueError('UNKNOWN_MATH_FAULT_FIXTURE')
    source['stages']['UPDATE']=dict(instructions=code,fields={target:len(code)-1})
    return source

class AuthoredMathTests(unittest.TestCase):
    def test_all_operations_have_independent_gpu_expectations(self):
        self.assertEqual(set(x[0] for x in CASES),AUTHORED_MATH_BUILTINS)
        source,expected=math_fixture();before=copy.deepcopy(source)
        compiled=compile_authored_gpu_programme(source)
        self.assertEqual(source,before);self.assertEqual(len(expected),25)
        self.assertEqual(set(compiled['stages']['INITIALIZE']['manifest']['authored_math_builtins']['operations']),AUTHORED_MATH_BUILTINS)
        self.assertNotIn('authored_math_builtins',compiled['stages']['UPDATE']['manifest'])
        self.assertFalse(compiled['gpu_executed'])
        inputs=[i for i in source['stages']['INITIALIZE']['instructions'] if i['op']=='CURRENT_PARTICLE_FIELD' and i.get('source_field','').startswith('User.mathInput')]
        self.assertEqual(len(inputs),sum(len(row[2])for row in CASES))

    def test_valid_shapes_1_through_4_compile(self):
        for width in range(1,5):
            for op in ('Numeric::Min','Numeric::Max','Numeric::Clamp','Numeric::Sign',
                       'Numeric::Step','Numeric::Ceil','Numeric::Trunc','Numeric::Frac'):
                for kind in ('float','int') if op in ('Numeric::Min','Numeric::Max','Numeric::Clamp','Numeric::Sign') else ('float',):
                    with self.subTest(op=op,kind=kind,width=width):
                        values=([0]*width,[-1],[1]) if op=='Numeric::Clamp' else (([0]*width,[1]) if op in ('Numeric::Min','Numeric::Max') else ([0]*width,))
                        compile_authored_gpu_programme(isolated(expression(op,kind,values)))

    def test_wrong_types_and_arity_fail_closed(self):
        for op,kind,values,result in CASES:
            with self.subTest(op=op,kind=kind):
                code=expression(op,kind,values);code[-1]['args']=[]
                with self.assertRaisesRegex(ValueError,'GPU_OPERAND_ARITY_INVALID'):
                    compile_authored_gpu_programme(isolated(code))
        for op,kind,values,reason in (
            ('Integer::BitAnd','float',([1],[2]),'GPU_BITWISE_SCALAR_INT32_REQUIRED'),
            ('Integer::BitAnd','int',([1,2],[2,3]),'GPU_BITWISE_SCALAR_INT32_REQUIRED'),
            ('Boolean::LogicAnd','int',([1],[0]),'GPU_LOGIC_SCALAR_BOOL_REQUIRED'),
            ('Boolean::LogicNot','bool',([True,False],),'GPU_LOGIC_SCALAR_BOOL_REQUIRED'),
            ('Numeric::Min','bool',([True],[False]),'GPU_RANGE_NUMERIC_TYPE_REQUIRED'),
            ('Numeric::Ceil','int',([1],),'GPU_FLOAT_INTRINSIC_TYPE_REQUIRED')):
            with self.subTest(op=op,kind=kind,values=values):
                with self.assertRaisesRegex(ValueError,reason):
                    compile_authored_gpu_programme(isolated(expression(op,kind,values)))
        code=expression('Numeric::Max','float',([1,2],[1,2,3]));code[-1]['width']=3
        with self.assertRaisesRegex(ValueError,'GPU_OPERAND_WIDTH_MISMATCH'):
            compile_authored_gpu_programme(isolated(code))
        code=expression('Numeric::Min','float',([1],[2]));code[1]['kind']='int'
        with self.assertRaisesRegex(ValueError,'GPU_RANGE_NUMERIC_TYPE_REQUIRED'):
            compile_authored_gpu_programme(isolated(code))

    def test_imported_profile_does_not_gain_unproven_operations(self):
        for op,kind,values,result in CASES:
            code=expression(op,kind,values)
            program=dict(sim_target='ENiagaraSimTarget::GPUComputeSim',source_sha256='0'*64,
                instructions=code,fields={'User.result':len(code)-1})
            with self.subTest(op=op):
                with self.assertRaisesRegex(ValueError,'GPU_AUTHORED_BUILTIN_SOURCE_PROFILE_UNPROVEN'):
                    compile_gpu_particle_program(program,{'lookup_resources':{},'bindings':[]},source_revision=SOURCE_REVISION)

    def test_invalid_runtime_domains_are_explicit_health_faults(self):
        for name,mask in (('shift_negative',2),('shift_32',2),('clamp_reversed',4)):
            with self.subTest(name=name):
                shader=compile_authored_gpu_programme(fault_fixture(name))['stages']['UPDATE']['shader']
                self.assertIn('atomicOr(health.faultMask,'+str(mask)+'u);return;',shader)
                self.assertNotIn('&31',shader)

    def test_retained_13_ordinary_examples_are_byte_identical(self):
        from vfx_core_reference_examples import examples,LAB
        saved=json.loads((LAB/'evidence/core_p1_math_before.json').read_bytes())
        # Receipt's exact structure is deliberately checked,not silently skipped.
        actual={}
        legacy_ids={row['id']for row in saved['legacy_stage_controls']}
        for name,case in examples().items():
            if case['kind']=='stage' and name in legacy_ids:
                c=compile_authored_gpu_programme(case['source'])
                actual[name]={stage:hashlib.sha256(v['shader'].encode()).hexdigest() for stage,v in c['stages'].items()}
        self.assertEqual(actual,{row['id']:row['shader_sha256'] for row in saved['legacy_stage_controls']})

    def test_native_ping_pong_never_mutates_pending_descriptor_sets(self):
        # Hot-path structural guard,not a substitute for actual GPU regression.
        from test_vfx_programme import ROOT
        text=(ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxSourceGpuResources.h').read_text()
        for start,end in (('void compactCurrent(', 'Buffer countBuffer('),
                          ('void advanceOutputIntoCurrent(', 'void dispatch('),
                          ('void dispatch(', '\nprivate:')):
            body=text.split(start,1)[1].split(end,1)[0]
            self.assertNotIn('updateDescriptorSetBuffer',body)
            self.assertNotIn('createDescriptorSet',body)
            self.assertNotIn('.finish(',body)
        self.assertIn('mSets[stage][mCurrentParity+2*mInitialParity]',text)
        self.assertIn('mCompactSets[mCurrentParity+2*mInitialParity]',text)

def record_review():
    """Aggregate bounded mechanics+actual native evidence,not core acceptance."""
    from vfx_core_readiness import LAB,ROOT,read
    read() # reject an invalid/superseded mission route
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(AuthoredMathTests)
    result=unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    proofs=[]
    for suffix in ('01','shiftneg','shift32','clamp'):
        folder=ROOT/('_work/vfx_programme_math_live_gpu_01'if suffix=='01'else'_work/vfx_programme_math_live_'+suffix+'_gpu')
        run=json.loads((folder/'run.json').read_bytes());native=json.loads((folder/'native.json').read_bytes())
        if run['status']!='PASS' or native['status']!='PASS' or not native['product_cpp_owner'] or not native['gpu_executed']:
            raise ValueError('MATH_NATIVE_PROOF_REQUIRED:'+suffix)
        fixture_path=ROOT/('_work/vfx_programme_math_live_01'if suffix=='01'else'_work/vfx_programme_math_live_'+suffix)/'manifest.json'
        if hashlib.sha256(fixture_path.read_bytes()).hexdigest()!=run['fixture_sha256']:raise ValueError('MATH_FIXTURE_PROOF_DRIFT')
        fixture=json.loads(fixture_path.read_bytes());expected=math_fixture()[1]
        if not all(fixture['cases'][0]['initialized'].get(k)==v for k,v in expected.items()):raise ValueError('MATH_NUMERIC_EXPECTATIONS_MISSING')
        for source,digest in run['source_sha256'].items():
            if hashlib.sha256(Path(source).read_bytes()).hexdigest()!=digest:raise ValueError('MATH_DRIVER_SOURCE_DRIFT')
        proofs.append(dict(path=str(folder),run_sha256=hashlib.sha256((folder/'run.json').read_bytes()).hexdigest(),
            fixture_sha256=run['fixture_sha256'],expected_numeric_cases=len(expected),warm_steps=native['warm_steps'],
            backend=native['backend'],product_cpp_owner=True,rendered_frames=0))
    source='tools/ue_asset_tool/src/ueassettool/gpu_particle_program.py'
    before=json.loads((LAB/'evidence/core_p1_math_before.json').read_bytes())['source_before_sha256']
    sets={
        'VFX_MATH_BITS':sorted(x for x in AUTHORED_MATH_BUILTINS if x.startswith('Integer::')),
        'VFX_MATH_LOGIC':sorted(x for x in AUTHORED_MATH_BUILTINS if x.startswith('Boolean::')),
        'VFX_MATH_RANGES':['Numeric::Min','Numeric::Max','Numeric::Clamp','Numeric::Sign','Numeric::Step'],
        'VFX_MATH_ROUNDING':['Numeric::Ceil','Numeric::Trunc','Numeric::Frac'],
    }
    updates={identity:dict(supported_authored_op_names=ops,
        finding='C4 P1: authored stage now supports '+','.join(ops)+
            '. Existing C++/Mali typed programme passed 25 independent numeric expectations and invalid-domain quarantine;13legacy GLSL controls byte-identical. Imported source entry intentionally rejects newly added names pending source profile/type/version closure;general ordinary app compiler provider still absent. Not whole-group acceptance.')for identity,ops in sets.items()}
    header='apps/engine/src/main/cpp/vfx/SolumVfxSourceGpuResources.h'
    old_native=json.loads((ROOT/'_work/vfx_programme_native_06/manifest.json').read_bytes())
    old_header=next(value for path,value in old_native['native_source_sha256'].items()if path.endswith('/'+header))
    source_run=ROOT/'_work/vfx_programme_immutable_source_gpu_01'
    source_detail=json.loads((source_run/'native.json').read_bytes())
    source_summary=json.loads((source_run/'run.json').read_bytes())
    if not(source_summary['status']=='PASS' and source_detail['status']=='PASS' and source_detail['spawn_programs_executed']==6
            and source_detail['update_programs_executed']==6 and source_detail['compaction_dispatches']==12):raise ValueError('UNCHANGED_SOURCE_GPU_COMPACTION_REGRESSION_REQUIRED')
    matched=ROOT/'_work/vfx_programme_immutable_matched_gpu_01'
    a0=json.loads((ROOT/'_work/vfx_programme_math_clamp_gpu/run.json').read_bytes())
    b=json.loads((matched/'run.json').read_bytes())
    if not(a0['status']=='FAIL' and b['status']=='PASS' and a0['fixture_sha256']==b['fixture_sha256']):raise ValueError('LIFETIME_MATCHED_SOURCE_TEST_REQUIRED')
    main=LAB/'target_integration/core_p1_presenter_gpu_01'
    main_run=json.loads((main/'run.json').read_bytes());main_detail=json.loads((main/'native.json').read_bytes())
    if not(main_run['status']=='PASS' and main_detail['status']=='PASS' and main_detail.get('generic_local_source_compiler')
            and main_detail.get('canonical_publication_restore') and main_detail.get('restored_document_gpu_executed')
            and main_detail.get('source_compile_calls',0)>=6):raise ValueError('CURRENT_GENERIC_CANONICAL_CONSUMER_REQUIRED')
    for path,digest in main_run['compiler_inputs_sha256'].items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=digest:raise ValueError('CURRENT_GENERIC_COMPILER_DEPENDENCY_DRIFT')
    receipt=dict(owner='CORE5_C4_P1_TYPED_MATH',status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',
        whole_group_credit=0,operations=sorted(AUTHORED_MATH_BUILTINS),numeric_cases=25,
        cpu_test_methods=result.testsRun,legacy_byte_identical_controls=13,
        source_authority='UE5.1.1 Niagara operator index,commit '+SOURCE_REVISION,
        changed_sources={source:dict(before_sha256=before,after_sha256=hashlib.sha256((ROOT/source).read_bytes()).hexdigest()),
            header:dict(before_sha256=old_header,after_sha256=hashlib.sha256((ROOT/header).read_bytes()).hexdigest())},
        capability_updates=updates,actual_native_proofs=proofs,
        canonical_consumer=dict(path=str(main),generic_local_source_compiler=True,
            canonical_publication_restore=True,restored_document_gpu_executed=True,
            source_compile_calls=main_detail['source_compile_calls'],
            scope='Actual existing API/main component with trusted local CLI injection;not packaged ordinary app provider'),
        consumer_updates=[g['id']for g in read()[1]if g['implementation_package']=='P1_PROGRAMME'],
        ownership='Existing cold typed lowerer -> SPIRV -> same native GpuProgramme/SourceGpuBodyResources -> Filament Vulkan;no second VM/renderer/clock',
        runtime_cost='Selected shader ops and health guards only;no added CPU particle copies/allocations/locks/logs/JNI sync',
        descriptor_lifetime_fix=dict(owner=header,prior_failure='_work/vfx_programme_math_clamp_gpu/native.json',
            prior_actual='120accepted updates;Position60instead61;notPASS',
            cause='Pending Vulkan descriptor set buffer bindings mutated during current/output ping-pong;barriers do not make pending set updates legal',
            fix='Immutable stage descriptor combinations:2normal ping-pong;4when compaction has independent initial pair. Cold preallocation only,no hot descriptor update',
            source_compaction_regression=str(source_run),matched_same_fixture_b=str(matched),fork_changed=False),
        limitations=['Authored scalar int/bool and declared float/int1..4 only;imported source/profile not certified',
            'No rendering or visual/AAA/performance acceptance;ordinary app provider absent',
            'C4notcomplete;111group baseline and0whole-group VERIFIED unchanged'])
    (LAB/'evidence/core_p1_math_review.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],operations=19,numeric_cases=25,actual_gpu_runs=len(proofs),whole_group_credit=0)))

if __name__=='__main__':
    if sys.argv[1:]==['--review']:record_review()
    elif len(sys.argv) in (3,4) and sys.argv[1]=='--prepare':
        source,expected=math_fixture()
        prepare_native_fixture(sys.argv[2],staged=source,extra_expected=expected,
            fault_source=fault_fixture(sys.argv[3]) if len(sys.argv)==4 else None)
    else:unittest.main()
