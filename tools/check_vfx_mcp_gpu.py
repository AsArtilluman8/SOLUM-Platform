#!/usr/bin/env python3
"""Bounded existing MCP/native-host integration fixture,not a quality effect.

prepare: canonical API -> embedded C++-compiled stages + resource pack.
capture: actual stdio MCP -> existing native control host -> image differences.
No simulation,shader lowering,renderer or history owner is implemented here.
"""
import argparse,hashlib,json,os,select,shutil,subprocess,sys,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/mcp_server'))
from test_vfx_mcp_native import providers,source,mesh
from run_vfx_authoring_gpu_proof import png
import vfx_tools

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def prepare(out):
    out.mkdir(parents=True,exist_ok=False);projects=out/'projects';projects.mkdir();project=projects/'native';project.mkdir()
    config=out/'providers.json';config.write_text(json.dumps(providers(),indent=2)+'\n')
    runtime_carrier(out)
    os.environ['SOLUM_VFX_PROJECTS_ROOT']=str(projects);os.environ['SOLUM_VFX_NATIVE_PROVIDERS']=str(config)
    (project/'mesh.svxm').write_bytes(mesh());(project/'white.png').write_bytes(png([255,255,255,255]))
    (project/'stage.json').write_text(json.dumps(source(size=1,speed=.15)))
    from vfx_material_program import build_program,derive_instance,SCHEMA
    def node(i,f,params=None,**inputs):return dict(id=i,function=f,params=params or{},inputs={k:dict(node=v[0],channels=v[1])if isinstance(v,tuple)else dict(node=v)for k,v in inputs.items()})
    nodes=[node('particle','ParticleColor')]
    for name,value in [('R',1),('G',1),('B',1)]:nodes.append(node(name,'Parameter',dict(name=name,default=value)))
    nodes += [node('rg','Append',a='R',b='G'),node('rgb','Append',a='rg',b='B'),node('color','Multiply',a=('particle','rgb'),b='rgb')]
    master=dict(schema=SCHEMA,id='mcp_authored_material',blend='transparent',color_contract='EXPOSURE_RELATIVE',
        nodes=nodes,outputs=dict(color=dict(node='color'),opacity=dict(node='particle',channels='a')))
    build_program(master,project/'material_a');derive_instance(project/'material_a',project/'material_b',dict(R=.05,G=.1,B=1))
    def call(name,**args):
        reply=vfx_tools.call(name,dict(dry_run=False,**args))
        if not reply['ok']:raise ValueError(json.dumps(reply))
        return reply['result']
    opened=call('vfx.open',project='native');sid=opened['session_id'];rev=opened['inspection']['document_revision']
    def edit(**operation):
        nonlocal rev
        r=call('vfx.edit',session_id=sid,expected_revision=rev,operation=operation);rev=r['command']['document_revision']
    def resource(**operation):return call('vfx.resources',session_id=sid,expected_revision=rev,operation=operation)
    try:
        edit(op='layer.add',id='shape');edit(op='layers.keep',ids=['shape'])
        for row in call('vfx.inspect',session_id=sid)['inspection']['layers'][0]['module_stack']:
            edit(op='module.remove',id='shape',module_id=row['id'])
        edit(op='module.add',id='shape',module_id='burst',type='INSTANT_BURST',x=0,y=0,z=0,value=1)
        m=resource(op='resource.mesh',path='mesh.svxm',alias='shape',max_vertices=3,max_indices=3,basis='SOLUM_Y_UP')
        t=resource(op='resource.texture',path='white.png',alias='white',data=False,wrap='CLAMP')
        ma=resource(op='resource.material',path='material_a/program.svfxmat',alias='material_a')
        mb=resource(op='resource.material',path='material_b/program.svfxmat',alias='material_b')
        (project/'material_ids.json').write_text(json.dumps(dict(a=ma['resource_id'],b=mb['resource_id'])))
        resource(op='resources.save',path='resources.svfxpack',provenance='Original tiny MCP integration fixture;NOT artistic benchmark')
        resource(op='pack.open',path='resources.svfxpack')
        edit(op='layer.mesh',id='shape',mesh=m['resource_id']);edit(op='layer.texture',id='shape',texture=t['resource_id'],columns=1,rows=1)
        edit(op='layer.renderer',id='shape',renderer='MESH');edit(op='layer.space',id='shape',space='WORLD');edit(op='layer.spawn',id='shape',shape='POINT')
        edit(op='layer.emission',id='shape',budget=1,lifetime=1,radius=0);edit(op='layer.size',id='shape',value=1)
        edit(op='material.color',id='shape',r=1,g=1,b=1,a=1)
        edit(op='material.program',id='shape',resource=ma['resource_id'])
        edit(op='construction.stages',sources='stage.json')
        call('vfx.save',session_id=sid,expected_revision=rev,document='effect.svfx');call('vfx.close',session_id=sid)
    finally:vfx_tools._adapter.close()
    # Immutable seed for the native host;editor works in a separate project.
    studio=out/'studio';studio.mkdir();shutil.copytree(project,studio/'native')
    (studio/'examples.json').write_text(json.dumps(dict(schema='solum.vfx.studio-review/v2',examples=[
        dict(id='native',document_sha256=sha(project/'effect.svfx'),resource_pack='resources.svfxpack')]),indent=2)+'\n')
    print(json.dumps(dict(status='COLD_FIXTURE_PREPARED_NOT_GPU_PROVEN',output=str(out))),flush=True)

def runtime_carrier(out):
    """Package existing accepted bytes;this is not compilation or an APK."""
    base=ROOT/'_work/vfx_b1_app_20261108/presenter_15';receipt=json.loads((base/'run.json').read_text())
    dex=base/'overlay.zip'
    if sha(dex)!=receipt['overlay_sha256']:raise ValueError('ACCEPTED_RUNTIME_DEX_CHANGED')
    with zipfile.ZipFile(dex)as archive:
        if [n for n in archive.namelist()if n.endswith('.dex')]!=['classes.dex']:raise ValueError('ACCEPTED_RUNTIME_DEX_LAYOUT')
        raw=archive.read('classes.dex')
    cpp=ROOT/'_work/vfx_b1_20261108/scene_08/lib/libc++_shared.so'
    # Fixed accepted infrastructure byte identity,not a freshly guessed library.
    infrastructure=json.loads((cpp.parents[1]/'run.json').read_text())
    cpp_pins=[v for p,v in infrastructure['retained_libraries_sha256'].items()if Path(p).name==cpp.name]
    if len(cpp_pins)!=1 or sha(cpp)!=cpp_pins[0]:
        raise ValueError('ACCEPTED_CPP_RUNTIME_IDENTITY')
    payload={'classes.dex':raw,'lib/arm64-v8a/libc++_shared.so':cpp.read_bytes()}
    manifest=dict(schema='solum.vfx.accepted-runtime-carrier/v1',apk=False,source_dex_sha256=sha(dex),
        files={k:hashlib.sha256(v).hexdigest()for k,v in payload.items()})
    with zipfile.ZipFile(out/'runtime_carrier.zip','x',zipfile.ZIP_DEFLATED)as archive:
        for name,data in payload.items():archive.writestr(name,data)
        archive.writestr('solum-runtime-carrier.json',json.dumps(manifest,sort_keys=True))

def capture(out,access):
    env=dict(os.environ,SOLUM_VFX_PROJECTS_ROOT=str(out/'projects'),SOLUM_VFX_NATIVE_PROVIDERS=str(out/'providers.json'),SOLUM_VFX_PREVIEW_ACCESS=str(access),
        SOLUM_VFX_AUTHORING_HEAP_MIB='64')
    log=(out/'mcp_stderr.log').open('wb');process=subprocess.Popen([sys.executable,str(ROOT/'tools/mcp_server/solum_mcp_server.py'),'serve-stdio'],
        cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True)
    rows=[];number=0;images=[];receipt=dict(status='INCOMPLETE',gpu_executed=False)
    def call(name,**args):
        nonlocal number
        number+=1;req=dict(jsonrpc='2.0',id=number,method='tools/call',params=dict(name=name,arguments=dict(dry_run=False,**args)))
        process.stdin.write(json.dumps(req)+'\n');process.stdin.flush()
        if not select.select([process.stdout],[],[],90)[0]:raise ValueError('MCP_RESPONSE_TIMEOUT')
        reply=json.loads(process.stdout.readline());assert reply['id']==number
        r=json.loads(reply['result']['content'][0]['text']);rows.append(dict(request=req,response=r));return r
    def accepted(name,**args):
        r=call(name,**args)
        if not r['ok']:raise ValueError(json.dumps(r))
        return r['result']
    try:
        r=accepted('vfx.open',project='native',document='effect.svfx',pack='resources.svfxpack');sid=r['session_id'];rev=r['inspection']['document_revision']
        for label,params in [('baseline',{}),('size',dict(size=1.7,speed=.15)),('time',dict(size=1,speed=3)),('material',None)]:
            if params:
                (out/'projects/native/stage.json').write_text(json.dumps(source(**params)))
                r=accepted('vfx.edit',session_id=sid,expected_revision=rev,operation=dict(op='construction.stages',sources='stage.json'));rev=r['command']['document_revision']
            if params is None:
                (out/'projects/native/stage.json').write_text(json.dumps(source(size=1,speed=.15)))
                r=accepted('vfx.edit',session_id=sid,expected_revision=rev,operation=dict(op='construction.stages',sources='stage.json'));rev=r['command']['document_revision']
                ignored=call('vfx.edit',session_id=sid,expected_revision=rev,operation=dict(op='material.color',id='shape',r=.05,g=.1,b=1,a=1))
                if ignored['ok']or 'TYPED_STAGE_COLOR_OWNED'not in str(ignored):raise ValueError('UNBOUND_STAGE_TINT_NOT_REJECTED')
                ids=json.loads((out/'projects/native/material_ids.json').read_text())
                r=accepted('vfx.edit',session_id=sid,expected_revision=rev,operation=dict(op='material.program',id='shape',resource=ids['b']));rev=r['command']['document_revision']
            preview=None
            for attempt in range(12):
                r=call('vfx.preview',session_id=sid,expected_revision=rev,**({'action':'step'}if attempt else{}))
                if r['ok']:preview=r['result'];break
                if 'VFX_PREVIEW_NATIVE_GPU_EXECUTION_UNPROVEN'not in str(r):raise ValueError(json.dumps(r))
            if preview is None:raise ValueError('NATIVE_DISPATCH_NOT_PROVEN_AFTER_12_STEPS')
            file=out/(label+'.png');shutil.copyfile(preview['image'],file)
            images.append(dict(label=label,path=str(file),sha256=sha(file),revision=rev,evidence=preview['evidence']))
        accepted('vfx.save',session_id=sid,expected_revision=rev,document='edited.svfx')
        docsha=sha(out/'projects/native/edited.svfx');accepted('vfx.close',session_id=sid)
        reopened=accepted('vfx.open',project='native',document='edited.svfx',pack='resources.svfxpack')
        if reopened['inspection']['document_sha256']!=docsha:raise ValueError('REOPEN_DOCUMENT_CHANGED')
        restored=accepted('vfx.preview',session_id=reopened['session_id'],expected_revision=reopened['inspection']['document_revision'])
        if restored['image_sha256']!=images[-1]['sha256']:raise ValueError('REOPEN_NATIVE_IMAGE_CHANGED')
        accepted('vfx.close',session_id=reopened['session_id'])
        from PIL import Image,ImageChops
        base=Image.open(images[0]['path']).convert('RGB');diffs={}
        for row in images[1:]:
            before_time=images[0]['evidence']['preview_world_time_seconds'];after_time=row['evidence']['preview_world_time_seconds']
            if type(before_time)not in (float,int)or type(after_time)not in (float,int)or abs(before_time-after_time)>1e-6:
                raise ValueError('CONTROL_SAMPLE_TIME_MISMATCH:'+row['label'])
            diff=ImageChops.difference(base,Image.open(row['path']).convert('RGB'))
            count=sum(max(pixel)>8 for pixel in diff.getdata());diffs[row['label']]=count
            if count<12:raise ValueError('GPU_PARAMETER_IMAGE_UNCHANGED:'+row['label'])
        receipt=dict(status='MCP_STDIO_NATIVE_TYPED_SIZE_TIME_MATERIAL_IMAGES_PASS',gpu_executed=True,
            images=images,changed_pixels_gt8=diffs,new_owner_reopen=True,document_sha256=docsha,
            scope='DIAGNOSTIC_MESH_NATIVE_ACCEPTANCE_AND_RENDER_READBACK_NOT_AAA_OR_PARTICLE_PARITY')
    except Exception as error:receipt.update(reason=str(error),images=images,gpu_executed=bool(images),parameter_comparison_pass=False)
    finally:
        process.stdin.close()
        try:process.wait(timeout=8)
        except subprocess.TimeoutExpired:process.terminate();process.wait(timeout=3)
        process.stdout.close();log.close()
        # This fixture owns the bounded host lease. Do not leave its240s loop
        # running after the diagnostic,including a failed image assertion.
        try:
            from vfx_graph_warm_preview import WarmNativePreview
            stopped=WarmNativePreview(access)._request(dict(command='stop'))
            receipt['native_host_stop_requested']=stopped.get('status')=='STOPPING'
        except (OSError,ValueError):receipt['native_host_stop_requested']=False
        (out/'MCP_GPU_TRANSCRIPT.json').write_text(json.dumps(rows,indent=2)+'\n')
        (out/'MCP_GPU_RECEIPT.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt),flush=True)
    return 0 if receipt['status']=='MCP_STDIO_NATIVE_TYPED_SIZE_TIME_MATERIAL_IMAGES_PASS'else 1

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('prepare','capture'));p.add_argument('--output',type=Path,required=True);p.add_argument('--access',type=Path)
    a=p.parse_args();sys.exit(prepare(a.output.resolve())if a.mode=='prepare'else capture(a.output.resolve(),a.access))
