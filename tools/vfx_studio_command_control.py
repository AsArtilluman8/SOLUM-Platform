"""Apply ordinary canonical edits to an immutable clone of bounded studio projects.

No effect preset, particle implementation or independent command dispatcher.
The existing API/compiler owns admission, history, save and reopened output.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
try:
    from .vfx_studio_examples import commands
except ImportError:
    from vfx_studio_examples import commands

EDIT_OPS=frozenset(('layer.add','layer.remove','layers.keep','layer.size','layer.space',
    'layer.resources','layer.mesh','layer.texture','layer.renderer','layer.spawn','layer.emission',
    'module.add','module.set','module.remove','event.bind','material.color','material.scalar',
    'material.channel','material.emission_mode','material.flow_velocity','gesture',
    'module.source','material.source','layer.size_source','material.gradient','material.surface','material.erosion',
    'lighting.configure','recipe.duration'))


def prepare(source,output,*,effect,edits,template=None):
    if template is not None:
        import re
        if not isinstance(template,str) or not re.fullmatch('[A-Z_]{1,32}',template):
            raise ValueError('COMMAND_CONTROL_TEMPLATE_NAME')
    if not isinstance(edits,list) or not (0 if template else 1)<=len(edits)<=96 or any(
            not isinstance(row,dict) or not isinstance(row.get('op'),str) or row['op'] not in EDIT_OPS for row in edits):
        raise ValueError('COMMAND_CONTROL_EDIT_OPERATIONS_REQUIRED_MAX96')
    raw=json.dumps(edits,allow_nan=False,sort_keys=True)
    if len(raw.encode())>512*1024:raise ValueError('COMMAND_CONTROL_BYTE_BUDGET')
    edits=json.loads(raw) # detached cold input
    source=Path(source).resolve(strict=True);output=Path(output).absolute()
    if output.exists() or output.is_symlink():raise FileExistsError('COMMAND_CONTROL_OUTPUT_EXISTS')
    if source in output.resolve().parents:raise ValueError('COMMAND_CONTROL_INSIDE_SOURCE')
    files=list(source.rglob('*'))
    if len(files)>128 or any(p.is_symlink() for p in files):raise ValueError('COMMAND_CONTROL_FILE_BUDGET')
    files=[p for p in files if p.is_file()]
    # Match the bounded32MiB review collection: an uncompressed2048RGBA PNG
    # alone can exceed16MiB. Resource decode/pack budgets remain independent.
    if sum(p.stat().st_size for p in files)>32*1024*1024:raise ValueError('COMMAND_CONTROL_SOURCE_BYTE_BUDGET')
    hashes={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    manifest=json.loads((source/'examples.json').read_text())
    if manifest.get('schema')!='solum.vfx.studio-review/v2' or effect not in ('smoke','fire','slash'):
        raise ValueError('COMMAND_CONTROL_PROJECT_SCHEMA')
    item=next(row for row in manifest['examples'] if row['id']==effect)
    if item.get('graph'):raise ValueError('COMMAND_CONTROL_GRAPH_SOURCE_NOT_NATIVE_FIXTURE')
    output.parent.mkdir(parents=True,exist_ok=True)
    staging=Path(tempfile.mkdtemp(prefix='.studio-commands-',dir=output.parent))
    try:
        shutil.copytree(source,staging,dirs_exist_ok=True);root=staging/effect
        start=([dict(op='pack.open',path=item['resource_pack'])] if item['resource_pack'] else [])
        if template:
            # Explicit cold template creation, not an edit payload or renderer switch.
            # The canonical API validates the archetype and builds ordinary layers.
            start=[dict(op='create',archetype=template,attachment='WORLD')]
        else:start.append(dict(op='load',path='effect.svfx'))
        rows=commands(root,start+edits+[dict(op='inspect'),dict(op='validate'),dict(op='save',path='effect.svfx'),dict(op='export')])
        reopen=([dict(op='pack.open',path=item['resource_pack'])] if item['resource_pack'] and not template else [])
        reopened=commands(root,reopen+[dict(op='load',path='effect.svfx'),dict(op='export')])[-1]
        if reopened['document']!=rows[-1]['document']:raise ValueError('COMMAND_CONTROL_REOPEN_MISMATCH')
        item['document_sha256']=hashlib.sha256((root/'effect.svfx').read_bytes()).hexdigest()
        item['layers']=rows[-4]['layers']
        if template:
            item['resource_pack']=None
            item['authored_archetype']=template
        manifest['control']=dict(effect=effect,operation_count=len(edits),
            commands_sha256=hashlib.sha256(raw.encode()).hexdigest(),method='CANONICAL_AUTHORING_COMMANDS_NOT_RENDERER_PATCH')
        (root/'control_commands.json').write_text(json.dumps(dict(schema='solum.vfx.commands/v1',commands=start+edits),indent=2)+'\n')
        (staging/'examples.json').write_text(json.dumps(manifest,indent=2)+'\n')
        if any(hashlib.sha256(p.read_bytes()).hexdigest()!=sha for p,sha in hashes.items()):
            raise ValueError('COMMAND_CONTROL_SOURCE_CHANGED')
        if output.exists() or output.is_symlink():raise FileExistsError('COMMAND_CONTROL_OUTPUT_EXISTS')
        staging.rename(output);return manifest
    finally:
        if staging.exists():shutil.rmtree(staging)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--effect',required=True,choices=('smoke','fire','slash'))
    parser.add_argument('--template',help='Explicit canonical archetype for a NEW cloned fixture; no source import rewriting')
    inputs=parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--edits',type=Path,help='JSON edit array; canonical API owns validation')
    inputs.add_argument('--material-master',type=Path,help='Bounded declarative master; existing canonical commands execute it')
    parser.add_argument('--layer',help='Stable target layer ID for a material instance')
    parser.add_argument('--overrides',type=json.loads,default={},help='Explicit instance overrides; omitted keys inherit')
    args=parser.parse_args()
    material=None;raw=None
    if args.material_master:
        if not args.layer:parser.error('--material-master requires --layer')
        try:from .vfx_material_assets import compile_instance,MAX_BYTES
        except ImportError:from vfx_material_assets import compile_instance,MAX_BYTES
        with args.material_master.open('rb') as stream:raw=stream.read(MAX_BYTES+1)
        material=compile_instance(raw,args.overrides,args.layer);edits=material['commands']
    else:
        if args.layer or args.overrides:parser.error('--layer/--overrides require --material-master')
        if args.edits.stat().st_size>512*1024:raise ValueError('COMMAND_CONTROL_BYTE_BUDGET')
        edits=json.loads(args.edits.read_text())
    result=prepare(args.source,args.output,effect=args.effect,edits=edits,template=args.template)
    if material:
        # Retain authored master/overrides beside the derived native document.
        # This fixture adapter is not a second material evaluator or editor owner.
        root=args.output/args.effect;name=material['master_sha256']+'.material.json'
        with (root/name).open('xb') as stream:stream.write(raw)
        instance=dict(schema='solum.vfx.material-instance/v1',master_file=name,
            master_sha256=material['master_sha256'],master_id=material['master_id'],
            master_revision=material['master_revision'],layer=args.layer,overrides=args.overrides,
            derived_document='effect.svfx',derived_document_sha256=next(
                row['document_sha256'] for row in result['examples'] if row['id']==args.effect),
            runtime_visual_status='NOT_RUN')
        with (root/'material.instance.json').open('x') as stream:json.dump(instance,stream,ensure_ascii=False,indent=2)
    print(json.dumps(dict(status='COMMAND_CONTROL_PREPARED',runtime_status='NOT_RUN',control=result['control'])))


if __name__=='__main__':main()
