"""Selected retained SOURCE pair + ordinary-presenter projection. No UE export."""
import argparse,hashlib,json,shutil,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'_work/vfx_b1_app_20261108/fixture'
BASE=ROOT/'_work/vfx_source_population_fixture_linked_01'
IMPORT=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/ultimate_chain_shield/import_pipeline')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    global OUT
    parser=argparse.ArgumentParser();parser.add_argument('--typed-position-proof',action='store_true');options=parser.parse_args()
    if options.typed_position_proof:OUT=ROOT/'_work/vfx_b1_app_20261108/fixture_typed'
    OUT.mkdir(parents=True,exist_ok=False)
    retained=json.loads((BASE/'manifest.json').read_bytes());pair=retained['pairs'][0]
    # Verify retained preparation inputs, not merely names/COMPILE_PASS.
    for p,digest in retained['inputs_sha256'].items():
        if sha(p)!=digest:raise ValueError('RETAINED_SOURCE_INPUT_CHANGED:'+p)
    for key in ('spawn','update','compact'):
        p=BASE/pair[key]['file']
        if sha(p)!=pair[key]['sha256']:raise ValueError('SOURCE_KERNEL_CHANGED')
        shutil.copyfile(p,OUT/(key+'.spv'))
    bundle=json.loads((IMPORT/'source_component_runtime_bundle.json').read_bytes())
    summary=json.loads((IMPORT/'decoded_source.json').read_bytes())
    row=next(r for r in bundle['particle_stage_preflight']['rows']if r['emitter']==pair['source_program'])
    identities={row['emitter']+'.SpawnScript',row['emitter']+'.UpdateScript'}
    # Preserve exact selected script authority; no graph regeneration or fake
    # VERIFIED flags. Full-file identities are retained in the manifest below.
    source=dict(schema=summary['schema'],contract_status=summary['contract_status'],source=summary['source'],
        scripts=[s for s in summary['scripts']if s['object']in identities])
    (OUT/'selected_source.json').write_text(json.dumps(dict(source=source,row=row),sort_keys=True)+'\n')
    old=ROOT/'_work/vfx_b1_20261108/fixture'
    projection=json.loads((old/'source.json').read_bytes())
    if options.typed_position_proof:
        def op(name,kind='float',width=1,args=(),**fields):return dict(op=name,kind=kind,width=width,args=list(args),**fields)
        code=[op('CURRENT_PARTICLE_FIELD',width=2,source_field='Mesh.Row'),op('COMPONENT',args=[0],component=0),
            op('CAST',kind='int',args=[1]),op('LINKED_PARTICLE_FIELD',width=3,args=[2],source_field='Particles.Position'),
            op('COMPONENT',args=[3],component=1),op('COMPONENT',args=[3],component=2),op('COMPONENT',args=[3],component=0),
            op('CONST',values=[-1]),op('Numeric::Mul',args=[6,7]),op('PACK',width=3,args=[4,5,8]),
            op('CONST',values=[.01]),op('Numeric::Mul',width=3,args=[9,10]),
            op('CURRENT_PARTICLE_FIELD',width=3,source_field='Mesh.Base'),op('Numeric::Add',width=3,args=[11,12]),
            op('LINKED_PARTICLE_FIELD',args=[2],source_field='Particles.Age'),op('CONST',width=3,values=[4,0,0]),
            op('Numeric::Mul',width=3,args=[14,15]),op('Numeric::Add',width=3,args=[13,16]),
            op('LINKED_PARTICLE_FIELD',kind='int',args=[2],source_field='Particles.UniqueID'),op('CAST',args=[18]),
            op('CONST',width=3,values=[0,1.1,0]),op('Numeric::Mul',width=3,args=[19,20]),op('Numeric::Add',width=3,args=[17,21])]
        projection['stages']['UPDATE']=dict(instructions=code,fields={'Particles.Position':22})
    for name,width,value,semantic in [('Mesh.UV',2,[.125,.875],'UV0'),('Mesh.UV1',2,[.125,.875],'UV1'),
            ('Mesh.Tint',4,[1,.3,.1,1],'COLOR'),('Mesh.Controls',4,[1,0,0,.1],'CUSTOM0')]:
        projection['attributes'][name]=dict(kind='float',width=width,initial=value)
        projection['ports']['outputs'][semantic]=name
    (OUT/'projection.json').write_text(json.dumps(projection,sort_keys=True)+'\n')
    shutil.copyfile(old/'mesh.bin',OUT/'mesh.bin')
    manifest=dict(schema='solum.vfx.b1-app-mechanics-fixture/v1',source_pair=pair['source_program'],capacity=8,
        field_layout=pair['field_layout'],source_revision=retained['source_revision'],
        provenance={str(p):sha(p)for p in [BASE/'manifest.json',IMPORT/'source_component_runtime_bundle.json',IMPORT/'decoded_source.json',old/'manifest.json']},
        files={p.name:sha(p)for p in OUT.iterdir()if p.is_file()},
        scope='original SOURCE particle bodies; synthetic coarse control inputs; ordinary compiled recipe/presenter; NOT donor visual parity')
    manifest['typed_position_proof']=options.typed_position_proof
    if options.typed_position_proof:
        manifest['coordinate_contract']='raw UE (X,Y,Z) cm -> SOLUM (Y,Z,-X)*0.01; explicit debug age X=4m/s, uniqueID Y=1.1m'
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('B1_APP_FIXTURE_PREPARED')
if __name__=='__main__':main()
