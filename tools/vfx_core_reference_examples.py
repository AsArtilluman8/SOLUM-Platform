"""Executable cold documentation examples. No shader binary build or GPU claim.

Derived from existing test_vfx_programme/material_program/curve_lut contracts.
Checks call the actual current public Python entrypoints;render-thread Java
adapters remain explicitly conditional,not emulated in this documentation tool.
"""
import argparse,copy,hashlib,json,sys
from pathlib import Path
from vfx_core_readiness import LAB,ROOT,DOWNLOAD,need
sys.path.insert(0,str(ROOT/'tools/ue_asset_tool/src'))
from ueassettool.gpu_particle_program import compile_authored_gpu_programme
from ueassettool.curve_lut import compile_curve_lut
from vfx_material_program import compile_program

def ins(op,kind='float',width=1,args=(),**extra):
    return dict(op=op,kind=kind,width=width,args=list(args),**extra)
def const(values,kind='float'):
    return ins('CONST',kind,len(values),values=values)
def expression(name,code,kind='float',width=1):
    return dict(schema='solum.vfx.stage-programme/v1',id=name,units='SOLUM_Y_UP_METRES_SECONDS',
        attributes={'User.result':dict(kind=kind,width=width,initial=[False if kind=='bool'else 0]*width)},functions={},
        stages={'INITIALIZE':dict(instructions=code,fields={'User.result':len(code)-1})})
def examples():
    result={}
    def stage(name,code,meaning,kind='float',width=1):
        result[name]=dict(kind='stage',source=expression(name,code,kind,width),scope_ru=meaning)
    stage('arithmetic',[const([2]),const([3]),ins('Numeric::Mul',args=[0,1])],
        'Описание умножения двух float. Проверяется существующий lowerer;число6на GPU этим запуском не измеряется.')
    stage('comparison',[const([2]),const([1]),ins('CMP_GT','bool',args=[0,1])],
        'Скалярное сравнение с bool-результатом;не векторные сравнения.','bool')
    stage('logic',[const([True],'bool'),const([False],'bool'),const([True],'bool'),ins('SELECT','bool',args=[0,1,2])],
        'Bool-выбор по условию. Прямые source LogicAnd/Or/Not этим примером не заявляются.','bool')
    stage('int_storage',[const([8],'int'),const([1],'int'),ins('Numeric::Add','int',args=[0,1])],
        'int32-атрибут и модульное сложение. Это не битовый API и не общий атомарный SimpleCounter.','int')
    stage('roots',[const([4]),ins('SQRT',args=[0])],'float sqrt;нулевой/отрицательный домен этим примером не закрывается.')
    stage('powers',[const([4]),const([.5]),ins('POW',args=[0,1])],'Текущий POW-профиль с неотрицательной базой;не все Exp/Log варианты.')
    stage('ranges',[const([2]),const([1]),ins('CMP_GT','bool',args=[0,1]),ins('SELECT',args=[2,0,1])],
        'Максимум двух скаляров через compare/select;не полный remap/clamp source-контракт.')
    stage('rounding',[const([1.6]),ins('FLOOR',args=[0])],'Доступный float FLOOR;не ROUND/FMOD/TRUNC.')
    stage('trigonometry',[const([.5]),ins('SIN',args=[0])],'У этого GLSL SIN вход в радианах;source normalized-angle/degree variants требуют адаптера.')
    stage('vectors',[const([1,2,3]),ins('NORMALIZE',width=3,args=[0])],
        'Нормализация ненулевого float3;не гарантирует source SafeNormalize для нулевого вектора.',width=3)
    stage('interpolation',[const([1]),const([3]),const([.25]),ins('Numeric::Subtract',args=[1,0]),
        ins('Numeric::Mul',args=[3,2]),ins('Numeric::Add',args=[0,4])],
        'Линейная интерполяция из существующих примитивов;не quaternion/slerp.')
    stage('pack4',[const([0]),const([0]),const([0]),const([1]),ins('PACK',width=4,args=[0,1,2,3])],
        'Хранение четырёх float-каналов;не доказательство quaternion rotation или матричного умножения.',width=4)
    motion=dict(schema='solum.vfx.stage-programme/v1',id='documented_motion',units='SOLUM_Y_UP_METRES_SECONDS',
        attributes={'Particles.Position':dict(kind='float',width=3,initial=[0,0,0]),
            'Particles.Velocity':dict(kind='float',width=3,initial=[1,0,0])},functions={},
        ports=dict(domain='MESH_VERTICES',space='LOCAL',inputs={'Particles.Position':'POSITION'},outputs={'POSITION':'Particles.Position'}),
        stages={'UPDATE':dict(instructions=[ins('CURRENT_PARTICLE_FIELD',width=3,source_field='Particles.Position'),
            ins('CURRENT_PARTICLE_FIELD',width=3,source_field='Particles.Velocity'),ins('CURRENT_STEP_DELTA'),
            ins('Numeric::Mul',width=3,args=[1,2]),ins('Numeric::Add',width=3,args=[0,3])],fields={'Particles.Position':4})})
    result['typed_motion']=dict(kind='stage',source=motion,
        scope_ru='Изменение позиции LOCAL вершин по скорости и принятому dt. Не динамический spawn и не готовый подключённый в приложение эффект.')
    def node(name,fn,params=None,inputs=None):return dict(id=name,function=fn,params=params or{},inputs=inputs or{})
    base=dict(schema='solum.vfx.material-functions/v1',id='doc_color',blend='transparent',color_contract='EXPOSURE_RELATIVE',
        nodes=[node('color','Color',{'value':[.2,.5,1.]}),node('opacity','Scalar',{'value':.7})],
        outputs={'color':{'node':'color'},'opacity':{'node':'opacity'}})
    result['material_color']=dict(kind='material',source=base,scope_ru='Холодный цвет/opacity unlit-материала;не shader binary и не рендер.')
    texture=copy.deepcopy(base);texture['id']='doc_texture';texture['nodes']=[node('uv','UV'),
        node('image','Sample',{'resource':'documented_texture','color_space':'SRGB_COLOR'}, {'uv':{'node':'uv'}})]
    texture['outputs']={'color':{'node':'image','channels':'rgb'},'opacity':{'node':'image','channels':'a'}}
    result['material_texture']=dict(kind='material',source=texture,
        scope_ru='Проверка логического texture slot/UV/SRGB_COLOR. Реальные bytes/hash/catalog и GPU upload здесь не предоставляются.')
    dynamic=copy.deepcopy(base);dynamic['id']='doc_dynamic'
    dynamic['nodes']=[node('dynamic','DynamicParameter',{'default':[1,.5,.2,1]}),node('opacity','Scalar',{'value':.7})]
    dynamic['outputs']['color']={'node':'dynamic','channels':'rgb'}
    result['material_dynamic']=dict(kind='material',source=dynamic,
        scope_ru='Материал требует настоящий dynamic0 producer/CUSTOM2. Default не означает,что частицы уже передают данные.')
    surface=dict(schema='solum.vfx.material-functions/v2',id='doc_surface',shading='lit',blend='opaque',
        color_contract='LINEAR_SURFACE_EMISSION_RELATIVE',nodes=[],outputs={})
    for key,fn,value in [('base_color','Color',[.2,.3,.4]),('emissive','Color',[.1,.2,.3]),
        ('opacity','Scalar',1.),('roughness','Scalar',.7),('metallic','Scalar',.2),('specular','Scalar',.4)]:
        surface['nodes'].append(node(key,fn,{'value':value}));surface['outputs'][key]={'node':key}
    result['material_surface']=dict(kind='material',source=surface,
        scope_ru='Действительный v2 lit opaque контракт;рендеру нужны корректные tangent frames и освещение.')
    curve={'schema':'ueassettool.curve-contract/v1','status':'VERIFIED','channels':[{'index':0,'name':'value','status':'VERIFIED',
        'key_count':2,'keys':[{'time':t,'value':t,'arrive_tangent':0,'leave_tangent':0,'interp_mode':{'value':0},
            'tangent_weight_mode':{'value':0}}for t in (0,1)]}]}
    result['curve_linear']=dict(kind='curve',source=curve,
        scope_ru='Искусственный явно заданный линейный контракт для LUT;VERIFIED здесь тег тестового входа,не recovered provenance чужого ассета.')
    stage('bits',[const([-3],'int'),const([6],'int'),ins('Integer::BitAnd','int',args=[0,1])],
        'Scalar int32 Integer::BitAnd(-3,6). Ожидаемый результат4;этот cold запуск не исполняетGPU. Другие битовые операции и faults проверены общим native fixture C4 P1.','int')
    stage('logic_direct',[const([True],'bool'),const([False],'bool'),ins('Boolean::LogicAnd','bool',args=[0,1])],
        'Прямая authored Boolean::LogicAnd для двухscalar bool. Не imported source certification.','bool')
    stage('clamp',[const([-3,.5,8]),const([-1]),const([1]),ins('Numeric::Clamp',width=3,args=[0,1,2])],
        'Authored float3 clamp со scalar broadcast:ожидается[-1,.5,1]. Обратные границы даютhealth fault вruntime,а не автоматическую перестановку.',width=3)
    stage('fraction',[const([-1.25,0,1.25]),ins('Numeric::Frac',width=3,args=[0])],
        'Authored дробная часть float3:ожидается[.75,0,.25]. Не остаток fmod;особенно важно для отрицательных чисел.',width=3)
    return result

def check(output=True):
    cases=examples();checks=[];folder=DOWNLOAD/'CORE_REFERENCE_RU'/'examples'
    if output:folder.mkdir(parents=True,exist_ok=True)
    for name,case in cases.items():
        source=case['source'];saved=copy.deepcopy(source)
        if case['kind']=='stage':
            result=compile_authored_gpu_programme(source)
            need(result['gpu_executed']is False and result['runtime_admitted']is False,'DOC_NO_FAKE_GPU_CLAIM')
            need(set(result['stages'])=={'INITIALIZE','UPDATE'},'DOC_REAL_STAGE_COMPILER')
            facts=dict(schema=result['schema'],source_sha256=result['programme_sha256'],
                stage_order={k:v['manifest']['ordered_stages']for k,v in result['stages'].items()},gpu_executed=False,runtime_admitted=False)
        elif case['kind']=='material':
            result=compile_program(source);need(result['kernel']['status']=='LOWERED_HOST_ONLY','DOC_REAL_MATERIAL_COMPILER')
            facts=dict(schema=result['schema'],source_sha256=result['source_sha256'],required_inputs=result['required_inputs'],
                logical_texture_slots=len(result['textures']),shader_source_generated=True,gpu_executed=False)
        else:
            result=compile_curve_lut(source,samples=5);need(result['values']==[[0],[.25],[.5],[.75],[1]]and result['runtime_bound']is False,'DOC_REAL_CURVE_ENTRYPOINT')
            facts=dict(values=result['values'],runtime_bound=False)
        need(source==saved,'DOC_SOURCE_NOT_MUTATED')
        if output:(folder/(name+'.json')).write_text(json.dumps(source,ensure_ascii=False,indent=2)+'\n')
        checks.append(dict(id=name,status='PASS_COLD_ENTRYPOINT_ONLY',kind=case['kind'],scope_ru=case['scope_ru'],facts=facts,
            example_path=str(folder/(name+'.json')),source_sha256=hashlib.sha256(json.dumps(source,sort_keys=True,separators=(',',':')).encode()).hexdigest()))
    # Explicit failure controls. They verify rejection boundaries only,not
    # absence of all possible equivalent features elsewhere in the engine.
    bad=copy.deepcopy(cases['arithmetic']['source']);bad['stages']['INITIALIZE']['instructions'][-1]['op']='Integer::BitAnd'
    try:compile_authored_gpu_programme(bad)
    except ValueError as error:need('GPU_BITWISE_SCALAR_INT32_REQUIRED'in str(error),'DOC_EXACT_EXPECTED_REJECTION')
    else:raise ValueError('DOC_BITWISE_FLOAT_TYPE_NOT_REJECTED')
    receipt=dict(owner='CORE5_C3_DOCUMENTATION_EXAMPLES',status='COLD_EXAMPLE_CHECK_PASS_NOT_RUNTIME_VISUAL_OR_CORE_ACCEPTANCE',
        checks=checks,negative_controls=['Integer::BitAnd with float operands denied;scalar int32 authored builtin exists since C4 P1'],
        count=len(checks),renderer_started=False,shader_binaries_compiled=False,engine_sources_edited=False,
        remaining='Actual resources/native scene execution/general app provider and whole-capability runtime acceptance remain C4/C5')
    if output:
        from vfx_core_readiness import read
        stage=read()[0]['active_stage']
        target='core_c3_examples.json' if stage=='C3' else 'core_c4_examples_current.json'
        (LAB/'evidence'/target).write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    return receipt
def main():
    p=argparse.ArgumentParser();p.add_argument('--check',action='store_true',required=True);a=p.parse_args()
    receipt=check();print(json.dumps({k:receipt[k]for k in ('status','count','renderer_started','shader_binaries_compiled')}))
if __name__=='__main__':main()
