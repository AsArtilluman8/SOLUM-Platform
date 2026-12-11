"""Clone bounded review projects and edit one material channel via canonical commands."""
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


def prepare(source,output,*,effect,channel,resource,strength,emission_mode=None,ramp_keys=None,layers=None):
    if layers is not None:
        import re
        if (not isinstance(layers,list) or not 1<=len(layers)<=16
                or any(not isinstance(value,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,63}',value) for value in layers)
                or len(set(layers))!=len(layers)):
            raise ValueError('CONTROL_LAYER_SELECTION')
    source=Path(source).resolve();output=Path(output).absolute()
    if output.exists() or output.is_symlink():raise FileExistsError('CONTROL_OUTPUT_EXISTS')
    if source in output.resolve().parents:raise ValueError('CONTROL_OUTPUT_INSIDE_SOURCE')
    files=list(source.rglob('*'))
    if len(files)>128 or any(p.is_symlink() for p in files):raise ValueError('CONTROL_INPUT_FILE_BUDGET')
    files=[p for p in files if p.is_file()]
    if sum(p.stat().st_size for p in files)>16*1024*1024:raise ValueError('CONTROL_INPUT_BYTE_BUDGET')
    hashes={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    manifest=json.loads((source/'examples.json').read_text())
    if manifest.get('schema')!='solum.vfx.studio-review/v2' or effect not in ('smoke','fire','slash'):
        raise ValueError('CONTROL_PROJECT_SCHEMA')
    if emission_mode is not None and (channel!='EMISSIVE' or emission_mode not in ('SCALAR','DENSITY_RGB')):
        raise ValueError('CONTROL_EMISSION_MODE')
    if (resource is not None or ramp_keys is not None) and strength is None:
        raise ValueError('CONTROL_CHANNEL_STRENGTH_REQUIRED')
    ramp=None
    if ramp_keys is not None:
        if channel!='EMISSIVE':raise ValueError('CONTROL_COLOR_RAMP_CHANNEL')
        try:
            from .vfx_color_ramp import color_ramp
        except ImportError:
            from vfx_color_ramp import color_ramp
        ramp=color_ramp(ramp_keys)
    output.parent.mkdir(parents=True,exist_ok=True)
    staging=Path(tempfile.mkdtemp(prefix='.studio-control-',dir=output.parent))
    try:
        shutil.copytree(source,staging,dirs_exist_ok=True)
        item=next(row for row in manifest['examples'] if row['id']==effect);root=staging/effect
        if item.get('graph'):raise ValueError('CONTROL_REQUIRES_NATIVE_FIXTURE_NOT_GRAPH_SOURCE')
        setup=[]
        if ramp is not None:
            if item['resource_pack']:raise ValueError('CONTROL_RAMP_REQUIRES_UNPACKED_FIXTURE')
            file=root/'emission_ramp.png'
            with file.open('xb') as stream:ramp.save(stream,format='PNG')
            item['resource_pack']='emission.svfxpack';resource='@control.emission'
            setup=[dict(op='resource.texture',path=file.name,alias='control.emission',data=True),
                   dict(op='resources.save',path=item['resource_pack'],
                        provenance=json.dumps(dict(tool='vfx_color_ramp.py',tool_sha256=hashlib.sha256(
                            (Path(__file__).parent/'vfx_color_ramp.py').read_bytes()).hexdigest(),
                            keys=ramp_keys,color_space='LINEAR_DATA',axis='ROW_ZERO_DENSITY_ZERO',simulation=False)))]
        ops=([dict(op='pack.open',path=item['resource_pack'])] if item['resource_pack'] else [])
        ops += [dict(op='load',path='effect.svfx')]
        inspected=commands(root,setup+ops+[dict(op='inspect')])[-1]
        if layers is not None and not set(layers)<={layer['id'] for layer in inspected['layers'] if layer['renderer']!='LIGHT'}:
            raise ValueError('CONTROL_SELECTED_LAYER_MISSING_OR_NOT_MATERIAL')
        edits=[]
        for layer in inspected['layers']:
            if layer['renderer']=='LIGHT':continue
            if layers is not None and layer['id'] not in layers:continue
            if emission_mode=='SCALAR':edits.append(dict(op='material.emission_mode',id=layer['id'],mode=emission_mode))
            if resource is not None:
                edits.append(dict(op='material.channel',id=layer['id'],channel=channel,resource=resource,strength=strength))
            if emission_mode=='DENSITY_RGB':edits.append(dict(op='material.emission_mode',id=layer['id'],mode=emission_mode))
        if not edits:raise ValueError('CONTROL_NO_EDIT')
        # aliases are request-local; recreate setup in the editing request too.
        rows=commands(root,setup+ops+edits+[dict(op='save',path='effect.svfx'),dict(op='export')])
        reopened=commands(root,ops+[dict(op='export')])[-1]
        if rows[-1]['document']!=reopened['document']:raise ValueError('CONTROL_REOPEN_MISMATCH')
        item['document_sha256']=hashlib.sha256((root/'effect.svfx').read_bytes()).hexdigest()
        manifest['control']=dict(effect=effect,channel=channel,resource=resource,strength=strength,
                                 method='ONLY_MATERIAL_CHANNEL_CHANGED_VIA_AUTHORING_API')
        if layers is not None:manifest['control']['layers']=layers
        if emission_mode is not None:manifest['control']['emission_mode']=emission_mode
        if ramp_keys is not None:manifest['control']['linear_rgb_keys']=ramp_keys
        (root/'control_commands.json').write_text(json.dumps(dict(schema='solum.vfx.commands/v1',commands=setup+ops+edits),indent=2)+'\n')
        (staging/'examples.json').write_text(json.dumps(manifest,indent=2)+'\n')
        if any(hashlib.sha256(p.read_bytes()).hexdigest()!=sha for p,sha in hashes.items()):raise ValueError('CONTROL_SOURCE_CHANGED')
        if output.exists() or output.is_symlink():raise FileExistsError('CONTROL_OUTPUT_EXISTS')
        staging.rename(output)
        return manifest['control']
    finally:
        if staging.exists():shutil.rmtree(staging)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--effect',required=True);parser.add_argument('--channel',required=True)
    parser.add_argument('--resource');parser.add_argument('--strength',type=float)
    parser.add_argument('--layers',nargs='+',help='Explicit stable material layer IDs; omitted retains legacy all non-light layers')
    parser.add_argument('--emission-mode',choices=('SCALAR','DENSITY_RGB'))
    parser.add_argument('--ramp-keys',type=json.loads,help='2..16 JSON [density,R,G,B] keys, linear RGB0..1; owned LUT resource')
    args=parser.parse_args()
    result=prepare(args.source,args.output,effect=args.effect,channel=args.channel,resource=args.resource,strength=args.strength,
                   emission_mode=args.emission_mode,ramp_keys=args.ramp_keys,layers=args.layers)
    print(json.dumps(dict(status='MATERIAL_CONTROL_PREPARED',runtime_status='NOT_RUN',control=result)))


if __name__=='__main__':main()
