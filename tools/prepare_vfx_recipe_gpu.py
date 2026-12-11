"""Source coefficients -> EXISTING typed GPU stage/material owners.
Cold source adapter only;no CPU per-frame particles,no new renderer/runtime.
"""
import argparse,json,hashlib,math,struct,shutil
from pathlib import Path
from vfx_material_program import build_program,SCHEMA,SURFACE_SCHEMA
R=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def linear(c):
    a=[int(c[i:i+2],16)/255 for i in(1,3,5)]if isinstance(c,str)else c
    return [x/12.92 if x<=.04045 else((x+.055)/1.055)**2.4 for x in a]
class Stage:
    def __init__(self):self.code=[]
    def emit(self,op,*args,width=1,kind='float',**kw):
        self.code.append(dict(op=op,kind=kind,width=width,args=list(args),**kw));return len(self.code)-1
    def c(self,v,kind='float'):return self.emit('CONST',width=len(v)if isinstance(v,list)else 1,kind=kind,values=v if isinstance(v,list)else[v])
    def bin(self,op,a,b,width=1):return self.emit('Numeric::'+op,a,b,width=width)
    def clamp(self,x,lo,hi):return self.bin('Min',self.bin('Max',x,self.c(lo)),self.c(hi))
    def component(self,v,c):return self.emit('COMPONENT',v,component=c)
    def curve(self,rows,x,default):
        if not rows:return self.c(default)
        width=len(rows[0][1])if isinstance(rows[0][1],list)else 1
        out=self.c(rows[0][1])
        for i in range(1,len(rows)):
            w=self.clamp(self.bin('Div',self.bin('Subtract',x,self.c(rows[i-1][0])),self.c(rows[i][0]-rows[i-1][0])),0,1)
            out=self.emit('Numeric::Lerp',out,self.c(rows[i][1]),w,width=width)
        return out
    def fade(self,value,t):
        t=self.clamp(self.bin('Div',t,self.c(max(.0001,value['seconds']))),0,1)
        g1,g2=[math.tan(math.radians(a+45))for a in value['angles']];c=g1;a=g2-g1-2*(1-c);b=(g2-g1-3*a)/2
        return self.bin('Mul',t,self.bin('Add',self.bin('Mul',t,self.bin('Add',self.bin('Mul',self.c(a),t),self.c(b))),self.c(c)))
def projection(row,material):
    s=Stage();births=row['births'];counts=[len(x['vertices'])for x in row['local']];assert len(set(counts))==1,'SOURCE_LOCAL_VERTEX_COUNT'
    per=counts[0];index=s.emit('Util::ExecIndex',kind='int');slot=s.emit('Numeric::Div',index,s.c(per,'int'),kind='int')
    conditions=[s.emit('CMP_EQ',slot,s.c(i,'int'),kind='bool')for i in range(len(births))]
    def table(values):
        v=s.c(values[-1]);width=len(values[-1])
        for i in range(len(values)-2,-1,-1):v=s.emit('SELECT',conditions[i],s.c(values[i]),v,width=width)
        return v
    pb=table([[*b['p'],b['birth']]for b in births]);vl=table([[*b['v'],b['life']]for b in births]);gs=table([[*b['g'],b['size']]for b in births])
    def xyz(v):return s.emit('PACK',*[s.component(v,i)for i in range(3)],width=3)
    p,v,g=xyz(pb),xyz(vl),xyz(gs);birth=s.component(pb,3);life=s.component(vl,3);size=s.component(gs,3)
    time=s.emit('FRAME_INPUT',source_field='time');raw=s.bin('Subtract',time,birth);age=s.bin('Min',s.bin('Max',raw,s.c(0)),life);norm=s.bin('Div',age,life)
    drag=births[0]['drag'];assert all(b['drag']==drag for b in births),'DRAW_GROUP_DRAG'
    if drag:
        k=s.bin('Div',s.bin('Subtract',s.c(1),s.emit('Numeric::Exp',s.bin('Mul',s.c(-drag),age))),s.c(drag));kg=s.bin('Div',s.bin('Subtract',age,k),s.c(drag))
    else:k=age;kg=s.bin('Mul',s.c(.5),s.bin('Mul',age,age))
    center=s.bin('Add',s.bin('Add',p,s.bin('Mul',v,k,3),3),s.bin('Mul',g,kg,3),3)
    alive=s.bin('Mul',s.emit('SELECT',s.emit('CMP_GE',raw,s.c(0),kind='bool'),s.c(1),s.c(0)),s.emit('SELECT',s.emit('CMP_LT',raw,life,kind='bool'),s.c(1),s.c(0)))
    if not row['sprite']:
        env=s.clamp(s.bin('Min',s.bin('Div',raw,s.c(.1)),s.bin('Div',s.bin('Subtract',life,raw),s.c(.25))),0,1);size=s.bin('Mul',size,env)
    base=s.emit('INITIAL_PARTICLE_FIELD',width=3,source_field='Mesh.Base');position=s.bin('Add',center,s.bin('Mul',base,size,3),3)
    gradient=material.get('sprite',{}).get('over_life',{})
    rgb=s.curve([[r[0],[c*r[2]for c in r[1]]]for r in gradient.get('colors',[])],norm,[1,1,1]);alpha=s.curve(gradient.get('alphas',[]),norm,1)
    fades=material.get('sprite',{}).get('fade',{})
    if fades.get('fade_in',{}).get('seconds',0):alpha=s.bin('Mul',alpha,s.fade(fades['fade_in'],age))
    if fades.get('fade_out',{}).get('seconds',0):
        value=fades['fade_out'];t=s.bin('Subtract',s.bin('Add',age,s.c(value['seconds'])),life);alpha=s.bin('Mul',alpha,s.bin('Subtract',s.c(1),s.fade(value,t)))
    alpha=s.bin('Mul',s.clamp(alpha,0,1),alive);color=s.emit('PACK',*[s.component(rgb,i)for i in range(3)],alpha,width=4)
    # Minimal rotation +Z->actual source normal;no normal-map/tangent authored claim.
    normal=s.emit('INITIAL_PARTICLE_FIELD',width=3,source_field='Mesh.Normal');nx,ny,nz=[s.component(normal,i)for i in range(3)]
    quat=s.emit('PACK',s.bin('Mul',ny,s.c(-1)),nx,s.c(0),s.bin('Add',s.c(1),nz),width=4)
    # Guard zero quaternion before normalize,not after computing undefined 0/0.
    singular=s.emit('CMP_LT',nz,s.c(-.999999),kind='bool');quat=s.emit('SELECT',singular,s.c([1,0,0,0]),quat,width=4);quat=s.emit('NORMALIZE',quat,width=4)
    attrs={'Mesh.Base':dict(kind='float',width=3,initial=[0,0,0]),'Mesh.Normal':dict(kind='float',width=3,initial=[0,0,1]),'Mesh.UV':dict(kind='float',width=2,initial=[0,0]),'Mesh.Position':dict(kind='float',width=3,initial=[0,0,0]),'Mesh.Color':dict(kind='float',width=4,initial=[1,1,1,0]),'Mesh.Tangent':dict(kind='float',width=4,initial=[0,0,0,1])}
    assert len(s.code)<512,'TYPED_INSTRUCTION_BUDGET'
    return dict(schema='solum.vfx.stage-programme/v1',id='source_'+row['layer'],units='SOLUM_Y_UP_METRES_SECONDS',execution_profile='FIXED_POPULATION_ACCEPTED_SEQUENCE_V1',attributes=attrs,functions={},
        frame_inputs=dict(time=dict(kind='float',width=1,units='SECONDS',keys=['Engine.GameTime'])),
        ports=dict(domain='MESH_VERTICES',space='LOCAL',inputs={'Mesh.Base':'POSITION','Mesh.Normal':'NORMAL','Mesh.UV':'UV0'},outputs={'POSITION':'Mesh.Position','UV0':'Mesh.UV','COLOR':'Mesh.Color','TANGENTS':'Mesh.Tangent'}),
        stages=dict(UPDATE=dict(instructions=s.code,fields={'Mesh.Position':position,'Mesh.Color':color,'Mesh.Tangent':quat})))
class Material:
    def __init__(self):self.nodes=[]
    def n(self,fn,params=None,**inputs):
        name='n'+str(len(self.nodes));self.nodes.append(dict(id=name,function=fn,params=params or{},inputs={k:dict(node=v[0],channels=v[1])if isinstance(v,tuple)else dict(node=v)for k,v in inputs.items()}));return name
    def scalar(self,v):return self.n('Scalar',dict(value=v))
    def op(self,f,a,b):return self.n(f,a=a,b=b)
def material_program(spec,texture_id,birth,life):
    m=Material();particle=m.n('ParticleColor');lit=spec.get('surface_model')!='unlit';sprite=spec.get('sprite');one=m.scalar(1);zero=m.scalar(0)
    if sprite:
        uv=m.n('UV');atlas=sprite['atlas'];assert atlas['mode']=='once'and atlas['row_origin']=='top'and sprite.get('filter','nearest')=='nearest','SOURCE_ATLAS_PROFILE'
        origin=m.n('Vector2',dict(value=[0,0]));clock=m.n('Pan',dict(speed=[1,0]),uv=origin)
        raw=m.op('Subtract',(clock,'r'),m.scalar(birth));age=m.n('Clamp',value=raw,min=zero,max=m.scalar(life));frame=m.op('Multiply',age,m.scalar(atlas['clock_hz']/atlas['frame_ticks']))
        whole=m.op('Subtract',frame,m.n('Fract',value=frame));maxframe=m.scalar(atlas['columns']*atlas['rows']-1)
        first=m.n('Clamp',value=whole,min=zero,max=maxframe);second=m.n('Clamp',value=m.op('Add',whole,one),min=zero,max=maxframe)
        weight=m.n('Fract',value=frame)if atlas.get('interpolation')=='linear'else zero
        def sample(index):
            quotient=m.op('Divide',index,m.scalar(atlas['columns']));row=m.op('Subtract',quotient,m.n('Fract',value=quotient));column=m.op('Subtract',index,m.op('Multiply',row,m.scalar(atlas['columns'])))
            u=m.op('Divide',m.op('Add',(uv,'r'),column),m.scalar(atlas['columns']));v=m.op('Divide',m.op('Add',(uv,'g'),row),m.scalar(atlas['rows']));coord=m.n('Append',a=u,b=v)
            return m.n('Sample',dict(resource=texture_id,color_space='SRGB_COLOR',filter='NEAREST',wrap='CLAMP'),uv=coord)
        a,b=sample(first),sample(second);tex=m.n('Mix',a=a,b=b,weight=weight)
        rgb=m.op('Multiply',(tex,'rgb'),(particle,'rgb'));alpha=m.op('Multiply',(tex,'a'),(particle,'a'))
        emission=m.op('Multiply',rgb,m.scalar(spec.get('emission',0)))
    else:
        rgb=m.n('Color',dict(value=linear(spec.get('color','#ffffff'))));emission=m.n('Color',dict(value=[x*spec.get('emission',0)for x in linear(spec.get('emission_color',spec.get('color','#ffffff')))]));alpha=one
    if lit:
        outputs=dict(base_color=rgb,emissive=emission,opacity=alpha,roughness=m.scalar(spec.get('roughness',.4)),metallic=zero,specular=m.scalar(.5))
        schema=SURFACE_SCHEMA;contract='LINEAR_SURFACE_EXPOSURE_INDEPENDENT_EMISSION'if spec.get('emission',0)>0 else'LINEAR_SURFACE_EMISSION_RELATIVE';blend='transparent'if sprite else'opaque'
    else:outputs=dict(color=emission,opacity=alpha);schema=SCHEMA;contract='EXPOSURE_RELATIVE';blend='add'if sprite.get('blend')=='additive'else'transparent'
    return dict(schema=schema,id='source_material',blend=blend,color_contract=contract,nodes=m.nodes,outputs={k:dict(node=v)for k,v in outputs.items()},**(dict(shading='lit')if lit else{}))
def main():
    p=argparse.ArgumentParser();p.add_argument('--coefficients',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--reuse-materials',type=Path);p.add_argument('--rebuild-changed-materials',action='store_true');a=p.parse_args()
    data=json.loads(a.coefficients.read_bytes());out=a.output;assert not out.exists();out.mkdir(parents=True);layers=[];external={};r=data['recipe']
    for path,pin in data['source_hashes'].items():assert sha(Path(path))==pin,'SOURCE_DRIFT'
    if a.reuse_materials:
        old=json.loads((a.reuse_materials/'manifest.json').read_bytes())
        for name,pin in old['files'].items():assert sha(a.reuse_materials/name)==pin,'REUSE_ARTIFACT_DRIFT'
    rows=list(data['rows'])
    for scene in data.get('scenery',[]):
        rows.append(dict(layer='scene_'+scene['id'],sprite=False,scenery=True,node=dict(materials=[scene['material']]),
            births=[dict(p=[0,0,0],v=[0,0,0],g=[0,0,0],birth=0,life=30,size=1,drag=0)],local=[scene]))
    for row in rows:
        d=out/row['layer'];d.mkdir();spec=r['materials'][row['node']['materials'][0]]
        if row.get('scenery'):
            # Scene geometry is static;disable legacy mesh birth/death shrink.
            row=dict(row,sprite=True)
        verts=[];indices=[]
        for local in row['local']:
            base=len(verts);verts+=local['vertices'];indices +=[base+i for i in local['indices']]
        mesh=bytearray(b'SVXMESH3')+struct.pack('<5I',3,len(verts),len(indices),8,1)
        for v in verts:
            v=list(v);v[4]=1-v[4];mesh+=struct.pack('<8f',*v)
        mesh+=struct.pack('<'+'H'*len(indices),*indices);(d/'mesh.bin').write_bytes(mesh)
        (d/'stage.json').write_text(json.dumps(projection(row,spec),indent=2)+'\n')
        texture_id=None;texture=None
        if 'sprite'in spec:
            source=spec['sprite']['resource'];texture=Path(a.coefficients).parents[3]/source['path']
            # Explicit source provenance root,not repo resource guessing.
            texture=Path('/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024')/source['path']
            assert sha(texture)==source['sha256']
            path='EMISSIVE_ADDITIVE'if spec['sprite']['blend']=='additive'else'SOFT_DENSITY_ALPHA';identity=sha(texture)+'|'+path+'|SRGB_COLOR|STRAIGHT_OPACITY|CLAMP|AVERAGE'
            texture_id='r1.texture.'+hashlib.sha256(identity.encode()).hexdigest()
        birth=row['births'][0]['birth'];life=row['births'][0]['life'];doc=material_program(spec,texture_id,birth,life)
        (d/'material_source.json').write_text(json.dumps(doc,indent=2)+'\n')
        resource_dir=d
        if a.reuse_materials:
            prior=a.reuse_materials/row['layer'];same=json.loads((prior/'material_source.json').read_bytes())==doc
            if same:
                resource_dir=prior
                for name,pin in old['files'].items():
                    if name.startswith(row['layer']+'/'):external[str(a.reuse_materials/name)]=pin
            else:
                assert a.rebuild_changed_materials,'REUSE_MATERIAL_SEMANTICS_CHANGED'
                build_program(doc,d/'material')
        else:build_program(doc,d/'material')
        if resource_dir==d and texture is not None:shutil.copyfile(texture,d/'texture.png')
        layers.append(dict(id=row['layer'],resource_dir=str(resource_dir.absolute()),vertices=len(verts),indices=len(indices),particles=len(row['births']),scenery=bool(row.get('scenery')),texture_id=texture_id,texture_path='EMISSIVE_ADDITIVE'if texture_id and spec['sprite']['blend']=='additive'else'SOFT_DENSITY_ALPHA',blend=doc['blend']))
    manifest=dict(status='EXACT_COLD_SOURCE_TYPED_GPU_FIXTURE_NOT_RENDERED',recipe=r,layers=layers,
        source_hashes=data['source_hashes']|{str(a.coefficients):sha(a.coefficients),str(Path(__file__)):sha(Path(__file__))},external_resource_files=external,
        limits=['Source locked camera','Filament AREA light unavailable through current public light types;keep exact requirement','Blender AgX vs Filament tone mapping unverified','GPU capture required'],files={p.relative_to(out).as_posix():sha(p)for p in out.rglob('*')if p.is_file()})
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print('RECIPE_GPU_FIXTURE_PREPARED layers='+str(len(layers)))
if __name__=='__main__':main()
