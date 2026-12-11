#!/usr/bin/env python3
"""Reuse captured resource fixture; change only explicit sampling,not artwork/gain/geometry."""
import argparse
import json
import shutil
from pathlib import Path
from check_vfx_mcp_bundle import Mcp
from author_crimson_descent import runtime_collection
from author_black_red_slash import sha
from vfx_material_program import build_program, derive_instance

def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False);projects=out/'projects';projects.mkdir()
    for name in ('source','test'):shutil.copytree(a.source/'projects/test',projects/name)
    for name in ('providers.json','runtime_carrier.zip'):shutil.copyfile(a.source/name,out/name)
    project=projects/'test';graph=json.loads((project/'generated_master/functions.json').read_text())
    for node in graph['nodes']:
        if node['function']=='Sample':node['params']['filter']='TRILINEAR'
    old=json.loads((project/'generated_master/receipt.json').read_text());new=build_program(graph,project/'mip_master')
    assert new['binary_sha256']==old['binary_sha256'],'SAMPLER_PROBE_SHADER_CHANGED'
    client=Mcp(out,projects)
    try:
        # The existing canonical owner freezes resources after pack.open.
        # Re-admit unchanged files in a fresh cold session,not mutate a live pack.
        opened=client.call('vfx.open',project='test',preview_profile='preview.json')
        sid=opened['session_id'];revision=opened['inspection']['document_revision']
        fields=dict(line.split('\t',1) for line in (project/'resources.svfxpack').read_text().splitlines()[1:])
        for index in range(int(fields['resources'])):
            prefix='resource.'+str(index)+'.';kind=fields[prefix+'type']
            if kind=='MASK':continue # canonical texture registration adds its mask view
            location=fields[prefix+'location'];assert location.startswith('project:')
            rid=fields[prefix+'id'];alias=rid.split('.')[0] if kind!='MATERIAL' else rid.removeprefix('authored_fn.').rsplit('.',1)[0]
            operation=dict(op='resource.'+kind.lower(),path=location[8:],alias=alias)
            if kind=='TEXTURE':operation.update(data=fields[prefix+'colorSpace']=='LINEAR_DATA',wrap=fields[prefix+'wrap'])
            if kind=='MESH':operation.update(max_vertices=int(fields[prefix+'vertices']),max_indices=int(fields[prefix+'indices']),basis=fields[prefix+'basis'])
            actual=client.call('vfx.resources',session_id=sid,expected_revision=revision,operation=operation)['resource_id']
            assert actual==rid,'UNCHANGED_RESOURCE_IDENTITY_DRIFT'
        changes=[]
        for layer,gain in (('body',1.4),('filaments',1)):
            derive_instance(project/'mip_master',project/(layer+'_mip'),dict(Gain=gain))
            resource=client.call('vfx.resources',session_id=sid,expected_revision=revision,operation=dict(
                op='resource.material',path=layer+'_mip/program.svfxmat',alias=layer+'_mip'))['resource_id']
            changes.append((layer,resource))
        client.call('vfx.resources',session_id=sid,expected_revision=revision,operation=dict(op='resources.save',path='resources.svfxpack',provenance='Original generated flow;explicit sampler-only comparison'))
        client.call('vfx.close',session_id=sid)
        opened=client.call('vfx.open',project='test',document='effect.svfx',pack='resources.svfxpack',preview_profile='preview.json')
        sid=opened['session_id'];revision=opened['inspection']['document_revision']
        for layer,resource in changes:
            result=client.call('vfx.edit',session_id=sid,expected_revision=revision,operation=dict(op='material.program',id=layer,resource=resource));revision=result['command']['document_revision']
        client.call('vfx.save',session_id=sid,expected_revision=revision,document='effect.svfx');client.call('vfx.close',session_id=sid)
    finally:
        (out/'PREPARE_TRANSCRIPT.json').write_text(json.dumps(client.rows,indent=2)+'\n');client.close()
    collection=out/'collection';collection.mkdir();entries=[]
    for name in ('source','test'):
        temp=out/(name+'_runtime');runtime_collection(projects/name,temp);shutil.copytree(temp/'slash',collection/name)
        entries.append(dict(id=name,document_sha256=sha(projects/name/'effect.svfx'),resource_pack='resources.svfxpack'))
    (collection/'examples.json').write_text(json.dumps(dict(schema='solum.vfx.studio-review/v2',examples=entries),indent=2)+'\n')
    (out/'COMPARISON.json').write_text(json.dumps(dict(status='COLD_SAMPLER_PARITY_PASS_GPU_PENDING',
        shader_binary_equal=True,binary_sha256=new['binary_sha256'],stages_per_variant=2,
        fixed=['image','geometry','stage programmes','shader binary','colors','gain','light','camera','time sampling'],
        changed=['LINEAR -> TRILINEAR sampler only'],art_verdict='UNASSESSED'),indent=2)+'\n')

if __name__=='__main__':main()
