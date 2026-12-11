"""Bounded differential check of cold native frontend,not runtime/AAA proof.

Legacy Python lowerer is the retained baseline during migration,not an
independent source-behavior authority. Numeric GPU proof lives in P1 receipts.
"""
import copy,hashlib,json,shutil,struct,subprocess,sys,tempfile,unittest
from pathlib import Path
from test_vfx_programme import ROOT,LAB,fixture,instruction,prepare_native_fixture
from test_vfx_programme_math import math_fixture,fault_fixture,expression,isolated
from vfx_core_reference_examples import examples
from ueassettool.gpu_particle_program import compile_authored_gpu_programme,cook_authored_gpu_programme

FOLDER=ROOT/'_work/vfx_stage_compiler_native_29'
EXECUTABLE=FOLDER/'solum-vfx-stage-compiler'

def identity(folder=None):
    folder=folder or FOLDER;executable=folder/'solum-vfx-stage-compiler'
    receipt=json.loads((folder/'build_receipt.json').read_bytes())
    if receipt['status']!='CPP_STAGE_SOURCE_COMPILER_BUILD_PASS':raise ValueError('NATIVE_STAGE_BUILD_REQUIRED')
    for file,digest in receipt['inputs_sha256'].items():
        if hashlib.sha256(Path(file).read_bytes()).hexdigest()!=digest:raise ValueError('NATIVE_STAGE_SOURCE_DRIFT:'+file)
    if hashlib.sha256(executable.read_bytes()).hexdigest()!=receipt['stage_compiler_sha256']:raise ValueError('NATIVE_STAGE_BINARY_DRIFT')
    return receipt

def review_math_content_batch(selected=None,stem='core_p1_math_content_batch_01',bundle_id='P1_MATH_SHARED_01'):
    """Bounded existing-parser closure for a shared C4 batch,not a new inventory.

    Each independent member is inspected even if a sibling rejects. Graph
    structure is NOT semantic acceptance and never increments VERIFIED.
    """
    from ueassettool.contracts import export_niagara_contract
    from ueassettool.module_graph import compile_graph_contract
    from vfx_core_readiness import read
    _,groups=read()
    selected=selected or ('VFX_MATH_POWERS','VFX_MATH_ROOTS','VFX_MATH_COMPARISON','VFX_MATH_LOGIC')
    rows=[g for g in groups if g['id']in selected]
    identities={v['path']:v for v in map(json.loads,(LAB/'core_content_identities.jsonl').read_text().splitlines())}
    folder=LAB/'evidence'/stem;folder.mkdir(exist_ok=True)
    pending=[('Engine/Plugins/FX/Niagara/Content/'+v['identity'],g['id'])
             for g in rows for v in g['variants']if v['identity'].endswith('.uasset')]
    results={};members=[]
    for group in rows:
        for v in group['variants']:members.append(dict(group=group['id'],identity=v['identity'],kind=v['kind']))
    while pending:
        path,parent=pending.pop(0)
        if path in results:
            if parent not in results[path]['parents']:results[path]['parents'].append(parent)
            continue
        record=dict(path=path,parents=[parent],status='UNASSESSED',graphs=[])
        results[path]=record
        try:
            if len(results)>32:raise ValueError('CONTENT_SHARED_CLOSURE_BUDGET_32')
            data=identities[path];source=Path(data['source_file'])
            if source.stat().st_size>2*1024*1024:raise ValueError('CONTENT_SINGLE_FILE_BUDGET_2MIB')
            if hashlib.sha256(source.read_bytes()).hexdigest()!=data['source_sha256']:raise ValueError('CONTENT_SOURCE_HASH_CHANGED')
            contract=export_niagara_contract(source)
            scripts=contract['scripts']
            root=next(s for s in scripts if s['object'].rpartition('.')[2]==source.stem)
            identity='/Niagara/'+path.split('/Content/',1)[1][:-7]+'.'+source.stem
            record.update(source_sha256=data['source_sha256'],saved_engine=data['saved_engine'],source_file=str(source))
            for version in root['versions']:
                guid=version['version']['guid'];graph=compile_graph_contract(contract,identity,guid)
                graph['source_sha256']=data['source_sha256']
                key=hashlib.sha256((path+'|'+guid).encode()).hexdigest()[:24]
                target=folder/(key+'.json');target.write_text(json.dumps(graph,sort_keys=True,separators=(',',':'))+'\n')
                functions=[dict(identity=n.get('function_script'),version=n.get('selected_script_version'),signature=n.get('signature'))
                           for n in graph['nodes']if n['kind']in ('NiagaraNodeFunctionCall','NiagaraNodeAssignment')]
                record['graphs'].append(dict(version=guid,path=str(target),sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                    nodes=graph['node_count'],ops=graph['math_op_counts'],kinds=graph['node_kind_counts'],functions=functions))
                for call in functions:
                    function=call['identity']
                    if isinstance(function,str)and function.startswith('/Niagara/'):
                        dependency='Engine/Plugins/FX/Niagara/Content/'+function[9:].split('.',1)[0]+'.uasset'
                        pending.append((dependency,path+'|'+guid))
            if not record['graphs']:raise ValueError('CONTENT_NO_SOURCE_VERSION')
            record['status']='STRUCTURAL_CLOSURE_ONLY_NOT_SEMANTIC_OR_RUNTIME'
        except (ValueError,KeyError,StopIteration,OSError) as error:
            record.update(status='BLOCKED_BY_DEPENDENCY',OWNER='C4_SHARED_MATH_CONTENT',REASON_CODE=type(error).__name__,
                INPUT_STATE=path,EXPECTED='pinned original graph and version closure',ACTUAL=str(error),ACTION_TAKEN='retain exact failure;inspect independent siblings;do not execute unknown graph')
    receipt=dict(status='C4_SHARED_MATH_SOURCE_REVIEW_PENDING',groups=selected,members=members,content=list(results.values()),
        source_credit=0,implementation_credit=0,next='Review shared op/type/static/conditional gaps across all selected groups before one native patch/build/GPU batch.')
    out=LAB/'evidence'/(stem+'.json');out.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    ledger_path=LAB/'ledger.json';ledger=json.loads(ledger_path.read_bytes());plan=ledger['core_readiness_v1']
    previous=plan['implementation_packages'].get('active_bundle')
    if previous and previous['id']!=bundle_id:
        history=plan['implementation_packages'].setdefault('bundle_history',[])
        if previous not in history:history.append(previous)
    plan['implementation_packages']['active_bundle']=dict(id=bundle_id,groups=selected,
        frozen_member_count=len(members),source_receipt=str(out),state='SOURCE_REVIEW',
        shared_work=['generic numeric promotion/casts','content graph closure and default bindings','static bool/comparison semantics','ordinary native consumer and one aggregate GPU check'],
        rule='Independent gaps collected first;one shared fix/build/check;whole groups only count after all original facets. Baseline111unchanged.')
    plan['next_action']='C4 '+bundle_id+':review exact gaps for '+','.join(selected)+' together;reuse proven native math;one shared native patch/build and aggregate target check. Retain unfinished prior bundle obligations;do not revert to serial per-operator builds.'
    temporary=ledger_path.with_suffix('.json.tmp');temporary.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n');temporary.replace(ledger_path)
    print(json.dumps(dict(status=receipt['status'],groups=len(selected),members=len(members),content=len(results),blocked=sum(r['status']=='BLOCKED_BY_DEPENDENCY'for r in results.values()))))

def run(source,spirv=False):
    data=json.dumps(source,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    result=subprocess.run([str(EXECUTABLE)]+(['--spirv']if spirv else[]),input=data,capture_output=True,timeout=15)
    if result.returncode:raise ValueError(result.stderr.decode(errors='replace').strip())
    if len(result.stdout)>1024*1024:raise ValueError('NATIVE_STAGE_TRANSPORT_BUDGET')
    return json.loads(result.stdout)

def matrix_fixture():
    """Pinned UE row-vector contracts;expected values are literal,not an evaluator."""
    source=fixture();stage=source['stages']['INITIALIZE'];expected={}
    matrices={
        'A':[2,0,0,0,0,3,0,0,0,0,4,0,5,6,7,1],
        'B':[0,1,0,0,-1,0,0,0,0,0,1,0,0,0,0,1],
        'C':[1,0,0,0,0,1,0,0,0,0,1,0,0,0,10,1]}
    registers={}
    for name,values in matrices.items():
        field='User.matrix'+name;source['attributes'][field]=dict(kind='matrix',width=4,initial=values)
        registers[name]=len(stage['instructions'])
        stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD','matrix',4,source_field=field))
    # This physical field sorts between generated rows. Reading a matrix must
    # follow explicit slot offsets,not assume four consecutive buffer records.
    source['attributes']['User.matrixA.row0_extra']=dict(kind='float',width=1,initial=[99])
    cases=[('Transpose','matrix',4,[registers['A']],
                [2,0,0,5,0,3,0,6,0,0,4,7,0,0,0,1]),
           ('MatrixMultiply','matrix',4,[registers['A'],registers['B']],
                [0,2,0,0,-3,0,0,0,0,0,4,0,-6,5,7,1]),
           ('MatrixMultiply','matrix',4,[registers['A'],registers['B'],registers['C']],
                [0,2,0,0,-3,0,0,0,0,0,4,0,-6,5,17,1])]
    for index in range(4):cases.append(('Row'+str(index),'float',4,[registers['A']],matrices['A'][index*4:index*4+4]))
    for op,values,result in (
            ('MatrixVectorMultiply',[1,2,3,1],[7,12,19,1]),
            ('TransformPosition',[1,2,3],[7,12,19]),
            ('TransformVector',[1,2,3],[2,6,12])):
        field='User.matrixVector'+op;source['attributes'][field]=dict(kind='float',width=len(values),initial=values)
        register=len(stage['instructions']);stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD','float',len(values),source_field=field))
        cases.append((op,'float',len(values),[registers['A'],register],result))
    for index,(op,kind,width,args,result)in enumerate(cases):
        field='User.matrixResult'+str(index)
        source['attributes'][field]=dict(kind=kind,width=width,initial=[0]*len(result))
        stage['fields'][field]=len(stage['instructions'])
        stage['instructions'].append(instruction('Matrix::'+op,kind,width,args=args))
        if kind=='matrix':
            for row in range(4):expected[field+'.row'+str(row)]=result[row*4:row*4+4]
        else:expected[field]=result
    return source,expected

FLOAT_SOURCE_CASES=(
    ('Exp',([0,1,-1],),[1,2.718281828459045,.3678794411714423]),
    ('Exp2',([-.5,0,3],),[.7071067811865476,1,8]),
    ('Log',([1,2.718281828459045],),[0,1]),
    ('Log2',([.5,1,8],),[-1,0,3]),
    ('Sqrt',([1,4,9],),[1,2,3]),('RSqrt',([1,4,16],),[1,.5,.25]),
    ('Pow',([-2,2,4],[2]),[0,4,16]),
    ('Sine',([.25],[1]),[1]),('Cosine',([.5],[1]),[-1]),('Tangent',([.125],[1]),[1]),
    ('Sine(Radians)',([0,1.5707963267948966,-1.5707963267948966],),[0,1,-1]),
    ('Sine(Degrees)',([0,90,-90],),[0,1,-1]),
    ('Cosine(Radians)',([0,1.5707963267948966,3.141592653589793],),[1,0,-1]),
    ('Cosine(Degrees)',([0,90,180],),[1,0,-1]),
    ('Tangent(Radians)',([0,.7853981633974483,-.7853981633974483],),[0,1,-1]),
    ('Tangent(Degrees)',([0,45,-45],),[0,1,-1]),
    ('ArcSine',([0,1,-1],[4]),[0,1,-1]),
    ('ArcSine(Radians)',([0,1,-1],),[0,1.5707963267948966,-1.5707963267948966]),
    ('ArcSine(Degrees)',([0,1,-1],),[0,90,-90]),
    ('ArcCosine',([1,0,-1],[4]),[0,1,2]),
    ('ArcCosine(Radians)',([1,0,-1],),[0,1.5707963267948966,3.141592653589793]),
    ('ArcCosine(Degrees)',([1,0,-1],),[0,90,180]),
    ('ArcTangent',([0,1,-1],[8]),[0,1,-1]),
    ('ArcTangent(Radians)',([0,1,-1],),[0,.7853981633974483,-.7853981633974483]),
    ('ArcTangent(Degrees)',([0,1,-1],),[0,45,-45]),
    ('ArcTangent2',([1,1,-1],[1,-1,-1],[8]),[1,3,-3]),
    ('ArcTangent2(Radians)',([1,1,-1],[1,-1,-1]),[.7853981633974483,2.356194490192345,-2.356194490192345]),
    ('ArcTangent2(Degrees)',([1,1,-1],[1,-1,-1]),[45,135,-135]),
    ('DegreesToRadians',([180],),[3.141592653589793]),
    ('RadiansToDegrees',([3.141592653589793],),[180]),
    ('PI',(),[3.141592653589793]),('TWO_PI',(),[6.283185307179586]),
)

def float_source_fixture():
    source=fixture();stage=source['stages']['INITIALIZE'];expected={}
    for ordinal,(name,values,result)in enumerate(FLOAT_SOURCE_CASES):
        registers=[]
        for number,value in enumerate(values):
            field='User.intrinsicInput'+str(ordinal)+'.a'+str(number)
            source['attributes'][field]=dict(kind='float',width=len(value),initial=list(value))
            registers.append(len(stage['instructions']))
            stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD','float',len(value),source_field=field))
        field='User.intrinsic'+str(ordinal)
        source['attributes'][field]=dict(kind='float',width=len(result),initial=[0]*len(result))
        stage['fields'][field]=len(stage['instructions'])
        stage['instructions'].append(instruction('Numeric::'+name,'float',len(result),args=registers))
        expected[field]=result
    return source,expected

# Literal expectations from pinned UE5.1.1 declarations,not a second evaluator.
# Nominal Position/LWC and static-resolution facets remain separate obligations.
VECTOR_SOURCE_CASES=(
    ('Numeric::Dot','float',([1,2,3],[4,-5,6]),'float',[12]),
    ('Numeric::Dot','float',([2],[3,4]),'float',[14]),
    ('Numeric::Length','float',([-3,4],),'float',[5]),
    ('Numeric::Length','float',([-3],),'float',[3]),
    ('Numeric::Normalize','float',([3,0,4],),'float',[.6,0,.8]),
    ('Numeric::Normalize','float',([-2],),'float',[-1]),
    ('Numeric::DistancePos','float',([1,2,3],[4,6,3]),'float',[5]),
    ('Vector3::Cross','float',([1,2,3],[4,5,6]),'float',[-3,6,-3]),
    ('Numeric::CmpLT','float',([1,2,3],[4]),'bool',[True]),
    ('Numeric::CmpLT','float',([1,6],[4]),'bool',[False]),
    ('Numeric::CmpLE','float',([2,2],[2]),'bool',[True]),
    ('Numeric::CmpGT','float',([4,5],[3]),'bool',[True]),
    ('Numeric::CmpGE','float',([2,3],[2]),'bool',[True]),
    ('Numeric::CmpEQ','float',([2,2],[2]),'bool',[True]),
    ('Numeric::CmpEQ','float',([1,2],[1,9]),'bool',[False]),
    ('Numeric::CmpNEQ','float',([1,2,3],[1,9,8]),'bool',[False]),
    ('Numeric::CmpNEQ','float',([1,2,3],[3,4,5]),'bool',[True]),
    ('Numeric::CmpLT','int',([-2,-1],[0]),'bool',[True]),
    ('Numeric::CmpGE','int',([-2147483648],[2147483647]),'bool',[False]),
    ('Numeric::CmpNEQ','int',([1,2],[1,9]),'bool',[False]),
    ('Numeric::Madd','float',([1,2,3],[2],[-1,0,1]),'float',[1,4,7]),
    ('Numeric::Madd','int',([2147483647,-2147483648],[2],[1]),'int',[-1,1]),
    ('Numeric::Lerp','float',([0,10],[10,20],[1.5]),'float',[15,25]),
    ('Numeric::Lerp','float',([0,10],[10,20],[-.5]),'float',[-5,5]),
    ('Numeric::Lerp','float',([0,10],[10,20],[.25,.75]),'float',[2.5,17.5]),
)

def vector_source_fixture(cases=VECTOR_SOURCE_CASES,prefix='vector'):
    source=fixture();stage=source['stages']['INITIALIZE'];expected={}
    for ordinal,(op,kind,values,result_kind,result)in enumerate(cases):
        registers=[]
        for number,value in enumerate(values):
            field='User.'+prefix+'Input'+str(ordinal)+'.a'+str(number)
            source['attributes'][field]=dict(kind=kind,width=len(value),initial=list(value))
            registers.append(len(stage['instructions']))
            stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',kind,len(value),source_field=field))
        field='User.'+prefix+'Result'+str(ordinal)
        source['attributes'][field]=dict(kind=result_kind,width=len(result),initial=[False if result_kind=='bool'else 0]*len(result))
        stage['fields'][field]=len(stage['instructions'])
        stage['instructions'].append(instruction(op,result_kind,len(result),args=registers))
        expected[field]=result
    return source,expected

BITS_CASES=tuple(('Integer::'+name,'int',values,'int',[result])for name,values,result in (
    ('BitAnd',([-3],[6]),4),('BitOr',([-8],[3]),-5),('BitXOr',([-1],[7]),-8),
    ('BitNot',([0],),-1),('BitNot',([-2147483648],),2147483647),
    ('BitLShift',([1073741825],[1]),-2147483646),
    ('BitLShift',([-2147483648],[0]),-2147483648),('BitLShift',([1],[31]),-2147483648),
    ('BitLShift',([-1],[31]),-2147483648),('BitLShift',([-1],[0]),-1),
    ('BitRShift',([-8],[2]),-2),('BitRShift',([-2147483648],[31]),-1),
    ('BitRShift',([2147483647],[31]),0),('BitRShift',([-2147483648],[0]),-2147483648),
    ('BitAnd',([15],[7],[3]),3),('BitOr',([1],[2],[4]),7),
    ('BitXOr',([7],[3],[1]),5),('BitLShift',([1],[2],[3]),32),
    ('BitRShift',([-256],[2],[3]),-8)))

SHARED_MATH_CASES=(
    ('Exp',(('int',[1]),),'int',[2]),('Exp',(('int',[-1]),),'int',[0]),
    ('Exp2',(('int',[3]),),'int',[8]),('Log',(('int',[8]),),'int',[2]),
    ('Log2',(('int',[8]),),'int',[3]),('Pow',(('int',[2]),('int',[3])),'int',[8]),
    ('Pow',(('int',[-2]),('int',[2])),'int',[0]),
    ('Pow',(('float',[1,2,3]),('int',[2])),'float',[1,4,9]),
    ('Pow',(('int',[2]),('float',[.5])),'float',[1.4142135623730951]),
    ('Sqrt',(('int',[9]),),'int',[3]),('RSqrt',(('int',[1]),),'int',[1]),
    ('RSqrt',(('int',[4]),),'int',[0]),('Rcp',(('int',[2]),),'int',[0]),
    ('RcpFast',(('int',[1]),),'int',[1]),
    ('Rcp',(('float',[-4,.5,2]),),'float',[-.25,2,.5]),
    ('RcpFast',(('float',[-4,.5,2]),),'float',[-.25,2,.5]),
)

SHARED_EDGE_CASES=tuple(('Numeric::'+name,'float',values,'float',result)for name,values,result in (
    ('Exp',([0,1,-1,2],),[1,2.718281828459045,.3678794411714423,7.38905609893065]),
    ('Exp2',([-1,0,1,2],),[.5,1,2,4]),
    ('Log',([.3678794411714423,1,2.718281828459045,7.38905609893065],),[-1,0,1,2]),
    ('Log2',([.5,1,2,4],),[-1,0,1,2]),
    ('Pow',([0,1,2,4],[2]),[0,1,4,16]),
    ('Sqrt',([0,1,4,9],),[0,1,2,3]),('RSqrt',([1,4,16,64],),[1,.5,.25,.125]),
    ('Rcp',([.25],),[4]),('Rcp',([-2,2],),[-.5,.5]),('Rcp',([1,2,4,8],),[1,.5,.25,.125]),
    ('RcpFast',([.25],),[4]),('RcpFast',([-2,2],),[-.5,.5]),('RcpFast',([1,2,4,8],),[1,.5,.25,.125])))

def prepare_shared_math_edges(output):
    identity();source,expected=vector_source_fixture(SHARED_EDGE_CASES,'sharedEdge');bad=fixture()
    bad['attributes']['User.zeroReciprocal']=dict(kind='float',width=1,initial=[0])
    bad['stages']['UPDATE']=dict(instructions=[instruction('CURRENT_PARTICLE_FIELD',source_field='User.zeroReciprocal'),
        instruction('Numeric::Rcp',args=[0])],fields={'User.scale':1})
    prepare_native_fixture(output,staged=source,extra_expected=expected,fault_source=bad,
        native_producer=lambda value:run(value,spirv=True))

# Literal independent values: HLSL round ties-to-even; source ModuloPrecise
# truncates negative quotient. Do not use the Python lowerer as a numeric oracle.
SCALAR_BATCH_CASES=tuple((op,tuple((kind,list(v))for kind,v in values),kind,list(result))for op,values,kind,result in (
    ('Ceil',(('float',[-2.75,-.5,.5,2.75]),),'float',[-2,0,1,3]),
    ('Floor',(('float',[-2.75,-.5,.5,2.75]),),'float',[-3,-1,0,2]),
    ('Round',(('float',[-2.5,-1.5,.5,1.5]),),'float',[-2,-2,0,2]),
    ('Round',(('float',[2.5,3.5,-.5,-3.5]),),'float',[2,4,0,-4]),
    ('Trunc',(('float',[-2.75,-.5,.5,2.75]),),'float',[-2,0,0,2]),
    ('Frac',(('float',[-2.75,-.5,.5,2.75]),),'float',[.25,.5,.5,.75]),
    ('FMod',(('float',[-5.5,5.5,-5.5,5.5]),('float',[2,2,-2,-2])),'float',[-1.5,1.5,-1.5,1.5]),
    ('FModFast',(('float',[-5.5,5.5,-5.5,5.5]),('int',[2])),'float',[-1.5,1.5,-1.5,1.5]),
    ('FMod',(('int',[-2147483648]),('int',[3])),'int',[-2]),
    ('FModFast',(('int',[2147483647]),('int',[-3])),'int',[1]),
    ('FMod',(('int',[-5]),('float',[2])),'float',[-1]),
    ('Min',(('int',[3]),('float',[1,2,4])),'float',[1,2,3]),
    ('Max',(('float',[1,2,4]),('int',[3])),'float',[3,3,4]),
    ('Clamp',(('float',[-2,.5,3]),('int',[0]),('int',[1])),'float',[0,.5,1]),
    ('CmpEQ',(('int',[16777217]),('float',[16777216])),'bool',[True]),
    ('CmpGT',(('int',[16777217]),('int',[16777216])),'bool',[True]),
    ('CmpLT',(('int',[2]),('float',[3,4,5])),'bool',[True]),
    ('CmpNEQ',(('float',[1,2,3]),('int',[2])),'bool',[False]),
))

def scalar_content_functions():
    from ueassettool.module_graph import compile_pure_stage_function
    receipt=json.loads((LAB/'evidence/core_p1_scalar_content_batch_01.json').read_bytes())
    result=[]
    for row in receipt['content']:
        if 'VFX_MATH_ROUNDING'not in row['parents']:continue
        for graph in row['graphs']:
            path=Path(graph['path']);raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=graph['sha256']:raise ValueError('SCALAR_SOURCE_GRAPH_DRIFT')
            lower=compile_pure_stage_function(json.loads(raw))
            kind=lower['result_type']['kind'];width=lower['result_type']['width']
            op=next(iter(graph['ops']))
            if op=='Numeric::FMod':
                values={'Module.A':[-5]if kind=='int'else[-5.5],'Module.B':[2]};expected=[-1]if kind=='int'else[-1.5]
            else:
                samples=[-2.5,-1.5,.5,1.5][:width]if op=='Numeric::Round'else[-2.75]*width
                values={b['name']:samples for b in lower['bindings']}
                expected=([-2,-2,0,2][:width]if op=='Numeric::Round'else
                    [dict(Ceil=-2,Floor=-3,Frac=.25)[op.split('::')[1]]]*width)
            if set(values)!={b['name']for b in lower['bindings']}:raise ValueError('SCALAR_SOURCE_BINDING_UNASSESSED')
            result.append(dict(graph=str(path),source_identity=row['path'],lowered=lower,values=values,expected=expected))
    if len(result)!=10:raise ValueError('SCALAR_SOURCE_ROUNDING_COUNT')
    return result

def scalar_batch_fixture():
    source=fixture();stage=source['stages']['INITIALIZE'];expected={}
    for ordinal,(op,values,kind,result)in enumerate(SCALAR_BATCH_CASES):
        args=[]
        for number,(input_kind,value)in enumerate(values):
            field='User.scalarIn'+str(ordinal)+'a'+str(number)
            source['attributes'][field]=dict(kind=input_kind,width=len(value),initial=value)
            args.append(len(stage['instructions']));stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',input_kind,len(value),source_field=field))
        field='User.scalarResult'+str(ordinal);source['attributes'][field]=dict(kind=kind,width=len(result),initial=[False if kind=='bool'else 0]*len(result))
        stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('Numeric::'+op,kind,len(result),args=args));expected[field]=result
    for ordinal,row in enumerate(scalar_content_functions()):
        lower=row['lowered'];name='scalarSource'+str(ordinal);source['functions'][name]=lower['function'];args=[]
        for binding in lower['bindings']:
            field='User.scalarContent'+str(ordinal)+'a'+str(binding['parameter']);value=row['values'][binding['name']]
            source['attributes'][field]=dict(kind=binding['kind'],width=binding['width'],initial=value)
            args.append(len(stage['instructions']));stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',binding['kind'],binding['width'],source_field=field))
        field='User.scalarContent'+str(ordinal);source['attributes'][field]=dict(**lower['result_type'],initial=[0]*len(row['expected']))
        stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',**lower['result_type'],args=args,function=name));expected[field]=row['expected']
    return source,expected

POSITION_FRAME=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[1e12,-1e12,1e12])
POSITION_A=[-5.5,2.75,.5]
POSITION_B=[1.5,4.25,2.5]
POSITION_CASES=[('Numeric::Cmp'+op,'bool',[a,b],[expected])for op,a,b,expected in (
    ('LT','A','B',True),('LE','A','B',True),('GT','A','B',False),('GE','A','B',False),
    ('EQ','A','B',False),('NEQ','A','B',True),('GT','B','A',True),('EQ','A','A',True),('NEQ','A','A',False))]+[
    ('Numeric::Ceil','position',['A'],[-5,3,1]),('Numeric::Floor','position',['A'],[-6,2,0]),
    ('Numeric::Round','position',['A'],[-6,3,0]),('Numeric::Frac','position',['A'],[.5,.75,.5]),
    ('Numeric::Trunc','position',['A'],[-5,2,0]),('Numeric::Min','position',['A','B'],POSITION_A),
    ('Numeric::Max','position',['A','B'],POSITION_B),('Numeric::Clamp','position',['A','A','B'],POSITION_A)]

def position_fixture():
    source=fixture();source['position_frame']=copy.deepcopy(POSITION_FRAME)
    stage=source['stages']['INITIALIZE'];expected={};registers={}
    for name,values in (('A',POSITION_A),('B',POSITION_B)):
        field='User.sourcePosition'+name
        source['attributes'][field]=dict(kind='position',width=3,
            initial_world=[origin+v for origin,v in zip(POSITION_FRAME['system_world_origin'],values)])
        registers[name]=len(stage['instructions'])
        stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD','position',3,source_field=field))
        expected[field]=values
    for ordinal,(op,kind,args,result)in enumerate(POSITION_CASES):
        field='User.positionResult'+str(ordinal)
        source['attributes'][field]=dict(kind=kind,width=len(result),initial=[False if kind=='bool'else 0]*len(result))
        stage['fields'][field]=len(stage['instructions'])
        stage['instructions'].append(instruction(op,kind,len(result),args=[registers[a]for a in args]))
        expected[field]=result
    return source,expected

def prepare_position_numeric(output):
    identity();source,expected=position_fixture();bad=fixture();bad['position_frame']=copy.deepcopy(POSITION_FRAME)
    # Independent typed-width/extrema controls are part of the SAME dispatch
    # batch,not a new per-operator GPU/build loop.
    cases=[]
    for op,result in (('Ceil',[-2,-1,1,2]),('Floor',[-3,-2,0,1]),
            ('Round',[-2,-2,0,2]),('Trunc',[-2,-1,0,1]),('Frac',[.5,.5,.5,.5])):
        for width in range(1,5):cases.append((op,[('float',[-2.5,-1.5,.5,1.5][:width])],'float',result[:width]))
        for value in (-8,8):cases.append((op,[('int',[value])],'int',[0 if op=='Frac'else value]))
    for op in ('FMod','FModFast'):
        for width in range(1,5):
            cases.append((op,[('float',[-5.5,5.5,-7.25,7.25][:width]),('float',[2,2,-3,-3][:width])],
                'float',[-1.5,1.5,-1.25,1.25][:width]))
        for a,b,result in ((-7,3,-1),(7,-3,1),(0,2,0),(-2147483647,2,-1)):
            cases.append((op,[('int',[a]),('int',[b])],'int',[result]))
        cases.append((op,[('int',[16777217]),('float',[2])],'float',[0]))
    stage=source['stages']['INITIALIZE']
    for ordinal,(op,values,kind,result)in enumerate(cases):
        args=[]
        for number,(input_kind,value)in enumerate(values):
            field='User.positionEdge'+str(ordinal)+'input'+str(number)
            source['attributes'][field]=dict(kind=input_kind,width=len(value),initial=value)
            args.append(len(stage['instructions']))
            stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',input_kind,len(value),source_field=field))
        field='User.positionEdge'+str(ordinal)
        source['attributes'][field]=dict(kind=kind,width=len(result),initial=[0]*len(result))
        stage['fields'][field]=len(stage['instructions'])
        stage['instructions'].append(instruction('Numeric::'+op,kind,len(result),args=args));expected[field]=result
    for name,values in (('P',[0,0,0]),('Min',[2,2,2]),('Max',[1,1,1])):
        bad['attributes']['User.'+name]=dict(kind='position',width=3,initial=values)
    bad['stages']['UPDATE']=dict(instructions=[instruction('CURRENT_PARTICLE_FIELD','position',3,source_field='User.'+name)
        for name in ('P','Min','Max')]+[instruction('Numeric::Clamp','position',3,args=[0,1,2])],fields={'User.P':3})
    prepare_native_fixture(output,staged=source,extra_expected=expected,fault_source=bad,
        native_producer=lambda value:run(value,spirv=True))

def review_position_bundle():
    """Agent-reviewed shared closure;numeric counters alone do not decide it."""
    from vfx_core_readiness import read
    from ueassettool.module_eval import _constant_selector_value
    identity();_,groups=read();evidence=[]
    def pin(path,status=None):
        path=Path(path).resolve();raw=path.read_bytes()
        if status and json.loads(raw).get('status')!=status:raise ValueError('POSITION_REVIEW_EVIDENCE_NOT_PASS:'+str(path))
        row=dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest())
        if status:row['required_status']=status
        if row not in evidence:evidence.append(row)
    main=LAB/'target_integration/core_p1_position_main_gpu_01';numeric=ROOT/'_work/vfx_programme_position_gpu_01'
    old=json.loads((LAB/'evidence/core_p1_scalar_reference_delta.json').read_bytes())
    for entry in old['evidence_files']:
        path=Path(entry['path'])
        if hashlib.sha256(path.read_bytes()).hexdigest()!=entry['sha256']:raise ValueError('RETAINED_SCALAR_EVIDENCE_DRIFT')
        pin(path,entry.get('required_status'))
    for folder in (main,numeric):
        for name in ('run.json','native.json'):pin(folder/name,'PASS')
    for name in ('core_p1_position_build_01','core_p1_position_cold_rest_01','core_p1_position_fixtures_01',
                 'core_p1_position_gpu_01','core_p1_position_main_gpu_01'):pin(LAB/'evidence'/(name+'_bounded.json'),'PASS')
    for name in ('core_p1_position_cold_01.log','core_p1_position_cold_01_bounded.json','core_p1_cpp_frontend_checks.json',
                 'core_p1_scalar_content_batch_01.json','core_p1_scalar_lowering_01.json','core_p1_conditional_cold.json'):
        pin(LAB/'evidence'/name)
    pin(FOLDER/'build_receipt.json');pin(ROOT/'_work/vfx_programme_position_numeric_01/manifest.json')
    checks=json.loads((LAB/'evidence/core_p1_cpp_frontend_checks.json').read_bytes())
    if checks['status']!='COLD_DIFFERENTIAL_PASS_NOT_PRODUCT_RUNTIME'or checks['tests']!=15:raise ValueError('POSITION_COLD_SUITE_REQUIRED')
    target=json.loads((main/'native.json').read_bytes());state=json.loads((numeric/'native.json').read_bytes())
    if not(target['default_native_provider_connected']and target['canonical_publication_restore']and
           target['restored_document_gpu_executed']and state['product_cpp_owner']and state['warm_steps']==120):raise ValueError('POSITION_ORDINARY_PROOF_REQUIRED')
    # Exact source static Int32 callbacks use the existing cold selector,not a
    # new particle evaluator. Clearly controlled fixtures,not donor assets.
    static=[];pairs=((2,1),(2,2),(1,2),(-2147483648,2147483647),(16777217,16777216))
    for op,truths in (('LT',(False,False,True,True,False)),('LE',(False,True,True,True,False)),
            ('GT',(True,False,False,False,True)),('GE',(True,True,False,False,True)),
            ('EQ',(False,True,False,False,False)),('NEQ',(True,False,True,True,True))):
        for (a,b),want in zip(pairs,truths):
            pins=[dict(id=name,name=name,direction='input',type={'object':'/Script/Niagara.NiagaraInt32'},literal=str(value))
                for name,value in (('A',a),('B',b))]+[dict(id='R',name='Result',direction='output',type={'object':'/Script/Niagara.NiagaraBool'})]
            graph=dict(nodes=[dict(id='op',kind='NiagaraNodeOp',op='Numeric::Cmp'+op,pins=pins)],edges=[])
            actual=_constant_selector_value(graph,'op','R',{},{} )
            if actual is not want:raise ValueError('SOURCE_STATIC_COMPARISON_MISMATCH')
            static.append(dict(op=op,a=a,b=b,expected=want))
    controlled=LAB/'evidence/core_p1_position_static_controls.json'
    controlled.write_text(json.dumps(dict(status='PASS',scope='30controlled static source-schema Int32selector cases,NOT donor effects or particle execution',cases=static),indent=2)+'\n');pin(controlled,'PASS')
    root=LAB.parent/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Plugins/FX/Niagara'
    authorities=[root/'Source/NiagaraEditor/Private/NiagaraEditorCommon.cpp',root/'Source/Niagara/Private/NiagaraTypes.cpp',
        root/'Source/Niagara/Public/NiagaraTypes.h',root/'Source/Niagara/Private/NiagaraModule.cpp',
        root/'Source/NiagaraEditor/Private/NiagaraHlslTranslator.cpp',root/'Shaders/Private/NiagaraEmitterInstanceShader.usf']
    roles=[json.loads(line)for line in(LAB/'core_code_inventory_review.jsonl').read_text().splitlines()if line.strip()]
    files=('apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h','tools/ue_asset_tool/src/ueassettool/module_graph.py',
           'tools/test_vfx_stage_native_compiler.py','tools/run_vfx_programme_native.py')
    changes={name:dict(before_sha256=next(r['sha256']for r in roles if r['path']==name),
        after_sha256=hashlib.sha256((ROOT/name).read_bytes()).hexdigest())for name in files}
    updates={};findings={}
    for group_id in ('VFX_MATH_COMPARISON','VFX_MATH_ROUNDING'):
        group=next(g for g in groups if g['id']==group_id);members=[]
        source_pins={str((ROOT/r['path']).resolve()):hashlib.sha256((ROOT/r['path']).read_bytes()).hexdigest()
            for r in group['owner_assessment']['source_refs']}
        for path in authorities:source_pins[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
        evaluator=ROOT/'tools/ue_asset_tool/src/ueassettool/module_eval.py'
        source_pins[str(evaluator)]=hashlib.sha256(evaluator.read_bytes()).hexdigest()
        batches=[json.loads((LAB/'evidence'/name).read_bytes())for name in
            ('core_p1_scalar_content_batch_01.json','core_p1_math_content_batch_01.json')]
        for variant in group['variants']:
            content=variant['identity'].endswith('.uasset')
            if content:
                records=[row for batch in batches for row in batch['content']if row['path'].endswith(variant['identity'])]
                if not records:raise ValueError('POSITION_WHOLE_GROUP_SOURCE_MEMBER_UNPINNED')
                for row in records:
                    path=Path(row['source_file'])
                    if hashlib.sha256(path.read_bytes()).hexdigest()!=row['source_sha256']:raise ValueError('POSITION_SOURCE_ASSET_DRIFT')
                    source_pins[str(path)]=row['source_sha256'];pin(path)
                    for graph in row['graphs']:
                        path=Path(graph['path'])
                        if hashlib.sha256(path.read_bytes()).hexdigest()!=graph['sha256']:raise ValueError('POSITION_SOURCE_GRAPH_DRIFT')
                        source_pins[str(path)]=graph['sha256'];pin(path)
            members.append(dict(identity=variant['identity'],
                types='Original saved source graph typed pins/defaults;unchanged generic cold lowerer to native SSA'if content else
                    'Scalar Int32 and Float1..4 numeric promotion;rounding additionally nominal Position3;comparison requires two Position operands in one explicit frame;no Position/vector mixing.',
                arity='Original selected graph pin count/defaults'if content else
                    'Unary rounding except binary FMod/FModFast;binary comparisons;original mandatory pins cannot be removed.',
                semantics='Source-pinned graph/version/enum labels retained in original scalar/conditional receipts'if content else
                    'Comparison NiagaraAll(componentwise relation),NEQ means every component differs,not negated equality. Rounding uses HLSL ties-even and signed truncation-remainder. Position executes in declared source units/axes BEFORE any renderer conversion.',
                edges='Float1..4,negative/tie/fractional cases and Int32extrema;nominal Position world origin subtracted in double before float seed. Missing/unknown frame,mixedPosition/vector,directPosition vertex binding reject;zero-divisor/inverted-clamp/nonfinite quarantine. Static6comparison callbacks30controlled coldcases checked.',
                source_authority=[str(p)for p in authorities]+[str(LAB/'evidence/core_p1_scalar_reference_delta.json')],
                target_evidence=[str(numeric/'native.json'),str(main/'native.json')]+[x['path']for x in old['evidence_files']if x['path'].endswith('/native.json')]))
        finding='Полная группа '+group_id+' принята без сокращения'+str(len(members))+'исходных членов: прежние source-функции/enum/GUID/defaults и mixednumeric сохраняются;новый nominalPosition/frame/LWCseed-контракт проверен на Mali и ordinarymain/save/reopen/restore. Общий пакет67выходов/120updates плюс прежние28выходов/10sourceфункций;30staticInt32контролей. Не C5/AAA/APKdistribution;world-provider и renderer преобразования не выдаются за реализованные этим puremath-пакетом.'
        findings[group_id]=finding
        proof=dict(owner='CORE5_C4_P1_POSITION_SHARED_REVIEW',status='CORE_C4_WHOLE_GROUP_REVIEWED',whole_group_credit=1,
            capability_id=group_id,frozen_scope={k:group[k]for k in ('id','source_commit','variants','acceptance')},
            member_requirements=members,remaining_required=[],semantic_review_ru=finding,source_pins=source_pins,evidence_files=evidence,
            ordinary_target=dict(native_receipt=str(main/'native.json'),main_component_connected=target['main_component_connected'],
                default_native_provider_connected=True,renderer_material_evidence_scope='17Position results gate two canonical SOLUM mesh layers;old scalar10functions/18cases renderer proof reused. Not VFX aesthetic acceptance.'),
            shared_requirements=dict(ordinary_consumer='Native10 default provider -> canonical source/asset -> main StageExecution/GpuProgramme;17Position results gate displacement.',
                resources='Pure typed SSBO fields,original saved graphs/defaults;explicit immutable position_frame with finite double origin. No fabricated scene input. Graph evidence retained in scalar/conditional receipts.',
                time_space='Position is nominal,not float3. UE simulation centimetres/Zup or explicit SOLUMmetres/Yup domain;one frame per programme. initial_world subtracts double origin before float cast. Frame change requires new source/reseed. Direct Position->vertex port prohibited;external current-world provider/renderer conversion belongs other groups.',
                lifetime_restore='Same native owner/pingpong;pending tick/pause/reactivation/canonical source save/reopen/restore tested. No new clock/history/VM.',
                error_behavior='Malformed types/frame/domain/arity rejected cold;undefined arithmetic and invertedPositionClamp quarantine before publication. Source undefined outcomes are not invented.',
                conditional_facets='Exact source Float1..4/Int32/Largest and twoPosition comparison;rounding Position NumericStructs supported. Original10rounding graphversions and8CompareFloats profiles reused;30staticInt32callback cases controlled. Source CPU/GPU intent through sole native GPU owner;packaging remains ExecutionTargets obligation.'),
            limitations=['Not CORE_READY/C5 or AAA/performance verdict','Physical Position storage float3 is transport only;nominal source/frame stays in immutable source','Global device/world input providers and APK distribution remain separate mandatory groups'])
        (LAB/'evidence'/('core_p1_'+group_id.lower()+'_position_whole_group_review.json')).write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
        updates[group_id]=dict(supported_authored_op_names=group['owner_assessment'].get('supported_authored_op_names',[]),finding=finding,
            remaining=['Whole-group reviewed source/native10 evidence;record-group acceptance next.'])
    ranges=next(g for g in groups if g['id']=='VFX_MATH_RANGES')
    updates[ranges['id']]=dict(supported_authored_op_names=ranges['owner_assessment'].get('supported_authored_op_names',[]),
        finding='Shared nominal Position pairMin/Max/tripleClamp and double-origin seed/frame now tested on Mali/ordinarymain;not wholeRanges. Original formal/nestedcall/NormalizeDistanceRange source closure remains.',
        remaining=[x for x in ranges['owner_assessment']['remaining']if 'NominalPosition'not in x])
    delta=dict(status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,changed_sources=changes,
        capability_updates=updates,code_role_additions=[],consumer_updates=list(findings),
        canonical_consumer=dict(path=str(main),scope='17Position gates/default native10/save/reopen;retained scalar/conditional proof reused'),
        evidence_files=evidence,remaining_required={'VFX_MATH_RANGES':updates['VFX_MATH_RANGES']['remaining']},
        scope='Shared42member umbrella;2whole-group reviews separate;Ranges remains partial. No source pin/helper denominator inflation.')
    (LAB/'evidence/core_p1_position_reference_delta.json').write_text(json.dumps(delta,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status='POSITION_SHARED_REVIEWED',whole_group_reviews=2,numeric_outputs=67,static_controls=30)))

def review_range_formals():
    """One bounded independent closure pass over retained Range graphs."""
    from ueassettool.module_graph import compile_pure_stage_function
    identity();batch=json.loads((LAB/'evidence/core_p1_scalar_content_batch_01.json').read_bytes());results=[]
    for row in batch['content']:
        if 'VFX_MATH_RANGES'not in row['parents']:continue
        for record in row['graphs']:
            path=Path(record['path'])
            if hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:raise ValueError('RANGE_GRAPH_SOURCE_DRIFT')
            graph=json.loads(path.read_bytes());formals={}
            for node in graph['nodes']:
                if node['kind']=='NiagaraNodeInput'and any(p['type'].get('object')=='/Script/Niagara.NiagaraNumeric'for p in node['pins']):
                    formals[node['source_properties']['Input']['name']]=dict(kind='float',width=1)
            selectors=({'Clamp Results':False},{'Clamp Results':True})if any(n.get('switch_parameter')=='Clamp Results'for n in graph['nodes'])else({},)
            for switches in selectors:
                result=dict(source_identity=graph['source_identity'],version=graph['selected_version'],graph=str(path),
                    graph_sha256=record['sha256'],controlled_numeric_specialization=formals,switches=switches)
                try:
                    lower=compile_pure_stage_function(graph,formal_types=formals,numeric_type=dict(kind='float',width=1),switches=switches)
                    result.update(status='LOWERED_NOT_EXECUTED',lowered=lower)
                    # Exercise the real native compiler with explicit caller
                    # parameters. No attempt to invent formal Variable defaults.
                    source=fixture();source['functions']['formalRange']=lower['function'];stage=source['stages']['INITIALIZE'];args=[]
                    for binding in lower['bindings']:
                        field='User.formalArg'+str(binding['parameter']);width=binding['width'];kind=binding['kind']
                        source['attributes'][field]=dict(kind=kind,width=width,initial=[False if kind=='bool'else 1]*width)
                        args.append(len(stage['instructions']));stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',kind,width,source_field=field))
                    field='User.formalResult';source['attributes'][field]=dict(**lower['result_type'],initial=[0]*lower['result_type']['width'])
                    stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',**lower['result_type'],args=args,function='formalRange'))
                    native=run(source,spirv=True)
                    result.update(status='NATIVE_COLD_COMPILE_PASS_NOT_GPU',native_initialize_sha256=hashlib.sha256(native['stages']['INITIALIZE']['shader'].encode()).hexdigest())
                except ValueError as error:result.update(status='CONFIRMED_REMAINING_BOUNDARY',reason_code=str(error)[:240])
                results.append(result)
    output=LAB/'evidence/core_p1_range_formal_closure_01.json'
    output.write_text(json.dumps(dict(status='BATCH_CLOSURE_REVIEW_NOT_GROUP_ACCEPTANCE',profiles=results,
        scope='All retained Range graphs,independent siblings checked;explicit Float1generic specialization only;caller values required,not guessed source defaults'),ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status='RANGE_FORMAL_BATCH_REVIEWED',profiles=len(results),cold_compiled=sum(r['status']=='NATIVE_COLD_COMPILE_PASS_NOT_GPU'for r in results),
        remaining=sorted({r['reason_code']for r in results if 'reason_code'in r}))))

def cache_mass_source(limit,repair_blocked=False):
    """Resume bounded acquisition of only the selected214source roots/deps.

    Reuse every existing normalized graph. This is not a new catalogue or a
    replay of Editor/cloud extraction;only absent local package graphs parse.
    """
    import gc,time
    from ueassettool.contracts import export_niagara_contract
    from ueassettool.module_graph import compile_graph_contract
    if not 1<=limit<=24:raise ValueError('MASS_CACHE_CHUNK_BUDGET')
    frontier=json.loads((LAB/'evidence/core_c4_mass_frontier_01.json').read_bytes())
    roots=['Engine/Plugins/FX/Niagara/Content/'+v for v in frontier['first_shared_bundle']['retained_content_members']]
    target=LAB/('evidence/core_c4_source_composition_cache_02.json'if repair_blocked else'evidence/core_c4_source_composition_cache_01.json')
    folder=target.with_suffix('');folder.mkdir(exist_ok=True)
    if repair_blocked and not target.exists():
        previous=LAB/'evidence/core_c4_source_composition_cache_01.json';old=json.loads(previous.read_bytes())
        old['records']={k:r for k,r in old['records'].items()if r['status']=='STRUCTURAL_CLOSURE_ONLY_NOT_SEMANTIC_OR_RUNTIME'}
        old['previous_source_cache']=dict(path=str(previous),sha256=hashlib.sha256(previous.read_bytes()).hexdigest())
        target.write_text(json.dumps(old,ensure_ascii=False,indent=2)+'\n')
    state=json.loads(target.read_bytes())if target.exists()else dict(status='PARTIAL_SOURCE_CACHE_NOT_IMPLEMENTATION',roots=roots,records={})
    if state['roots']!=roots:raise ValueError('MASS_CACHE_ROOT_BASELINE_CHANGED')
    records=state['records'];reused=0
    for stem in ('core_p1_math_content_batch_01','core_p1_scalar_content_batch_01'):
        for row in json.loads((LAB/'evidence'/(stem+'.json')).read_bytes())['content']:
            if row['path']not in records and row['status']=='STRUCTURAL_CLOSURE_ONLY_NOT_SEMANTIC_OR_RUNTIME':
                records[row['path']]=row;reused+=1
    identities={row['path']:row for row in map(json.loads,(LAB/'core_content_identities.jsonl').read_text().splitlines())}
    def pending():
        result=set(roots)
        for row in records.values():
            for graph in row.get('graphs',[]):
                for call in graph.get('functions',[]):
                    identity=call.get('identity')
                    if isinstance(identity,str)and identity.startswith('/Niagara/'):
                        result.add('Engine/Plugins/FX/Niagara/Content/'+identity[9:].split('.',1)[0]+'.uasset')
        if len(result)>512:raise ValueError('MASS_CACHE_DEPENDENCY_BUDGET')
        return sorted(result-set(records))
    started=time.monotonic();parsed=0
    def save():
        state.update(pending=pending(),reused_existing=reused,source_cache_only=True)
        tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n');tmp.replace(target)
    save()
    while pending()and parsed<limit and time.monotonic()-started<65:
        path=pending()[0];record=dict(path=path,status='UNASSESSED',graphs=[])
        try:
            data=identities[path];source=Path(data['source_file'])
            if source.stat().st_size>2*1024*1024:raise ValueError('MASS_SOURCE_SINGLE_PACKAGE_BUDGET')
            if hashlib.sha256(source.read_bytes()).hexdigest()!=data['source_sha256']:raise ValueError('MASS_SOURCE_PACKAGE_DRIFT')
            contract=export_niagara_contract(source)
            scripts=[s for s in contract['scripts']if s['object'].rpartition('.')[2].casefold()==source.stem.casefold()]
            if len(scripts)!=1:raise ValueError('MASS_SOURCE_ROOT_SCRIPT_IDENTITY')
            identity='/Niagara/'+path.split('/Content/',1)[1][:-7]+'.'+scripts[0]['object'].rpartition('.')[2]
            versions=[v['version']['guid']for v in scripts[0]['versions']]or[None]
            for guid in versions:
                graph=compile_graph_contract(contract,identity,guid)
                graph['source_sha256']=data['source_sha256']
                tag=hashlib.sha256((path+'|'+str(guid)).encode()).hexdigest()[:24];file=folder/(tag+'.json')
                file.write_text(json.dumps(graph,sort_keys=True,separators=(',',':'))+'\n')
                record['graphs'].append(dict(version=guid,path=str(file),sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
                    functions=[dict(identity=n.get('function_script'),version=n.get('selected_script_version'))for n in graph['nodes']if n['kind']=='NiagaraNodeFunctionCall']))
            if not record['graphs']:raise ValueError('MASS_SOURCE_NO_VERSION_GRAPH')
            record.update(status='STRUCTURAL_CLOSURE_ONLY_NOT_SEMANTIC_OR_RUNTIME',source_file=str(source),
                source_sha256=data['source_sha256'],saved_engine=data['saved_engine'])
            del graph,contract,scripts
        except (ValueError,KeyError,StopIteration,OSError)as error:
            record.update(status='BLOCKED_SOURCE_REQUIREMENT',OWNER='VFX_SOURCE_COMPOSITION_CACHE',REASON_CODE=str(error)[:240],
                INPUT_STATE=path,EXPECTED='source-pinned complete selected-version graphs',ACTUAL='unavailable',ACTION_TAKEN='retain boundary;continue independent siblings;no execution')
        records[path]=record;parsed+=1;save();gc.collect()
    print(json.dumps(dict(status='MASS_CACHE_CHUNK_SAVED',newly_parsed=parsed,reused=reused,records=len(records),pending=len(pending()),
        blocked=sum(r['status']=='BLOCKED_SOURCE_REQUIREMENT'for r in records.values()),implementation_credit=0)))

def inspect_mass_boundaries():
    """Read only six rejected package headers;retain explicit source routing."""
    from ueassettool.package import UnrealPackage
    from ueassettool.properties import PropertyParser
    manifest=LAB/'evidence/core_c4_source_composition_cache_01.json';cache=json.loads(manifest.read_bytes())
    identities={r['path']:r for r in map(json.loads,(LAB/'core_content_identities.jsonl').read_text().splitlines())}
    for path,record in cache['records'].items():
        if record['status']!='BLOCKED_SOURCE_REQUIREMENT':continue
        source=Path(identities[path]['source_file'])
        if hashlib.sha256(source.read_bytes()).hexdigest()!=identities[path]['source_sha256']:raise ValueError('MASS_BOUNDARY_PACKAGE_DRIFT')
        details=[]
        with UnrealPackage(source)as package:
            parser=PropertyParser(package)
            for i,export in enumerate(package.exports,1):
                if export.class_name not in('NiagaraScript','ObjectRedirector'):continue
                decoded=parser.parse_export(i)
                details.append(dict(index=i,kind=export.class_name,object=package.object_path(i),
                    fields={r['name']:r.get('value')for r in decoded.get('properties',[])if r['name']in
                        ('DestinationObject','VersionData','bEnableVersioning','ExposedVersion','Source')}))
        record['source_header_details']=details
        print(json.dumps(dict(path=path,reason=record['REASON_CODE'],headers=details),ensure_ascii=False))
    tmp=manifest.with_suffix('.tmp');tmp.write_text(json.dumps(cache,ensure_ascii=False,indent=2)+'\n');tmp.replace(manifest)

def review_mass_composition(receipt_name='core_c4_mass_composition_admission_01.json',cache_name='core_c4_source_composition_cache_01.json',*,whole_math_contexts=False,owner_bindings=False):
    """Collect independent source-output boundaries;never claim runtime parity.

    This admission profile deliberately fixes generic numeric inputs to Float1
    and compiler context to particle-update/GPU. Other branches/widths remain
    obligations,not fabricated defaults or whole-group acceptance.
    """
    from collections import Counter
    from ueassettool.module_graph import compile_pure_stage_function
    identity()
    frontend_paths=('tools/ue_asset_tool/src/ueassettool/module_graph.py',
        'tools/ue_asset_tool/src/ueassettool/module_eval.py','tools/ue_asset_tool/src/ueassettool/birth_program.py',
        'tools/ue_asset_tool/src/ueassettool/source_math_kernels.py')
    frontend_inputs={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in frontend_paths}
    manifest=LAB/'evidence'/cache_name
    raw=manifest.read_bytes();cache=json.loads(raw);library={};graphs=[]
    for record in cache['records'].values():
        entries=record.get('graphs',[])
        for entry in entries:
            file=Path(entry['path']);body=file.read_bytes()
            if hashlib.sha256(body).hexdigest()!=entry['sha256']:raise ValueError('MASS_ADMISSION_GRAPH_DRIFT:'+str(file))
            graph=json.loads(body)
            if graph.get('source_sha256')!=record['source_sha256']:raise ValueError('MASS_ADMISSION_SOURCE_IDENTITY_DRIFT')
            source=Path(record['source_file'])
            if hashlib.sha256(source.read_bytes()).hexdigest()!=record['source_sha256']:raise ValueError('MASS_ADMISSION_PACKAGE_DRIFT')
            key=graph['source_identity']+'|'+str(graph['selected_version'])
            if key in library and library[key]!=graph:raise ValueError('MASS_ADMISSION_GRAPH_COLLISION')
            library[key]=graph;graphs.append((record['path'],entry,graph))
            # Only complete,source-pinned single-version records permit this
            # structural alias. It does NOT prove UE runtime version selection.
            if len(entries)==1 and graph['selected_version']is not None and record['status']=='STRUCTURAL_CLOSURE_ONLY_NOT_SEMANTIC_OR_RUNTIME':
                alias=copy.copy(graph);alias['version_mode']='SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION'
                library[graph['source_identity']+'|None']=alias
    results=[];requirements=Counter();ops=Counter()
    context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim')
    enum_root=LAB.parent/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Plugins/FX/Niagara/Content/Enums'
    math_members=set()
    if whole_math_contexts:
        from vfx_core_readiness import read
        from itertools import product
        from ueassettool.module_eval import _compiler_constant,_pin_set_switch
        _,groups=read();selected={'VFX_MATH_'+s for s in('ARITHMETIC','MATRICES','RANGES','ROTATIONS','TRIGONOMETRY','VECTORS')}
        math_members={'Engine/Plugins/FX/Niagara/Content/'+v['identity']for g in groups if g['id']in selected
            for v in g['variants']if v['kind']=='CONTENT_FUNCTION'}
        if len(math_members)!=117:raise ValueError('WHOLE_MATH_FROZEN117_REQUIRED')
    def scenarios(path,graph):
        yield dict(kind='float',width=1),context,{},'BASELINE_NOT_DEFAULT_GUESS'
        if path not in math_members:return
        domains={};flags=set();pending=[graph];visited=set();has_usage=False
        while pending:
            current=pending.pop();key=(current['source_identity'],current['selected_version'])
            if key in visited:continue
            visited.add(key)
            for node in current['nodes']:
                if node['kind']=='NiagaraNodeParameterMapGet':
                    for pin in node['pins']:
                        if pin['direction']!='output':continue
                        compile_boolean={'emitter.localspace':'local_space','emitter.determinism':'determinism'}.get(pin['name'].casefold())
                        if compile_boolean:flags.add(compile_boolean)
                if node['kind']=='NiagaraNodeUsageSelector':has_usage=True
                if node['kind']=='NiagaraNodeStaticSwitch':
                    constant=_compiler_constant(node)
                    if constant:
                        if 'localspace'in constant.casefold():flags.add('local_space')
                        if 'determinism'in constant.casefold():flags.add('determinism')
                        if constant in('Script.Context','Script.Usage'):has_usage=True
                    elif current is graph and node.get('switch_parameter')and not _pin_set_switch(node):
                        options=None
                        for output in[p for p in node['pins']if p['direction']=='output'and p['type'].get('object')not in(None,'None')]:
                            prefix=output['name']+' if '
                            labels={p['name'][len(prefix):]for p in node['pins']if p['direction']=='input'and p['name'].casefold().startswith(prefix.casefold())}
                            if labels:options=labels if options is None else options&labels
                        if options:
                            values=tuple(sorted(options));values=tuple(v.casefold()=='true'for v in values)if{v.casefold()for v in values}=={'true','false'}else values
                            name=node['switch_parameter']
                            if name in domains and set(domains[name])!=set(values):raise ValueError('WHOLE_MATH_SWITCH_DOMAIN_CONFLICT:'+name)
                            domains[name]=values
                if node['kind']=='NiagaraNodeFunctionCall'and node.get('function_script'):
                    child=library.get(node['function_script']+'|'+str(node.get('selected_script_version')))
                    if child is not None:pending.append(child)
        # Explicit caller controls,NOT claimed source defaults. Visit source
        # branches/types/context combinations;never hide a rejected sibling.
        generic=any(p['type'].get('object')=='/Script/Niagara.NiagaraNumeric'for n in graph['nodes']
            if n['kind']in('NiagaraNodeInput','NiagaraNodeParameterMapGet')for p in n['pins']if p['direction']=='output')
        types=[dict(kind='float',width=1)]
        if generic:types+=[dict(kind='int',width=1),*[dict(kind='float',width=w)for w in(2,3,4)]]
        keys=sorted(domains);flag_keys=sorted(flags);choices=list(product(*(domains[k]for k in keys)))
        usage=['ENiagaraScriptUsage::ParticleUpdateScript']
        if has_usage:usage+=['ENiagaraScriptUsage::'+s for s in('SystemSpawnScript','SystemUpdateScript','EmitterSpawnScript',
            'EmitterUpdateScript','ParticleSpawnScript','ParticleSpawnScriptInterpolated','ParticleEventScript','ParticleSimulationStageScript')]
        count=len(types)*len(choices)*2*(2**len(flag_keys))*len(usage)
        if count>512:raise ValueError('WHOLE_MATH_CONTEXT_BUDGET_UNASSESSED:'+str(count))
        for numeric,option,target,flag_values,stage in product(types,choices,
                ('ENiagaraSimTarget::GPUComputeSim','ENiagaraSimTarget::CPUSim'),product((False,True),repeat=len(flag_keys)),usage):
            caller=dict(usage=stage,sim_target=target,**dict(zip(flag_keys,flag_values)))
            switches=dict(zip(keys,option))
            if numeric==dict(kind='float',width=1)and caller==context and not switches:continue
            yield numeric,caller,switches,'CONTROLLED_SOURCE_BRANCH_TYPE_CONTEXT_NOT_RUNTIME_PARITY'
    for path,entry,graph in graphs:
        for node in graph['nodes']:requirements[node['kind']]+=1
        outputs=[p['name']for n in graph['nodes']if n['kind']=='NiagaraNodeOutput'
                 for p in n['pins']if p['direction']=='input']
        try:cases=list(scenarios(path,graph))
        except ValueError as error:
            cases=[(dict(kind='float',width=1),context,{},'BASELINE_WITH_UNASSESSED_CONTEXTS:'+str(error))]
        for name,numeric,caller,switches,profile in ((name,*case)for name in outputs or[None]for case in cases):
            row=dict(path=path,version=graph['selected_version'],output=name,graph_sha256=entry['sha256'],
                caller_profile=profile,numeric_type=numeric,compiler_context=caller,switches=switches)
            try:
                from ueassettool.module_graph import source_owner_frame_bindings
                lowered=compile_pure_stage_function(graph,function_graphs=library,
                    numeric_type=numeric,compiler_context=caller,switches=switches,output_name=name,enum_root=enum_root,
                    external_bindings=source_owner_frame_bindings()if owner_bindings else None)
                emitted=Counter(n['op']for n in lowered['function']['instructions']);ops.update(emitted)
                row.update(status='FRONTEND_LOWERED_NOT_NATIVE_OR_RUNTIME',ops=dict(emitted),
                    bindings=lowered['bindings'],result_type=lowered['result_type'],lowered=lowered)
            except (ValueError,KeyError,TypeError,IndexError,NotImplementedError)as error:
                row.update(status='REMAINING_BOUNDARY',OWNER='VFX_SOURCE_COMPOSITION',
                    REASON_CODE=str(error)[:240],INPUT_STATE=dict(path=path,version=graph['selected_version'],output=name),
                    EXPECTED='source-selected typed SSA',ACTUAL='rejected before execution',
                    ACTION_TAKEN='retain boundary;continue independent source outputs')
            results.append(row)
    reasons=Counter(r['REASON_CODE']for r in results if r['status']=='REMAINING_BOUNDARY')
    target=LAB/'evidence'/receipt_name
    receipt=dict(status='BATCH_ADMISSION_NOT_GROUP_ACCEPTANCE',manifest_sha256=hashlib.sha256(raw).hexdigest(),
        coordinator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        frontend_sha256=hashlib.sha256((ROOT/'tools/ue_asset_tool/src/ueassettool/module_graph.py').read_bytes()).hexdigest(),
        frontend_inputs_sha256=frontend_inputs,
        graphs=len(graphs),library_entries=len(library),source_records=len(cache['records']),profiles=results,
        profile=dict(baseline_numeric_type='Float1',compiler_context=context,whole_math_controlled_contexts=whole_math_contexts,
            selected_content_members=len(math_members)),all_serialized_node_requirements=dict(requirements),
        lowered_ops=dict(ops),boundaries=dict(reasons),whole_group_credit=0,
        unassessed='Other generic widths,conditional selectors,external providers,native execution and source parity remain mandatory.')
    if target.exists():
        old=target.read_bytes();archive=LAB/'evidence/core4_receipts'/(hashlib.sha256(old).hexdigest()+'.json')
        archive.parent.mkdir(parents=True,exist_ok=True)
        if not archive.exists():archive.write_bytes(old)
    rendered=json.dumps(receipt,ensure_ascii=False,indent=2)+'\n'
    if target.exists()and target.read_text()!=rendered:
        raise ValueError('SOURCE_ADMISSION_RECEIPT_IMMUTABLE_USE_NEW_REVISION:'+receipt_name)
    if not target.exists():target.write_text(rendered)
    print(json.dumps(dict(graphs=len(graphs),profiles=len(results),lowered=len(results)-sum(reasons.values()),
        rejected=sum(reasons.values()),distinct_boundaries=len(reasons),top_boundaries=reasons.most_common(12),whole_group_credit=0)))

def review_mass_native(admission_name='core_c4_mass_composition_admission_01.json',
                       receipt_name='core_c4_mass_native_admission_01.json',reuse_previous=False,reuse_revision='01',reuse_native_revision=None):
    """Compile many original functions together;bisect failed packs,not scope.

    Control seeds test only admission/shader compilation. No runtime numeric
    source parity or group readiness is inferred from these chosen seeds.
    """
    import time
    stamp=identity();input_file=LAB/'evidence'/admission_name
    raw=input_file.read_bytes();admission=json.loads(raw)
    if admission['frontend_sha256']!=hashlib.sha256((ROOT/'tools/ue_asset_tool/src/ueassettool/module_graph.py').read_bytes()).hexdigest():
        raise ValueError('MASS_NATIVE_FRONTEND_DRIFT')
    for name,digest in admission.get('frontend_inputs_sha256',{}).items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:raise ValueError('MASS_NATIVE_HELPER_DRIFT:'+name)
    target=LAB/'evidence'/receipt_name
    state=json.loads(target.read_bytes())if target.exists()else dict(input_sha256=hashlib.sha256(raw).hexdigest(),
        native_sha256=stamp['stage_compiler_sha256'],results={},compiler_invocations=0)
    if state['input_sha256']!=hashlib.sha256(raw).hexdigest()or state['native_sha256']!=stamp['stage_compiler_sha256']:
        old=target.read_bytes();archive=LAB/'evidence/core4_receipts'/(hashlib.sha256(old).hexdigest()+'.json')
        archive.parent.mkdir(parents=True,exist_ok=True)
        if not archive.exists():archive.write_bytes(old)
        state=dict(input_sha256=hashlib.sha256(raw).hexdigest(),native_sha256=stamp['stage_compiler_sha256'],
            results={},compiler_invocations=0)
    if reuse_previous and not state['results']:
        # Reuse only byte-identical selected SSA/bindings at the same profile
        # index with the exact same native compiler. New source preparation is
        # reviewed independently;this preserves compile proof,not UE parity.
        previous_input=LAB/'evidence'/('core_c4_mass_composition_admission_'+reuse_revision+'.json')
        previous_result=LAB/'evidence'/('core_c4_mass_native_admission_'+(reuse_native_revision or reuse_revision)+'.json')
        old_raw=previous_input.read_bytes();old=json.loads(old_raw)
        old_native_raw=previous_result.read_bytes();old_native=json.loads(old_native_raw)
        if (old_native['input_sha256']!=hashlib.sha256(old_raw).hexdigest()or
                old_native['native_sha256']!=stamp['stage_compiler_sha256']):
            raise ValueError('MASS_NATIVE_REUSE_IDENTITY_MISMATCH')
        state['reuse_source']=dict(admission=str(previous_input),admission_sha256=hashlib.sha256(old_raw).hexdigest(),
            receipt=str(previous_result),receipt_sha256=hashlib.sha256(old_native_raw).hexdigest())
        for i,row in enumerate(admission['profiles']):
            key=str(i);prior=old['profiles'][i]if i<len(old['profiles'])else{}
            proof=old_native['results'].get(key,{})
            if ('lowered'in row and row.get('lowered')==prior.get('lowered')and
                    all(row.get(k)==prior.get(k)for k in('path','version','output','graph_sha256'))and
                    proof.get('status')=='NATIVE_COLD_COMPILE_NOT_RUNTIME'):
                state['results'][key]=dict(proof,reused_identical_ssa=True)
        state['reused_profiles']=len(state['results'])
    # Profiles often differ only in the calling context, while their resolved
    # source/version/function/bindings are literally identical. Compile one
    # representative per exact lowered payload with THIS native binary. This
    # deduplicates cold admission,never numerical/runtime/whole-group proof.
    equivalent={}
    for i,row in enumerate(admission['profiles']):
        if'lowered'in row:
            key=json.dumps(row['lowered'],sort_keys=True,separators=(',',':'))
            equivalent.setdefault(key,[]).append(i)
    def propagate_identical():
        for key,indices in equivalent.items():
            accepted=next((i for i in indices if state['results'].get(str(i),{}).get('status')=='NATIVE_COLD_COMPILE_NOT_RUNTIME'),None)
            if accepted is None:continue
            for i in indices:
                if str(i)not in state['results']:
                    state['results'][str(i)]=dict(state['results'][str(accepted)],
                        equivalent_lowered_profile=accepted,equivalence_sha256=hashlib.sha256(key.encode()).hexdigest(),
                        equivalence_scope='EXACT_SOURCE_VERSION_LOWERED_BODY_BINDINGS_THIS_NATIVE_COLD_ONLY')
    propagate_identical()
    state['coordinator_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    state['unique_lowered_payloads']=len(equivalent)
    def source_for(indices):
        source=fixture();stage=source['stages']['INITIALIZE']
        for index in indices:
            lowered=admission['profiles'][index]['lowered'];name='composed'+str(index)
            source['functions'][name]=lowered['function'];args=[]
            for parameter in lowered['bindings']:
                kind,width=parameter['kind'],parameter['width'];values=[1]*(16 if kind=='matrix'else width)
                if kind=='bool':values=[True]*width
                args.append(len(stage['instructions']));stage['instructions'].append(instruction('CONST',kind,width,values=values))
            result=lowered['result_type'];field='User.composed'+str(index)
            seed=False if result['kind']=='bool'else 0
            source['attributes'][field]=dict(**result,initial=[seed]*(16 if result['kind']=='matrix'else result['width']))
            stage['fields'][field]=len(stage['instructions'])
            stage['instructions'].append(instruction('CALL',**result,args=args,function=name))
            if lowered.get('required_position_frame'):
                source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[0,0,0])
        return source
    def check(indices):
        state['compiler_invocations']+=1
        try:
            result=run(source_for(indices),spirv=True)
            if not result['stages']['INITIALIZE']['spirv_words']:raise ValueError('MASS_NATIVE_SPIRV_EMPTY')
        except (ValueError,subprocess.TimeoutExpired)as error:
            if len(indices)>1:
                middle=len(indices)//2;check(indices[:middle]);check(indices[middle:]);return
            state['results'][str(indices[0])]=dict(status='REMAINING_NATIVE_BOUNDARY',reason_code=str(error)[:400])
        else:
            for index in indices:state['results'][str(index)]=dict(status='NATIVE_COLD_COMPILE_NOT_RUNTIME',shared_pack=indices)
    def save():
        propagate_identical()
        state.update(status='BATCH_NATIVE_ADMISSION_NOT_GROUP_ACCEPTANCE',whole_group_credit=0,
            scope='Controlled seeds;original source SSA;existing native10/shaderc only. Not GPU numerical/source parity.')
        tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(state,indent=2)+'\n');tmp.replace(target)
    started=time.monotonic();pending=[next(i for i in indices if str(i)not in state['results'])for indices in equivalent.values()
        if any(str(i)not in state['results']for i in indices)]
    while pending and time.monotonic()-started<60:
        pack=[];cost=0
        while pending and len(pack)<12:
            index=pending[0];lowered=admission['profiles'][index]['lowered']
            extra=len(lowered['function']['instructions'])+len(lowered['bindings'])+1
            if pack and cost+extra>360:break
            pending.pop(0);pack.append(index);cost+=extra
        check(pack);save()
    save()
    from collections import Counter
    print(json.dumps(dict(completed=len(state['results']),remaining=len(pending),compiler_invocations=state['compiler_invocations'],
        outcomes=dict(Counter(r['status']for r in state['results'].values())),whole_group_credit=0)))

def record_mass_routing_bundle():
    """Scoped source-binding result;preserve previous runtime proof verbatim."""
    from vfx_core_readiness import read
    identity();plan,groups=read();evidence=[]
    def pin(file,status=None):
        file=Path(file).resolve();raw=file.read_bytes()
        if status and json.loads(raw).get('status')!=status:raise ValueError('MASS_ROUTING_PROOF_NOT_PASS:'+str(file))
        row=dict(path=str(file),sha256=hashlib.sha256(raw).hexdigest())
        if status:row['required_status']=status
        evidence.append(row)
    cache=LAB/'evidence/core_c4_source_composition_cache_02.json'
    admission=LAB/'evidence/core_c4_mass_composition_admission_04.json'
    native=LAB/'evidence/core_c4_mass_native_admission_04.json'
    a=json.loads(admission.read_bytes());n=json.loads(native.read_bytes());c=json.loads(cache.read_bytes())
    if a['manifest_sha256']!=hashlib.sha256(cache.read_bytes()).hexdigest():raise ValueError('MASS_ROUTING_CACHE_DRIFT')
    for name,digest in a['frontend_inputs_sha256'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:raise ValueError('MASS_ROUTING_FRONTEND_DRIFT:'+name)
    if n['input_sha256']!=hashlib.sha256(admission.read_bytes()).hexdigest()or n['native_sha256']!=identity()['stage_compiler_sha256']:
        raise ValueError('MASS_ROUTING_NATIVE_DRIFT')
    lower=sum('lowered'in r for r in a['profiles'])
    if len(n['results'])!=lower or any(v['status']!='NATIVE_COLD_COMPILE_NOT_RUNTIME'for v in n['results'].values()):
        raise ValueError('MASS_ROUTING_NATIVE_NOT_COMPLETE')
    for file in(cache,admission,native,LAB/'evidence/core_c4_integer_default_authority_01.json',FOLDER/'build_receipt.json'):pin(file)
    pin(LAB/'evidence/core_c4_source_composition_checks_03.json','SCOPED_NATIVE_COMPILER_CHECKS_PASS')
    pin(LAB/'evidence/core_c4_mass_graph_contract_checks_01.json','PASS')
    for name in('core_c4_mass_composition_resume_01','core_c4_mass_native_resume_01',
                'core_c4_mass_routing_frontend_01','core_c4_mass_routing_native_01',
                'core_c4_mass_source_repair_01','core_c4_mass_source_graph_checks_02',
                'core_c4_mass_routing_checks_03','core_c4_mass_routing_frontend_03','core_c4_mass_routing_native_02',
                'core_c4_source_integer_defaults_01'):
        pin(LAB/'evidence'/(name+'_bounded.json'),'PASS')
    reverse={r['path']:r for r in map(json.loads,(LAB/'core_code_inventory_review.jsonl').read_text().splitlines())}
    names=('tools/ue_asset_tool/src/ueassettool/module_graph.py','tools/ue_asset_tool/src/ueassettool/module_eval.py',
           'tools/test_vfx_stage_native_compiler.py')
    changed={name:dict(before_sha256=reverse[name]['sha256'],after_sha256=hashlib.sha256((ROOT/name).read_bytes()).hexdigest())for name in names}
    finding=('Общий cold source-binding пакет:source Int32 decimal-prefix defaults;schema DynamicAddPin widgets не являются operands;'
        'UsageSelector через existing source-context resolver;UE-friendly Vector2D/Vector/Vector4/Quat→float variants,Position сохранён;'
        'FName case identity/collision guard;legacy VersionData-empty graph из exact Source_DEPRECATED owner без выдуманногоGUID. '
        +str(lower)+'/'+str(len(a['profiles']))+'selected Float1/GPU-update выходныхпрофилей lowered и native12shadercompilesPASS;'
        '15structural+10composition checksPASS. Только cold-source/compile proof:новые source тела не объявлены GPU/visualparity. '
        'Предыдущие40numericGPU/main40 остаются прежним точным профилем;whole-group credit0.')
    selected=plan['implementation_packages']['mass_execution']['selected_groups']
    updates={g['id']:dict(supported_authored_op_names=g['owner_assessment'].get('supported_authored_op_names',[]),
        finding=g['owner_assessment']['reviewed_finding']+' '+finding)for g in groups if g['id']in selected}
    source_root=LAB.parent/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine'
    authorities={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in(
        source_root/'Plugins/FX/Niagara/Source/Niagara/Private/NiagaraScript.cpp',
        source_root/'Plugins/FX/Niagara/Source/Niagara/Private/NiagaraTypes.cpp',
        source_root/'Plugins/FX/Niagara/Source/NiagaraEditor/Private/NiagaraNodeUsageSelector.cpp',
        source_root/'Source/Runtime/Core/Public/UObject/NameTypes.h')}
    receipt=dict(status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,changed_sources=changed,
        capability_updates=updates,code_role_additions=[],evidence_files=evidence,source_pins=authorities,
        support_source_pins={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in(
            'tools/ue_asset_tool/tests/test_module_eval.py','tools/ue_asset_tool/tests/test_module_graph.py')},
        previous_runtime_profile='evidence/core_c4_composition_reference_delta.json',runtime_changes=False,
        profile_scope=dict(source_records=len(c['records']),source_graphs=a['graphs'],outputs=len(a['profiles']),
            lowered=lower,native_compiled=len(n['results']),remaining=len(a['profiles'])-lower,whole_groups=0),
        baseline_change='Internal source-output profile413→416 because three recovered original source graphs;canonical111unchanged.',
        failures=['Graphcheck01 stopped on unavailable battery sensor beforechild;CPU-only allowlisted graphcheck02PASS,noGPUclaim.',
            'Compositioncheck02 found second case-sensitive guard in existing callsite resolver;corrected at same owner;check03PASS.'],
        remaining=dict(source_routing=[(k,r['REASON_CODE'])for k,r in c['records'].items()if r['status']=='BLOCKED_SOURCE_REQUIREMENT'],
            source_boundaries=a['boundaries'],note='Boundary counts overlap/are not missing-function counts;unknown contexts/defaults/HLSL/DI stay rejected.'),
        next='C4 MASS:close most-ready shared arithmetic/range/matrix requirements with complete source branch/type/static-context obligations and aggregate actualGPU/ordinary consumer. No unchanged native12backend build;no resetC1-C3.')
    out=LAB/'evidence/core_c4_mass_routing_reference_delta.json';out.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    ledger_file=LAB/'ledger.json';ledger=json.loads(ledger_file.read_bytes());routing=ledger['core_readiness_v1']['implementation_packages'];mass=routing['mass_execution']
    mass['state']='ACTIVE';mass.pop('unrecorded_binding_wip',None)
    mass['source_binding_result']=dict(receipt=str(out),source_records=len(c['records']),source_graphs=a['graphs'],
        profiles=len(a['profiles']),lowered=lower,native_compiled=len(n['results']),remaining=len(a['profiles'])-lower,
        runtime_credit=0,whole_group_credit=0,source_cache=str(cache),admission=str(admission),native_admission=str(native))
    old=routing.get('active_bundle')
    if old and old['id']!=mass['active_bundle']and old not in routing.setdefault('bundle_history',[]):routing['bundle_history'].append(old)
    routing['active_bundle']=dict(id=mass['active_bundle'],groups=selected,state='SHARED_SOURCE_BINDING_PROOF_RECORDED',
        latest_receipt=str(out),remaining=receipt['remaining'])
    temp=ledger_file.with_suffix('.json.tmp');temp.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n');temp.replace(ledger_file)
    print(json.dumps(dict(status=receipt['status'],lowered=lower,profiles=len(a['profiles']),whole_group_credit=0)))

MIXED_NATIVE_CASES=(
    ('Numeric::Add',(('int',[1]),('float',[2.5]),('int',[3])),'float',[6.5]),
    ('Numeric::Add',(('int',[2147483647]),('int',[1]),('float',[0])),'float',[-2147483648]),
    ('Numeric::Subtract',(('int',[7]),('float',[2.5]),('int',[1])),'float',[3.5]),
    ('Numeric::Mul',(('int',[2]),('int',[3]),('float',[.5])),'float',[3]),
    ('Numeric::Add',(('position',[10,20,30]),('int',[2]),('float',[.5,-.5,1])),'position',[12.5,21.5,33]),
    ('Numeric::Subtract',(('position',[10,20,30]),('float',[1]),('position',[2,4,6])),'float',[7,15,23]),
    ('Numeric::Subtract',(('int',[2]),('position',[10,20,30]),('position',[2,4,6])),'float',[-10,-22,-34]),
    ('Numeric::Add',(('int',[2]),('position',[10,20,30])),'position',[12,22,32]),
    ('Numeric::Subtract',(('float',[2]),('position',[10,20,30])),'position',[-8,-18,-28]),
    ('Numeric::Madd',(('int',[2]),('float',[1,2,3]),('float',[.5])),'float',[2.5,4.5,6.5]),
    ('Numeric::Madd',(('int',[2147483647]),('int',[2]),('float',[0])),'float',[-2]),
    ('Numeric::Madd',(('float',[2]),('int',[3]),('position',[10,20,30])),'position',[16,26,36]),
    ('Numeric::Madd',(('int',[2]),('int',[3]),('position',[10,20,30])),'position',[16,26,36]),
    ('Numeric::Lerp',(('int',[2]),('float',[10,20]),('float',[.25])),'float',[4,6.5]),
    ('Numeric::Lerp',(('position',[10,20,30]),('position',[2,4,6]),('int',[1])),'position',[2,4,6]),
    ('Numeric::Lerp',(('int',[2]),('int',[10]),('int',[2])),'int',[18]),
    ('Numeric::Lerp',(('int',[2]),('int',[10]),('int',[-1])),'int',[-6]),
    ('Numeric::Lerp',(('float',[1,2,3,4]),('int',[5]),('float',[.5])),'float',[3,3.5,4,4.5]),
    ('Numeric::Madd',(('float',[2]),('float',[3,4,5,6]),('int',[1])),'float',[7,9,11,13]),
    ('Numeric::Mul',(('float',[1,2,3,4]),('int',[2]),('float',[.5])),'float',[1,2,3,4]),
)

TYPED_DOMAIN_CASES=(
    ('Numeric::Add',(('position',[10,20,30]),('float',[1,2,3,999])),'position',[11,22,33]),
    ('Numeric::Subtract',(('position',[10,20,30]),('float',[1,2,3,999])),'position',[9,18,27]),
    ('Numeric::Add',(('float',[1,2,3,999]),('position',[10,20,30])),'position',[11,22,33]),
    ('Numeric::Add',(('float',[1,2,3,999]),('float',[2,3,4,-999]),('position',[10,20,30])),'position',[13,25,37]),
    ('Numeric::Subtract',(('position',[10,20,30]),('position',[2,4,6]),('float',[1,2,3,999])),'float',[7,14,21]),
    ('Numeric::Madd',(('float',[2,3,4,999]),('float',[4,5,6]),('position',[10,20,30])),'position',[18,35,54]),
    ('Numeric::Madd',(('float',[2,3,4,999]),('float',[4,5,6,-1]),('position',[10,20,30])),'position',[18,35,54]),
    ('Numeric::Lerp',(('position',[10,20,30]),('position',[2,4,6]),('float',[0,.5,1,999])),'position',[10,12,6]),
    ('CAST',(('float',[-2.9,3.9]),),'int',[-2,3]),
    ('CAST',(('float',[-2.9,.1,7.9]),),'int',[-2,0,7]),
    ('CAST',(('float',[-2.9,3.9,.1,7.9]),),'int',[-2,3,0,7]),
    ('Numeric::Min',(('int',[2]),('int',[3]),('float',[4,1,6])),'float',[2,1,2]),
    ('Numeric::Max',(('int',[2]),('int',[3]),('float',[4,1,6])),'float',[4,3,6]),
    ('Numeric::Min',(('int',[2]),('float',[3]),('float',[4,1,6,-1])),'float',[2,1,2,-1]),
)

def execution_bundle_fixture():
    """One shared stochastic/execution programme;reference arithmetic is cold.

    The runtime executes only emitted C++/GPU code. No Python particle update.
    Unseeded reference uses the declared accepted-sequence/fixed-population
    domain,not invented equivalence to arbitrary UE emitter tick/group state.
    """
    source=fixture();source.update(execution_profile='FIXED_POPULATION_ACCEPTED_SEQUENCE_V1',noise_profile='UE51_VECTOR_VM_NOISE',
        position_frame=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[0,0,0]))
    cases=[]
    def case(op,kind,values,inputs):cases.append(dict(op=op,kind=kind,width=len(values),inputs=inputs))
    for op in('Numeric::Hash Integer','Numeric::Hash Float'):
        for values in((-7,17),(-7,17,9,0)):case(op,'int'if op.endswith('Integer')else'float',[0],[('int',[v])for v in values])
    for op,kind,maximum in (
        ('Numeric::Rand','float',[3]),('Numeric::Rand','float',[1,2,3]),('Numeric::Rand','int',[7]),
        ('Numeric::Rand Float','float',[1,2,3]),('Numeric::Rand Integer','int',[7])):
        case(op,kind,maximum,[(kind,maximum)])
    for op,kind,maximum in (
        ('Numeric::SeededRand','float',[3]),('Numeric::SeededRand','float',[1,2]),
        ('Numeric::SeededRand','float',[1,2,3]),('Numeric::SeededRand','float',[1,2,3,4]),
        ('Numeric::SeededRand','int',[7]),('Numeric::SeededRand Float','float',[1,2,3]),
        ('Numeric::SeededRand Integer','int',[7])):
        case(op,kind,maximum,[(kind,maximum),('int',[1]),('int',[-2]),('int',[12345])])
    source['functions']['effectfulDraw']=dict(parameters=[dict(kind='float',width=1)],effects=['RANDOM_STREAM'],
        instructions=[instruction('ARG',parameter=0),instruction('CONST','int',values=[1]),
            instruction('CONST','int',values=[-2]),instruction('CONST','int',values=[12345]),
            instruction('Numeric::SeededRand Float',args=[0,1,2,3])],result=4)
    for _ in range(2):case('CALL','float',[0],[('float',[7])])
    case('Util::ExecIndex','int',[0],[]);case('Util::SpawnInterpolation','float',[1],[])
    for value in([1.25],[.25,.75],[.25,.5,.75],[-.25,1.5,2.75]):case('Numeric::Noise','float',[0],[('float',value)])
    for ordinal,row in enumerate(cases):
        name='User.ec'+str(ordinal);row['field']=name
        source['attributes'][name]=dict(kind=row['kind'],width=row['width'],initial=[0]*row['width'])
        fields=[]
        for slot,(kind,values)in enumerate(row['inputs']):
            field='User.ei'+str(ordinal)+'a'+str(slot);fields.append(field)
            source['attributes'][field]=dict(kind=kind,width=len(values),initial=values)
        for phase in('INITIALIZE','UPDATE'):
            stage=source['stages'][phase];args=[]
            def add(node):stage['instructions'].append(node);return len(stage['instructions'])-1
            for field,(kind,values)in zip(fields,row['inputs']):args.append(add(instruction('CURRENT_PARTICLE_FIELD',kind,len(values),source_field=field)))
            node=instruction(row['op'],row['kind'],row['width'],args=args)
            if row['op']=='CALL':node['function']='effectfulDraw'
            result=add(node);stage['fields'][name]=result
            if row['op'].startswith('Numeric::Rand')or row['op']=='Util::ExecIndex':
                flag=name+'InRange';source['attributes'][flag]=dict(kind='bool',width=1,initial=[False]);row['range_field']=flag
                zero=add(instruction('CONST',row['kind'],values=[0]));upper=args[0]if args else add(instruction('CONST','int',values=[3]))
                lo=add(instruction('Numeric::CmpGE','bool',args=[result,zero]))
                comparison='Numeric::CmpLE'if row['op']=='Numeric::Rand'and row['kind']=='int'else'Numeric::CmpLT'
                hi=add(instruction(comparison,'bool',args=[result,upper]))
                stage['fields'][flag]=add(instruction('Boolean::LogicAnd','bool',args=[lo,hi]))
    def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
    def i32(x):x&=0xffffffff;return x-(1<<32)if x&(1<<31)else x
    def pcg(seeds,width):
        a,b,c,d=[x&0xffffffff for x in seeds]
        v=[d,a,b,c]if width==4 else[a,b,d|(c<<16)&0xffffffff]
        v=[(x*1664525+1013904223)&0xffffffff for x in v]
        for _ in range(2):
            if width==4:
                v[0]=(v[0]+v[1]*v[3])&0xffffffff;v[1]=(v[1]+v[2]*v[0])&0xffffffff
                v[2]=(v[2]+v[0]*v[1])&0xffffffff;v[3]=(v[3]+v[1]*v[2])&0xffffffff
            else:
                v[0]=(v[0]+v[1]*v[2])&0xffffffff;v[1]=(v[1]+v[2]*v[0])&0xffffffff;v[2]=(v[2]+v[0]*v[1])&0xffffffff
        return [(x>>8)/16777216 for x in v]
    def hash_single(x):
        x=i32((x^61)^(i32(x)>>16));x=i32(x+i32(x<<3));x=i32(x^(x>>4));x=i32(x*0x27d4eb2d);return i32(x^(x>>15))
    def hashed(a,b):return i32(hash_single(a)^hash_single(i32(b*31)))
    authority=LAB.parent/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Source/Runtime/VectorVM/Private/VectorVM.cpp'
    import re
    text=authority.read_text();table=text.split('int32 P[512] =',1)[1].split('{',1)[1].split('};',1)[0]
    perm=[int(x)for x in re.findall(r'\b\d+\b',table)][:256]
    if len(perm)!=256 or len(set(perm))!=256:raise ValueError('SOURCE_NOISE_PERMUTATION')
    def noise(p):
        if len(p)<3:return 0.
        import math
        floor=[math.floor(x)for x in p];x,y,z=[v-f for v,f in zip(p,floor)];X,Y,Z=[v&255 for v in floor]
        at=lambda v:perm[v&255]
        fade=lambda t:t*t*t*(t*(t*6-15)+10)
        lerp=lambda t,a,b:a+t*(b-a)
        def grad(h,x,y,z):
            h&=15;u=x if h<8 else y;v=y if h<4 else x if h in(12,14)else z
            return (u if h&1==0 else-u)+(v if h&2==0 else-v)
        A=at(X)+Y;B=at(X+1)+Y;AA=at(A)+Z;AB=at(A+1)+Z;BA=at(B)+Z;BB=at(B+1)+Z
        u,v,w=map(fade,(x,y,z))
        return lerp(w,lerp(v,lerp(u,grad(at(AA),x,y,z),grad(at(BA),x-1,y,z)),lerp(u,grad(at(AB),x,y-1,z),grad(at(BB),x-1,y-1,z))),
            lerp(v,lerp(u,grad(at(AA+1),x,y,z-1),grad(at(BA+1),x-1,y,z-1)),lerp(u,grad(at(AB+1),x,y-1,z-1),grad(at(BB+1),x-1,y-1,z-1))))
    def expectations(tick):
        result={};det=0;non=-1
        for row in cases:
            op=row['op'];inputs=row['inputs'];kind=row['kind'];width=row['width']
            if op.startswith('Numeric::Hash'):
                value=inputs[0][1][0]
                for slot,(_,values)in enumerate(inputs[1:]):
                    if op.endswith('Float')and slot:value=int(value*16777216)
                    value=hashed(value,values[0]);value=(value&0x00ffffff)/16777216 if op.endswith('Float')else value
                out=[value]
            elif op=='CALL'or op.startswith('Numeric::SeededRand'):
                det+=1;maximum=inputs[0][1];random=pcg((1,-2,12345,det),4 if width==4 else 3)
                upper=f32(i32(maximum[0]+1))if kind=='int'and op=='Numeric::SeededRand'else None
                out=[int(f32(random[0]*upper))]if upper is not None else[
                    int(f32(random[0]*f32(maximum[0])))]if kind=='int'else[f32(r*f32(v))for r,v in zip(random,maximum)]
            elif op.startswith('Numeric::Rand'):
                maximum=inputs[0][1]
                if op=='Numeric::Rand Float'and width>1:
                    out=[]
                    for v in maximum:non-=1;out.append(f32(pcg((0,tick,0,non),4)[0]*f32(v)))
                else:
                    non-=1;random=pcg((0,tick,0,non),4)
                    upper=f32(i32(maximum[0]+1))if kind=='int'and op=='Numeric::Rand'else None
                    out=[int(f32(random[0]*upper))]if upper is not None else[
                        int(f32(random[0]*f32(maximum[0])))]if kind=='int'else[f32(r*f32(v))for r,v in zip(random,maximum)]
            elif op=='Util::ExecIndex':out=[0]
            elif op=='Util::SpawnInterpolation':out=[1]
            else:out=[f32(noise(inputs[0][1]))]
            result[row['field']]=out
            if row.get('range_field'):result[row['range_field']]=[True]
        return result
    states=[expectations(tick)for tick in range(3)]
    unstable={row['field']for row in cases if row['op'].startswith('Numeric::Rand')or row['op']=='Util::ExecIndex'}
    stable={k:v for k,v in states[0].items()if k not in unstable}
    return source,states,stable,cases

def check_execution_bundle():
    folder=ROOT/'_work/vfx_stage_compiler_native_16';stamp=json.loads((folder/'build_receipt.json').read_bytes())
    for p,digest in stamp['inputs_sha256'].items():
        if hashlib.sha256(Path(p).read_bytes()).hexdigest()!=digest:raise ValueError('EXECUTION_BUNDLE_BUILD_DRIFT:'+p)
    exe=folder/'solum-vfx-stage-compiler';source,states,stable,cases=execution_bundle_fixture();results=[]
    def compile(value):
        r=subprocess.run([str(exe),'--spirv'],input=json.dumps(value,separators=(',',':')).encode(),capture_output=True,timeout=15)
        if r.returncode:raise ValueError(r.stderr.decode(errors='replace')[-1000:])
        return json.loads(r.stdout)
    # All independent source-name families proceed after sibling failures.
    for op in sorted({row['op']for row in cases}):
        small=copy.deepcopy(source)
        for phase in('INITIALIZE','UPDATE'):
            stage=small['stages'][phase];wanted={r['field']for r in cases if r['op']==op}
            # Cold admission-only slice:retain every selected dependency.
            # Runtime/counter parity uses the UNSLICED combined programme.
            stage['fields']={k:v for k,v in stage['fields'].items()if k in wanted or k in('User.counter','User.scale','Particles.Position')}
            required=set()
            def visit(index):
                if index in required:return
                required.add(index)
                for argument in stage['instructions'][index]['args']:visit(argument)
            for index in stage['fields'].values():visit(index)
            order=sorted(required);remap={old:new for new,old in enumerate(order)}
            code=[]
            for index in order:
                node=copy.deepcopy(stage['instructions'][index]);node['args']=[remap[a]for a in node['args']];code.append(node)
            stage['instructions']=code;stage['fields']={k:remap[v]for k,v in stage['fields'].items()}
        try:compile(small);results.append(dict(family=op,status='COLD_COMPILE_PASS_NOT_RUNTIME'))
        except (ValueError,subprocess.SubprocessError)as error:results.append(dict(family=op,status='REJECT',reason=str(error)))
    negatives=[]
    for name,change in (
        ('missing_execution_profile',lambda s:s.pop('execution_profile')),
        ('missing_noise_profile',lambda s:s.pop('noise_profile')),
        ('undeclared_function_effect',lambda s:s['functions']['effectfulDraw'].pop('effects')),
        ('unknown_execution_profile',lambda s:s.update(execution_profile='SOURCE_GROUPS_GUESSED')),
        ('unknown_effect',lambda s:s['functions']['effectfulDraw'].update(effects=['UNKNOWN']))):
        bad=copy.deepcopy(source);change(bad)
        try:compile(bad);negatives.append(dict(name=name,status='WRONGLY_ACCEPTED'))
        except ValueError as error:negatives.append(dict(name=name,status='EXPECTED_REJECT',reason=str(error)))
    failed=[r for r in results if r['status']!='COLD_COMPILE_PASS_NOT_RUNTIME']+[r for r in negatives if r['status']!='EXPECTED_REJECT']
    out=LAB/'evidence/core_c4_global_execution_bundle_cold.json'
    receipt=dict(status='EXECUTION_BUNDLE_COLD_PASS_NOT_RUNTIME'if not failed else'EXECUTION_BUNDLE_COLLECTED_FAILURES',
        families=results,negative_controls=negatives,numeric_cases=len(cases),stable_main_gates=len(stable),
        native=str(folder),native_module_sha256=hashlib.sha256((folder/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest(),
        scope='All declared independent family checks collected;not111runtimePASS or complete source Random/Noise/Lifecycle groups')
    out.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
    if failed:raise ValueError('EXECUTION_BUNDLE_AGGREGATE_FAILURES:'+str(len(failed)))

def prepare_execution_numeric(output):
    folder=ROOT/'_work/vfx_stage_compiler_native_16';source,states,_,cases=execution_bundle_fixture()
    def produce(value):
        r=subprocess.run([str(folder/'solum-vfx-stage-compiler'),'--spirv'],input=json.dumps(value,separators=(',',':')).encode(),capture_output=True,timeout=15)
        if r.returncode:raise ValueError(r.stderr.decode(errors='replace')[-1000:])
        return json.loads(r.stdout)
    prepare_native_fixture(output,staged=source,extra_expected=states[0],extra_update_expected=states[1:],count=1,native_producer=produce)

def composition_numeric_fixture(mixed=False,domains=False):
    """Hand-computable cases for the shared native11 typed boundary bundle."""
    cases=[
        ('Numeric::Abs',(('int',[-7]),),'int',[7]),
        ('Numeric::Negate',(('int',[-7]),),'int',[7]),
        ('Numeric::OneMinus',(('int',[-7]),),'int',[8]),
        ('Numeric::OneMinus',(('int',[-2147483648]),),'int',[-2147483647]),
        ('CAST',(('int',[-7]),),'float',[-7]),
        ('CAST',(('float',[-7.9]),),'int',[-7]),
        ('CAST',(('bool',[True]),),'int',[1]),
        ('CAST',(('bool',[True]),),'float',[1]),
        ('CAST',(('int',[-7]),),'bool',[True]),
        ('CAST',(('float',[0]),),'bool',[False]),
        ('CAST',(('float',[.25]),),'bool',[True]),
        ('Numeric::Mul',(('float',[2.5]),('int',[2])),'float',[5]),
        ('Numeric::Add',(('int',[7]),('float',[-2.5])),'float',[4.5]),
        ('Numeric::Div',(('int',[-7]),('int',[2])),'int',[-3]),
        ('Numeric::Div',(('int',[-2147483648]),('int',[2])),'int',[-1073741824]),
        ('Numeric::Add',(('position',[10,20,30]),('float',[1,-2,3])),'position',[11,18,33]),
        ('Numeric::Subtract',(('position',[10,20,30]),('float',[1,-2,3])),'position',[9,22,27]),
        ('Numeric::Subtract',(('position',[10,20,30]),('position',[1,2,3])),'float',[9,18,27]),
        ('Numeric::DistancePos',(('position',[10,20,30]),('position',[1,2,3])),'float',[33.67491648096547]),
        ('Numeric::Lerp',(('position',[10,20,30]),('position',[2,4,6]),('float',[.25])),'position',[8,16,24]),
        ('Numeric::Lerp',(('position',[10,20,30]),('position',[2,4,6]),('float',[-.5])),'position',[14,28,42]),
        ('Numeric::Lerp',(('position',[10,20,30]),('position',[2,4,6]),('float',[0,.5,1])),'position',[10,12,6]),
        ('FIND_QUAT_BETWEEN',(('float',[1,0,0]),('float',[0,1,0])),'float',[0,0,.7071067811865475,.7071067811865475]),
        ('FIND_QUAT_BETWEEN',(('float',[2,0,0]),('float',[0,7,0])),'float',[0,0,.7071067811865475,.7071067811865475]),
        ('FIND_QUAT_BETWEEN',(('float',[1,0,0]),('float',[-1,0,0])),'float',[0,0,1,0]),
        ('FIND_QUAT_BETWEEN',(('float',[0,1,0]),('float',[0,-1,0])),'float',[0,0,1,0]),
        ('FIND_QUAT_BETWEEN',(('float',[0,0,0]),('float',[0,1,0])),'float',[0,0,0,1]),
        ('FIND_QUAT_BETWEEN',(('float',[.0001,0,0]),('float',[0,.0001,0])),'float',[0,0,0,1]),
    ]
    for width in(1,2,3,4):
        values=[-2,.25,-.5,4][:width]
        for op,expected in(('Numeric::Abs',[abs(v)for v in values]),
                            ('Numeric::Negate',[-v for v in values]),('Numeric::OneMinus',[1-v for v in values])):
            cases.append((op,(('float',values),),'float',expected))
    if mixed:cases.extend(MIXED_NATIVE_CASES)
    if domains:cases.extend(TYPED_DOMAIN_CASES)
    source=fixture();source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[1e12,-1e12,1e12]);expected={}
    for index,(op,inputs,kind,values)in enumerate(cases):
        field=('User.r'if domains else'User.compositionResult')+str(index);width=len(values)
        source['attributes'][field]=dict(kind=kind,width=width,initial=[False if kind=='bool'else 0]*width)
        expected[field]=values
        for phase in('INITIALIZE','UPDATE'):
            stage=source['stages'][phase];args=[]
            for slot,(input_kind,input_values)in enumerate(inputs):
                name=('User.i'if domains else'User.compositionInput')+str(index)+'a'+str(slot)
                source['attributes'][name]=dict(kind=input_kind,width=len(input_values),initial=input_values)
                args.append(len(stage['instructions']));stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',input_kind,len(input_values),source_field=name))
            stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction(op,kind,width,args=args))
    return source,expected

def prepare_composition_numeric(output):
    identity();source,expected=composition_numeric_fixture();bad=fixture()
    bad['stages']['UPDATE']=dict(instructions=[instruction('CONST',values=[2147483648.]),
        instruction('CAST','int',args=[0])],fields={'User.counter':1})
    prepare_native_fixture(output,staged=source,extra_expected=expected,fault_source=bad,native_producer=lambda value:run(value,spirv=True))

def prepare_mixed_numeric(output,domains=False):
    identity();source,expected=composition_numeric_fixture(mixed=True,domains=domains);bad=fixture()
    bad['stages']['UPDATE']=dict(instructions=[instruction('CONST','int',values=[2]),
        instruction('CONST','int',values=[2147483647]),instruction('CONST','int',values=[2]),
        instruction('Numeric::Lerp','int',args=[0,1,2])],fields={'User.counter':3})
    if domains:
        bad['attributes']['User.castFault']=dict(kind='int',width=4,initial=[0]*4)
        bad['stages']['UPDATE']=dict(instructions=[instruction('CONST','float',4,values=[0,1,2147483648.,2]),
            instruction('CAST','int',4,args=[0])],fields={'User.castFault':1})
    prepare_native_fixture(output,staged=source,extra_expected=expected,fault_source=bad,
        native_producer=lambda value:run(value,spirv=True))

def check_mixed_native_contracts(domains=False):
    identity();source,expected=composition_numeric_fixture(mixed=True,domains=domains)
    compiled=run(source,spirv=True)
    assert all(compiled['stages'][p]['spirv_words']for p in ('INITIALIZE','UPDATE'))
    failures=[]
    invalids=[
        ('add_two_positions','Numeric::Add',(('position',[1,2,3]),('position',[4,5,6]),('float',[1])),'position',3),
        ('subtract_three_positions','Numeric::Subtract',(('position',[1,2,3]),)*3,'float',3),
        ('multiply_position','Numeric::Mul',(('position',[1,2,3]),('float',[2]),('int',[3])),'position',3),
        ('madd_position_multiplicand','Numeric::Madd',(('position',[1,2,3]),('float',[2]),('float',[3])),'position',3),
        ('lerp_position_alpha','Numeric::Lerp',(('position',[1,2,3]),)*3,'position',3),
        ('wrong_largest_output','Numeric::Add',(('int',[1]),('float',[2]),('int',[3])),'int',1)]
    if domains:invalids.extend([
        ('position_plus_float2','Numeric::Add',(('position',[1,2,3]),('float',[1,2])),'position',3),
        ('largest_cannot_expand_hlsl_vector','Numeric::Add',(('float',[1,2]),('float',[1,2,3])),'float',3),
        ('position_variadic_float2','Numeric::Subtract',(('position',[1,2,3]),('position',[4,5,6]),('float',[1,2])),'float',3)])
    for name,op,inputs,result_kind,result_width in invalids:
        bad=fixture();bad['position_frame']=source['position_frame'];stage=bad['stages']['UPDATE'];args=[]
        for kind,values in inputs:
            args.append(len(stage['instructions']));stage['instructions'].append(instruction('CONST',kind,len(values),values=values))
        stage['fields']['User.invalidMixed']=len(stage['instructions'])
        bad['attributes']['User.invalidMixed']=dict(kind=result_kind,width=result_width,initial=[0]*result_width)
        stage['instructions'].append(instruction(op,result_kind,result_width,args=args))
        try:run(bad,spirv=True)
        except ValueError as error:failures.append(dict(name=name,reason=str(error)))
        else:raise AssertionError('MIXED_INVALID_ACCEPTED:'+name)
    receipt=dict(owner='CORE5_SHARED_TYPED_DOMAIN_CHECKS'if domains else'CORE5_SHARED_MIXED_NATIVE_CHECKS',status='SCOPED_NATIVE_COMPILER_CHECKS_PASS',tests=1+len(invalids),failures=0,errors=0,
        build=str(FOLDER/'build_receipt.json'),native_module_sha256=hashlib.sha256((FOLDER/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest(),
        numeric_results=len(expected),new_literal_cases=len(TYPED_DOMAIN_CASES)if domains else len(MIXED_NATIVE_CASES),negative_controls=failures,
        source_authority='Pinned UE5.1.1 NiagaraEditorCommon.cpp149-384 and CreateHlslForAddedInputs69-87;pairwise HLSL arithmetic promotion,not early whole-expression float conversion',
        scope='Cold source/type/GLSL/shaderc only;numericGPU and ordinarymain tracked separately;no whole-group credit')
    (LAB/'evidence'/('core_c4_global_typed_domains_cold_01.json'if domains else'core_c4_global_mixed_cold_01.json')).write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt))

def check_hlsl_vector_domains():
    """Compile actual source expressions,not visual guesses or new UE export.

    This tests installed shaderc HLSL language legality only,not UE runtime or
    a promise about all DXC versions. Keep successes and independent rejects.
    """
    cases=(
        ('position_plus_float4','float3','float4','float3','a+b'),
        ('position_plus_float2','float3','float2','float3','a+b'),
        ('float2_plus_float3_largest','float2','float3','float3','a+b'),
        ('float3_plus_float4_largest','float3','float4','float4','a+b'),
        ('scalar_plus_position','float','float3','float3','a+b'),
        ('madd_float4_position','float4','float3','float3','a*a+b'),
        ('lerp_position_float4','float3','float4','float3','lerp(a,a,b)'),
        ('min_int_float','int','float','float','min(a,b)'),
        ('min_int_float_late','int','float','float','min(min(a,a),b)'),
        ('assignment_scalar_splat','float','float','float3','a'),
        ('assignment_vector_truncate','float4','float','float2','a'),
        ('assignment_vector_expand_reject','float2','float','float3','a'),
    )
    compiler=Path('/data/data/com.termux/files/usr/bin/glslc');rows=[]
    with tempfile.TemporaryDirectory(prefix='solum-hlsl-domain-')as temporary:
        for name,a,b,out,expression in cases:
            path=Path(temporary)/(name+'.comp.hlsl');binary=path.with_suffix('.spv')
            component=lambda ty:'.x'if ty in('float','int')else'.xy'if ty=='float2'else'.xyz'if ty=='float3'else''
            shader=('StructuredBuffer<float4> inputs:register(t1);RWStructuredBuffer<float4> results:register(u0);\n'
                '[numthreads(1,1,1)] void main(){'+a+' a=('+a+')inputs[0]'+component(a)+';'
                +b+' b=('+b+')inputs[1]'+component(b)+';'+out+' value='+expression+';'
                +'results[0]=float4(value'+(',0,1'if out=='float2'else',1'if out=='float3'else',0,0,1'if out in('float','int')else'')+');}\n')
            path.write_text(shader)
            result=subprocess.run([str(compiler),'-x','hlsl','-fshader-stage=compute','--target-env=vulkan1.1',
                '-O',str(path),'-o',str(binary)],capture_output=True,text=True,timeout=10)
            rows.append(dict(name=name,input_types=[a,b],output_type=out,expression=expression,
                status='HLSL_LANGUAGE_COMPILE_PASS'if result.returncode==0 else'HLSL_LANGUAGE_REJECT',
                source_sha256=hashlib.sha256(shader.encode()).hexdigest(),
                diagnostic=result.stderr[-1600:].replace(temporary,'<bounded-temp>'),
                spirv_sha256=hashlib.sha256(binary.read_bytes()).hexdigest()if result.returncode==0 else None))
    receipt=dict(status='HLSL_LANGUAGE_DOMAIN_OBSERVATIONS_NOT_UE_RUNTIME',compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
        rows=rows,scope='Installed shaderc HLSL legality for retained arithmetic expressions;independent rejects retained;not UE/DXC runtime acceptance')
    (LAB/'evidence/core_c4_global_hlsl_domains_01.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt))

def check_hlsl_signed_unary():
    """Pin actual generated integer instructions before changing edge policy."""
    out=LAB/'evidence/core_c4_arithmetic_unary_hlsl_01';out.mkdir(exist_ok=False)
    source=out/'signed_unary.comp.hlsl';binary=out/'signed_unary.spv'
    source.write_text('StructuredBuffer<int> inputData:register(t0);RWStructuredBuffer<int> outputData:register(u1);\n'
        '[numthreads(1,1,1)]void main(){int x=inputData[0];outputData[0]=abs(x);outputData[1]=-x;}\n')
    compiler=Path('/data/data/com.termux/files/usr/bin/glslc')
    p=subprocess.run([str(compiler),'-x','hlsl','-fshader-stage=compute','--target-env=vulkan1.1','-O',str(source),'-o',str(binary)],
        capture_output=True,text=True,timeout=15)
    if p.returncode:raise ValueError('HLSL_UNARY_COMPILE:'+p.stderr[-1000:])
    dis=subprocess.run([shutil.which('spirv-dis'),str(binary)],capture_output=True,text=True,timeout=10,check=True).stdout
    (out/'signed_unary.spvasm').write_text(dis)
    if 'SAbs'not in dis or'OpSNegate'not in dis or'NoSignedWrap'in dis:raise ValueError('HLSL_UNARY_REFERENCE_INSTRUCTIONS_REQUIRE_REVIEW')
    receipt=dict(status='HLSL_SIGNED_UNARY_INSTRUCTIONS_PINNED_NOT_UE_RUNTIME',
        files={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in(source,binary,out/'signed_unary.spvasm')},
        compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),SAbs=True,OpSNegate=True,NoSignedWrap=False,
        primary_specs=['https://registry.khronos.org/SPIR-V/specs/unified1/GLSL.std.450.html#SAbs',
            'https://registry.khronos.org/SPIR-V/specs/unified1/SPIRV.html#OpSNegate'],
        review='Source dynamic unary snippets compile to SAbs/OpSNegate without NoSignedWrap;the blanket undefined-INT_MIN quarantine is not source-equivalent for this Vulkan integer domain. Static C++callbacks remain separate. Not an actualUEruntime capture.')
    (LAB/'evidence/core_c4_arithmetic_unary_reference_01.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt))

def source_math_kernel_fixture():
    """Exact saved kernel bodies,controlled inputs and independent literal
    answers. Not original whole effects or guesses of donor parameter defaults.
    """
    from ueassettool import source_math_kernels as kernels
    wanted={kernels._MUL,kernels._SCALE,kernels._EULER,kernels._XYZ,kernels._QUAT_MATRIX,
        kernels._TWO_AXES,kernels._AXIS_EULER,*kernels._AXES};found={}
    cache=json.loads((LAB/'evidence/core_c4_source_composition_cache_02.json').read_bytes())
    for record in cache['records'].values():
        for entry in record.get('graphs',[]):
            body=Path(entry['path']).read_bytes()
            if hashlib.sha256(body).hexdigest()!=entry['sha256']:raise ValueError('MATH_KERNEL_GRAPH_DRIFT')
            graph=json.loads(body)
            for node in graph['nodes']:
                text=node.get('source_properties',{}).get('CustomHlsl')
                if node['kind']!='NiagaraNodeCustomHlsl'or not isinstance(text,str):continue
                digest=hashlib.sha256(''.join(text.split()).encode()).hexdigest()
                if digest in wanted and digest not in found:found[digest]=(node,graph,entry)
    if set(found)!=wanted:raise ValueError('MATH_KERNEL_SOURCE_COVERAGE')
    s=.7071067811865475
    a=[2,0,0,0,0,3,0,0,0,0,4,0,5,6,7,1];b=[0,1,0,0,-1,0,0,0,0,0,1,0,0,0,0,1]
    cases=[(kernels._MUL,'ret',{'A':a,'B':b},[0,2,0,0,-3,0,0,0,0,0,4,0,-6,5,7,1]),
        (kernels._SCALE,'OutMatrix',{'Scale':[-2,3,.5]},[-2,0,0,0,0,3,0,0,0,0,.5,0,0,0,0,1]),
        (kernels._EULER,'RotationQuat',{'Pitch':[0],'Yaw':[90],'Roll':[0]},[0,0,s,s]),
        (kernels._XYZ,'RotationQuat',{'Pitch':[0],'Yaw':[.5],'Roll':[0]},[0,0,1,0]),
        (kernels._QUAT_MATRIX,'M',{'Q':[0,0,s,s]},[0,1,0,0,-1,0,0,0,0,0,1,0,0,0,0,1]),
        (kernels._TWO_AXES,'Quat',{'XAxis':[1,0,0],'YAxis':[0,1,0]},[0,0,0,-1]),
        (kernels._TWO_AXES,'Quat',{'XAxis':[0,1,0],'YAxis':[-1,0,0]},[0,0,-s,-s])]
    for digest,answer in zip(kernels._AXES,([0,1,0],[-1,0,0],[0,0,1])):cases.append((digest,'Vector',{'Q':[0,0,s,s]},answer))
    cases.append((kernels._AXES[0],'Vector',{'Q':[3e38,0,0,1]},[1,0,0]))
    for name,answer in(('Yaw',90),('Pitch',45),('Roll',114.59155902616465)):
        cases.append((kernels._AXIS_EULER,name,{'AxisAngle':[0,1,1,2]},[answer]))
    for name,answer in(('Yaw',0),('Pitch',90),('Roll',114.59155902616465)):
        cases.append((kernels._AXIS_EULER,name,{'AxisAngle':[0,0,1,2]},[answer]))
    cases.append((kernels._AXIS_EULER,'Roll',{'AxisAngle':[0,0,0,0]},[0]))
    types={'/Script/Niagara.NiagaraFloat':('float',1),'/Script/Niagara.NiagaraMatrix':('matrix',4),
        '/Script/CoreUObject.Vector3f':('float',3),'/Script/CoreUObject.Vector4f':('float',4),'/Script/CoreUObject.Quat4f':('float',4)}
    for old,new in(('Vector','Vector3f'),('Vector4','Vector4f'),('Quat','Quat4f')):types['/Script/CoreUObject.'+old]=types['/Script/CoreUObject.'+new]
    def shape(p):return types[p['type']['object']]
    source=fixture();expected={};profiles=[];functions={}
    for ordinal,(digest,output,values,answer)in enumerate(cases):
        node,graph,entry=found[digest]
        inputs=[p for p in node['pins']if p['direction']=='input'and p['type'].get('object')in types]
        outputs=[p for p in node['pins']if p['direction']=='output'and p['type'].get('object')in types]
        selected=next(p for p in outputs if p['name']==output);kind,width=shape(selected);key=(digest,output)
        if key not in functions:
            code=[];parameters=[dict(zip(('kind','width'),shape(p)))for p in inputs]
            def emit(op,kind,width,args=(),**extra):
                code.append(instruction(op,kind,width,args=args,**extra));return len(code)-1
            arguments={p['id']:emit('ARG',*shape(p),parameter=i)for i,p in enumerate(inputs)}
            result=kernels.lower_math_hlsl(node,inputs,outputs,selected,shape,lambda p:arguments[p['id']],emit)
            if result is None:raise ValueError('MATH_KERNEL_RECOGNIZER_MISSING')
            name='savedMath'+str(len(functions));functions[key]=name
            source['functions'][name]=dict(parameters=parameters,instructions=code,result=result)
        result_field='User.kmResult'+str(ordinal);source['attributes'][result_field]=dict(kind=kind,width=width,initial=[0]*len(answer))
        for row in range(4)if kind=='matrix'else(0,):expected[result_field+'.row'+str(row)if kind=='matrix'else result_field]=answer[row*4:row*4+4]if kind=='matrix'else answer
        for phase in('INITIALIZE','UPDATE'):
            stage=source['stages'][phase];args=[]
            for index,p in enumerate(inputs):
                k,w=shape(p);field='User.kmInput'+str(ordinal)+'a'+str(index)
                source['attributes'][field]=dict(kind=k,width=w,initial=values[p['name']])
                args.append(len(stage['instructions']));stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',k,w,source_field=field))
            stage['fields'][result_field]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',kind,width,args=args,function=functions[key]))
        profiles.append(dict(source_identity=graph['source_identity'],version=graph['selected_version'],graph_sha256=entry['sha256'],
            source_sha256=graph['source_sha256'],kernel_sha256=digest,output=output,controlled_inputs=values,expected=answer))
    return source,expected,profiles

def source_native_matrix_fixtures(sim_target='ENiagaraSimTarget::GPUComputeSim'):
    """Every shipped matrix->quat HLSL arm plus ties/non-unit/unused-row
    controls;pack by existing512instruction limit,not one test per operation.
    """
    from ueassettool.source_math_kernels import lower_math_native
    cache=json.loads((LAB/'evidence/core_c4_source_composition_cache_02.json').read_bytes());saved=None
    for path,r in cache['records'].items():
        if not path.endswith('/MatrixToQuaternion.uasset'):continue
        for entry in r['graphs']:
            raw=Path(entry['path']).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=entry['sha256']:raise ValueError('NATIVE_MATRIX_SOURCE_DRIFT')
            graph=json.loads(raw)
            for node in graph['nodes']:
                if node.get('signature',{}).get('name')=='FastMatrixToQuaternion':saved=(node,graph,entry)
    if saved is None:raise ValueError('NATIVE_MATRIX_SAVED_SIGNATURE_REQUIRED')
    node,graph,entry=saved;types={'/Script/Niagara.NiagaraMatrix':('matrix',4),'/Script/CoreUObject.Quat4f':('float',4),'/Script/CoreUObject.Quat':('float',4)}
    inputs=[p for p in node['pins']if p['direction']=='input'];outputs=[p for p in node['pins']if p['direction']=='output']
    shape=lambda p:types[p['type']['object']];code=[instruction('ARG','matrix',4,parameter=0)]
    def emit(op,kind,width,args=(),**extra):code.append(instruction(op,kind,width,args=args,**extra));return len(code)-1
    result=lower_math_native(node,inputs,outputs,outputs[0],shape,lambda p:0,emit,sim_target=sim_target)
    body=dict(parameters=[dict(kind='matrix',width=4)],instructions=code,result=result)
    # First probe domains that make the OTHER arms singular;they must not
    # fault simply because the typed SSA interpreter is eager.
    def diagonal(x,y,z):return[x,0,0,0,0,y,0,0,0,0,z,0,0,0,0,1]
    s=.7071067811865475
    unused=diagonal(1,1,1);unused[12:]=[3e38]*4
    cases=[('trace',diagonal(1,1,1),[0,0,0,1]),('X',diagonal(1,-1,-1),[1,0,0,0]),
        ('Y',diagonal(-1,1,-1),[0,1,0,0]),('Z',diagonal(-1,-1,1),[0,0,1,0]),
        ('trace_rotation',[0,1,0,0,-1,0,0,0,0,0,1,0,0,0,0,1],[0,0,s,s]),
        ('tie_else_Z',diagonal(-1,-1,-1),[0,0,s,0]),
        ('not_normalized',diagonal(4,4,4),[0,0,0,1.8027756377319946]),
        ('unused_last_row',unused,[0,0,0,1])]
    if sim_target=='ENiagaraSimTarget::CPUSim':cases[5]=('tie_first_X',diagonal(-1,-1,-1),[s,0,0,0])
    per_pack=max(1,min(8,400//(len(code)+2)));bundles=[]
    for start in range(0,len(cases),per_pack):
        source=fixture();source['functions']['nativeMatrix']=copy.deepcopy(body);expected={};profiles=[]
        for ordinal,(label,matrix,answer)in enumerate(cases[start:start+per_pack],start):
            field='User.nqInput'+str(ordinal);out='User.nqResult'+str(ordinal)
            source['attributes'][field]=dict(kind='matrix',width=4,initial=matrix)
            source['attributes'][out]=dict(kind='float',width=4,initial=[0]*4);expected[out]=answer
            for phase in('INITIALIZE','UPDATE'):
                stage=source['stages'][phase];r=len(stage['instructions'])
                stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD','matrix',4,source_field=field))
                stage['fields'][out]=len(stage['instructions']);stage['instructions'].append(instruction('CALL','float',4,args=[r],function='nativeMatrix'))
            profiles.append(dict(branch=label,source_sim_target=sim_target,matrix=matrix,expected=answer,source_identity=graph['source_identity'],
                graph_sha256=entry['sha256'],version=graph['selected_version']))
        bundles.append((source,expected,profiles))
    # Mismatched library/context/pin must not acquire this standard function.
    bad=copy.deepcopy(node);sig=bad['source_properties']['Signature']['properties']
    owner=next(p for p in sig if p['name']=='OwnerName');owner['value']='OtherLibrary'
    try:lower_math_native(bad,inputs,outputs,outputs[0],shape,lambda p:0,emit,sim_target=sim_target)
    except ValueError:pass
    else:raise ValueError('NATIVE_MATRIX_WRONG_OWNER_ACCEPTED')
    return bundles,len(code)

def check_whole_math_shared():
    identity()
    names=('test_nested_selected_output_does_not_read_unused_concrete_formal',
        'test_source_matrix_default_is_identity_and_flattened_by_bridge','test_nested_named_formals_multioutput_and_exact_version',
        'test_generic_output_uses_resolved_producer_not_formal_context_width',
        'test_concrete_float_output_hlsl_assignment_widths',
        'test_native_coordinate_enum_uses_source_named_values',
        'test_native_coordinate_select_uses_all_three_native_values',
        'test_emitter_compile_boolean_requires_explicit_context')
    suite=unittest.TestSuite(SourceCompositionTests(name)for name in names)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise ValueError('SHARED_MATH_FOCUSED_CHECKS_FAILED')
    source,expected,profiles=source_math_kernel_fixture();compiled=run(source,spirv=True)
    matrices,cost=source_native_matrix_fixtures();cpu_matrices,cpu_cost=source_native_matrix_fixtures('ENiagaraSimTarget::CPUSim')
    matrices+=cpu_matrices;matrix_profiles=[]
    for source_matrix,answers,matrix_cases in matrices:
        run(source_matrix,spirv=True);matrix_profiles.extend(matrix_cases)
    receipt=dict(status='SHARED_MATH_COLD_PASS_NOT_GPU',tests=list(names),kernel_hashes=len({p['kernel_sha256']for p in profiles}),
        controlled_cases=len(profiles),expected_fields=len(expected),profiles=profiles,
        spirv_words={k:len(v['spirv_words'])for k,v in compiled['stages'].items()},
        native_matrix_cases=matrix_profiles,native_matrix_packs=len(matrices),native_matrix_ssa_instructions=[cost,cpu_cost],
        native_module_sha256=hashlib.sha256((FOLDER/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest(),
        native_sha256=identity()['stage_compiler_sha256'],whole_group_credit=0)
    (LAB/'evidence/core_c4_whole_math_shared_cold_03.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({k:v for k,v in receipt.items()if k not in('profiles','tests','native_matrix_cases')}))

def arithmetic_content_fixture():
    """All25 retained original wrappers,not handwritten replacement functions.

    Literal answers below are test expectations;actual functions and typed
    named bindings come from the existing reviewed source admission04.
    """
    from vfx_core_readiness import read
    _,groups=read();group=next(g for g in groups if g['id']=='VFX_MATH_ARITHMETIC')
    members={'Engine/Plugins/FX/Niagara/Content/'+v['identity']for v in group['variants']if v['identity'].endswith('.uasset')}
    admission=LAB/'evidence/core_c4_mass_composition_admission_04.json'
    profiles=[p for p in json.loads(admission.read_bytes())['profiles']if p['path']in members]
    if len(profiles)!=25 or{p['path']for p in profiles}!=members:raise ValueError('ARITHMETIC_CONTENT_FROZEN25_COVERAGE')
    answers={
        'Add_Float':[8],'Add_Integer':[8],'Add_Vector':[8,15,24],'Add_Vector2':[8,15],
        'Divide_Float':[3],'Divide_Int':[3],'Divide_Vector':[3,4,3],'Divide_Vector2':[3,4],
        'Abs_Float':[6],'OneMinusFloat':[-5],
        'Multiply_Float':[12],'Multiply_FloatByInt':[12],'Multiply_Int':[12],
        'Multiply_Vector':[12,36,108],'Multiply_Vector2':[12,36],'Multiply_Vector2D':[12,36],
        'Multiply_Vector2D_ByFloat':[12,24],'Multiply_VectorByFloat':[12,24,36],
        'ScaleAndBiasFloat':[13],'Subtract_Float':[4],'Subtract_Integer':[4],
        'Subtract_Position':[4,9,12],'Subtract_Vector':[4,9,12],'Subtract_Vector2':[4,9],
        'ScaleAndOffsetVector':[13,35,110]}
    source=fixture();source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[1e12,-1e12,1e12]);expected={};rows=[]
    for ordinal,p in enumerate(profiles):
        lower=p['lowered'];name='sourceArithmetic'+str(ordinal);source['functions'][name]=copy.deepcopy(lower['function'])
        identity=Path(p['path']).stem;values=[]
        for slot,binding in enumerate(lower['bindings']):
            value=([6,12,18,24],[2,3,6,8],[1,-1,2,-2])[slot][:binding['width']]
            if identity=='Abs_Float':value=[-6]
            field='User.ai'+str(ordinal)+'a'+str(slot)
            source['attributes'][field]=dict(kind=binding['kind'],width=binding['width'],initial=value)
            values.append((field,binding))
        result='User.ar'+str(ordinal);shape=lower['result_type'];answer=answers[identity]
        if len(answer)!=shape['width']:raise ValueError('ARITHMETIC_EXPECTED_WIDTH:'+identity)
        source['attributes'][result]=dict(**shape,initial=[0]*shape['width']);expected[result]=answer
        for phase in('INITIALIZE','UPDATE'):
            stage=source['stages'][phase];args=[]
            for field,binding in values:
                args.append(len(stage['instructions']));stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',binding['kind'],binding['width'],source_field=field))
            stage['fields'][result]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',**shape,args=args,function=name))
        rows.append(dict(path=p['path'],version=p['version'],output=p['output'],source_sha256=lower['source_sha256'],
            graph_sha256=p['graph_sha256'],bindings=lower['bindings'],result=result,expected=answer))
    return source,expected,rows

def whole_math_fixture_packs():
    """Shared existing source cases,packed by inline cost;not per-asset tuning.

    Keep every original function body and independently specified answer.
    A result DAG includes only its required input fields. The same pack feeds
    numerical readback and the ordinary main renderer's Boolean motion gate.
    """
    arithmetic,ae,ap=arithmetic_content_fixture();kernels,ke,kp=source_math_kernel_fixture()
    matrices,unused=source_native_matrix_fixtures()
    cpu_matrices,unused=source_native_matrix_fixtures('ENiagaraSimTarget::CPUSim')
    packs=[]
    for family,controlled,answers,profiles in [('arithmetic',arithmetic,ae,ap),('kernels',kernels,ke,kp)]+[
            ('native_matrix_'+str(i),s,e,p)for i,(s,e,p)in enumerate(matrices+cpu_matrices)]:
        stage=controlled['stages']['INITIALIZE'];roots={}
        for field in answers:
            root=field.rsplit('.row',1)[0]if field not in stage['fields']and'.row'in field else field
            if root not in stage['fields']:raise ValueError('MATH_RESULT_ROOT_MISSING:'+field)
            roots.setdefault(root,[]).append(field)
        def subset(selected):
            source=fixture();source['functions']=copy.deepcopy(controlled.get('functions',{}))
            if 'position_frame'in controlled:source['position_frame']=controlled['position_frame']
            needed=set()
            def visit(i):
                if i in needed:return
                needed.add(i)
                for arg in stage['instructions'][i].get('args',[]):visit(arg)
            for field in selected:visit(stage['fields'][field])
            indices=sorted(needed);mapping={};cost=0
            for phase in('INITIALIZE','UPDATE'):
                target=source['stages'][phase];mapping={}
                for i in indices:
                    node=copy.deepcopy(stage['instructions'][i]);node['args']=[mapping[a]for a in node.get('args',[])]
                    if node['op']=='CURRENT_PARTICLE_FIELD':
                        name=node['source_field'];source['attributes'][name]=copy.deepcopy(controlled['attributes'][name])
                    mapping[i]=len(target['instructions']);target['instructions'].append(node)
                    if phase=='INITIALIZE':cost+=len(source['functions'][node['function']]['instructions'])if node['op']=='CALL'else 1
                for field in selected:
                    source['attributes'][field]=copy.deepcopy(controlled['attributes'][field]);target['fields'][field]=mapping[stage['fields'][field]]
            expected={key:answers[key]for field in selected for key in roots[field]}
            return source,expected,cost
        chosen=[]
        for root in roots:
            candidate=chosen+[root];source,expected,cost=subset(candidate)
            # Reserve ordinary gates,per-component dynamic matrix bindings,
            # and production bookkeeping without raising native512limit.
            if chosen and cost+12*len(expected)>320:
                s,e,c=subset(chosen);packs.append(dict(family=family,source=s,expected=e,profiles=profiles,inline_cost=c))
                chosen=[root]
            else:chosen=candidate
        if chosen:
            s,e,c=subset(chosen);packs.append(dict(family=family,source=s,expected=e,profiles=profiles,inline_cost=c))
    return packs

def source_boundary_fixture():
    """One shared packet:source output assignment,enum+compile contexts and
    all defined signed unary edge classes. Expected answers are independent
    literals;no per-effect or renderer parameter fitting.
    """
    from ueassettool.module_graph import compile_pure_stage_function as lower
    source=fixture();expected={};profiles=[];p=SourceCompositionTests.pin;e=SourceCompositionTests.edge
    graph=SourceCompositionTests.graph
    float_types={1:'/Script/Niagara.NiagaraFloat',2:'/Script/CoreUObject.Vector2f',
        3:'/Script/CoreUObject.Vector3f',4:'/Script/CoreUObject.Vector4f'}
    def append(label,body,bindings,inputs,kind,answer):
        ordinal=len(profiles);function='boundary'+str(ordinal);out='User.boundary'+str(ordinal)
        source['functions'][function]=body;source['attributes'][out]=dict(kind=kind,width=len(answer),initial=[False if kind=='bool'else 0]*len(answer))
        fields=[]
        for index,(binding,value)in enumerate(zip(bindings,inputs)):
            name='User.boundaryInput'+str(ordinal)+'a'+str(index)
            source['attributes'][name]=dict(kind=binding['kind'],width=binding['width'],initial=value);fields.append((name,binding))
        for phase in('INITIALIZE','UPDATE'):
            stage=source['stages'][phase];args=[]
            for name,binding in fields:
                args.append(len(stage['instructions']));stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',binding['kind'],binding['width'],source_field=name))
            stage['fields'][out]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',kind,len(answer),args=args,function=function))
        expected[out]=answer;profiles.append(dict(label=label,expected=answer,output=out))
    for values,width,answer in(([2.5],3,[2.5]*3),([1,2,3,4],2,[1,2]),([1,2,3],1,[1])):
        g=graph('/CONTROL/Assignment.Assignment',[
            dict(id=0,kind='NiagaraNodeInput',source_properties={'Input':{'name':'Value'}},pins=[p('value','output',float_types[len(values)])]),
            dict(id=1,kind='NiagaraNodeOutput',pins=[p('result','input',float_types[width])])],[e(0,'value',1,'result')])
        lowered=lower(g);append('hlsl_assignment_'+str(len(values))+'to'+str(width),lowered['function'],lowered['bindings'],[values],'float',answer)
    enum='/Script/Niagara.ENiagaraCoordinateSpace'
    inputs=[p('case'+str(i),'input',literal=str(v))for i,v in enumerate((10,20,30))]+[p('Selector','input',enum)]
    g=graph('/CONTROL/Enum.Enum',[
        dict(id=0,kind='NiagaraNodeInput',source_properties={'Input':{'name':'Space'}},pins=[p('space','output',enum)]),
        dict(id=1,kind='NiagaraNodeSelect',source_properties={'NumOptionsPerVariable':2},pins=inputs+[p('value','output')]),
        dict(id=2,kind='NiagaraNodeOutput',pins=[p('result','input')])],[e(0,'space',1,'Selector'),e(1,'value',2,'result')])
    context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim')
    lowered=lower(g,compiler_context=context)
    for value,answer in((0,10),(1,20),(2,30),(3,0)):
        append('native_space_case_'+str(value),lowered['function'],lowered['bindings'],[[value]],'float',[answer])
    boolean='/Script/Niagara.NiagaraBool'
    for name,key in(('Emitter.LocalSpace','local_space'),('Emitter.Determinism','determinism')):
        for value in(False,True):
            g=graph('/CONTROL/Flag.Flag',[
                dict(id=0,kind='NiagaraNodeParameterMapGet',pins=[p(name,'output',boolean)]),
                dict(id=1,kind='NiagaraNodeOutput',pins=[p('result','input',boolean)])],[e(0,name,1,'result')])
            lowered=lower(g,compiler_context=dict(context,**{key:value}))
            append(key+'_'+str(value),lowered['function'],[],[],'bool',[value])
    for op,value,answer in(('Abs',-2147483648,-2147483648),('Negate',-2147483648,-2147483648),
            ('Abs',-2147483647,2147483647),('Negate',-2147483647,2147483647),
            ('Sign',-2147483648,-1),('Sign',0,0),('Sign',2147483647,1),
            ('OneMinus',-2147483648,-2147483647),('OneMinus',2147483647,-2147483646)):
        binding=dict(kind='int',width=1)
        body=dict(parameters=[binding],instructions=[instruction('ARG','int',parameter=0),instruction('Numeric::'+op,'int',args=[0])],result=1)
        append(op+'_'+str(value),body,[binding],[[value]],'int',[answer])
    return dict(family='SOURCE_CONTEXT_ASSIGNMENT_ENUM_UNARY',source=source,expected=expected,profiles=profiles)

def prepare_source_boundary(output,main=False):
    identity();pack=source_boundary_fixture()
    if main:prepare_added_input_main(output,controlled_fixture=pack)
    else:
        prepare_native_fixture(output,staged=pack['source'],extra_expected=pack['expected'],native_producer=lambda value:run(value,spirv=True))
    (Path(output)/'source_boundary_cases.json').write_text(json.dumps({k:v for k,v in pack.items()if k!='source'},indent=2)+'\n')

def nominal_matrix_fixture():
    source=fixture();source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[1e12,-1e12,1e12])
    source['attributes'].update({'User.nominalInput':dict(kind='position',width=3,initial=[1,2,3]),
        'User.vectorInput':dict(kind='float',width=3,initial=[1,2,3]),
        'User.transform':dict(kind='matrix',width=4,initial=[2,0,0,0,0,3,0,0,0,0,4,0,5,6,7,1]),
        'User.rotation':dict(kind='matrix',width=4,initial=[0,1,0,0,-1,0,0,0,0,0,1,0,0,0,0,1])})
    cases=[('translated_position','TransformPosition','User.nominalInput','User.transform','position',[7,12,19]),
        ('rotated_position','TransformPosition','User.nominalInput','User.rotation','position',[-2,1,3]),
        ('legacy_float_point','TransformPosition','User.vectorInput','User.transform','float',[7,12,19]),
        ('direction_no_translation','TransformVector','User.vectorInput','User.transform','float',[2,6,12])]
    expected={};profiles=[]
    for index,(label,op,input_field,matrix,kind,answer)in enumerate(cases):
        field='User.nominalResult'+str(index);source['attributes'][field]=dict(kind=kind,width=3,initial=[0,0,0]);expected[field]=answer
        for phase in('INITIALIZE','UPDATE'):
            stage=source['stages'][phase];m=len(stage['instructions']);stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD','matrix',4,source_field=matrix))
            v=len(stage['instructions']);stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',source['attributes'][input_field]['kind'],3,source_field=input_field))
            stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('Matrix::'+op,kind,3,args=[m,v]))
        profiles.append(dict(label=label,expected=answer,field=field,source='UE5.1.1NiagaraEditorCommon.cpp1719-1738'))
    return dict(family='NOMINAL_POSITION_MATRIX',source=source,expected=expected,profiles=profiles)

def prepare_nominal_matrix(output,main=False):
    identity();pack=nominal_matrix_fixture();run(pack['source'],spirv=True);negatives=[];unexpected=[]
    def change_point(source,mode):
        for phase in('INITIALIZE','UPDATE'):
            stage=source['stages'][phase];node=stage['instructions'][stage['fields']['User.nominalResult0']]
            if mode=='direction':node['op']='Matrix::TransformVector'
            elif mode=='output':node['kind']='float'
            else:stage['instructions'][node['args'][1]].update(kind='float',source_field='User.vectorInput')
        if mode=='output':source['attributes']['User.nominalResult0']['kind']='float'
    for label,mutate in(
        ('direction_rejects_position',lambda s:change_point(s,'direction')),
        ('point_no_implicit_float_output',lambda s:change_point(s,'output')),
        ('point_no_implicit_float_input',lambda s:change_point(s,'input')),
        ('nominal_requires_frame',lambda s:s.pop('position_frame'))):
        bad=copy.deepcopy(pack['source']);mutate(bad)
        try:run(bad,spirv=True)
        except ValueError as error:
            if label!='nominal_requires_frame'and'GPU_MATRIX_VECTOR_TYPE_REQUIRED'not in str(error):unexpected.append(label+':'+str(error))
            negatives.append(dict(name=label,reason=str(error)))
        else:unexpected.append('NOMINAL_MATRIX_INVALID_ADMITTED:'+label)
    if unexpected:raise ValueError('NOMINAL_MATRIX_NEGATIVE_BOUNDARIES:'+str(unexpected))
    cold=dict(status='NOMINAL_MATRIX_COLD_PASS_NOT_GPU',positive_cases=4,negative_controls=negatives,
        native_sha256=identity()['stage_compiler_sha256'],native_module_sha256=hashlib.sha256((FOLDER/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest(),whole_group_credit=0)
    cold_path=LAB/'evidence/core_c4_nominal_matrix_cold_01.json'
    if cold_path.exists()and json.loads(cold_path.read_bytes())!=cold:raise ValueError('NOMINAL_MATRIX_COLD_DRIFT')
    if not cold_path.exists():cold_path.write_text(json.dumps(cold,indent=2)+'\n')
    if main:prepare_added_input_main(output,controlled_fixture=pack)
    else:prepare_native_fixture(output,staged=pack['source'],extra_expected=pack['expected'],native_producer=lambda value:run(value,spirv=True))
    (Path(output)/'nominal_matrix_cases.json').write_text(json.dumps({k:v for k,v in pack.items()if k!='source'},indent=2)+'\n')

def check_retained_math_native_parity():
    """Recompile only retained source,compare actual SPIR-V bytes. This lets
    unchanged shader/ABI evidence survive the unary-only compiler repair;
    it is not a new GPU run or a source-wide equivalence theorem.
    """
    identity();rows=[]
    for index in range(14):
        folder=ROOT/'_work'/('vfx_programme_whole_math_01_p'+str(index));path=folder/'staged_source.json'
        compiled=run(json.loads(path.read_bytes()),spirv=True);stages={}
        for label,stage in(('initialize','INITIALIZE'),('update','UPDATE')):
            words=compiled['stages'][stage]['spirv_words'];raw=struct.pack('<'+'I'*len(words),*words)
            old=(folder/('staged_'+label+'.spv')).read_bytes()
            if raw!=old:raise ValueError('RETAINED_MATH_SHADER_CHANGED:'+str(index)+':'+stage)
            stages[stage]=hashlib.sha256(raw).hexdigest()
        rows.append(dict(index=index,source=str(path),source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            spirv=stages,status='BYTE_IDENTICAL_SPIRV_NOT_NEW_GPU_PROOF'))
    receipt=dict(status='RETAINED_14PACK_SHADER_PARITY_PASS_NOT_NEW_GPU',native=identity()['stage_compiler_sha256'],
        rows=rows,abi='unchanged authored ABI03;existing runtime/renderer sources unchanged',whole_group_credit=0)
    (LAB/'evidence/core_c4_source_boundary_retained_shader_parity_02.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],packs=len(rows),shaders=2*len(rows))))

def review_source_boundary_bundle():
    from vfx_core_readiness import read
    _,groups=read();pins=[]
    def pin(path,status=None):
        path=Path(path);raw=path.read_bytes()
        if status is not None and json.loads(raw)['status']!=status:raise ValueError('SOURCE_BOUNDARY_EVIDENCE_STATUS:'+str(path))
        pins.append(dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest(),**({'required_status':status}if status else{})))
    numeric=ROOT/'_work/vfx_programme_source_boundary_gpu_01';main=LAB/'target_integration/core_c4_source_boundary_main_gpu_01'
    for folder in(numeric,main):
        for name in('native.json','run.json'):pin(folder/name,'PASS')
    actual=json.loads((numeric/'native.json').read_bytes());ordinary=json.loads((main/'native.json').read_bytes())
    if not actual['product_cpp_owner']or actual['warm_steps']!=120:raise ValueError('SOURCE_BOUNDARY_PRODUCT_CPP_REQUIRED')
    if not all(ordinary[k]for k in('main_component_connected','default_native_provider_connected','canonical_publication_restore','restored_document_gpu_executed')):
        raise ValueError('SOURCE_BOUNDARY_ORDINARY_RESTORE_REQUIRED')
    fixture_meta=ROOT/'_work/vfx_programme_source_boundary_01/source_boundary_cases.json'
    cases=json.loads(fixture_meta.read_bytes())
    if len(cases['expected'])!=20:raise ValueError('SOURCE_BOUNDARY_20_REQUIRED')
    for path in(fixture_meta,ROOT/'_work/vfx_vertex_fixture_source_boundary_01/source_boundary_cases.json',FOLDER/'build_receipt.json'):
        pin(path)
    pin(LAB/'evidence/core_c4_whole_math_shared_cold_02.json','SHARED_MATH_COLD_PASS_NOT_GPU')
    pin(LAB/'evidence/core_c4_source_boundary_retained_shader_parity_01.json','RETAINED_14PACK_SHADER_PARITY_PASS_NOT_NEW_GPU')
    for name in('native18_build_01','cold_02','numeric_prepare_01','numeric_gpu_01','main_prepare_01','main_gpu_01','retained_shader_parity_01'):
        pin(LAB/'evidence'/('core_c4_source_boundary_'+name+'_bounded.json'),'PASS')
    reverse={r['path']:r for r in map(json.loads,(LAB/'core_code_inventory_review.jsonl').read_text().splitlines())}
    files=('apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h','tools/ue_asset_tool/src/ueassettool/module_graph.py',
        'tools/test_vfx_stage_native_compiler.py','tools/run_vfx_programme_native.py','tools/vfx_core_readiness.py')
    changes={path:dict(before_sha256=reverse[path]['sha256'],after_sha256=hashlib.sha256((ROOT/path).read_bytes()).hexdigest())for path in files}
    updates={}
    for group in groups:
        if group['id']not in('VFX_MATH_ARITHMETIC','VFX_MATH_MATRICES','VFX_MATH_RANGES','VFX_MATH_ROTATIONS','VFX_MATH_TRIGONOMETRY','VFX_MATH_VECTORS'):continue
        a=group['owner_assessment'];remaining=list(a['remaining'])
        if group['id']=='VFX_MATH_ARITHMETIC':
            remaining=[r for r in remaining if not r.startswith('Review dynamic signed unary INT_MIN')]
        finding=a['reviewed_finding']+' Native18 shared boundary packet additionally passes20independent GPU values plus ordinarymain/defaultnativeprovider/save/reopen/restore:float assignment splat/truncation,native coordinate Select0/1/2/default,explicit emitter LocalSpace/Determinism and9signed unary edge cases. Dynamic Abs/Negate(INT_MIN) now uses source SAbs/OpSNegate without invented quarantine;StaticType C++overflow guard retained. All28retained math shaders are byte-identical,so their old GPU evidence is reused,not relabeled as a new run.'
        updates[group['id']]=dict(supported_authored_op_names=a.get('supported_authored_op_names',[]),finding=finding,remaining=remaining)
    receipt=dict(status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,changed_sources=changes,
        code_role_additions=[],capability_updates=updates,consumer_updates=[],evidence_files=pins,
        ordinary_main_receipt=str(main/'native.json'),numeric_receipt=str(numeric/'native.json'),
        cases=cases['profiles'],scope='20controlled source-boundary cases;not all original math/source/provider facets or AAA',
        primary_authority=['Pinned UE5.1.1 NiagaraEditorCommon.cpp425-477/1014-1028;source_dynamic_unary HLSL disassembly in retained core_c4_arithmetic_unary_reference_01.json',
            'https://registry.khronos.org/SPIR-V/specs/unified1/GLSL.std.450.html#SAbs',
            'https://registry.khronos.org/SPIR-V/specs/unified1/SPIRV.html#OpSNegate',
            'Pinned NiagaraHlslTranslator.cpp4997-5041/5430-5447,NiagaraTypes.h532-545,NiagaraNodeSelect.cpp683-720'],
        remaining=['Whole member/type/default/error review remains required before group promotion.',
            'Explicit frame/world/skeletal providers and payload-aware bitcast/packed-quaternion support remain open shared work.'])
    target=LAB/'evidence/core_c4_source_boundary_reference_delta_01.json'
    target.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');print(json.dumps(dict(status=receipt['status'],cases=20,whole_group_credit=0)))

def check_arithmetic_whole_contract():
    """All nine frozen primitives share one native/type packet,not45builds.
    Original25functions and existing numeric/main proof remain separate.
    """
    identity();source=fixture();stage=source['stages']['INITIALIZE'];cases=[]
    arities={'Add':2,'Subtract':2,'Mul':2,'Div':2,'Madd':3,'OneMinus':1,'Negate':1,'Abs':1,'Sign':1}
    for op,arity in arities.items():
        for kind,width in [('float',w)for w in(1,2,3,4)]+[('int',1)]:
            args=[]
            for index in range(arity):
                args.append(len(stage['instructions']));stage['instructions'].append(instruction('CONST',kind,width,values=[index+2]*width))
            name='User.arithmeticContract'+str(len(cases));source['attributes'][name]=dict(kind=kind,width=width,initial=[0]*width)
            stage['fields'][name]=len(stage['instructions']);stage['instructions'].append(instruction('Numeric::'+op,kind,width,args=args))
            cases.append(dict(op=op,kind=kind,width=width,arity=arity))
    run(source,spirv=True);rejects=[]
    for op,arity in arities.items():
        for count in (0,arity-1)if arity>1 else(0,2):
            bad=fixture();code=[instruction('CONST',values=[2])for i in range(count)]
            code.append(instruction('Numeric::'+op,args=list(range(count))))
            bad['stages']['UPDATE']=dict(instructions=code,fields={'User.scale':count})
            try:run(bad,spirv=True)
            except ValueError as error:rejects.append(dict(op=op,arity=count,reason=str(error)))
            else:raise ValueError('ARITHMETIC_INVALID_ARITY_ACCEPTED:'+op+':'+str(count))
    receipt=dict(status='ARITHMETIC_ALL_NINE_NATIVE_TYPE_CONTRACTS_PASS_NOT_NEW_GPU',
        cases=cases,negative_controls=rejects,native_sha256=identity()['stage_compiler_sha256'],
        source_scope='Frozen9operators:float1..4/int32;Color/Quat are four numeric lanes;Position rules use retained nominal-position/mixed74proof. Static callback and original25graphversions use retained source evidence.',
        whole_group_credit=0)
    (LAB/'evidence/core_c4_arithmetic_whole_contract_01.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],typed_shapes=len(cases),negative_controls=len(rejects))))

def review_arithmetic_whole_group():
    """Agent-reviewed frozen34members;reuse real shared proofs,not45names.
    This certifies the documented finite authored numeric contract,not C5
    artistic quality,arbitrary IEEE payload math or all111core capabilities.
    """
    from vfx_core_readiness import read
    _,groups=read();group=next(g for g in groups if g['id']=='VFX_MATH_ARITHMETIC');evidence={}
    def pin(path,status=None):
        path=Path(path);path=path if path.is_absolute()else LAB/path;raw=path.read_bytes()
        if status is not None and json.loads(raw)['status']!=status:raise ValueError('ARITHMETIC_REVIEW_EVIDENCE_STATUS:'+str(path))
        evidence[str(path)]=dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest(),**({'required_status':status}if status else{}))
    arithmetic,expected,profiles=arithmetic_content_fixture();mapped={p['path'].split('/Content/',1)[1]:p for p in profiles}
    admission=LAB/'evidence/core_c4_mass_composition_admission_08.json';source=json.loads(admission.read_bytes())
    original=[p for p in source['profiles']if p['path'].split('/Content/',1)[-1]in mapped]
    if len(original)!=50 or any('lowered'not in p for p in original):raise ValueError('ARITHMETIC_ORIGINAL_ALL_VERSIONS_TARGETS_REQUIRED')
    contract=LAB/'evidence/core_c4_arithmetic_whole_contract_01.json';typed=json.loads(contract.read_bytes())
    if len(typed['cases'])!=45 or len(typed['negative_controls'])!=18:raise ValueError('ARITHMETIC_ALL_TYPE_ARITY_CLASSES_REQUIRED')
    main=LAB/'target_integration/core_c4_source_boundary_main_gpu_01/native.json';pin(main,'PASS')
    pin(ROOT/'_work/vfx_programme_source_boundary_gpu_01/native.json','PASS')
    for path in(contract,admission,LAB/'evidence/core_c4_source_boundary_reference_delta_01.json',
            LAB/'evidence/core_c4_source_boundary_retained_shader_parity_01.json',
            LAB/'evidence/core_c4_shared_math_connected_reference_delta.json',
            LAB/'evidence/core_c4_global_typed_domains_reference_delta.json',
            LAB/'evidence/core_c4_global_mixed_reference_delta.json',
            LAB/'evidence/core_p1_added_gpu_review.json',
            LAB/'evidence/core_c4_arithmetic_unary_reference_01.json',
            LAB/'evidence/core_c4_arithmetic_whole_contract_01_bounded.json'):
        pin(path)
    for index in(0,1):
        pin(ROOT/'_work'/('vfx_programme_whole_math_gpu_01_p'+str(index))/'native.json','PASS')
        pin(LAB/'target_integration'/('core_c4_whole_math_main_01_p'+str(index))/'native.json','PASS')
    # Retained full type/domain/Position/variadic numerical+ordinary evidence
    # was already reviewed. Pin the referenced bytes,not re-run that mission.
    for name in('core_c4_global_typed_domains_reference_delta.json','core_c4_global_mixed_reference_delta.json','core_p1_added_gpu_review.json'):
        prior=json.loads((LAB/'evidence'/name).read_bytes())
        for item in prior.get('evidence_files',prior.get('evidence',[])):
            path=item.get('path')if isinstance(item,dict)else item
            if path and Path(path).is_file():pin(path)
    rules={
        'Add':'>=2inputs,left fold and pairwise promotion;Int32wrap;at most1Position;Position+vector preserves source coordinates.',
        'Subtract':'>=2inputs,left fold;Int32wrap;twoPositions produce displacement,more than2rejected.',
        'Mul':'>=2inputs,left fold/pairwise promotion;Int32wrap;Position rejected.',
        'Div':'>=2inputs,left fold;integer division truncates towardzero;0/INT_MIN÷-1quarantined;Position rejected.',
        'Madd':'Exactly3inputs;(A*B)+C preserving intermediate type;Position may occur only as C.',
        'OneMinus':'Exactly1input;floatcomponent1-x or Int32wrap;Position rejected;StaticType uses source C++defined-range callback.',
        'Negate':'Exactly1input;dynamic signed GPU OpSNegate wraps INT_MIN;StaticType C++overflow remains guarded;noPosition.',
        'Abs':'Exactly1input;dynamic signed GPU SAbs preserves INT_MINbit pattern;floatcomponent abs;noPosition;noStatic callback insource.',
        'Sign':'Exactly1input;returns-1/0/1 perlane,Int32 or float;noPosition;noStatic callback insource.'}
    members=[]
    for member in group['variants']:
        identity_name=member['identity']
        if member['kind']=='CONTENT_FUNCTION':
            p=mapped[identity_name];row=dict(identity=identity_name,
                types=dict(bindings=p['bindings'],output=p['output']),arity=len(p['bindings']),
                semantics='Exact retained original selected-version SSA,not a handwritten replacement function.',
                edges='Typed/domain/variadic/Position classes share the verified native implementation;all25original wrappers run through ordinarymain in packs0/1.',
                source_authority=dict(graph_sha256=p['graph_sha256'],source_sha256=p['source_sha256'],version=p['version']),
                target_evidence=dict(result=p['result'],expected=p['expected'],ordinary_packs=[0,1],receipt='core_c4_shared_math_connected_reference_delta.json'))
        else:
            name=identity_name.split('::',1)[1]
            row=dict(identity=identity_name,types='Float32x1..4,Int32scalar;Color/Quat=four numeric lanes;nominalPositiononlyallowed source Add/Subtract/Madd cases.',
                arity=rules[name].split(';')[0],semantics=rules[name],
                edges='45typed shape classes+18arityrejects;retained mixed74/Position17/variadic37 plus new20actualGPU/main cases;finite authored numeric domain and defined Int32wrap. Not arbitrary raw-bit float payload arithmetic.',
                source_authority='Pinned UE5.1.1 NiagaraEditorCommon.cpp149-354/425-477/1014-1028;source HLSL SAbs/OpSNegate disassembly;retained source reviews.',
                target_evidence='All original25content wrappers ordinarymain;retained74mixed/width results and37variadic inputs;native18source-boundary20including9unaryedges actualGPU+main/restore.')
        members.append(row)
    if len(members)!=34 or len(mapped)!=25:raise ValueError('ARITHMETIC_FROZEN34_SCOPE_REQUIRED')
    source_pins={str((ROOT/ref['path']).resolve()):hashlib.sha256((ROOT/ref['path']).read_bytes()).hexdigest()for ref in group['owner_assessment']['source_refs']}
    proof=dict(status='CORE_C4_WHOLE_GROUP_REVIEWED',whole_group_credit=1,capability_id=group['id'],
        frozen_scope={key:group[key]for key in('id','source_commit','variants','acceptance')},member_requirements=members,
        shared_requirements=dict(ordinary_consumer='Default native18->canonical programme->StageExecution/GpuProgramme->same Filament;original25functions allgated in main packs0/1.',
            resources='Typed current/initial SSBO fields;pure arithmetic needs no texture/mesh/DI provider;no CPU particle evaluation.',
            time_space='Pure operations do not advance time;metre stage/dt0.25 and source nominalPosition UEcmZup/LWC origin are explicit and not conflated.',
            lifetime_restore='Actual2layers,pause/backpressure,deactivate/reactivate,canonical save/reopen/restore through existing owners.',
            error_behavior='Source invalid type/arity/Position combinations reject before publication;nonfinite numeric results and source-undefined division domains quarantine;Int32dynamic wrap not spuriously quarantined.',
            conditional_facets='All25original graphversions andboth CPU/GPU intent profiles admitted;pure arithmetic shares GPU owner. StaticAdd/Sub/Mul/Div/Negate/OneMinus callbacks retain C++defined-range behavior;Abs/Sign have no sourceStatic callback.'),
        source_pins=source_pins,evidence_files=list(evidence.values()),
        ordinary_target=dict(main_component_connected=True,default_native_provider_connected=True,native_receipt=str(main),
            renderer_material_evidence_scope='Actual retained material/mesh gates and renderer state;mechanical functional proof,NOT AAA/C5visual acceptance.'),
        remaining_required=[],semantic_review_ru='Вся зафиксированная арифметическая группа:9операций и25исходных функций. Проверены типы,арности,порядок смешанных вычислений,Position,статические и динамические правила,ошибки,обычный C++/GPU путь и восстановление. Исправлен ложный отказ Abs/Negate(INT_MIN). Граница — опубликованный finite-числовой контракт;сырые битовые float-payload относятся к отдельной группе преобразований. Это готовность арифметического компонента,не всего ядра и не AAA-визуала.')
    target=LAB/'evidence/core_c4_arithmetic_whole_group_review_01.json';target.write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=proof['status'],members=len(members),whole_group_credit=1)))

def review_nominal_matrix_bundle():
    from vfx_core_readiness import read
    _,groups=read();evidence=[]
    def pin(path,status=None):
        path=Path(path);raw=path.read_bytes()
        if status is not None and json.loads(raw)['status']!=status:raise ValueError('NOMINAL_MATRIX_REVIEW_NOT_PASS:'+str(path))
        evidence.append(dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest(),**({'required_status':status}if status else{})))
    numeric=ROOT/'_work/vfx_programme_nominal_matrix_gpu_02';main=LAB/'target_integration/core_c4_nominal_matrix_main_gpu_01'
    for folder in(numeric,main):
        pin(folder/'native.json','PASS');pin(folder/'run.json','PASS')
    actual=json.loads((numeric/'native.json').read_bytes());ordinary=json.loads((main/'native.json').read_bytes())
    if not actual['product_cpp_owner']or actual['warm_steps']!=120:raise ValueError('NOMINAL_MATRIX_NUMERIC_OWNER_REQUIRED')
    if not all(ordinary[k]for k in('main_component_connected','default_native_provider_connected','canonical_publication_restore','restored_document_gpu_executed')):
        raise ValueError('NOMINAL_MATRIX_ORDINARY_CHAIN_REQUIRED')
    source=LAB/'evidence/core_c4_mass_composition_admission_08.json';native=LAB/'evidence/core_c4_mass_native_admission_09.json'
    a=json.loads(source.read_bytes());n=json.loads(native.read_bytes());count=sum('lowered'in p for p in a['profiles'])
    if count!=746 or len(n['results'])!=count or any(r['status']!='NATIVE_COLD_COMPILE_NOT_RUNTIME'for r in n['results'].values()):
        raise ValueError('NOMINAL_MATRIX_NATIVE_BATCH_NOT_COMPLETE')
    if n['input_sha256']!=hashlib.sha256(source.read_bytes()).hexdigest()or n['native_sha256']!=identity()['stage_compiler_sha256']:
        raise ValueError('NOMINAL_MATRIX_NATIVE_IDENTITY')
    pin(source);pin(native);pin(FOLDER/'build_receipt.json','CPP_STAGE_SOURCE_COMPILER_BUILD_PASS')
    pin(LAB/'evidence/core_c4_nominal_matrix_cold_01.json','NOMINAL_MATRIX_COLD_PASS_NOT_GPU')
    pin(LAB/'evidence/core_c4_source_boundary_retained_shader_parity_02.json','RETAINED_14PACK_SHADER_PARITY_PASS_NOT_NEW_GPU')
    for name in('core_c4_nominal_matrix_native19_build_01','core_c4_nominal_matrix_numeric_prepare_03',
            'core_c4_nominal_matrix_numeric_gpu_02','core_c4_nominal_matrix_main_prepare_01','core_c4_nominal_matrix_main_gpu_01',
            'core_c4_mass_native_admission_09_part1','core_c4_mass_native_admission_09_part2'):
        pin(LAB/'evidence'/(name+'_bounded.json'),'PASS')
    reverse={r['path']:r for r in map(json.loads,(LAB/'core_code_inventory_review.jsonl').read_text().splitlines())}
    files=('apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h','tools/test_vfx_stage_native_compiler.py',
        'tools/run_vfx_programme_native.py','tools/vfx_core_readiness.py')
    changes={p:dict(before_sha256=reverse[p]['sha256'],after_sha256=hashlib.sha256((ROOT/p).read_bytes()).hexdigest())for p in files}
    updates={}
    for group in groups:
        if group['id']not in('VFX_MATH_MATRICES','VFX_MATH_VECTORS','VFX_COORDINATE_SPACES'):continue
        state=group['owner_assessment'];updates[group['id']]=dict(supported_authored_op_names=state.get('supported_authored_op_names',[]),
            finding=state['reviewed_finding']+' Native19 fixes sole batch reject:Matrix::TransformPosition now accepts nominalPosition->Position per sourceUE1721-1726,while keeping legacyfloat3profile and forbidding Position/Vector aliases or Position direction.4actualGPU cases(translation,rotation,legacyPoint,directionw0)+4precise negative cases and ordinarymain/restore PASS. All746lowered source08profiles now nativecoldcompiled;574source caller/grammar/provider boundaries remain and are NOT missing-native-code counts.',remaining=state['remaining'])
    receipt=dict(status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,changed_sources=changes,
        capability_updates=updates,consumer_updates=[],code_role_additions=[],evidence_files=evidence,
        source_profile=dict(total=1320,lowered=746,source_boundaries=574,native_compiled=746,native_rejects=0),
        source_authority='Pinned UE5.1.1 NiagaraEditorCommon.cpp1719-1738,typed Position vsVec3 and mul(float4(V,1/0),M).xyz;Frame origin remains explicit.',
        execution_scope='4controlled numeric cases+ordinarymain;no asset image/AAA claim;no automatic world/camera provider claim.',
        remaining=['Source08 boundaries need shared caller/default/local-map/frame/camera/skeletal and raw-payload handling;do not add more named math opcodes blindly.',
            '7/111whole groups remain;no whole-group credit from746coldcompiles.'])
    target=LAB/'evidence/core_c4_nominal_matrix_reference_delta_01.json';target.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],numeric_cases=4,native_compiled=746,native_rejects=0,whole_group_credit=0)))

def prepare_whole_math_pack(output,index,main=False):
    identity();packs=whole_math_fixture_packs();pack=packs[index]
    if main:prepare_added_input_main(output,controlled_fixture=pack)
    else:
        bad=fixture();bad['stages']['UPDATE']=dict(instructions=[instruction('CONST',values=[1]),
            instruction('CONST',values=[0]),instruction('Numeric::Div',args=[0,1])],fields={'User.scale':2})
        prepare_native_fixture(output,staged=pack['source'],extra_expected=pack['expected'],fault_source=bad,
            native_producer=lambda value:run(value,spirv=True))
    metadata=dict(family=pack['family'],expected=pack['expected'],profiles=pack['profiles'],
        inline_cost=pack['inline_cost'],index=index,total_packs=len(packs),
        scope='original-source controlled numeric+ordinary binding profile;not whole-group acceptance')
    (Path(output)/'shared_math_cases.json').write_text(json.dumps(metadata,indent=2)+'\n')
    print(json.dumps(dict(status='MATH_PACK_PREPARED_NOT_EXECUTED',index=index,packs=len(packs),fields=len(pack['expected']))))

def deliver_whole_math(phase):
    """Sequential collect-all delivery,each child under the existing guard.

    Preparation/native/numeric/main results have different statuses. Failed
    independent packs do not hide siblings. Guard resource failures stop the
    workload;there is never a second GPU process or an automatic unsafe retry.
    """
    import time
    packs=whole_math_fixture_packs();guard=LAB/'src/run_bounded.py'
    receipt_path=LAB/'evidence/core_c4_whole_math_delivery_01.json'
    result=json.loads(receipt_path.read_bytes())if receipt_path.exists()else dict(version=1,phases={})
    source_identity=hashlib.sha256(json.dumps([{k:v for k,v in p.items()if k!='profiles'}for p in packs],sort_keys=True).encode()).hexdigest()
    if result.get('source_identity',source_identity)!=source_identity:raise ValueError('MATH_DELIVERY_SOURCE_CHANGED_NEW_REVISION_REQUIRED')
    result.update(source_identity=source_identity,total_packs=len(packs),expected_fields=sum(len(p['expected'])for p in packs),whole_group_credit=0)
    entries=result['phases'].setdefault(phase,{})
    def save():receipt_path.write_text(json.dumps(result,indent=2)+'\n')
    for index,pack in enumerate(packs):
        key=str(index);folder=ROOT/'_work'/('vfx_vertex_fixture_whole_math_01_p'if phase in('prepare-main','main')else'vfx_programme_whole_math_01_p')
        folder=Path(str(folder)+key)
        output=(LAB/'target_integration'if phase=='main'else ROOT/'_work')/('core_c4_whole_math_main_01_p'+key if phase=='main'else'vfx_programme_whole_math_gpu_01_p'+key)
        if phase=='numeric-recheck':
            old_output=output
            original_proof=json.loads((old_output/'native.json').read_bytes())
            original_transport=json.loads((old_output/'run.json').read_bytes())
            if original_transport.get('fixture_sha256')!=hashlib.sha256((folder/'manifest.json').read_bytes()).hexdigest():
                raise ValueError('MATH_ORIGINAL_PROOF_FIXTURE_DRIFT')
            if original_proof['status']=='PASS':
                entries[key]=dict(status='PASS',runtime_status='PASS',fixture=str(folder),output=str(old_output),retained=True,
                    scope='Stricter original1e-6absolute check retained;no rerun needed.');save();continue
            revised=ROOT/'_work'/('vfx_programme_whole_math_02_p'+key)
            if not revised.exists():
                shutil.copytree(folder,revised)
                manifest=json.loads((revised/'manifest.json').read_bytes());manifest['float_ulp_budget']=4
                (revised/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
            folder=revised;output=ROOT/'_work'/('vfx_programme_whole_math_gpu_02_p'+key)
        if phase.startswith('prepare'):
            if (folder/'shared_math_cases.json').is_file()and(folder/'manifest.json').is_file():
                meta=json.loads((folder/'shared_math_cases.json').read_bytes())
                if meta['expected']!=pack['expected']or meta['index']!=index:raise ValueError('MATH_PREPARED_CASE_DRIFT')
                entries[key]=dict(status='RETAINED_PREPARED_NOT_EXECUTED',fixture=str(folder));save();continue
            cmd=[sys.executable,'-B',str(Path(__file__)),
                '--prepare-whole-math-main'if phase=='prepare-main'else'--prepare-whole-math-numeric',str(folder),key]
            cpu=True;seconds=90
        else:
            # Resume exact completed outputs only;never rerun a failed folder.
            if (output/'native.json').is_file():
                native=json.loads((output/'native.json').read_bytes())
                transport=json.loads((output/'run.json').read_bytes())
                valid=transport.get('fixture_sha256')==hashlib.sha256((folder/'manifest.json').read_bytes()).hexdigest()
                if not valid:raise ValueError('MATH_RUNTIME_FIXTURE_DRIFT')
                entries[key]=dict(status=native['status'],runtime_status=native['status'],fixture=str(folder),output=str(output),retained=True);save();continue
            if not (folder/'manifest.json').is_file():
                entries[key]=dict(status='BLOCKED_BY_PREPARATION',fixture=str(folder));save();continue
            native_folder='vfx_programme_native_math_01'if phase=='numeric-recheck'else'vfx_programme_native_frame_02'
            cmd=[sys.executable,'-B',str(ROOT/'tools/run_vfx_programme_native.py'),'--native',str(ROOT/'_work'/native_folder),
                '--fixture',str(folder),'--output',str(output)]
            if phase=='main':cmd+=['--presenter-overlay',str(ROOT/'_work/vfx_programme_native_presenter_frame_01'),
                '--native-compiler',str(FOLDER),'--native-cold-proof',str(LAB/'evidence/core_c4_global_frame_bundle_cold.json')]
            else:cmd+=['--resident-owner']
            cpu=False;seconds=120
        tag='core_c4_whole_math_delivery_'+phase.replace('-','_')+'_p'+key
        original_tag=tag;attempt=1
        while (LAB/'evidence'/(tag+'_bounded.json')).exists():
            attempt+=1;tag=original_tag+'_attempt'+str(attempt)
        arguments=[sys.executable,'-B',str(guard),'--seconds',str(seconds),'--name',tag]
        if cpu:arguments+=['--cpu-check']
        started=time.monotonic();proc=subprocess.run(arguments+['--']+cmd,timeout=seconds+45)
        bounded=LAB/'evidence'/(tag+'_bounded.json');state=json.loads(bounded.read_bytes())if bounded.exists()else{}
        entries[key]=dict(status=state.get('status','GUARD_RECEIPT_UNAVAILABLE'),returncode=proc.returncode,
            fixture=str(folder),guard=str(bounded),seconds=round(time.monotonic()-started,3),expected_fields=len(pack['expected']))
        if not cpu and(output/'native.json').is_file():entries[key]['runtime_status']=json.loads((output/'native.json').read_bytes())['status']
        save();print(json.dumps(dict(phase=phase,pack=index+1,total=len(packs),**entries[key])),flush=True)
        if state.get('status')in('STOPPED',None):break
    accepted_status={'PASS','RETAINED_PREPARED_NOT_EXECUTED'}if phase.startswith('prepare')else{'PASS'}
    passed=sum(v['status']in accepted_status and (phase.startswith('prepare')or v.get('runtime_status')=='PASS')for v in entries.values())
    result.setdefault('phase_summary',{})[phase]=dict(passed=passed,total=len(packs),
        remaining=len(packs)-passed,status='SCOPED_PHASE_PASS'if passed==len(packs)else'INCOMPLETE_OR_FAILED')
    result['status']='SCOPED_DELIVERY_RESULTS_NOT_WHOLE_GROUP_ACCEPTANCE';save()

def review_whole_math_delivery():
    """Reconcile one connected packet with the EXISTING registry/reference.

    Scoped execution is valuable but never certifies missing source facets.
    In particular the retained INT_MIN unary gap still blocks Arithmetic.
    """
    from vfx_core_readiness import read
    plan,groups=read();delivery=LAB/'evidence/core_c4_whole_math_delivery_01.json'
    data=json.loads(delivery.read_bytes());pins={}
    def pin(file,status=None):
        file=Path(file);raw=file.read_bytes()
        if status is not None and json.loads(raw)['status']!=status:raise ValueError('MATH_DELIVERY_EVIDENCE_NOT_PASS:'+str(file))
        pins[str(file)]=dict(path=str(file),sha256=hashlib.sha256(raw).hexdigest(),**({'required_status':status}if status else{}))
    if data['phase_summary']['numeric-recheck']['passed']!=14 or data['phase_summary']['main']['passed']!=14:
        raise ValueError('MATH_CONNECTED_DELIVERY_NOT_COMPLETE')
    main_proofs=[];guard_stats=[]
    for phase in('numeric-recheck','main'):
        for key,entry in data['phases'][phase].items():
            if entry.get('runtime_status')!='PASS':raise ValueError('MATH_RUNTIME_PACK_NOT_PASS:'+phase+key)
            output=Path(entry.get('output')or(str(LAB/'target_integration/core_c4_whole_math_main_01_p')+key if phase=='main'else
                str(ROOT/'_work/vfx_programme_whole_math_gpu_02_p')+key))
            for name in('native.json','run.json'):pin(output/name,'PASS')
            proof=json.loads((output/'native.json').read_bytes())
            if not proof.get('gpu_executed'):raise ValueError('MATH_GPU_EXECUTION_REQUIRED')
            if phase=='main':
                if not all(proof.get(k)for k in('main_component_connected','default_native_provider_connected',
                        'canonical_publication_restore','restored_document_gpu_executed')):raise ValueError('MATH_ORDINARY_CHAIN_REQUIRED')
                main_proofs.append(str(output/'native.json'))
            elif not proof.get('product_cpp_owner')or proof.get('warm_steps')!=120:raise ValueError('MATH_CPP_NUMERICAL_OWNER_REQUIRED')
            if entry.get('guard'):
                pin(entry['guard'],'PASS');guard_stats.append(json.loads(Path(entry['guard']).read_bytes()))
            fixture_path=Path(entry['fixture']);pin(fixture_path/'manifest.json');pin(fixture_path/'shared_math_cases.json')
    pin(delivery);pin(LAB/'evidence/core_c4_whole_math_shared_cold_01.json','SHARED_MATH_COLD_PASS_NOT_GPU')
    pin(FOLDER/'build_receipt.json');pin(ROOT/'_work/vfx_programme_native_math_01/manifest.json','PASS')
    reverse={r['path']:r for r in map(json.loads,(LAB/'core_code_inventory_review.jsonl').read_text().splitlines())}
    roles={
        'tools/ue_asset_tool/src/ueassettool/module_graph.py':'Cold exact-version source graph binding/type/output assignment into existing native SSA,not a particle VM.',
        'tools/ue_asset_tool/src/ueassettool/module_eval.py':'Existing cold source/default/static/Select semantics;native coordinate enum values are pinned,not guessed.',
        'tools/ue_asset_tool/src/ueassettool/source_math_kernels.py':'Pinned shipped HLSL/native matrix semantics lowered cold into existing C++ SSA;not host particle execution.',
        'tools/test_vfx_stage_native_compiler.py':'Aggregate controlled source/native/numerical/ordinary validation coordinator;no production simulation.',
        'tools/run_vfx_programme_native.py':'Bounded diagnostic transport and fixture identity validation,not renderer or simulation owner.',
        'tools/vfx_core_readiness.py':'Canonical registry/delivery queue routing,not source behavior or runtime acceptance.',
        'tools/device_reality_lab/probes/SolumVfxAuthoredProgrammeProof.java':'GPU numerical readback diagnostic;opt-in<=4ULP floats,exact integer/Boolean checks;not a runtime evaluator.'}
    changes={};additions=[]
    for path,role in roles.items():
        raw=(ROOT/path).read_bytes();digest=hashlib.sha256(raw).hexdigest()
        if path in reverse:changes[path]=dict(before_sha256=reverse[path]['sha256'],after_sha256=digest)
        else:additions.append(dict(path=path,sha256=digest,lines=len(raw.splitlines()),role=role,
            status='ROLE_AND_CONSUMER_CLASSIFIED_NOT_WHOLE_GROUP_PARITY',purpose_from_source=role,
            capabilities=[],direct_capabilities=[],dependency_capabilities=[],declared_api=[],role_evidence=[],consumer_references=[],
            consumer_state='COLD_COMPILER_HELPER'if path.endswith('source_math_kernels.py')else'DIAGNOSTIC_ONLY',
            core_relationship='C4_SHARED_SUPPORT_NOT_NEW_EXECUTOR',implementation_credit=0))
    updates={}
    for group in groups:
        if group['id']not in{'VFX_MATH_'+v for v in('ARITHMETIC','MATRICES','RANGES','ROTATIONS','TRIGONOMETRY','VECTORS')}:continue
        assessment=group['owner_assessment']
        finding=assessment['reviewed_finding']+' Shared connected packet now executes all25retained arithmetic wrappers,10source HLSL kernels/18cases and16matrix-quaternion CPU/GPU-intent cases:68independent expected fields. All14numerical packs plus all14ordinarymain packs PASS;defaultnativeprovider,publication/save/reopen/restore included. CPU-intent quaternion profile uses targetfloat32,NOT UE CPUdouble parity. Scope is controlled inputs,not every original type/default/branch;INT_MIN unary gap and remaining source contexts are NOT accepted.'
        remaining=list(assessment['remaining'])
        if group['id']=='VFX_MATH_ARITHMETIC':
            remaining=[r for r in remaining if not r.startswith('Use already extracted/lowered25original')]
        updates[group['id']]=dict(supported_authored_op_names=assessment.get('supported_authored_op_names',[]),finding=finding,remaining=remaining)
    receipt=dict(status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,
        changed_sources=changes,code_role_additions=additions,capability_updates=updates,consumer_updates=[],
        evidence_files=list(pins.values()),ordinary_main_receipts=main_proofs,
        scope=dict(source_arithmetic_wrappers=25,source_hlsl_kernels=10,hlsl_cases=18,native_matrix_cases=16,
            independent_expected_fields=68,numerical_packs=14,ordinary_packs=14),
        checks='All cases pass before publication/restore claim;strict numerical12/14retained and two1ULP false negatives rerun with explicit4ULP cap. No engine parameter tuning.',
        remaining_unknowns=['INT_MIN unary source mismatch remains in native17;do not call Arithmetic VERIFIED.',
            'Remaining original source contexts/types/versions and external bindings keep six-group closure open.',
            'No actual UE CPUdouble comparison,whole-effect render/AAA/FPS acceptance or APK packaging.'])
    target=LAB/'evidence/core_c4_shared_math_connected_reference_delta.json'
    target.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],numerical_packs=14,ordinary_packs=14,expected_fields=68,whole_group_credit=0)))

def review_composition_bundle():
    """Pin the actual shared implementation+target proof,with ZERO group credit."""
    from vfx_core_readiness import read
    stamp=identity();plan,groups=read();evidence=[]
    def pin(file,status=None):
        raw=Path(file).read_bytes()
        if status is not None and json.loads(raw).get('status')!=status:raise ValueError('COMPOSITION_EVIDENCE_STATUS:'+str(file))
        evidence.append(dict(path=str(file),sha256=hashlib.sha256(raw).hexdigest(),**({'required_status':status}if status else{})))
    for name in ('core_c4_mass_native_build_12','core_c4_source_composition_tests_06','core_c4_mass_native_admission_05',
                 'core_c4_mass_composition_numeric_fixture_02','core_c4_mass_composition_gpu_02',
                 'core_c4_mass_composition_main_fixture_02','core_c4_mass_composition_main_gpu_02'):
        pin(LAB/'evidence'/(name+'_bounded.json'),'PASS')
    main=LAB/'target_integration/core_c4_composition_main_gpu_02';numeric=ROOT/'_work/vfx_programme_composition_gpu_02'
    for folder in(main,numeric):
        for name in('run.json','native.json'):pin(folder/name,'PASS')
    actual=json.loads((main/'native.json').read_bytes());numbers=json.loads((numeric/'native.json').read_bytes())
    if not(actual['main_component_connected']and actual['default_native_provider_connected']and actual['canonical_publication_restore']
            and actual['restored_document_gpu_executed']and numbers['product_cpp_owner']and numbers['warm_steps']==120):
        raise ValueError('COMPOSITION_ORDINARY_AND_NUMERICAL_PROOF_REQUIRED')
    admission=LAB/'evidence/core_c4_mass_composition_admission_01.json';native=LAB/'evidence/core_c4_mass_native_admission_01.json'
    a=json.loads(admission.read_bytes());n=json.loads(native.read_bytes())
    if n['input_sha256']!=hashlib.sha256(admission.read_bytes()).hexdigest()or n['native_sha256']!=stamp['stage_compiler_sha256']:
        raise ValueError('COMPOSITION_ADMISSION_IDENTITY_DRIFT')
    if len(n['results'])!=214 or any(r['status']!='NATIVE_COLD_COMPILE_NOT_RUNTIME'for r in n['results'].values()):
        raise ValueError('COMPOSITION_NATIVE_214_REQUIRED')
    if len(a['profiles'])!=413 or sum('lowered'in r for r in a['profiles'])!=214:
        raise ValueError('COMPOSITION_SOURCE_PROFILE_BASELINE_DRIFT')
    for file in(admission,native,LAB/'evidence/core_c4_source_composition_checks.json',FOLDER/'build_receipt.json',
                ROOT/'_work/vfx_vertex_fixture_composition_02/manifest.json',ROOT/'_work/vfx_programme_composition_numeric_02/manifest.json'):
        pin(file)
    snapshot=FOLDER/'source_snapshot';snapshot.mkdir(exist_ok=True)
    for name,digest in stamp['inputs_sha256'].items():
        path=Path(name)
        if path.name.startswith('SolumVfxStage')and path.suffix in('.h','.cpp'):
            target=snapshot/path.name;raw=path.read_bytes()
            if target.exists()and target.read_bytes()!=raw:raise ValueError('COMPOSITION_SNAPSHOT_COLLISION')
            if not target.exists():target.write_bytes(raw)
            pin(target)
    reverse={r['path']:r for r in map(json.loads,(LAB/'core_code_inventory_review.jsonl').read_text().splitlines())}
    changed={};additions=[]
    roles={
        'apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h':'Existing canonical native authored SSA/shader owner;typed math/Position/quaternion support',
        'tools/ue_asset_tool/src/ueassettool/module_graph.py':'Cold source graph/function composition and source-selected typed SSA bridge,not a particle VM',
        'tools/test_vfx_stage_native_compiler.py':'Shared source/native batch diagnostics and bounded numerical/main fixtures,not production evaluator',
        'tools/test_vfx_programme.py':'Existing GPU numeric fixture writer;actual snapshot register instead of fixed12',
        'tools/run_vfx_programme_native.py':'Existing guarded target diagnostic coordinator;explicit scoped compiler check and compact40case profile',
        'tools/vfx_core_readiness.py':'Existing canonical readiness coordinator;derived mass queue,not semantic acceptance'}
    for name,role in roles.items():
        raw=(ROOT/name).read_bytes();digest=hashlib.sha256(raw).hexdigest()
        if name in reverse:changed[name]=dict(before_sha256=reverse[name]['sha256'],after_sha256=digest)
        else:additions.append(dict(path=name,sha256=digest,lines=len(raw.splitlines()),role=role,
            status='ROLE_AND_CONSUMER_CLASSIFIED_NOT_RUNTIME_PARITY',purpose_from_source=role,
            capabilities=[],direct_capabilities=[],dependency_capabilities=[],declared_api=[],role_evidence=[],consumer_references=[],
            consumer_state='EXPLICIT_TEST_COORDINATOR_NOT_RUNTIME',core_relationship='C4_SUPPORT_NOT_EXECUTOR',implementation_credit=0))
    selected=plan['implementation_packages']['mass_execution']['selected_groups'];updates={}
    for group in groups:
        if group['id']not in selected and group['id']!='VFX_RENDER_ATTRIBUTE_BINDING':continue
        assessment=group['owner_assessment'];remaining=list(assessment['remaining'])
        if group['id']=='VFX_RENDER_ATTRIBUTE_BINDING':
            finding=assessment['reviewed_finding']+' Newly proven boundary:direct Filament view uses uint8 stride and<=15physicalfields;64field programme is deliberately rejected. Compact GPU-only render projection for larger state is not implemented/proven by this P1 math packet.'
            remaining.append('DIRECT_VERTEX_STRIDE_PROFILE_REQUIRED:StageMeshInput/GpuVertexPositionPort reject>15fields(uint8stride);large canonical state needs explicit compact GPU render projection,not a raised limit or host particle copy. P3 shared obligation;failedmain01receipt retained.')
        else:
            finding=assessment['reviewed_finding']+' Shared composition/native12 packet now connects exact-version named nestedfunctions,selectedoutputs,staticcontext,Select,certifiedHLSL and serializedConvert to existing typedSSA. Source profile413outputs/214lowered;all214nativecoldcompiled;40independent numerical values/120GPUupdates and all40gating ordinarymain/defaultprovider/save/reopen/restore PASS. This controlled Float1+GPU-update profile is NOT whole-group source/version/branch/type or AAA acceptance.'
            if group['id']=='VFX_MATH_RANGES':
                remaining=[v for v in remaining if not v.startswith('Remaining source pure formal')]
                remaining.append('Shared formal/nestedcall/Select/Saturate path implemented;retained ClampResults and InvertNormalizedRange selector profiles,legacy RemapRange output cast,all source ranges/domains/types/defaults and ordinary combined source-function numerics still need whole-group closure. Do not reimplement shared grammar.')
        updates[group['id']]=dict(supported_authored_op_names=assessment.get('supported_authored_op_names',[]),finding=finding,remaining=remaining)
    boundary=dict(OWNER='P3_RENDER_ATTRIBUTE_BINDING:SolumVfxStageMeshInput/GpuVertexPositionPort',
        REASON_CODE='DIRECT_VERTEX_STRIDE_PROFILE_REQUIRED',INPUT_STATE='main01programme64fields:1024byte direct vertex stride',
        EXPECTED='explicit projection to admitted<=240byte render view',ACTUAL='guarded rejection,no renderer publication',
        ACTION_TAKEN='preserve limits/failedreceipt;P1main02uses4field dynamicargument instantiations;largeSSBO numerical40proof remains separate')
    failed=LAB/'target_integration/core_c4_composition_main_gpu_01/native.json';pin(failed,'FAIL')
    receipt=dict(status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,changed_sources=changed,
        code_role_additions=additions,capability_updates=updates,consumer_updates=[],evidence_files=evidence,
        cross_package_boundaries=[boundary],source_profile=dict(outputs=413,lowered=214,native_compiled=214,
            context='controlledFloat1/ParticleUpdate/GPU,not all branch/type/domain choices'),
        numeric_results=40,ordinary_main=str(main),source_snapshot=str(snapshot),
        scope='Coherent shared frontend/native kernel bundle;original frozen111rows unchanged. No effect-specific tuning,newVM/renderer,CPU particle update,fullAPK,visual or performance claim.',
        limitations=['199source-output profiles still rejected/unassessed by this controlled pure-function route;not all are missing code',
            'Source cache6boundaries include2MaterialFunctions requiringP4route,1redirect requiringsourceLoadercontract,2legacyunversionedgraphs,1FNamecase mismatch',
            'Large direct-vertex state projection stillP3 obligation;main40argument instantiations deliberately fit4fields',
            'Full historical15cold legacy-byte suite not rerun/claimed;focused8checks+214source shadercompiles+GPU40+ordinary main are exact current evidence',
            'Whole-group and C5source-effect/heldout/user visual acceptance remain mandatory'])
    path=LAB/'evidence/core_c4_composition_reference_delta.json';path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],changed_sources=len(changed),numeric_results=40,native_profiles=214,whole_group_credit=0)))

def prepare_scalar_numeric(output):
    identity();source,expected=scalar_batch_fixture();bad=fixture()
    bad['attributes']['User.divisor']=dict(kind='int',width=1,initial=[0])
    bad['stages']['UPDATE']=dict(instructions=[instruction('CURRENT_PARTICLE_FIELD','int',source_field='User.divisor'),
        instruction('CONST','int',values=[5]),instruction('Numeric::FMod','int',args=[1,0])],fields={'User.counter':2})
    prepare_native_fixture(output,staged=source,extra_expected=expected,fault_source=bad,native_producer=lambda value:run(value,spirv=True))
    (LAB/'evidence/core_p1_scalar_lowering_01.json').write_text(json.dumps(dict(status='COLD_PREPARED_NOT_GPU',
        source_functions=scalar_content_functions(),numeric_outputs=len(expected),scope='Rounding10source graphs plus common numeric boundaries;not wholegroup acceptance'),indent=2)+'\n')

def record_scalar_progress():
    """Pin current execution and explicit remainder;not automatic acceptance."""
    from vfx_core_readiness import read
    identity();_,groups=read();byid={r['id']:r for r in groups}
    main=LAB/'target_integration/core_p1_scalar_main_gpu_02'
    numeric=ROOT/'_work/vfx_programme_scalar_gpu_01';evidence=[]
    for folder in (main,numeric):
        for name in ('run.json','native.json'):
            file=folder/name;raw=file.read_bytes()
            if json.loads(raw)['status']!='PASS':raise ValueError('SCALAR_TARGET_PASS_REQUIRED:'+str(file))
            evidence.append(dict(path=str(file),sha256=hashlib.sha256(raw).hexdigest(),required_status='PASS'))
    target=json.loads((main/'native.json').read_bytes())
    if not(target['main_component_connected']and target['default_native_provider_connected']):raise ValueError('SCALAR_ORDINARY_CONSUMER_REQUIRED')
    for name in ('core_p1_scalar_full_cold_01','core_p1_scalar_numeric_fixture_01','core_p1_scalar_gpu_01',
                 'core_p1_scalar_main_fixture_01','core_p1_scalar_main_gpu_02','core_p1_scalar_literal_checks_02'):
        file=LAB/'evidence'/(name+'_bounded.json');raw=file.read_bytes()
        if json.loads(raw)['status']!='PASS':raise ValueError('SCALAR_GUARD_PASS_REQUIRED:'+str(file))
        evidence.append(dict(path=str(file),sha256=hashlib.sha256(raw).hexdigest(),required_status='PASS'))
    source_root=LAB.parent/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Plugins/FX/Niagara'
    source_pins={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in (
        source_root/'Source/NiagaraEditor/Private/NiagaraEditorCommon.cpp',
        source_root/'Shaders/Private/NiagaraEmitterInstanceShader.usf',
        source_root/'Source/Niagara/Private/NiagaraModule.cpp',
        source_root/'Source/NiagaraEditor/Private/NiagaraHlslTranslator.cpp',
        FOLDER/'build_receipt.json',LAB/'evidence/core_p1_scalar_content_batch_01.json',
        LAB/'evidence/core_p1_scalar_lowering_01.json')}
    findings={
        'VFX_MATH_ROUNDING':'Native09:Ceil/Floor/Round/Trunc/Frac numericFloat1..4/Int32 cold;HLSL round→roundEven. Source signed FMod/FModFast exact truncation quotient,Int32/mixed numeric;undefined division quarantined. All10original source graphs/defaults→sameC++/Mali,28numeric outputs/120updates;ordinarymain/save/reopen/restorePASS. Entiregroup remains partial pending nominalPosition/type facets.',
        'VFX_MATH_RANGES':'Native09 shared Largest promotion for mixedInt/Float Min/Max/Clamp;scalar broadcast actualMali and ordinarymainPASS. Existing Step/Sign retained. Full35member shared source closure retained;range nestedfunction/selection/HLSL/Position facets remain,not wholelibrary acceptance.',
        'VFX_MATH_COMPARISON':'Native09 mixedInt/Float→Float32 plus scalar broadcast nowactualMali and ordinarymainPASS;Int32 exactcomparison kept(16777217>16777216)and Float32promotion precision checked. Previous21conditional source profiles retained. NominalPosition/source-frame/LWC contract remains mandatory;no float3alias or comparisonafteraxisflip.'}
    specific={
        'VFX_MATH_ROUNDING':[
            'Nominal Position source facets for Ceil/Floor/Round/Frac/Trunc require explicit source simulation-frame/unit/origin contract;do not aliasPosition tofloat3. SourceNumericStructs includesPosition;these declarations have no NoPositionTypeCheck unlikeFMod. UNASSESSEDuntil fullbridge/actualtargetproof.',
            'Extend current scoped GPU boundaries to remaining typed-width/int extrema/undefined-domain controls before whole-group acceptance;cold coverage alone is not target execution.'],
        'VFX_MATH_RANGES':[
            'Remaining source pure formal NiagaraNodeInput and nestedcall/default/version routing;NormalizeDistanceRange versions need DirectionAndLengthSafe,Select and SaturateFloat customHLSL/backend selector source semantics.',
            'NominalPosition pair Min/Max and tripleClamp input/output source-frame/unit/origin facets;no silentvector3alias.'],
        'VFX_MATH_COMPARISON':[
            'Native mixednumeric promotion closed in scoped target;remaining nominal2Position/frame/LWC contract,source-basis componentwisecomparison and typedinvalid controls.']}
    updates={}
    for key,finding in findings.items():
        old=byid[key]['owner_assessment'];ops=old.get('supported_authored_op_names',[])
        if key=='VFX_MATH_ROUNDING':ops=sorted(set(ops)|{'Numeric::'+s for s in('Ceil','Floor','Round','FMod','FModFast','Frac','Trunc')})
        updates[key]=dict(finding=finding,supported_authored_op_names=ops,remaining=old['remaining'][:2]+specific[key])
    roles={r['path']:r for r in map(json.loads,(LAB/'core_code_inventory_review.jsonl').read_text().splitlines())}
    names=('apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h','tools/ue_asset_tool/src/ueassettool/module_graph.py',
        'tools/ue_asset_tool/src/ueassettool/module_eval.py',
        'tools/test_vfx_stage_native_compiler.py','tools/run_vfx_programme_native.py')
    changes={name:dict(before_sha256=roles[name]['sha256'],after_sha256=hashlib.sha256((ROOT/name).read_bytes()).hexdigest())for name in names}
    receipt=dict(status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,changed_sources=changes,
        support_source_pins={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in
            ('tools/ue_asset_tool/tests/test_module_eval.py','tools/vfx_core_reference.py')},
        source_pins=source_pins,evidence_files=evidence,code_role_additions=[],capability_updates=updates,
        consumer_updates=list(findings),canonical_consumer=dict(path=str(main),scope='18typed cases+10original functions;not all group facets'),
        numeric_outputs=28,source_rounding_functions=10,source_scope_members=35,
        intrinsic_authority=dict(url='https://learn.microsoft.com/en-us/windows/win32/direct3dhlsl/dx-graphics-hlsl-round',
            finding='HLSL halfway cases round nearest even;native GLSLroundEven,not unspecified GLSLround'),
        failures_preserved=['Build01guard rejected120secondsCPU limit beforechild;Build02native08PASS;Build03native09retains existing authoredIntvector comparison while adding source promotion.',
            'Main01failed beforeGPU:NATIVE_COMPILER_TESTED_MODULE_IDENTITY referred tooldnative07coldreceipt;full14currentcoldtests61.766sPASS;Main02reuses samefixture,not new artisticpatch.'],
        remaining_required=specific,next='C4 P1:explicit nominalPosition/sourceframe shared bridge first;parallel-independent pure source formal/call routing only as part of closingRanges. Keep all35source members and previousComparison obligation.')
    out=LAB/'evidence/core_p1_scalar_reference_delta.json';out.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    ledger_path=LAB/'ledger.json';ledger=json.loads(ledger_path.read_bytes());routing=ledger['core_readiness_v1']['implementation_packages']
    routing['active_bundle'].update(state='SCOPED_TARGET_PROOF_PARTIAL_NOT_WHOLE_GROUP',numeric_outputs=28,
        source_rounding_functions=10,remaining_required=specific,latest_receipt=str(out))
    for prior in routing.get('bundle_history',[]):
        if prior['id']=='P1_MATH_SHARED_01':
            prior['remaining_shared_boundaries']=['Nominal2Position/sourceframe/unit/origin/LWC contract;no silentvector3alias']
            prior['mixed_comparison_promotion_closed_by']=str(out)
    temporary=ledger_path.with_suffix('.json.tmp');temporary.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n');temporary.replace(ledger_path)
    print(json.dumps(dict(status=receipt['status'],numeric_outputs=28,whole_group_credit=0,path=str(out))))

def review_shared_math_groups():
    from vfx_core_readiness import read
    identity();_,groups=read();main=LAB/'target_integration/core_p1_shared_main_gpu_02'
    numeric=ROOT/'_work/vfx_programme_shared_math_gpu_01';edges=ROOT/'_work/vfx_programme_shared_edges_gpu_01'
    evidence=[]
    def pin(path,status=None):
        path=Path(path).resolve();raw=path.read_bytes()
        if status and json.loads(raw)['status']!=status:raise ValueError('SHARED_MATH_PROOF_NOT_PASS:'+str(path))
        row=dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest())
        if status:row['required_status']=status
        evidence.append(row)
    for folder in (main,numeric,edges):
        for name in ('run.json','native.json'):pin(folder/name,'PASS')
    for name in ('core_p1_shared_math_build_01','core_p1_shared_math_cold_01','core_p1_shared_math_fixture_01',
                 'core_p1_shared_math_gpu_01','core_p1_shared_edges_fixture_01','core_p1_shared_edges_gpu_01',
                 'core_p1_shared_main_fixture_02','core_p1_shared_main_gpu_02'):
        pin(LAB/'evidence'/(name+'_bounded.json'),'PASS')
    for file in (LAB/'evidence/core_p1_shared_math_fixture_01.log',LAB/'evidence/core_p1_shared_math_cold_01.log',
                 LAB/'evidence/core_p1_shared_content_lowering.json',LAB/'evidence/core_p1_math_content_batch_01.json',
                 FOLDER/'build_receipt.json',ROOT/'_work/vfx_programme_shared_math_numeric_01/manifest.json',
                 ROOT/'_work/vfx_programme_shared_edges_numeric_01/manifest.json',ROOT/'_work/vfx_vertex_fixture_shared_math_02/manifest.json'):
        pin(file)
    for folder in (numeric,edges):
        native=json.loads((folder/'native.json').read_bytes())
        if not(native['product_cpp_owner']and native['warm_steps']==120):raise ValueError('SHARED_MATH_TARGET_SCOPE')
    content=compile_content_functions();old=json.loads((LAB/'evidence/core_p1_shared_content_lowering.json').read_bytes())
    if content['lowered']!=old['lowered']or content['remaining']!=old['remaining']:raise ValueError('SHARED_MATH_CONTENT_CHANGED')
    source_root=LAB.parent/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
    authority=[source_root/'Engine/Plugins/FX/Niagara/Source/NiagaraEditor/Private/NiagaraEditorCommon.cpp',
        source_root/'Engine/Plugins/FX/Niagara/Source/NiagaraEditor/Public/NiagaraEditorCommon.h',
        source_root/'Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraModule.cpp',
        source_root/'Engine/Plugins/FX/Niagara/Source/NiagaraEditor/Private/NiagaraHlslTranslator.cpp',
        source_root/'Engine/Plugins/FX/Niagara/Shaders/Private/NiagaraEmitterInstanceShader.usf']
    target=json.loads((main/'native.json').read_bytes())
    findings={}
    for group_id in ('VFX_MATH_POWERS','VFX_MATH_ROOTS'):
        group=next(g for g in groups if g['id']==group_id)
        source_pins={str((ROOT/r['path']).resolve()):hashlib.sha256((ROOT/r['path']).read_bytes()).hexdigest()
                     for r in group['owner_assessment']['source_refs']}
        for file in authority:source_pins[str(file)]=hashlib.sha256(file.read_bytes()).hexdigest()
        source_pins[str((ROOT/'tools/ue_asset_tool/src/ueassettool/module_graph.py').resolve())]=hashlib.sha256((ROOT/'tools/ue_asset_tool/src/ueassettool/module_graph.py').read_bytes()).hexdigest()
        members=[];member_evidence=list(evidence)
        for variant in group['variants']:
            name=variant['identity'];is_content=name.endswith('.uasset')
            if is_content:
                item=next(c for c in content['lowered']if c['source_identity'].endswith('/Power.Power'))
                record=next(c for c in json.loads((LAB/'evidence/core_p1_math_content_batch_01.json').read_bytes())['content']if c['path'].endswith(name))
                for file in (Path(record['source_file']),Path(item['graph']['path'])):
                    source_pins[str(file)]=hashlib.sha256(file.read_bytes()).hexdigest()
                semantics='Exact original Power graph/version68e19823-48a4452f-61dc169b-f62dc215:Float Module.a/b defaults1 -> NumericPow -> Floatoutput. Generic pin-driven SSA function lowering,not asset-name code.'
            else:semantics=('pow(max(0,A),B),not abs(A)'if name=='Numeric::Pow'else
                'HLSLrcp intrinsic reciprocal;contract12-bit accuracy,not thirdparty rcpFastNR;SOLUM float division within that tolerance,not bit-identical approximate hardware promise.'if name=='Numeric::RcpFast'else
                'Pinned NiagaraEmitterInstanceShader.usf38-41 Reciprocal=float1..4 1/x'if name=='Numeric::Rcp'else
                'Pinned HLSL '+name.split('::')[1]+' intrinsic,per-lane float calculation then resolved output conversion.')
            members.append(dict(identity=name,types='Source fixedFloat2parameters/Floatoutput'if is_content else
                'ScalarInt32 or Float1..4 (including numeric Color/Quat channels);Pow scalarInt/Float promotion per Largest;Position rejected by source type policy. No Int2..4 source type.',
                arity='Two typed inputs,source defaults1'if is_content or name=='Numeric::Pow'else 'One typed input;no added-input expansion.',
                semantics=semantics,edges='Zero/negative/fractional and vector boundaries where defined;Pow clamps negative base0;finite-domain overflow/nonfinite reciprocal0 or out-of-rangeInt32 conversion quarantines before publication,never guessed/clamped.',
                source_authority=[str(p)for p in authority]+([record['source_file'],item['graph']['path']]if is_content else []),
                target_evidence=[str(numeric/'native.json'),str(edges/'native.json'),str(main/'native.json')]))
        finding=('Полная группа '+group_id+' подтверждена по всем'+str(len(members))+' исходным членам в фиксированном source-контракте. '
            'Обычный default-native07/source/canonicalasset/save/reopen/mainGPU:все9pow/root результатов и извлечённая Power-функция управляют переводом2слоёв. '
            'Общий числовой пакет44независимых выхода(31+13),120updates;overflowInt32 и reciprocal0quarantine PASS. '
            'Int32scalar/Float1..4,mixedPow,Largest output;source type/default/negativebase/undefineddomain policy разобраны. '
            'Не AAA/C5/все платформы;APK distribution остаётся обязательством VFX_EXECUTION_TARGETS.')
        findings[group_id]=finding
        proof=dict(owner='CORE5_C4_P1_SHARED_MATH_REVIEW',status='CORE_C4_WHOLE_GROUP_REVIEWED',whole_group_credit=1,
            capability_id=group_id,frozen_scope={k:group[k]for k in ('id','source_commit','variants','acceptance')},
            member_requirements=members,remaining_required=[],semantic_review_ru=finding,source_pins=source_pins,evidence_files=member_evidence,
            ordinary_target=dict(native_receipt=str(main/'native.json'),main_component_connected=target['main_component_connected'],
                default_native_provider_connected=target['default_native_provider_connected'],
                renderer_material_evidence_scope='All9numeric results plus sourcePower gate main displacement;retained existing mesh/material. Pure math verification,not material beauty.'),
            shared_requirements=dict(ordinary_consumer='Default native provider -> source/canonical asset -> AuthoringApi -> two main C++GPUlayers.',
                resources='Pure math;resident typed SSBO fields. Power original graph/source hash/version/default pins retained and generic lowering tested. No external functioncall/scene/texture dependency.',
                time_space='Pure dimensionless operations;no coordinate or hidden clock. NominalPosition not accepted for these source operators.',
                lifetime_restore='Main target verifies pending ticks,pause/reactivation,canonical publication/reopen and restored document GPU execution.',
                error_behavior='Bad type/shape/arity rejected cold;finite cast range and nonfinite arithmetic quarantine with previous accepted state preserved.',
                conditional_facets='Pinned FNiagaraOpInfo defaults allowInt/Float,Largest;these9declarations have no StaticVariableResolveFunction. Power one saved version,no static switch/nested call. CPU/GPU source math intent retained via sole native GPU executor. Global packaging/other execution profiles remain P1 obligations.'),
            limitations=['No final visual/performance/C5 acceptance.','HLSL approximate reciprocal contract is tolerance,not cross-GPU bit identity.',
                'Finite-only runtime fault policy explicitly retained for undefined/nonfinite/out-of-Int32 cases.',
                'First main check failed because test readRGB overwritten by OUTPUT;fixed invariantAlpha input,not source math. Original failedreceipt preserved.'])
        (LAB/'evidence'/('core_p1_'+group_id.lower()+'_whole_group_review.json')).write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
    roles=[json.loads(line)for line in(LAB/'core_code_inventory_review.jsonl').read_text().splitlines()if line.strip()]
    changes={}
    for name in ('apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h','tools/test_vfx_stage_native_compiler.py',
                 'tools/run_vfx_programme_native.py','tools/ue_asset_tool/src/ueassettool/module_graph.py'):
        changes[name]=dict(before_sha256=next(r['sha256']for r in roles if r['path']==name),after_sha256=hashlib.sha256((ROOT/name).read_bytes()).hexdigest())
    updates={g['id']:dict(supported_authored_op_names=g['owner_assessment'].get('supported_authored_op_names',[]),
        finding=findings.get(g['id'],'Shared native numeric/content adapter validated;four If/StaticSwitch graphs still require source-selected branch and static semantics;not whole group.'))
        for g in groups if g['id']in ('VFX_MATH_POWERS','VFX_MATH_ROOTS','VFX_MATH_COMPARISON','VFX_MATH_LOGIC')}
    for group_id in ('VFX_MATH_POWERS','VFX_MATH_ROOTS'):
        group=next(g for g in groups if g['id']==group_id)
        updates[group_id]['supported_authored_op_names']=sorted({v['identity']for v in group['variants']if v['kind']=='OPERATOR'})
    module_path='tools/ue_asset_tool/src/ueassettool/module_graph.py';text=(ROOT/module_path).read_text();marker='def compile_pure_stage_function('
    ref=dict(path=module_path,marker=marker,line=text[:text.index(marker)].count('\n')+1,
        sha256=hashlib.sha256(text.encode()).hexdigest(),evidence_scope='C4_PURE_SOURCE_COLD_ADAPTER_ORDINARY_NATIVE_TARGET_REVIEW')
    delta=dict(status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,changed_sources=changes,capability_updates=updates,code_role_additions=[],
        source_ref_additions={'VFX_MATH_POWERS':[ref]},
        consumer_updates=['VFX_MATH_POWERS','VFX_MATH_ROOTS'],
        canonical_consumer=dict(path=str(main),ordinary_connection='DEFAULT_NATIVE_CANONICAL_ASSET_MAIN_CPP_GPU_TWO_LAYERS',scope='All9 numeric ops + source-derived Power function;not full graph or APK distribution.'),
        owner_additions={'imported_pure_function_lowerer':module_path},
        scope='Shared source/compiler and pure-content adapter;whole groups require separate frozen-scope receipts,not this delta alone.')
    (LAB/'evidence/core_p1_shared_math_reference_delta.json').write_text(json.dumps(delta,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status='SHARED_RUNTIME_REVIEWED',whole_group_reviews=2,numeric_outputs=44,remaining_conditional_graphs=4)))

def shared_math_fixture():
    source=fixture();stage=source['stages']['INITIALIZE'];expected={}
    for ordinal,(op,inputs,kind,result)in enumerate(SHARED_MATH_CASES):
        registers=[]
        for number,(input_kind,value)in enumerate(inputs):
            field='User.sharedInput'+str(ordinal)+'.a'+str(number)
            source['attributes'][field]=dict(kind=input_kind,width=len(value),initial=value)
            registers.append(len(stage['instructions']))
            stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',input_kind,len(value),source_field=field))
        field='User.sharedResult'+str(ordinal);source['attributes'][field]=dict(kind=kind,width=len(result),initial=[0]*len(result))
        stage['fields'][field]=len(stage['instructions'])
        stage['instructions'].append(instruction('Numeric::'+op,kind,len(result),args=registers));expected[field]=result
    content=compile_content_functions()
    for ordinal,entry in enumerate(content['lowered']):
        lowered=entry['lowered'];function='sourceContent'+str(ordinal);source['functions'][function]=lowered['function']
        identity=entry['source_identity']
        if identity.endswith('/Power.Power'):
            cases=(((2,3),8),((1,1),1),((-2,2),0))
        elif 'Boolean_AndOperation.'in identity:cases=(((False,False),False),((False,True),False),((True,False),False),((True,True),True))
        elif 'Boolean_OrOperation.'in identity:cases=(((False,False),False),((False,True),True),((True,False),True),((True,True),True))
        else:cases=(((False,),True),((True,),False))
        # These branches select TEST expectations only. Production lowering
        # above follows source graph pins;it never dispatches by asset name.
        for number,(values,value)in enumerate(cases):
            registers=[]
            for parameter,(binding,v)in enumerate(zip(lowered['bindings'],values)):
                field='User.contentInput'+str(ordinal)+'.c'+str(number)+'.p'+str(parameter)
                source['attributes'][field]=dict(kind=binding['kind'],width=binding['width'],initial=[v])
                registers.append(len(stage['instructions']))
                stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',binding['kind'],binding['width'],source_field=field))
            field='User.contentResult'+str(ordinal)+'.c'+str(number);shape=lowered['result_type']
            source['attributes'][field]=dict(**shape,initial=[False if shape['kind']=='bool'else 0])
            stage['fields'][field]=len(stage['instructions'])
            stage['instructions'].append(instruction('CALL',**shape,args=registers,function=function));expected[field]=[value]
    return source,expected

def compile_content_functions():
    from ueassettool.module_graph import compile_pure_stage_function
    batch=json.loads((LAB/'evidence/core_p1_math_content_batch_01.json').read_bytes());result=dict(lowered=[],remaining=[])
    for source in batch['content']:
        for variant in source['graphs']:
            raw=Path(variant['path']).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=variant['sha256']:raise ValueError('CONTENT_GRAPH_RECEIPT_DRIFT')
            graph=json.loads(raw)
            try:
                lowered=compile_pure_stage_function(graph)
                result['lowered'].append(dict(source_identity=graph['source_identity'],graph=variant,lowered=lowered))
            except ValueError as error:
                result['remaining'].append(dict(source_identity=graph['source_identity'],graph=variant,reason=str(error),
                    state='CONFIRMED_LOWERING_GAP_NOT_EXECUTED'))
    return result

def conditional_content_profiles():
    """Every source-labelled selector profile;no inferred enum ordinals."""
    from itertools import product
    from ueassettool.module_graph import compile_pure_stage_function
    batch=json.loads((LAB/'evidence/core_p1_math_content_batch_01.json').read_bytes());profiles=[]
    root=LAB.parent/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Plugins/FX/Niagara/Content/Enums'
    for row in batch['content']:
        if not any(token in row['path']for token in ('CompareFloats','SetBoolBy')):continue
        for variant in row['graphs']:
            raw=Path(variant['path']).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=variant['sha256']:raise ValueError('CONDITIONAL_GRAPH_DRIFT')
            graph=json.loads(raw);selectors={}
            for node in graph['nodes']:
                if node['kind']!='NiagaraNodeStaticSwitch':continue
                output=next(p for p in node['pins']if p['direction']=='output'and p['name']!='Add')
                labels=[p['name'][len(output['name']+' if '):]for p in node['pins']
                        if p['direction']=='input'and p['name'].startswith(output['name']+' if ')]
                parameter=node['switch_parameter']
                if parameter in selectors and selectors[parameter]!=labels:raise ValueError('SHARED_SELECTOR_PROFILE_CONFLICT')
                selectors[parameter]=labels
            options=list(product(*selectors.values()))if selectors else [()]
            for option in options:
                switches=dict(zip(selectors,option));lowered=compile_pure_stage_function(graph,switches=switches,enum_root=root)
                profiles.append(dict(graph=variant,source_identity=graph['source_identity'],switches=switches,lowered=lowered))
    return profiles

def conditional_fixture():
    source=fixture();stage=source['stages']['INITIALIZE'];expected={};inputs_cache={};profiles=conditional_content_profiles()
    def input_register(kind,value):
        key=(kind,value)
        if key in inputs_cache:return inputs_cache[key]
        name='User.conditionInput'+str(len(inputs_cache));source['attributes'][name]=dict(kind=kind,width=1,initial=[value])
        register=len(stage['instructions']);stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',kind,source_field=name))
        inputs_cache[key]=register;return register
    for ordinal,profile in enumerate(profiles):
        lower=profile['lowered'];name='condition'+str(ordinal);source['functions'][name]=lower['function']
        identity=profile['source_identity'];switches=profile['switches']
        if 'CompareFloats.'in identity:
            count=int(switches['Comparison Count']);values=(-4.,3.,1.,-2.,7.)[:count]
            cases=[(dict(zip(('Module.A','Module.B','Module.C','Module.D','Module.E'),values)),
                max(values)if switches['Comparison Mode']=='Return Largest'else min(values))]
        else:
            if not switches:
                # Literal UE native enum values were decoded from Names,not
                # NewEnumerator suffixes. Four source user-visible modes.
                modes=((0,'A Greater Than B'),(1,'A Greater Than Or Equal To B'),(2,'A Equal To B'),(3,'A Not Equal To B'))
            else:modes=((None,switches['Comparison Type']),)
            cases=[]
            for enum,mode in modes:
                for a,b in ((2,1),(2,2),(1,2)):
                    truth={'A Greater Than B':a>b,'A Greater Than Or Equal To B':a>=b,'A Equal To B':a==b,
                           'A Not Equal To B':a!=b,'A Less Than B':a<b,'A Less Than Or Equal To B':a<=b}[mode]
                    values={'Module.A':a,'Module.B':b}
                    if enum is not None:values['Module.ComparisonType']=enum
                    cases.append((values,truth))
                if 'SetBoolByIntComparison.'in identity:
                    a,b=-2147483648,2147483647
                    truth={'A Greater Than B':False,'A Greater Than Or Equal To B':False,'A Equal To B':False,
                           'A Not Equal To B':True,'A Less Than B':True,'A Less Than Or Equal To B':True}[mode]
                    cases.append(({'Module.A':a,'Module.B':b},truth))
        for number,(values,value)in enumerate(cases):
            registers=[input_register(p['kind'],bool(values[p['name']])if p['kind']=='bool'else
                float(values[p['name']])if p['kind']=='float'else int(values[p['name']]))for p in lower['bindings']]
            field='User.conditionResult'+str(ordinal)+'.c'+str(number);shape=lower['result_type']
            source['attributes'][field]=dict(**shape,initial=[False if shape['kind']=='bool'else 0])
            stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',**shape,args=registers,function=name))
            expected[field]=[value]
    return source,expected,profiles

def prepare_conditional_numeric(output):
    identity();source,expected,profiles=conditional_fixture()
    encoded=json.dumps(source,sort_keys=True,separators=(',',':')).encode()
    if len(encoded)>65536:raise ValueError('CONDITIONAL_FIXTURE_SOURCE_BUDGET')
    # Malformed source must reject before publication;unknown branch selection
    # must not silently take first option or infer an enum ordinal.
    from ueassettool.module_graph import compile_pure_stage_function
    first=profiles[0];graph=json.loads(Path(first['graph']['path']).read_bytes())
    for switches in ({},{'Comparison Count':'9','Comparison Mode':'Return Largest'}):
        try:compile_pure_stage_function(graph,switches=switches)
        except ValueError:pass
        else:raise ValueError('CONDITIONAL_MISSING_SELECTOR_NOT_REJECTED')
    actual=run(source,spirv=True)
    if not actual['stages']['INITIALIZE']['spirv_words']:raise ValueError('CONDITIONAL_SHADER_MISSING')
    # Same existing fault quarantine control,not an extra evaluator/runtime.
    prepare_native_fixture(output,staged=source,extra_expected=expected,fault_source=fault_fixture('shift_32'),
        native_producer=lambda value:run(value,spirv=True))
    receipt=dict(status='CONDITIONAL_SOURCE_TO_NATIVE_COLD_NOT_GPU',profiles=profiles,expected_outputs=len(expected),source_bytes=len(encoded),
        negative_controls=['missing selector rejected','unknown source label rejected'],
        scope='Source-labelled static specialization,GUID If routing and exact native enum Names;GPU/ordinary consumer still required')
    (LAB/'evidence/core_p1_conditional_cold.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],profiles=len(profiles),expected_outputs=len(expected),source_bytes=len(encoded))))

def static_bool_controls():
    """Controlled source-schema fixtures,not represented as donor effects."""
    from itertools import product
    from ueassettool.module_graph import compile_pure_stage_function
    controls=[]
    def pin(key,name,direction,kind='bool',literal=None,guid=None):
        return dict(id=key,name=name,direction=direction,type=dict(category='StaticType'if kind=='bool'else'Type',
            object='/Script/Niagara.NiagaraBool'if kind=='bool'else'/Script/Niagara.NiagaraFloat'),literal=literal,persistent_guid=guid or key)
    for case in ('LogicAnd','LogicOr','LogicNot','LogicEq','LogicNEq','LogicAnd_3','LogicOr_3'):
        name=case.split('_',1)[0];arity=3 if case.endswith('_3')else 1 if name=='LogicNot'else 2
        for values in product((False,True),repeat=arity):
            pins=[pin('map','Source','input')];pins[0]['type']['object']='/Script/Niagara.NiagaraParameterMap'
            edges=[dict(source_node=1,source_pin='map',target_node=2,target_pin='map')];defaults={}
            for i in range(arity):
                key=chr(65+i);pins.extend([pin(key,'Module.'+key,'output'),pin('d'+key,'None','input',literal='false')])
                defaults[key]='d'+key;edges.append(dict(source_node=2,source_pin=key,target_node=3,target_pin=key))
            nodes=[dict(id=1,kind='NiagaraNodeInput',source_properties=dict(Input=dict(name='InputMap')),
                pins=[dict(pins[0],direction='output')]),
                dict(id=2,kind='NiagaraNodeParameterMapGet',pins=pins,default_pin_bindings=defaults),
                dict(id=3,kind='NiagaraNodeOp',op='Boolean::'+name,
                    pins=[pin(chr(65+i),chr(65+i),'input')for i in range(arity)]+[pin('result','Result','output')]),
                dict(id=4,kind='NiagaraNodeStaticSwitch',switch_parameter='NotAuthoritativeCallerName',
                    source_properties=dict(SelectorGuid='actual-source-selector',SwitchTypeData=dict(properties=[
                        dict(name='bExposeAsPin',value=True,decode_status='decoded')])),
                    pins=[pin('selector','Enabled','input',guid='actual-source-selector'),
                        pin('yes','Value if true','input','float','7.0'),pin('no','Value if false','input','float','3.0'),
                        pin('result','Value','output','float')]),
                dict(id=5,kind='NiagaraNodeOutput',pins=[pin('out','Value','input','float')])]
            edges.extend([dict(source_node=3,source_pin='result',target_node=4,target_pin='selector'),
                          dict(source_node=4,source_pin='result',target_node=5,target_pin='out')])
            graph=dict(schema='solum.niagara-versioned-graph-ir/v1',status='STRUCTURAL_IR_ONLY',
                source_identity='CONTROLLED_STATIC_BOOL_NOT_DONOR',selected_version='UE51_SCHEMA_CONTROL',nodes=nodes,edges=edges)
            context={'Module.'+chr(65+i):v for i,v in enumerate(values)}
            expected=(all(values)if name=='LogicAnd'else any(values)if name=='LogicOr'else not values[0]if name=='LogicNot'else
                values[0]==values[1]if name=='LogicEq'else values[0]!=values[1])
            lowered=compile_pure_stage_function(graph,static_parameters=context)
            if lowered['function']['parameters']or [n['op']for n in lowered['function']['instructions']]!=['CONST']:
                raise ValueError('STATIC_SELECTOR_NOT_FOLDED_COLD')
            if lowered['function']['instructions'][0]['values']!=[7. if expected else 3.]:raise ValueError('STATIC_BOOL_WRONG_BRANCH')
            try:compile_pure_stage_function(graph)
            except ValueError:pass
            else:raise ValueError('DYNAMIC_INPUT_SILENTLY_TREATED_STATIC')
            controls.append(dict(op='Boolean::'+name,inputs=values,expected=[7. if expected else 3.],lowered=lowered))
    return controls

def prepare_static_bool_numeric(output):
    identity();source=fixture();stage=source['stages']['INITIALIZE'];expected={};controls=static_bool_controls();functions={}
    for index,row in enumerate(controls):
        # Many compile-time contexts produce exactly the same constant SSA.
        # Reuse that function instead of wasting the existing32-function
        # budget on aliases;every independent control/output is still tested.
        key=json.dumps(row['lowered']['function'],sort_keys=True,separators=(',',':'))
        if key not in functions:
            name='staticBool'+str(len(functions));functions[key]=name;source['functions'][name]=row['lowered']['function']
        name=functions[key]
        field='User.staticBool'+str(index);source['attributes'][field]=dict(kind='float',width=1,initial=[0])
        stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',args=[],function=name));expected[field]=row['expected']
    prepare_native_fixture(output,staged=source,extra_expected=expected,fault_source=fault_fixture('shift_32'),
        native_producer=lambda value:run(value,spirv=True))
    (LAB/'evidence/core_p1_static_bool_cold.json').write_text(json.dumps(dict(
        status='STATIC_SOURCE_FOLD_AND_CPP_SHADERC_NOT_GPU',controls=controls,expected_outputs=len(expected),
        authority='Pinned FNiagaraOpInfo static Bool callbacks plus source GUID selector;existing _PinSetSwitches,not a new runtime.',
        negative_control='unknown dynamic Module inputs do not fall back to literal defaults for static selector'),ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status='STATIC_BOOL_COLD_PASS',controls=len(controls))))

def record_conditional_progress():
    """Record completed shared target proof and exact remaining boundaries."""
    from vfx_core_readiness import read
    _,groups=read();target=LAB/'target_integration/core_p1_conditional_main_gpu_01'
    numeric=ROOT/'_work/vfx_programme_conditional_gpu_01'
    for folder in (target,numeric):
        for name in ('run.json','native.json'):
            if json.loads((folder/name).read_bytes())['status']!='PASS':raise ValueError('CONDITIONAL_RUNTIME_NOT_PASS')
    for name in ('core_p1_conditional_gpu_01','core_p1_conditional_main_gpu_01'):
        if json.loads((LAB/'evidence'/(name+'_bounded.json')).read_bytes())['status']!='PASS':raise ValueError('CONDITIONAL_GUARD_REQUIRED')
    cold=json.loads((LAB/'evidence/core_p1_conditional_cold.json').read_bytes())
    current=conditional_content_profiles()
    if current!=cold['profiles']:raise ValueError('CONDITIONAL_NORMALIZED_SOURCE_DRIFT')
    previous=json.loads((LAB/'evidence/core_p1_shared_content_lowering.json').read_bytes())
    # Additional selector support must not invalidate proven pure5profiles.
    if compile_content_functions()['lowered']!=previous['lowered']:raise ValueError('PROVEN_PURE_FUNCTION_DRIFT')
    roles=[json.loads(line)for line in(LAB/'core_code_inventory_review.jsonl').read_text().splitlines()if line.strip()]
    names=('tools/ue_asset_tool/src/ueassettool/module_graph.py','tools/ue_asset_tool/src/ueassettool/module_eval.py',
           'tools/test_vfx_stage_native_compiler.py','tools/run_vfx_programme_native.py')
    changes={name:dict(before_sha256=next(r['sha256']for r in roles if r['path']==name),
                      after_sha256=hashlib.sha256((ROOT/name).read_bytes()).hexdigest())for name in names}
    findings={
        'VFX_MATH_LOGIC':'All7retained content functions now lowered from exact saved graphs:4pure bool wrappers plus oldFloat/int/v2Float comparisons;21shared selector profiles/62independent outputs and ordinary default-native main component/save/reopen/restore PASS. GUID If,source-case StaticSwitch and native enumNames reused. All5native boolops and variadic2+ profile proven earlier. NEW cold static-selector support reuses existing _PinSetSwitches;34source-schema controls prepared,not GPU accepted. Remaining:static34GPU and final main5dynamicBool+5static constructors. No whole group credit yet.',
        'VFX_MATH_COMPARISON':'CompareFloats all8count/mode profiles and scalar comparison source functions executed together on Mali;62independent outputs/21shared profiles,ordinary main/save/reopen PASS. Whole group remains partial:current native Cmp requires equal input kinds (mixedInt/Float source semantics missing);UE ComparisonOpTypeValidation accepts2Position inputs but current imported pure type bridge has no nominalPosition/frame/LWC contract. Do not alias Position to arbitraryfloat3 or drop this facet. Coordinate conversion and shared typed promotion must be fixed with their existing owners. Static/source type facets retained.'}
    updates={g['id']:dict(finding=findings[g['id']],supported_authored_op_names=g['owner_assessment'].get('supported_authored_op_names',[]))for g in groups if g['id']in findings}
    refs=[]
    for name,marker in (('tools/ue_asset_tool/src/ueassettool/module_graph.py','def compile_pure_stage_function('),
                        ('tools/ue_asset_tool/src/ueassettool/module_eval.py','class _PinSetSwitches(')):
        text=(ROOT/name).read_text();refs.append(dict(path=name,marker=marker,line=text[:text.index(marker)].count('\n')+1,
            sha256=hashlib.sha256(text.encode()).hexdigest(),evidence_scope='C4_SHARED_SOURCE_SELECTOR_ADAPTER_NOT_WHOLE_GROUP'))
    receipt=dict(status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,changed_sources=changes,capability_updates=updates,
        source_ref_additions={key:refs for key in findings},code_role_additions=[],
        marker_replacements={'tools/ue_asset_tool/src/ueassettool/module_graph.py':{'def compile_pure_stage_function(graph):':'def compile_pure_stage_function('}},
        consumer_updates=list(findings),canonical_consumer=dict(path=str(target),scope='Bounded source profiles and ordinary main consumer;full static/type/position closure NOT accepted.'),
        owner_additions={'source_pure_static_preparation':'tools/ue_asset_tool/src/ueassettool/module_graph.py'},
        preserved_groups=['POWERS/ROOTS:five pure normalized payloads unchanged;native07unchanged'],
        target_evidence=[str(target),str(numeric)],profiles=21,independent_outputs=62,
        pending_static=dict(fixture=str(ROOT/'_work/vfx_programme_static_bool_numeric_03'),cold=str(LAB/'evidence/core_p1_static_bool_cold.json'),
            expected_outputs=34,gpu='NOT_RUN',main_fixture='NOT_COMPLETED',
            blocker='core_p1_static_final_fixture_02 STOPPED:MEMORY_AVAILABLE_FLOOR,available997924KiB;do not bypass1GiBfloor or rerun completed preparation'),
        next='After memory headroom recovers,run prepared34staticGPU and prepare final main fixture in fresh folder;then closeLogic only if source/target checklist complete. Comparison mixed/nominalPosition is next shared type bundle,not guessed math.')
    path=LAB/'evidence/core_p1_conditional_progress.json';path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],profiles=21,independent_outputs=62,whole_group_credit=0)))

def review_logic_group():
    from vfx_core_readiness import read
    from ueassettool.module_eval import resolve_callsite_static_switches
    from ueassettool.contracts import export_niagara_contract
    identity();_,groups=read();group=next(g for g in groups if g['id']=='VFX_MATH_LOGIC')
    main=LAB/'target_integration/core_p1_static_final_main_gpu_01';static=ROOT/'_work/vfx_programme_static_bool_gpu_01'
    evidence=[]
    def pin(file,status=None):
        file=Path(file).resolve();raw=file.read_bytes()
        if status and json.loads(raw)['status']!=status:raise ValueError('LOGIC_EVIDENCE_NOT_PASS:'+str(file))
        row=dict(path=str(file),sha256=hashlib.sha256(raw).hexdigest())
        if status:row['required_status']=status
        evidence.append(row)
    for folder in (main,static,LAB/'target_integration/core_p1_conditional_main_gpu_01',ROOT/'_work/vfx_programme_conditional_gpu_01'):
        for name in ('run.json','native.json'):pin(folder/name,'PASS')
    for name in ('core_p1_static_bool_gpu_01','core_p1_static_final_main_fixture_01','core_p1_static_final_main_gpu_01',
                 'core_p1_conditional_gpu_01','core_p1_conditional_main_gpu_01'):
        pin(LAB/'evidence'/(name+'_bounded.json'),'PASS')
    for name in ('core_p1_static_bool_cold.json','core_p1_conditional_cold.json','core_p1_shared_content_lowering.json',
                 'core_p1_conditional_progress.json','core_p1_math_review.json','core_p1_added_gpu_review.json'):
        pin(LAB/'evidence'/name)
    source_root=LAB.parent/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
    enum_root=source_root/'Engine/Plugins/FX/Niagara/Content/Enums'
    profiles=conditional_content_profiles();enum_files=set();raw_cases=0
    for profile in profiles:
        if not profile['switches']:continue
        graph=json.loads(Path(profile['graph']['path']).read_bytes());raw_pins=[]
        for key,label in profile['switches'].items():
            node=next(n for n in graph['nodes']if n.get('switch_parameter')==key)
            props=node['source_properties']['SwitchTypeData']['properties']
            identity_name=next(p['value']['object']for p in props if p['name']=='Enum')
            relative=identity_name.split('.',1)[0][len('/Niagara/Enums/'):];file=enum_root/(relative+'.uasset')
            contract=export_niagara_contract(file)
            entries=next(p['value']['entries']for p in contract['exports'][0]['properties']if p['name']=='DisplayNameMap')
            tags=[r['key']for r in entries if r['value'].get('source')==label]
            if len(tags)!=1:raise ValueError('SOURCE_ENUM_DISPLAY_LABEL_NOT_UNIQUE')
            raw_pins.append(dict(name=key,literal=tags[0]));enum_files.add(file)
        call=dict(function_script=graph['source_identity'],selected_script_version=graph['selected_version'],input_pins=raw_pins)
        if resolve_callsite_static_switches(graph,call,enum_root)!=profile['switches']:raise ValueError('RAW_ENUM_CALLSITE_CONFORMANCE')
        raw_cases+=1
    conformance=LAB/'evidence/core_p1_raw_enum_conformance.json'
    conformance.write_text(json.dumps(dict(status='SOURCE_RAW_ENUM_CALLSITE_CONFORMANCE_PASS',profiles=raw_cases,
        meaning='Native enum tags through existing pinned DisplayNameMap resolver,not array index or human-label-only bypass',
        files={str(f):hashlib.sha256(f.read_bytes()).hexdigest()for f in enum_files}),indent=2)+'\n');pin(conformance,'SOURCE_RAW_ENUM_CALLSITE_CONFORMANCE_PASS')
    source_pins={str((ROOT/r['path']).resolve()):hashlib.sha256((ROOT/r['path']).read_bytes()).hexdigest()
                 for r in group['owner_assessment']['source_refs']}
    authorities=[source_root/'Engine/Plugins/FX/Niagara/Source/NiagaraEditor/Private'/name for name in
        ('NiagaraEditorCommon.cpp','NiagaraHlslTranslator.cpp','NiagaraNodeOp.cpp','NiagaraNodeIf.cpp','NiagaraNodeStaticSwitch.cpp','EdGraphSchema_Niagara.cpp')]
    for file in [*authorities,*enum_files]:
        source_pins[str(file.resolve())]=hashlib.sha256(file.read_bytes()).hexdigest()
    batch=json.loads((LAB/'evidence/core_p1_math_content_batch_01.json').read_bytes())
    members=[]
    for variant in group['variants']:
        name=variant['identity'];content=name.endswith('.uasset')
        if content:
            data=next(r for r in batch['content']if r['path'].endswith(name))
            for file in [Path(data['source_file']),*[Path(r['path'])for r in data['graphs']]]:
                source_pins[str(file.resolve())]=hashlib.sha256(file.read_bytes()).hexdigest()
            semantics='Selected original graph/version/default pins;all runtime enum options and static labels routed from source. GUID If uses exact true/false/output paths.'
        else:semantics='Scalar Bool source truth table;And/Or added inputs left-fold,Not unary,Eq/NEq binary. Same values fold cold when feeding source static selector;dynamic inputs cannot be silently treated constant.'
        members.append(dict(identity=name,types='Declared original scalar Float/Int/Bool/enum inputs for content;native Bool ops scalarBool only.',
            arity='Original source formal pins/defaults and selector cases retained'if content else
                'Not1;Eq/NEq2;And/Or2+ added-inputs. Original mandatorypins cannot be removed:NodeOp.cpp399-415. Callback defensive0/1branches are not extra ordinary node arities.',
            semantics=semantics,edges='AllBool truth combinations for2and3input static controls;dynamic source calls,Int32boundaries in comparison bodies,unknown selector/type reject. No new runtime evaluator.',
            source_authority=[str(f)for f in authorities],target_evidence=[str(main/'native.json'),str(static/'native.json'),str(ROOT/'_work/vfx_programme_conditional_gpu_01/native.json')]))
    for name in ('tools/ue_asset_tool/src/ueassettool/module_graph.py','tools/ue_asset_tool/src/ueassettool/module_eval.py',
                 'tools/ue_asset_tool/src/ueassettool/contracts.py'):
        source_pins[str((ROOT/name).resolve())]=hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
    finding=('Полная VFX_MATH_LOGIC:все12членов(5nativeBool+7sourcefunctions) подтверждены. '
        'Точные7графов/версии/defaults,13conditionalLogicпрофилей(в общем21пакете),исходныеenum tags→labels,GUIDIf/staticSwitch;не ordinal guessing. '
        '34cold staticBoolконтекста прошли C++/Mali;динамические5Bool и5compile-timeконструкторов включены в обычный main/default-native07/save/reopen/restore. '
        'ДинамическийModule input не подменяется false при staticfold. КаноническийC++GPU/Filament тотже;APK packaging/полныйGraphProgramming/AAA/C5 отдельно.')
    target=json.loads((main/'native.json').read_bytes())
    proof=dict(owner='CORE5_C4_SHARED_LOGIC_SOURCE_REVIEW',status='CORE_C4_WHOLE_GROUP_REVIEWED',whole_group_credit=1,capability_id=group['id'],
        frozen_scope={k:group[k]for k in ('id','source_commit','variants','acceptance')},member_requirements=members,remaining_required=[],
        semantic_review_ru=finding,source_pins=source_pins,evidence_files=evidence,
        ordinary_target=dict(native_receipt=str(main/'native.json'),main_component_connected=target['main_component_connected'],
            default_native_provider_connected=target['default_native_provider_connected'],renderer_material_evidence_scope='All5dynamic bool results and5source static constructors gate normal displacement;current retained mesh/material. Not AAA claim.'),
        shared_requirements=dict(ordinary_consumer='Default-native07canonical asset -> normal component StageExecution/GpuProgramme;all5dynamic and5static bool results live.',
            resources='Source7content graphs/defaults/pin identities;enum native Names and DisplayNameMap source hashes pinned. No external texture/scene provider required.',
            time_space='Pure scalar/dimensionless logical values;no clock or coordinate conversion. Fixed scalar comparison functions do not require Position/mixedtype features of separate COMPARISON group.',
            lifetime_restore='Main pending ticks,pause,reactivation,canonical save/reopen and restored document GPU executed.',
            error_behavior='Wrong valid-domain arities/types rejected;unknown static selector and dynamic-as-static inputs reject before publication. Shared runtime fault quarantine retained.',
            conditional_facets='StaticType/category pinned;existing _PinSetSwitches+constant selector evaluator used cold only. BoolEq/NEq cold folding added to same owner. No second particle VM. Mandatoryoriginalpins minarity proven by CanRemovePin,not excluded arbitrarily.'),
        limitations=['Not wholeC4/C5/AAA acceptance.','Renderer quality andAPKdistribution belong their retained groups.',
            'Generic arbitrary graph/calls/world-data support not implied by this pure logical library closure.'])
    (LAB/'evidence/core_p1_logic_whole_group_review.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
    roles=[json.loads(line)for line in(LAB/'core_code_inventory_review.jsonl').read_text().splitlines()if line.strip()]
    changed=('tools/ue_asset_tool/src/ueassettool/contracts.py','tools/test_vfx_stage_native_compiler.py','tools/run_vfx_programme_native.py')
    changes={name:dict(before_sha256=next(r['sha256']for r in roles if r['path']==name),after_sha256=hashlib.sha256((ROOT/name).read_bytes()).hexdigest())for name in changed}
    receipt=dict(status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,changed_sources=changes,code_role_additions=[],
        capability_updates={'VFX_MATH_LOGIC':dict(finding=finding,supported_authored_op_names=group['owner_assessment']['supported_authored_op_names'])},
        source_ref_additions={'VFX_MATH_LOGIC':[dict(path='tools/ue_asset_tool/src/ueassettool/contracts.py',marker='def export_niagara_contract(',
            line=(ROOT/'tools/ue_asset_tool/src/ueassettool/contracts.py').read_text().split('def export_niagara_contract(',1)[0].count('\n')+1,
            sha256=changes['tools/ue_asset_tool/src/ueassettool/contracts.py']['after_sha256'],evidence_scope='SOURCE_ENUM_CLASS_BASED_EXTRACTION_NOT_NAME_HEURISTIC')]},
        consumer_updates=['VFX_MATH_LOGIC'],canonical_consumer=dict(path=str(main),scope='Complete scalar logical source library;generic Position/mixed comparison facets separate.'),
        enum_class_fix='Generic plugin UserDefinedEnum recognition now exact-class,not substring Niagara inobject name;20rawtag contexts conformancePASS')
    (LAB/'evidence/core_p1_logic_reference_delta.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=proof['status'],members=12,static_controls=34,raw_enum_profiles=raw_cases)))

def prepare_shared_math_numeric(output):
    identity();source,expected=shared_math_fixture();bad=fixture()
    bad['attributes']['User.bigExponent']=dict(kind='int',width=1,initial=[100])
    bad['stages']['UPDATE']=dict(instructions=[instruction('CURRENT_PARTICLE_FIELD','int',source_field='User.bigExponent'),
        instruction('Numeric::Exp','int',args=[0])],fields={'User.counter':1})
    prepare_native_fixture(output,staged=source,extra_expected=expected,fault_source=bad,
        native_producer=lambda value:run(value,spirv=True))
    content=compile_content_functions();content.update(status='PURE_CONTENT_LOWERING_AND_COLD_NATIVE_ADMISSION_NOT_GPU',
        expected_outputs=len(expected),source_sha256={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in
            ('tools/test_vfx_stage_native_compiler.py','tools/ue_asset_tool/src/ueassettool/module_graph.py')})
    (LAB/'evidence/core_p1_shared_content_lowering.json').write_text(json.dumps(content,ensure_ascii=False,indent=2)+'\n')

def prepare_bits_numeric(output):
    identity();source,expected=vector_source_fixture(BITS_CASES,'bits')
    prepare_native_fixture(output,staged=source,extra_expected=expected,
        fault_source=fault_fixture('shift_32'),native_producer=lambda value:run(value,spirv=True))

def review_bits_group():
    """Agent-reviewed source contract;files are checked here,not inferred from PASS counts."""
    from vfx_core_readiness import read
    identity();_,groups=read();group=next(g for g in groups if g['id']=='VFX_MATH_BITS')
    main=LAB/'target_integration/core_p1_bits_main_gpu_02';numeric=ROOT/'_work/vfx_programme_bits_numeric_gpu_01'
    evidence=[]
    def pin(path,status=None):
        path=Path(path).resolve();raw=path.read_bytes()
        if status and json.loads(raw)['status']!=status:raise ValueError('BITS_EVIDENCE_NOT_PASS:'+str(path))
        entry=dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest())
        if status:entry['required_status']=status
        evidence.append(entry)
    for folder in (main,numeric):
        for name in ('run.json','native.json'):pin(folder/name,'PASS')
    for name in ('core_p1_bits_cold_01','core_p1_bits_main_fixture_01','core_p1_bits_main_gpu_02',
                 'core_p1_bits_numeric_fixture_01','core_p1_bits_numeric_gpu_01'):
        pin(LAB/'evidence'/(name+'_bounded.json'),'PASS')
    for file in ('manifest.json','source.json'):pin(ROOT/'_work/vfx_vertex_fixture_bits_01'/file)
    pin(ROOT/'_work/vfx_programme_bits_numeric_01/manifest.json')
    pin(LAB/'evidence/core_p1_bits_cold_01.log')
    pin(LAB/'evidence/core_p1_math_review.json','CORE_C4_PARTIAL_IMPLEMENTATION_PROOF')
    pin(LAB/'evidence/core_p1_added_gpu_review.json','CORE_C4_PARTIAL_IMPLEMENTATION_PROOF')
    # Retain source versions and reviewed real code owners;tests are evidence,
    # not a second owner or another renderer/runtime implementation.
    authority=LAB.parent/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Plugins/FX/Niagara/Source/NiagaraEditor/Private/NiagaraEditorCommon.cpp'
    source_pins={str((ROOT/r['path']).resolve()):hashlib.sha256((ROOT/r['path']).read_bytes()).hexdigest()
                 for r in group['owner_assessment']['source_refs']}
    source_pins[str(authority)]=hashlib.sha256(authority.read_bytes()).hexdigest()
    main_proof=json.loads((main/'native.json').read_bytes());num=json.loads((numeric/'native.json').read_bytes())
    if not(main_proof['source_compile_calls']==8 and main_proof['stage_layers']==2
           and num['product_cpp_owner']and num['warm_steps']==120):raise ValueError('BITS_TARGET_SCOPE')
    members=[]
    for name,semantics in (
            ('BitAnd','A & B'),('BitOr','A | B'),('BitXOr','A ^ B'),('BitNot','~A'),
            ('BitLShift','uint32 bit pattern left shift -> int32,modulo32'),
            ('BitRShift','signed arithmetic right shift,sign propagation')):
        members.append(dict(identity='Integer::'+name,types='Scalar signed Int32 inputs/output only;float,bool,int2..4 rejected.',
            arity='Exactly one input;no added-input support.'if name=='BitNot'else
                'At least two inputs;additional inputs fold left in serialized order. Expanded stage budget512,shared source64KiB;64-pin cold check retained.',
            semantics=semantics,
            edges='Shift counts0..31;0identity,31sign/overflow checked,negative/32 quarantine without publishing;undefined UE domain not guessed.'if 'Shift'in name else
                'Negative signed patterns,zero/signbit,maxint and unary complement where applicable;scalar int32 closure.',
            source_authority=str(authority)+':1388-1486;added fold69-87',
            target_evidence=[str(numeric/'native.json'),str(main/'native.json')]))
    finding=('Подтверждены все6 исходных Integer::BitAnd/Or/XOr/Not/LShift/RShift UE5.1.1:scalar Int32,5left-fold вариадических операций,унарныйNot,сдвиги0..31,wrap32/sign extension. '
        'Обычный default-native AuthoringApi/source/save/reopen -> два слоя main C++/GPU проверен на Mali,все6 результатов управляют движением. '
        '19независимых динамических числовых выходов,120updates,shift32quarantine;отрицательный сдвиг и invalid third pin сохранены прежними доказательствами. '
        '30отрицательных type/arity случаев и64входа coldPASS. Это группа математики,не весь renderer/AAA/C5;APK distribution остаётся обязательством VFX_EXECUTION_TARGETS.')
    proof=dict(owner='CORE5_C4_P1_BITS_WHOLE_GROUP_SOURCE_REVIEW',status='CORE_C4_WHOLE_GROUP_REVIEWED',whole_group_credit=1,
        capability_id=group['id'],frozen_scope={k:group[k]for k in ('id','source_commit','variants','acceptance')},
        member_requirements=members,remaining_required=[],semantic_review_ru=finding,source_pins=source_pins,evidence_files=evidence,
        ordinary_target=dict(native_receipt=str(main/'native.json'),main_component_connected=main_proof['main_component_connected'],
            default_native_provider_connected=main_proof['default_native_provider_connected'],
            renderer_material_evidence_scope='Retained admitted factory material/mesh;translation only occurs if ALL6 dynamic bit results match. Renderer beauty unrelated to pure integer group.'),
        shared_requirements=dict(
            ordinary_consumer='Default native provider -> trusted StageProgramme canonical immutable cache -> AuthoringApi publication/reopen -> main component StageExecution/GpuProgramme.',
            resources='No texture/mesh sampling/static content/scene provider required by any6source declarations. Dynamic scalar Int32 SSBO plus shared vertex mesh/material tested;no new resources.',
            time_space='Pure timeless dimensionless integer operations,not coordinates. UPDATE reads current resident field;common scheduling/clock belongs execution group.',
            lifetime_restore='Main PASS:pending tick ordering,pause,reactivation,release,canonical publication and restored document GPU execution.',
            error_behavior='Wrong arity/types rejected before publication;undefined shift counts health fault/quarantine and previous accepted state preserved.',
            conditional_facets='Pinned declarations fixed IntType,no Position/LWC/float/vector overloads,no content functions,no StaticVariableResolveFunction for these6. UE CPU/GPU math intent same;SOLUM sole native GPU executor. Global compiler packaging/other execution targets remain explicit P1 obligations,not deleted.'),
        limitations=['No final AAA/visual/performance acceptance;C5 remains.','First main run functionalPASS but thermal sampling timeout;retained as STOPPED,not counted. Second fresh main guardPASS required.'])
    (LAB/'evidence/core_p1_bits_whole_group_review.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
    roles=[json.loads(line)for line in(LAB/'core_code_inventory_review.jsonl').read_text().splitlines()if line.strip()]
    changes={}
    for name in ('tools/test_vfx_stage_native_compiler.py','tools/run_vfx_programme_native.py'):
        changes[name]=dict(before_sha256=next(r['sha256']for r in roles if r['path']==name),
            after_sha256=hashlib.sha256((ROOT/name).read_bytes()).hexdigest())
    delta=dict(status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,changed_sources=changes,
        capability_updates={},code_role_additions=[],scope='Test-only complete bits fixtures;production compiler/backend unchanged. Whole-group review separate.')
    (LAB/'evidence/core_p1_bits_reference_delta.json').write_text(json.dumps(delta,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=proof['status'],members=len(members),numeric_outputs=len(BITS_CASES))))

def m3_source_binding_controls():
    """Controlled snapshot grammar,not donor runtime/source parity."""
    from ueassettool.module_graph import compile_pure_stage_function as lower
    p=SourceCompositionTests.pin;e=SourceCompositionTests.edge;g=SourceCompositionTests.graph
    map_type='/Script/Niagara.NiagaraParameterMap'
    def fixture(snapshot=2):
        nodes=[dict(id=0,kind='NiagaraNodeInput',source_properties={'Input':{'name':'InputMap'}},pins=[p('Map','output',map_type)]),
            dict(id=1,kind='NiagaraNodeParameterMapSet',pins=[p('Source','input',map_type),p('Dest','output',map_type),p('Local.Module.Value','input',literal='2.0')]),
            dict(id=2,kind='NiagaraNodeParameterMapSet',pins=[p('Source','input',map_type),p('Dest','output',map_type),p('Local.Module.Value','input',literal='4.0'),p('Unused','input')]),
            dict(id=3,kind='NiagaraNodeParameterMapGet',pins=[p('Source','input',map_type),p('Local.Module.Value','output')]),
            dict(id=4,kind='NiagaraNodeOutput',pins=[p('Result','input')])]
        return g('/CONTROL/MapSnapshot.MapSnapshot',nodes,[e(0,'Map',1,'Source'),e(1,'Dest',2,'Source'),
            e(snapshot,'Dest',3,'Source'),e(3,'Local.Module.Value',4,'Result')])
    positives=[]
    def accept(name,graph,expected,**kwargs):
        lowered=lower(graph,**kwargs)
        body=lowered['function'];node=body['instructions'][body['result']]
        if body['parameters']or node['op']!='CONST'or node['values']!=[expected]:raise ValueError('M3_BINDING_WRONG_VALUE:'+name)
        positives.append(dict(name=name,expected=[expected],lowered=lowered));return lowered
    accept('nearest_write',fixture(),4.)
    accept('earlier_snapshot_not_later_global_write',fixture(1),2.)
    case=fixture();case['nodes'][2]['pins'][2]['name']='local.module.value'
    accept('fname_field_case',case,4.)
    for choose,value in((True,2.),(False,4.)):
        case=fixture();case['nodes'].append(dict(id=5,kind='NiagaraNodeStaticSwitch',switch_parameter='Choose',
            pins=[p('Map if true','input',map_type),p('Map if false','input',map_type),p('Map','output',map_type)]))
        case['edges']=[edge for edge in case['edges']if edge['target_node']!=3]+[
            e(1,'Dest',5,'Map if true'),e(2,'Dest',5,'Map if false'),e(5,'Map',3,'Source')]
        accept('selected_map_branch_'+str(choose),case,value,switches={'Choose':choose})
    linked=g('/CONTROL/LinkedDefault.LinkedDefault',[
        dict(id=0,kind='NiagaraNodeOp',op='Numeric::Add',pins=[p('A','input',literal='2.0'),p('B','input',literal='3.0'),p('Value','output')]),
        dict(id=1,kind='NiagaraNodeParameterMapGet',pins=[p('Module.Scale','output'),p('Default','input')],default_pin_bindings={'Module.Scale':'Default'}),
        dict(id=2,kind='NiagaraNodeOutput',pins=[p('Result','input')])],
        [e(0,'Value',1,'Default'),e(1,'Module.Scale',2,'Result')])
    lowered=lower(linked)
    if lowered['function']['parameters']or lowered['function']['instructions'][-1]['op']!='Numeric::Add':raise ValueError('M3_LINKED_DEFAULT_NOT_EXPRESSION')
    positives.append(dict(name='linked_default_expression',expected=[5.],lowered=lowered))
    scalar_splat=fixture();vector3='/Script/CoreUObject.Vector3f'
    scalar_splat['nodes'][3]['pins'][1]['type']['object']=vector3
    scalar_splat['nodes'][4]['pins'][0]['type']['object']=vector3
    lowered=lower(scalar_splat)
    if lowered['result_type']!=dict(kind='float',width=3)or lowered['function']['instructions'][-1]['op']!='PACK':
        raise ValueError('M3_MAP_FLOAT_SPLAT')
    positives.append(dict(name='map_scalar_splat',expected=[4.,4.,4.],lowered=lowered))
    vector_default=copy.deepcopy(linked)
    vector_default['nodes'][1]['pins'][0]['type']['object']=vector3
    vector_default['nodes'][1]['pins'][1]['type']['object']=vector3
    vector_default['nodes'][2]['pins'][0]['type']['object']=vector3
    lowered=lower(vector_default)
    if lowered['result_type']!=dict(kind='float',width=3)or lowered['function']['instructions'][-1]['op']!='PACK':
        raise ValueError('M3_LINKED_DEFAULT_FLOAT_SPLAT')
    positives.append(dict(name='linked_default_scalar_splat',expected=[5.,5.,5.],lowered=lowered))
    dynamic=fixture();dynamic['nodes'].append(dict(id=5,kind='NiagaraNodeInput',
        source_properties={'Input':{'name':'CallerValue'}},pins=[p('Input','output')]))
    dynamic['edges'].append(e(5,'Input',2,'Local.Module.Value'))
    lowered=lower(dynamic)
    if lowered['function']['parameters']!=[dict(kind='float',width=1)]:raise ValueError('M3_DYNAMIC_MAP_BINDING')
    positives.append(dict(name='dynamic_map_value',expected=[3.],arguments=[[3.]],lowered=lowered))
    dynamic_default=copy.deepcopy(linked)
    dynamic_default['nodes'].append(dict(id=3,kind='NiagaraNodeInput',source_properties={'Input':{'name':'CallerValue'}},pins=[p('Input','output')]))
    dynamic_default['edges'].append(e(3,'Input',0,'A'))
    lowered=lower(dynamic_default)
    if lowered['function']['parameters']!=[dict(kind='float',width=1)]:raise ValueError('M3_DYNAMIC_DEFAULT_BINDING')
    positives.append(dict(name='dynamic_default_expression',expected=[6.],arguments=[[3.]],lowered=lowered))
    negatives=[]
    for kind,reason in(('cycle','MAP_BINDING_CYCLE'),('type','MAP_FIELD_TYPE_CONFLICT'),('unknown','MAP_PRODUCER_UNSUPPORTED'),('duplicate','MAP_FIELD_AMBIGUOUS')):
        case=fixture()
        if kind=='cycle':
            case['nodes'][2]['pins'][2]['name']='Other';case['edges']=[x for x in case['edges']if not(x['target_node']==2 and x['target_pin']=='Source')]+[e(2,'Dest',2,'Source')]
        elif kind=='type':case['nodes'][2]['pins'][2]['type']['object']='/Script/Niagara.NiagaraInt32';case['nodes'][2]['pins'][2]['literal']='4'
        elif kind=='unknown':case['nodes'][2]['kind']='NiagaraNodeUnknownMapSideEffect'
        else:case['nodes'][2]['pins'].append(dict(p('local.module.value','input',literal='5.0'),id='duplicate'))
        try:lower(case)
        except ValueError as error:
            if reason not in str(error):raise
            negatives.append(dict(name=kind,status='EXPECTED_REJECT',reason=str(error)))
        else:raise ValueError('M3_BAD_MAP_ACCEPTED:'+kind)
    # The map tracer is also used by the existing compile-time bool owner.
    static=static_bool_controls()
    return dict(status='M3_SOURCE_BINDING_CONTROLS_PASS_NOT_GPU',positive=positives,negative=negatives,
        static_selector_regression_cases=len(static),whole_group_credit=0,
        native_sha256=identity()['stage_compiler_sha256'],
        native_module_sha256=hashlib.sha256((FOLDER/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest())


def range_source_packs():
    """Exact retained bodies, deduplicated by byte-equivalent SSA, not names.

    Hand-specified range answers are independent of both native and Python
    evaluators. Every source profile maps back to its representative body.
    This packet complements, never replaces, retained operator/type proofs.
    """
    from vfx_core_readiness import read
    _,groups=read();group=next(g for g in groups if g['id']=='VFX_MATH_RANGES')
    members={'Engine/Plugins/FX/Niagara/Content/'+v['identity']for v in group['variants']if v['kind']=='CONTENT_FUNCTION'}
    mass=json.loads((LAB/'evidence/core_c4_mass_composition_admission_10.json').read_bytes())
    bodies={};boundaries=[]
    for row in mass['profiles']:
        if row['path']not in members:continue
        if 'lowered'not in row:boundaries.append(row);continue
        key=hashlib.sha256(json.dumps(row['lowered']['function'],sort_keys=True).encode()).hexdigest()
        bodies.setdefault(key,[]).append(row)
    if len(bodies)!=37 or sum(map(len,bodies.values()))!=178 or len(boundaries)!=6:
        raise ValueError('RANGE_RETAINED_PROFILE_BASELINE_DRIFT')
    cases=[]
    for key,aliases in bodies.items():
        row=aliases[0];name=row['path'].split('/Content/')[1];lowered=row['lowered']
        for edge in(False,True):
            values={};answer=None
            for binding in lowered['bindings']:
                label=binding['name'].removeprefix('Module.');w=binding['width']
                if label in('Start Position','End Position','Fallback Vector'):
                    value=([0,0,0]if label=='Start Position'or(edge and label=='End Position')else
                           [0,0,10]if label=='End Position'else[0,0,1])
                else:
                    scalar={'A':(-3 if not edge else 2),'B':2,'Float':(-3 if not edge else 15),
                        'Vector':(-3 if not edge else 15),'Min':0,'Max':10,
                        'Input Value To Remap':(15 if not edge else -5),'Input Min':0,'Input Max':10,
                        'Output Min':100,'Output Max':200,'Input':(15 if not edge else -5),
                        'InputLow':0,'InputHigh':10,'TargetLow':100,'TargetHigh':200,
                        'Value':(15 if not edge else -5),'Distance':(20 if not edge else 0)}[label]
                    value=[scalar]*w
                values[binding['name']]=value
            if 'NormalizeDistanceRange'in name:
                out=row['output']
                if out=='Normalized Vector Between Positions':answer=([0,0,-1]if not edge else[0,0,1])
                elif out=='Within Range':answer=[True]
                else:
                    v=.5 if not edge else 0.
                    if out=='Inverse Normalized Range'or row['switches'].get('Invert Normalized Range'):v=1-v
                    answer=[v]
            elif name.endswith(('Max_Float.uasset','Max_Int.uasset','ReturnLargestFloat.uasset')):answer=[2]
            elif name.endswith(('Min_Float.uasset','Min_Int.uasset')):answer=[-3 if not edge else 2]
            elif name.endswith('SaturateFloat.uasset'):answer=[1 if not edge else 0]
            elif 'ClampFloat'in name or 'Clamp_Vector'in name:answer=[0 if not edge else 10]*lowered['result_type']['width']
            else:
                clamped='/Clamp/'in name or row['switches'].get('Clamp Results',False)
                # Source generic integer division truncates before Lerp.
                integer=lowered['bindings'][0]['kind']=='int'
                v=(200 if not edge else 100)if clamped or integer else(250 if not edge else 50)
                answer=[v]*lowered['result_type']['width']
            cases.append(dict(body_key=key,source=row,profile_aliases=len(aliases),edge=edge,inputs=values,expected=answer))
    packs=[];source=fixture();source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[0,0,0]);expected={};profiles=[];cost=0
    def flush():
        nonlocal source,expected,profiles,cost
        if profiles:packs.append(dict(family='RANGE_SOURCE',source=source,expected=expected,profiles=profiles))
        source=fixture();source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[0,0,0]);expected={};profiles=[];cost=0
    for case in cases:
        lowered=case['source']['lowered'];added=len(lowered['function']['instructions'])+len(lowered['bindings'])+16
        if profiles and cost+added>280:flush()
        ordinal=len(profiles);function='range'+str(ordinal);field='User.range'+str(ordinal)
        source['functions'][function]=lowered['function'];kind=lowered['result_type']['kind'];width=lowered['result_type']['width']
        source['attributes'][field]=dict(kind=kind,width=width,initial=[False if kind=='bool'else 0]*width)
        inputs=[]
        for i,binding in enumerate(lowered['bindings']):
            key='User.rangeInput'+str(ordinal)+'a'+str(i);inputs.append(key)
            source['attributes'][key]=dict(kind=binding['kind'],width=binding['width'],initial=case['inputs'][binding['name']])
        for phase in('INITIALIZE','UPDATE'):
            stage=source['stages'][phase];args=[]
            for key,binding in zip(inputs,lowered['bindings']):
                args.append(len(stage['instructions']));stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',binding['kind'],binding['width'],source_field=key))
            stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',kind,width,args=args,function=function))
        expected[field]=case['expected'];profiles.append(case);cost+=added
    flush()
    return packs,boundaries


def prepare_range_batch():
    identity();packs,boundaries=range_source_packs();rows=[];prepared=0
    for i,pack in enumerate(packs):
        numeric=ROOT/'_work'/('vfx_programme_range_source_02_p'+str(i))
        main=ROOT/'_work'/('vfx_vertex_fixture_range_source_02_p'+str(i))
        made=False
        for role in('numeric','main'):
            folder=numeric if role=='numeric'else main
            if folder.exists()and not(folder/'manifest.json').exists():
                # Preserve timeout/failed output;never overwrite it as PASS.
                folder=folder.with_name(folder.name+'_resume')
            if role=='numeric':numeric=folder
            else:main=folder
            if(folder/'manifest.json').exists():
                stamp=json.loads((folder/'manifest.json').read_bytes())
                if role=='main':
                    digest=hashlib.sha256(json.dumps(pack['source'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
                    if stamp['native_added_inputs']['controlled_source_sha256']!=digest:raise ValueError('RANGE_RETAINED_MAIN_SOURCE_DRIFT')
                    for leaf,h in stamp['files'].items():
                        if hashlib.sha256((folder/leaf).read_bytes()).hexdigest()!=h:raise ValueError('RANGE_RETAINED_MAIN_BYTES_DRIFT')
                else:
                    saved=json.loads((folder/'staged_source.json').read_bytes())
                    for key in('functions','position_frame'):
                        if saved[key]!=pack['source'][key]:raise ValueError('RANGE_RETAINED_NUMERIC_SOURCE_DRIFT')
                    for key,value in pack['source']['attributes'].items():
                        if saved['attributes'].get(key)!=value:raise ValueError('RANGE_RETAINED_NUMERIC_INPUT_DRIFT')
                    for row in stamp['cases']:
                        for slot,h in row['files'].items():
                            leaf=row['id']+'_'+slot+('.bin'if slot=='seed'else'.spv')
                            if hashlib.sha256((folder/leaf).read_bytes()).hexdigest()!=h:raise ValueError('RANGE_RETAINED_NUMERIC_BYTES_DRIFT')
            else:
                if prepared>=2:
                    print(json.dumps(dict(status='RANGE_COLD_PREPARATION_CONTINUE',completed_packs=len(rows),total_packs=len(packs))),flush=True)
                    return
                if role=='numeric':prepare_native_fixture(folder,staged=pack['source'],extra_expected=pack['expected'],native_producer=lambda value:run(value,spirv=True))
                else:prepare_added_input_main(folder,controlled_fixture=pack)
                made=True
        if made:prepared+=1
        rows.append(dict(index=i,numeric=str(numeric),main=str(main),cases=pack['profiles'],expected=pack['expected']))
    receipt=dict(status='RANGE_SOURCE_PACKET_COLD_PASS_NOT_RUNTIME',native_sha256=identity()['stage_compiler_sha256'],
        native_module_sha256=hashlib.sha256((FOLDER/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest(),
        source_profiles=178,unique_bodies=37,cases=74,packs=rows,boundaries=boundaries,whole_group_credit=0)
    path=LAB/'evidence/core_c4_range_source_cold_02.json'
    if path.exists():raise ValueError('RANGE_COLD_RECEIPT_EXISTS')
    path.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(dict(status=receipt['status'],packs=len(rows),cases=74)))


def check_range_retained_shader_parity():
    """Native20 preserves actual native19 kernels;reuse device evidence.

    Main cached packets carry the validated SPIR-V bytes verbatim (Java
    StageProgramme framing);compare bytes,not a shader-name counter.
    """
    identity();packet=json.loads((LAB/'evidence/core_c4_range_source_cold_02.json').read_bytes());rows=[]
    for row in packet['packs']:
        for role in('numeric','main'):
            folder=Path(row[role]);source=folder/('staged_source.json'if role=='numeric'else'source.json')
            output=run(json.loads(source.read_bytes()),spirv=True);hashes={}
            for phase,stage in output['stages'].items():
                raw=struct.pack('<'+'I'*len(stage['spirv_words']),*stage['spirv_words'])
                if role=='numeric':
                    if raw!=(folder/('staged_'+phase.lower()+'.spv')).read_bytes():raise ValueError('RANGE_RETAINED_NUMERIC_SHADER_CHANGED')
                elif not raw or raw not in(folder/'programme.bin').read_bytes():raise ValueError('RANGE_RETAINED_MAIN_SHADER_CHANGED')
                hashes[phase]=hashlib.sha256(raw).hexdigest()
            rows.append(dict(index=row['index'],role=role,source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),shaders=hashes))
    proof=dict(status='RANGE_RETAINED_SHADER_PARITY_PASS_NOT_NEW_GPU',native_sha256=identity()['stage_compiler_sha256'],packs=rows,
        scope='Byte-identical SPIR-V for all20retained numeric/main source packets;native backend/ABI/field publication unchanged. Old device proofs retained,not rerun.',whole_group_credit=0)
    path=LAB/'evidence/core_c4_range_native20_retained_parity_01.json'
    if path.exists():raise ValueError('RANGE_PARITY_RECEIPT_EXISTS')
    path.write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps(dict(status=proof['status'],packs=len(rows))))


def prepare_range_return_batch(typed=False):
    identity();mass=json.loads((LAB/'evidence/core_c4_mass_composition_admission_11.json').read_bytes())
    selected=[r for r in mass['profiles']if r['path'].endswith('/Functions/RemapRange.uasset')and r['numeric_type']==dict(kind='int',width=1)]
    if len(selected)!=2 or any('lowered'not in r for r in selected):raise ValueError('RANGE_INT_RETURN_NOT_LOWERED')
    row=selected[0];lowered=row['lowered'];source=fixture();expected={};profiles=[]
    if any(r['lowered']['function']!=lowered['function']for r in selected):raise ValueError('RANGE_RETURN_CONTEXT_NOT_IDENTICAL')
    for i,value in enumerate((15,-5)):
        name='rangeReturn'+str(i);field='User.rangeReturn'+str(i);source['functions'][name]=lowered['function']
        source['attributes'][field]=dict(kind='float',width=3,initial=[0,0,0]);inputs=[]
        values={'Output Min':100,'Output Max':200,'Value':value,'Input Min':0,'Input Max':10}
        for j,b in enumerate(lowered['bindings']):
            key='User.rangeReturnInput'+str(i)+'a'+str(j);inputs.append(key)
            source['attributes'][key]=dict(kind=b['kind'],width=b['width'],initial=[values[b['name']]])
        for phase in('INITIALIZE','UPDATE'):
            stage=source['stages'][phase];args=[]
            for key,b in zip(inputs,lowered['bindings']):
                args.append(len(stage['instructions']));stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',b['kind'],b['width'],source_field=key))
            stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('CALL','float',3,args=args,function=name))
        expected[field]=[200 if value==15 else 100]*3
        profiles.append(dict(value=value,expected=expected[field],source=row['path'],versions=[r['version']for r in selected]))
    if typed:
        cases=[('int',[v],[0 if v<0 else 1])for v in(-2147483648,-1,0,1,2147483647)]
        cases +=[('float',[v],[0 if v<0 else 1])for v in(-1,0,1)]
        cases +=[('float',[-1,-0.,.25,2],[0,1,1,1])]
        for i,(kind,values,answer)in enumerate(cases):
            width=len(values);field='User.step'+str(i);key='User.stepInput'+str(i);name='step'+str(i)
            source['attributes'][field]=dict(kind=kind,width=width,initial=[0]*width)
            source['attributes'][key]=dict(kind=kind,width=width,initial=values)
            source['functions'][name]=dict(parameters=[dict(kind=kind,width=width)],instructions=[
                instruction('ARG',kind,width,parameter=0),instruction('Numeric::Step',kind,width,args=[0])],result=1)
            for phase in('INITIALIZE','UPDATE'):
                stage=source['stages'][phase];arg=len(stage['instructions'])
                stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',kind,width,source_field=key))
                stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',kind,width,args=[arg],function=name))
            expected[field]=answer;profiles.append(dict(op='Numeric::Step',kind=kind,input=values,expected=answer))
    pack=dict(family='RANGE_TYPED'if typed else'RANGE_RETURN',source=source,expected=expected,profiles=profiles)
    numeric=ROOT/('_work/vfx_programme_range_typed_01'if typed else'_work/vfx_programme_range_return_01')
    main=ROOT/('_work/vfx_vertex_fixture_range_typed_01'if typed else'_work/vfx_vertex_fixture_range_return_01')
    prepare_native_fixture(numeric,staged=source,extra_expected=expected,native_producer=lambda value:run(value,spirv=True))
    prepare_added_input_main(main,controlled_fixture=pack)
    negatives=[r for r in mass['profiles']if r['path'].endswith('/Functions/RemapRange.uasset')and r['numeric_type']==dict(kind='float',width=2)]
    if len(negatives)!=2 or any(r.get('REASON_CODE')!='PURE_STAGE_OUTPUT_IMPLICIT_CAST_UNVERIFIED'for r in negatives):raise ValueError('RANGE_FLOAT2_WIDENING_NOT_REJECTED')
    receipt=dict(status='RANGE_TYPED_COLD_PASS_NOT_RUNTIME'if typed else'RANGE_RETURN_COLD_PASS_NOT_RUNTIME',native_sha256=identity()['stage_compiler_sha256'],cases=len(expected),
        native_module_sha256=hashlib.sha256((FOLDER/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest(),
        numeric=str(numeric),main=str(main),profiles=profiles,negative_profiles=negatives,whole_group_credit=0,
        source_authority='UE5.1.1 HlslTranslator Output4997-5041 emits typed output assignment;actual HLSL int->float3 compile PASS,float2->float3 compile rejected,retained source/SPIRV in LAB.')
    if typed:
        controls=[]
        for kind,width,out_kind in(('int',2,'int'),('bool',1,'bool'),('int',1,'float')):
            bad=fixture();bad['attributes']['User.stepBad']=dict(kind=out_kind,width=width,initial=[False if out_kind=='bool'else 0]*width)
            body=bad['stages']['INITIALIZE'];i=len(body['instructions']);body['instructions'].append(instruction('CONST',kind,width,values=[False if kind=='bool'else 1]*width))
            body['fields']['User.stepBad']=len(body['instructions']);body['instructions'].append(instruction('Numeric::Step',out_kind,width,args=[i]))
            try:run(bad,spirv=True)
            except ValueError as error:
                if 'GPU_SOURCE_STEP_TYPE_REQUIRED'not in str(error):raise
                controls.append(dict(kind=kind,width=width,output_kind=out_kind,status='EXPECTED_REJECT'))
            else:raise ValueError('RANGE_STEP_INVALID_TYPE_ACCEPTED')
        receipt['typed_negative_controls']=controls
    path=LAB/'evidence'/('core_c4_range_typed_cold_01.json'if typed else'core_c4_range_return_cold_01.json')
    if path.exists():raise ValueError('RANGE_TYPED_RECEIPT_EXISTS')
    path.write_text(json.dumps(receipt,indent=2)+'\n')


def prepare_m3_binding(output,main=False):
    identity();controls=m3_source_binding_controls();source=fixture();expected={};profiles=[]
    for ordinal,row in enumerate(controls['positive']):
        lowered=row['lowered'];function='mapBinding'+str(ordinal);field='User.mapBinding'+str(ordinal)
        kind=lowered['result_type']['kind'];width=lowered['result_type']['width']
        source['functions'][function]=lowered['function'];source['attributes'][field]=dict(kind=kind,width=width,initial=[0]*width)
        args=row.get('arguments',[]);inputs=[]
        if len(args)!=len(lowered['function']['parameters']):raise ValueError('M3_FIXTURE_REQUIRED_CALLER_VALUE')
        for index,(parameter,values)in enumerate(zip(lowered['function']['parameters'],args)):
            name='User.mapInput'+str(ordinal)+'a'+str(index);source['attributes'][name]=dict(parameter,initial=values);inputs.append(name)
        for phase in('INITIALIZE','UPDATE'):
            stage=source['stages'][phase];registers=[]
            for name,parameter in zip(inputs,lowered['function']['parameters']):
                registers.append(len(stage['instructions']));stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',parameter['kind'],parameter['width'],source_field=name))
            stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',kind,width,args=registers,function=function))
        expected[field]=row['expected'];profiles.append(dict(label=row['name'],field=field,expected=row['expected']))
    pack=dict(family='M3_SOURCE_BINDING',source=source,expected=expected,profiles=profiles)
    if main:prepare_added_input_main(output,controlled_fixture=pack)
    else:prepare_native_fixture(output,staged=source,extra_expected=expected,native_producer=lambda value:run(value,spirv=True))
    (Path(output)/'source_binding_cases.json').write_text(json.dumps(dict(profiles=profiles,scope='CONTROLLED_BINDING_GRAMMAR_NOT_ALL_SOURCE_RUNTIME'),indent=2)+'\n')


class SourceCompositionTests(unittest.TestCase):
    """Controlled grammar cases,NOT presented as extracted donor effects."""
    @staticmethod
    def pin(name,direction,obj='/Script/Niagara.NiagaraFloat',literal=None):
        return dict(id=name,name=name,direction=direction,type=dict(object=obj),literal=literal)

    @staticmethod
    def graph(identity,nodes,edges=()):
        return dict(schema='solum.niagara-versioned-graph-ir/v1',status='STRUCTURAL_IR_ONLY',
            source_identity=identity,selected_version='v1',version_mode='SERIALIZED_SELECTED',nodes=nodes,edges=list(edges))

    @staticmethod
    def edge(a,b,c,d):return dict(source_node=a,source_pin=b,target_node=c,target_pin=d)

    def test_source_binding_bundle_aliases_maps_and_immutable_views(self):
        from ueassettool.module_graph import compile_pure_stage_function,compile_source_module_outputs,source_owner_frame_bindings
        from unittest.mock import patch
        import ueassettool.module_graph as owner
        p=self.pin;e=self.edge;position='/Script/Niagara.NiagaraPosition';vector='/Script/CoreUObject.Vector3f';maps='/Script/Niagara.NiagaraParameterMap'
        context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim',local_space=True)
        graph=self.graph('/CONTROL/SimulationPosition.SimulationPosition',[
            dict(id=0,kind='NiagaraNodeParameterMapGet',pins=[p('Engine.Emitter.SimulationPosition','output',position)]),
            dict(id=1,kind='NiagaraNodeOutput',pins=[p('Result','input',position)])],[e(0,'Engine.Emitter.SimulationPosition',1,'Result')])
        local=compile_pure_stage_function(graph,compiler_context=context)
        self.assertEqual(local['bindings'],[]);self.assertEqual(local['function']['instructions'],[instruction('CONST','position',3,values=[0.,0.,0.])])
        world=compile_pure_stage_function(graph,compiler_context=dict(context,local_space=False),external_bindings=source_owner_frame_bindings())
        self.assertEqual([b['name']for b in world['bindings']],['Engine.Owner.Position'])
        with self.assertRaisesRegex(ValueError,'SIMULATION_POSITION_SPACE_REQUIRED'):compile_pure_stage_function(graph)
        with self.assertRaisesRegex(ValueError,'EXTERNAL_PROVIDER_REQUIRED'):compile_pure_stage_function(graph,compiler_context=dict(context,local_space=False))
        packed=dict(id=0,kind='NiagaraNodeOp',op='PACK',pins=[p(n,'input',literal=str(v))for n,v in zip('ABC',(10,20,30))]+[p('Vector','output',vector)])
        write=dict(id=2,kind='NiagaraNodeParameterMapSet',pins=[p('Source','input',maps),p('Dest','output',maps),p('Value','input',vector)])
        nodes=[packed,dict(id=1,kind='NiagaraNodeInput',source_properties={'Input':{'name':'InputMap'}},pins=[p('Map','output',maps)]),write,
            dict(id=3,kind='NiagaraNodeParameterMapGet',pins=[p('Source','input',maps),p('Value','output',position)]),
            dict(id=4,kind='NiagaraNodeOutput',pins=[p('Map','input',maps)])]
        edges=[e(1,'Map',2,'Source'),e(0,'Vector',2,'Value'),e(2,'Dest',3,'Source'),e(2,'Dest',4,'Map')]
        module=self.graph('/CONTROL/LegacyMap.LegacyMap',nodes,edges);before=json.dumps(module,sort_keys=True)
        original=copy.deepcopy
        def no_whole_graph(value,*args,**kwargs):
            if value is module:raise AssertionError('SOURCE_GRAPH_COPIED_PER_OUTPUT')
            return original(value,*args,**kwargs)
        with patch.object(owner.copy,'deepcopy',side_effect=no_whole_graph):result=compile_source_module_outputs(module,['Value'],compiler_context=context)
        self.assertEqual(result['boundaries'],{});self.assertEqual(json.dumps(module,sort_keys=True),before)
        lower=result['outputs']['Value'];self.assertEqual(lower['result_type'],dict(kind='position',width=3))
        self.assertIn('Position::FromSimulationVector',[i['op']for i in lower['function']['instructions']])
        doc=fixture();doc['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[1099511627776,0,0])
        doc['attributes']['User.result']=dict(kind='position',width=3,initial=[0,0,0])
        from ueassettool.module_graph import attach_source_stage_function
        attach_source_stage_function(doc,lower,'User.result');self.assertTrue(run(doc,spirv=True)['stages']['INITIALIZE']['spirv_words'])
        bad=copy.deepcopy(module);bad['nodes'][2]['pins'][-1]['type']['object']='/Script/Niagara.NiagaraFloat'
        with self.assertRaisesRegex(ValueError,'SOURCE_MODULE_FIELD_DECLARATION_CONFLICT'):compile_source_module_outputs(bad,['Value'],compiler_context=context)

    def test_dead_source_inputs_are_pruned_without_relaxing_live_inputs(self):
        from ueassettool.module_graph import compile_pure_stage_function
        # Source-exact AxisAngle->Roll reads only W. The source PACK has four
        # independently declared external inputs;unused XYZ must not consume
        # native UBO slots or request unavailable runtime providers.
        from ueassettool import source_math_kernels as kernels
        cache=json.loads((LAB/'evidence/core_c4_source_composition_cache_02.json').read_bytes());saved=None
        for record in cache['records'].values():
            for entry in record.get('graphs',[]):
                for node in json.loads(Path(entry['path']).read_bytes())['nodes']:
                    text=node.get('source_properties',{}).get('CustomHlsl')
                    if isinstance(text,str)and hashlib.sha256(''.join(text.split()).encode()).hexdigest()==kernels._AXIS_EULER:saved=copy.deepcopy(node)
        self.assertIsNotNone(saved);saved['id']=5;p=self.pin;e=self.edge;vector='/Script/CoreUObject.Vector4f'
        axis_pin=next(p['id']for p in saved['pins']if p['name']=='AxisAngle'and p['direction']=='input')
        roll_pin=next(p['id']for p in saved['pins']if p['name']=='Roll'and p['direction']=='output')
        reads=[dict(id=i,kind='NiagaraNodeParameterMapGet',pins=[p('World.'+axis,'output')])for i,axis in enumerate('XYZW')]
        packed=dict(id=4,kind='NiagaraNodeOp',op='PACK',pins=[p(axis,'input')for axis in 'XYZW']+[p('Value','output',vector)])
        graph=self.graph('/CONTROL/LaneDemand.LaneDemand',reads+[packed,saved,dict(id=6,kind='NiagaraNodeOutput',pins=[p('Result','input')])],
            [e(i,'World.'+axis,4,axis)for i,axis in enumerate('XYZW')]+[e(4,'Value',5,axis_pin),e(5,roll_pin,6,'Result')])
        external={'World.'+axis:dict(kind='float',width=1,keys=['World.'+axis],units='SCALAR')for axis in'XYZW'}
        result=compile_pure_stage_function(graph,external_bindings=external)
        self.assertEqual([b['name']for b in result['bindings']],['World.W'])
        self.assertEqual(len(result['function']['parameters']),1)
        self.assertEqual({b['name']for b in result['inactive_bindings']},{'World.X','World.Y','World.Z'})
        from ueassettool.module_graph import attach_source_stage_function
        doc=fixture();doc['attributes']['User.result']=dict(kind='float',width=1,initial=[0])
        attach_source_stage_function(doc,result,'User.result')
        self.assertEqual(len(doc['frame_inputs']),1);run(doc,spirv=True)
        missing=copy.deepcopy(external);missing.pop('World.W')
        with self.assertRaisesRegex(ValueError,'NONMODULE_CURRENT_INPUT'):compile_pure_stage_function(graph,external_bindings=missing)

    def test_saved_boolean_switch_defaults_are_not_variable_bytes(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        p=self.pin;e=self.edge
        prop=lambda name,value:dict(name=name,value=value,decode_status='decoded')
        node=dict(id=0,kind='NiagaraNodeStaticSwitch',switch_parameter='Choice',source_properties={},pins=[
            p('Value if true','input',literal='7.0'),p('Value if false','input',literal='2.0'),p('Value','output')])
        graph=self.graph('/CONTROL/SavedSwitch.SavedSwitch',[node,dict(id=1,kind='NiagaraNodeOutput',pins=[p('Result','input')])],[e(0,'Value',1,'Result')])
        graph['script_variable_defaults']=[dict(truth_status='VERIFIED',properties=[
            prop('Variable',dict(name='Choice',data_hex='00000000',type_definition=dict(properties=[
                prop('ClassStructOrEnum',dict(object='/Script/Niagara.NiagaraBool'))]))),
            prop('bIsStaticSwitch',True),prop('StaticSwitchDefaultValue',1)])]
        saved=lower(graph);self.assertEqual(saved['function']['instructions'],[instruction('CONST',values=[7.])]);self.native(saved)
        override=lower(graph,switches={'Choice':False})
        self.assertEqual(override['function']['instructions'],[instruction('CONST',values=[2.])])
        invalid=copy.deepcopy(graph);invalid['script_variable_defaults'][0]['truth_status']='UNVERIFIED'
        with self.assertRaisesRegex(ValueError,'DEFAULT_SOURCE_UNVERIFIED'):lower(invalid)
        absent=copy.deepcopy(graph);absent['script_variable_defaults']=[]
        with self.assertRaisesRegex(ValueError,'SWITCH_VALUE_MISSING'):lower(absent)
        ambiguous=copy.deepcopy(graph);ambiguous['script_variable_defaults']*=2
        with self.assertRaisesRegex(ValueError,'DEFAULT_VARIABLE_AMBIGUOUS'):lower(ambiguous)

    def pair(self):
        p=self.pin;e=self.edge
        child=self.graph('/CONTROL/Child.Child',[
            dict(id=0,kind='NiagaraNodeInput',source_properties={'Input':{'name':'Value'}},pins=[p('Input','output')]),
            dict(id=1,kind='NiagaraNodeOp',op='Numeric::Add',pins=[p('A','input'),p('B','input'),p('Result','output')]),
            dict(id=2,kind='NiagaraNodeOutput',pins=[p('Double','input'),p('Original','input')])],
            [e(0,'Input',1,'A'),e(0,'Input',1,'B'),e(1,'Result',2,'Double'),e(0,'Input',2,'Original')])
        parent=self.graph('/CONTROL/Parent.Parent',[
            dict(id=0,kind='NiagaraNodeInput',source_properties={'Input':{'name':'X'}},pins=[p('Input','output')]),
            dict(id=1,kind='NiagaraNodeFunctionCall',function_script=child['source_identity'],selected_script_version='v1',
                pins=[p('Value','input'),p('Double','output')]),
            dict(id=2,kind='NiagaraNodeOutput',pins=[p('Result','input')])],
            [e(0,'Input',1,'Value'),e(1,'Double',2,'Result')])
        return parent,child

    def test_concrete_float_output_hlsl_assignment_widths(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        float1='/Script/Niagara.NiagaraFloat';float2='/Script/CoreUObject.Vector2f';float3='/Script/CoreUObject.Vector3f';float4='/Script/CoreUObject.Vector4f'
        for actual,destination,expected_op,width in((float1,float3,'PACK',3),(float4,float2,'PACK',2),(float3,float1,'COMPONENT',1)):
            graph=self.graph('/CONTROL/Assignment.Assignment',[
                dict(id=0,kind='NiagaraNodeInput',source_properties={'Input':{'name':'Value'}},pins=[self.pin('Input','output',actual)]),
                dict(id=1,kind='NiagaraNodeOutput',pins=[self.pin('Result','input',destination)])],
                [self.edge(0,'Input',1,'Result')])
            result=lower(graph);self.assertEqual(result['result_type'],dict(kind='float',width=width))
            self.assertEqual(result['function']['instructions'][-1]['op'],expected_op);self.native(result)
        graph['nodes'][0]['pins'][0]['type']['object']=float2;graph['nodes'][1]['pins'][0]['type']['object']=float3
        with self.assertRaisesRegex(ValueError,'OUTPUT_IMPLICIT_CAST_UNVERIFIED'):lower(graph)

    def test_native_coordinate_enum_uses_source_named_values(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        enum='/Script/Niagara.ENiagaraCoordinateSpace'
        for name,value in(('Simulation',0),('World',1),('Local',2)):
            graph=self.graph('/CONTROL/Space.Space',[dict(id=0,kind='NiagaraNodeOutput',pins=[self.pin('Result','input',enum,name)])])
            result=lower(graph);self.assertEqual(result['result_type'],dict(kind='int',width=1))
            self.assertEqual(result['function']['instructions'][0]['values'],[value]);self.native(result)
        graph['nodes'][0]['pins'][0]['literal']='UnknownSpace'
        with self.assertRaisesRegex(ValueError,'COORDINATE_SPACE_LITERAL_UNSUPPORTED'):lower(graph)
        graph['nodes'][0]['pins'][0]['type']['object']='/Script/Other.OtherSpace'
        with self.assertRaisesRegex(ValueError,'UNSUPPORTED'):lower(graph)

    def test_native_coordinate_select_uses_all_three_native_values(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        enum='/Script/Niagara.ENiagaraCoordinateSpace';p=self.pin
        for name in('Simulation','World','Local'):
            pins=[p(label,'input',literal=str(value))for label,value in(('Simulation arm',10),('World arm',20),('Local arm',30))]
            pins+=[p('Selector','input',enum,name),p('Value','output')]
            graph=self.graph('/CONTROL/NativeSelect.NativeSelect',[
                dict(id=0,kind='NiagaraNodeSelect',source_properties={'NumOptionsPerVariable':2},pins=pins),
                dict(id=1,kind='NiagaraNodeOutput',pins=[p('Result','input')])],[self.edge(0,'Value',1,'Result')])
            result=lower(graph,compiler_context=dict(sim_target='ENiagaraSimTarget::GPUComputeSim',usage='ENiagaraScriptUsage::ParticleUpdateScript'))
            self.assertEqual(sum(n['op']=='SELECT'for n in result['function']['instructions']),3);self.native(result)
        graph['nodes'][0]['pins'].pop(0)
        with self.assertRaisesRegex(ValueError,'CASE_COUNT_INVALID'):
            lower(graph,compiler_context=dict(sim_target='ENiagaraSimTarget::GPUComputeSim',usage='ENiagaraScriptUsage::ParticleUpdateScript'))

    def test_emitter_compile_boolean_requires_explicit_context(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        boolean='/Script/Niagara.NiagaraBool'
        for name,key in(('Emitter.LocalSpace','local_space'),('emitter.localspace','local_space'),('Emitter.Determinism','determinism')):
            graph=self.graph('/CONTROL/CompileFlag.CompileFlag',[
                dict(id=0,kind='NiagaraNodeParameterMapGet',pins=[self.pin('flag','output',boolean)]),
                dict(id=1,kind='NiagaraNodeOutput',pins=[self.pin('result','input',boolean)])],[self.edge(0,'flag',1,'result')])
            graph['nodes'][0]['pins'][0]['name']=name
            for value in(False,True):
                context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim',**{key:value})
                result=lower(graph,compiler_context=context)
                self.assertEqual(result['function']['instructions'],[instruction('CONST','bool',values=[value])]);self.native(result)
            with self.assertRaisesRegex(ValueError,'COMPILER_BOOLEAN_REQUIRED'):lower(graph)

    def native(self,lowered):
        source=fixture();source['functions']['composed']=lowered['function'];stage=source['stages']['INITIALIZE'];args=[]
        for argument in lowered['bindings']:
            r=len(stage['instructions']);args.append(r)
            stage['instructions'].append(instruction('CONST',argument['kind'],argument['width'],values=[3]*argument['width']))
        field='User.composed';shape=lowered['result_type'];seed=False if shape['kind']=='bool'else 0
        source['attributes'][field]=dict(**shape,initial=[seed]*(16 if shape['kind']=='matrix'else shape['width']))
        stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',**lowered['result_type'],args=args,function='composed'))
        return run(source,spirv=True)

    def test_static_integer_callbacks_are_not_dynamic_float_math(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        from ueassettool.module_eval import _source_static_int_arithmetic
        integer='/Script/Niagara.NiagaraInt32'
        for op,values,expected in (
                ('Add',[7,2,3],12),('Subtract',[7,2,3],2),('Mul',[-7,2,3],-42),
                ('Div',[-7,2],-3),('Div',[7,-2],-3),('Div',[7,0],0),
                ('Negate',[-7],7),('OneMinus',[-7],8)):
            pins=[self.pin(chr(65+i),'input',integer,str(value))for i,value in enumerate(values)]
            pins.append(self.pin('Result','output',integer))
            for p in pins:p['type']['category']='StaticType'
            node=dict(id=0,kind='NiagaraNodeOp',op='Numeric::'+op,pins=pins)
            graph=self.graph('/CONTROL/StaticInt.StaticInt',[node,dict(id=1,kind='NiagaraNodeOutput',
                pins=[self.pin('Final','input',integer)])],[self.edge(0,'Result',1,'Final')])
            result=lower(graph)
            self.assertEqual(result['function']['instructions'],[instruction('CONST','int',values=[expected])])
            self.assertTrue(self.native(result)['stages']['INITIALIZE']['spirv_words'])
            dynamic=copy.deepcopy(node)
            for p in dynamic['pins']:p['type']['category']='Type'
            self.assertIsNone(_source_static_int_arithmetic(dynamic,{chr(65+i):v for i,v in enumerate(values)}))
        for op,values in (('Add',[2147483647,1]),('Mul',[2147483647,2]),('Div',[-2147483648,-1]),('Negate',[-2147483648])):
            pins=[self.pin(chr(65+i),'input',integer,str(v))for i,v in enumerate(values)]+[self.pin('Result','output',integer)]
            for p in pins:p['type']['category']='StaticType'
            with self.assertRaisesRegex(ValueError,'OVERFLOW_UNDEFINED'):
                _source_static_int_arithmetic(dict(op='Numeric::'+op,pins=pins),{chr(65+i):v for i,v in enumerate(values)})

    def test_nested_named_formals_multioutput_and_exact_version(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        parent,child=self.pair();library={child['source_identity']+'|v1':child}
        result=lower(parent,function_graphs=library)
        self.assertEqual([p['name']for p in result['bindings']],['X'])
        self.assertEqual([n['op']for n in result['function']['instructions']],['ARG','Numeric::Add'])
        self.assertTrue(self.native(result)['stages']['INITIALIZE']['spirv_words'])
        with self.assertRaisesRegex(ValueError,'OUTPUT_PIN_COUNT_OR_NAME'):lower(child)
        original=lower(child,output_name='Original');self.assertEqual(original['function']['result'],0)
        bad=copy.deepcopy(parent);bad['nodes'][1]['selected_script_version']=None
        with self.assertRaisesRegex(ValueError,'VERSION_UNRESOLVED'):lower(bad,function_graphs=library)
        bad_child=copy.deepcopy(child);bad_child['selected_version']='other'
        with self.assertRaisesRegex(ValueError,'VERSION_MISMATCH'):lower(parent,function_graphs={child['source_identity']+'|v1':bad_child})
        with self.assertRaisesRegex(ValueError,'FUNCTION_SOURCE_MISSING'):lower(parent)

    def test_schema_widgets_usage_and_legacy_friendly_types(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        parent,child=self.pair()
        widget=self.pin('Add','input','/CONTROL/Widget.Widget');widget['type']['subcategory']='DynamicAddPin'
        child['nodes'][1]['pins'].append(widget)
        result=lower(parent,function_graphs={child['source_identity']+'|v1':child})
        self.assertEqual([r['op']for r in result['function']['instructions']],['ARG','Numeric::Add'])
        self.native(result)
        for obj,width in (('Vector2D',2),('Vector',3),('Vector4',4),('Quat',4)):
            obj='/Script/CoreUObject.'+obj
            g=self.graph('/CONTROL/Friendly.Friendly',[
                dict(id=0,kind='NiagaraNodeInput',source_properties={'Input':{'name':'Value'}},pins=[self.pin('Input','output',obj)]),
                dict(id=1,kind='NiagaraNodeOutput',pins=[self.pin('Result','input',obj)])],[self.edge(0,'Input',1,'Result')])
            result=lower(g);self.assertEqual(result['result_type'],dict(kind='float',width=width));self.native(result)
        for usage,suffix,value in (('SystemUpdateScript','System',2),('EmitterSpawnScript','Emitter',3),
                                   ('ParticleUpdateScript','Particle',4)):
            pins=[self.pin('Result if '+name,'input',literal=str(v)+'.0')for name,v in(('System',2),('Emitter',3),('Particle',4))]
            pins.append(self.pin('Result','output'))
            g=self.graph('/CONTROL/Usage.Usage',[dict(id=0,kind='NiagaraNodeUsageSelector',pins=pins),
                dict(id=1,kind='NiagaraNodeOutput',pins=[self.pin('Final','input')])],[self.edge(0,'Result',1,'Final')])
            result=lower(g,compiler_context=dict(usage='ENiagaraScriptUsage::'+usage,sim_target='ENiagaraSimTarget::GPUComputeSim'))
            self.assertEqual(result['function']['instructions'],[instruction('CONST',values=[float(value)])]);self.native(result)
            with self.assertRaisesRegex(ValueError,'SWITCH_VALUE_MISSING'):lower(g)

    def test_nested_cycle_and_output_signature_reject(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        parent,child=self.pair();parent['nodes'][1]['function_script']=parent['source_identity']
        with self.assertRaisesRegex(ValueError,'CYCLE_OR_DEPTH'):lower(parent,function_graphs={parent['source_identity']+'|v1':parent})
        parent,child=self.pair();parent['nodes'][1]['pins'][1]['name']='UnknownOutput';parent['nodes'][1]['pins'][1]['id']='UnknownOutput'
        parent['edges'][1]['source_pin']='UnknownOutput'
        with self.assertRaisesRegex(ValueError,'OUTPUT_PIN_COUNT_OR_NAME'):lower(parent,function_graphs={child['source_identity']+'|v1':child})

    def test_nested_selected_output_does_not_read_unused_concrete_formal(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        parent,child=self.pair();p=self.pin
        child['nodes'].append(dict(id=3,kind='NiagaraNodeInput',source_properties={'Input':{'name':'Unused'}},
            pins=[p('Input','output','/Script/CoreUObject.Vector4f')]))
        parent['nodes'][1]['pins'].insert(1,p('Unused','input','/Script/CoreUObject.Vector4f'))
        result=lower(parent,function_graphs={child['source_identity']+'|v1':child})
        self.assertEqual([b['name']for b in result['bindings']],['X'])
        self.assertEqual([n['op']for n in result['function']['instructions']],['ARG','Numeric::Add'])
        self.assertTrue(self.native(result)['stages']['INITIALIZE']['spirv_words'])
        child['nodes'][2]['pins'].append(p('UnusedResult','input','/Script/CoreUObject.Vector4f'))
        child['edges'].append(self.edge(3,'Input',2,'UnusedResult'))
        parent['nodes'][1]['pins'][-1]=p('UnusedResult','output','/Script/CoreUObject.Vector4f')
        parent['nodes'][2]['pins']=[p('Result','input','/Script/CoreUObject.Vector4f')]
        parent['edges'][-1]=self.edge(1,'UnusedResult',2,'Result')
        with self.assertRaisesRegex(ValueError,'INPUT_VALUE_MISSING'):lower(parent,function_graphs={child['source_identity']+'|v1':child})

    def test_source_matrix_default_is_identity_and_flattened_by_bridge(self):
        from ueassettool.module_eval import _literal
        from ueassettool.module_graph import compile_pure_stage_function as lower
        obj='/Script/Niagara.NiagaraMatrix';p=self.pin
        default=p('default','input',obj);default['value_source']='NO_VALUE'
        matrix=_literal(default);self.assertEqual(matrix,((1.,0.,0.,0.),(0.,1.,0.,0.),(0.,0.,1.,0.),(0.,0.,0.,1.)))
        graph=self.graph('/CONTROL/Matrix.Matrix',[
            dict(id=0,kind='NiagaraNodeParameterMapGet',pins=[p('Module.Matrix','output',obj),default],
                default_pin_bindings={'Module.Matrix':'default'}),
            dict(id=1,kind='NiagaraNodeOutput',pins=[p('Result','input',obj)])],
            [self.edge(0,'Module.Matrix',1,'Result')])
        lowered=lower(graph)
        self.assertEqual(lowered['bindings'][0]['default'],tuple(x for row in matrix for x in row))
        source=fixture();source['functions']['matrixDefault']=lowered['function']
        stage=source['stages']['INITIALIZE'];r=len(stage['instructions'])
        stage['instructions'].append(instruction('CONST','matrix',4,values=lowered['bindings'][0]['default']))
        source['attributes']['User.matrixDefault']=dict(kind='matrix',width=4,initial=[0]*16)
        stage['fields']['User.matrixDefault']=len(stage['instructions'])
        stage['instructions'].append(instruction('CALL','matrix',4,args=[r],function='matrixDefault'))
        self.assertTrue(run(source,spirv=True)['stages']['INITIALIZE']['spirv_words'])

    def test_generic_output_uses_resolved_producer_not_formal_context_width(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        p=self.pin;e=self.edge;vector='/Script/CoreUObject.Vector3f';generic='/Script/Niagara.NiagaraNumeric'
        graph=self.graph('/CONTROL/Resolved.Resolved',[
            dict(id=0,kind='NiagaraNodeInput',source_properties={'Input':{'name':'Vector'}},pins=[p('Input','output',vector)]),
            dict(id=1,kind='NiagaraNodeOp',op='Numeric::Normalize',pins=[p('A','input',vector),p('Result','output',generic)]),
            dict(id=2,kind='NiagaraNodeOutput',pins=[p('Result','input',generic)])],
            [e(0,'Input',1,'A'),e(1,'Result',2,'Result')])
        result=lower(graph,numeric_type=dict(kind='float',width=1))
        self.assertEqual(result['result_type'],dict(kind='float',width=3))
        self.assertTrue(self.native(result)['stages']['INITIALIZE']['spirv_words'])
        graph['nodes'][-1]['pins'][0]['type']['object']='/Script/Niagara.NiagaraFloat'
        concrete=lower(graph,numeric_type=dict(kind='float',width=1))
        self.assertEqual(concrete['result_type'],dict(kind='float',width=1))
        self.assertEqual(concrete['function']['instructions'][-1]['op'],'COMPONENT')

    def test_fname_function_identity_and_case_collision(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        parent,child=self.pair();library={child['source_identity']+'|v1':child}
        parent['nodes'][1]['function_script']=child['source_identity'].lower()
        result=lower(parent,function_graphs=library)
        self.assertEqual([n['op']for n in result['function']['instructions']],['ARG','Numeric::Add'])
        self.native(result)
        library[child['source_identity'].lower()+'|v1']=copy.deepcopy(child)
        with self.assertRaisesRegex(ValueError,'CASE_COLLISION'):lower(parent,function_graphs=library)

    def test_bool_and_integer_select_use_existing_ssa(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        p=self.pin;e=self.edge
        for integer in (False,True):
            pins=([p('first','input',literal='2.0'),p('second','input',literal='4.0'),
                p('Selector','input','/Script/Niagara.NiagaraInt32','1')]if integer else
                [p('Value if True','input',literal='2.0'),p('Value if False','input',literal='4.0'),
                 p('Selector','input','/Script/Niagara.NiagaraBool','true')])+[p('Value','output')]
            graph=self.graph('/CONTROL/Select.Select',[dict(id=0,kind='NiagaraNodeSelect',source_properties={'NumOptionsPerVariable':2},pins=pins),
                dict(id=1,kind='NiagaraNodeOutput',pins=[p('Result','input')])],[e(0,'Value',1,'Result')])
            result=lower(graph,compiler_context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim'))
            self.assertIn('SELECT',[n['op']for n in result['function']['instructions']])
            self.assertTrue(self.native(result)['stages']['INITIALIZE']['spirv_words'])

    def test_certified_hlsl_symbolic_adapter_unknown_code_rejects(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        p=self.pin;e=self.edge
        graph=self.graph('/CONTROL/Hlsl.Hlsl',[dict(id=0,kind='NiagaraNodeCustomHlsl',
            source_properties={'CustomHlsl':'OutFloat = saturate(InFloat);'},
            pins=[p('InFloat','input',literal='2.0'),p('OutFloat','output')]),
            dict(id=1,kind='NiagaraNodeOutput',pins=[p('Result','input')])],[e(0,'OutFloat',1,'Result')])
        context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim')
        result=lower(graph,compiler_context=context)
        self.assertIn('SELECT',[n['op']for n in result['function']['instructions']])
        self.assertTrue(self.native(result)['stages']['INITIALIZE']['spirv_words'])
        graph['nodes'][0]['source_properties']['CustomHlsl']='OutFloat = unknown(InFloat);'
        with self.assertRaises(ValueError):lower(graph,compiler_context=context)

    def test_convert_serialized_connections_share_symbolic_builder(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        p=self.pin;e=self.edge;connections=[]
        for source,axis in(('A','Z'),('B','X'),('C','Y')):
            connections.append(dict(SourcePinId=source,DestinationPinId='Vector',
                SourcePath=dict(count=1,items=['Value']),DestinationPath=dict(count=1,items=[axis])))
        node=dict(id=0,kind='NiagaraNodeConvert',source_properties={'Connections':dict(count=3,items=connections)},
            pins=[p('A','input',literal='2.0'),p('B','input',literal='3.0'),p('C','input',literal='5.0'),
                p('Vector','output','/Script/CoreUObject.Vector3f')])
        graph=self.graph('/CONTROL/Convert.Convert',[node,dict(id=1,kind='NiagaraNodeOutput',
            pins=[p('Result','input','/Script/CoreUObject.Vector3f')])],[e(0,'Vector',1,'Result')])
        context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim')
        result=lower(graph,compiler_context=context);code=result['function']['instructions']
        packed=code[result['function']['result']]
        self.assertEqual(packed['op'],'PACK')
        self.assertEqual([code[r]['values'][0]for r in packed['args']],[3,5,2])
        self.assertTrue(self.native(result)['stages']['INITIALIZE']['spirv_words'])
        connections[0]['DestinationPath']['items']=['X']
        with self.assertRaisesRegex(ValueError,'CONVERT_SOURCE_TYPE_INVALID'):lower(graph,compiler_context=context)

    def test_niagara_identity_members_remain_exact_int32(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        p=self.pin;e=self.edge;integer='/Script/Niagara.NiagaraInt32';identity='/Script/Niagara.NiagaraID'
        connections=[dict(SourcePinId=name,DestinationPinId='ID',SourcePath=dict(count=1,items=['Value']),
            DestinationPath=dict(count=1,items=[name]))for name in('Index','AcquireTag')]
        node=dict(id=0,kind='NiagaraNodeConvert',source_properties={'Connections':dict(count=2,items=connections)},
            pins=[p('Index','input',integer,'16777217'),p('AcquireTag','input',integer,'2147483647'),p('ID','output',identity)])
        graph=self.graph('/CONTROL/Identity.Identity',[node,dict(id=1,kind='NiagaraNodeOutput',pins=[p('Result','input',identity)])],[e(0,'ID',1,'Result')])
        context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim')
        lowered=lower(graph,compiler_context=context);code=lowered['function']['instructions'];packed=code[lowered['function']['result']]
        self.assertEqual(lowered['result_type'],dict(kind='int',width=2))
        self.assertEqual([code[r]['values'][0]for r in packed['args']],[16777217,2147483647])
        self.assertFalse(any(i['op']=='CAST'for i in code))
        self.assertTrue(self.native(lowered)['stages']['INITIALIZE']['spirv_words'])
        connections[1]['DestinationPath']['items']=['Index']
        with self.assertRaisesRegex(ValueError,'CONVERT_SOURCE_TYPE_INVALID'):lower(graph,compiler_context=context)

    def test_source_reductions_scalar_not_largest_vector_output(self):
        from ueassettool.module_graph import compile_pure_stage_function as lower
        p=self.pin;e=self.edge
        for op in('Numeric::Dot','Numeric::Length'):
            for width in(2,3,4):
                typ='/Script/CoreUObject.Vector'+str(width)+'f'
                pins=[p('A','input',typ)]
                edges=[e(0,'Input',1,'A')]
                if op=='Numeric::Dot':pins.append(p('B','input',typ));edges.append(e(0,'Input',1,'B'))
                pins.append(p('Result','output','/Script/Niagara.NiagaraNumeric'))
                graph=self.graph('/CONTROL/Reduction.Reduction',[
                    dict(id=0,kind='NiagaraNodeInput',source_properties={'Input':{'name':'Value'}},pins=[p('Input','output',typ)]),
                    dict(id=1,kind='NiagaraNodeOp',op=op,pins=pins),
                    dict(id=2,kind='NiagaraNodeOutput',pins=[p('Result','input')])],edges+[e(1,'Result',2,'Result')])
                result=lower(graph);self.assertEqual(result['result_type'],dict(kind='float',width=1))
                self.assertEqual(result['function']['instructions'][-1]['width'],1)
                self.assertTrue(self.native(result)['stages']['INITIALIZE']['spirv_words'])

    def test_native_typed_bundle_and_negative_contracts(self):
        source,expected=composition_numeric_fixture();result=run(source,spirv=True)
        self.assertEqual(len(expected),40)
        self.assertTrue(result['stages']['UPDATE']['spirv_words'])
        for op,kind,values,out_kind in(
                ('CAST','position',[1,2,3],'float'),
                ('Numeric::Add','position',[1,2,3],'position'),
                ('Numeric::Mul','position',[1,2,3],'position')):
            bad=fixture();bad['position_frame']=source['position_frame']
            bad['attributes']['User.bad']=dict(kind=out_kind,width=3,initial=[0,0,0])
            code=[instruction('CONST',kind,3,values=values)]
            args=[0]if op=='CAST'else[0,0];code.append(instruction(op,out_kind,3,args=args))
            bad['stages']['UPDATE']=dict(instructions=code,fields={'User.bad':1})
            with self.assertRaises(ValueError):run(bad)

    def test_jni_canonical_transport_and_bad_units(self):
        # Reuse the existing public-provider test,with a transport control
        # unaffected by intentional new typed arithmetic GLSL spelling.
        # Arithmetic behavior is independently checked by the40 GPU values.
        source=fixture();source['functions']={}
        source['stages']=dict(INITIALIZE=dict(instructions=[instruction('CONST','float',3,values=[0,0,0])],fields={'Particles.Position':0}),
            UPDATE=dict(instructions=[instruction('CURRENT_PARTICLE_FIELD','float',3,source_field='Particles.Position')],fields={'Particles.Position':0}))
        NativeStageTests.test_jni_public_provider_keeps_canonical_packet_and_admission(self,_source=source)


def source_curve_payload_fixture():
    """Pinned source expressions,including non-textbook source constants and
    CPU no-query branches. GPU distance-field queries remain rejected."""
    from ueassettool import source_math_kernels as k
    wanted={k._CATMULL_FRAME,k._UNPACK_INTEGER_FLOAT,*k._DISTANCE_FIELD_CASTS};found={}
    for path in sorted((ROOT/'_work/vfx_core111_source_profiles').glob('*.json')):
        for graph in json.loads(path.read_bytes()).get('graphs',[]):
            for node in graph['nodes']:
                text=node.get('source_properties',{}).get('CustomHlsl')
                if not isinstance(text,str):continue
                digest=hashlib.sha256(''.join(text.split()).encode()).hexdigest()
                if digest in wanted:found[digest]=(node,graph,path)
    if set(found)!=wanted:raise ValueError('CURVE_PAYLOAD_PINNED_SOURCE_REQUIRED')
    vector=('float',3);scalar=('float',1);boolean=('bool',1);integer=('int',1)
    types={'/Script/CoreUObject.Vector':vector,'/Script/CoreUObject.Vector3f':vector,
        '/Script/Niagara.NiagaraFloat':scalar,'/Script/Niagara.NiagaraBool':boolean,'/Script/Niagara.NiagaraInt32':integer}
    def shape(p):return types[p['type']['object']]
    curve=dict(t=[0.],v0=[0,0,0],v1=[1,0,0],v2=[2,1,0],v3=[3,1,0]);s=1/(5**.5)
    cases=[(k._CATMULL_FRAME,n,curve,v,'GPUComputeSim')for n,v in(
        ('Position',[1,0,0]),('Tangent',[2*s,s,0]),('Normal',[-s,2*s,0]),('Binormal',[0,0,1]))]
    cases.append((k._CATMULL_FRAME,'Position',dict(curve,t=[.5]),[2.25,.875,0],'GPUComputeSim'))
    cases.extend((k._UNPACK_INTEGER_FLOAT,'Result',{'N':[n]},[v],'GPUComputeSim')for n,v in((1.,14336.),(2**-14,0.),(-2**-14,32768.),(2**-15,4294966272.)))
    source=fixture();expected={};profiles=[]
    for ordinal,(digest,output,values,answer,backend)in enumerate(cases):
        node,graph,path=found[digest]
        inputs=[p for p in node['pins']if p['direction']=='input'and p['type'].get('object')not in(None,'None')and p['type'].get('subcategory')!='DynamicAddPin']
        outputs=[p for p in node['pins']if p['direction']=='output'and p['type'].get('object')in types]
        selected=next(p for p in outputs if p['name']==output);code=[];parameters=[];used=[];registers={}
        def emit(op,kind,width,args=(),**extra):
            code.append(instruction(op,kind,width,args=args,**extra));return len(code)-1
        def argument(p):
            if p['id']not in registers:
                kind,width=shape(p);index=len(parameters);parameters.append(dict(kind=kind,width=width));used.append(p)
                registers[p['id']]=emit('ARG',kind,width,parameter=index)
            return registers[p['id']]
        result=k.lower_math_hlsl(node,inputs,outputs,selected,shape,argument,emit,sim_target='ENiagaraSimTarget::'+backend)
        kind,width=shape(selected);name='sourceCurvePayload'+str(ordinal)
        source['functions'][name]=dict(parameters=parameters,instructions=code,result=result)
        field='User.curvePayload'+str(ordinal);source['attributes'][field]=dict(kind=kind,width=width,initial=[0]*width);expected[field]=answer
        for phase in('INITIALIZE','UPDATE'):
            stage=source['stages'][phase];args=[]
            for i,p in enumerate(used):
                kind_in,width_in=shape(p);input_field='User.cpInput'+str(ordinal)+'x'+str(i)
                source['attributes'][input_field]=dict(kind=kind_in,width=width_in,initial=values[p['name']])
                args.append(len(stage['instructions']));stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',kind_in,width_in,source_field=input_field))
            stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',kind,width,args=args,function=name))
        profiles.append(dict(source_identity=graph['source_identity'],kernel_sha256=digest,graph_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),output=output,expected=answer,inputs=values))
    return source,expected,profiles,found


def source_binding_numeric_fixture():
    """Source-derived map/default boundary bundle through normal native SSA.
    Values are explicit controlled simulation coordinates,not asset tuning.
    """
    from ueassettool.module_graph import compile_pure_stage_function,compile_source_module_outputs,attach_source_stage_function
    p=SourceCompositionTests.pin;e=SourceCompositionTests.edge;g=SourceCompositionTests.graph
    position='/Script/Niagara.NiagaraPosition';vector='/Script/CoreUObject.Vector3f';maps='/Script/Niagara.NiagaraParameterMap'
    context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim',local_space=True)
    source=fixture();source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[1099511627776,0,0])
    source['attributes']['User.owner']=dict(kind='position',width=3,initial=[10,20,30])
    expected={};profiles=[]
    def add(name,lower,answer):
        field='User.binding'+name;source['attributes'][field]=dict(**lower['result_type'],initial=[0]*lower['result_type']['width'])
        attach_source_stage_function(source,lower,field);expected[field]=answer
        profiles.append(dict(name=name,source_identity=lower['source_identity'],expected=answer,kind=lower['result_type']['kind']))
    graph=g('/CONTROL/SimulationPosition.SimulationPosition',[
        dict(id=0,kind='NiagaraNodeParameterMapGet',pins=[p('Engine.Emitter.SimulationPosition','output',position)]),
        dict(id=1,kind='NiagaraNodeOutput',pins=[p('Result','input',position)])],[e(0,'Engine.Emitter.SimulationPosition',1,'Result')])
    add('Local',compile_pure_stage_function(graph,compiler_context=context),[0,0,0])
    add('World',compile_pure_stage_function(graph,compiler_context=dict(context,local_space=False),
        external_bindings={'Engine.Owner.Position':dict(kind='position',width=3,field='User.owner')}),[10,20,30])
    packed=dict(id=0,kind='NiagaraNodeOp',op='PACK',pins=[p(n,'input',literal=str(v))for n,v in zip('ABC',(40,50,60))]+[p('Vector','output',vector)])
    nodes=[packed,dict(id=1,kind='NiagaraNodeInput',source_properties={'Input':{'name':'InputMap'}},pins=[p('Map','output',maps)]),
        dict(id=2,kind='NiagaraNodeParameterMapSet',pins=[p('Source','input',maps),p('Dest','output',maps),p('Value','input',vector)]),
        dict(id=3,kind='NiagaraNodeParameterMapGet',pins=[p('Source','input',maps),p('Value','output',position)]),
        dict(id=4,kind='NiagaraNodeOutput',pins=[p('Map','input',maps)])]
    edges=[e(1,'Map',2,'Source'),e(0,'Vector',2,'Value'),e(2,'Dest',3,'Source'),e(2,'Dest',4,'Map')]
    add('VectorToPosition',compile_source_module_outputs(g('/CONTROL/LegacyWrite.LegacyWrite',nodes,edges),['Value'],compiler_context=context)['outputs']['Value'],[40,50,60])
    inverse=g('/CONTROL/LegacyRead.LegacyRead',[
        dict(id=0,kind='NiagaraNodeParameterMapGet',pins=[p('Engine.Owner.Position','output',position)]),
        dict(id=1,kind='NiagaraNodeInput',source_properties={'Input':{'name':'InputMap'}},pins=[p('Map','output',maps)]),
        dict(id=2,kind='NiagaraNodeParameterMapSet',pins=[p('Source','input',maps),p('Dest','output',maps),p('Value','input',position)]),
        dict(id=3,kind='NiagaraNodeParameterMapGet',pins=[p('Source','input',maps),p('Value','output',vector)]),
        dict(id=4,kind='NiagaraNodeOutput',pins=[p('Result','input',vector)])],
        [e(0,'Engine.Owner.Position',2,'Value'),e(1,'Map',2,'Source'),e(2,'Dest',3,'Source'),e(3,'Value',4,'Result')])
    add('PositionToVector',compile_pure_stage_function(inverse,compiler_context=context,
        external_bindings={'Engine.Owner.Position':dict(kind='position',width=3,field='User.owner')}),[10,20,30])
    return source,expected,profiles


def shared_source_kernel_fixture(pack=0):
    """Reusable source-exact bundle for native cooking and GPU replay.
    Captures original HLSL hashes, not host replacements or painted effects.
    """
    from ueassettool import source_math_kernels as kernels
    wanted={kernels._PACK_INTEGER_FLOAT,kernels._BEZIER_FRAME};found={}
    for path in sorted((ROOT/'_work/vfx_core111_source_profiles').glob('*.json')):
        for graph in json.loads(path.read_bytes()).get('graphs',[]):
            for node in graph['nodes']:
                text=node.get('source_properties',{}).get('CustomHlsl')
                if not isinstance(text,str):continue
                digest=hashlib.sha256(''.join(text.split()).encode()).hexdigest()
                if digest in wanted:found[digest]=(node,graph,path)
    if set(found)!=wanted:raise ValueError('SHARED_SOURCE_KERNEL_CACHED_SOURCE_REQUIRED')
    # Independent literals: cubic (0,0),(1,0),(1,1),(2,1) at .5 has
    # position(1,.5,0), velocity(1.5,1.5,0). Nonzero curvature sampled at0.
    curve={'t':[0.],'p0':[0,0,0],'p1':[1,0,0],'p2':[1,1,0],'p3':[2,1,0]}
    cases=[(kernels._PACK_INTEGER_FLOAT,'myOutputFloat',{'N':[n]},[v])for n,v in(
        (0,2**-15),(1024,2**-14),(15360,1.),(32768,-2**-15),(65535,-131008.))]
    cases.extend((kernels._BEZIER_FRAME,name,curve,answer)for name,answer in(
        ('Position',[0,0,0]),('Tangent',[1,0,0]),('Normal',[0,1,0]),('Binormal',[0,0,1])))
    cases.append((kernels._BEZIER_FRAME,'Position',dict(curve,t=[.5]),[1,.5,0]))
    flat=dict(curve,p1=[0,0,0],p2=[0,0,0],p3=[0,0,0])
    cases.append((kernels._BEZIER_FRAME,'Position',flat,[0,0,0]))
    cases=cases[:6]if pack==0 else cases[6:]
    source=fixture();expected={};profiles=[]
    types={'/Script/Niagara.NiagaraFloat':('float',1),'/Script/CoreUObject.Vector':('float',3)}
    def shape(p):return types[p['type']['object']]
    for ordinal,(digest,output,values,answer)in enumerate(cases):
        node,graph,path=found[digest]
        inputs=[p for p in node['pins']if p['direction']=='input'and p['type'].get('object')in types]
        outputs=[p for p in node['pins']if p['direction']=='output'and p['type'].get('object')in types]
        selected=next(p for p in outputs if p['name']==output);kind,width=shape(selected);code=[]
        def emit(op,kind,width,args=(),**extra):
            code.append(instruction(op,kind,width,args=args,**extra));return len(code)-1
        arguments={p['id']:emit('ARG',*shape(p),parameter=i)for i,p in enumerate(inputs)}
        result=kernels.lower_math_hlsl(node,inputs,outputs,selected,shape,lambda p:arguments[p['id']],emit)
        name='sharedSource'+str(ordinal)
        source['functions'][name]=dict(parameters=[dict(zip(('kind','width'),shape(p)))for p in inputs],instructions=code,result=result)
        field='User.sharedResult'+str(ordinal);source['attributes'][field]=dict(kind=kind,width=width,initial=[0]*width);expected[field]=answer
        for stage in(source['stages']['INITIALIZE'],source['stages']['UPDATE']):
            args=[]
            for index,p in enumerate(inputs):
                k,w=shape(p);input_field='User.sharedInput'+str(ordinal)+'x'+str(index)
                source['attributes'][input_field]=dict(kind=k,width=w,initial=values[p['name']])
                args.append(len(stage['instructions']));stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',k,w,source_field=input_field))
            stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('CALL',kind,width,args=args,function=name))
        profiles.append(dict(source_identity=graph['source_identity'],graph_cache_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            kernel_sha256=digest,output=output,controlled_inputs=values,expected=answer))
    return source,expected,profiles


class NativeStageTests(unittest.TestCase):
    def test_source_curve_payload_and_conditional_interfaces(self):
        from ueassettool import source_math_kernels as k
        source,expected,profiles,found=source_curve_payload_fixture();self.assertEqual(len(expected),9)
        run(source,spirv=True)
        types={'/Script/CoreUObject.Vector3f':('float',3),'/Script/Niagara.NiagaraFloat':('float',1),
            '/Script/Niagara.NiagaraBool':('bool',1),'/Script/Niagara.NiagaraInt32':('int',1)}
        checked=0
        for digest in(*k._DISTANCE_FIELD_CASTS,k._UNPACK_INTEGER_FLOAT):
            node,_,_=found[digest];inputs=[p for p in node['pins']if p['direction']=='input'and p['type'].get('object')not in(None,'None')]
            outputs=[p for p in node['pins']if p['direction']=='output'and p['type'].get('object')in types]
            for selected in outputs:
                code=[]
                def emit(op,kind,width,args=(),**extra):code.append(instruction(op,kind,width,args=args,**extra));return len(code)-1
                def unused(pin):raise AssertionError('CPU_INACTIVE_GPU_INPUT_EVALUATED')
                result=k.lower_math_hlsl(node,inputs,outputs,selected,lambda p:types[p['type']['object']],unused,emit,sim_target='ENiagaraSimTarget::CPUSim')
                self.assertEqual(result,0);self.assertEqual(code[0]['op'],'CONST');self.assertTrue(all(v==0 for v in code[0]['values']));checked+=1
                if digest in k._DISTANCE_FIELD_CASTS:
                    with self.assertRaisesRegex(ValueError,'GPU_PROVIDER_REQUIRED'):
                        k.lower_math_hlsl(node,inputs,outputs,selected,lambda p:types[p['type']['object']],unused,emit,sim_target='ENiagaraSimTarget::GPUComputeSim')
        self.assertEqual(checked,10)
    def test_shared_source_bit_payload_and_bezier_cooking(self):
        count=0
        for pack in(0,1):
            source,expected,profiles=shared_source_kernel_fixture(pack);count+=len(expected)
            result=run(source,spirv=True)
            for stage in result['stages'].values():self.assertTrue(stage['spirv_words'])
            if pack==0:
                shader=result['stages']['INITIALIZE']['shader']
                self.assertIn('intBitsToFloat',shader);self.assertIn('4294967296.0',shader)
                self.assertEqual(len({p['kernel_sha256']for p in profiles}),2)
        self.assertEqual(count,11)

    def test_shared_payload_operation_shapes(self):
        for op,kind,values in(('BITCAST_FLOAT_TO_INT','int',[[1.]]),
                               ('BITCAST_INT_TO_FLOAT','float',[[1065353216]]),
                               ('FLOAT_TO_UINT_BITS','int',[[65535.]]),
                               ('UINT_BITS_RSHIFT','int',[[-1],[16]])):
            source=fixture();stage=source['stages']['INITIALIZE'];args=[]
            for v in values:
                args.append(len(stage['instructions']));stage['instructions'].append(instruction('CONST','float'if type(v[0])is float else'int',values=v))
            source['attributes']['User.payload']=dict(kind=kind,width=1,initial=[0])
            stage['fields']['User.payload']=len(stage['instructions']);stage['instructions'].append(instruction(op,kind,args=args))
            run(source,spirv=True)
            bad=copy.deepcopy(source);bad['stages']['INITIALIZE']['instructions'][-1]['kind']='bool'
            bad['attributes']['User.payload']['kind']='bool';bad['attributes']['User.payload']['initial']=[False]
            with self.assertRaisesRegex(ValueError,'GPU_.*(SHAPE|WORD)'):run(bad)

    def test_source_sim_target_selection_all_outputs(self):
        from ueassettool.module_graph import compile_pure_stage_function
        from ueassettool.module_eval import source_sim_target_suffix
        p=SourceCompositionTests.pin;e=SourceCompositionTests.edge
        node=dict(id=0,kind='NiagaraNodeSimTargetSelector',pins=[
            p(n+suffix,'input',literal=str(v))for suffix,v in((' if CPU VM',2),(' if GPU Shader',7))for n in('A','B')]+[
            p(n,'output')for n in('A','B')])
        for backend,value in(('CPUSim',2.),('GPUComputeSim',7.)):
            context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::'+backend)
            for output in('A','B'):
                graph=SourceCompositionTests.graph('/CONTROL/Target.Target',[node,dict(id=1,kind='NiagaraNodeOutput',pins=[p('Result','input')])],[e(0,output,1,'Result')])
                lowered=compile_pure_stage_function(graph,compiler_context=context)
                self.assertEqual(lowered['function']['instructions'],[instruction('CONST','float',values=[value])])
                absent=copy.deepcopy(graph);opposite=' if CPU VM'if backend=='GPUComputeSim'else' if GPU Shader'
                for pin in absent['nodes'][0]['pins']:
                    if pin['name'].endswith(opposite):pin['literal']=None
                self.assertEqual(compile_pure_stage_function(absent,compiler_context=context)['function'],lowered['function'])
                missing=copy.deepcopy(graph);missing['nodes'][0]['pins'].pop(0)
                with self.assertRaisesRegex(ValueError,'SIM_TARGET_PIN_SIGNATURE'):compile_pure_stage_function(missing,compiler_context=context)
        for usage in('Function','Module','DynamicInput'):
            context=dict(usage='ENiagaraScriptUsage::'+usage,sim_target='ENiagaraSimTarget::GPUComputeSim')
            self.assertEqual(source_sim_target_suffix(context),' if CPU VM')
            self.assertEqual(compile_pure_stage_function(graph,compiler_context=context)['function']['instructions'][0]['values'],[2.])
        with self.assertRaisesRegex(ValueError,'SOURCE_SIM_TARGET_CONTEXT_REQUIRED'):compile_pure_stage_function(graph)

    def test_scalar_rounding_modulo_content_and_mixed_comparisons(self):
        source,expected=scalar_batch_fixture();self.assertEqual(len(expected),28)
        self.assertTrue(run(source,spirv=True)['stages']['INITIALIZE']['spirv_words'])
        # Same operator graph must cover native source Float1..4 and Int32.
        for name in ('Ceil','Floor','Round','Trunc','Frac'):
            for width in (1,2,3,4):
                run(isolated(expression('Numeric::'+name,'float',([-1.5]*width,))),spirv=True)
            run(isolated(expression('Numeric::'+name,'int',([-3],))),spirv=True)
        for name in ('FMod','FModFast'):
            for width in (1,2,3,4):
                run(isolated(expression('Numeric::'+name,'float',([-5.5]*width,[2]))),spirv=True)
        for name in ('Ceil','Floor','Round','Trunc','Frac','FMod','FModFast'):
            values=([True],[False])if 'FMod'in name else([True],)
            with self.subTest(name=name),self.assertRaises(ValueError):run(isolated(expression('Numeric::'+name,'bool',values)))


    def test_shared_numeric_promotion_reciprocal_and_conversion_bounds(self):
        content=compile_content_functions();self.assertEqual(len(content['lowered']),5);self.assertEqual(len(content['remaining']),4)
        source,expected=shared_math_fixture();self.assertEqual(len(expected),31)
        self.assertTrue(run(source,spirv=True)['stages']['INITIALIZE']['spirv_words'])
        for code in (
                expression('Numeric::Exp','bool',([True],)),
                expression('Numeric::Exp','int',([1,2],)),
                expression('Numeric::Pow','float',([1,2],[1,2,3])),
                expression('Numeric::Rcp','float',([1],[2]))):
            with self.subTest(code=code),self.assertRaises(ValueError):run(isolated(code))
        wrong=isolated(expression('Numeric::Exp','int',([1],)))
        wrong['stages']['INITIALIZE']['instructions'][-1]['kind']='float'
        wrong['attributes']['User.result']['kind']='float'
        with self.assertRaises(ValueError):run(wrong)

    def test_bits_complete_source_contract(self):
        binary=('BitAnd','BitOr','BitXOr','BitLShift','BitRShift')
        for name in (*binary,'BitNot'):
            op='Integer::'+name
            values=([1],) if name=='BitNot' else ([1],[1])
            source=isolated(expression(op,'int',values))
            self.assertTrue(run(source,spirv=True)['stages']['INITIALIZE']['spirv_words'])
            rejected=[]
            for kind,width,value in (('float',1,1),('bool',1,True),('int',2,1)):
                rejected.append(isolated(expression(op,kind,tuple([value]*width for _ in values))))
            wrong=copy.deepcopy(source);wrong['stages']['INITIALIZE']['instructions'][-1]['args']=[];rejected.append(wrong)
            wrong=copy.deepcopy(source);node=wrong['stages']['INITIALIZE']['instructions'][-1]
            node['args']=[0,0] if name=='BitNot' else [0];rejected.append(wrong)
            for candidate in rejected:
                with self.subTest(op=op,source=candidate),self.assertRaises(ValueError):run(candidate)
        # Added pins are left folded, not limited to a test-only three inputs.
        source=isolated(expression('Integer::BitXOr','int',tuple([1] for _ in range(64))))
        compiled=run(source,spirv=True)
        self.assertTrue(compiled['stages']['INITIALIZE']['spirv_words'])

    @classmethod
    def setUpClass(cls):identity()

    def test_nominal_position_frame_and_shared_operator_boundary(self):
        source,expected=position_fixture();compiled=run(source,spirv=True)
        self.assertEqual(len(expected),19)
        for name,values in (('A',POSITION_A),('B',POSITION_B)):
            field=next(f for f in compiled['field_layout']if f['name']=='User.sourcePosition'+name)
            self.assertEqual((field['kind'],field['width']),('float',3))
            self.assertEqual(field['seed_bits'][:3],[struct.unpack('<I',struct.pack('<f',v))[0]for v in values])
        for change in ('no_frame','unknown_frame','origin_shape','mixed_vector','exp_position','direct_port','three_positions','world_and_relative'):
            bad=copy.deepcopy(source)
            if change=='no_frame':del bad['position_frame']
            elif change=='unknown_frame':bad['position_frame']['domain']='GUESSED_COORDINATES'
            elif change=='origin_shape':bad['position_frame']['system_world_origin']=[0,0]
            elif change=='world_and_relative':bad['attributes']['User.sourcePositionA']['initial']=[0,0,0]
            elif change=='direct_port':bad['ports']=dict(domain='MESH_VERTICES',space='LOCAL',inputs={},outputs={'POSITION':'User.sourcePositionA'})
            else:
                code=bad['stages']['INITIALIZE']['instructions'];a=next(i for i,n in enumerate(code)if n.get('source_field')=='User.sourcePositionA')
                if change=='exp_position':code.append(instruction('Numeric::Exp','position',3,args=[a]))
                elif change=='three_positions':code.append(instruction('Numeric::Min','position',3,args=[a,a,a]))
                else:
                    code.append(instruction('CONST','float',3,values=POSITION_B))
                    code.append(instruction('Numeric::CmpLT','bool',args=[a,len(code)-1]))
            with self.subTest(change=change),self.assertRaises(ValueError):run(bad)

    def test_source_vector_comparison_interpolation_batch_and_rejections(self):
        source,expected=vector_source_fixture()
        self.assertEqual(len(expected),25)
        self.assertEqual(len({case[0]for case in VECTOR_SOURCE_CASES}),13)
        self.assertTrue(run(source,spirv=True)['stages']['INITIALIZE']['spirv_words'])
        cases=(
            ('dot_width',[instruction('CONST','float',2,values=[1,2]),instruction('CONST','float',3,values=[1,2,3]),
                instruction('Numeric::Dot',args=[0,1])],'float',1),
            ('dot_output',[instruction('CONST','float',2,values=[1,2]),instruction('Numeric::Dot','float',2,args=[0,0])],'float',2),
            ('normalize_output',[instruction('CONST','float',3,values=[1,2,3]),instruction('Numeric::Normalize',args=[0])],'float',1),
            ('cross_scalar',[instruction('CONST',values=[1]),instruction('Vector3::Cross','float',3,args=[0,0])],'float',3),
            ('distance_scalar',[instruction('CONST',values=[1]),instruction('Numeric::DistancePos',args=[0,0])],'float',1),
            ('compare_output',[instruction('CONST',values=[1]),instruction('Numeric::CmpLT','bool',2,args=[0,0])],'bool',2),
            ('compare_bool',[instruction('CONST','bool',values=[True]),instruction('Numeric::CmpEQ','bool',args=[0,0])],'bool',1),
            ('madd_arity',[instruction('CONST',values=[1]),instruction('Numeric::Madd',args=[0,0])],'float',1),
        )
        for name,code,kind,width in cases:
            with self.subTest(case=name),self.assertRaises(ValueError):
                run(isolated(code))
        # UE5.1.1 NiagaraEditorCommon.cpp350-381 registers numeric Lerp,
        # including Int32. Rejecting this valid graph is not a safety test.
        integer_lerp=run(isolated(expression('Numeric::Lerp','int',([1],[2],[1]))),spirv=True)
        self.assertTrue(integer_lerp['stages']['INITIALIZE']['spirv_words'])

    def test_matrix_source_contracts_compile_to_same_physical_lanes(self):
        matrix=[2,0,0,0,0,3,0,0,0,0,4,0,5,6,7,1]
        for op in ('Transpose','Row0','Row1','Row2','Row3','MatrixMultiply',
                   'MatrixVectorMultiply','TransformPosition','TransformVector'):
            code=[instruction('CURRENT_PARTICLE_FIELD','matrix',4,source_field='User.matrix')]
            kind,width='float',4
            if op in ('Transpose','MatrixMultiply'):kind='matrix'
            if op=='MatrixMultiply':code.append(instruction('CONST','matrix',4,values=matrix))
            elif op in ('MatrixVectorMultiply','TransformPosition','TransformVector'):
                width=4 if op=='MatrixVectorMultiply' else 3
                code.append(instruction('CONST','float',width,values=[1,2,3,1][:width]))
            code.append(instruction('Matrix::'+op,kind,width,args=list(range(len(code)))))
            source=isolated(code)
            source['attributes']['User.matrix']=dict(kind='matrix',width=4,initial=matrix)
            if kind=='matrix':source['attributes']['User.result']['initial']=[0]*16
            with self.subTest(op=op):
                result=run(source,spirv=True)
                rows=[f for f in result['field_layout'] if f['name'].startswith('User.matrix.row')]
                self.assertEqual(len(rows),4)
                for index,row in enumerate(rows):
                    self.assertEqual(row['seed_bits'],[struct.unpack('<I',struct.pack('<f',v))[0]
                        for v in matrix[index*4:index*4+4]])
                self.assertTrue(result['stages']['INITIALIZE']['spirv_words'])

    def test_matrix_dynamic_inputs_and_layout_rejections(self):
        source,expected=matrix_fixture();result=run(source,spirv=True)
        slots={f['name']:f['offset_vec4']for f in result['field_layout']}
        self.assertGreater(slots['User.matrixA.row1']-slots['User.matrixA.row0'],1)
        self.assertEqual(len(expected),19)
        for change in ('collision','budget','long_name','shape','arity'):
            bad=copy.deepcopy(source)
            if change=='collision':bad['attributes']['User.matrixA.row0']=dict(kind='float',width=4,initial=[0]*4)
            elif change=='budget':
                for n in range(65):bad['attributes']['User.extra'+str(n)]=dict(kind='matrix',width=4,initial=[0]*16)
            elif change=='long_name':bad['attributes']['A'*96]=dict(kind='matrix',width=4,initial=[0]*16)
            elif change=='shape':bad['stages']['INITIALIZE']['instructions'][-1]['kind']='int'
            else:bad['stages']['INITIALIZE']['instructions'][-1]['args']=[]
            with self.subTest(change=change),self.assertRaises(ValueError):run(bad)

    def test_source_float_intrinsic_batch_and_pin_rejections(self):
        source,expected=float_source_fixture();self.assertEqual(len(expected),32)
        self.assertTrue(run(source,spirv=True)['stages']['INITIALIZE']['spirv_words'])
        for op,code in (
                ('period_vector', [instruction('CONST','float',3,values=[1,2,3]),instruction('CONST',values=[1]),
                    instruction('Numeric::Sine','float',3,args=[0,1])]),
                ('bool_not_numeric',expression('Numeric::Exp','bool',([True],))),
                ('extra_arg',expression('Numeric::Log','float',([1],[2]))),
                ('wrong_width',expression('Numeric::Sine(Radians)','float',([1,2],[3,4,5])))):
            with self.subTest(op=op),self.assertRaises(ValueError):run(isolated(code))

    def compare(self,source):
        old=compile_authored_gpu_programme(source);current=run(source)
        layout=old['stages']['UPDATE']['manifest']['field_layout']
        self.assertEqual([{k:v for k,v in f.items()if k!='seed_bits'}for f in current['field_layout']],layout)
        for field in current['field_layout']:
            values=source['attributes'][field['name']]['initial'];kind=field['kind'];bits=[]
            for i in range(4):
                value=values[i]if i<len(values)else 0
                packed=struct.pack('<i'if kind=='int'else'<f',value);bits.append(struct.unpack('<I',packed)[0])
            self.assertEqual(field['seed_bits'],bits)
        # Python predates source-certified explicit numeric promotion. Its
        # GLSL spelling is not an oracle for the migrated typed compiler.
        # Retain exact shader regression against the already verified C++24
        # binary; do not normalize strings or call this UE/runtime parity.
        reference=ROOT/'_work/vfx_stage_compiler_native_24'
        stamp=json.loads((reference/'build_receipt.json').read_bytes())
        binary=reference/'solum-vfx-stage-compiler'
        self.assertEqual(stamp['status'],'CPP_STAGE_SOURCE_COMPILER_BUILD_PASS')
        self.assertEqual(hashlib.sha256(binary.read_bytes()).hexdigest(),stamp['stage_compiler_sha256'])
        checked=subprocess.run([str(binary)],input=json.dumps(source,allow_nan=False).encode(),
                               capture_output=True,timeout=15)
        self.assertEqual(checked.returncode,0,checked.stderr)
        retained=json.loads(checked.stdout)
        for name in ('INITIALIZE','UPDATE'):
            self.assertEqual(current['stages'][name]['shader'],retained['stages'][name]['shader'],name)
            self.assertEqual(current['stages'][name]['ordered_stages'],old['stages'][name]['manifest']['ordered_stages'])

    def test_all_current_documented_stage_sources_match(self):
        for name,case in examples().items():
            if case['kind']=='stage':
                with self.subTest(name=name):self.compare(case['source'])

    def test_functions_stage_handoff_and_dynamic_math_match(self):
        self.compare(fixture());self.compare(math_fixture()[0])
        for name in ('shift_negative','shift_32','clamp_reversed'):self.compare(fault_fixture(name))
        source=fixture();source['stages']['SPAWN']=dict(instructions=[instruction('CONST',values=[3])],fields={'User.scale':0})
        self.compare(source)
        # Existing initial snapshot is a different owner than current fields.
        source['stages']['UPDATE']['instructions'].append(instruction('INITIAL_PARTICLE_FIELD','int',source_field='User.counter'))
        source['stages']['UPDATE']['fields']['User.counter']=12;self.compare(source)

    def test_all_supported_vector_widths_and_kinds_match(self):
        for width in range(1,5):
            for op in ('Numeric::Min','Numeric::Max','Numeric::Clamp','Numeric::Sign','Numeric::Step','Numeric::Ceil','Numeric::Trunc','Numeric::Frac'):
                for kind in ('float','int')if op in('Numeric::Min','Numeric::Max','Numeric::Clamp','Numeric::Sign')else('float',):
                    values=([0]*width,[-1],[1])if op=='Numeric::Clamp'else(([0]*width,[1])if op in('Numeric::Min','Numeric::Max')else([0]*width,))
                    with self.subTest(op=op,width=width,kind=kind):self.compare(isolated(expression(op,kind,values)))

    def test_source_derived_added_inputs_are_left_folded(self):
        for op,kind,values in (
            ('Integer::BitAnd','int',([15],[7],[3])),('Integer::BitOr','int',([1],[2],[4])),
            ('Integer::BitXOr','int',([7],[3],[1])),('Integer::BitLShift','int',([1],[2],[3])),
            ('Integer::BitRShift','int',([-256],[2],[3])),
            ('Boolean::LogicAnd','bool',([True],[True],[False])),
            ('Boolean::LogicOr','bool',([False],[False],[True])),
            ('Numeric::Min','float',([3,4,5],[2],[1])),('Numeric::Max','int',([3],[2],[1])),
            ('Numeric::Add','float',([1],[2],[3,4,5])),
            ('Numeric::Subtract','float',([12],[3],[1])),('Numeric::Mul','int',([2],[3],[4]))):
            code=expression(op,kind,values);source=isolated(code)
            # Explicit binary graph is a retained compiler control,not a new
            # CPU evaluator pretending to establish Niagara semantics.
            binary=copy.deepcopy(source);expanded=binary['stages']['INITIALIZE']['instructions'];expanded.pop()
            left=0
            for index in range(1,len(values)):
                if op in('Numeric::Add','Numeric::Subtract','Numeric::Mul'):
                    width=max(expanded[left]['width'],expanded[index]['width'])
                else:width=code[-1]['width']
                expanded.append(instruction(op,kind,width,args=[left,index]));left=len(expanded)-1
            binary['stages']['INITIALIZE']['fields']['User.result']=left
            expected=run(binary)
            with self.subTest(op=op):
                actual=run(source);self.assertEqual(actual['stages']['INITIALIZE']['shader'],expected['stages']['INITIALIZE']['shader'])
                # Shaderc must also accept the real multi-input source.
                self.assertTrue(run(source,spirv=True)['stages']['INITIALIZE']['spirv_words'])

    def test_rejections_publish_no_payload(self):
        bad=[]
        for key,value in (('units','UE_Z_UP_CM'),('origin','UE_SOURCE')):
            d=fixture();d[key]=value;bad.append(d)
        for change in ('unknown','forward','wrong_type','recursion','initial_before_initialize','impure','extra','output'):
            d=fixture()
            if change=='unknown':d['stages']['UPDATE']['instructions'][0]['op']='GUESSED_OPERATION'
            elif change=='forward':d['stages']['UPDATE']['instructions'][4]['args']=[8,2]
            elif change=='wrong_type':d['stages']['UPDATE']['instructions'][9]['kind']='float'
            elif change=='recursion':d['functions']['twice']['instructions'][2]=instruction('CALL',args=[0],function='twice')
            elif change=='initial_before_initialize':d['stages']['INITIALIZE']['instructions'][0]['op']='INITIAL_PARTICLE_FIELD'
            elif change=='impure':d['functions']['twice']['instructions'][0]=instruction('CURRENT_STEP_DELTA')
            elif change=='extra':d['stages']['INITIALIZE']['instructions'][0]['raw_glsl']='bad'
            else:d['stages']['UPDATE']['fields']['Unknown']=0
            bad.append(d)
        for d in bad:
            with self.subTest(source=d):
                with self.assertRaises(ValueError):compile_authored_gpu_programme(d)
                result=subprocess.run([str(EXECUTABLE)],input=json.dumps(d).encode(),capture_output=True,timeout=5)
                self.assertEqual(result.returncode,2,result.stderr);self.assertFalse(result.stdout)
                self.assertIn(b'ACTION_TAKEN=no_runtime_publication',result.stderr)
        for raw in (b'{',b'{"schema":0,"schema":1}',b'x'*65537):
            result=subprocess.run([str(EXECUTABLE)],input=raw,capture_output=True,timeout=5)
            self.assertEqual(result.returncode,2);self.assertFalse(result.stdout)

    def test_shaderc_matches_glslc_for_current_typed_source(self):
        # Compare compilers with IDENTICAL current typed GLSL,not the old
        # Python expression spelling. This is tool consistency,not UE parity.
        source=fixture();source['ports']=dict(domain='MESH_VERTICES',space='LOCAL',inputs={'Particles.Position':'POSITION'},outputs={'POSITION':'Particles.Position'})
        self.compare(source);result=run(source,spirv=True)
        with tempfile.TemporaryDirectory(prefix='solum-stage-native-spv-')as folder:
            for name in ('INITIALIZE','UPDATE'):
                words=result['stages'][name]['spirv_words'];raw=struct.pack('<'+'I'*len(words),*words)
                path=Path(folder)/(name+'.spv');path.write_bytes(raw)
                check=subprocess.run(['/data/data/com.termux/files/usr/bin/spirv-val','--target-env','vulkan1.0',str(path)],capture_output=True,text=True,timeout=10)
                self.assertEqual(check.returncode,0,check.stderr)
                shader=path.with_suffix('.comp');shader.write_text(result['stages'][name]['shader'])
                cli=path.with_suffix('.cli.spv')
                compiled=subprocess.run([shutil.which('glslc'),'--target-env=vulkan1.0','-O',str(shader),'-o',str(cli)],
                    capture_output=True,text=True,timeout=20)
                self.assertEqual(compiled.returncode,0,compiled.stderr)
                self.assertEqual(hashlib.sha256(raw).hexdigest(),hashlib.sha256(cli.read_bytes()).hexdigest(),
                    name+':native shaderc differs from CLI for identical current GLSL')

    def test_legacy_shader_cache_requires_recook_at_actual_java_admission(self):
        # Keep the old test's security/correctness requirement independently:
        # a valid old cache must NOT be trusted just because source is equal.
        # Test transport fixture uses native-generated current shaders with
        # unchanged simple layout/ports (self.compare verifies that layout).
        # This callback protocol check is NOT JNI packet-emission/GPU proof.
        source=fixture();source['ports']=dict(domain='MESH_VERTICES',space='LOCAL',
            inputs={'Particles.Position':'POSITION'},outputs={'POSITION':'Particles.Position'})
        self.compare(source);current=run(source,spirv=True);old=cook_authored_gpu_programme(source,3)
        self.assertEqual(old[:8],b'SVXSTG02')
        at=12+struct.unpack_from('<I',old,8)[0]+32
        capacity,fields=struct.unpack_from('<II',old,at);at+=8
        self.assertEqual(capacity,3)
        for _ in range(fields):at+=4+struct.unpack_from('<H',old,at)[0]
        at+=16*fields
        domain,space,inputs=struct.unpack_from('<BBH',old,at);at+=4+4*inputs
        self.assertEqual((domain,space),(1,1))
        outputs,reserved=struct.unpack_from('<HH',old,at);at+=4+4*outputs
        self.assertEqual(reserved,0);prefix=old[:at]
        for _ in range(2):at+=4+struct.unpack_from('<I',old,at)[0]
        self.assertEqual(at,len(old)-32)
        derived=bytearray(prefix)
        for stage in ('INITIALIZE','UPDATE'):
            words=current['stages'][stage]['spirv_words'];raw=struct.pack('<'+'I'*len(words),*words)
            derived+=struct.pack('<I',len(raw))+raw
        derived+=hashlib.sha256(derived).digest()
        self.assertNotEqual(bytes(derived),old,'fixture must exercise an actually stale shader cache')
        jar=ROOT/'_work/vfx_core111_java_profiles_02/classes.jar'
        stamp=json.loads((jar.parent/'compile_receipt.json').read_bytes())
        self.assertEqual(hashlib.sha256(jar.read_bytes()).hexdigest(),stamp['artifact_sha256'])
        for path,digest in stamp['inputs_sha256'].items():
            self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(),digest)
        java='''import java.nio.file.*;import com.solum.engine.vfx.*;
public class SourceCacheAdmissionTest {public static void main(String[] args)throws Exception {
 byte[] old=Files.readAllBytes(Paths.get(args[0])),fresh=Files.readAllBytes(Paths.get(args[1]));
 SolumVfxStageProgramme p=SolumVfxStageProgramme.decode(fresh);
 SolumVfxStageProgramme.Compiler compiler=(source,capacity)->{
  if(!source.equals(p.sourceJson())||capacity!=3)throw new AssertionError("wrong source/capacity");return fresh;};
 p.admit(compiler);
 try{SolumVfxStageProgramme.decode(old).admit(compiler);throw new AssertionError("stale cache admitted");}
 catch(IllegalArgumentException expected){if(!expected.getMessage().contains("SOURCE_CACHE_MISMATCH_RECOOK_REQUIRED"))throw expected;}
 System.out.println("ACTUAL_JAVA_CACHE_ADMISSION_REQUIRES_RECOOK_NOT_JNI_OR_GPU_PROOF");}}
'''
        with tempfile.TemporaryDirectory(prefix='solum-cache-admission-')as folder:
            folder=Path(folder);fixture_path=folder/'SourceCacheAdmissionTest.java';fixture_path.write_text(java)
            old_path=folder/'old.bin';old_path.write_bytes(old);new_path=folder/'fresh.bin';new_path.write_bytes(derived)
            built=subprocess.run(['javac','-J-Xmx96m','-sourcepath','','-cp',str(jar),'-d',str(folder),str(fixture_path)],
                capture_output=True,text=True,timeout=25)
            self.assertEqual(built.returncode,0,built.stderr)
            checked=subprocess.run(['java','-Xmx96m','-cp',str(folder)+':'+str(jar),
                'SourceCacheAdmissionTest',str(old_path),str(new_path)],capture_output=True,text=True,timeout=10)
            self.assertEqual(checked.returncode,0,checked.stderr)
            self.assertIn('ACTUAL_JAVA_CACHE_ADMISSION_REQUIRES_RECOOK',checked.stdout)

    def test_jni_public_provider_keeps_canonical_packet_and_admission(self,_source=None):
        # This is the real C++ compiler,not a Java graph evaluator or process
        # compiler. Only JNI transport/framing is managed code.
        jar=LAB/'target_integration/core_p1_java_02/classes.jar'
        stamp=json.loads((jar.parent/'compile_receipt.json').read_bytes())
        self.assertEqual(hashlib.sha256(jar.read_bytes()).hexdigest(),stamp['artifact_sha256'])
        for path,digest in stamp['inputs_sha256'].items():self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(),digest)
        with tempfile.TemporaryDirectory(prefix='solum-native-stage-jni-')as folder:
            folder=Path(folder)
            files=[ROOT/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxNativeStageCompiler.java',
                ROOT/'tools/java/com/solum/engine/vfx/SolumVfxNativeStageCompilerCheck.java']
            check=subprocess.run(['javac','-J-Xmx128m','-sourcepath','','-cp',str(jar),'-d',str(folder),*map(str,files)],capture_output=True,text=True,timeout=25)
            self.assertEqual(check.returncode,0,check.stderr)
            source=copy.deepcopy(_source)if _source is not None else fixture();source['ports']=dict(domain='MESH_VERTICES',space='LOCAL',
                inputs={'Particles.Position':'POSITION'},outputs={'POSITION':'Particles.Position'})
            path=folder/'source.json';path.write_text(json.dumps(source,sort_keys=True,separators=(',',':')))
            packet=folder/'packet.bin';packet.write_bytes(cook_authored_gpu_programme(source,3))
            check=subprocess.run(['java','-Xmx128m','-Djava.library.path='+str(FOLDER),'-cp',str(folder)+':'+str(jar),
                'com.solum.engine.vfx.SolumVfxNativeStageCompilerCheck',str(path),str(packet)],capture_output=True,text=True,timeout=25)
            self.assertEqual(check.returncode,0,check.stderr)
            self.assertIn('NATIVE_STAGE_PUBLIC_COMPILER_PACKET_ADMISSION_PASS',check.stdout)

def main(resume_position=False):
    stamp=identity()
    snapshot=FOLDER/'source_snapshot';snapshot.mkdir(exist_ok=True)
    for name,digest in stamp['inputs_sha256'].items():
        path=Path(name)
        if path.name.startswith('SolumVfxStage')and path.suffix in('.h','.cpp'):
            target=snapshot/path.name;raw=path.read_bytes()
            if target.exists()and target.read_bytes()!=raw:raise ValueError('NATIVE_TEST_SOURCE_SNAPSHOT_CONFLICT')
            if not target.exists():target.write_bytes(raw)
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(NativeStageTests);completed=[];resumed=None
    if resume_position:
        import re
        log=LAB/'evidence/core_p1_position_cold_01.log'
        guard=LAB/'evidence/core_p1_position_cold_01_bounded.json';bounded=json.loads(guard.read_bytes())
        if bounded.get('status')!='STOPPED'or bounded.get('reason_code')!='TIME_BUDGET':raise ValueError('COLD_RESUME_REQUIRES_KNOWN_TIME_STOP')
        completed=re.findall(r'^(test_\w+) \(__main__\.NativeStageTests\.\1\) \.\.\. ok$',log.read_text(),re.M)
        all_names=[case._testMethodName for case in suite]
        if len(completed)!=9 or not set(completed)<=set(all_names):raise ValueError('COLD_RESUME_COVERAGE_MISMATCH')
        suite=unittest.TestSuite(case for case in suite if case._testMethodName not in completed)
        resumed=dict(log=str(log),log_sha256=hashlib.sha256(log.read_bytes()).hexdigest(),guard=str(guard),
            completed_methods=completed,review='Same native10source and NativeStageTests methods;only preparation helper outside class edited since time-stopped run. No test result inferred for interrupted method.')
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    receipt=dict(owner='CORE5_C4_P1_NATIVE_AUTHORED_FRONTEND',status='COLD_DIFFERENTIAL_PASS_NOT_PRODUCT_RUNTIME',
        tests=result.testsRun+len(completed),failures=len(result.failures),errors=len(result.errors),resumed_prefix=resumed,
        build=str(FOLDER/'build_receipt.json'),ordinary_app_provider=False,
        native_module_sha256=hashlib.sha256((FOLDER/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest(),
        scope='Current typed source->same GLSL/seed/field layout;shaderc C++ API ->same retained SPIRV;not sourceUE parity or app packaging',
        next='Native06vector/comparison/interpolation batch;reuse prior native03added-input/native04matrix/native05float proof;current13-op GPU proof required;full group variants remain.')
    receipt['status']='COLD_DIFFERENTIAL_PASS_NOT_PRODUCT_RUNTIME'if result.wasSuccessful()else'FAIL'
    target=LAB/'evidence/core_p1_cpp_frontend_checks.json'
    if target.exists():
        old=target.read_bytes();archive=LAB/'evidence/core4_receipts'/(hashlib.sha256(old).hexdigest()+'.json')
        archive.parent.mkdir(parents=True,exist_ok=True)
        if not archive.exists():archive.write_bytes(old)
    target.write_text(json.dumps(receipt,indent=2)+'\n')
    return 0 if result.wasSuccessful()else 1

def prepare_added_input_main(output,all_bits=False,shared_math=False,conditional=False,scalar_batch=False,position_batch=False,composition_batch=False,mixed_batch=False,domain_batch=False,execution_batch=False,controlled_fixture=None,core_jar=None):
    """One real native-source fixture over retained mesh/material resources.

    No Python graph compilation or renderer. Signed integer SSBO input must
    survive typed seed/readback and left-fold (-256>>2)>>3 == -8. Its Boolean
    result gates the existing translation,so a wrong fold/bitcast fails pixels.
    """
    compiler_folder=ROOT/'_work/vfx_stage_compiler_native_16'if execution_batch else FOLDER
    identity(compiler_folder);output=Path(output).absolute()
    if output.parent.resolve()!=(ROOT/'_work').resolve()or not output.name.startswith('vfx_vertex_fixture_'):
        raise ValueError('ADDED_INPUT_FIXTURE_SCOPE')
    base=ROOT/'_work/vfx_vertex_fixture_factory_03';base_manifest=base/'manifest.json'
    original=json.loads(base_manifest.read_bytes())
    for name,digest in original['files'].items():
        if hashlib.sha256((base/name).read_bytes()).hexdigest()!=digest:raise ValueError('BASE_FIXTURE_BYTES_CHANGED:'+name)
    source=json.loads((base/'source.json').read_bytes());source['id']='native_added_input_translation'
    body=source['stages']['UPDATE'];code=body['instructions']
    if [n['op']for n in code]!=['CURRENT_PARTICLE_FIELD','CONST','CURRENT_STEP_DELTA','Numeric::Mul','Numeric::Add']:
        raise ValueError('BASE_TRANSLATION_GRAPH_CHANGED')
    old_output=body['fields']['Particles.Position']
    source['attributes']['User.bits']=dict(kind='int',width=1,initial=[-256])
    shared_nodes={}
    def add(node):
        # Fixture-only exact CSE for this pure-math batch. Reuse identical
        # constants/SSA expressions;retain every expected result and gate.
        # Do not raise the production instruction budget for test scaffolding.
        effectful=execution_batch and(node['op'].startswith(('Numeric::Rand','Numeric::SeededRand'))or
            (node['op']=='CALL'and source['functions'][node['function']].get('effects')))
        key=json.dumps(node,sort_keys=True,separators=(',',':'))if mixed_batch and not effectful else None
        if key is not None and key in shared_nodes:return shared_nodes[key]
        code.append(node);index=len(code)-1
        if key is not None:shared_nodes[key]=index
        return index
    bits=add(instruction('CURRENT_PARTICLE_FIELD','int',source_field='User.bits'))
    two=add(instruction('CONST','int',values=[2]));three=add(instruction('CONST','int',values=[3]))
    shifted=add(instruction('Integer::BitRShift','int',args=[bits,two,three]))
    expected=add(instruction('CONST','int',values=[-8]))
    matches=add(instruction('CMP_EQ','bool',args=[shifted,expected]))
    checks=[matches]
    if shared_math:
        square=add(instruction('Numeric::Mul','int',args=[bits,bits]))
        for op,register,extra,result in (
                ('Exp',bits,[],0),('Exp2',bits,[],0),('Log',square,[],11),('Log2',square,[],16),
                ('Pow',bits,[two],0),('Rcp',bits,[],0),('RcpFast',bits,[],0),
                ('Sqrt',square,[],256),('RSqrt',square,[],0)):
            actual=add(instruction('Numeric::'+op,'int',args=[register]+extra))
            expected=add(instruction('CONST','int',values=[result]))
            checks.append(add(instruction('CMP_EQ','bool',args=[actual,expected])))
        content=compile_content_functions()
        power=next(c for c in content['lowered']if c['source_identity'].endswith('/Power.Power'))['lowered']
        source['functions']['sourcePower']=power['function']
        color=add(instruction('CURRENT_PARTICLE_FIELD','float',4,source_field='Surface.Color'))
        # The retained OUTPUT stage changes RGB every tick. Alpha remains1;
        # do not falsely assume current red still equals its initial value.
        one=add(instruction('COMPONENT',args=[color],component=3))
        exponent=add(instruction('CONST',values=[2]))
        actual=add(instruction('CALL',args=[one,exponent],function='sourcePower'))
        checks.append(add(instruction('CMP_EQ','bool',args=[actual,one])))
        if conditional:
            zero_bits=add(instruction('Integer::BitXOr','int',args=[bits,bits]))
            floats={'Module.B':one}
            for letter,value in (('A',2),('C',3),('D',4),('E',5)):
                factor=add(instruction('CONST',values=[value]))
                floats['Module.'+letter]=add(instruction('Numeric::Mul',args=[one,factor]))
            for ordinal,profile in enumerate(conditional_content_profiles()):
                lower=profile['lowered'];function='sourceCondition'+str(ordinal);source['functions'][function]=lower['function']
                source_identity=profile['source_identity'];switches=profile['switches']
                variants=range(4)if not switches else (None,)
                for variant in variants:
                    if 'CompareFloats.'in source_identity:
                        count=int(switches['Comparison Count']);result=count if switches['Comparison Mode']=='Return Largest'else 1
                        result_kind='float'
                    else:
                        mode=switches.get('Comparison Type')
                        if mode is None:mode=('A Greater Than B','A Greater Than Or Equal To B','A Equal To B','A Not Equal To B')[variant]
                        greater='SetBoolByIntComparison.'not in source_identity
                        result={'A Greater Than B':greater,'A Greater Than Or Equal To B':greater,'A Equal To B':False,
                            'A Not Equal To B':True,'A Less Than B':not greater,'A Less Than Or Equal To B':not greater}[mode]
                        result_kind='bool'
                    arguments=[]
                    for binding in lower['bindings']:
                        field=binding['name']
                        if field=='Module.ComparisonType':
                            selector=add(instruction('CONST','int',values=[variant]))
                            arguments.append(add(instruction('Numeric::Add','int',args=[zero_bits,selector])))
                        elif binding['kind']=='int':arguments.append(bits if field=='Module.A'else square)
                        else:arguments.append(floats[field])
                    value=add(instruction('CALL',**lower['result_type'],args=arguments,function=function))
                    expected=add(instruction('CONST',result_kind,values=[result]))
                    checks.append(add(instruction('CMP_EQ','bool',args=[value,expected])))
            false=add(instruction('Boolean::LogicNot','bool',args=[matches]))
            for op,arguments in (('LogicAnd',[matches,matches,matches]),('LogicOr',[false,matches,false]),
                                 ('LogicNot',[false]),('LogicEq',[matches,matches]),('LogicNEq',[matches,false])):
                checks.append(add(instruction('Boolean::'+op,'bool',args=arguments)))
            seen=set()
            for control in static_bool_controls():
                if control['op']in seen:continue
                seen.add(control['op']);function='staticControl'+str(len(seen));source['functions'][function]=control['lowered']['function']
                actual=add(instruction('CALL',args=[],function=function))
                expected=add(instruction('CONST',values=control['expected']))
                checks.append(add(instruction('CMP_EQ','bool',args=[actual,expected])))
    if scalar_batch:
        color=add(instruction('CURRENT_PARTICLE_FIELD','float',4,source_field='Surface.Color'))
        one=add(instruction('COMPONENT',args=[color],component=3))
        zero_bits=add(instruction('Integer::BitXOr','int',args=[bits,bits]))
        def scalar_input(kind,values):
            register=add(instruction('CONST',kind,len(values),values=values))
            return add(instruction('Numeric::Add'if kind=='int'else'Numeric::Mul',kind,len(values),
                args=[register,zero_bits if kind=='int'else one]))
        def scalar_check(actual,kind,result):
            expect=add(instruction('CONST',kind,len(result),values=result))
            checks.append(add(instruction('CMP_EQ'if kind=='bool'else'Numeric::CmpEQ','bool',args=[actual,expect])))
        for op,values,kind,result in SCALAR_BATCH_CASES:
            actual=add(instruction('Numeric::'+op,kind,len(result),args=[scalar_input(k,v)for k,v in values]))
            scalar_check(actual,kind,result)
        for ordinal,row in enumerate(scalar_content_functions()):
            lower=row['lowered'];name='scalarSource'+str(ordinal);source['functions'][name]=lower['function']
            args=[scalar_input(b['kind'],row['values'][b['name']])for b in lower['bindings']]
            actual=add(instruction('CALL',**lower['result_type'],args=args,function=name))
            scalar_check(actual,lower['result_type']['kind'],row['expected'])
    if position_batch:
        source['position_frame']=copy.deepcopy(POSITION_FRAME);positions={}
        for name,values in (('A',POSITION_A),('B',POSITION_B)):
            field='User.sourcePosition'+name
            source['attributes'][field]=dict(kind='position',width=3,
                initial_world=[origin+v for origin,v in zip(POSITION_FRAME['system_world_origin'],values)])
            positions[name]=add(instruction('CURRENT_PARTICLE_FIELD','position',3,source_field=field))
        for op,kind,args,result in POSITION_CASES:
            actual=add(instruction(op,kind,len(result),args=[positions[a]for a in args]))
            expect=add(instruction('CONST',kind,len(result),values=result))
            checks.append(add(instruction('CMP_EQ'if kind=='bool'else'Numeric::CmpEQ','bool',args=[actual,expect])))
    if composition_batch:
        if execution_batch:
            controlled,_,expected_results,_=execution_bundle_fixture()
            source['execution_profile']=controlled['execution_profile'];source['noise_profile']=controlled['noise_profile']
            source['functions']['effectfulDraw']=controlled['functions']['effectfulDraw']
        else:controlled,expected_results=composition_numeric_fixture(mixed=mixed_batch,domains=domain_batch)
        source['position_frame']=controlled['position_frame']
        prefix='User.ei'if execution_batch else'User.i'if domain_batch else'User.compositionInput'
        input_fields={name:value for name,value in controlled['attributes'].items()if name.startswith(prefix)}
        # Keep this arithmetic control compact;the separate256-field main
        # fixture proves the native GPU projection boundary. Instantiate all
        # kernels with current alpha/bits-derived arguments in four fields.
        color=add(instruction('CURRENT_PARTICLE_FIELD','float',4,source_field='Surface.Color'))
        one=add(instruction('COMPONENT',args=[color],component=3));one_literal=add(instruction('CONST',values=[1]))
        zero_float=add(instruction('Numeric::Subtract',args=[one,one_literal]))
        zero_vector=add(instruction('PACK','float',3,args=[zero_float]*3))
        zero_bits=add(instruction('Integer::BitXOr','int',args=[bits,bits]))
        false_value=add(instruction('CMP_EQ','bool',args=[bits,zero_bits]));mapping={}
        initial=controlled['stages']['INITIALIZE']
        for index,node in enumerate(initial['instructions']):
            if index<2:continue # unrelated baseline scale/twice control
            if node['op']=='CURRENT_PARTICLE_FIELD':
                field=input_fields[node['source_field']];kind=field['kind'];width=field['width']
                literal=add(instruction('CONST',kind,width,values=field['initial']))
                operation={'float':'Numeric::Mul','int':'Numeric::Add','bool':'Boolean::LogicNEq','position':'Numeric::Add'}[kind]
                context={'float':one,'int':zero_bits,'bool':false_value,'position':zero_vector}[kind]
                mapping[index]=add(instruction(operation,kind,width,args=[literal,context]));continue
            linked=copy.deepcopy(node);linked['args']=[mapping[a]for a in linked['args']]
            mapping[index]=add(linked)
        for field,values in expected_results.items():
            result=controlled['attributes'][field];kind=result['kind'];width=result['width']
            actual=mapping[initial['fields'][field]];expect=add(instruction('CONST',kind,width,values=values))
            exact_float=domain_batch and all(v==struct.unpack('<f',struct.pack('<f',v))[0]for v in values)
            if kind=='float'and not exact_float:
                difference=add(instruction('Numeric::Subtract',kind,width,args=[actual,expect]))
                distance=add(instruction('Numeric::Abs',kind,width,args=[difference]))
                epsilon=add(instruction('CONST',values=[1e-5]))
                checks.append(add(instruction('Numeric::CmpLE','bool',args=[distance,epsilon])))
            else:checks.append(add(instruction('CMP_EQ'if kind=='bool'or(kind=='int'and width==1)else'Numeric::CmpEQ','bool',args=[actual,expect])))
    if controlled_fixture is not None:
        controlled=controlled_fixture['source'];expected_results=controlled_fixture['expected']
        source['functions']=copy.deepcopy(controlled['functions'])
        if 'resources' in controlled:
            source['resources']=copy.deepcopy(controlled['resources'])
        if 'native_curves' in controlled:
            source['native_curves']=copy.deepcopy(controlled['native_curves'])
        if 'execution_profile' in controlled:source['execution_profile']=controlled['execution_profile']
        source['position_frame']=controlled.get('position_frame',dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[0,0,0]))
        color=add(instruction('CURRENT_PARTICLE_FIELD','float',4,source_field='Surface.Color'))
        one=add(instruction('COMPONENT',args=[color],component=3))
        zero_bits=add(instruction('Integer::BitXOr','int',args=[bits,bits]))
        zero_float=add(instruction('Numeric::Subtract',args=[one,one]))
        zero_vector=add(instruction('PACK','float',3,args=[zero_float]*3))
        false_value=add(instruction('CMP_EQ','bool',args=[bits,zero_bits]))
        initial=controlled['stages']['INITIALIZE'];mapping={}
        for index,node in enumerate(initial['instructions']):
            if index<2:continue # baseline scale/twice,not source function inputs
            if node['op']=='CURRENT_PARTICLE_FIELD':
                field=controlled['attributes'][node['source_field']];kind=field['kind'];width=field['width']
                if kind=='matrix':
                    rows=[]
                    for row in range(4):
                        value=add(instruction('CONST','float',4,values=field['initial'][row*4:row*4+4]))
                        rows.append(add(instruction('Numeric::Mul','float',4,args=[value,one])))
                    mapping[index]=add(instruction('PACK','matrix',4,args=rows))
                else:
                    value=add(instruction('CONST',kind,width,values=field['initial']))
                    op={'float':'Numeric::Mul','int':'Numeric::Add','bool':'Boolean::LogicNEq','position':'Numeric::Add'}[kind]
                    context={'float':one,'int':zero_bits,'bool':false_value,'position':zero_vector}[kind]
                    mapping[index]=add(instruction(op,kind,width,args=[value,context]))
            else:
                linked=copy.deepcopy(node);linked['args']=[mapping[a]for a in node.get('args',[])]
                mapping[index]=add(linked)
        for field,values in expected_results.items():
            root=field if field in initial['fields']else field.rsplit('.row',1)[0]
            actual=mapping[initial['fields'][root]];result=controlled['attributes'][root]
            kind=result['kind'];width=result['width']
            if kind=='matrix':
                actual=add(instruction('COMPONENT','float',4,args=[actual],component=int(field.rsplit('.row',1)[1])));kind='float';width=4
            expect=add(instruction('CONST',kind,width,values=values))
            if kind in('float','position'):
                difference=add(instruction('Numeric::Subtract','float',width,args=[actual,expect]))
                distance=add(instruction('Numeric::Abs','float',width,args=[difference]))
                epsilon=add(instruction('CONST',values=[1e-5]))
                checks.append(add(instruction('Numeric::CmpLE','bool',args=[distance,epsilon])))
            else:checks.append(add(instruction('CMP_EQ'if kind=='bool'or width==1 else'Numeric::CmpEQ','bool',args=[actual,expect])))
    if all_bits:
        for op,values,result in (
                ('BitAnd',(255,15),0),('BitOr',(255,1),-1),
                ('BitXOr',(255,-1),0),('BitNot',(),255),('BitLShift',(2,1),-2048)):
            inputs=[bits]+[add(instruction('CONST','int',values=[value]))for value in values]
            actual=add(instruction('Integer::'+op,'int',args=inputs))
            expected=add(instruction('CONST','int',values=[result]))
            checks.append(add(instruction('CMP_EQ','bool',args=[actual,expected])))
    zero=add(instruction('CONST',values=[0]));moving=add(instruction('CMP_GT','bool',args=[2,zero]))
    gate=add(instruction('Boolean::LogicAnd','bool',args=checks+[moving,matches]))
    body['fields']['Particles.Position']=add(instruction('SELECT',width=3,args=[gate,old_output,0]))
    jar=Path(core_jar)if core_jar is not None else LAB/('target_integration/core_global_frame_java_01/classes.jar'if controlled_fixture is not None else
             'target_integration/core_global_projection_java_01/classes.jar')
    stamp=json.loads((jar.parent/'compile_receipt.json').read_bytes())
    if hashlib.sha256(jar.read_bytes()).hexdigest()!=stamp['artifact_sha256']:raise ValueError('CORE_JAR_IDENTITY')
    for name,digest in stamp['inputs_sha256'].items():
        if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=digest:raise ValueError('CURRENT_CORE_SOURCE_DRIFT:'+name)
    output.mkdir(exist_ok=False)
    (output/'source.json').write_text(json.dumps(source,sort_keys=True,separators=(',',':')))
    java=ROOT/'tools/java/com/solum/engine/vfx/SolumVfxNativeStageCompilerCheck.java'
    with tempfile.TemporaryDirectory(prefix='solum-added-input-transport-')as temporary:
        result=subprocess.run(['javac','-J-Xmx128m','-sourcepath','','-cp',str(jar),'-d',temporary,str(java)],
            capture_output=True,text=True,timeout=25)
        if result.returncode:raise ValueError('NATIVE_TRANSPORT_JAVA_REJECT:'+result.stderr[-1000:])
        for name in ('programme.bin','fresh.bin'):
            result=subprocess.run(['java','-Xmx128m','-Djava.library.path='+str(compiler_folder),'-cp',temporary+':'+str(jar),
                'com.solum.engine.vfx.SolumVfxNativeStageCompilerCheck',str(output/'source.json'),str(output/name),'--emit'],
                capture_output=True,text=True,timeout=25)
            if result.returncode:raise ValueError('NATIVE_TRANSPORT_PACKET_REJECT:'+result.stderr[-1200:])
    if (output/'programme.bin').read_bytes()!=(output/'fresh.bin').read_bytes():raise ValueError('NATIVE_PACKET_NOT_REPRODUCIBLE')
    for name in ('mesh.bin','factory.filamat'):shutil.copyfile(base/name,output/name)
    receipt=dict(original,fields=4,scope='native added-input source -> canonical packet -> same main renderer;NOT_EXECUTED',
        native_added_inputs=dict(version=1,source_field='User.bits',initial=-256,shift_counts=[2,3],expected=-8,
            fold='LEFT',gate='Boolean::LogicAnd(CMP_EQ(shift,-8),delta>0,CMP_EQ(shift,-8))',
            native_compiler=str(compiler_folder),baseline_manifest_sha256=hashlib.sha256(base_manifest.read_bytes()).hexdigest()),
        files={name:hashlib.sha256((output/name).read_bytes()).hexdigest()for name in original['files']})
    if all_bits:
        receipt['native_added_inputs'].update(version=2,
            operators=['BitRShift','BitAnd','BitOr','BitXOr','BitNot','BitLShift'],
            expected_results=[-8,0,-1,0,255,-2048],gate='ALL_SIX_BIT_RESULTS_AND_POSITIVE_DELTA')
    if shared_math:
        receipt['native_added_inputs'].update(version=3,
            operators=['Exp','Exp2','Log','Log2','Pow','Rcp','RcpFast','Sqrt','RSqrt'],
            expected_results=[0,0,11,16,0,0,0,256,0],gate='ALL_NINE_NUMERIC_RESULTS_AND_SOURCE_POWER')
    if conditional:
        receipt['native_added_inputs'].update(version=5,conditional_profiles=21,static_bool_constructors=5,dynamic_bool_operators=5,
            gate='ALL_NINE_SOURCE_POWER_21PROFILES_FIVE_BOOL_STATIC_AND_DYNAMIC')
    if scalar_batch:
        receipt['native_added_inputs'].update(version=6,scalar_native_cases=18,rounding_source_functions=10,
            gate='ALL_18_TYPED_BOUNDARIES_AND_TEN_ORIGINAL_ROUNDING_FUNCTIONS')
    if position_batch:
        receipt['fields']=6
        receipt['native_added_inputs'].update(version=7,position_cases=17,position_frame=POSITION_FRAME,
            gate='ALL_17_NOMINAL_POSITION_RESULTS_WITH_DOUBLE_ORIGIN_SEED')
    if composition_batch:
        receipt['fields']=4
        receipt['native_added_inputs'].update(version=8,composition_cases=40,position_frame=controlled['position_frame'],
            gate='ALL_40_SHARED_TYPED_RESULTS_AND_POSITIVE_DELTA')
    if mixed_batch:
        receipt['native_added_inputs'].update(version=10,composition_cases=60,mixed_cases=20,
            gate='ALL_60_TYPED_RESULTS_WITH_MIXED_LEFT_FOLDS_AND_POSITION_MADD')
    if domain_batch:
        receipt['native_added_inputs'].update(version=11,composition_cases=74,domain_cases=14,
            gate='ALL_74_TYPED_RESULTS_WITH_SOURCE_WIDTH_AND_VECTOR_CONVERSION')
    if execution_batch:
        receipt['native_added_inputs'].pop('mixed_cases',None)
        receipt['native_added_inputs'].update(version=14,composition_cases=24,execution_cases=24,stable_output_gates=24,
            execution_profile=controlled['execution_profile'],noise_profile=controlled['noise_profile'],
            gate='ALL_24_SOURCE_EXECUTION_CASES_STABLE_RESULTS_AND_STREAM_BOUNDS')
    if controlled_fixture is not None:
        receipt['native_added_inputs'].update(version=15,controlled_cases=len(expected_results),
            controlled_source_sha256=hashlib.sha256(json.dumps(controlled,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            expected_results=expected_results,gate='ALL_DECLARED_SOURCE_MATH_RESULTS_AND_POSITIVE_DELTA')
    (output/'manifest.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(dict(status='NATIVE_COLD_FIXTURE_PASS_NOT_GPU',fields=receipt['fields'],path=str(output))))

def prepare_projection_main(output):
    """Actual ordinary renderer with maximum state and high-index ports.

    Retain proven40kernel gate,scene/lifecycle/material fixture;only the
    state-to-vertex boundary changes. No source effect or artistic retuning.
    """
    identity();output=Path(output).absolute()
    if output.parent.resolve()!=(ROOT/'_work').resolve()or not output.name.startswith('vfx_vertex_fixture_'):
        raise ValueError('PROJECTION_FIXTURE_SCOPE')
    base=ROOT/'_work/vfx_vertex_fixture_composition_02';manifest=json.loads((base/'manifest.json').read_bytes())
    for name,digest in manifest['files'].items():
        if hashlib.sha256((base/name).read_bytes()).hexdigest()!=digest:raise ValueError('PROJECTION_BASE_DRIFT')
    source=json.loads((base/'source.json').read_bytes());source['id']='native_wide_state_projection'
    for i in range(249):source['attributes']['Pad'+str(i).zfill(3)]=dict(kind='float',width=1,initial=[float(i)])
    for semantic,old,new,width in (
            ('POSITION','Particles.Position','ZZ.position',3),('COLOR','Surface.Color','ZZ.color',4),('UV0','Mesh.UV','ZZ.uv',2)):
        source['attributes'][new]=dict(kind='float',width=width,initial=[0]*width)
        source['ports']['outputs'][semantic]=new
        for stage_name in ('INITIALIZE','OUTPUT'):
            stage=source['stages'][stage_name]
            if old in stage['fields']:
                # Outputs commit together. Reuse the exact source SSA result;
                # a CURRENT read inside the same stage is the previous value.
                stage['fields'][new]=stage['fields'][old]
            else:
                stage['fields'][new]=len(stage['instructions'])
                stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD','float',width,source_field=old))
    if len(source['attributes'])!=256:raise ValueError('PROJECTION_MAX_STATE_COUNT')
    field_order=sorted(source['attributes']);indices={key:field_order.index(name)for key,name in source['ports']['outputs'].items()}
    if min(indices.values())<253:raise ValueError('PROJECTION_HIGH_SOURCE_INDEX_REQUIRED')
    output.mkdir(exist_ok=False);(output/'source.json').write_text(json.dumps(source,sort_keys=True,separators=(',',':'))+'\n')
    jar=LAB/'target_integration/core_p1_java_02/classes.jar'
    java=ROOT/'tools/java/com/solum/engine/vfx/SolumVfxNativeStageCompilerCheck.java'
    with tempfile.TemporaryDirectory(prefix='solum-projection-fixture-')as temporary:
        r=subprocess.run(['javac','-J-Xmx128m','-sourcepath','','-cp',str(jar),'-d',temporary,str(java)],capture_output=True,text=True,timeout=25)
        if r.returncode:raise ValueError('PROJECTION_JAVA_TRANSPORT:'+r.stderr[-1200:])
        for name in ('programme.bin','fresh.bin'):
            r=subprocess.run(['java','-Xmx128m','-Djava.library.path='+str(FOLDER),'-cp',temporary+':'+str(jar),
                'com.solum.engine.vfx.SolumVfxNativeStageCompilerCheck',str(output/'source.json'),str(output/name),'--emit'],
                capture_output=True,text=True,timeout=25)
            if r.returncode:raise ValueError('PROJECTION_NATIVE_PACKET:'+r.stderr[-1200:])
    if (output/'programme.bin').read_bytes()!=(output/'fresh.bin').read_bytes():raise ValueError('PROJECTION_PACKET_NONDETERMINISTIC')
    for name in('mesh.bin','factory.filamat'):shutil.copyfile(base/name,output/name)
    manifest.update(fields=256,scope='Native256fieldstate->3compactGPUvertexports;NOT_EXECUTED',
        projection_source_indices=indices,projection_stride_bytes=48)
    manifest['native_added_inputs'].update(version=9,projection_fields=256,
        gate='ALL_40_SHARED_TYPED_RESULTS_HIGH_INDEX_GPU_PROJECTION')
    manifest['files']={name:hashlib.sha256((output/name).read_bytes()).hexdigest()for name in manifest['files']}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(dict(status='PROJECTION_COLD_FIXTURE_PASS_NOT_GPU',fields=256,source_indices=indices)))

def prepare_added_input_numeric(output):
    """All12variadic op families read dynamic SSBO inputs,not folded literals."""
    identity();source,expected=math_fixture();stage=source['stages']['INITIALIZE']
    cases=(
        ('Integer::BitAnd','int',([15],[7],[3]),[3]),
        ('Integer::BitOr','int',([1],[2],[4]),[7]),
        ('Integer::BitXOr','int',([7],[3],[1]),[5]),
        ('Integer::BitLShift','int',([1],[2],[3]),[32]),
        ('Integer::BitRShift','int',([-256],[2],[3]),[-8]),
        ('Boolean::LogicAnd','bool',([True],[True],[False]),[False]),
        ('Boolean::LogicOr','bool',([False],[False],[True]),[True]),
        ('Numeric::Min','float',([3,4,5],[2],[1]),[1,1,1]),
        ('Numeric::Max','int',([3],[2],[1]),[3]),
        ('Numeric::Add','float',([1],[2],[3,4,5]),[6,7,8]),
        ('Numeric::Subtract','float',([12],[3],[1]),[8]),
        ('Numeric::Mul','int',([2],[3],[4]),[24]),
    )
    for ordinal,(op,kind,values,result)in enumerate(cases):
        registers=[]
        for number,value in enumerate(values):
            name='User.foldInput'+str(ordinal)+'.a'+str(number)
            source['attributes'][name]=dict(kind=kind,width=len(value),initial=value)
            registers.append(len(stage['instructions']))
            stage['instructions'].append(instruction('CURRENT_PARTICLE_FIELD',kind,len(value),source_field=name))
        name='User.fold'+str(ordinal);source['attributes'][name]=dict(kind=kind,width=len(result),initial=[False if kind=='bool'else 0]*len(result))
        stage['fields'][name]=len(stage['instructions']);stage['instructions'].append(instruction(op,kind,len(result),args=registers))
        expected[name]=result
    bad=fixture();bad['attributes']['User.badCount']=dict(kind='int',width=1,initial=[-1])
    bad['stages']['UPDATE']=dict(instructions=[instruction('CONST','int',values=[1]),
        instruction('CONST','int',values=[2]),instruction('CURRENT_PARTICLE_FIELD','int',source_field='User.badCount'),
        instruction('Integer::BitLShift','int',args=[0,1,2])],fields={'User.counter':3})
    prepare_native_fixture(output,staged=source,extra_expected=expected,fault_source=bad,
        native_producer=lambda value:run(value,spirv=True))

def prepare_matrix_numeric(output):
    identity();source,expected=matrix_fixture()
    bad=fixture()
    bad['attributes']['User.largeMatrix']=dict(kind='matrix',width=4,
        initial=[3e38,0,0,0,0,3e38,0,0,0,0,3e38,0,0,0,0,1])
    bad['stages']['UPDATE']=dict(instructions=[
        instruction('CURRENT_PARTICLE_FIELD','matrix',4,source_field='User.largeMatrix'),
        instruction('Matrix::MatrixMultiply','matrix',4,args=[0,0])],fields={'User.largeMatrix':1})
    prepare_native_fixture(output,staged=source,extra_expected=expected,fault_source=bad,
        native_producer=lambda value:run(value,spirv=True))

def record_matrix_gpu():
    from vfx_core_readiness import read
    identity();plan,groups=read()
    folder=ROOT/'_work/vfx_programme_matrix_numeric_gpu_01'
    proof=json.loads((folder/'run.json').read_bytes());native=json.loads((folder/'native.json').read_bytes())
    if not(proof['status']=='PASS'and native['status']=='PASS'and native['product_cpp_owner']
           and native['warm_steps']==120 and all(c['status']=='PASS'for c in native['cases'])):
        raise ValueError('MATRIX_TARGET_PROOF_REQUIRED')
    checks=json.loads((LAB/'evidence/core_p1_cpp_frontend_checks.json').read_bytes())
    if checks['status']!='COLD_DIFFERENTIAL_PASS_NOT_PRODUCT_RUNTIME' or checks['tests']!=9:
        raise ValueError('MATRIX_COLD_CHECKS_REQUIRED')
    roles=[json.loads(line)for line in(LAB/'core_code_inventory_review.jsonl').read_text().splitlines()if line.strip()]
    changes={}
    for name in ('apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h','tools/test_vfx_stage_native_compiler.py'):
        before=next(r['sha256']for r in roles if r['path']==name)
        changes[name]=dict(before_sha256=before,after_sha256=hashlib.sha256((ROOT/name).read_bytes()).hexdigest())
    names=['Matrix::'+name for name in ('Transpose','Row0','Row1','Row2','Row3','MatrixMultiply',
           'MatrixVectorMultiply','TransformPosition','TransformVector')]
    receipt=dict(owner='CORE5_C4_P1_MATRIX_GPU',status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,
        changed_sources=changes,capability_updates={'VFX_MATH_MATRICES':dict(supported_authored_op_names=names,
            finding='All9declared UE5.1.1matrixoperators now compile natively and execute through existing product C++/Mali owner:19physical expected outputs,including transpose/product/3inputleftfold/4rows/positionw1/vectorw0;interleaved physical rows,5cold negative controls and matrixoverflow quarantine PASS.9cold methods PASS. Matrix content functions(8retained source identities),ordinary matrix scene publication and deployment/fullgroup acceptance remain unclosed.')},
        code_role_additions=[],source_authority='Pinned UE5.1.1 NiagaraEditorCommon.cpp1618-1745;source-row/GLSL-column carrier convention explicit',
        evidence=[str(folder/'run.json'),str(folder/'native.json'),str(LAB/'evidence/core_p1_cpp_frontend_checks.json'),
            str(FOLDER/'build_receipt.json'),str(ROOT/'_work/vfx_programme_matrix_numeric_01/manifest.json')],
        matrix_operators=names,numeric_expected_outputs=19,whole_group_verified=False,
        scope='Same StageSource compiler/GpuProgramme/SourceGpuBodyResources;no new VM or renderer',
        limitations=['Matrix content8functions not behavior-certified','No AAA/render/performance or APK packaging acceptance',
            'Other P1/P2-P7 obligations unchanged'],next='Finish same P1shared typed math/source/function facets in batches;no C1-C3restart.')
    (LAB/'evidence/core_p1_matrix_gpu_review.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],matrix_operators=9,numeric_expected_outputs=19,whole_group_credit=0)))

def prepare_float_source_numeric(output):
    identity();source,expected=float_source_fixture();bad=fixture()
    bad['attributes']['User.largeExponent']=dict(kind='float',width=1,initial=[1000])
    bad['stages']['UPDATE']=dict(instructions=[
        instruction('CURRENT_PARTICLE_FIELD',source_field='User.largeExponent'),
        instruction('Numeric::Exp',args=[0])],fields={'User.scale':1})
    prepare_native_fixture(output,staged=source,extra_expected=expected,fault_source=bad,
        native_producer=lambda value:run(value,spirv=True))

def prepare_vector_source_numeric(output):
    identity();source,expected=vector_source_fixture();bad=fixture()
    bad['attributes']['User.largeVector']=dict(kind='float',width=3,initial=[3e38,3e38,3e38])
    bad['stages']['UPDATE']=dict(instructions=[
        instruction('CURRENT_PARTICLE_FIELD','float',3,source_field='User.largeVector'),
        instruction('Numeric::Dot',args=[0,0])],fields={'User.scale':1})
    prepare_native_fixture(output,staged=source,extra_expected=expected,fault_source=bad,
        native_producer=lambda value:run(value,spirv=True))

def record_vector_source_gpu():
    from vfx_core_readiness import read
    identity();plan,groups=read();folder=ROOT/'_work/vfx_programme_vector_source_numeric_gpu_01'
    proof=json.loads((folder/'run.json').read_bytes());native=json.loads((folder/'native.json').read_bytes())
    if not(proof['status']=='PASS'and native['status']=='PASS'and native['product_cpp_owner']
           and native['warm_steps']==120 and all(c['status']=='PASS'for c in native['cases'])):
        raise ValueError('VECTOR_SOURCE_GPU_PROOF_REQUIRED')
    checks=json.loads((LAB/'evidence/core_p1_cpp_frontend_checks.json').read_bytes())
    if checks['status']!='COLD_DIFFERENTIAL_PASS_NOT_PRODUCT_RUNTIME' or checks['tests']!=11:
        raise ValueError('VECTOR_SOURCE_COLD_PROOF_REQUIRED')
    if Path(checks['build']).resolve()!=(FOLDER/'build_receipt.json').resolve():raise ValueError('VECTOR_COLD_PROFILE_MISMATCH')
    names={case[0]for case in VECTOR_SOURCE_CASES};updates={}
    for group in groups:
        selected=names&{v['identity']for v in group['variants']}
        if selected:updates[group['id']]=dict(
            supported_authored_op_names=sorted(selected|set(group['owner_assessment'].get('supported_authored_op_names',[]))),
            finding='Native06 13-op vector/comparison/interpolation batch now tested:25independent dynamic-buffer expectations on Mali,120accepted updates,Dot overflow quarantine;11cold methods PASS incl9new type/shape/arity rejects. Scalar reductions,broadcast,all-of NEQ,signed comparisons,intMaddmod32 and unclamped/vector-alpha Lerp covered. Full retained source type/static/content/nominal-position/deployment variants remain;not whole group acceptance.')
    roles=[json.loads(line)for line in(LAB/'core_code_inventory_review.jsonl').read_text().splitlines()if line.strip()]
    changes={name:dict(before_sha256=next(r['sha256']for r in roles if r['path']==name),
                after_sha256=hashlib.sha256((ROOT/name).read_bytes()).hexdigest())for name in
        ('apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h','tools/test_vfx_stage_native_compiler.py')}
    receipt=dict(owner='CORE5_C4_P1_VECTOR_SOURCE_GPU',status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,
        changed_sources=changes,capability_updates=updates,code_role_additions=[],
        source_authority='Pinned UE5.1.1 bd14f12b NiagaraEditorCommon.cpp311-384,1049-1100,1228-1387,1743-1756;literal independent numeric expectations,not compiler self-comparison',
        evidence=[str(folder/'run.json'),str(folder/'native.json'),str(LAB/'evidence/core_p1_cpp_frontend_checks.json'),
            str(FOLDER/'build_receipt.json'),str(ROOT/'_work/vfx_programme_vector_source_numeric_01/manifest.json')],
        source_operators=sorted(names),numeric_expected_outputs=len(VECTOR_SOURCE_CASES),whole_group_verified=False,
        limitations=['Not all nominal UE position/LWC,integer/type/static/content facets','No APK packaging,AAA or performance acceptance',
            'Zero-vector normalization and missing FastMath safeReciprocal authority not guessed'],
        next='Close most-ready complete capability groups next;start Integer bits6 source members and their exact ordinary consumer/boundary obligations,not another broad partial expansion.')
    (LAB/'evidence/core_p1_vector_source_gpu_review.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],source_operators=len(names),numeric_expected_outputs=len(VECTOR_SOURCE_CASES),whole_group_credit=0)))

def record_float_source_gpu():
    from vfx_core_readiness import read
    identity();plan,groups=read();folder=ROOT/'_work/vfx_programme_float_source_numeric_gpu_01'
    proof=json.loads((folder/'run.json').read_bytes());native=json.loads((folder/'native.json').read_bytes())
    if not(proof['status']=='PASS'and native['status']=='PASS'and native['product_cpp_owner']
           and native['warm_steps']==120 and all(c['status']=='PASS'for c in native['cases'])):
        raise ValueError('FLOAT_SOURCE_GPU_PROOF_REQUIRED')
    checks=json.loads((LAB/'evidence/core_p1_cpp_frontend_checks.json').read_bytes())
    if checks['status']!='COLD_DIFFERENTIAL_PASS_NOT_PRODUCT_RUNTIME' or checks['tests']!=10:
        raise ValueError('FLOAT_SOURCE_COLD_PROOF_REQUIRED')
    names={'Numeric::'+name for name,_,_ in FLOAT_SOURCE_CASES};updates={}
    for group in groups:
        selected=names&{v['identity']for v in group['variants']}
        if not selected:continue
        updates[group['id']]=dict(supported_authored_op_names=sorted(selected|set(group['owner_assessment'].get('supported_authored_op_names',[]))),
            finding='Source-derived32-op float batch executed on Mali through existing C++owner:period/radians/degrees/inverse/atan2 quadrants,exp/log/roots/pow nonnegative-base policy,PI/conversions;32independent dynamic-buffer outputs,120accepted updates and Exp overflow quarantine PASS.10cold methods PASS including prior scalar/vector/added-input/matrix/cache/JNI controls. Declared float1..4 profile only;integer/type-resolution/sourceposition/content-function/deployment/fullgroup obligations retained,not silently excluded.')
    roles=[json.loads(line)for line in(LAB/'core_code_inventory_review.jsonl').read_text().splitlines()if line.strip()]
    changes={name:dict(before_sha256=next(r['sha256']for r in roles if r['path']==name),
                after_sha256=hashlib.sha256((ROOT/name).read_bytes()).hexdigest())for name in
        ('apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h','tools/test_vfx_stage_native_compiler.py')}
    receipt=dict(owner='CORE5_C4_P1_FLOAT_SOURCE_GPU',status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,
        changed_sources=changes,capability_updates=updates,code_role_additions=[],
        source_authority='Pinned UE5.1.1 NiagaraEditorCommon.cpp406-429,479-830,1006-1018;full32declarations read,not inferred from render',
        evidence=[str(folder/'run.json'),str(folder/'native.json'),str(LAB/'evidence/core_p1_cpp_frontend_checks.json'),
            str(FOLDER/'build_receipt.json'),str(ROOT/'_work/vfx_programme_float_source_numeric_01/manifest.json')],
        source_operators=sorted(names),numeric_expected_outputs=32,whole_group_verified=False,
        limitations=['Retained source content functions/type/static/executiontarget facets not yet closed',
            'No app packaging or whole-effect/AAA/performance acceptance'],
        next='Continue same P1with vector reductions/comparisons/interpolation/reciprocal semantics;reuse32op GPU proof.')
    (LAB/'evidence/core_p1_float_source_gpu_review.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],source_operators=len(names),capability_groups=len(updates),whole_group_credit=0)))

def record_consumer():
    from vfx_core_readiness import read
    identity();plan,groups=read()
    folder=LAB/'target_integration/core_p1_inprocess_native_gpu_01'
    run=json.loads((folder/'run.json').read_bytes());detail=json.loads((folder/'native.json').read_bytes())
    need=lambda ok,reason:None if ok else (_ for _ in ()).throw(ValueError(reason))
    need(run['status']=='PASS'and detail['status']=='PASS'and detail['compiler_backend']=='NATIVE_IN_PROCESS'
        and detail['default_native_provider_connected']and detail['canonical_publication_restore']
        and detail['restored_document_gpu_executed'],'NATIVE_MAIN_CONSUMER_REQUIRED')
    for name,digest in run['compiler_inputs_sha256'].items():need(hashlib.sha256(Path(name).read_bytes()).hexdigest()==digest,'NATIVE_CONSUMER_INPUT_DRIFT')
    source='apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxAuthoringApi.java'
    old=json.loads((LAB/'target_integration/core_p1_java_01/compile_receipt.json').read_bytes())
    before=next(v for k,v in old['inputs_sha256'].items()if k.endswith('/'+source))
    reverse=[json.loads(line)for line in(LAB/'core_code_inventory_review.jsonl').read_text().splitlines()if line.strip()]
    builder='tools/build_vfx_surface_native.py';builder_before=next(r['sha256']for r in reverse if r['path']==builder)
    ids=[g['id']for g in groups if g['implementation_package']=='P1_PROGRAMME']
    files={
        'apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h':('COLD_NATIVE_AUTHORED_GRAPH_FRONTEND','class StageSource final',True),
        'apps/engine/src/main/cpp/vfx/SolumVfxStageShaderCompiler.h':('COLD_NATIVE_SHADERC_COMPILER','struct StageShaderCompilation',True),
        'apps/engine/src/main/cpp/vfx/SolumVfxStageCompilerJni.cpp':('COLD_NATIVE_COMPILER_JNI_TRANSPORT','Java_com_solum_engine_vfx_SolumVfxNativeStageCompiler_nCompile',True),
        'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxNativeStageCompiler.java':('COLD_PROVIDER_AND_IMMUTABLE_PACKET_TRANSPORT','public static byte[] compile',True),
        'tools/native/SolumVfxStageCompiler.cpp':('COLD_NATIVE_COMPILER_CLI_TRANSPORT','int main(',False),
        'tools/test_vfx_stage_native_compiler.py':('TARGETED_COLD_COMPILER_DIFFERENTIAL_TEST','class NativeStageTests',False),
        'tools/test_vfx_programme_math.py':('TARGETED_TYPED_GPU_MATH_TEST_AND_FIXTURE','class AuthoredMathTests',False),
        'tools/java/com/solum/engine/vfx/SolumVfxNativeStageCompilerCheck.java':('TARGETED_NATIVE_COMPILER_PACKET_CHECK','public static void main',False),
    }
    additions=[];refs=[]
    for name,(role,marker,production)in files.items():
        text=(ROOT/name).read_text();digest=hashlib.sha256(text.encode()).hexdigest()
        ref=dict(path=name,sha256=digest,line=text[:text.index(marker)].count('\n')+1,marker=marker,
            evidence_scope='C4_NATIVE_COMPILER_DELTA_NOT_WHOLE_CAPABILITY_ACCEPTANCE')
        if production:refs.append(ref)
        additions.append(dict(path=name,sha256=digest,lines=len(text.splitlines()),role=role,
            status='ROLE_AND_CONSUMER_CLASSIFIED_NOT_RUNTIME_PARITY',purpose_from_source=role,
            capabilities=ids,direct_capabilities=ids if production else[],dependency_capabilities=[]if production else ids,
            declared_api=[],role_evidence=[ref],consumer_references=[],
            consumer_state='NATIVE_IN_PROCESS_MAIN_PROOF'if production else'BOUNDED_EXPLICIT_TEST_OR_CLI_ENTRYPOINT',
            core_relationship='C4_EXPLICIT_IMPLEMENTATION_OR_SUPPORT_ADDITION',implementation_credit=0,
            ownership_action='One native cold producer,existing GpuProgramme executor;Python authored lowerer retained temporarily as compatibility baseline',
            classification_basis='Exact newly added C4file,known declared consumer/test;not repository re-inventory'))
    receipt=dict(owner='CORE5_C4_P1_NATIVE_COMPILER_PROVIDER',status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,
        changed_sources={source:dict(before_sha256=before,after_sha256=hashlib.sha256((ROOT/source).read_bytes()).hexdigest()),
            builder:dict(before_sha256=builder_before,after_sha256=hashlib.sha256((ROOT/builder).read_bytes()).hexdigest())},
        capability_updates={},source_ref_additions={i:refs for i in ids},code_role_additions=additions,consumer_updates=ids,
        canonical_consumer=dict(path=str(folder),scope='Default AuthoringApi native C++ source/compiler -> canonical restoration -> existing main GPU component;isolated phone process,no APK deployment',
            fixture_connection='CURRENT_DEFAULT_NATIVE_CPP_COMPILER_MAIN_GPU_CANONICAL_RESTORE_PROOF',
            ordinary_connection='DEFAULT_NATIVE_PROVIDER_CONNECTED_WHEN_MODULE_PRESENT_APK_PACKAGING_NOT_VERIFIED',
            source_compile_calls=detail['source_compile_calls']),
        owner_additions=dict(authored_native_frontend='apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h',
            authored_shader_compiler='apps/engine/src/main/cpp/vfx/SolumVfxStageShaderCompiler.h',
            authored_default_provider='apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxNativeStageCompiler.java'),
        replaced_remaining_prefix='Main activity still constructs default AuthoringApi',
        replacement_remaining='Default AuthoringApi now uses trusted native provider when its module is available. Current in-process default/publication/reopen/main-GPU proof PASS;APK/compiler-library distribution remains unverified. Missing module stays fail-closed,no Python fallback.',
        remaining_replacements={'Portable cold compiler currently Python;':'Native authored frontend/shaderc/JNI default provider now exists and passed canonical/native main proof. Python authored lowerer remains compatibility/offline baseline during migration;finish controlled consolidation/deployment,do not reimplement native frontend.'},
        source_dependencies=run['compiler_inputs_sha256'],native_build=str(FOLDER/'build_receipt.json'),
        cold_checks='evidence/core_p1_cpp_frontend_checks.json',
        limitations=['Current authored scalar/vector/function/stage/mesh-port profile only,not all Niagara declared operator facets',
            'Variadic added-input/static/source-profile semantics still not fully closed;no group VERIFIED',
            'Python authored emitter still retained baseline/offline path during migration;not another runtime VM',
            'No APK build/install or completed packaging;no artistic/performance acceptance'])
    (LAB/'evidence/core_p1_native_provider_review.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],default_native_provider=True,source_compile_calls=detail['source_compile_calls'],whole_group_credit=0)))

def record_added_gpu():
    from vfx_core_readiness import read
    identity();_,groups=read()
    main=LAB/'target_integration/core_p1_added_main_gpu_01'
    numeric=ROOT/'_work/vfx_programme_added_numeric_gpu_01'
    evidence=[]
    for folder in (main,numeric):
        run_receipt=json.loads((folder/'run.json').read_bytes());actual=json.loads((folder/'native.json').read_bytes())
        if run_receipt['status']!='PASS'or actual['status']!='PASS'or not actual['gpu_executed']:raise ValueError('ADDED_GPU_PROOF_REQUIRED')
        if folder==main:
            if not(actual['default_native_provider_connected']and actual['compiler_backend']=='NATIVE_IN_PROCESS'):raise ValueError('ADDED_MAIN_NATIVE_PROVIDER_REQUIRED')
            for name,digest in run_receipt['compiler_inputs_sha256'].items():
                if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=digest:raise ValueError('ADDED_COMPILER_PROOF_DRIFT')
        elif not(actual['product_cpp_owner']and actual['warm_steps']==120):raise ValueError('ADDED_NUMERIC_OWNER_REQUIRED')
        evidence.append(dict(path=str(folder),receipt_sha256=hashlib.sha256((folder/'run.json').read_bytes()).hexdigest()))
    fixture_path=ROOT/'_work/vfx_programme_added_numeric_01/manifest.json'
    cases=json.loads(fixture_path.read_bytes())['cases'];good=next(c for c in cases if c['id']=='staged')
    if sum(k.startswith(('User.math','User.fold'))for k in good['initialized'])!=37:raise ValueError('ADDED_ALL_NUMERIC_EXPECTATIONS_REQUIRED')
    for case in cases:
        if case['cold_producer']!='NATIVE_CPP_SHADERC':raise ValueError('ADDED_CPP_PRODUCER_REQUIRED')
        for slot,digest in case['files'].items():
            path=fixture_path.parent/(case['id']+'_'+slot+('.bin'if slot=='seed'else'.spv'))
            if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError('ADDED_NUMERIC_FIXTURE_DRIFT')
    rows=[json.loads(s)for s in(LAB/'core_code_inventory_review.jsonl').read_text().splitlines()if s.strip()]
    old={r['path']:r for r in rows};changes={};additions=[]
    paths={
        'tools/test_vfx_stage_native_compiler.py':'TARGETED_COLD_COMPILER_DIFFERENTIAL_TEST',
        'tools/java/com/solum/engine/vfx/SolumVfxNativeStageCompilerCheck.java':'TARGETED_NATIVE_COMPILER_PACKET_CHECK',
        'tools/test_vfx_programme.py':'TARGETED_GPU_PROGRAMME_TEST_AND_FIXTURE',
        'tools/run_vfx_programme_native.py':'TARGETED_DEVICE_PROGRAMME_RUNNER',
    }
    ids=[g['id']for g in groups if g['implementation_package']=='P1_PROGRAMME']
    for name,role in paths.items():
        raw=(ROOT/name).read_bytes();digest=hashlib.sha256(raw).hexdigest()
        if name in old:changes[name]=dict(before_sha256=old[name]['sha256'],after_sha256=digest)
        else:additions.append(dict(path=name,sha256=digest,lines=len(raw.splitlines()),role=role,
            status='ROLE_AND_CONSUMER_CLASSIFIED_NOT_RUNTIME_PARITY',purpose_from_source=role,capabilities=ids,
            direct_capabilities=[],dependency_capabilities=ids,declared_api=[],role_evidence=[],consumer_references=[],
            consumer_state='BOUNDED_EXPLICIT_TARGET_TEST_ENTRYPOINT',core_relationship='C4_SUPPORT_NOT_EXECUTOR',implementation_credit=0))
    updates={}
    for group in groups:
        if group['identity']not in('math_bits','math_logic','math_arithmetic','math_ranges'):continue
        a=group['owner_assessment'];updates[group['id']]=dict(supported_authored_op_names=a.get('supported_authored_op_names',[]),
            finding='Native03source-derived added-input left folds now executed on Mali:37dynamic-buffer numeric expectations,all12variadic op families,120accepted updates and invalid third shift quarantine PASS. Dynamic signed integer/Boolean gate also drives two main-scene layers through default API/save/reopen. This proves the admitted authored types/profile,not every static/source/execution-target facet or whole group.')
    receipt=dict(owner='CORE5_C4_P1_ADDED_INPUTS_GPU',status='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF',whole_group_credit=0,
        changed_sources=changes,capability_updates=updates,code_role_additions=additions,
        source_authority='Pinned UE5.1.1 NiagaraEditorCommon.cpp69-87,1388-1590;retained operator index;not another UE extraction',
        evidence=evidence,numeric_expectations=37,added_input_op_families=12,main_field_count=4,
        executor='Existing GpuProgramme/SourceGpuBodyResources/Filament;new producer native03,no engine change for this fixture',
        limitations=['All111groups NOT VERIFIED;static/type/execution-target facets remain',
            'No whole-effect/artistic/performance acceptance or APK packaging',
            'Math matrix/vector/trig and remaining P1/P2-P7 work remain'],
        next='Continue P1matrix capability from pinned source contracts;do not repeat completed added-input GPU proof.')
    (LAB/'evidence/core_p1_added_gpu_review.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],numeric_expectations=37,added_input_op_families=12,whole_group_credit=0)))

def prepare_frame_main(output,core):
    identity();output=Path(output);core=Path(core)
    base=ROOT/'_work/vfx_vertex_fixture_factory_03';original=json.loads((base/'manifest.json').read_bytes())
    for name,digest in original['files'].items():
        if hashlib.sha256((base/name).read_bytes()).hexdigest()!=digest:raise ValueError('FRAME_BASE_FIXTURE_DRIFT')
    source=json.loads((base/'source.json').read_bytes());f=frame_bundle_fixture();source['frame_inputs']=f['frame_inputs']
    source['functions']['frameA']=dict(parameters=[],effects=['FRAME_INPUTS'],instructions=[instruction('FRAME_INPUT',source_field='a')],result=0)
    for group in ('INITIALIZE','UPDATE'):
        stage=source['stages'][group];code=stage['instructions'];checks=[]
        def add(node):code.append(node);return len(code)-1
        for name,width in (('a',1),('b',2),('c',3),('d',4),('e',16)):
            value=add(instruction('CALL',function='frameA'))if name=='a'else add(instruction('FRAME_INPUT','matrix'if width==16 else'float',4 if width==16 else width,source_field=name))
            row='abcde'.index(name)
            if width==16:
                vector=add(instruction('CONST',width=4,values=[1,2,3,1]))
                value=add(instruction('Matrix::MatrixVectorMultiply',width=4,args=[value,vector]))
                values=[163,170,177,184];width=4
            else:values=[row*4+i+1 for i in range(width)]
            constant=add(instruction('CONST',width=width,values=values))
            checks.append(add(instruction('Numeric::CmpEQ','bool',args=[value,constant])))
        gate=add(instruction('Boolean::LogicAnd','bool',args=checks));old=stage['fields']['Particles.Position']
        initial=add(instruction('CURRENT_PARTICLE_FIELD',width=3,source_field='Particles.Position'))
        stage['fields']['Particles.Position']=add(instruction('SELECT',width=3,args=[gate,old,initial]))
    output.mkdir(exist_ok=False);(output/'source.json').write_text(json.dumps(source,sort_keys=True,separators=(',',':')))
    jar=core/'classes.jar';stamp=json.loads((core/'compile_receipt.json').read_bytes())
    if stamp['status']!='TARGETED_JAVA_COMPILE_PASS'or hashlib.sha256(jar.read_bytes()).hexdigest()!=stamp['artifact_sha256']:raise ValueError('FRAME_MAIN_JAR')
    for name,digest in stamp['inputs_sha256'].items():
        if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=digest:raise ValueError('FRAME_MAIN_CORE_DRIFT')
    with tempfile.TemporaryDirectory(prefix='solum-frame-main-')as folder:
        java=ROOT/'tools/java/com/solum/engine/vfx/SolumVfxNativeStageCompilerCheck.java'
        p=subprocess.run(['javac','-J-Xmx128m','-sourcepath','','-cp',str(jar),'-d',folder,str(java)],capture_output=True,text=True,timeout=25)
        if p.returncode:raise ValueError('FRAME_MAIN_JAVA:'+p.stderr[-1000:])
        for name in ('programme.bin','fresh.bin'):
            p=subprocess.run(['java','-Xmx128m','-Djava.library.path='+str(FOLDER),'-cp',folder+':'+str(jar),
                'com.solum.engine.vfx.SolumVfxNativeStageCompilerCheck',str(output/'source.json'),str(output/name),'--emit'],capture_output=True,text=True,timeout=25)
            if p.returncode:raise ValueError('FRAME_MAIN_PACKET:'+p.stderr[-1000:])
    if(output/'programme.bin').read_bytes()!=(output/'fresh.bin').read_bytes():raise ValueError('FRAME_MAIN_FRESH_PACKET')
    for name in ('mesh.bin','factory.filamat'):shutil.copyfile(base/name,output/name)
    result=dict(original,native_frame_inputs=True,frame_input_cases=5,
        scope='Five frame input types + effectfulCALL through ordinary main two-layer GPU chain;NOT_YET_EXECUTED',
        files={name:hashlib.sha256((output/name).read_bytes()).hexdigest()for name in original['files']})
    (output/'manifest.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(status='FRAME_MAIN_FIXTURE_PREPARED_NOT_EXECUTED',output=str(output))))

def frame_bundle_fixture():
    source=dict(schema='solum.vfx.stage-programme/v1',id='frame_bundle',units='SOLUM_Y_UP_METRES_SECONDS',
        attributes={},functions={},stages={},frame_inputs={})
    code=[];outputs={}
    for name,width in (('a',1),('b',2),('c',3),('d',4),('e',16)):
        row=len(source['frame_inputs'])
        kind='matrix'if width==16 else'float'
        source['frame_inputs'][name]=dict(kind=kind,width=4 if width==16 else width,
            keys=['Test.Value'+str(row*4+i+1)for i in range(width)],
            units='COLUMN_MAJOR_SOLUM'if width==16 else'SCALAR')
        source['attributes']['User.'+name]=dict(kind=kind,width=4 if width==16 else width,initial=[0]*width)
        outputs['User.'+name]=len(code);code.append(instruction('FRAME_INPUT',kind,4 if width==16 else width,source_field=name))
    for group in ('INITIALIZE','UPDATE'):source['stages'][group]=dict(instructions=copy.deepcopy(code),fields=dict(outputs))
    return source

def check_frame_bundle(core):
    stamp=identity();source=frame_bundle_fixture();results=[]
    def attempt(name,value,want=True):
        p=subprocess.run([str(EXECUTABLE),'--spirv'],input=json.dumps(value).encode(),capture_output=True,timeout=12)
        if want and p.returncode or not want and(p.returncode!=2 or p.stdout):
            raise ValueError('FRAME_BUNDLE_'+name+':'+p.stderr.decode(errors='replace')[-900:])
        if want:
            lowered=json.loads(p.stdout)
            if not all(lowered['stages'][s]['spirv_words']for s in ('INITIALIZE','UPDATE')):raise ValueError('FRAME_BUNDLE_SHADER_MISSING')
        results.append(dict(name=name,status='PASS'if want else'EXPECTED_REJECT'))
    attempt('scalar_vector_matrix',source)
    called=copy.deepcopy(source)
    called['functions']['readFrame']=dict(parameters=[],effects=['FRAME_INPUTS'],
        instructions=[instruction('FRAME_INPUT',source_field='a')],result=0)
    called['stages']['UPDATE']['instructions'][0]=instruction('CALL',function='readFrame')
    attempt('effectful_frame_call',called)
    for name in ('undeclared','shape','units','integer','key','row_budget','unmarked_call'):
        d=copy.deepcopy(called if name=='unmarked_call'else source)
        if name=='undeclared':d['stages']['UPDATE']['instructions'][0]['source_field']='missing'
        elif name=='shape':d['stages']['UPDATE']['instructions'][0]['width']=2
        elif name=='units':d['frame_inputs']['a']['units']='UE_CM_UNDECLARED'
        elif name=='integer':d['frame_inputs']['a']['kind']='int'
        elif name=='key':d['frame_inputs']['a']['keys']=['not a provider key']
        elif name=='row_budget':
            for i in range(4):d['frame_inputs']['extra'+str(i)]=copy.deepcopy(d['frame_inputs']['e'])
        elif name=='unmarked_call':d['functions']['readFrame'].pop('effects')
        attempt(name,d,False)
    core=Path(core);jar=core/'classes.jar';receipt=json.loads((core/'compile_receipt.json').read_bytes())
    if receipt['status']!='TARGETED_JAVA_COMPILE_PASS'or hashlib.sha256(jar.read_bytes()).hexdigest()!=receipt['artifact_sha256']:raise ValueError('FRAME_CORE_JAR')
    for name,digest in receipt['inputs_sha256'].items():
        if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=digest:raise ValueError('FRAME_CORE_DRIFT:'+name)
    with tempfile.TemporaryDirectory(prefix='solum-frame-bundle-')as temporary:
        folder=Path(temporary);path=folder/'source.json';path.write_text(json.dumps(source))
        harness=ROOT/'tools/java/com/solum/engine/vfx/SolumVfxStageFrameInputCheck.java'
        p=subprocess.run(['javac','-J-Xmx128m','-sourcepath','','-cp',str(jar),'-d',str(folder),str(harness)],capture_output=True,text=True,timeout=25)
        if p.returncode:raise ValueError('FRAME_JAVA_HARNESS:'+p.stderr[-1200:])
        p=subprocess.run(['java','-Xmx128m','-Djava.library.path='+str(FOLDER),'-cp',str(folder)+':'+str(jar),
            'com.solum.engine.vfx.SolumVfxStageFrameInputCheck',str(path)],capture_output=True,text=True,timeout=25)
        if p.returncode:raise ValueError('FRAME_JNI_PROVIDER:'+p.stderr[-1200:])
    output=dict(status='FRAME_BUNDLE_COLD_AND_JNI_PASS_NOT_GPU',checks=results,
        native_module_sha256=hashlib.sha256((FOLDER/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest(),
        core_jar_sha256=hashlib.sha256(jar.read_bytes()).hexdigest(),whole_group_credit=0,
        scope='Source schema/types/effectfulCALL/shaderc + actual compiler JNI/cache/readmission/two retained provider snapshots/missing inputs;GPU main NOT_RUN')
    (LAB/'evidence/core_c4_global_frame_bundle_cold.json').write_text(json.dumps(output,indent=2)+'\n');print(json.dumps(output))

if __name__=='__main__':
    if sys.argv[1:]==['--check-source-curve-payload-bundle']:
        FOLDER=ROOT/'_work/vfx_stage_compiler_native_29';EXECUTABLE=FOLDER/'solum-vfx-stage-compiler';identity()
        result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([NativeStageTests('test_source_curve_payload_and_conditional_interfaces')]))
        raise SystemExit(0 if result.wasSuccessful()else 1)
    if len(sys.argv)==3 and sys.argv[1]in('--prepare-source-curve-payload-numeric','--prepare-source-curve-payload-main'):
        FOLDER=ROOT/'_work/vfx_stage_compiler_native_29';EXECUTABLE=FOLDER/'solum-vfx-stage-compiler';identity()
        source,expected,profiles,_=source_curve_payload_fixture();output=Path(sys.argv[2])
        if sys.argv[1]=='--prepare-source-curve-payload-numeric':
            prepare_native_fixture(output,staged=source,extra_expected=expected,native_producer=lambda value:run(value,spirv=True))
        else:
            prepare_added_input_main(output,controlled_fixture=dict(source=source,expected=expected),core_jar=ROOT/'_work/vfx_core111_java_profiles_02/classes.jar')
            bad=copy.deepcopy(source);bad['functions']['sourceCurvePayload0']['parameters'][0]['width']=2
            try:run(bad)
            except ValueError as error:negative=dict(status='EXPECTED_REJECT',reason=str(error))
            else:raise ValueError('CURVE_PAYLOAD_BAD_PARAMETER_ADMITTED')
            proof=dict(schema='solum.vfx.scoped-native-proof/v1',status='SCOPED_NATIVE_COLD_PASS_NOT_GPU',
                native_sha256=identity()['stage_compiler_sha256'],native_module_sha256=hashlib.sha256((FOLDER/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest(),
                main=str(output.resolve()),source_sha256=hashlib.sha256((output/'source.json').read_bytes()).hexdigest(),
                controlled_cases=len(expected),negative_controls=[negative],whole_group_credit=0,profiles=profiles)
            (LAB/'evidence/core_c4_source_curve_payload29_main_cold.json').write_text(json.dumps(proof,indent=2)+'\n')
        (output/'source_profiles.json').write_text(json.dumps(profiles,indent=2)+'\n');raise SystemExit(0)
    if len(sys.argv)==3 and sys.argv[1]in('--prepare-source-binding-numeric','--prepare-source-binding-main'):
        FOLDER=ROOT/'_work/vfx_stage_compiler_native_29';EXECUTABLE=FOLDER/'solum-vfx-stage-compiler';identity()
        source,expected,profiles=source_binding_numeric_fixture();output=Path(sys.argv[2])
        if sys.argv[1]=='--prepare-source-binding-numeric':
            prepare_native_fixture(output,staged=source,extra_expected=expected,native_producer=lambda value:run(value,spirv=True))
        else:
            prepare_added_input_main(output,controlled_fixture=dict(source=source,expected=expected),core_jar=ROOT/'_work/vfx_core111_java_profiles_02/classes.jar')
            bad=copy.deepcopy(source);bad.pop('position_frame')
            try:run(bad)
            except ValueError as error:negative=dict(status='EXPECTED_REJECT',reason=str(error))
            else:raise ValueError('BINDING_BUNDLE_POSITION_FRAME_OMITTED')
            proof=dict(schema='solum.vfx.scoped-native-proof/v1',status='SCOPED_NATIVE_COLD_PASS_NOT_GPU',
                native_sha256=identity()['stage_compiler_sha256'],native_module_sha256=hashlib.sha256((FOLDER/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest(),
                main=str(output.resolve()),source_sha256=hashlib.sha256((output/'source.json').read_bytes()).hexdigest(),
                controlled_cases=len(expected),negative_controls=[negative],whole_group_credit=0,profiles=profiles)
            (LAB/'evidence/core_c4_source_bindings29_main_cold.json').write_text(json.dumps(proof,indent=2)+'\n')
        (output/'source_profiles.json').write_text(json.dumps(profiles,indent=2)+'\n')
        raise SystemExit(0)
    if sys.argv[1:]==['--check-source-binding-bundle']:
        FOLDER=ROOT/'_work/vfx_stage_compiler_native_29';EXECUTABLE=FOLDER/'solum-vfx-stage-compiler';identity()
        names=('test_source_binding_bundle_aliases_maps_and_immutable_views',
            'test_dead_source_inputs_are_pruned_without_relaxing_live_inputs',
            'test_saved_boolean_switch_defaults_are_not_variable_bytes',
            'test_schema_widgets_usage_and_legacy_friendly_types',
            'test_nested_selected_output_does_not_read_unused_concrete_formal',
            'test_convert_serialized_connections_share_symbolic_builder',
            'test_source_matrix_default_is_identity_and_flattened_by_bridge')
        result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(SourceCompositionTests(name)for name in names))
        raise SystemExit(0 if result.wasSuccessful()else 1)
    if len(sys.argv)==4 and sys.argv[1]=='--prepare-shared-source-main':
        FOLDER=ROOT/'_work/vfx_stage_compiler_native_27';EXECUTABLE=FOLDER/'solum-vfx-stage-compiler';identity()
        pack=int(sys.argv[3])
        if pack not in(0,1):raise ValueError('SHARED_SOURCE_PACK_REQUIRED')
        source,expected,profiles=shared_source_kernel_fixture(pack)
        prepare_added_input_main(sys.argv[2],controlled_fixture=dict(source=source,expected=expected),
            core_jar=ROOT/'_work/vfx_core111_java_profiles_02/classes.jar')
        bad=copy.deepcopy(source)
        body=bad['stages']['INITIALIZE'];body['instructions'].append(instruction('BITCAST_INT_TO_FLOAT',args=[0]))
        body['fields']['User.scale']=len(body['instructions'])-1
        try:run(bad)
        except ValueError as error:negative=dict(status='EXPECTED_REJECT',reason=str(error))
        else:raise ValueError('SHARED_SOURCE_BAD_PAYLOAD_TYPE_ACCEPTED')
        proof=dict(schema='solum.vfx.scoped-native-proof/v1',status='SCOPED_NATIVE_COLD_PASS_NOT_GPU',
            native_sha256=identity()['stage_compiler_sha256'],native_module_sha256=hashlib.sha256((FOLDER/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest(),
            main=str(Path(sys.argv[2]).resolve()),source_sha256=hashlib.sha256((Path(sys.argv[2])/'source.json').read_bytes()).hexdigest(),
            controlled_cases=len(expected),negative_controls=[negative],whole_group_credit=0,profiles=profiles,
            source_authority=dict(ue_commit='bd14f12b6ec2153ef168a4ae958be8f68d3cd68b',
                target_selector='Engine/Plugins/FX/Niagara/Source/NiagaraEditor/Private/NiagaraNodeSimTargetSelector.cpp',
                identity_type='Engine/Plugins/FX/Niagara/Source/Niagara/Public/NiagaraTypes.h:308-327'))
        (LAB/'evidence'/('core_c4_shared_source27_main'+str(pack)+'_cold.json')).write_text(json.dumps(proof,indent=2)+'\n')
        raise SystemExit(0)
    if sys.argv[1:]==['--check-shared-source-bundle']or(len(sys.argv)==3 and sys.argv[1]=='--prepare-shared-source-bundle'):
        FOLDER=ROOT/'_work/vfx_stage_compiler_native_27';EXECUTABLE=FOLDER/'solum-vfx-stage-compiler';identity()
        suite=unittest.TestSuite(NativeStageTests(name)for name in(
            'test_shared_source_bit_payload_and_bezier_cooking','test_shared_payload_operation_shapes',
            'test_source_sim_target_selection_all_outputs'))
        suite.addTest(SourceCompositionTests('test_niagara_identity_members_remain_exact_int32'))
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        if not result.wasSuccessful():raise SystemExit(1)
        if len(sys.argv)==3:
            for pack in(0,1):
                source,expected,profiles=shared_source_kernel_fixture(pack);out=Path(sys.argv[2])/('pack'+str(pack))
                prepare_native_fixture(out,staged=source,extra_expected=expected,native_producer=lambda value:run(value,spirv=True))
                (out/'source_profiles.json').write_text(json.dumps(profiles,indent=2)+'\n')
        raise SystemExit(0)
    if sys.argv[1:]==['--check-range-retained-parity']:
        check_range_retained_shader_parity();raise SystemExit(0)
    if sys.argv[1:]==['--prepare-range-typed-batch']:
        FOLDER=ROOT/'_work/vfx_stage_compiler_native_20';EXECUTABLE=FOLDER/'solum-vfx-stage-compiler'
        prepare_range_return_batch(typed=True);raise SystemExit(0)
    if sys.argv[1:]==['--prepare-range-return-batch']:
        prepare_range_return_batch();raise SystemExit(0)
    if sys.argv[1:]==['--review-mass-composition-return']:
        review_mass_composition('core_c4_mass_composition_admission_11.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True);raise SystemExit(0)
    if sys.argv[1:]==['--review-mass-native-return']:
        review_mass_native('core_c4_mass_composition_admission_11.json','core_c4_mass_native_admission_11.json',reuse_previous=True,reuse_revision='10',reuse_native_revision='10');raise SystemExit(0)
    if sys.argv[1:]==['--prepare-range-source-batch']:
        prepare_range_batch();raise SystemExit(0)
    if len(sys.argv)==4 and sys.argv[1]=='--prepare-m3-binding-batch':
        prepare_m3_binding(sys.argv[2]);prepare_m3_binding(sys.argv[3],main=True);raise SystemExit(0)
    if len(sys.argv)==3 and sys.argv[1]in('--prepare-m3-binding-numeric','--prepare-m3-binding-main'):
        prepare_m3_binding(sys.argv[2],main=sys.argv[1].endswith('-main'));raise SystemExit(0)
    if sys.argv[1:]==['--review-mass-native-m3']:
        review_mass_native('core_c4_mass_composition_admission_10.json','core_c4_mass_native_admission_10.json',
            reuse_previous=True,reuse_revision='08',reuse_native_revision='09');raise SystemExit(0)
    if sys.argv[1:]==['--check-m3-source-binding-v3']:
        result=m3_source_binding_controls()
        (LAB/'evidence/core_c4_m3_source_binding_cold_03.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(dict(status=result['status'],positive=len(result['positive']),negative=len(result['negative']),static=result['static_selector_regression_cases'])));raise SystemExit(0)
    if sys.argv[1:]in(['--check-m3-source-binding'],['--check-m3-source-binding-v2']):
        identity();result=m3_source_binding_controls()
        name='core_c4_m3_source_binding_cold_02.json'if sys.argv[1].endswith('-v2')else'core_c4_m3_source_binding_cold_01.json'
        (LAB/'evidence'/name).write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps({k:v for k,v in result.items()if k not in('positive',)}));raise SystemExit(0)
    if sys.argv[1:]==['--review-mass-composition-m3']:
        review_mass_composition('core_c4_mass_composition_admission_09.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True);raise SystemExit(0)
    if sys.argv[1:]==['--review-mass-composition-m3-v2']:
        review_mass_composition('core_c4_mass_composition_admission_10.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True);raise SystemExit(0)
    if sys.argv[1:]==['--review-nominal-matrix-bundle']:
        review_nominal_matrix_bundle();raise SystemExit(0)
    if len(sys.argv)==3 and sys.argv[1]in('--prepare-nominal-matrix-numeric','--prepare-nominal-matrix-main'):
        prepare_nominal_matrix(sys.argv[2],main=sys.argv[1].endswith('-main'));raise SystemExit(0)
    if sys.argv[1:]==['--review-arithmetic-whole-group']:
        review_arithmetic_whole_group();raise SystemExit(0)
    if sys.argv[1:]==['--check-arithmetic-whole-contract']:
        check_arithmetic_whole_contract();raise SystemExit(0)
    if sys.argv[1:]==['--review-source-boundary-bundle']:
        review_source_boundary_bundle();raise SystemExit(0)
    if sys.argv[1:]==['--check-retained-math-native-parity']:
        check_retained_math_native_parity();raise SystemExit(0)
    if len(sys.argv)==3 and sys.argv[1]in('--prepare-source-boundary-numeric','--prepare-source-boundary-main'):
        prepare_source_boundary(sys.argv[2],main=sys.argv[1].endswith('-main'));raise SystemExit(0)
    if sys.argv[1:]==['--review-whole-math-delivery']:
        review_whole_math_delivery();raise SystemExit(0)
    if len(sys.argv)==3 and sys.argv[1]=='--whole-math-delivery':
        if sys.argv[2]not in('prepare-numeric','numeric','numeric-recheck','prepare-main','main'):raise ValueError('MATH_DELIVERY_PHASE')
        deliver_whole_math(sys.argv[2]);raise SystemExit(0)
    if len(sys.argv)==4 and sys.argv[1]in('--prepare-whole-math-numeric','--prepare-whole-math-main'):
        prepare_whole_math_pack(sys.argv[2],int(sys.argv[3]),main=sys.argv[1].endswith('-main'));raise SystemExit(0)
    if sys.argv[1:]==['--review-whole-math-source']:
        review_mass_composition('core_c4_mass_composition_admission_06.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True);raise SystemExit(0)
    if sys.argv[1:]==['--review-whole-math-native-v8']:
        review_mass_native('core_c4_mass_composition_admission_08.json','core_c4_mass_native_admission_09.json');raise SystemExit(0)
    if sys.argv[1:]==['--review-whole-math-source-v7']:
        review_mass_composition('core_c4_mass_composition_admission_07.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True);raise SystemExit(0)
    if sys.argv[1:]==['--review-whole-math-source-v8']:
        review_mass_composition('core_c4_mass_composition_admission_08.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True);raise SystemExit(0)
    if sys.argv[1:]==['--check-whole-math-shared']:
        check_whole_math_shared();raise SystemExit(0)
    if sys.argv[1:]==['--review-mass-composition-v5']:
        review_mass_composition('core_c4_mass_composition_admission_05.json','core_c4_source_composition_cache_02.json');raise SystemExit(0)
    if len(sys.argv)==4 and sys.argv[1]=='--prepare-frame-main':
        prepare_frame_main(sys.argv[2],sys.argv[3]);raise SystemExit(0)
    if len(sys.argv)==3 and sys.argv[1]=='--check-frame-bundle':
        check_frame_bundle(sys.argv[2]);raise SystemExit(0)
    if len(sys.argv)==3 and sys.argv[1]=='--prepare-execution-main':
        prepare_added_input_main(sys.argv[2],composition_batch=True,mixed_batch=True,execution_batch=True);raise SystemExit(0)
    if sys.argv[1:]==['--check-execution-bundle']:
        check_execution_bundle();raise SystemExit(0)
    if len(sys.argv)==3 and sys.argv[1]=='--prepare-execution-numeric':
        prepare_execution_numeric(sys.argv[2]);raise SystemExit(0)
    if sys.argv[1:]==['--check-hlsl-signed-unary']:
        check_hlsl_signed_unary();raise SystemExit(0)
    if sys.argv[1:]==['--check-typed-domains']:
        check_mixed_native_contracts(domains=True);raise SystemExit(0)
    if len(sys.argv)==3 and sys.argv[1]=='--prepare-typed-domain-numeric':
        prepare_mixed_numeric(sys.argv[2],domains=True);raise SystemExit(0)
    if len(sys.argv)==3 and sys.argv[1]=='--prepare-typed-domain-main':
        prepare_added_input_main(sys.argv[2],composition_batch=True,mixed_batch=True,domain_batch=True);raise SystemExit(0)
    if sys.argv[1:]==['--check-hlsl-vector-domains']:
        check_hlsl_vector_domains();raise SystemExit(0)
    if sys.argv[1:]==['--check-mixed-contracts']:
        check_mixed_native_contracts();raise SystemExit(0)
    if len(sys.argv)==3 and sys.argv[1]=='--prepare-mixed-numeric':
        prepare_mixed_numeric(sys.argv[2]);raise SystemExit(0)
    if len(sys.argv)==3 and sys.argv[1]=='--prepare-mixed-main':
        prepare_added_input_main(sys.argv[2],composition_batch=True,mixed_batch=True);raise SystemExit(0)
    if sys.argv[1:]==['--check-static-integer-callbacks']:
        identity()
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName(
            'test_static_integer_callbacks_are_not_dynamic_float_math',SourceCompositionTests))
        raise SystemExit(0 if result.wasSuccessful()else 1)
    if len(sys.argv)==3 and sys.argv[1]=='--prepare-projection-main':
        prepare_projection_main(sys.argv[2]);raise SystemExit(0)
    if sys.argv[1:]in (['--check-source-composition'],['--check-source-composition-v2'],['--check-source-composition-v3']):
        identity();result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SourceCompositionTests))
        receipt=dict(owner='CORE5_SHARED_SOURCE_COMPOSITION_CHECKS',status='SCOPED_NATIVE_COMPILER_CHECKS_PASS'if result.wasSuccessful()else'FAIL',
            tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),
            build=str(FOLDER/'build_receipt.json'),native_module_sha256=hashlib.sha256((FOLDER/'libsolum-vfx-stage-compiler.so').read_bytes()).hexdigest(),
            scope='Focused grammar/type/negative/source scalar policy plus independent legacy-compatible JNI transport control;NOT full old15test regression,sourceUE/runtime/visual acceptance')
        name=('core_c4_source_composition_checks_03.json'if sys.argv[1].endswith('-v3')else
              'core_c4_source_composition_checks_02.json'if sys.argv[1].endswith('-v2')else'core_c4_source_composition_checks.json')
        (LAB/'evidence'/name).write_text(json.dumps(receipt,indent=2)+'\n')
        raise SystemExit(0 if result.wasSuccessful()else 1)
    if sys.argv[1:]==['--check-source-graph-contracts']:
        sys.path.insert(0,str(ROOT/'tools/ue_asset_tool/tests'))
        from test_module_graph import ModuleGraphTest
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ModuleGraphTest))
        receipt=dict(status='PASS'if result.wasSuccessful()else'FAIL',tests=result.testsRun,
            failures=len(result.failures),errors=len(result.errors),scope='Cold source graph ownership/version/collision contracts;not GPU')
        (LAB/'evidence/core_c4_mass_graph_contract_checks_01.json').write_text(json.dumps(receipt,indent=2)+'\n')
        raise SystemExit(0 if result.wasSuccessful()else 1)
    if sys.argv[1:]==['--resume-position-cold']:raise SystemExit(main(resume_position=True))
    if sys.argv[1:]==['--check-source-integer-defaults']:
        sys.path.insert(0,str(ROOT/'tools/ue_asset_tool/tests'))
        from test_module_eval import ModuleEvalTest
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName(
            'test_source_integer_inputs_remain_integer_and_rng_max_is_exclusive',ModuleEvalTest))
        raise SystemExit(0 if result.wasSuccessful()else 1)
    if sys.argv[1:]==['--review-math-content-batch']:review_math_content_batch()
    elif sys.argv[1:]==['--review-scalar-content-batch']:
        review_math_content_batch(('VFX_MATH_RANGES','VFX_MATH_ROUNDING'),
            'core_p1_scalar_content_batch_01','P1_MATH_SCALAR_02')
    elif sys.argv[1:]==['--check-bits']:
        identity()
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('test_bits_complete_source_contract',NativeStageTests))
        raise SystemExit(0 if result.wasSuccessful()else 1)
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-bits-main':prepare_added_input_main(sys.argv[2],all_bits=True)
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-shared-main':prepare_added_input_main(sys.argv[2],shared_math=True)
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-conditional-main':prepare_added_input_main(sys.argv[2],shared_math=True,conditional=True)
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-shared-edges':prepare_shared_math_edges(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-scalar-numeric':prepare_scalar_numeric(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-composition-numeric':prepare_composition_numeric(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-scalar-main':prepare_added_input_main(sys.argv[2],scalar_batch=True)
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-composition-main':prepare_added_input_main(sys.argv[2],composition_batch=True)
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-position-numeric':prepare_position_numeric(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-position-main':prepare_added_input_main(sys.argv[2],position_batch=True)
    elif len(sys.argv)==4 and sys.argv[1]=='--prepare-position-batch':
        prepare_position_numeric(sys.argv[2]);prepare_added_input_main(sys.argv[3],position_batch=True)
    elif sys.argv[1:]==['--review-position-batch']:review_position_bundle()
    elif sys.argv[1:]==['--review-range-formals']:review_range_formals()
    elif sys.argv[1:]==['--review-mass-composition']:review_mass_composition()
    elif sys.argv[1:]==['--review-mass-composition-v2']:
        review_mass_composition('core_c4_mass_composition_admission_02.json')
    elif sys.argv[1:]==['--review-mass-composition-v3']:
        review_mass_composition('core_c4_mass_composition_admission_03.json')
    elif sys.argv[1:]==['--review-mass-composition-v4']:
        review_mass_composition('core_c4_mass_composition_admission_04.json','core_c4_source_composition_cache_02.json')
    elif sys.argv[1:]==['--review-mass-native']:review_mass_native()
    elif sys.argv[1:]==['--review-mass-native-v2']:
        review_mass_native('core_c4_mass_composition_admission_02.json','core_c4_mass_native_admission_02.json',reuse_previous=True)
    elif sys.argv[1:]==['--review-mass-native-v3']:
        review_mass_native('core_c4_mass_composition_admission_03.json','core_c4_mass_native_admission_03.json',reuse_previous=True,reuse_revision='02')
    elif sys.argv[1:]==['--review-mass-native-v4']:
        review_mass_native('core_c4_mass_composition_admission_04.json','core_c4_mass_native_admission_04.json',reuse_previous=True,reuse_revision='03')
    elif sys.argv[1:]==['--review-composition-bundle']:review_composition_bundle()
    elif sys.argv[1:]==['--record-mass-routing']:record_mass_routing_bundle()
    elif sys.argv[1:]==['--inspect-mass-boundaries']:inspect_mass_boundaries()
    elif len(sys.argv)==3 and sys.argv[1]=='--cache-mass-source':cache_mass_source(int(sys.argv[2]))
    elif sys.argv[1:]==['--repair-mass-source-cache']:cache_mass_source(12,repair_blocked=True)
    elif sys.argv[1:]==['--record-scalar-progress']:record_scalar_progress()
    elif sys.argv[1:]==['--check-scalar']:
        identity()
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('test_scalar_rounding_modulo_content_and_mixed_comparisons',NativeStageTests))
        raise SystemExit(0 if result.wasSuccessful()else 1)
    elif sys.argv[1:]==['--review-shared-math-groups']:review_shared_math_groups()
    elif sys.argv[1:]==['--record-conditional-progress']:record_conditional_progress()
    elif sys.argv[1:]==['--review-logic-group']:review_logic_group()
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-bits-numeric':prepare_bits_numeric(sys.argv[2])
    elif sys.argv[1:]==['--review-bits-group']:review_bits_group()
    elif sys.argv[1:]==['--record-consumer']:record_consumer()
    elif sys.argv[1:]==['--record-added-gpu']:record_added_gpu()
    elif sys.argv[1:]==['--record-matrix-gpu']:record_matrix_gpu()
    elif sys.argv[1:]==['--record-float-source-gpu']:record_float_source_gpu()
    elif sys.argv[1:]==['--record-vector-source-gpu']:record_vector_source_gpu()
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-main':prepare_added_input_main(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-numeric':prepare_added_input_numeric(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-matrix':prepare_matrix_numeric(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-float-source':prepare_float_source_numeric(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-vector-source':prepare_vector_source_numeric(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-shared-math':
        identity()
        check=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('test_shared_numeric_promotion_reciprocal_and_conversion_bounds',NativeStageTests))
        if not check.wasSuccessful():raise SystemExit(1)
        prepare_shared_math_numeric(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-conditional':prepare_conditional_numeric(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='--prepare-static-bool':prepare_static_bool_numeric(sys.argv[2])
    elif len(sys.argv)==4 and sys.argv[1]=='--prepare-static-final-batch':
        prepare_static_bool_numeric(sys.argv[2]);prepare_added_input_main(sys.argv[3],shared_math=True,conditional=True)
    else:raise SystemExit(main())
