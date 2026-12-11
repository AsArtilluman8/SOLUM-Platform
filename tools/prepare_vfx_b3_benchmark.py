"""Cold authored impact assembly over retained SOURCE and native sprite owners.
This is NEW effect authoring,not a claim of original Niagara visual parity.
"""
import hashlib,json,shutil,struct,re,argparse
from pathlib import Path
from vfx_native_sprite_projection import billboard_projection
from vfx_material_program import build_program,derive_instance,SCHEMA
R=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    base=R/'_work/vfx_source_population_fixture_linked_01';known=json.loads((base/'manifest.json').read_bytes())
    p=argparse.ArgumentParser();p.add_argument('--revision',default='01');a=p.parse_args();assert a.revision.isdigit()
    out=R/('_work/vfx_b3_benchmark_20261108/'+('fixture' if a.revision=='01' else'fixture_'+a.revision));out.mkdir(parents=True,exist_ok=False)
    source_root=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/ultimate_chain_shield/import_pipeline')
    rows=json.loads((source_root/'source_component_runtime_bundle.json').read_bytes())
    summary=json.loads((source_root/'decoded_source.json').read_bytes())
    assets=R/'apps/engine/src/main/assets/env/p63/vfx/hero'
    resource_manifest=json.loads((assets/'hero_resource_manifest.json').read_bytes())
    pins={row['path'].rsplit('/',1)[-1]:row['sha256']for row in resource_manifest['artifacts']}
    catalog=R/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxResourceCatalog.java'
    catalog_text=catalog.read_text()
    layers=[]
    profiles=[(0,'core','effekseer_cc0_fire_flipbook_4x4.png',0,3,.30,(1,.32,.035),2.0,4),
        (3,'fragments','effekseer_cc0_debris.png',.04,8,.8,(1,.65,.14),.22,2),
        (4,'residual_ring','effekseer_cc0_shockring02.png',.10,1,1.1,(1,.14,.015),3.0,1)]
    for pair_index,name,texture_name,delay,count,duration,tint,size,grid in profiles:
        pair=known['pairs'][pair_index];d=out/name;d.mkdir()
        for stage in ('spawn','update','compact'):
            p=base/pair[stage]['file'];assert sha(p)==pair[stage]['sha256'];shutil.copyfile(p,d/(stage+'.spv'))
        row=next(r for r in rows['particle_stage_preflight']['rows']if r['emitter']==pair['source_program'])
        ids={pair['source_program']+'.SpawnScript',pair['source_program']+'.UpdateScript'}
        selected=dict(row=row,source=dict(schema=summary['schema'],contract_status=summary['contract_status'],source=summary['source'],scripts=[s for s in summary['scripts']if s['object']in ids]))
        (d/'selected_source.json').write_text(json.dumps(selected,sort_keys=True)+'\n')
        declared=set(re.findall(re.escape('"'+texture_name+'"')+r'[^;]{0,400}?"([0-9a-f]{64})"',catalog_text))
        assert len(declared)==1,'CATALOG_RESOURCE_PIN_REQUIRED'
        texture=assets/texture_name;assert sha(texture)==next(iter(declared)),'RESOURCE_PROVENANCE_SHA'
        shutil.copyfile(texture,d/'texture.png')
        identity=hashlib.sha256((sha(texture)+'|EMISSIVE_ADDITIVE|LINEAR_DATA|STRAIGHT_OPACITY|CLAMP|AVERAGE').encode()).hexdigest();texture_id='b3.texture.'+identity
        # Same expanded four-vertex sprite topology as B3's admitted consumer.
        mesh=bytearray(b'SVXMESH3')+struct.pack('<5I',3,32,48,8,1)
        for slot in range(8):
            for x,y,u,v in [(-.5,-.5,0,0),(.5,-.5,1,0),(.5,.5,1,1),(-.5,.5,0,1)]:mesh+=struct.pack('<8f',x*size,y*size,0,u,v,0,0,1)
        mesh+=struct.pack('<48H',*[row*4+i for row in range(8)for i in (0,1,2,0,2,3)]);(d/'mesh.bin').write_bytes(mesh)
        attrs={'Mesh.Base':dict(kind='float',width=3,initial=[0,0,0]),'Mesh.UV':dict(kind='float',width=2,initial=[0,0]),
            'Mesh.Tint':dict(kind='float',width=4,initial=[1,1,1,0]),'Particles.Position':dict(kind='float',width=3,initial=[0,0,0])}
        code=[]
        def emit(op,width=1,args=(),kind='float',**kw):code.append(dict(op=op,kind=kind,width=width,args=list(args),**kw));return len(code)-1
        def const(v):return emit('CONST',len(v) if isinstance(v,list)else 1,values=v if isinstance(v,list)else[v])
        index=emit('Util::ExecIndex',kind='int');four=emit('CONST',kind='int',values=[4]);slot=emit('Numeric::Div',args=[index,four],kind='int')
        p=emit('LINKED_PARTICLE_FIELD',3,[slot],source_field='Particles.Position')
        y=emit('COMPONENT',args=[p],component=1);z=emit('COMPONENT',args=[p],component=2);x=emit('COMPONENT',args=[p],component=0)
        neg=const(-1);nz=emit('Numeric::Mul',args=[x,neg]);mapped=emit('PACK',3,[y,z,nz]);unit=const(.01);center=emit('Numeric::Mul',3,[mapped,unit])
        age=emit('LINKED_PARTICLE_FIELD',args=[slot],source_field='Particles.Age');end=const(duration);t=emit('Numeric::Div',args=[age,end]);one=const(1);zero=const(0)
        fade=emit('Numeric::Subtract',args=[one,t]);alpha=emit('Numeric::Max',args=[zero,fade]);rgb=[const(v)for v in tint];color=emit('PACK',4,[*rgb,alpha])
        fields={'Mesh.Tint':color,'Particles.Position':center}
        if grid>1:
            uv=emit('INITIAL_PARTICLE_FIELD',2,source_field='Mesh.UV');u=emit('COMPONENT',args=[uv],component=0);v=emit('COMPONENT',args=[uv],component=1)
            maximum=const(grid*grid-1)
            if name=='fragments':
                # Static cell per stable integer ID,not four fragments per
                # sprite or age-driven shape changes during a flight.
                uid=emit('LINKED_PARTICLE_FIELD',args=[slot],kind='int',source_field='Particles.UniqueID')
                cells=emit('CONST',kind='int',values=[grid*grid]);q=emit('Numeric::Div',args=[uid,cells],kind='int');mul=emit('Numeric::Mul',args=[q,cells],kind='int');rem=emit('Numeric::Subtract',args=[uid,mul],kind='int');frame=emit('CAST',args=[rem])
            else:frame=emit('Numeric::Mul',args=[t,maximum]);frame=emit('Numeric::Floor',args=[frame])
            frame=emit('Numeric::Max',args=[zero,frame]);frame=emit('Numeric::Min',args=[maximum,frame])
            g=const(grid);r=emit('Numeric::Div',args=[frame,g]);r=emit('Numeric::Floor',args=[r]);rg=emit('Numeric::Mul',args=[r,g]);c=emit('Numeric::Subtract',args=[frame,rg])
            u=emit('Numeric::Add',args=[u,c]);v=emit('Numeric::Add',args=[v,r]);uv=emit('PACK',2,[u,v]);fields['Mesh.UV']=emit('Numeric::Div',2,[uv,g])
        doc=dict(schema='solum.vfx.stage-source/v1',id='impact_'+name,units='SOLUM_METRES_Y_UP',attributes=attrs,functions={},
            execution_profile='FIXED_POPULATION_ACCEPTED_SEQUENCE_V1',
            particle_input=dict(stride_fields=len(pair['field_layout']),capacity=8,fields={f['name']:dict(kind=f['kind'],width=f['width'],slot=f['offset_vec4'])for f in pair['field_layout']}),
            ports=dict(domain='MESH_VERTICES',space='LOCAL',inputs={'Mesh.Base':'POSITION','Mesh.UV':'UV0'},outputs={'POSITION':'Particles.Position','UV0':'Mesh.UV','COLOR':'Mesh.Tint'}),
            stages=dict(UPDATE=dict(instructions=code,fields=fields)))
        # Match the existing source schema/unit declaration instead of inventing an ABI.
        prior=json.loads((R/'_work/vfx_b3_sprite_20261108/fixture/projection.json').read_bytes());doc['schema']=prior['schema'];doc['units']=prior['units']
        scale=None
        if name=='residual_ring':
            rate=const(2);growth=emit('Numeric::Mul',args=[age,rate]);scale=emit('Numeric::Add',args=[one,growth])
        doc=billboard_projection(doc,center,local=row['spawn']['local_space'],scale=scale);(d/'projection.json').write_text(json.dumps(doc,sort_keys=True)+'\n')
        def node(i,f,params=None,**inputs):return dict(id=i,function=f,params=params or{},inputs={k:dict(node=v[0],channels=v[1])if isinstance(v,tuple)else dict(node=v)for k,v in inputs.items()})
        nodes=[node('uv','UV'),node('tex','Sample',dict(resource=texture_id,color_space='LINEAR_DATA'),uv='uv'),node('particle','ParticleColor'),node('power','Parameter',dict(name='Intensity',default=2.5)),node('rgb','Multiply',a=('particle','rgb'),b='power'),node('alpha','Multiply',a=('tex','a'),b=('particle','a'))]
        build_program(dict(schema=SCHEMA,id='impact_'+name,blend='add',color_contract='EXPOSURE_RELATIVE',nodes=nodes,outputs=dict(color=dict(node='rgb'),opacity=dict(node='alpha'))),d/'material_a')
        derive_instance(d/'material_a',d/'material_b',dict(Intensity=.5))
        layers.append(dict(name=name,pair=pair['source_program'],field_layout=pair['field_layout'],delay=delay,burst=count,texture_id=texture_id,source_revision=known['source_revision']))
    manifest=dict(schema='solum.vfx.b3-impact-benchmark/v1',layers=layers,authored_effect=True,AAA=False,
        provenance={str(p):sha(p)for p in [base/'manifest.json',source_root/'source_component_runtime_bundle.json',source_root/'decoded_source.json',assets/'hero_resource_manifest.json',assets/'EFFEKSEER_EFFECT_MATERIALS_CC0.txt',catalog]},
        files={p.relative_to(out).as_posix():sha(p)for p in out.rglob('*')if p.is_file()})
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print('B3_LAYERED_IMPACT_PREPARED_NOT_RUNTIME')
if __name__=='__main__':main()
