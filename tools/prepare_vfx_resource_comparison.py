#!/usr/bin/env python3
"""Cold SOURCE/TEST resource comparison. Same mesh/programme/light, no new runtime."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
from author_black_red_slash import prepare, material
from author_crimson_descent import runtime_collection
from vfx_material_program import build_program

ROLES=[dict(id='body',width=.44,radius=1.6,pitch=.8,twist=.95,color=[.8,.018,.006,.92],gain=1.4,birth=.02),
       dict(id='filaments',width=.10,radius=1.67,pitch=.8,twist=.95,color=[1.4,.09,.025,.8],gain=1,birth=.02)]

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--image',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();assert not out.exists();out.mkdir(parents=True)
    results=[]
    for name in ('source','test'):
        variant=out/name
        def resources(project,register):
            if name=='source':return {}
            shutil.copyfile(a.image,project/'generated_flow.png')
            resource=register(op='resource.texture',path='generated_flow.png',alias='generated_flow',data=True,wrap='REPEAT')['resource_id']
            build_program(material(resource),project/'generated_master')
            return {r['id']:'generated_master' for r in ROLES}
        prepare(variant,roles=[dict(r) for r in ROLES],duration=1.2,resource_setup=resources,
            lighting_config=dict(r=1,g=.85,b=.7,intensity=1200),
            preview_overrides=dict(width=512,height=512,bloom=False,origin=[0,.03,0]),
            intent=dict(title='Resource-only '+name,scope='Same spatial ribbon/stages/material function graph;only grayscale flow resource differs',art_verdict='UNASSESSED'))
        runtime_collection(variant/'projects/slash',variant/'studio_runtime')
        results.append(json.loads((variant/'PREPARE_RECEIPT.json').read_text()))
    assert results[0]['geometry']==results[1]['geometry'],'COMPARISON_GEOMETRY_DRIFT'
    source=out/'source';collection=out/'collection';collection.mkdir()
    entries=[]
    for name in ('source','test'):
        project=out/name/'studio_runtime/slash';shutil.copytree(project,collection/name)
        entries.append(dict(id=name,document_sha256=hashlib.sha256((project/'effect.svfx').read_bytes()).hexdigest(),resource_pack='resources.svfxpack'))
    (collection/'examples.json').write_text(json.dumps(dict(schema='solum.vfx.studio-review/v2',examples=entries),indent=2)+'\n')
    shutil.copyfile(source/'providers.json',out/'providers.json');shutil.copyfile(source/'runtime_carrier.zip',out/'runtime_carrier.zip')
    projects=out/'projects';projects.mkdir()
    for name in ('source','test'):shutil.copytree(out/name/'projects/slash',projects/name)
    (out/'COMPARISON.json').write_text(json.dumps(dict(status='COLD_PARITY_PASS_GPU_PENDING',
        geometry_equal=True,stages_per_variant=2,generated_source_sha256=hashlib.sha256(a.image.read_bytes()).hexdigest(),
        fixed=['geometry','programme source','colors','gain','light','camera','bloom','time sampling'],
        changed=['flow texture content and resolution'],quality='UNASSESSED'),indent=2)+'\n')

if __name__=='__main__':main()
