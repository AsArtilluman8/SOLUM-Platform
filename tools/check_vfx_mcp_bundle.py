#!/usr/bin/env python3
"""A5 relocation proof over existing MCP/package/material/native owners.
Original diagnostic mesh only;not the later quality benchmark.
"""
import argparse,hashlib,json,os,select,shutil,subprocess,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'));sys.path.insert(0,str(ROOT/'tools/mcp_server'))
from vfx_public_bundle import preview_profile
from vfx_material_program import build_program,derive_instance
SEED=ROOT/'_work/vfx_mcp_native_a2_20261109_04'
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

class Mcp:
    def __init__(self,out,root,access=None):
        env=dict(os.environ,SOLUM_VFX_PROJECTS_ROOT=str(root),SOLUM_VFX_NATIVE_PROVIDERS=str(out/'providers.json'),SOLUM_VFX_AUTHORING_HEAP_MIB='64')
        if access:env['SOLUM_VFX_PREVIEW_ACCESS']=str(access)
        self.log=(out/'stdio_stderr.log').open('ab');self.rows=[];self.number=0
        self.p=subprocess.Popen([sys.executable,str(ROOT/'tools/mcp_server/solum_mcp_server.py'),'serve-stdio'],
            cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,text=True)
    def call(self,name,**args):
        self.number+=1;request=dict(jsonrpc='2.0',id=self.number,method='tools/call',params=dict(name=name,arguments=dict(dry_run=False,**args)))
        self.p.stdin.write(json.dumps(request)+'\n');self.p.stdin.flush()
        if not select.select([self.p.stdout],[],[],90)[0]:raise ValueError('MCP_BUNDLE_RPC_TIMEOUT')
        wire=json.loads(self.p.stdout.readline());assert wire['id']==self.number
        reply=json.loads(wire['result']['content'][0]['text']);self.rows.append(dict(request=request,response=reply))
        if not reply.get('ok'):raise ValueError(json.dumps(reply))
        return reply['result']
    def close(self):
        self.p.stdin.close()
        try:self.p.wait(timeout=8)
        except subprocess.TimeoutExpired:self.p.terminate();self.p.wait(timeout=3)
        self.p.stdout.close();self.log.close()

def prepare(out):
    out.mkdir(parents=True,exist_ok=False);original=out/'source/original'
    shutil.copytree(SEED/'projects/native',original,ignore=shutil.ignore_patterns('.previews','.diagnostics','*.lock','*.zip'))
    shutil.copyfile(SEED/'providers.json',out/'providers.json');shutil.copyfile(SEED/'runtime_carrier.zip',out/'runtime_carrier.zip')
    profile=dict(schema='solum.vfx.preview-profile/v1',backend='VULKAN',width=384,height=384,bloom=True,
        ambient_lux=3500,receiver_lit=True,view_profile='FILAMENT_DEFAULT',
        clock_profile='ISOLATED_FIXED_035S_WORLD_RESET_ON_REPLACE_NOT_GAME_WORLD_TIME')
    raw=(json.dumps(profile,sort_keys=True,indent=2)+'\n').encode();preview_profile(raw);(original/'preview.json').write_bytes(raw)
    client=Mcp(out,out/'source');rows=[]
    try:
        opened=client.call('vfx.open',project='original',document='edited.svfx',pack='resources.svfxpack',preview_profile='preview.json')
        sid=opened['session_id'];rev=opened['inspection']['document_revision']
        edited=client.call('vfx.edit',session_id=sid,expected_revision=rev,operation=dict(op='lighting.configure',r=.3,g=.6,b=1,intensity=1200))
        rev=edited['command']['document_revision']
        inspected=client.call('vfx.inspect',session_id=sid);assert inspected['stages']['stages']
        inventory=client.call('vfx.resources',session_id=sid,expected_revision=rev,operation=dict(op='pack.inventory',path='resources.svfxpack'))
        extras=[dict(path='material_a/functions.json',role='MATERIAL_MASTER'),dict(path='material_a/receipt.json',role='MATERIAL_INSTANCE_RECEIPT'),
            dict(path='material_b/receipt.json',role='MATERIAL_INSTANCE_RECEIPT'),dict(path='preview.json',role='PREVIEW_PROFILE')]
        files={r['path']for r in inventory['resources']}|{r['path']for r in extras}
        grants=[dict(path=name,sha256=sha(original/name),permission='REDISTRIBUTABLE',basis='OWN_PROCEDURAL',license='OWN_TEST_OUTPUT',
            evidence='Original procedural MCP diagnostic sources;no external donor assets',attribution='SOLUM authoring fixture',notices=[])for name in sorted(files)]
        (original/'rights.json').write_text(json.dumps(dict(schema='solum.vfx.public-rights/v2',assets=grants,attachments=extras),indent=2)+'\n')
        saved=client.call('vfx.save',session_id=sid,expected_revision=rev,document='effect.svfx',bundle='full_effect.zip',rights='rights.json',pack='resources.svfxpack')
        assert saved['bundle']['editable_composition']
        client.call('vfx.close',session_id=sid);rows=client.rows
    finally:client.close()
    clone=out/'relocated/clone';clone.mkdir(parents=True)
    with zipfile.ZipFile(original/'full_effect.zip')as archive:
        names=archive.namelist();assert len(names)==len(set(names))and len(names)<=128
        for name in names:
            file=Path(name);assert not file.is_absolute()and '..'not in file.parts
        archive.extractall(clone)
    for name in names:assert (original/name).read_bytes()==(clone/name).read_bytes()
    document=(clone/'effect.svfx').read_text()
    fields=dict(line.split('\t',1)for line in document.splitlines()[1:]if '\t'in line)
    assert float.fromhex(fields['recipe.lightIntensity'])==1200
    assert any(k.endswith('.stageProgramme')and v for k,v in fields.items())
    source=json.loads((clone/'material_a/functions.json').read_text());built=build_program(source,out/'regenerated_master')
    assert built['binary_sha256']==json.loads((clone/'material_b/receipt.json').read_text())['binary_sha256']
    derived=derive_instance(out/'regenerated_master',out/'regenerated_instance',dict(R=.2,G=.4,B=.9))
    assert derived['shader_compiler_executed']is False
    (out/'relocated/examples.json').write_text(json.dumps(dict(schema='solum.vfx.studio-review/v2',examples=[
        dict(id='clone',document_sha256=sha(clone/'effect.svfx'),resource_pack='resources.svfxpack')]),indent=2)+'\n')
    result=dict(status='A5_PACKAGE_RELOCATION_SOURCE_REBUILD_PASS_NATIVE_PENDING',files=len(names),bundle_sha256=sha(original/'full_effect.zip'),
        profile_sha256=sha(clone/'preview.json'),document_sha256=sha(clone/'effect.svfx'),source_master_rebuilt=True,
        instance_derived_without_matc=True,light_intensity=1200,native_gpu_proof='PENDING')
    (out/'PREPARE_TRANSCRIPT.json').write_text(json.dumps(rows,indent=2)+'\n');(out/'PREPARE_RECEIPT.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)

def capture(out,access):
    rows=[];frames=[];result=dict(status='INCOMPLETE',gpu_executed=False)
    try:
        for root,project in [(out/'source','original'),(out/'relocated','clone')]:
            client=Mcp(out,root,access)
            try:
                opened=client.call('vfx.open',project=project,document='effect.svfx',pack='resources.svfxpack',preview_profile='preview.json')
                sid=opened['session_id'];rev=opened['inspection']['document_revision']
                inspected=client.call('vfx.inspect',session_id=sid)
                frame=client.call('vfx.preview',session_id=sid,expected_revision=rev)
                file=out/(project+'.png');shutil.copyfile(frame['image'],file)
                frames.append(dict(project=project,sha256=sha(file),stages=inspected['stages'],evidence=frame['evidence']))
                client.call('vfx.close',session_id=sid);rows.extend(client.rows)
            finally:client.close()
        assert frames[0]['sha256']==frames[1]['sha256'],'RELOCATED_NATIVE_IMAGE_CHANGED'
        assert frames[0]['stages']==frames[1]['stages'],'EDITABLE_STAGE_SOURCE_CHANGED'
        expected=sha(out/'relocated/clone/preview.json')
        assert all(r['evidence']['preview_profile_sha256']==expected for r in frames)
        result=dict(status='A5_NATIVE_PACKAGE_RELOCATION_PROFILE_REOPEN_PASS',gpu_executed=True,frames=frames,
            exact_image_match=True,stage_source_match=True,preview_profile_match=True,light_data_roundtrip=True,
            native_assets_root=str(out/'relocated'),original_project_not_in_native_collection=True,
            scope='BOUNDED_NATIVE_AUTHORING_GATE_NOT_AAA_OR_GAME_WORLD_LIGHTING_PARITY')
    except Exception as error:result.update(reason=str(error),frames=frames,gpu_executed=bool(frames))
    finally:
        from vfx_graph_warm_preview import WarmNativePreview
        try:WarmNativePreview(access)._request(dict(command='stop'))
        except (OSError,ValueError):pass
        (out/'CAPTURE_TRANSCRIPT.json').write_text(json.dumps(rows,indent=2)+'\n');(out/'CAPTURE_RECEIPT.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True);return 0 if result['status']=='A5_NATIVE_PACKAGE_RELOCATION_PROFILE_REOPEN_PASS'else 1

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('prepare','capture'));p.add_argument('--output',type=Path,required=True);p.add_argument('--access',type=Path)
    a=p.parse_args();sys.exit(prepare(a.output.resolve())if a.mode=='prepare'else capture(a.output.resolve(),a.access))
