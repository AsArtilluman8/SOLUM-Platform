"""One shared native LUT batch: source-derived rules,not a visual effect.

Controlled tables carry explicit test identities;no claim of donor asset or
UE-runtime capture. Same cold snapshot binding used by source imports feeds
the ordinary native compiler/component. No host particle/curve evaluator.
"""
import argparse
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import test_vfx_stage_native_compiler as native
from test_vfx_programme import fixture,instruction as ins
from ueassettool.module_graph import attach_native_curve_snapshots

ROOT,LAB=native.ROOT,native.LAB
COMPILER=ROOT/'_work/vfx_stage_compiler_native_24'
CORE=LAB/'target_integration/core_resource_java_04'
native.FOLDER=COMPILER;native.EXECUTABLE=COMPILER/'solum-vfx-stage-compiler'

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def curve_fixture():
    document=fixture();expected={};lookups={};bindings=[]
    # Independent constants for time0.25..0.75,knots[-2,2,10]. Values are
    # explicitly specified,not calculated by the production lookup routine.
    samples=[(-1.,-2.),(.25,-2.),(.375,0.),(.5,2.),(.625,6.),(.75,10.),(2.,10.)]
    definitions=[]
    for width in range(1,5):
        receiver='/CONTROL/NativeCurve'+str(width)
        spec=dict(channels=width,source_sha256=str(width)*64,minimum=.25,inverse=2.,intervals=2.,
            values=[value+lane for value in(-2.,2.,10.)for lane in range(width)])
        definitions.append((receiver,spec,samples))
    definitions += [('/CONTROL/Constant',dict(channels=1,source_sha256='5'*64,minimum=2.,inverse=0.,intervals=0.,values=[7.]),[(9.,7.)]),
        ('/CONTROL/Reverse',dict(channels=1,source_sha256='6'*64,minimum=.75,inverse=-2.,intervals=2.,values=[-2.,2.,10.]),[(.5,2.)]),
        ('/CONTROL/ZeroRange',dict(channels=1,source_sha256='7'*64,minimum=.5,inverse=0.,intervals=2.,values=[11.,22.,33.]),[(9.,11.)])]
    for number,(receiver,spec,values)in enumerate(definitions):
        key='Lut'+str(number);lookups[key]=spec;bindings.append(dict(receiver=receiver,lookup_ref=key))
        width=spec['channels']
        for index,(time,answer)in enumerate(values):
            field='User.curve'+str(number)+'case'+str(index);clock=field+'Time'
            document['attributes'][clock]=dict(kind='float',width=1,initial=[time])
            document['attributes'][field]=dict(kind='float',width=width,initial=[0]*width)
            expected[field]=[answer+lane for lane in range(width)]
            for phase in('INITIALIZE','UPDATE'):
                stage=document['stages'][phase];code=stage['instructions'];arg=len(code)
                code.append(ins('CURRENT_PARTICLE_FIELD',source_field=clock))
                if number==3:
                    # Immutable LUT may be reused inside a pure function;no
                    # duplicated mutation or resource-effect marker necessary.
                    name='sampleColor'
                    document['functions'][name]=dict(parameters=[dict(kind='float',width=1)],instructions=[
                        ins('ARG',parameter=0),ins('NATIVE_CURVE',width=width,args=[0],curve_receiver=receiver,
                        curve_source_sha256=spec['source_sha256'],values=[spec[k]for k in('minimum','inverse','intervals')])],result=1)
                    node=ins('CALL',width=width,args=[arg],function=name)
                else:node=ins('NATIVE_CURVE',width=width,args=[arg],curve_receiver=receiver,
                    curve_source_sha256=spec['source_sha256'],values=[spec[k]for k in('minimum','inverse','intervals')])
                stage['fields'][field]=len(code);code.append(node)
    source=dict(lookup_resources=lookups,bindings=bindings)
    attach_native_curve_snapshots(document,source)
    return document,expected,source

def cold():
    native.identity();out=LAB/'evidence/core_c4_native_curves_cold_01.json'
    if out.exists():raise ValueError('IMMUTABLE_CURVE_COLD_RECEIPT_EXISTS')
    document,expected,lookups=curve_fixture();results=[]
    def check(name,action,reason=None):
        try:
            action()
            if reason:raise ValueError('EXPECTED_REJECT_NOT_SEEN')
            results.append(dict(name=name,status='PASS'))
        except Exception as error:
            results.append(dict(name=name,status='EXPECTED_REJECT'if reason and reason in str(error)else'FAIL',reason=str(error)[-1000:]))
    check('all_channels_intervals_clamps_constant_reversed_function',lambda:native.run(document,spirv=True))
    for name,change,reason in[
        ('missing_table',lambda d:d.pop('native_curves'),'AUTHORED_CURVE_RECEIVER_UNBOUND'),
        ('wrong_hash',lambda d:d['native_curves']['/CONTROL/NativeCurve1'].update(source_sha256='a'*64),'AUTHORED_CURVE_RECEIVER_IDENTITY_OR_SHAPE'),
        ('wrong_channels',lambda d:d['native_curves']['/CONTROL/NativeCurve1'].update(channels=2),'AUTHORED_CURVE_LAYOUT'),
        ('wrong_table_size',lambda d:d['native_curves']['/CONTROL/NativeCurve1']['values'].pop(),'AUTHORED_CURVE_LAYOUT'),
        ('wrong_metadata',lambda d:d['native_curves']['/CONTROL/NativeCurve1'].update(minimum=.5),'AUTHORED_CURVE_BINDING_LAYOUT'),
        ('invalid_intervals',lambda d:d['native_curves']['/CONTROL/NativeCurve1'].update(intervals=-1),'AUTHORED_CURVE_INTERVALS'),
        ('nonfinite_lut_value',lambda d:d['native_curves']['/CONTROL/NativeCurve1']['values'].__setitem__(0,1e100),'AUTHORED_CURVE_VALUE_FLOAT_RANGE'),
        ('hash_not_hex',lambda d:d['native_curves']['/CONTROL/NativeCurve1'].update(source_sha256='g'*64),'AUTHORED_CURVE_SOURCE_HASH'),
    ]:
        bad=copy.deepcopy(document);change(bad);check(name,lambda b=bad:native.run(b,spirv=True),reason)
    bad=copy.deepcopy(document);code=bad['stages']['INITIALIZE']['instructions'];index=next(i for i,n in enumerate(code)if n['op']=='NATIVE_CURVE')
    code[index]['args']=[];check('curve_requires_scalar_time',lambda:native.run(bad,spirv=True),'AUTHORED_CURVE_TIME_SCALAR_FLOAT')
    for mode in('missing','hash','conflict'):
        table=copy.deepcopy(lookups);base=copy.deepcopy(document);base.pop('native_curves');before=copy.deepcopy(base)
        if mode=='missing':table['bindings']=table['bindings'][1:]
        if mode=='hash':table['lookup_resources']['Lut0']['source_sha256']='0'*64
        if mode=='conflict':
            table['lookup_resources']['different']=dict(table['lookup_resources']['Lut0'],values=[3,4,5])
            table['bindings'].append(dict(receiver=table['bindings'][0]['receiver'],lookup_ref='different'))
        why={'missing':'SOURCE_STAGE_CURRENT_CURVE_RECEIVER_UNAVAILABLE','hash':'SOURCE_STAGE_CURVE_SOURCE_HASH_MISMATCH',
            'conflict':'SOURCE_STAGE_CURVE_RECEIVER_CONFLICT'}[mode]
        check('binding_'+mode,lambda b=base,t=table:attach_native_curve_snapshots(b,t),why)
        check('binding_'+mode+'_atomic',lambda b=base,v=before:None if b==v else (_ for _ in()).throw(AssertionError('PARTIAL_PUBLICATION')))
    # No-curve programmes retain old generated shaders,not a whole-core proof.
    for name,source in [('ordinary_no_curve',fixture()),('retained_resources',json.loads((ROOT/'_work/vfx_vertex_fixture_resources_0/source.json').read_bytes()))]:
        def unchanged(value=source):
            old=subprocess.run([str(ROOT/'_work/vfx_stage_compiler_native_23/solum-vfx-stage-compiler')],
                input=json.dumps(value).encode(),capture_output=True,timeout=12)
            if old.returncode:raise ValueError('RETAINED_COMPILER_REJECT:'+old.stderr.decode()[-500:])
            previous=json.loads(old.stdout);current=native.run(value)
            if previous!=current:raise ValueError('RETAINED_NO_CURVE_OUTPUT_CHANGED')
        check(name,unchanged)
    result=dict(status='NATIVE_CURVE_COLD_PASS_NOT_GPU'if all(r['status']!='FAIL'for r in results)else'FAIL',
        results=results,controlled_outputs=len(expected),whole_group_credit=0,compiler_sha256=sha(native.EXECUTABLE),
        input_sha256={str(p):sha(p)for p in(ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h',Path(__file__),
            ROOT/'tools/ue_asset_tool/src/ueassettool/module_graph.py')},
        authority='Pinned UE5.1.1 NiagaraDataInterfaceCurveTemplate.ush10-56;existing imported GPU lookup algorithm reused,not UE runtime readback.')
    out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
    if result['status']=='FAIL':raise SystemExit(1)

def prepare():
    native.identity();document,expected,_=curve_fixture()
    folder=ROOT/'_work/vfx_vertex_fixture_native_curves_01'
    native.prepare_added_input_main(folder,controlled_fixture=dict(source=document,expected=expected),core_jar=CORE/'classes.jar')
    scoped_proof()

def scoped_proof():
    native.identity();folder=ROOT/'_work/vfx_vertex_fixture_native_curves_01'
    cold=LAB/'evidence/core_c4_native_curves_cold_01.json';checked=json.loads(cold.read_bytes())
    if checked['status']!='NATIVE_CURVE_COLD_PASS_NOT_GPU':raise ValueError('CURVE_COLD_REQUIRED')
    if checked['compiler_sha256']!=sha(native.EXECUTABLE):raise ValueError('CURVE_COLD_COMPILER_DRIFT')
    manifest=json.loads((folder/'manifest.json').read_bytes())
    for path,digest in manifest['files'].items():
        if sha(folder/path)!=digest:raise ValueError('CURVE_FIXTURE_FILE_DRIFT')
    proof=dict(schema='solum.vfx.scoped-native-proof/v1',status='SCOPED_NATIVE_COLD_PASS_NOT_GPU',
        native_sha256=sha(native.EXECUTABLE),native_module_sha256=sha(COMPILER/'libsolum-vfx-stage-compiler.so'),
        main=str(folder),source_sha256=sha(folder/'source.json'),
        controlled_cases=manifest['native_added_inputs']['controlled_cases'],whole_group_credit=0,
        negative_controls=[r for r in checked['results']if r['status']=='EXPECTED_REJECT'],
        curve_cold_receipt_sha256=sha(cold),
        scope='Current native immutable LUT math/prepared JNI source only;not GPU,whole group or donor runtime parity')
    # Keep the first preparation's incompatible proof-envelope for history;
    # it was never supplied to a GPU runner. No JNI/fixture work is repeated.
    out=LAB/'evidence/core_c4_native_curves_main_cold_02.json'
    if out.exists():raise ValueError('IMMUTABLE_CURVE_MAIN_PROOF_EXISTS')
    out.write_text(json.dumps(proof,indent=2)+'\n');print(out)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=('cold','prepare','proof'));args=p.parse_args()
    {'cold':cold,'prepare':prepare,'proof':scoped_proof}[args.action]()
