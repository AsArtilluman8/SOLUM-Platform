#!/usr/bin/env python3
"""Prepare three native VFX authoring fixtures via public JSON commands only."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from vfx_author import run


def batch(commands):return dict(schema='solum.vfx.commands/v1',commands=commands)


def checked(project,commands):
    results=run(project,batch(commands))['results']
    rejected=[row for row in results if row['status']!='PASS']
    if rejected:raise ValueError('EXAMPLE_COMMAND_REJECTED:'+json.dumps(rejected))
    return results


def prepare(output):
    output=Path(output).absolute()
    if output.exists() or output.is_symlink():raise FileExistsError('EXAMPLE_OUTPUT_EXISTS')
    output.parent.mkdir(parents=True,exist_ok=True)
    staging=Path(tempfile.mkdtemp(prefix='.vfx-examples-',dir=output.parent))
    try:
        rows=[]
        for name,archetype in [('fire','FIRE'),('trail','PROJECTILE'),('impact','SURFACE_REACTION')]:
            project=staging/name;project.mkdir()
            creation=dict(op='create',archetype=archetype)
            if name=='fire':creation.update(theme='SOLAR_GOLD',attachment='WORLD',size=1.45,speed=4.2,duration=2.6,sparks=28)
            elif name=='trail':creation.update(attachment='WORLD',speed=2,duration=2.8)
            else:creation.update(theme='SOLAR_GOLD',attachment='WORLD',size=1.7,duration=1.55,sparks=42)
            inspection=checked(project,[creation,dict(op='inspect')])[-1]
            layers=inspection['layers'];commands=[creation]
            if name=='trail':
                target=next(layer for layer in layers if layer['id']=='projectile_trail')
                commands += [dict(op='layers.keep',ids=[target['id']])]
                commands += [dict(op='layer.space',id=target['id'],space='WORLD'),
                    dict(op='module.add',id=target['id'],module_id='author.direction',type='BEAM_DIRECTION',x=1,y=0,z=0,value=0),
                    dict(op='material.color',id=target['id'],r=.12,g=.55,b=1,a=1),
                    dict(op='gesture',id=target['id'],target='RIBBON_WIDTH',curve_id='author.width',
                        x=[0,.25,.7,1],y=[.06,.8,1,.08],min=0,max=1,smoothing=0,max_deviation=0)]
            else:
                target=next(layer for layer in layers if layer['renderer'] in ('SPRITE','FLIPBOOK'))
                commands += [dict(op='gesture',id=target['id'],target='OPACITY',curve_id='author.opacity',
                    x=[0,.15,.65,1],y=[0,1,.8,0],min=0,max=1,smoothing=0,max_deviation=0)]
                if name=='fire':
                    commands += [dict(op='layer.texture',id=target['id'],texture='effekseer_cc0.fire_flipbook',columns=4,rows=4)]
                else:
                    commands += [dict(op='material.color',id=target['id'],r=1,g=.45,b=.08,a=1)]
            commands += [dict(op='export'),dict(op='undo'),dict(op='redo'),dict(op='export'),
                dict(op='validate'),dict(op='save',path='effect.svfx'),dict(op='load',path='effect.svfx'),
                dict(op='export'),dict(op='inspect')]
            results=checked(project,commands)
            exports=[row['document'] for row in results if 'document' in row]
            if len(exports)!=3 or len(set(exports))!=1:
                raise ValueError('EXAMPLE_REDO_REOPEN_MISMATCH')
            # Additional process/session proves file persistence, not an in-memory
            # snapshot accidentally compared to itself.
            reopened=checked(project,[dict(op='load',path='effect.svfx'),dict(op='export')])[-1]['document']
            if reopened!=exports[0]:raise ValueError('EXAMPLE_NEW_SESSION_REOPEN_MISMATCH')
            (project/'commands.json').write_text(json.dumps(batch(commands),indent=2)+'\n')
            row=dict(id=name,archetype=archetype,layers=len(results[-1]['layers']),
                document_sha256=hashlib.sha256((project/'effect.svfx').read_bytes()).hexdigest(),
                host_status='PASS',runtime_visual_status='NOT_RUN',
                method='CANONICAL_JSON_COMMANDS_EXISTING_NATIVE_PRESET_PLUS_AUTHORING_EDITS',
                no_per_effect_renderer_code=True,undo_redo_reopen=True)
            (project/'host_receipt.json').write_text(json.dumps(row,indent=2)+'\n');rows.append(row)
        receipt=dict(schema='solum.vfx.authoring-examples/v1',examples=rows,
            runtime_visual_status='NOT_RUN',user_visual_verdict='REQUIRED',
            scope='NATIVE_AUTHORING_NOT_NIAGARA_PARITY_OR_AAA_CERTIFICATION')
        (staging/'examples.json').write_text(json.dumps(receipt,indent=2)+'\n')
        if output.exists() or output.is_symlink():raise FileExistsError('EXAMPLE_OUTPUT_EXISTS')
        staging.rename(output)
        return receipt
    finally:
        if staging.exists():shutil.rmtree(staging)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path)
    args=parser.parse_args();print(json.dumps(prepare(args.output),indent=2))
