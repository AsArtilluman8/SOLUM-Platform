"""Prepare editable spatial review documents, NOT final V2 quality acceptance."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import tempfile
from PIL import Image
try:
    from .vfx_author import run
    from .vfx_mesh_shapes import arc_ribbon
    from .vfx_prepare_image import prepare as image_prepare
except ImportError:
    from vfx_author import run
    from vfx_mesh_shapes import arc_ribbon
    from vfx_prepare_image import prepare as image_prepare


def commands(root,values):
    rows=run(root,dict(schema='solum.vfx.commands/v1',commands=values))['results']
    rejected=[row for row in rows if row['status']!='PASS']
    if rejected:raise ValueError('STUDIO_DOCUMENT_REJECTED:'+json.dumps(rejected))
    return rows


def prepare(output):
    output=Path(output).absolute()
    if output.exists() or output.is_symlink():raise FileExistsError('STUDIO_OUTPUT_EXISTS')
    output.parent.mkdir(parents=True,exist_ok=True)
    staging=Path(tempfile.mkdtemp(prefix='.studio-projects-',dir=output.parent))
    try:
        examples=[]
        for name in ('smoke','fire','slash'):
            root=staging/name;root.mkdir();ops=[]
            if name=='slash':
                payload,mesh=arc_ribbon();(root/'arc.svxm').write_bytes(payload)
                Image.new('RGBA',(32,32),(255,255,255,255)).save(root/'white.png')
                mask=Image.new('L',(32,32))
                for y in range(32):
                    for x in range(32):
                        coverage=math.sin(math.pi*(y+.5)/32)**.7*math.sin(math.pi*(x+.5)/32)**.4
                        mask.putpixel((x,y),round(255*coverage))
                mask.save(root/'profile.png')
                (root/'stack.json').write_text(json.dumps(dict(schema='solum.vfx.mask-stack/v1',layers=[dict(file='profile.png',mode='ADD')]))+'\n')
                image_prepare(root/'white.png',root/'prepared',mask_stack=root/'stack.json')
                ops=[dict(op='resource.mesh',path='arc.svxm',alias='studio.arc',max_vertices=mesh['vertices'],max_indices=mesh['indices'],basis='SOLUM_Y_UP'),
                     dict(op='resource.texture',path='prepared/texture.png',alias='studio.edge',data=False),
                     dict(op='resources.save',path='resources.svfxpack',provenance='Own general arc mesh + linear mask cook; spatial adequacy unassessed'),
                     dict(op='pack.open',path='resources.svfxpack'),dict(op='layer.add',id='spatial.arc'),
                     dict(op='layers.keep',ids=['spatial.arc']),dict(op='layer.resources',id='spatial.arc',mesh='@studio.arc',mask='hero_atlas'),
                     dict(op='layer.renderer',id='spatial.arc',renderer='MESH'),dict(op='layer.spawn',id='spatial.arc',shape='POINT'),
                     dict(op='layer.emission',id='spatial.arc',budget=1,lifetime=1.7,radius=0),
                     dict(op='layer.texture',id='spatial.arc',texture='@studio.edge',columns=1,rows=1),
                     dict(op='module.remove',id='spatial.arc',module_id='rise'),dict(op='module.remove',id='spatial.arc',module_id='drift'),
                     dict(op='layer.size',id='spatial.arc',value=1.7),dict(op='material.color',id='spatial.arc',r=.25,g=.65,b=1,a=.9),
                     dict(op='module.add',id='spatial.arc',module_id='arc.roll',type='ANGULAR_VELOCITY',x=0,y=0,z=0,value=.9)]
            else:
                ops=[dict(op='create',archetype=name.upper(),attachment='WORLD',size=1.4,duration=3.2,
                          theme='SOLAR_GOLD' if name=='fire' else 'CUSTOM')]
                if name=='smoke':
                    inspected=commands(root,ops+[dict(op='inspect')])[-1]
                    ops.extend(dict(op='material.color',id=layer['id'],r=.32,g=.35,b=.38,a=.8) for layer in inspected['layers'])
            ops.extend([dict(op='validate'),dict(op='save',path='effect.svfx'),dict(op='load',path='effect.svfx'),
                        dict(op='export'),dict(op='inspect'),dict(op='dependencies')])
            rows=commands(root,ops)
            reopen=([dict(op='pack.open',path='resources.svfxpack')] if name=='slash' else [])
            loaded=commands(root,reopen+[dict(op='load',path='effect.svfx'),dict(op='export')])[-1]
            if loaded['document']!=rows[-3]['document']:raise ValueError('STUDIO_DOCUMENT_REOPEN_MISMATCH')
            (root/'commands.json').write_text(json.dumps(dict(schema='solum.vfx.commands/v1',commands=ops),indent=2)+'\n')
            (root/'dependencies.json').write_text(json.dumps(rows[-1],indent=2)+'\n')
            examples.append(dict(id=name,document_sha256=hashlib.sha256((root/'effect.svfx').read_bytes()).hexdigest(),
                layers=rows[-2]['layers'],host_status='PASS',resource_pack='resources.svfxpack' if name=='slash' else None,
                visual_status='UNASSESSED_NOT_FINAL_EFFECT'))
        result=dict(schema='solum.vfx.studio-review/v2',examples=examples,
                    purpose='FIXED_STATE_MULTI_VIEW_DIAGNOSIS_BEFORE_NEW_RENDER_CAPABILITIES',
                    runtime_status='NOT_RUN',final_quality='NOT_CLAIMED')
        (staging/'examples.json').write_text(json.dumps(result,indent=2)+'\n')
        if output.exists() or output.is_symlink():raise FileExistsError('STUDIO_OUTPUT_EXISTS')
        staging.rename(output);return result
    finally:
        if staging.exists():shutil.rmtree(staging)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path);args=parser.parse_args()
    result=prepare(args.output);print(json.dumps(dict(status='STUDIO_PROJECTS_PREPARED',runtime_status=result['runtime_status'],
                                                     examples=[r['id'] for r in result['examples']])))


if __name__=='__main__':main()
